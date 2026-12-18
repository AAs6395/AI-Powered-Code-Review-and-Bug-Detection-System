"""Unified diff generation and human-approved patch application service."""

import difflib
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.entities import Repository, SourceFile, SuggestedPatch


def create_unified_diff(file_path: str, original_code: str, patched_code: str) -> str:
    """Generate a standard unified diff string between original and patched source."""
    orig_lines = original_code.splitlines(keepends=True)
    new_lines = patched_code.splitlines(keepends=True)
    diff = difflib.unified_diff(
        orig_lines,
        new_lines,
        fromfile=f"a/{file_path}",
        tofile=f"b/{file_path}",
        lineterm="",
    )
    return "".join(diff)


def apply_approved_patch(
    db: Session,
    repo: Repository,
    patch: SuggestedPatch,
    user_id: int,
    apply_to_workspace: bool = False,
) -> SuggestedPatch:
    """Record explicit user approval and optionally write patched code to local workspace."""
    patch.approval_status = "approved"
    patch.approved_by_user_id = user_id
    patch.approved_at = datetime.now(timezone.utc)

    if apply_to_workspace:
        root = Path(repo.local_path).resolve()
        target = (root / patch.file_path).resolve()
        if not target.is_relative_to(root):
            raise ValueError("Unsafe patch target path")
        target.write_text(patch.patched_code, encoding="utf-8")

        sf = (
            db.query(SourceFile)
            .filter(SourceFile.repository_id == repo.id, SourceFile.file_path == patch.file_path)
            .first()
        )
        if sf:
            sf.content = patch.patched_code
            sf.loc = len(patch.patched_code.splitlines())

        patch.approval_status = "applied"
        patch.applied_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(patch)
    return patch
