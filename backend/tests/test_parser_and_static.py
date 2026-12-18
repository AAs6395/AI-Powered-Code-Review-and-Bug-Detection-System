"""Tests for AST/Tree-sitter code parsing and multi-tool static analysis."""

from pathlib import Path

from app.services.code_parser import code_parser
from app.services.language_registry import detect_language, get_language_matrix
from app.services.static_analyzer import static_analyzer


def test_language_registry_supports_py_js_ts():
    assert detect_language("main.py") == "python"
    assert detect_language("widget.tsx") == "typescript"
    assert detect_language("index.js") == "javascript"
    assert detect_language("README.md") is None
    matrix = get_language_matrix()
    names = {m["language"] for m in matrix}
    assert {"python", "javascript", "typescript", "java", "cpp"}.issubset(names)


def test_python_ast_chunking_extracts_functions_classes_and_calls():
    code = (
        "import os\n\n"
        "class AuthManager:\n"
        "    \"\"\"Handles auth.\"\"\"\n"
        "    def verify(self, token: str) -> bool:\n"
        "        return check_sig(token)\n\n"
        "def helper(x: int) -> int:\n"
        "    return x + 1\n"
    )
    parsed = code_parser.parse_file("auth.py", code, "python")
    names = {c.symbol_name: c for c in parsed.chunks}
    assert "AuthManager" in names
    assert "AuthManager.verify" in names
    assert "helper" in names
    assert "check_sig" in names["AuthManager.verify"].calls
    assert "os" in parsed.imports


def test_js_ts_tree_sitter_parsing():
    ts_code = (
        "import { useState } from 'react';\n"
        "export function fetchUsers(limit: number) {\n"
        "  return fetch('/api/users?limit=' + limit);\n"
        "}\n"
    )
    parsed = code_parser.parse_file("users.ts", ts_code, "typescript")
    assert any(c.symbol_name == "fetchUsers" for c in parsed.chunks)
    assert len(parsed.syntax_errors) == 0


def test_static_analyzer_detects_python_and_ts_issues(tmp_path: Path):
    py_file = tmp_path / "bad.py"
    py_code = (
        "import hashlib\n"
        "TOKEN = 'ghp_1234567890abcdefghijklmnopqrstuvwx'\n"
        "def add_item(x, items=[]):\n"
        "    try:\n"
        "        return hashlib.md5(x.encode()).hexdigest()\n"
        "        dead = 1\n"
        "    except:\n"
        "        return ''\n"
    )
    py_file.write_text(py_code, encoding="utf-8")

    ts_file = tmp_path / "xss.tsx"
    ts_code = "export function Bad({ h }: { h: string }) { return <div dangerouslySetInnerHTML={{ __html: h }} />; }\n"
    ts_file.write_text(ts_code, encoding="utf-8")

    report = static_analyzer.analyze_directory(
        tmp_path,
        [("bad.py", "python", py_code), ("xss.tsx", "typescript", ts_code)],
    )
    titles = " | ".join(f.title.lower() for f in report.findings)
    assert "secret" in titles
    assert "mutable default" in titles
    assert "unreachable" in titles
    assert "bare 'except:'" in titles
    assert "xss" in titles
    assert "Python-AST" in report.tools_executed
