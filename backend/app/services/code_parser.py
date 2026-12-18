"""Code-aware AST and Tree-sitter parser extracting symbols, relationships, and chunks."""

import ast
from dataclasses import dataclass, field
from typing import Any

try:
    from tree_sitter import Language, Parser
    import tree_sitter_python
    import tree_sitter_javascript
    import tree_sitter_typescript

    TREE_SITTER_AVAILABLE = True
except ImportError:  # pragma: no cover
    TREE_SITTER_AVAILABLE = False
    Language = Any  # type: ignore[misc, assignment]
    Parser = Any  # type: ignore[misc, assignment]


@dataclass
class ParsedChunk:
    """Represents a function, class, method, or module-level symbol chunk."""

    symbol_name: str
    symbol_type: str  # function | class | method | module
    start_line: int
    end_line: int
    signature: str
    docstring: str | None
    imports: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    chunk_text: str = ""


@dataclass
class ParseResult:
    """Full parse output for a source file."""

    language: str
    chunks: list[ParsedChunk] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    syntax_errors: list[dict[str, Any]] = field(default_factory=list)


class CodeParserService:
    """Parses Python, JavaScript, and TypeScript into code-aware chunks and relationships."""

    def __init__(self) -> None:
        self._ts_parsers: dict[str, Any] = {}
        if TREE_SITTER_AVAILABLE:
            try:
                py_parser = Parser(Language(tree_sitter_python.language()))
                js_parser = Parser(Language(tree_sitter_javascript.language()))
                ts_parser = Parser(Language(tree_sitter_typescript.language_typescript()))
                tsx_parser = Parser(Language(tree_sitter_typescript.language_tsx()))
                self._ts_parsers = {
                    "python": py_parser,
                    "javascript": js_parser,
                    "typescript": ts_parser,
                    "tsx": tsx_parser,
                }
            except Exception:
                self._ts_parsers = {}

    def parse_file(self, file_path: str, content: str, language: str) -> ParseResult:
        """Parse source code into AST/Tree-sitter symbol chunks."""
        if language == "python":
            return self._parse_python(file_path, content)
        if language in ("javascript", "typescript"):
            key = "tsx" if file_path.lower().endswith(".tsx") else language
            return self._parse_js_ts(file_path, content, language, key)
        return ParseResult(language=language)

    def _parse_python(self, file_path: str, content: str) -> ParseResult:
        lines = content.splitlines()
        result = ParseResult(language="python")

        try:
            tree = ast.parse(content, filename=file_path)
        except SyntaxError as exc:
            result.syntax_errors.append(
                {
                    "line": exc.lineno or 1,
                    "column": exc.offset or 0,
                    "message": exc.msg,
                }
            )
            result.chunks.append(
                ParsedChunk(
                    symbol_name=file_path.split("/")[-1],
                    symbol_type="module",
                    start_line=1,
                    end_line=max(1, len(lines)),
                    signature=f"module {file_path}",
                    docstring=None,
                    chunk_text=content,
                )
            )
            return result

        imports: list[str] = []
        top_vars: list[str] = []

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    imports.append(f"{mod}.{alias.name}" if mod else alias.name)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        top_vars.append(target.id)

        result.imports = sorted(set(imports))

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result.chunks.append(
                    self._extract_python_function(node, lines, result.imports, symbol_type="function")
                )
            elif isinstance(node, ast.ClassDef):
                start = node.lineno
                end = getattr(node, "end_lineno", start) or start
                class_text = "\n".join(lines[start - 1 : end])
                bases = [ast.unparse(b) for b in node.bases] if hasattr(ast, "unparse") else []
                sig = f"class {node.name}({', '.join(bases)})" if bases else f"class {node.name}"
                result.chunks.append(
                    ParsedChunk(
                        symbol_name=node.name,
                        symbol_type="class",
                        start_line=start,
                        end_line=end,
                        signature=sig,
                        docstring=ast.get_docstring(node),
                        imports=result.imports,
                        calls=self._collect_python_calls(node),
                        variables=self._collect_python_vars(node),
                        chunk_text=class_text,
                    )
                )
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_chunk = self._extract_python_function(
                            item,
                            lines,
                            result.imports,
                            symbol_type="method",
                            class_prefix=node.name,
                        )
                        result.chunks.append(method_chunk)

        if not result.chunks:
            result.chunks.append(
                ParsedChunk(
                    symbol_name=file_path.split("/")[-1],
                    symbol_type="module",
                    start_line=1,
                    end_line=max(1, len(lines)),
                    signature=f"module {file_path}",
                    docstring=ast.get_docstring(tree),
                    imports=result.imports,
                    calls=self._collect_python_calls(tree),
                    variables=sorted(set(top_vars)),
                    chunk_text=content,
                )
            )
        return result

    def _extract_python_function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        lines: list[str],
        file_imports: list[str],
        symbol_type: str,
        class_prefix: str | None = None,
    ) -> ParsedChunk:
        start = node.lineno
        end = getattr(node, "end_lineno", start) or start
        chunk_text = "\n".join(lines[start - 1 : end])
        args = [arg.arg for arg in node.args.args]
        prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
        name = f"{class_prefix}.{node.name}" if class_prefix else node.name
        ret = ""
        if node.returns is not None and hasattr(ast, "unparse"):
            ret = f" -> {ast.unparse(node.returns)}"
        signature = f"{prefix}{name}({', '.join(args)}){ret}"

        return ParsedChunk(
            symbol_name=name,
            symbol_type=symbol_type,
            start_line=start,
            end_line=end,
            signature=signature,
            docstring=ast.get_docstring(node),
            imports=file_imports,
            calls=self._collect_python_calls(node),
            variables=self._collect_python_vars(node),
            chunk_text=chunk_text,
        )

    @staticmethod
    def _collect_python_calls(node: ast.AST) -> list[str]:
        calls: set[str] = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Name):
                    calls.add(child.func.id)
                elif isinstance(child.func, ast.Attribute):
                    calls.add(child.func.attr)
        return sorted(calls)

    @staticmethod
    def _collect_python_vars(node: ast.AST) -> list[str]:
        vars_found: set[str] = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Assign):
                for t in child.targets:
                    if isinstance(t, ast.Name):
                        vars_found.add(t.id)
        return sorted(vars_found)

    def _parse_js_ts(
        self, file_path: str, content: str, language: str, parser_key: str
    ) -> ParseResult:
        lines = content.splitlines()
        result = ParseResult(language=language)
        parser = self._ts_parsers.get(parser_key)
        if parser is None:
            result.chunks.append(
                ParsedChunk(
                    symbol_name=file_path.split("/")[-1],
                    symbol_type="module",
                    start_line=1,
                    end_line=max(1, len(lines)),
                    signature=f"module {file_path}",
                    docstring=None,
                    chunk_text=content,
                )
            )
            return result

        source_bytes = content.encode("utf-8", errors="replace")
        tree = parser.parse(source_bytes)
        root = tree.root_node

        imports: list[str] = []
        self._walk_js_ts_node(root, source_bytes, lines, result, imports)
        result.imports = sorted(set(imports))
        for chunk in result.chunks:
            chunk.imports = result.imports

        if not result.chunks:
            result.chunks.append(
                ParsedChunk(
                    symbol_name=file_path.split("/")[-1],
                    symbol_type="module",
                    start_line=1,
                    end_line=max(1, len(lines)),
                    signature=f"module {file_path}",
                    docstring=None,
                    imports=result.imports,
                    calls=self._collect_ts_calls(root, source_bytes),
                    chunk_text=content,
                )
            )
        return result

    def _walk_js_ts_node(
        self,
        node: Any,
        source_bytes: bytes,
        lines: list[str],
        result: ParseResult,
        imports: list[str],
    ) -> None:
        if node.type == "ERROR" or node.is_missing:
            result.syntax_errors.append(
                {
                    "line": node.start_point[0] + 1,
                    "column": node.start_point[1],
                    "message": f"Syntax error near token '{self._node_text(node, source_bytes)[:40]}'",
                }
            )

        if node.type == "import_statement":
            imports.append(self._node_text(node, source_bytes).strip())

        if node.type in ("function_declaration", "method_definition", "class_declaration"):
            name_node = node.child_by_field_name("name")
            name = self._node_text(name_node, source_bytes) if name_node else "anonymous"
            start_line = node.start_point[0] + 1
            end_line = node.end_point[0] + 1
            chunk_text = "\n".join(lines[start_line - 1 : end_line])
            sym_type = (
                "class"
                if node.type == "class_declaration"
                else ("method" if node.type == "method_definition" else "function")
            )
            first_line = lines[start_line - 1].strip() if start_line - 1 < len(lines) else name
            result.chunks.append(
                ParsedChunk(
                    symbol_name=name,
                    symbol_type=sym_type,
                    start_line=start_line,
                    end_line=end_line,
                    signature=first_line[:200],
                    docstring=self._preceding_js_comment(lines, start_line),
                    calls=self._collect_ts_calls(node, source_bytes),
                    variables=self._collect_ts_vars(node, source_bytes),
                    chunk_text=chunk_text,
                )
            )
        elif node.type == "lexical_declaration":
            # Capture top-level arrow function components/handlers like `const foo = (...) => ...`
            for child in node.children:
                if child.type == "variable_declarator":
                    val = child.child_by_field_name("value")
                    name_node = child.child_by_field_name("name")
                    if val and val.type == "arrow_function" and name_node:
                        name = self._node_text(name_node, source_bytes)
                        start_line = node.start_point[0] + 1
                        end_line = node.end_point[0] + 1
                        chunk_text = "\n".join(lines[start_line - 1 : end_line])
                        first_line = lines[start_line - 1].strip() if start_line - 1 < len(lines) else name
                        result.chunks.append(
                            ParsedChunk(
                                symbol_name=name,
                                symbol_type="function",
                                start_line=start_line,
                                end_line=end_line,
                                signature=first_line[:200],
                                docstring=self._preceding_js_comment(lines, start_line),
                                calls=self._collect_ts_calls(val, source_bytes),
                                variables=self._collect_ts_vars(val, source_bytes),
                                chunk_text=chunk_text,
                            )
                        )

        for child in node.children:
            self._walk_js_ts_node(child, source_bytes, lines, result, imports)

    @staticmethod
    def _node_text(node: Any, source_bytes: bytes) -> str:
        if node is None:
            return ""
        return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")

    @staticmethod
    def _preceding_js_comment(lines: list[str], start_line: int) -> str | None:
        idx = start_line - 2
        if idx >= 0 and lines[idx].strip().endswith("*/"):
            collected = []
            while idx >= 0:
                collected.append(lines[idx].strip())
                if "/*" in lines[idx]:
                    break
                idx -= 1
            return "\n".join(reversed(collected))
        if idx >= 0 and lines[idx].strip().startswith("//"):
            return lines[idx].strip().lstrip("/ ")
        return None

    def _collect_ts_calls(self, node: Any, source_bytes: bytes) -> list[str]:
        calls: set[str] = set()
        stack = [node]
        while stack:
            cur = stack.pop()
            if cur.type == "call_expression":
                fn = cur.child_by_field_name("function")
                if fn:
                    txt = self._node_text(fn, source_bytes)
                    calls.add(txt.split(".")[-1][:80])
            stack.extend(cur.children)
        return sorted(calls)

    def _collect_ts_vars(self, node: Any, source_bytes: bytes) -> list[str]:
        variables: set[str] = set()
        stack = [node]
        while stack:
            cur = stack.pop()
            if cur.type == "variable_declarator":
                n = cur.child_by_field_name("name")
                if n:
                    variables.add(self._node_text(n, source_bytes)[:80])
            stack.extend(cur.children)
        return sorted(variables)


code_parser = CodeParserService()
