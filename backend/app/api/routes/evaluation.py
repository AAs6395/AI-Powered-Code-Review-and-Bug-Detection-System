"""Controlled benchmark evaluation routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import EvaluationResult, User
from app.security.deps import get_current_user
from app.services.evaluation_service import run_controlled_evaluation

router = APIRouter(prefix="/api/evaluation", tags=["Evaluation & Benchmarks"])


@router.post("/run")
def trigger_benchmark_evaluation(
    llm_provider: str = "auto",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Execute real evaluation against the controlled vulnerable benchmark repository."""
    try:
        res = run_controlled_evaluation(
            db, user_id=current_user.id, requested_provider=llm_provider
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return _serialize_eval(res)


@router.get("/results")
def list_evaluation_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List historical benchmark evaluation runs."""
    rows = db.query(EvaluationResult).order_by(EvaluationResult.created_at.desc()).limit(20).all()
    return [_serialize_eval(r) for r in rows]


def _serialize_eval(r: EvaluationResult) -> dict[str, Any]:
    return {
        "id": r.id,
        "benchmark_name": r.benchmark_name,
        "precision": r.precision,
        "recall": r.recall,
        "f1_score": r.f1_score,
        "false_positive_rate": r.false_positive_rate,
        "retrieval_accuracy": r.retrieval_accuracy,
        "citation_correctness": r.citation_correctness,
        "patch_validity_rate": r.patch_validity_rate,
        "test_pass_rate": r.test_pass_rate,
        "avg_latency_ms": r.avg_latency_ms,
        "total_tokens": r.total_tokens,
        "comparison": r.comparison_json,
        "details": r.details_json,
        "created_at": r.created_at,
    }
