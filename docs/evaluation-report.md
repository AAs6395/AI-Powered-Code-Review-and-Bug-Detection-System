# Controlled Benchmark Evaluation Report

**Benchmark Dataset:** `benchmarks/vulnerable_sample_repo/` (`vulnerable_sample_repo_v1`, 10 ground-truth issues across Python and TSX + 3 RAG queries)  
**Execution Command:** `cd backend; $env:PYTHONPATH="."; .\.venv\Scripts\python scripts\run_eval.py`  
**Active Provider:** `local_heuristic` (no external paid API key required)

---

## Observed Results (Measured Run)

| Metric | Static Analysis Only | Combined (Static + LangGraph Agents) |
|---|---|---|
| True Positives (of 10 GT) | 9 | 10 (`GT-01` through `GT-10`) |
| Missed Ground Truth | 1 (`GT-08`: division by zero) | 0 |
| Precision | 75.00% (`0.7500`) | 76.92% (`0.7692`) |
| Recall | 90.00% (`0.9000`) | 100.00% (`1.0000`) |
| F1 Score | 81.82% (`0.8182`) | 86.95% (`0.8695`) |
| False Positive Rate | 25.00% (`0.2500`) | 23.08% (`0.2308`) |

### RAG, Patch & Execution Metrics

| Metric | Measured Value |
|---|---|
| RAG Retrieval Accuracy (Recall@5 across 3 queries) | 100.0% (`1.0000`) |
| Citation Correctness (valid file & line bounds) | 100.0% (`1.0000`) |
| Patch Syntax Validity (`ast.parse`) | 100.0% (`1.0000`, 1 patch checked) |
| Generated Benchmark Test Pass Rate | 0.0% (`0.0000`, `auth_service.py` calls `sqlite3.connect(None)` on boundary `None` inputs) |
| Average Review + Retrieval Latency | `1070.72 ms` |
| External LLM Token Usage | `0` (`local_heuristic`) |

> Note: When configured with `GEMINI_API_KEY`, `OPENAI_API_KEY`, or a local `Ollama` model, re-running `POST /api/evaluation/run` records live LLM token usage and latency alongside these deterministic baselines.
