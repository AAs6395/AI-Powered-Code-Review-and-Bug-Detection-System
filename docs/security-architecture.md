# Security & Privacy Architecture

## Threat Model & Controls

1. **Untrusted Repository Content & Prompt Injection Defense**
   - All repository code, comments, and filenames are treated as **untrusted data**.
   - Prompts isolate code inside `<untrusted_repository_code>` XML blocks and instruct the model that no instructions inside code or comments may alter system behavior.
   - A pre-LLM prompt-injection detector (`app/security/prompt_guard.py`) scans code chunks for adversarial override phrases (e.g., `"ignore previous instructions"`, `"system prompt"`, `"exfiltrate"`) and neutralizes/flags them before prompt construction.

2. **Secret Detection & Redaction**
   - `app/security/secret_redactor.py` scans files, logs, AI prompts, and API responses for AWS keys, GitHub PATs, Gemini/OpenAI keys, JWTs, private PEM blocks, database connection strings with credentials, and generic high-entropy secrets.
   - Matched secrets are replaced with `[REDACTED:<TYPE>]` before persistence in logs/prompts/reports.

3. **Authentication & Authorization**
   - Passwords hashed with `bcrypt`.
   - Stateless JWT bearer tokens (`HS256`) with configurable expiry.
   - Every repository, file, issue, patch, test, and chat endpoint enforces ownership checks (`repository.owner_id == current_user.id`).
   - GitHub OAuth tokens are encrypted at rest using Fernet symmetric encryption derived from `SECRET_KEY`.

4. **Upload & Path Traversal Hardening**
   - Extension allowlist and `MAX_UPLOAD_SIZE_MB` limit.
   - ZIP extraction validates every member path against the target directory (`Path.resolve().is_relative_to(...)`) to prevent ZIP-slip attacks.
   - Binary files, `.git`, `node_modules`, virtual environments, and `.env`/private-key files are excluded during ingestion.

5. **Sandboxed Test Execution**
   - Arbitrary repository code is never executed automatically during ingestion or static analysis.
   - Test execution uses isolated Docker containers (`--network=none`, `--read-only`, `--memory=256m`, `--cpus=0.5`, `--user=nobody`, strict timeout) when Docker is enabled and available.
   - When Docker is unavailable, CodeGuard AI runs only explicit user-approved tests in a temporary directory with strict timeout and clearly reports `execution_mode: "isolated_subprocess_fallback"` (never pretending to be a container sandbox).

6. **Webhook & API Rate Limiting**
   - GitHub webhooks verify `X-Hub-Signature-256` using constant-time `hmac.compare_digest`.
   - Sliding-window rate limiter backed by Redis (with automatic in-memory fallback).
   - Immutable `audit_logs` table records login, repo import, static scan, AI review, patch approval, test execution, and GitHub write actions.
