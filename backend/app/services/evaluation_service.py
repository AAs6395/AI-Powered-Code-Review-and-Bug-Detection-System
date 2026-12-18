"""Controlled benchmark evaluation engine measuring real detection, RAG, patch, and test metrics."""

import ast
import json
import shutil
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agents.review_graph import review_orchestrator
from app.core.config import get_settings
from app.models.entities import (
    AgentExecutionLog,
    CodeIssue,
    EvaluationResult,
    Repository,
    SourceFile,
    SuggestedPatch,
)
from app.services.ingestion_service import ingestion_service
from app.services.rag_service import rag_service
from app.services.test_service import test_service


def locate_benchmark_dir() -> Path:
    """Locate the controlled vulnerable benchmark repository directory."""
    candidates = [
        Path(__file__).resolve().parents[3] / "benchmarks" / "vulnerable_sample_repo",
        Path.cwd() / "benchmarks" / "vulnerable_sample_repo",
        Path.cwd().parent / "benchmarks" / "vulnerable_sample_repo",
    ]
    for c in candidates:
        if c.exists() and (c / "ground_truth.json").exists():
            return c
    raise FileNotFoundError("Benchmark repository 'benchmarks/vulnerable_sample_repo' not found.")


def run_controlled_evaluation(
    db: Session,
    *,
    user_id: int,
    requested_provider: str = "auto",
) -> EvaluationResult:
    """Run real static + multi-agent + RAG + patch + test evaluation against ground_truth.json."""
    bench_dir = locate_benchmark_dir()
    gt = json.loads((bench_dir / "ground_truth.json").read_text(encoding="utf-8"))

    settings = get_settings()
    eval_workspace = Path(settings.REPO_STORAGE_PATH) / f"benchmark_eval_u{user_id}"
    if eval_workspace.exists():
        shutil.rmtree(eval_workspace)
    shutil.copytree(bench_dir, eval_workspace)

    # Create or reuse benchmark repository row
    repo = (
        db.query(Repository)
        .filter(
            Repository.owner_id == user_id,
            Repository.full_name == "benchmark/vulnerable_sample_repo",
        )
        .first()
    )
    if not repo:
        repo = Repository(
            owner_id=user_id,
            name="vulnerable_sample_repo",
            full_name="benchmark/vulnerable_sample_repo",
            description="Controlled vulnerable sample repo for evaluation",
            source_type="upload",
            local_path=str(eval_workspace),
            status="pending",
        )
        db.add(repo)
        db.commit()
        db.refresh(repo)
    else:
        repo.local_path = str(eval_workspace)
        db.commit()

    ingestion_service.index_repository(db, repo)

    t_start = time.perf_counter()
    session = review_orchestrator.run_review(
        db,
        repo,
        user_id=user_id,
        requested_provider=requested_provider,
        include_ai_review=True,
        generate_patches=True,
        generate_tests=False,
        trigger_source="evaluation",
    )
    total_review_ms = (time.perf_counter() - t_start) * 1000.0

    detected_issues = (
        db.query(CodeIssue).filter(CodeIssue.review_session_id == session.id).all()
    )
    static_only_issues = [i for i in detected_issues if i.detection_method == "static_analysis"]
    ai_only_issues = [i for i in detected_issues if i.detection_method == "ai_review"]

    expected_bugs: list[dict[str, Any]] = gt.get("expected_issues", [])
    combined_metrics = _score_detections(detected_issues, expected_bugs)
    static_metrics = _score_detections(static_only_issues, expected_bugs)

    # RAG retrieval accuracy & citation correctness
    rag_queries: list[dict[str, Any]] = gt.get("rag_queries", [])
    rag_hits = 0
    citation_valid = 0
    rag_latencies: list[float] = []
    source_lines_map = {
        sf.file_path: len(sf.content.splitlines())
        for sf in db.query(SourceFile).filter(SourceFile.repository_id == repo.id).all()
    }
    for rq in rag_queries:
        qt0 = time.perf_counter()
        res = rag_service.hybrid_retrieve(db, repo.id, rq["query"], top_k=5)
        rag_latencies.append((time.perf_counter() - qt0) * 1000.0)
        if any(
            r.file_path == rq["expected_file"]
            and rq["expected_symbol"].lower() in r.symbol_name.lower()
            for r in res
        ):
            rag_hits += 1
        if res and all(
            1 <= r.start_line <= r.end_line <= source_lines_map.get(r.file_path, 0)
            for r in res
        ):
            citation_valid += 1

    retrieval_accuracy = round(rag_hits / max(1, len(rag_queries)), 4)
    citation_correctness = round(citation_valid / max(1, len(rag_queries)), 4)

    # Patch syntax validity check (real ast.parse on Python patches)
    patches = db.query(SuggestedPatch).filter(SuggestedPatch.review_session_id == session.id).all()
    valid_patches = 0
    for p in patches:
        if p.file_path.endswith(".py"):
            try:
                ast.parse(p.patched_code)
                valid_patches += 1
            except SyntaxError:
                pass
        else:
            if p.unified_diff.strip():
                valid_patches += 1
    patch_validity = round(valid_patches / len(patches), 4) if patches else 1.0

    # Real test generation + isolated execution on benchmark Python file
    py_sf = (
        db.query(SourceFile)
        .filter(SourceFile.repository_id == repo.id, SourceFile.language == "python")
        .first()
    )
    test_pass_rate = 0.0
    if py_sf:
        tc = test_service.generate_tests_for_file(
            db, repo, py_sf, requested_provider=requested_provider, review_session_id=session.id
        )
        exec_res = test_service.execute_test_case(db, repo, tc, user_approved=True)
        total_t = exec_res.passed_count + exec_res.failed_count
        test_pass_rate = (
            round(exec_res.passed_count / total_t, 4)
            if total_t > 0
            else (1.0 if exec_res.status == "passed" else 0.0)
        )

    logs = (
        db.query(AgentExecutionLog)
        .filter(AgentExecutionLog.review_session_id == session.id)
        .all()
    )
    total_tokens = sum(log.token_usage for log in logs)
    avg_latency_ms = round(
        (total_review_ms + sum(rag_latencies)) / (1 + len(rag_latencies)), 2
    )

    eval_rec = EvaluationResult(
        review_session_id=session.id,
        benchmark_name=gt.get("benchmark_name", "vulnerable_sample_repo"),
        precision=combined_metrics["precision"],
        recall=combined_metrics["recall"],
        f1_score=combined_metrics["f1_score"],
        false_positive_rate=combined_metrics["false_positive_rate"],
        retrieval_accuracy=retrieval_accuracy,
        citation_correctness=citation_correctness,
        patch_validity_rate=patch_validity,
        test_pass_rate=test_pass_rate,
        avg_latency_ms=avg_latency_ms,
        total_tokens=total_tokens,
        comparison_json={
            "static_analysis_only": {
                "findings_count": len(static_only_issues),
                **static_metrics,
            },
            "ai_review_only_count": len(ai_only_issues),
            "combined_static_plus_agents": {
                "findings_count": len(detected_issues),
                **combined_metrics,
            },
            "llm_provider": session.llm_provider,
        },
        details_json={
            "expected_count": len(expected_bugs),
            "matched_ground_truth": combined_metrics["matched_ids"],
            "missed_ground_truth": combined_metrics["missed_ids"],
            "rag_queries_tested": len(rag_queries),
            "patches_checked": len(patches),
        },
    )
    db.add(eval_rec)
    db.commit()
    db.refresh(eval_rec)
    return eval_rec


def _score_detections(
    detected: list[CodeIssue], expected: list[dict[str, Any]]
) -> dict[str, Any]:
    matched_ids: list[str] = []
    matched_issue_indices: set[int] = set()

    for gt_item in expected:
        gt_file = gt_item["file_path"]
        min_l = gt_item["line_start"] - 2
        max_l = gt_item["line_end"] + 2
        keywords = [k.lower() for k in gt_item.get("keywords", [])]

        for idx, iss in enumerate(detected):
            if iss.file_path != gt_file:
                continue
            if not (min_l <= iss.line_number <= max_l):
                continue
            haystack = f"{iss.title} {iss.description} {iss.category}".lower()
            if not keywords or any(kw in haystack for kw in keywords):
                matched_ids.append(gt_item["id"])
                matched_issue_indices.add(idx)
                break

    tp = len(matched_ids)
    fn = max(0, len(expected) - tp)
    # Count unmatched detections as false positives only on controlled benchmark
    fp = max(0, len(detected) - len(matched_issue_indices))
    precision = round(tp / max(1, tp + fp), 4)
    recall = round(tp / max(1, tp + fn), 4)
    f1 = round((2 * precision * recall) / max(1e-9, precision + recall), 4) if (precision + recall) else 0.0
    fpr = round(fp / max(1, len(detected)), 4) if detected else 0.0
    missed_ids = [g["id"] for g in expected if g["id"] not in matched_ids]

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1_score": f1,
        "false_positive_rate": fpr,
        "matched_ids": matched_ids,
        "missed_ids": missed_ids,
    }
