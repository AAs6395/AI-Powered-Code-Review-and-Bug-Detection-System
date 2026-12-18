"""Static analysis, multi-agent AI code review, security findings, and patch approval routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.agents.review_graph import review_orchestrator
from app.core.database import get_db
from app.models.entities import (
    AgentExecutionLog,
    CodeIssue,
    Repository,
    ReviewSession,
    SecurityFinding,
    SuggestedPatch,
    User,
)
from app.schemas.schemas import (
    CodeIssueResponse,
    IssueStatusUpdate,
    PatchDecisionRequest,
    ReviewSessionResponse,
    RunReviewRequest,
    SecurityFindingResponse,
    SuggestedPatchResponse,
)
from app.security.audit import record_audit_event
from app.security.deps import get_authorized_repository, get_current_user
from app.services.patch_service import apply_approved_patch

router = APIRouter(prefix="/api/analysis", tags=["Analysis & Code Review"])


@router.post("/repositories/{repo_id}/review", response_model=ReviewSessionResponse)
def run_code_review(
    payload: RunReviewRequest,
    request: Request,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewSessionResponse:
    """Run static analysis + LangGraph multi-agent review on an indexed repository."""
    session = review_orchestrator.run_review(
        db,
        repo,
        user_id=current_user.id,
        requested_provider=payload.llm_provider,
        include_ai_review=payload.include_ai_review,
        generate_patches=payload.generate_patches,
        generate_tests=payload.generate_tests,
    )
    record_audit_event(
        db,
        action="analysis.run_review",
        resource_type="review_session",
        resource_id=session.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"repository_id": repo.id, "total_issues": session.total_issues},
    )
    return ReviewSessionResponse.model_validate(session)


@router.post("/repositories/{repo_id}/static-scan", response_model=ReviewSessionResponse)
def run_static_only_scan(
    request: Request,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewSessionResponse:
    """Run deterministic static code analysis only (without LLM review)."""
    session = review_orchestrator.run_review(
        db,
        repo,
        user_id=current_user.id,
        requested_provider="local_heuristic",
        include_ai_review=False,
        generate_patches=True,
        generate_tests=False,
        trigger_source="static_scan",
    )
    record_audit_event(
        db,
        action="analysis.static_scan",
        resource_type="review_session",
        resource_id=session.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
    )
    return ReviewSessionResponse.model_validate(session)


@router.get("/repositories/{repo_id}/sessions", response_model=list[ReviewSessionResponse])
def list_review_sessions(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[ReviewSessionResponse]:
    """List review history for a repository."""
    sessions = (
        db.query(ReviewSession)
        .filter(ReviewSession.repository_id == repo.id)
        .order_by(ReviewSession.created_at.desc())
        .all()
    )
    return [ReviewSessionResponse.model_validate(s) for s in sessions]


@router.get("/sessions/all", response_model=list[ReviewSessionResponse])
def list_all_user_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewSessionResponse]:
    """List all review sessions across repositories owned by the current user."""
    sessions = (
        db.query(ReviewSession)
        .join(Repository, ReviewSession.repository_id == Repository.id)
        .filter(Repository.owner_id == current_user.id)
        .order_by(ReviewSession.created_at.desc())
        .limit(50)
        .all()
    )
    return [ReviewSessionResponse.model_validate(s) for s in sessions]


@router.get("/repositories/{repo_id}/issues", response_model=list[CodeIssueResponse])
def list_issues(
    severity: str | None = None,
    category: str | None = None,
    detection_method: str | None = None,
    session_id: int | None = None,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[CodeIssueResponse]:
    """List detected code issues with severity, category, and detection method filters."""
    q = db.query(CodeIssue).filter(CodeIssue.repository_id == repo.id)
    if session_id:
        q = q.filter(CodeIssue.review_session_id == session_id)
    if severity:
        q = q.filter(CodeIssue.severity == severity)
    if category:
        q = q.filter(CodeIssue.category == category)
    if detection_method:
        q = q.filter(CodeIssue.detection_method == detection_method)
    items = q.order_by(CodeIssue.created_at.desc(), CodeIssue.line_number.asc()).all()
    return [CodeIssueResponse.model_validate(i) for i in items]


@router.patch("/repositories/{repo_id}/issues/{issue_id}", response_model=CodeIssueResponse)
def update_issue_status(
    issue_id: int,
    payload: IssueStatusUpdate,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> CodeIssueResponse:
    """Mark an issue as open, resolved, or ignored."""
    issue = (
        db.query(CodeIssue)
        .filter(CodeIssue.id == issue_id, CodeIssue.repository_id == repo.id)
        .first()
    )
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")
    issue.status = payload.status
    db.commit()
    db.refresh(issue)
    return CodeIssueResponse.model_validate(issue)


@router.get("/repositories/{repo_id}/security", response_model=list[SecurityFindingResponse])
def list_security_findings(
    severity: str | None = None,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[SecurityFindingResponse]:
    """List security weaknesses and redacted secret findings."""
    q = db.query(SecurityFinding).filter(SecurityFinding.repository_id == repo.id)
    if severity:
        q = q.filter(SecurityFinding.severity == severity)
    items = q.order_by(SecurityFinding.created_at.desc()).all()
    return [SecurityFindingResponse.model_validate(s) for s in items]


@router.get("/repositories/{repo_id}/patches", response_model=list[SuggestedPatchResponse])
def list_suggested_patches(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[SuggestedPatchResponse]:
    """List proposed unified diff patches."""
    patches = (
        db.query(SuggestedPatch)
        .filter(SuggestedPatch.repository_id == repo.id)
        .order_by(SuggestedPatch.created_at.desc())
        .all()
    )
    return [SuggestedPatchResponse.model_validate(p) for p in patches]


@router.post("/repositories/{repo_id}/patches/{patch_id}/decision", response_model=SuggestedPatchResponse)
def decide_patch(
    patch_id: int,
    payload: PatchDecisionRequest,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SuggestedPatchResponse:
    """Approve (and optionally apply to workspace) or reject a suggested patch."""
    patch = (
        db.query(SuggestedPatch)
        .filter(SuggestedPatch.id == patch_id, SuggestedPatch.repository_id == repo.id)
        .first()
    )
    if not patch:
        raise HTTPException(status_code=404, detail="Suggested patch not found")

    if payload.decision == "rejected":
        patch.approval_status = "rejected"
        db.commit()
        db.refresh(patch)
    else:
        patch = apply_approved_patch(
            db,
            repo,
            patch,
            user_id=current_user.id,
            apply_to_workspace=payload.apply_to_workspace,
        )

    record_audit_event(
        db,
        action=f"patch.{patch.approval_status}",
        resource_type="suggested_patch",
        resource_id=patch.id,
        user_id=current_user.id,
        details={"file_path": patch.file_path, "applied": payload.apply_to_workspace},
    )
    return SuggestedPatchResponse.model_validate(patch)


@router.get("/repositories/{repo_id}/sessions/{session_id}/agents")
def get_agent_execution_logs(
    session_id: int,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return step-by-step LangGraph agent execution logs for a review session."""
    session = (
        db.query(ReviewSession)
        .filter(ReviewSession.id == session_id, ReviewSession.repository_id == repo.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Review session not found")
    logs = (
        db.query(AgentExecutionLog)
        .filter(AgentExecutionLog.review_session_id == session_id)
        .order_by(AgentExecutionLog.step_order.asc())
        .all()
    )
    return [
        {
            "id": log.id,
            "agent_name": log.agent_name,
            "step_order": log.step_order,
            "status": log.status,
            "input_summary": log.input_summary,
            "output_summary": log.output_summary,
            "provider": log.provider,
            "model_name": log.model_name,
            "token_usage": log.token_usage,
            "duration_ms": log.duration_ms,
        }
        for log in logs
    ]
