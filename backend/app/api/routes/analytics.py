"""Code quality analytics dashboard, review trends, and JSON/PDF export routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.entities import (
    AuditLog,
    CodeIssue,
    Repository,
    ReviewSession,
    SecurityFinding,
    TestExecutionResult,
    User,
)
from app.security.deps import get_authorized_repository, get_current_user
from app.services.quality_service import (
    QUALITY_SCORE_DISCLAIMER,
    build_json_report,
    build_pdf_report,
    compute_quality_score,
)

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Reporting"])


@router.get("/overview")
def get_dashboard_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Aggregate portfolio metrics across all repositories owned by the current user."""
    repos = db.query(Repository).filter(Repository.owner_id == current_user.id).all()
    repo_ids = [r.id for r in repos]
    if not repo_ids:
        return {
            "total_repositories": 0,
            "total_files": 0,
            "total_loc": 0,
            "total_issues": 0,
            "total_security_findings": 0,
            "avg_quality_score": 100.0,
            "recent_sessions": [],
            "quality_disclaimer": QUALITY_SCORE_DISCLAIMER,
        }

    sessions = (
        db.query(ReviewSession)
        .filter(ReviewSession.repository_id.in_(repo_ids))
        .order_by(ReviewSession.created_at.desc())
        .limit(20)
        .all()
    )
    open_issues = (
        db.query(CodeIssue)
        .filter(CodeIssue.repository_id.in_(repo_ids), CodeIssue.status == "open")
        .count()
    )
    sec_findings = (
        db.query(SecurityFinding)
        .filter(SecurityFinding.repository_id.in_(repo_ids), SecurityFinding.status == "open")
        .count()
    )
    avg_score = (
        round(sum(s.quality_score for s in sessions) / len(sessions), 2)
        if sessions
        else 100.0
    )

    repo_name_map = {r.id: r.full_name for r in repos}
    return {
        "total_repositories": len(repos),
        "total_files": sum(r.file_count for r in repos),
        "total_loc": sum(r.total_loc for r in repos),
        "total_issues": open_issues,
        "total_security_findings": sec_findings,
        "avg_quality_score": avg_score,
        "quality_disclaimer": QUALITY_SCORE_DISCLAIMER,
        "recent_sessions": [
            {
                "id": s.id,
                "repository_id": s.repository_id,
                "repository_name": repo_name_map.get(s.repository_id, "unknown"),
                "quality_score": s.quality_score,
                "total_issues": s.total_issues,
                "critical_count": s.critical_count,
                "high_count": s.high_count,
                "llm_provider": s.llm_provider,
                "created_at": s.created_at,
            }
            for s in sessions[:10]
        ],
    }


@router.get("/repositories/{repo_id}")
def get_repository_analytics(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return full code quality analytics, severity/category breakdowns, and historical trends."""
    sessions = (
        db.query(ReviewSession)
        .filter(ReviewSession.repository_id == repo.id)
        .order_by(ReviewSession.created_at.asc())
        .all()
    )
    latest = sessions[-1] if sessions else None
    issues = (
        db.query(CodeIssue)
        .filter(
            CodeIssue.repository_id == repo.id,
            *(
                [CodeIssue.review_session_id == latest.id]
                if latest
                else []
            ),
        )
        .all()
    )
    sec_findings = (
        db.query(SecurityFinding)
        .filter(
            SecurityFinding.repository_id == repo.id,
            *(
                [SecurityFinding.review_session_id == latest.id]
                if latest
                else []
            ),
        )
        .all()
    )
    test_execs = (
        db.query(TestExecutionResult)
        .filter(TestExecutionResult.repository_id == repo.id)
        .all()
    )

    by_severity = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Informational": 0}
    by_category: dict[str, int] = {}
    by_detection: dict[str, int] = {"static_analysis": 0, "ai_review": 0}

    for i in issues:
        by_severity[i.severity] = by_severity.get(i.severity, 0) + 1
        by_category[i.category] = by_category.get(i.category, 0) + 1
        by_detection[i.detection_method] = by_detection.get(i.detection_method, 0) + 1

    score_details = compute_quality_score(
        total_loc=repo.total_loc,
        critical_count=by_severity["Critical"],
        high_count=by_severity["High"],
        medium_count=by_severity["Medium"],
        low_count=by_severity["Low"],
        avg_complexity=latest.avg_complexity if latest else 1.0,
        security_critical=sum(1 for s in sec_findings if s.severity == "Critical"),
        security_high=sum(1 for s in sec_findings if s.severity == "High"),
        security_medium=sum(1 for s in sec_findings if s.severity == "Medium"),
    )

    return {
        "repository": {
            "id": repo.id,
            "name": repo.full_name,
            "file_count": repo.file_count,
            "total_loc": repo.total_loc,
        },
        "latest_session_id": latest.id if latest else None,
        "quality_score": latest.quality_score if latest else score_details["score"],
        "quality_score_details": score_details,
        "total_issues": len(issues),
        "security_findings_count": len(sec_findings),
        "avg_complexity": latest.avg_complexity if latest else 1.0,
        "maintainability_index": latest.maintainability_index if latest else 85.0,
        "issues_by_severity": by_severity,
        "issues_by_category": by_category,
        "issues_by_detection_method": by_detection,
        "test_executions_summary": {
            "total_runs": len(test_execs),
            "passed_runs": sum(1 for t in test_execs if t.status == "passed"),
            "failed_runs": sum(1 for t in test_execs if t.status == "failed"),
        },
        "trends": [
            {
                "session_id": s.id,
                "date": s.created_at.strftime("%Y-%m-%d %H:%M"),
                "quality_score": s.quality_score,
                "total_issues": s.total_issues,
                "avg_complexity": s.avg_complexity,
            }
            for s in sessions
        ],
    }


@router.get("/repositories/{repo_id}/export/json")
def export_json_report(
    session_id: int | None = None,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Export full review and security report in JSON format."""
    session = _resolve_session(db, repo.id, session_id)
    issues = db.query(CodeIssue).filter(CodeIssue.review_session_id == session.id).all()
    sec = db.query(SecurityFinding).filter(SecurityFinding.review_session_id == session.id).all()
    return build_json_report(repo, session, issues, sec)


@router.get("/repositories/{repo_id}/export/pdf")
def export_pdf_report(
    session_id: int | None = None,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> Response:
    """Export full review and security report as a downloadable PDF."""
    session = _resolve_session(db, repo.id, session_id)
    issues = db.query(CodeIssue).filter(CodeIssue.review_session_id == session.id).all()
    sec = db.query(SecurityFinding).filter(SecurityFinding.review_session_id == session.id).all()
    pdf_bytes = build_pdf_report(repo, session, issues, sec)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="codeguard-{repo.name}-review-{session.id}.pdf"'
        },
    )


@router.get("/audit-logs")
def get_my_audit_logs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return recent security/governance audit log entries for the authenticated user."""
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == current_user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": log.id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "details": log.details_json,
            "created_at": log.created_at,
        }
        for log in logs
    ]


def _resolve_session(db: Session, repo_id: int, session_id: int | None) -> ReviewSession:
    q = db.query(ReviewSession).filter(ReviewSession.repository_id == repo_id)
    if session_id:
        q = q.filter(ReviewSession.id == session_id)
    session = q.order_by(ReviewSession.created_at.desc()).first()
    if not session:
        raise HTTPException(
            status_code=404,
            detail="No completed review session found for this repository. Run a review first.",
        )
    return session
