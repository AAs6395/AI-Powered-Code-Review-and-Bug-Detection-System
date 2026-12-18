"""Multi-tool static code analysis engine normalizing findings across Python, JS, and TS."""

import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.security.secret_redactor import redact_secrets
from app.services.code_parser import code_parser
from app.services.language_registry import detect_language


@dataclass
class NormalizedFinding:
    """Common issue representation produced by all static analyzers and AI reviewers."""

    file_path: str
    line_number: int
    end_line: int
    title: str
    description: str
    severity: str  # Critical | High | Medium | Low | Informational
    category: str  # bug | security | code_quality | complexity | style | maintainability
    detection_method: str  # static_analysis | ai_review
    tool_name: str
    rule_id: str | None
    confidence: float
    explanation: str
    recommended_solution: str
    suggested_code_change: str | None = None
    cwe_id: str | None = None
    owasp_category: str | None = None
    is_secret_leak: bool = False
    redacted_snippet: str | None = None


@dataclass
class StaticAnalysisReport:
    """Aggregated static analysis output for a repository or snippet."""

    findings: list[NormalizedFinding]
    avg_complexity: float
    maintainability_index: float
    tools_executed: list[str]
    file_metrics: dict[str, dict[str, Any]]


SEMGREP_STYLE_RULES: list[dict[str, Any]] = [
    {
        "id": "CG-SEC-SQLI-PY",
        "languages": {"python"},
        "pattern": re.compile(
            r"(?i)(?:execute|executemany|raw)\(\s*(?:f['\"]|['\"].*%s|['\"].*\+)"
        ),
        "title": "Potential SQL Injection via string formatting",
        "severity": "Critical",
        "category": "security",
        "cwe": "CWE-89",
        "owasp": "A03:2021-Injection",
        "explanation": "Dynamic SQL built using f-strings, %, or + concatenation allows untrusted input to alter SQL query structure.",
        "solution": "Use parameterized queries (e.g., cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))).",
    },
    {
        "id": "CG-SEC-EVAL",
        "languages": {"python", "javascript", "typescript"},
        "pattern": re.compile(r"\b(?:eval|exec)\s*\("),
        "title": "Dynamic code execution via eval()/exec()",
        "severity": "High",
        "category": "security",
        "cwe": "CWE-95",
        "owasp": "A03:2021-Injection",
        "explanation": "Evaluating dynamic strings as code exposes the application to arbitrary code execution if input is tainted.",
        "solution": "Replace eval()/exec() with ast.literal_eval(), JSON.parse(), or explicit dispatch tables.",
    },
    {
        "id": "CG-SEC-CMD-INJ-JS",
        "languages": {"javascript", "typescript"},
        "pattern": re.compile(r"(?:child_process\.)?(?:exec|execSync)\s*\(\s*`[^`]*\$\{"),
        "title": "OS Command Injection via template string in exec()",
        "severity": "Critical",
        "category": "security",
        "cwe": "CWE-78",
        "owasp": "A03:2021-Injection",
        "explanation": "Interpolating variables into shell command strings enables arbitrary OS command execution.",
        "solution": "Use execFile() or spawn() with an explicit argument array and shell=false.",
    },
    {
        "id": "CG-SEC-XSS-JS",
        "languages": {"javascript", "typescript"},
        "pattern": re.compile(r"(?:dangerouslySetInnerHTML|\.innerHTML\s*=|document\.write\s*\()"),
        "title": "Cross-Site Scripting (XSS) sink detected",
        "severity": "High",
        "category": "security",
        "cwe": "CWE-79",
        "owasp": "A03:2021-Injection",
        "explanation": "Writing unescaped HTML directly into the DOM allows attacker-controlled scripts to execute.",
        "solution": "Use textContent, React JSX bindings, or sanitize HTML with DOMPurify before rendering.",
    },
    {
        "id": "CG-SEC-TLS-BYPASS",
        "languages": {"python", "javascript", "typescript"},
        "pattern": re.compile(r"(?:verify\s*=\s*False|rejectUnauthorized\s*:\s*false)"),
        "title": "TLS certificate verification disabled",
        "severity": "High",
        "category": "security",
        "cwe": "CWE-295",
        "owasp": "A02:2021-Cryptographic Failures",
        "explanation": "Disabling TLS certificate validation allows man-in-the-middle attackers to intercept traffic.",
        "solution": "Enable TLS verification (verify=True / rejectUnauthorized: true) and configure proper CA bundles.",
    },
    {
        "id": "CG-SEC-WEAK-HASH",
        "languages": {"python", "javascript", "typescript"},
        "pattern": re.compile(r"(?:hashlib\.(?:md5|sha1)\(|createHash\(\s*['\"](?:md5|sha1)['\"]\))"),
        "title": "Weak cryptographic hash algorithm (MD5/SHA-1)",
        "severity": "Medium",
        "category": "security",
        "cwe": "CWE-328",
        "owasp": "A02:2021-Cryptographic Failures",
        "explanation": "MD5 and SHA-1 are vulnerable to collision attacks and unsuitable for passwords or integrity verification.",
        "solution": "Use bcrypt/argon2 for passwords and SHA-256 or SHA-3 for cryptographic digests.",
    },
    {
        "id": "CG-SEC-PATH-TRAVERSAL",
        "languages": {"python", "javascript", "typescript"},
        "pattern": re.compile(r"(?:open|readFile|readFileSync|sendFile)\s*\([^)]*(?:req\.|request\.|user_path|filename)"),
        "title": "Potential unsafe file path handling",
        "severity": "Medium",
        "category": "security",
        "cwe": "CWE-22",
        "owasp": "A01:2021-Broken Access Control",
        "explanation": "Directly passing user-supplied filenames to file system APIs can lead to path traversal.",
        "solution": "Resolve the canonical path and verify it stays within the intended base directory.",
    },
]


class StaticAnalyzerService:
    """Orchestrates Ruff, Bandit, Radon, Python AST, Tree-sitter, ESLint, and Semgrep rules."""

    def _tool_bin(self, name: str) -> str | None:
        venv_bin = Path(sys.executable).parent / (f"{name}.exe" if sys.platform == "win32" else name)
        if venv_bin.exists():
            return str(venv_bin)
        return shutil.which(name)

    def analyze_directory(self, repo_path: Path, files: list[tuple[str, str, str]]) -> StaticAnalysisReport:
        """Run all supported static analyzers on a repository directory.

        Args:
            repo_path: Root directory of the checked-out repository.
            files: List of (relative_path, language, content) tuples.
        """
        findings: list[NormalizedFinding] = []
        tools_executed: list[str] = ["CodeGuard-PatternRules", "SecretRedactor"]
        complexities: list[float] = []
        mi_scores: list[float] = []
        file_metrics: dict[str, dict[str, Any]] = {}

        py_files = [(p, c) for p, lang, c in files if lang == "python"]
        js_ts_files = [(p, lang, c) for p, lang, c in files if lang in ("javascript", "typescript")]

        # 1. Per-file AST, duplicate detection, secrets, and Semgrep-style pattern rules
        ast_hashes: dict[str, list[tuple[str, str, int]]] = {}
        for rel_path, lang, content in files:
            findings.extend(self._scan_secrets_and_patterns(rel_path, lang, content))
            if lang == "python":
                py_ast_findings, hashes = self._analyze_python_ast(rel_path, content)
                findings.extend(py_ast_findings)
                for h, sym, line_no in hashes:
                    ast_hashes.setdefault(h, []).append((rel_path, sym, line_no))
            elif lang in ("javascript", "typescript"):
                js_findings, js_cc = self._analyze_js_ts_tree_sitter(rel_path, lang, content)
                findings.extend(js_findings)
                complexities.extend(js_cc)
                file_metrics[rel_path] = {
                    "avg_complexity": round(sum(js_cc) / len(js_cc), 2) if js_cc else 1.0,
                    "maintainability_index": max(40.0, 100.0 - (sum(js_cc) * 1.5)),
                }

        # Duplicate function code detection across Python AST hashes
        for _h, occs in ast_hashes.items():
            if len(occs) > 1:
                first = occs[0]
                for dup in occs[1:]:
                    findings.append(
                        NormalizedFinding(
                            file_path=dup[0],
                            line_number=dup[2],
                            end_line=dup[2],
                            title=f"Duplicate function logic detected ('{dup[1]}')",
                            description=f"Function '{dup[1]}' has structurally identical AST logic to '{first[1]}' in {first[0]}:{first[2]}.",
                            severity="Low",
                            category="code_quality",
                            detection_method="static_analysis",
                            tool_name="Python-AST",
                            rule_id="CG-AST-DUP",
                            confidence=0.92,
                            explanation="Duplicated logic increases maintenance cost and risk of inconsistent bug fixes.",
                            recommended_solution="Extract the shared logic into a reusable helper function.",
                        )
                    )

        # 2. Python tools: Ruff, Bandit, Radon, optional Semgrep CLI
        if py_files:
            tools_executed.append("Python-AST")
            ruff_findings = self._run_ruff(repo_path)
            if ruff_findings is not None:
                tools_executed.append("Ruff")
                findings.extend(ruff_findings)

            bandit_findings = self._run_bandit(repo_path)
            if bandit_findings is not None:
                tools_executed.append("Bandit")
                findings.extend(bandit_findings)

            radon_findings, py_cc, py_mi, py_file_metrics = self._run_radon(repo_path, py_files)
            tools_executed.append("Radon")
            findings.extend(radon_findings)
            complexities.extend(py_cc)
            mi_scores.extend(py_mi)
            file_metrics.update(py_file_metrics)

        # 3. JS/TS ESLint
        if js_ts_files:
            tools_executed.append("Tree-sitter")
            eslint_findings = self._run_eslint(repo_path, [p for p, _, _ in js_ts_files])
            if eslint_findings is not None:
                tools_executed.append("ESLint")
                findings.extend(eslint_findings)

        # 4. Optional Semgrep CLI if binary is installed
        semgrep_findings = self._run_semgrep_cli(repo_path)
        if semgrep_findings is not None:
            tools_executed.append("Semgrep")
            findings.extend(semgrep_findings)

        avg_cc = round(sum(complexities) / len(complexities), 2) if complexities else 1.0
        avg_mi = round(sum(mi_scores) / len(mi_scores), 2) if mi_scores else 85.0

        return StaticAnalysisReport(
            findings=self._deduplicate_findings(findings),
            avg_complexity=avg_cc,
            maintainability_index=avg_mi,
            tools_executed=sorted(set(tools_executed)),
            file_metrics=file_metrics,
        )

    def analyze_text(self, file_path: str, content: str) -> list[NormalizedFinding]:
        """Lightweight static analysis for an individual snippet or PR diff."""
        lang = detect_language(file_path) or "python"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            target = tmp_root / Path(file_path).name
            target.write_text(content, encoding="utf-8")
            report = self.analyze_directory(tmp_root, [(target.name, lang, content)])
            for f in report.findings:
                f.file_path = file_path
            return report.findings

    def _scan_secrets_and_patterns(
        self, rel_path: str, lang: str, content: str
    ) -> list[NormalizedFinding]:
        findings: list[NormalizedFinding] = []
        lines = content.splitlines()

        redacted_full, secret_matches = redact_secrets(content)
        redacted_lines = redacted_full.splitlines()
        for m in secret_matches:
            snippet = (
                redacted_lines[m.line_number - 1].strip()
                if 0 < m.line_number <= len(redacted_lines)
                else "[REDACTED]"
            )
            findings.append(
                NormalizedFinding(
                    file_path=rel_path,
                    line_number=m.line_number,
                    end_line=m.line_number,
                    title=f"Hardcoded secret detected ({m.secret_type})",
                    description=f"Potential {m.secret_type} secret found at line {m.line_number}. Value has been redacted.",
                    severity="Critical",
                    category="security",
                    detection_method="static_analysis",
                    tool_name="SecretRedactor",
                    rule_id=f"CG-SECRET-{m.secret_type}",
                    confidence=0.95,
                    explanation="Committed credentials can be extracted from source history and abused for unauthorized access.",
                    recommended_solution="Revoke the exposed credential immediately and load secrets via environment variables or a secret manager.",
                    cwe_id="CWE-798",
                    owasp_category="A07:2021-Identification and Authentication Failures",
                    is_secret_leak=True,
                    redacted_snippet=snippet,
                )
            )

        for rule in SEMGREP_STYLE_RULES:
            if lang not in rule["languages"]:
                continue
            for idx, line in enumerate(lines, start=1):
                if rule["pattern"].search(line):
                    safe_line, _ = redact_secrets(line.strip())
                    findings.append(
                        NormalizedFinding(
                            file_path=rel_path,
                            line_number=idx,
                            end_line=idx,
                            title=rule["title"],
                            description=f"{rule['title']} at {rel_path}:{idx}.",
                            severity=rule["severity"],
                            category=rule["category"],
                            detection_method="static_analysis",
                            tool_name="Semgrep-PatternEngine",
                            rule_id=rule["id"],
                            confidence=0.88,
                            explanation=rule["explanation"],
                            recommended_solution=rule["solution"],
                            cwe_id=rule["cwe"],
                            owasp_category=rule["owasp"],
                            redacted_snippet=safe_line,
                        )
                    )
        return findings

    def _analyze_python_ast(
        self, rel_path: str, content: str
    ) -> tuple[list[NormalizedFinding], list[tuple[str, str, int]]]:
        findings: list[NormalizedFinding] = []
        hashes: list[tuple[str, str, int]] = []

        try:
            tree = ast.parse(content, filename=rel_path)
        except SyntaxError as exc:
            findings.append(
                NormalizedFinding(
                    file_path=rel_path,
                    line_number=exc.lineno or 1,
                    end_line=exc.lineno or 1,
                    title="Python syntax error",
                    description=f"SyntaxError: {exc.msg}",
                    severity="Critical",
                    category="bug",
                    detection_method="static_analysis",
                    tool_name="Python-AST",
                    rule_id="CG-PY-SYNTAX",
                    confidence=1.0,
                    explanation="Invalid Python syntax prevents the module from compiling or executing.",
                    recommended_solution="Fix the syntax error near the reported line and column.",
                )
            )
            return findings, hashes

        for node in ast.walk(tree):
            # Mutable default arguments
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for default in list(node.args.defaults) + [
                    d for d in node.args.kw_defaults if d is not None
                ]:
                    if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                        findings.append(
                            NormalizedFinding(
                                file_path=rel_path,
                                line_number=node.lineno,
                                end_line=node.lineno,
                                title=f"Mutable default argument in '{node.name}'",
                                description=f"Function '{node.name}' uses a mutable default argument ({type(default).__name__}), which persists across calls.",
                                severity="Medium",
                                category="bug",
                                detection_method="static_analysis",
                                tool_name="Python-AST",
                                rule_id="CG-PY-MUTABLE-DEFAULT",
                                confidence=0.98,
                                explanation="Python evaluates default arguments once at function definition time, causing shared state bugs across calls.",
                                recommended_solution="Use None as the default value and initialize the mutable object inside the function body.",
                            )
                        )

                # Unreachable code after return/raise/break/continue across all nested blocks
                self._check_unreachable_in_tree(node, rel_path, findings)

                # Structural hash for duplicate function detection (>= 4 statements)
                if len(node.body) >= 4:
                    body_dump = ast.dump(ast.Module(body=node.body, type_ignores=[]), annotate_fields=False)
                    digest = hashlib.sha256(body_dump.encode("utf-8")).hexdigest()
                    hashes.append((digest, node.name, node.lineno))

            # Bare except or silent except Exception: pass
            elif isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    findings.append(
                        NormalizedFinding(
                            file_path=rel_path,
                            line_number=node.lineno,
                            end_line=node.lineno,
                            title="Bare 'except:' clause catches system exits",
                            description="Bare except catches KeyboardInterrupt and SystemExit alongside application errors.",
                            severity="Medium",
                            category="code_quality",
                            detection_method="static_analysis",
                            tool_name="Python-AST",
                            rule_id="CG-PY-BARE-EXCEPT",
                            confidence=0.97,
                            explanation="Catching BaseException hides critical termination signals and masks unexpected bugs.",
                            recommended_solution="Catch specific exception classes (e.g., except ValueError as exc:) and log or handle them.",
                        )
                    )
                elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    findings.append(
                        NormalizedFinding(
                            file_path=rel_path,
                            line_number=node.lineno,
                            end_line=node.lineno,
                            title="Silent exception swallowing ('except ...: pass')",
                            description="Exception is caught and silently ignored without logging or fallback.",
                            severity="Medium",
                            category="bug",
                            detection_method="static_analysis",
                            tool_name="Python-AST",
                            rule_id="CG-PY-SILENT-EXCEPT",
                            confidence=0.93,
                            explanation="Swallowing exceptions conceals root causes and leads to corrupted downstream state.",
                            recommended_solution="Log the exception with context or re-raise a domain-specific error.",
                        )
                    )

        return findings, hashes

    def _check_unreachable_in_tree(
        self, root: ast.AST, rel_path: str, findings: list[NormalizedFinding]
    ) -> None:
        for child in ast.walk(root):
            for attr in ("body", "orelse", "finalbody"):
                suite = getattr(child, attr, None)
                if isinstance(suite, list) and len(suite) > 1:
                    self._check_unreachable_statements(suite, rel_path, findings)

    def _check_unreachable_statements(
        self, stmts: list[Any], rel_path: str, findings: list[NormalizedFinding]
    ) -> None:
        terminators = (ast.Return, ast.Raise, ast.Break, ast.Continue)
        for idx, stmt in enumerate(stmts[:-1]):
            if isinstance(stmt, terminators):
                next_stmt = stmts[idx + 1]
                findings.append(
                    NormalizedFinding(
                        file_path=rel_path,
                        line_number=next_stmt.lineno,
                        end_line=getattr(next_stmt, "end_lineno", next_stmt.lineno) or next_stmt.lineno,
                        title="Unreachable code detected",
                        description=f"Statement on line {next_stmt.lineno} follows a control-flow terminator and will never execute.",
                        severity="Medium",
                        category="bug",
                        detection_method="static_analysis",
                        tool_name="Python-AST",
                        rule_id="CG-PY-UNREACHABLE",
                        confidence=0.99,
                        explanation="Dead code after return/raise/break/continue indicates a logic mistake or leftover code.",
                        recommended_solution="Remove the unreachable statement or correct the control-flow condition.",
                    )
                )
                break

    def _analyze_js_ts_tree_sitter(
        self, rel_path: str, lang: str, content: str
    ) -> tuple[list[NormalizedFinding], list[float]]:
        findings: list[NormalizedFinding] = []
        complexities: list[float] = []

        parsed = code_parser.parse_file(rel_path, content, lang)
        for err in parsed.syntax_errors:
            findings.append(
                NormalizedFinding(
                    file_path=rel_path,
                    line_number=err["line"],
                    end_line=err["line"],
                    title=f"{lang.title()} syntax error",
                    description=err["message"],
                    severity="Critical",
                    category="bug",
                    detection_method="static_analysis",
                    tool_name="Tree-sitter",
                    rule_id="CG-TS-SYNTAX",
                    confidence=0.95,
                    explanation="Syntax errors prevent compilation/bundling and runtime execution.",
                    recommended_solution="Fix the syntax error at the indicated line.",
                )
            )

        branch_tokens = re.compile(r"\b(if|else\s+if|for|while|case|catch)\b|\?\s*[^:]+\s*:|&&|\|\|")
        for chunk in parsed.chunks:
            if chunk.symbol_type in ("function", "method"):
                cc = 1 + len(branch_tokens.findall(chunk.chunk_text))
                complexities.append(float(cc))
                if cc > 10:
                    findings.append(
                        NormalizedFinding(
                            file_path=rel_path,
                            line_number=chunk.start_line,
                            end_line=chunk.end_line,
                            title=f"High cyclomatic complexity ({cc}) in '{chunk.symbol_name}'",
                            description=f"Function '{chunk.symbol_name}' has cyclomatic complexity {cc} (threshold: 10).",
                            severity="High" if cc > 15 else "Medium",
                            category="complexity",
                            detection_method="static_analysis",
                            tool_name="Tree-sitter",
                            rule_id="CG-TS-COMPLEXITY",
                            confidence=0.9,
                            explanation="High branching density makes functions harder to test and maintain.",
                            recommended_solution="Decompose into smaller single-purpose functions with early returns.",
                        )
                    )

        return findings, complexities

    def _run_ruff(self, repo_path: Path) -> list[NormalizedFinding] | None:
        ruff_bin = self._tool_bin("ruff")
        if not ruff_bin:
            return None
        try:
            proc = subprocess.run(
                [ruff_bin, "check", "--output-format", "json", "--no-fix", "."],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if not proc.stdout.strip():
                return []
            items = json.loads(proc.stdout)
        except Exception:
            return None

        findings: list[NormalizedFinding] = []
        for item in items:
            code = item.get("code") or "RUFF"
            msg = item.get("message", "Lint issue")
            filename = item.get("filename", "")
            try:
                rel = Path(filename).resolve().relative_to(repo_path.resolve()).as_posix()
            except Exception:
                rel = filename
            loc = item.get("location") or {}
            line_no = int(loc.get("row", 1))
            severity = "High" if code.startswith(("E9", "F82")) else ("Medium" if code.startswith(("F", "B")) else "Low")
            category = "bug" if code.startswith(("F82", "E9", "B")) else ("style" if code.startswith("N") else "code_quality")
            findings.append(
                NormalizedFinding(
                    file_path=rel,
                    line_number=line_no,
                    end_line=int((item.get("end_location") or {}).get("row", line_no)),
                    title=f"Ruff [{code}]: {msg[:120]}",
                    description=msg,
                    severity=severity,
                    category=category,
                    detection_method="static_analysis",
                    tool_name="Ruff",
                    rule_id=code,
                    confidence=0.96,
                    explanation=f"Detected deterministically by Ruff rule {code}.",
                    recommended_solution=(item.get("fix") or {}).get("message") or "Refactor code to satisfy Ruff lint rule.",
                )
            )
        return findings

    def _run_bandit(self, repo_path: Path) -> list[NormalizedFinding] | None:
        bandit_bin = self._tool_bin("bandit")
        if not bandit_bin:
            return None
        try:
            proc = subprocess.run(
                [bandit_bin, "-r", ".", "-f", "json", "-q"],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            if not proc.stdout.strip():
                return []
            data = json.loads(proc.stdout)
        except Exception:
            return None

        sev_map = {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low"}
        conf_map = {"HIGH": 0.95, "MEDIUM": 0.78, "LOW": 0.55}
        findings: list[NormalizedFinding] = []
        for res in data.get("results", []):
            fname = res.get("filename", "").lstrip("./\\").replace("\\", "/")
            snippet, _ = redact_secrets(res.get("code", ""))
            issue_text, _ = redact_secrets(res.get("issue_text", "Bandit security finding"))
            cwe = res.get("issue_cwe", {}).get("id")
            findings.append(
                NormalizedFinding(
                    file_path=fname,
                    line_number=int(res.get("line_number", 1)),
                    end_line=int(res.get("end_col_offset", res.get("line_number", 1))),
                    title=f"Bandit [{res.get('test_id')}]: {issue_text[:120]}",
                    description=issue_text,
                    severity=sev_map.get(str(res.get("issue_severity", "MEDIUM")).upper(), "Medium"),
                    category="security",
                    detection_method="static_analysis",
                    tool_name="Bandit",
                    rule_id=res.get("test_id"),
                    confidence=conf_map.get(str(res.get("issue_confidence", "MEDIUM")).upper(), 0.8),
                    explanation=f"Bandit security rule {res.get('test_id')} ({res.get('test_name')}).",
                    recommended_solution=res.get("more_info") or "Apply secure coding pattern recommended for this CWE.",
                    cwe_id=f"CWE-{cwe}" if cwe else None,
                    owasp_category="Security Weakness",
                    redacted_snippet=snippet,
                )
            )
        return findings

    def _run_radon(
        self, repo_path: Path, py_files: list[tuple[str, str]]
    ) -> tuple[list[NormalizedFinding], list[float], list[float], dict[str, dict[str, Any]]]:
        findings: list[NormalizedFinding] = []
        complexities: list[float] = []
        mi_scores: list[float] = []
        metrics: dict[str, dict[str, Any]] = {}

        try:
            from radon.complexity import cc_visit
            from radon.metrics import mi_visit
        except ImportError:
            return findings, complexities, mi_scores, metrics

        for rel_path, content in py_files:
            file_ccs: list[float] = []
            try:
                blocks = cc_visit(content)
                for b in blocks:
                    cc = float(b.complexity)
                    file_ccs.append(cc)
                    complexities.append(cc)
                    if cc > 10:
                        findings.append(
                            NormalizedFinding(
                                file_path=rel_path,
                                line_number=b.lineno,
                                end_line=getattr(b, "endline", b.lineno),
                                title=f"High cyclomatic complexity ({int(cc)}) in '{b.name}'",
                                description=f"Block '{b.name}' has cyclomatic complexity {int(cc)} (rank {b.letter if hasattr(b, 'letter') else ''}).",
                                severity="High" if cc > 15 else "Medium",
                                category="complexity",
                                detection_method="static_analysis",
                                tool_name="Radon",
                                rule_id="CG-RADON-CC",
                                confidence=0.95,
                                explanation="Complex functions with many execution paths are error-prone and difficult to test thoroughly.",
                                recommended_solution="Refactor into smaller helper functions and reduce nested conditionals.",
                            )
                        )
            except Exception:
                pass

            try:
                mi = float(mi_visit(content, multi=True))
                mi_scores.append(mi)
                if mi < 50:
                    findings.append(
                        NormalizedFinding(
                            file_path=rel_path,
                            line_number=1,
                            end_line=1,
                            title=f"Low Maintainability Index ({mi:.1f})",
                            description=f"Module '{rel_path}' has a Radon Maintainability Index of {mi:.1f} (< 50 threshold).",
                            severity="Low",
                            category="maintainability",
                            detection_method="static_analysis",
                            tool_name="Radon",
                            rule_id="CG-RADON-MI",
                            confidence=0.9,
                            explanation="Low maintainability index indicates high volume, complexity, or sparse structure.",
                            recommended_solution="Split large modules, reduce complexity, and add clear docstrings.",
                        )
                    )
            except Exception:
                mi = 80.0

            metrics[rel_path] = {
                "avg_complexity": round(sum(file_ccs) / len(file_ccs), 2) if file_ccs else 1.0,
                "maintainability_index": round(mi, 2),
            }

        return findings, complexities, mi_scores, metrics

    def _run_eslint(
        self, repo_path: Path, js_rel_paths: list[str]
    ) -> list[NormalizedFinding] | None:
        # Look for frontend's installed eslint binary or global eslint
        project_root = Path(__file__).resolve().parents[3]
        local_eslint = project_root / "frontend" / "node_modules" / ".bin" / (
            "eslint.cmd" if sys.platform == "win32" else "eslint"
        )
        eslint_bin = str(local_eslint) if local_eslint.exists() else shutil.which("eslint")
        if not eslint_bin or not js_rel_paths:
            return None

        config_path = repo_path / ".codeguard.eslint.config.mjs"
        try:
            config_path.write_text(
                "export default [{ rules: { 'no-unused-vars': 'warn', 'no-undef': 'error', 'no-eval': 'error', 'eqeqeq': 'warn', 'no-unreachable': 'error' } }];\n",
                encoding="utf-8",
            )
            targets = [p for p in js_rel_paths if p.endswith((".js", ".jsx", ".mjs", ".cjs"))][:40]
            if not targets:
                return []
            proc = subprocess.run(
                [eslint_bin, "--config", str(config_path), "--format", "json", *targets],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if not proc.stdout.strip():
                return []
            data = json.loads(proc.stdout)
        except Exception:
            return None
        finally:
            if config_path.exists():
                config_path.unlink(missing_ok=True)

        findings: list[NormalizedFinding] = []
        for file_res in data:
            raw_path = file_res.get("filePath", "")
            try:
                rel = Path(raw_path).resolve().relative_to(repo_path.resolve()).as_posix()
            except Exception:
                rel = raw_path
            for msg in file_res.get("messages", []):
                rule_id = msg.get("ruleId") or "eslint"
                sev = "High" if msg.get("severity") == 2 else "Low"
                findings.append(
                    NormalizedFinding(
                        file_path=rel,
                        line_number=int(msg.get("line") or 1),
                        end_line=int(msg.get("endLine") or msg.get("line") or 1),
                        title=f"ESLint [{rule_id}]: {msg.get('message', '')[:120]}",
                        description=msg.get("message", "ESLint diagnostic"),
                        severity=sev,
                        category="bug" if rule_id in ("no-undef", "no-unreachable", "no-eval") else "code_quality",
                        detection_method="static_analysis",
                        tool_name="ESLint",
                        rule_id=str(rule_id),
                        confidence=0.92,
                        explanation=f"Reported by ESLint rule '{rule_id}'.",
                        recommended_solution="Update JavaScript/TypeScript code to comply with the ESLint rule.",
                    )
                )
        return findings

    def _run_semgrep_cli(self, repo_path: Path) -> list[NormalizedFinding] | None:
        semgrep_bin = self._tool_bin("semgrep")
        if not semgrep_bin:
            return None
        try:
            proc = subprocess.run(
                [semgrep_bin, "--config", "auto", "--json", "--quiet", "."],
                cwd=str(repo_path),
                capture_output=True,
                text=True,
                timeout=45,
                check=False,
            )
            if not proc.stdout.strip():
                return []
            data = json.loads(proc.stdout)
        except Exception:
            return None

        findings: list[NormalizedFinding] = []
        for r in data.get("results", []):
            extra = r.get("extra", {})
            sev_raw = str(extra.get("severity", "WARNING")).upper()
            sev = "High" if sev_raw == "ERROR" else ("Medium" if sev_raw == "WARNING" else "Low")
            findings.append(
                NormalizedFinding(
                    file_path=r.get("path", ""),
                    line_number=int(r.get("start", {}).get("line", 1)),
                    end_line=int(r.get("end", {}).get("line", 1)),
                    title=f"Semgrep [{r.get('check_id', 'rule')}]: {extra.get('message', '')[:100]}",
                    description=extra.get("message", ""),
                    severity=sev,
                    category="security",
                    detection_method="static_analysis",
                    tool_name="Semgrep",
                    rule_id=r.get("check_id"),
                    confidence=0.9,
                    explanation=extra.get("message", ""),
                    recommended_solution="Follow Semgrep remediation guidance for this rule.",
                )
            )
        return findings

    @staticmethod
    def _deduplicate_findings(findings: list[NormalizedFinding]) -> list[NormalizedFinding]:
        seen: set[tuple[str, int, str]] = set()
        unique: list[NormalizedFinding] = []
        for f in findings:
            key = (f.file_path, f.line_number, f.title)
            if key not in seen:
                seen.add(key)
                unique.append(f)
        return unique


static_analyzer = StaticAnalyzerService()
