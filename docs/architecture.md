# CodeGuard AI – System Architecture & Design

## 1. Overview

**CodeGuard AI** is a production-oriented intelligent code review, bug detection, security scanning, automated test generation, and repository-level RAG platform. It combines **deterministic static code analysis** (AST, Tree-sitter, Ruff, Bandit, Radon, Semgrep-style pattern rules, ESLint) with **multi-agent LLM reasoning** orchestrated via LangGraph.

### Core Design Principles

1. **Deterministic + AI Hybrid Analysis**: Every finding explicitly records `detection_method` (`static_analysis` vs `ai_review`) and `tool_name`. Static findings are verified compiler/linter facts; AI findings are verified against real source lines and symbols by the `VerificationAgent`.
2. **Untrusted Code Isolation**: Repository files are treated as untrusted data. Prompts wrap code in strict XML-like delimiters, detect prompt injection patterns, redact secrets before sending to LLMs or logs, and never execute arbitrary repository code directly on the host.
3. **Human-in-the-Loop**: Proposed patches, repository modifications, GitHub PR comments, and new commits/PRs require explicit user approval.
4. **Extensible Language Registry**: Supported languages (`python`, `javascript`, `typescript`) implement a shared `LanguageAdapter` interface so `java`, `cpp`, `go`, and `rust` can be registered without modifying the pipeline.

---

## 2. Language Feature Support Matrix

| Capability | Python | JavaScript | TypeScript | Future (Java / C++) |
|---|---|---|---|---|
| AST / Tree-sitter Parsing | Python `ast` + `tree-sitter-python` | `tree-sitter-javascript` | `tree-sitter-typescript` | `tree-sitter-java` / `tree-sitter-cpp` |
| Code-Aware Function/Class Chunking | Yes | Yes | Yes | Planned |
| Syntax Error Detection | Yes (`ast.parse` + Ruff) | Yes (Tree-sitter `ERROR` + ESLint) | Yes (Tree-sitter `ERROR` + ESLint) | Planned |
| Linting & Unused Symbols | Ruff | ESLint | ESLint | Checkstyle / clang-tidy |
| Security Scanning | Bandit + Semgrep-rules + Secret Redactor | Semgrep-rules + JS Security Rules + Secret Redactor | Semgrep-rules + TS Security Rules + Secret Redactor | SpotBugs / Flawfinder |
| Complexity Metrics | Radon (CC + MI) | Tree-sitter Cyclomatic Complexity | Tree-sitter Cyclomatic Complexity | Lizard |
| Automated Unit Test Generation | Pytest | Vitest / Jest | Vitest / Jest | JUnit / GoogleTest |
| Repository-Level Hybrid RAG | Yes | Yes | Yes | Yes |

---

## 3. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend (React 18 + TypeScript + Tailwind + Monaco)"]
        UI["15 Developer Pages & IDE Workspace"]
        Monaco["Monaco Editor & Diff Viewer"]
        Charts["Recharts Analytics"]
    end

    subgraph API["FastAPI Backend (Python 3.12)"]
        Auth["JWT Auth + GitHub OAuth + RBAC"]
        Ingest["Repo Ingestion (GitHub / ZIP / File)"]
        Parser["AST & Tree-sitter Code Parser"]
        Static["Static Analysis Engine (Ruff, Bandit, Radon, ESLint, Rules)"]
        RAG["Hybrid RAG (Qdrant + BM25 + Call Graph + Reranker)"]
        Agents["LangGraph Multi-Agent Review Supervisor"]
        TestGen["Test Generator & Sandboxed Runner"]
        Security["Secret Redaction + Prompt Guard + Audit Log"]
    end

    subgraph Storage["Persistence & Vector Store"]
        DB[("PostgreSQL / SQLite\n18 Relational Tables")]
        Qdrant[("Qdrant Vector DB\nCode Embeddings")]
        Redis[("Redis\nCache & Rate Limit")]
    end

    subgraph External["External Services"]
        GitHub["GitHub REST API & Webhooks"]
        LLM["Gemini / OpenAI / Ollama / Local Heuristic"]
    end

    UI --> Auth
    UI --> Monaco
    UI --> Charts
    Auth --> DB
    Ingest --> Parser
    Parser --> DB
    Parser --> RAG
    Static --> DB
    RAG --> Qdrant
    Agents --> Static
    Agents --> RAG
    Agents --> LLM
    Agents --> Security
    TestGen --> DB
    Ingest --> GitHub
    Auth --> Redis
```

---

## 4. Code Analysis Pipeline Diagram

```mermaid
flowchart LR
    A["Source Input\n(GitHub / ZIP / Upload)"] --> B["Filter & Secret Redact\n(Skip .git, node_modules, binaries)"]
    B --> C["Incremental Hash Check\n(SHA-256 diff)"]
    C --> D["AST & Tree-sitter Parse\n(Functions, Classes, Imports, Calls)"]
    D --> E["Code-Aware Chunks\n+ Symbol Graph"]
    E --> F["Qdrant Embeddings\n+ BM25 Index"]
    D --> G["Static Analysis\n(Ruff, Bandit, Radon, ESLint, Rules)"]
    G --> H["Normalized Findings"]
    F --> I["LangGraph Agents\n(Review, Security, Bug, Refactor, Verify)"]
    H --> I
    I --> J["Unified Diff Patches\n+ Unit Tests + Analytics"]
```

---

## 5. Multi-Agent LangGraph Workflow

```mermaid
stateDiagram-v2
    [*] --> Supervisor
    Supervisor --> RepoAnalysis: Map structure & modules
    RepoAnalysis --> StaticAnalysis: Run deterministic tools
    StaticAnalysis --> ParallelReview
    state ParallelReview {
        CodeReview
        SecurityReview
        BugAnalysis
    }
    ParallelReview --> Refactoring: Generate unified diffs
    Refactoring --> TestGeneration: Generate Pytest / Vitest suites
    TestGeneration --> Documentation: Generate docstrings & API docs
    Documentation --> Verification: Ground claims against code & static findings
    Verification --> Supervisor: Aggregate & finalize
    Supervisor --> [*]
```

---

## 6. Database ER Diagram (18 Tables)

```mermaid
erDiagram
    users ||--o{ repositories : owns
    users ||--o{ github_integrations : connects
    users ||--o{ conversations : creates
    users ||--o{ audit_logs : triggers
    repositories ||--o{ repository_branches : has
    repositories ||--o{ source_files : contains
    repositories ||--o{ review_sessions : undergoes
    repositories ||--o{ pull_request_reviews : receives
    repositories ||--o{ conversations : scopes
    source_files ||--o{ code_chunks : splits_into
    review_sessions ||--o{ code_issues : detects
    review_sessions ||--o{ security_findings : identifies
    review_sessions ||--o{ suggested_patches : proposes
    review_sessions ||--o{ test_cases : generates
    review_sessions ||--o{ agent_execution_logs : records
    review_sessions ||--o{ evaluation_results : measures
    test_cases ||--o{ test_execution_results : executes
    conversations ||--o{ messages : contains
```

---

## 7. Transparent Code Quality Score Formula

CodeGuard AI computes an internal project quality metric on a `0–100` scale.
**Disclaimer:** *This score is an internal heuristic metric designed for CodeGuard AI project tracking and trend comparison; it is not an official industry standard (such as ISO/IEC 25010 or CISQ).*

$$\text{Quality Score} = \max\left(0,\ 100 - \min(60, P_{\text{issues}}) - \min(25, P_{\text{complexity}}) - \min(15, P_{\text{security}})\right)$$

Where:
- **Issue Density Penalty** $P_{\text{issues}} = \frac{10 \cdot C + 5 \cdot H + 2 \cdot M + 0.5 \cdot L}{\max(1, \text{KLOC})}$, capped at 60.
- **Complexity Penalty** $P_{\text{complexity}} = \max(0, (\overline{\text{CC}} - 5) \times 2.5)$, capped at 25, where $\overline{\text{CC}}$ is mean cyclomatic complexity.
- **Security Penalty** $P_{\text{security}} = 4 \cdot S_{\text{critical}} + 2 \cdot S_{\text{high}} + 0.5 \cdot S_{\text{medium}}$, capped at 15.
