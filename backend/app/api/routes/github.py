"""GitHub OAuth, repository listing, commit comparison, PR review, and webhook routes."""

import secrets
from typing import Any
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import GitHubIntegration, PullRequestReview, Repository, User
from app.schemas.schemas import (
    GitHubConnectTokenRequest,
    GitHubOAuthCallbackRequest,
    GitHubStatusResponse,
    PullRequestAnalyzeRequest,
    PullRequestApprovalRequest,
)
from app.security.audit import record_audit_event
from app.security.crypto import decrypt_secret, encrypt_secret
from app.security.deps import get_authorized_repository, get_current_user
from app.security.secret_redactor import redact_secrets
from app.services.github_service import github_service

router = APIRouter(prefix="/api/github", tags=["GitHub Integration"])


def _get_user_github_token(db: Session, user_id: int) -> str | None:
    integration = (
        db.query(GitHubIntegration)
        .filter(GitHubIntegration.user_id == user_id)
        .order_by(GitHubIntegration.id.desc())
        .first()
    )
    if not integration:
        return None
    return decrypt_secret(integration.encrypted_access_token)


@router.get("/status", response_model=GitHubStatusResponse)
def github_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GitHubStatusResponse:
    """Return whether the current user has linked a GitHub account."""
    settings = get_settings()
    integration = (
        db.query(GitHubIntegration)
        .filter(GitHubIntegration.user_id == current_user.id)
        .order_by(GitHubIntegration.id.desc())
        .first()
    )
    oauth_configured = bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET)
    if not integration:
        return GitHubStatusResponse(connected=False, oauth_configured=oauth_configured)
    return GitHubStatusResponse(
        connected=True,
        github_username=integration.github_username,
        avatar_url=integration.avatar_url,
        token_scope=integration.token_scope,
        oauth_configured=oauth_configured,
    )


@router.get("/oauth/url")
def get_oauth_url(
    include_private: bool = False,
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Generate a GitHub OAuth authorization URL with minimal scope."""
    settings = get_settings()
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GITHUB_CLIENT_ID is not configured on the server. Connect with a personal access token or configure OAuth credentials.",
        )
    state = f"{current_user.id}:{secrets.token_urlsafe(16)}"
    return {"url": github_service.build_oauth_authorize_url(state=state, include_private=include_private), "state": state}


@router.post("/oauth/callback", response_model=GitHubStatusResponse)
def oauth_callback(
    payload: GitHubOAuthCallbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GitHubStatusResponse:
    """Complete GitHub OAuth code exchange and store encrypted token."""
    try:
        token_data = github_service.exchange_code_for_token(payload.code)
        access_token = token_data["access_token"]
        scope = token_data.get("scope", "read:user")
        gh_user = github_service.get_authenticated_user(access_token)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return _save_integration(db, current_user.id, gh_user, access_token, scope)


@router.post("/connect-token", response_model=GitHubStatusResponse)
def connect_with_token(
    payload: GitHubConnectTokenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GitHubStatusResponse:
    """Connect GitHub account using a user-supplied OAuth/PAT token stored encrypted at rest."""
    try:
        gh_user = github_service.get_authenticated_user(payload.access_token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to validate GitHub token: {exc}",
        ) from exc

    return _save_integration(db, current_user.id, gh_user, payload.access_token, "user_token")


def _save_integration(
    db: Session,
    user_id: int,
    gh_user: dict[str, Any],
    access_token: str,
    scope: str,
) -> GitHubStatusResponse:
    existing = db.query(GitHubIntegration).filter(GitHubIntegration.user_id == user_id).first()
    encrypted = encrypt_secret(access_token)
    if existing:
        existing.github_user_id = str(gh_user["id"])
        existing.github_username = gh_user["login"]
        existing.avatar_url = gh_user.get("avatar_url")
        existing.encrypted_access_token = encrypted
        existing.token_scope = scope
    else:
        existing = GitHubIntegration(
            user_id=user_id,
            github_user_id=str(gh_user["id"]),
            github_username=gh_user["login"],
            avatar_url=gh_user.get("avatar_url"),
            encrypted_access_token=encrypted,
            token_scope=scope,
        )
        db.add(existing)
    db.commit()
    record_audit_event(
        db,
        action="github.connected",
        resource_type="github_integration",
        resource_id=existing.id,
        user_id=user_id,
        details={"github_username": gh_user["login"]},
    )
    settings = get_settings()
    return GitHubStatusResponse(
        connected=True,
        github_username=existing.github_username,
        avatar_url=existing.avatar_url,
        token_scope=existing.token_scope,
        oauth_configured=bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
    )


@router.delete("/disconnect")
def disconnect_github(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Remove stored encrypted GitHub credentials for the current user."""
    db.query(GitHubIntegration).filter(GitHubIntegration.user_id == current_user.id).delete()
    db.commit()
    record_audit_event(
        db,
        action="github.disconnected",
        resource_type="user",
        resource_id=current_user.id,
        user_id=current_user.id,
    )
    return {"status": "disconnected"}


@router.get("/repositories")
def list_github_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List GitHub repositories accessible to the connected user."""
    token = _get_user_github_token(db, current_user.id)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connect your GitHub account first to list your repositories.",
        )
    try:
        repos = github_service.list_user_repositories(token)
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "full_name": r["full_name"],
                "private": r["private"],
                "description": r.get("description"),
                "default_branch": r.get("default_branch", "main"),
                "html_url": r["html_url"],
                "language": r.get("language"),
                "updated_at": r.get("updated_at"),
            }
            for r in repos
        ]
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/repositories/{repo_id}/compare")
def compare_repository_commits(
    base: str,
    head: str,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compare two branches or commit SHAs on GitHub."""
    if repo.source_type != "github":
        raise HTTPException(status_code=400, detail="Commit comparison is available for GitHub repositories.")
    token = _get_user_github_token(db, current_user.id)
    try:
        comparison = github_service.compare_commits(repo.full_name, base, head, token=token)
        return {
            "status": comparison.get("status"),
            "ahead_by": comparison.get("ahead_by", 0),
            "behind_by": comparison.get("behind_by", 0),
            "total_commits": comparison.get("total_commits", 0),
            "files": [
                {
                    "filename": f["filename"],
                    "status": f["status"],
                    "additions": f["additions"],
                    "deletions": f["deletions"],
                    "patch": f.get("patch", ""),
                }
                for f in comparison.get("files", [])
            ],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub compare failed: {exc}") from exc


@router.get("/repositories/{repo_id}/pull-requests")
def list_pull_requests(
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List local analyzed PR reviews and (for GitHub repos) live open PRs."""
    saved = (
        db.query(PullRequestReview)
        .filter(PullRequestReview.repository_id == repo.id)
        .order_by(PullRequestReview.created_at.desc())
        .all()
    )
    live_prs: list[dict[str, Any]] = []
    if repo.source_type == "github":
        token = _get_user_github_token(db, current_user.id)
        try:
            raw_prs = github_service.list_pull_requests(repo.full_name, token=token)
            live_prs = [
                {
                    "number": pr["number"],
                    "title": pr["title"],
                    "state": pr["state"],
                    "head_branch": pr["head"]["ref"],
                    "base_branch": pr["base"]["ref"],
                    "head_sha": pr["head"]["sha"],
                    "author": pr["user"]["login"],
                    "html_url": pr["html_url"],
                }
                for pr in raw_prs
            ]
        except Exception:
            live_prs = []

    return {
        "live_pull_requests": live_prs,
        "analyzed_reviews": [
            {
                "id": r.id,
                "pr_number": r.pr_number,
                "pr_title": r.pr_title,
                "head_branch": r.head_branch,
                "base_branch": r.base_branch,
                "author": r.author,
                "status": r.status,
                "summary": r.summary,
                "suggestions": r.suggestions_json,
                "posted_comment_url": r.posted_comment_url,
                "created_at": r.created_at,
            }
            for r in saved
        ],
    }


@router.post("/repositories/{repo_id}/pull-requests/analyze")
def analyze_pull_request(
    payload: PullRequestAnalyzeRequest,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Analyze a GitHub PR or submitted diff and generate review suggestions (never auto-posted)."""
    from app.services.static_analyzer import static_analyzer

    token = _get_user_github_token(db, current_user.id)
    files_to_review: list[dict[str, str]] = []

    if repo.source_type == "github" and not payload.diff_text:
        try:
            pr_files = github_service.get_pull_request_files(
                repo.full_name, payload.pr_number, token=token
            )
            for pf in pr_files:
                files_to_review.append(
                    {"filename": pf["filename"], "patch": pf.get("patch", "")}
                )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to fetch PR files: {exc}") from exc
    elif payload.diff_text:
        files_to_review.append({"filename": "submitted_diff.patch", "patch": payload.diff_text})
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide diff_text or select a GitHub-backed repository with a valid PR number.",
        )

    suggestions: list[dict[str, Any]] = []
    for item in files_to_review:
        patch_text = item["patch"]
        added_lines = [
            line[1:]
            for line in patch_text.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        ]
        snippet = "\n".join(added_lines)
        redacted_snippet, secret_matches = redact_secrets(snippet)
        for m in secret_matches:
            suggestions.append(
                {
                    "file_path": item["filename"],
                    "line": m.line_number,
                    "severity": "Critical",
                    "title": f"Potential {m.secret_type} secret introduced in PR",
                    "recommendation": "Remove hardcoded credential and move it to environment secrets.",
                }
            )
        if item["filename"].endswith((".py", ".js", ".ts", ".tsx", ".jsx")) and redacted_snippet.strip():
            findings = static_analyzer.analyze_text(item["filename"], redacted_snippet)
            for f in findings[:10]:
                suggestions.append(
                    {
                        "file_path": item["filename"],
                        "line": f.line_number,
                        "severity": f.severity,
                        "title": f.title,
                        "recommendation": f.recommended_solution,
                    }
                )

    summary = (
        f"Analyzed {len(files_to_review)} changed file(s) in PR #{payload.pr_number} "
        f"({payload.head_branch} -> {payload.base_branch}). Found {len(suggestions)} review suggestion(s). "
        "Explicit user approval is required before posting to GitHub."
    )
    pr_review = PullRequestReview(
        repository_id=repo.id,
        pr_number=payload.pr_number,
        pr_title=payload.pr_title,
        head_branch=payload.head_branch,
        base_branch=payload.base_branch,
        author=current_user.username,
        status="analyzed",
        summary=summary,
        suggestions_json=suggestions,
    )
    db.add(pr_review)
    db.commit()
    db.refresh(pr_review)
    return {
        "id": pr_review.id,
        "pr_number": pr_review.pr_number,
        "pr_title": pr_review.pr_title,
        "status": pr_review.status,
        "summary": pr_review.summary,
        "suggestions": pr_review.suggestions_json,
    }


@router.post("/repositories/{repo_id}/pull-requests/{pr_review_id}/approve")
def approve_and_optionally_post_pr_review(
    pr_review_id: int,
    payload: PullRequestApprovalRequest,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly approve a PR review and optionally post comment to GitHub."""
    pr_review = (
        db.query(PullRequestReview)
        .filter(PullRequestReview.id == pr_review_id, PullRequestReview.repository_id == repo.id)
        .first()
    )
    if not pr_review:
        raise HTTPException(status_code=404, detail="PR review record not found")

    if not payload.approved:
        pr_review.status = "rejected"
        db.commit()
        return {"id": pr_review.id, "status": pr_review.status}

    pr_review.status = "approved_to_post"
    pr_review.approved_by_user_id = current_user.id

    if payload.post_to_github:
        if repo.source_type != "github":
            raise HTTPException(status_code=400, detail="Cannot post comment for non-GitHub repository")
        token = _get_user_github_token(db, current_user.id)
        if not token:
            raise HTTPException(status_code=400, detail="Connect GitHub account to post PR comments")
        body = payload.comment_body or _format_pr_comment(pr_review)
        try:
            posted = github_service.post_pull_request_comment(
                repo.full_name, pr_review.pr_number, body, token=token
            )
            pr_review.posted_comment_url = posted.get("html_url")
            pr_review.status = "posted"
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to post PR comment: {exc}") from exc

    db.commit()
    record_audit_event(
        db,
        action="github.pr_review_approved",
        resource_type="pull_request_review",
        resource_id=pr_review.id,
        user_id=current_user.id,
        details={"posted": payload.post_to_github, "pr_number": pr_review.pr_number},
    )
    return {
        "id": pr_review.id,
        "status": pr_review.status,
        "posted_comment_url": pr_review.posted_comment_url,
    }


def _format_pr_comment(pr_review: PullRequestReview) -> str:
    lines = [
        f"## CodeGuard AI Review for PR #{pr_review.pr_number}",
        "",
        pr_review.summary,
        "",
    ]
    for s in pr_review.suggestions_json[:15]:
        lines.append(
            f"- **[{s.get('severity', 'Medium')}]** `{s.get('file_path')}:{s.get('line')}` — {s.get('title')}: {s.get('recommendation')}"
        )
    return "\n".join(lines)


@router.post("/webhook")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str = Header(default="ping"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive GitHub webhooks with strict HMAC-SHA256 signature verification."""
    raw_body = await request.body()
    if not github_service.verify_webhook_signature(raw_body, x_hub_signature_256):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    payload = await request.json()
    repo_full_name = payload.get("repository", {}).get("full_name")
    record_audit_event(
        db,
        action=f"github.webhook.{x_github_event}",
        resource_type="webhook",
        resource_id=repo_full_name,
        ip_address=request.client.host if request.client else None,
        details={"event": x_github_event, "repository": repo_full_name},
    )
    return {"accepted": True, "event": x_github_event, "repository": repo_full_name}
