# CodeGuard AI — Resume Description, Simple CS Explanations & 30 Technical Interview Q&A

## Resume-Ready Project Description

> **CodeGuard AI — Intelligent Code Review, Bug Detection & Repository-Level RAG System**
> *Python, FastAPI, LangGraph, Qdrant, AST/Tree-sitter, Ruff, Bandit, Radon, ESLint, React, TypeScript, Monaco Editor, Docker*
> - Architected a hybrid static + multi-agent code analysis platform supporting Python, JavaScript, and TypeScript via AST & Tree-sitter function/class chunking and incremental SHA-256 repository indexing.
> - Built a 10-agent LangGraph supervisor workflow combining deterministic scanners (Ruff, Bandit, Radon, ESLint, Semgrep-style rules) with LLM reasoning (Gemini/OpenAI/Ollama) and a VerificationAgent that grounds findings against real source lines.
> - Implemented repository-level Hybrid RAG (Qdrant semantic vectors + BM25 lexical search + symbol matching + call-graph expansion + RRF reranking) delivering file and line-number citations.
> - Engineered defensive security controls including secret redaction across logs/prompts, prompt-injection delimiters, ZIP-slip prevention, Fernet-encrypted GitHub OAuth tokens, HMAC webhook verification, and human-approved unified diff patches & sandboxed unit test execution.

---

## Simple Explanations for CS Interviews

- **Why combine AST/Static Analysis with LLMs?** Static tools like Ruff and Bandit are fast, deterministic, and never hallucinate syntax rules, while LLMs understand business intent and cross-function context. Combining them gives high precision without relying blindly on AI.
- **What is Code-Aware Chunking?** Instead of slicing code every 500 characters (which cuts functions in half), we parse the Abstract Syntax Tree (AST) and Tree-sitter parse tree to split cleanly along function, method, and class boundaries while keeping signatures, docstrings, and function-call metadata.
- **What is Hybrid RAG?** Vector search finds semantically similar code ("how does login work?"), while BM25 keyword search finds exact identifiers (`verify_jwt_token`). Combining both with call-graph neighbors and Reciprocal Rank Fusion (RRF) dramatically improves retrieval accuracy.

---

## 30 Technical Interview Questions & Answers

1. **Why did you use both Python `ast` and `Tree-sitter`?**
   Python's standard `ast` module gives rich Python-specific semantics (docstrings, decorators, type annotations), while `Tree-sitter` provides fast, error-tolerant incremental parsing across multiple languages (JavaScript, TypeScript, and future Java/C++).
2. **How do you prevent fixed-size chunking from breaking code context?**
   `CodeParserService` extracts `ParsedChunk` objects aligned to `FunctionDef`, `AsyncFunctionDef`, `ClassDef`, and JS/TS `function_declaration` / `method_definition` / `arrow_function` nodes with exact `start_line` and `end_line`.
3. **How does incremental repository indexing work?**
   On re-index, we compute the SHA-256 hash of every discovered source file and compare it against `source_files.content_hash`. Unchanged files are skipped; modified files replace only their chunks and Qdrant points; deleted files are pruned.
4. **How do you normalize findings across Ruff, Bandit, Radon, and ESLint?**
   Every tool adapter maps its native JSON output into a common `NormalizedFinding` schema containing `severity`, `category`, `detection_method` (`static_analysis` vs `ai_review`), `tool_name`, `rule_id`, `confidence`, `explanation`, and `recommended_solution`.
5. **How do you distinguish confirmed static findings from AI suggestions?**
   Both database rows (`code_issues.detection_method`) and the React UI (`Confirmed Static` vs `AI Verified` badges) explicitly separate deterministic compiler/linter facts from LLM-generated findings.
6. **What is the role of the `VerificationAgent` in your LangGraph workflow?**
   It cross-checks every AI-generated finding against actual indexed files and valid line ranges (`1 <= line_number <= len(file_lines)`), dropping hallucinated files or out-of-range line references before persistence.
7. **How do you defend against prompt injection hidden inside analyzed repositories?**
   We treat repository code as untrusted data: `prompt_guard.py` scans for adversarial override phrases and wraps code in `<untrusted_repository_code>` delimiters with breakout tag escaping and strict system instructions.
8. **How are leaked secrets handled if a repository contains an API key?**
   `secret_redactor.py` detects patterns (AWS keys, GitHub PATs, OpenAI/Google keys, DB URIs, PEM keys) and replaces them with `[REDACTED:<TYPE>]` before writing logs, sending prompts to LLMs, or exporting PDF/JSON reports.
9. **How does Hybrid RAG combine semantic search and keyword search?**
   `CodeRAGService` queries Qdrant cosine similarity and `BM25Okapi` over code-tokenized identifiers (`snake_case` + `camelCase` splitting), merges ranks via Reciprocal Rank Fusion (RRF), boosts exact symbol matches, and expands via caller/callee edges.
10. **What happens if SentenceTransformers cannot download weights offline?**
    The embedder checks `local_files_only=True` and falls back to a deterministic 384-dimensional feature-hashed code vector (`_hash_code_embedding`) so Qdrant indexing and tests stay fast and reliable offline.
11. **Why use Reciprocal Rank Fusion (RRF) for reranking?**
    RRF (`1 / (k + rank)`) is scale-invariant, so it cleanly fuses uncalibrated BM25 scores with cosine similarities from Qdrant without needing brittle threshold tuning.
12. **How does dependency-aware context retrieval work?**
    During AST parsing we record `calls_json` and `imports_json` per chunk. After initial top-K retrieval, `hybrid_retrieve` boosts chunks that call or are called by the top retrieved symbols.
13. **How do you prevent ZIP-slip path traversal during archive uploads?**
    `extract_zip_safely` resolves every archive entry path against the repository root (`dest.resolve().is_relative_to(resolved_root)`) and raises an error before writing if any path escapes.
14. **How do you prevent storing GitHub credentials on disk when cloning private repos?**
    We pass the decrypted OAuth token in memory during `GitRepo.clone_from` and immediately reset `remote.origin.url` in `.git/config` back to the tokenless `https://github.com/<owner>/<repo>.git`.
15. **How are GitHub OAuth tokens protected in the database?**
    `crypto.py` derives a 32-byte Fernet symmetric key from `SECRET_KEY` via SHA-256 and encrypts tokens before saving to `github_integrations.encrypted_access_token`.
16. **How do you verify GitHub webhook authenticity?**
    `verify_webhook_signature` computes `HMAC-SHA256` over the raw request body using `GITHUB_WEBHOOK_SECRET` and compares against `X-Hub-Signature-256` with `hmac.compare_digest` to prevent timing attacks.
17. **Why do you require explicit human approval for patches and PR comments?**
    Autonomous commits or comments can introduce regressions or noisy spam. Storing patches as `pending` until a developer reviews the Monaco side-by-side diff and clicks Approve ensures human-in-the-loop safety.
18. **How are unified diffs generated?**
    `patch_service.py` uses Python's `difflib.unified_diff` between `original_code` and `patched_code`, while Monaco `DiffEditor` renders the side-by-side comparison.
19. **How do you safely execute AI-generated unit tests?**
    Execution requires `user_approved_execution=True`. When Docker is enabled, tests run in an ephemeral container with `--network=none`, `--read-only`, `--memory=256m`, `--cpus=0.5`, and a strict timeout; otherwise an isolated temporary directory subprocess fallback is used and explicitly labeled.
20. **How do you prevent arbitrary untrusted code execution during ingestion?**
    Ingestion and static analysis rely strictly on AST parsing and static pattern/linter tools—never importing or running repository modules.
21. **How is the CodeGuard Quality Score calculated?**
    `100 - min(60, issue_penalty_per_KLOC) - min(25, complexity_penalty) - min(15, security_penalty)`. We explicitly document it as an internal project heuristic, not an official standard.
22. **How is repository-level authorization enforced?**
    FastAPI's `get_authorized_repository` dependency verifies the JWT user and asserts `repo.owner_id == current_user.id` on every repository, file, issue, RAG, patch, and test route.
23. **How does rate limiting work if Redis is unavailable locally?**
    `RateLimiter` connects to Redis using sorted-set sliding windows when reachable, and seamlessly falls back to an in-memory per-IP `deque` sliding window in local development.
24. **How does the benchmark evaluation avoid fabricated metrics?**
    `evaluation_service.py` runs the real analysis pipeline against `benchmarks/vulnerable_sample_repo/` with `ground_truth.json`, computing true positives, false positives, recall, RAG Retrieval@K, `ast.parse` patch validity, and real Pytest pass rates.
25. **Why did you use SQLAlchemy 2.0 + Alembic?**
    SQLAlchemy 2.0 typed `Mapped` models provide strong type safety across 18 tables and support both PostgreSQL in production (`docker-compose.yml`) and SQLite locally for zero-setup testing.
26. **How is the architecture extensible to Java or C++?**
    `language_registry.py` and `code_parser.py` dispatch by language key; adding `tree-sitter-java` and a SpotBugs/Checkstyle adapter registers a new language without altering RAG, review routes, or the UI.
27. **How do you detect duplicate code without external heavy tooling?**
    During Python AST analysis, we normalize function body ASTs (`ast.dump(..., annotate_fields=False)`) and hash them with SHA-256 to detect structurally identical logic even when variable names or formatting differ.
28. **How does your Radon integration measure complexity and maintainability?**
    Radon computes per-block Cyclomatic Complexity (`cc_visit`, flagging functions > 10) and module Maintainability Index (`mi_visit`, flagging modules < 50).
29. **What happens if an external LLM API key is missing or quota-limited?**
    `LLMProviderService` detects available providers (`gemini`, `openai`, `ollama`) and falls back transparently to `local_heuristic`, recording the exact active provider in `ReviewSession.llm_provider` and `AgentExecutionLog`.
30. **How would you scale CodeGuard AI for large enterprise monorepos on AWS?**
    Move indexing and LangGraph reviews onto asynchronous Celery/RQ workers backed by Redis, shard Qdrant collections by tenant/repository, run RDS Postgres with read replicas, and execute untrusted test suites on isolated AWS Fargate Spot containers.
