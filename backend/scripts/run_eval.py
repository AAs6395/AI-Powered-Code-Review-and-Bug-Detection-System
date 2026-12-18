"""CLI runner for controlled benchmark evaluation."""

import json
import os
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="codeguard_eval_"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp / 'eval.db'}")
os.environ.setdefault("QDRANT_LOCAL_PATH", str(tmp / "qdrant"))
os.environ.setdefault("REPO_STORAGE_PATH", str(tmp / "repos"))
os.environ.setdefault("USE_LOCAL_EMBEDDINGS", "false")

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.models.entities import User  # noqa: E402
from app.security.crypto import hash_password  # noqa: E402
from app.services.evaluation_service import run_controlled_evaluation  # noqa: E402


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "eval@codeguard.local").first()
        if not user:
            user = User(
                email="eval@codeguard.local",
                username="evaluator",
                hashed_password=hash_password("EvalPass123!"),
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        res = run_controlled_evaluation(db, user_id=user.id, requested_provider="local_heuristic")
        print(
            json.dumps(
                {
                    "benchmark_name": res.benchmark_name,
                    "precision": res.precision,
                    "recall": res.recall,
                    "f1_score": res.f1_score,
                    "false_positive_rate": res.false_positive_rate,
                    "retrieval_accuracy": res.retrieval_accuracy,
                    "citation_correctness": res.citation_correctness,
                    "patch_validity_rate": res.patch_validity_rate,
                    "test_pass_rate": res.test_pass_rate,
                    "avg_latency_ms": res.avg_latency_ms,
                    "total_tokens": res.total_tokens,
                    "comparison": res.comparison_json,
                    "details": res.details_json,
                },
                indent=2,
            )
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
