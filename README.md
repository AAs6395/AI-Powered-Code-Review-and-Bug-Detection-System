# CodeGuard AI – Intelligent Code Review, Bug Detection and Automated Code Improvement System

CodeGuard AI is a production-oriented developer security and code intelligence platform combining **deterministic static code analysis** (Python AST, Tree-sitter, Ruff, Bandit, Radon, ESLint, Semgrep-style rules) with **LangGraph multi-agent reasoning** and **repository-level Hybrid RAG** (Qdrant + BM25 + symbol/call-graph expansion + RRF reranking).

---

## Key Features

- **Repository Ingestion**: GitHub public & private clone (OAuth / encrypted PAT), branch selection, ZIP upload (with ZIP-slip guard), individual file upload, incremental SHA-256 indexing, automatic filtering of `node_modules`, `.git`, virtualenvs, binaries, and secret configs.
- **AST & Tree-sitter Code Parsing**: Extracts functions, classes, methods, imports, variables, signatures, docstrings, and function-call relationships along function/class boundaries (never arbitrary fixed-size character splits).
- **Multi-Tool Static Analysis**:
  - **Python**: Python `ast` (syntax, mutable defaults, unreachable code, bare/silent except, duplicate AST hashing), **Ruff**, **Bandit**, **Radon** (Cyclomatic Complexity + Maintainability Index), and Semgrep-compatible security rules.
  - **JavaScript & TypeScript**: **Tree-sitter** (`tree-sitter-javascript`, `tree-sitter-typescript`), **ESLint**, and JS/TS security pattern rules.
  - **Extensible Registry**: `java` and `cpp` adapter hooks ready in `backend/app/services/language_registry.py`.
- **10-Agent LangGraph Workflow**: Supervisor, Repository Analysis, Static Analysis, Code Review, Security Review, Bug Analysis, Refactoring (unified diffs), Test Generation, Documentation, and Verification Agent (drops ungrounded claims). Confirmed static analysis findings are clearly distinguished from AI-verified findings.
- **Repository-Level Hybrid RAG**: Qdrant semantic vectors + BM25 lexical search + symbol matching + caller/callee graph expansion + RRF reranking, returning file paths and exact line numbers.
- **Automated Test Generation & Isolated Runner**: Generates Pytest (Python) and Vitest (JS/TS) tests covering positive, negative, edge, boundary, exception, and mock cases. Test execution requires explicit user confirmation and uses isolated containers (`sandbox/Dockerfile`) when Docker is available (or isolated temp subprocess fallback when Docker is absent).
- **Security & Privacy**: JWT authentication, repository ownership authorization, Fernet-encrypted OAuth tokens, HMAC-SHA256 webhook verification, secret redaction in logs/prompts/reports, prompt-injection delimiters, sliding-window rate limiting (Redis + memory fallback), and immutable audit logging.
- **15-Page React + TypeScript Frontend**: Built with Tailwind CSS, Monaco Editor & DiffEditor, Recharts, Lucide icons, and Dark/Light mode.

---

## Folder Structure

```text
CodeGuardAI/
├── backend/
│   ├── alembic/                    # Alembic database migrations
│   ├── app/
│   │   ├── agents/review_graph.py  # 10-agent LangGraph code review workflow
│   │   ├── api/routes/             # FastAPI routers (auth, github, repos, analysis, rag, tests, analytics, eval)
│   │   ├── core/                   # Typed Settings & SQLAlchemy 2.0 DB setup
│   │   ├── models/entities.py      # All 18 relational tables
│   │   ├── schemas/schemas.py      # Pydantic v2 request/response contracts
│   │   ├── security/               # JWT/Fernet crypto, secret redactor, prompt guard, rate limiter, audit
│   │   └── services/               # Ingestion, AST/Tree-sitter parser, static analyzer, RAG, test runner, eval
│   ├── tests/                      # Pytest unit & integration suites
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/             # Layout shell & UI primitives
│   │   ├── context/                # AuthContext & ThemeContext
│   │   ├── lib/api.ts              # Axios client & TypeScript types
│   │   ├── pages/                  # 15 developer pages (Landing, Auth, Dashboard, Import, Explorer, Viewer, Review, Issues, Security, Chat, Tests, PRs, Analytics, History, Settings)
│   │   └── test/                   # Vitest + Testing Library component tests
│   ├── Dockerfile
│   └── package.json
├── benchmarks/
│   └── vulnerable_sample_repo/     # Controlled benchmark repo + ground_truth.json
├── docs/
│   ├── architecture.md             # System, pipeline, agent, ER diagrams & quality formula
│   ├── security-architecture.md    # Threat model & privacy controls
│   ├── github-integration.md       # OAuth, minimal scopes & webhook setup
│   ├── aws-deployment.md           # ECS Fargate, RDS, ElastiCache & Qdrant Cloud guide
│   ├── sample-code-review-report.md
│   └── interview-qa.md             # Resume bullets, CS concepts & 30 interview Q&As
├── sandbox/Dockerfile              # Isolated test-runner container image
├── .github/workflows/ci.yml        # GitHub Actions CI/CD
├── docker-compose.yml              # Full stack: PostgreSQL, Qdrant, Redis, Backend, Frontend
└── .env.example
```

---

## Architecture Diagrams

See [docs/architecture.md](docs/architecture.md) for full **System Architecture**, **Code Analysis Pipeline**, **Multi-Agent Workflow**, **Database ER Diagram (18 tables)**, **Language Capability Matrix**, and the **Transparent Code Quality Score Formula** (with explicit disclaimer that the score is an internal project heuristic).

---

## Quickstart (Local Development without Paid Services)

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Swagger API documentation is available at `http://localhost:8000/docs`.

### 2. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 3. Optional AI & Local LLM Configuration

Copy `.env.example` to `.env` and configure any provider you prefer:
- **Gemini API**: set `GEMINI_API_KEY`
- **OpenAI API**: set `OPENAI_API_KEY`
- **Local Ollama**: run `ollama serve` with `OLLAMA_MODEL=qwen2.5-coder:7b`
- **No external LLM key**: CodeGuard AI runs cleanly in `local_heuristic` mode using AST, static scanners, hybrid RAG, and deterministic verification without fabricating LLM claims.

### 4. Full Stack via Docker Compose (PostgreSQL + Qdrant + Redis)

```bash
docker compose up --build
```

---

## Running Tests & Controlled Evaluation

### Backend Pytest Suite
```powershell
cd backend
.\.venv\Scripts\pytest -v
```

### Frontend Vitest & Production Build
```powershell
cd frontend
npm test
npm run build
```

### Controlled Benchmark Evaluation
Authenticate and call `POST /api/evaluation/run` (or click **Run Controlled Benchmark** on the Analytics page) to evaluate detection precision/recall, RAG retrieval & citation correctness, patch syntax validity, and test execution against `benchmarks/vulnerable_sample_repo/ground_truth.json`.
