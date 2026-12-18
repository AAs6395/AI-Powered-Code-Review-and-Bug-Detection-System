"""Repository import (GitHub, ZIP, file upload), explorer, branch sync, and indexing routes."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import CodeChunk, GitHubIntegration, Repository, RepositoryBranch, SourceFile, User
from app.schemas.schemas import (
    BranchSwitchRequest,
    GitHubImportRequest,
    RepositoryResponse,
    SourceFileDetailResponse,
    SourceFileResponse,
)
from app.security.audit import record_audit_event
from app.security.crypto import decrypt_secret
from app.security.deps import get_authorized_repository, get_current_user
from app.services.github_service import github_service
from app.services.ingestion_service import (
    ingestion_service,
    parse_github_repo_slug,
    sanitize_repo_folder_name,
)
from app.services.language_registry import get_language_matrix

router = APIRouter(prefix="/api/repositories", tags=["Repositories"])


def _get_user_gh_token(db: Session, user_id: int) -> str | None:
    rec = (
        db.query(GitHubIntegration)
        .filter(GitHubIntegration.user_id == user_id)
        .order_by(GitHubIntegration.id.desc())
        .first()
    )
    return decrypt_secret(rec.encrypted_access_token) if rec else None


@router.get("/languages")
def list_supported_languages() -> list[dict[str, Any]]:
    """Return supported programming languages and feature capability matrix."""
    return get_language_matrix()


@router.get("", response_model=list[RepositoryResponse])
def list_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RepositoryResponse]:
    """List repositories owned by the authenticated user."""
    repos = (
        db.query(Repository)
        .filter(Repository.owner_id == current_user.id)
        .order_by(Repository.updated_at.desc())
        .all()
    )
    return [RepositoryResponse.model_validate(r) for r in repos]


@router.get("/{repo_id}", response_model=RepositoryResponse)
def get_repository(
    repo: Repository = Depends(get_authorized_repository),
) -> RepositoryResponse:
    """Get metadata for a specific authorized repository."""
    return RepositoryResponse.model_validate(repo)


@router.post("/import/github", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
def import_github_repository(
    payload: GitHubImportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Import a public or authorized private GitHub repository and index it."""
    raw_ref = payload.full_name or payload.repo_url
    if not raw_ref:
        raise HTTPException(status_code=400, detail="Provide repo_url or full_name")
    try:
        full_name = parse_github_repo_slug(raw_ref)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    token = _get_user_gh_token(db, current_user.id)
    if payload.is_private and not token:
        raise HTTPException(
            status_code=400,
            detail="Connect your GitHub account before importing a private repository.",
        )

    default_branch = payload.branch or "main"
    gh_repo_id = None
    description = None
    is_private = payload.is_private
    try:
        meta = github_service.get_repository_metadata(full_name, token=token)
        default_branch = meta.get("default_branch", default_branch)
        gh_repo_id = str(meta.get("id"))
        description = meta.get("description")
        is_private = bool(meta.get("private", is_private))
    except Exception:
        pass

    selected_branch = payload.branch or default_branch
    settings = get_settings()
    slug_dir = sanitize_repo_folder_name(f"u{current_user.id}_{full_name}")
    target_dir = Path(settings.REPO_STORAGE_PATH) / slug_dir

    try:
        clone_info = ingestion_service.clone_github_repository(
            full_name, target_dir, branch=selected_branch, token=token
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to clone repository: {exc}") from exc

    repo = Repository(
        owner_id=current_user.id,
        name=full_name.split("/")[-1],
        full_name=full_name,
        description=description,
        source_type="github",
        github_url=f"https://github.com/{full_name}",
        github_repo_id=gh_repo_id,
        is_private=is_private,
        default_branch=default_branch,
        selected_branch=clone_info.get("branch", selected_branch),
        local_path=str(target_dir),
        last_commit_sha=clone_info.get("commit_sha"),
        status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    ingestion_service.index_repository(db, repo)
    db.refresh(repo)
    record_audit_event(
        db,
        action="repo.import.github",
        resource_type="repository",
        resource_id=repo.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"full_name": full_name, "branch": repo.selected_branch},
    )
    return RepositoryResponse.model_validate(repo)


@router.post("/import/zip", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def import_zip_repository(
    request: Request,
    name: str = Form(..., min_length=1, max_length=150),
    description: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Import source code from a ZIP archive with ZIP-slip validation and incremental indexing."""
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Only .zip archives are accepted")

    raw_bytes = await file.read()
    settings = get_settings()
    slug_dir = sanitize_repo_folder_name(f"u{current_user.id}_{name}")
    target_dir = Path(settings.REPO_STORAGE_PATH) / slug_dir

    try:
        saved = ingestion_service.extract_zip_safely(raw_bytes, target_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not saved:
        raise HTTPException(status_code=400, detail="No valid non-binary source files found in archive")

    repo = Repository(
        owner_id=current_user.id,
        name=name,
        full_name=f"{current_user.username}/{name}",
        description=description or f"Uploaded ZIP archive ({file.filename})",
        source_type="zip",
        default_branch="main",
        selected_branch="main",
        local_path=str(target_dir),
        status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    ingestion_service.index_repository(db, repo)
    db.refresh(repo)
    record_audit_event(
        db,
        action="repo.import.zip",
        resource_type="repository",
        resource_id=repo.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"filename": file.filename, "files_extracted": len(saved)},
    )
    return RepositoryResponse.model_validate(repo)


@router.post("/import/files", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
async def import_individual_files(
    request: Request,
    name: str = Form(..., min_length=1, max_length=150),
    description: str | None = Form(default=None),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    """Import one or more individual source code files."""
    if not files:
        raise HTTPException(status_code=400, detail="Upload at least one source file")

    file_tuples: list[tuple[str, bytes]] = []
    for uf in files:
        fname = uf.filename or "untitled.py"
        file_tuples.append((fname, await uf.read()))

    settings = get_settings()
    slug_dir = sanitize_repo_folder_name(f"u{current_user.id}_{name}")
    target_dir = Path(settings.REPO_STORAGE_PATH) / slug_dir
    try:
        saved = ingestion_service.save_uploaded_files(file_tuples, target_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not saved:
        raise HTTPException(status_code=400, detail="No supported source files found in upload")

    repo = Repository(
        owner_id=current_user.id,
        name=name,
        full_name=f"{current_user.username}/{name}",
        description=description or f"Direct upload ({len(saved)} file(s))",
        source_type="upload",
        default_branch="main",
        selected_branch="main",
        local_path=str(target_dir),
        status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    ingestion_service.index_repository(db, repo)
    db.refresh(repo)
    record_audit_event(
        db,
        action="repo.import.files",
        resource_type="repository",
        resource_id=repo.id,
        user_id=current_user.id,
        ip_address=request.client.host if request.client else None,
        details={"files_uploaded": saved},
    )
    return RepositoryResponse.model_validate(repo)


@router.post("/{repo_id}/index")
def reindex_repository(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run incremental indexing (SHA-256 diff + AST/Tree-sitter chunks + RAG vectors)."""
    return ingestion_service.index_repository(db, repo)


@router.post("/{repo_id}/sync")
def sync_repository(
    payload: BranchSwitchRequest | None = None,
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Synchronize a GitHub repository (optionally switching branch) and incrementally re-index."""
    target_branch = payload.branch_name if payload else repo.selected_branch
    if repo.source_type == "github":
        token = _get_user_gh_token(db, current_user.id)
        try:
            info = ingestion_service.sync_github_repository(repo, branch=target_branch, token=token)
            repo.selected_branch = info.get("branch", target_branch)
            repo.last_commit_sha = info.get("commit_sha")
            db.commit()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Sync failed: {exc}") from exc
    return ingestion_service.index_repository(db, repo)


@router.get("/{repo_id}/branches")
def list_repository_branches(
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List local tracked branches and (for GitHub repos) remote branches."""
    if repo.source_type == "github":
        token = _get_user_gh_token(db, current_user.id)
        try:
            remote_branches = github_service.list_branches(repo.full_name, token=token)
            return [
                {
                    "name": b["name"],
                    "commit_sha": b.get("commit", {}).get("sha"),
                    "is_selected": b["name"] == repo.selected_branch,
                }
                for b in remote_branches
            ]
        except Exception:
            pass
    branches = db.query(RepositoryBranch).filter(RepositoryBranch.repository_id == repo.id).all()
    return [
        {"name": b.name, "commit_sha": b.commit_sha, "is_selected": b.name == repo.selected_branch}
        for b in branches
    ]


@router.get("/{repo_id}/tree")
def get_directory_tree(
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Return nested directory structure for the repository explorer."""
    files = db.query(SourceFile).filter(SourceFile.repository_id == repo.id).all()
    return ingestion_service.build_directory_tree(files)


@router.get("/{repo_id}/files", response_model=list[SourceFileResponse])
def list_source_files(
    language: str | None = None,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> list[SourceFileResponse]:
    """List indexed source files with optional language filtering."""
    q = db.query(SourceFile).filter(SourceFile.repository_id == repo.id)
    if language:
        q = q.filter(SourceFile.language == language)
    files = q.order_by(SourceFile.file_path.asc()).all()
    return [SourceFileResponse.model_validate(f) for f in files]


@router.get("/{repo_id}/files/content", response_model=SourceFileDetailResponse)
def get_file_content(
    file_path: str,
    repo: Repository = Depends(get_authorized_repository),
    db: Session = Depends(get_db),
) -> SourceFileDetailResponse:
    """Return full file content plus parsed AST/Tree-sitter symbol chunks."""
    sf = (
        db.query(SourceFile)
        .filter(SourceFile.repository_id == repo.id, SourceFile.file_path == file_path)
        .first()
    )
    if not sf:
        raise HTTPException(status_code=404, detail="Source file not found")

    chunks = (
        db.query(CodeChunk)
        .filter(CodeChunk.source_file_id == sf.id)
        .order_by(CodeChunk.start_line.asc())
        .all()
    )
    return SourceFileDetailResponse(
        id=sf.id,
        file_path=sf.file_path,
        language=sf.language,
        size_bytes=sf.size_bytes,
        loc=sf.loc,
        content_hash=sf.content_hash,
        indexed_at=sf.indexed_at,
        content=sf.content,
        chunks=[
            {
                "id": c.id,
                "symbol_name": c.symbol_name,
                "symbol_type": c.symbol_type,
                "start_line": c.start_line,
                "end_line": c.end_line,
                "signature": c.signature,
                "docstring": c.docstring,
                "calls": c.calls_json,
                "imports": c.imports_json,
            }
            for c in chunks
        ],
    )


@router.delete("/{repo_id}")
def delete_repository(
    repo: Repository = Depends(get_authorized_repository),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a repository and its indexed artifacts."""
    db.delete(repo)
    db.commit()
    record_audit_event(
        db,
        action="repo.delete",
        resource_type="repository",
        resource_id=repo.id,
        user_id=current_user.id,
    )
    return {"status": "deleted"}
