# Sample Code Review Report (Generated Format Reference)

- **Repository**: `benchmark/vulnerable_sample_repo`
- **Branch**: `main`
- **Analysis Mode**: Static Analysis (`Python-AST`, `Ruff`, `Bandit`, `Radon`, `Tree-sitter`, `Semgrep-PatternEngine`, `SecretRedactor`) + LangGraph Multi-Agent Verification
- **Note**: Run `POST /api/evaluation/run` or inspect **Analytics -> Run Controlled Benchmark** to generate live measured metrics on your machine.

## Sample Normalized Findings

| Severity | Method | Tool | Location | Finding |
|---|---|---|---|---|
| Critical | `static_analysis` | `SecretRedactor` | `auth_service.py:6` | Hardcoded secret detected (`GITHUB_TOKEN`) — value redacted |
| Critical | `static_analysis` | `Semgrep-PatternEngine` | `auth_service.py:19` | Potential SQL Injection via string formatting (`CWE-89`) |
| High | `static_analysis` | `Semgrep-PatternEngine` | `frontend_widget.tsx:4` | Cross-Site Scripting (XSS) sink via `dangerouslySetInnerHTML` (`CWE-79`) |
| High | `static_analysis` | `Semgrep-PatternEngine` | `frontend_widget.tsx:8` | Dynamic code execution via `eval()` (`CWE-95`) |
| Medium | `static_analysis` | `Python-AST` | `order_processor.py:4` | Mutable default argument `cart=[]` in `append_order_item` |
| Medium | `static_analysis` | `Python-AST` | `order_processor.py:14` | Unreachable code detected after `return` |
| Medium | `static_analysis` | `Python-AST` | `auth_service.py:32` | Bare `except:` clause catches system exits |
| Low | `ai_review` | `BugAnalysisAgent` | `auth_service.py:21` | Non-idiomatic `== None` comparison |

## Sample Unified Diff (Awaiting Explicit Human Approval)

```diff
--- a/auth_service.py
+++ b/auth_service.py
@@ -18,7 +18,7 @@
     query = f"SELECT id, password_hash FROM users WHERE username = '{username}'"
     cursor.execute(query)
     row = cursor.fetchone()
-    if row == None:
+    if row is None:
         return None
```
