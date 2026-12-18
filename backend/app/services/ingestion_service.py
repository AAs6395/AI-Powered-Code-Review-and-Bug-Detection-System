"""Repository ingestion, file filtering, ZIP extraction, and incremental indexing."""

import hashlib
import io
import os
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

from git import Repo as GitRepo
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import CodeChunk, Repository, RepositoryBranch, SourceFile
from app.services.code_parser import code_parser
from app.services.language_registry import detect_language

EXCLUDED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "coverage",
    ".idea",
    ".vscode",
    "target",
    "vendor",
}

EXCLUDED_FILE_PATTERNS = (
    ".pyc",
    ".pyo",
    ".so",
    ".dll",
    ".exe",
    ".bin",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".svg",
    ".ico",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".lock",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
)

SECRET_CONFIG_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "id_rsa",
    "id_ed25519",
    "secrets.yaml",
    "secrets.yml",
    "credentials.json",
}


def should_exclude_path(rel_path: str) -> bool:
    """Return True if a relative file path belongs to excluded dirs, binaries, or secrets."""
    parts = Path(rel_path).parts
    for part in parts[:-1]:
        if part in EXCLUDED_DIRS or part.startswith(".git"):
            return True
    filename = parts[-1] if parts else ""
    lower_name = filename.lower()
    if lower_name in SECRET_CONFIG_FILENAMES or (
        lower_name.startswith(".env.") and lower_name != ".env.example"
    ):
        return True
    if any(lower_name.endswith(ext) for ext in EXCLUDED_FILE_PATTERNS):
        return True
    return False


def is_binary_bytes(raw: bytes) -> bool:
    """Heuristic check for binary files using NUL bytes."""
    return b"\x00" in raw[:4096]


def sanitize_repo_folder_name(name: str) -> str:
    """Convert arbitrary repo name into a safe filesystem directory slug."""
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name).strip("_")
    return cleaned or "repository"


def parse_github_repo_slug(repo_url_or_slug: str) -> str:
    """Extract 'owner/repo' from a GitHub URL or slug."""
    text = repo_url_or_slug.strip().rstrip("/")
    if text.endswith(".git"):
        text = text[:-4]
    if text.startswith("http://") or text.startswith("https://"):
        parsed = urlparse(text)
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise ValueError("Invalid GitHub repository URL")
        return f"{parts[0]}/{parts[1]}"
    if "/" in text and len(text.split("/")) == 2:
        return text
    raise ValueError("Provide a GitHub URL or owner/repo slug")


class RepositoryIngestionService:
    """Handles cloning, ZIP/file uploads, directory trees, and incremental AST indexing."""

    def __init__(self) -> None:
        self._settings = get_settings()

    def clone_github_repository(
        self,
        full_name: str,
        target_dir: Path,
        branch: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Clone a GitHub repository safely without persisting credentials in .git/config."""
        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        public_url = f"https://github.com/{full_name}.git"
        clone_url = public_url
        if token:
            parsed = urlparse(public_url)
            clone_url = urlunparse(parsed._replace(netloc=f"x-access-token:{token}@{parsed.netloc}"))

        kwargs: dict[str, Any] = {"depth": 1}
        if branch:
            kwargs["branch"] = branch

        repo = GitRepo.clone_from(clone_url, str(target_dir), **kwargs)
        # Immediately strip any token from git remote origin URL so credentials are never saved on disk
        try:
            with repo.remotes.origin.config_writer as cw:
                cw.set("url", public_url)
        except Exception:
            pass

        head_sha = repo.head.commit.hexsha if repo.head.is_valid() else None
        active_branch = branch or (repo.active_branch.name if not repo.head.is_detached else "main")
        return {"commit_sha": head_sha, "branch": active_branch}

    def sync_github_repository(
        self,
        repo: Repository,
        branch: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Re-sync an existing GitHub repository on the selected branch."""
        target_branch = branch or repo.selected_branch
        return self.clone_github_repository(
            repo.full_name, Path(repo.local_path), branch=target_branch, token=token
        )

    def extract_zip_safely(self, zip_bytes: bytes, target_dir: Path) -> list[str]:
        """Extract ZIP archive while preventing ZIP-slip traversal and enforcing size limits."""
        max_bytes = self._settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if len(zip_bytes) > max_bytes:
            raise ValueError(f"Upload exceeds maximum allowed size of {self._settings.MAX_UPLOAD_SIZE_MB} MB")

        if target_dir.exists():
            shutil.rmtree(target_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        resolved_root = target_dir.resolve()

        saved_files: list[str] = []
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > max_bytes * 4:
                raise ValueError("Archive uncompressed size exceeds safety limit")

            for member in zf.infolist():
                if member.is_dir():
                    continue
                norm_name = member.filename.replace("\\", "/").lstrip("/")
                if not norm_name or should_exclude_path(norm_name):
                    continue
                dest = (target_dir / norm_name).resolve()
                if not dest.is_relative_to(resolved_root):
                    raise ValueError(f"Blocked unsafe archive path: {member.filename}")
                raw = zf.read(member)
                if is_binary_bytes(raw):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(raw)
                saved_files.append(norm_name)

        return saved_files

    def save_uploaded_files(
        self, files: list[tuple[str, bytes]], target_dir: Path
    ) -> list[str]:
        """Persist individually uploaded source files safely."""
        target_dir.mkdir(parents=True, exist_ok=True)
        resolved_root = target_dir.resolve()
        max_bytes = self._settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024

        saved: list[str] = []
        for rel_name, content_bytes in files:
            if len(content_bytes) > max_bytes:
                raise ValueError(f"File '{rel_name}' exceeds {self._settings.MAX_UPLOAD_SIZE_MB} MB limit")
            clean_rel = rel_name.replace("\\", "/").lstrip("/")
            if should_exclude_path(clean_rel) or is_binary_bytes(content_bytes):
                continue
            dest = (target_dir / clean_rel).resolve()
            if not dest.is_relative_to(resolved_root):
                raise ValueError(f"Blocked unsafe file path: {rel_name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content_bytes)
            saved.append(clean_rel)
        return saved

    def index_repository(self, db: Session, repo: Repository) -> dict[str, Any]:
        """Incrementally index repository files, AST/Tree-sitter chunks, and RAG vectors."""
        from app.services.rag_service import rag_service

        root = Path(repo.local_path)
        if not root.exists():
            raise FileNotFoundError(f"Repository workspace path not found: {repo.local_path}")

        repo.status = "indexing"
        db.commit()

        existing_files: dict[str, SourceFile] = {
            sf.file_path: sf
            for sf in db.query(SourceFile).filter(SourceFile.repository_id == repo.id).all()
        }

        discovered_paths: set[str] = set()
        added_count = 0
        updated_count = 0
        unchanged_count = 0
        total_loc = 0
        indexed_files_count = 0
        all_chunks_for_rag: list[CodeChunk] = []

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS and not d.startswith(".git")]
            for fname in filenames:
                abs_path = Path(dirpath) / fname
                rel_path = abs_path.relative_to(root).as_posix()
                if should_exclude_path(rel_path):
                    continue
                language = detect_language(rel_path)
                if not language:
                    continue

                raw = abs_path.read_bytes()
                if is_binary_bytes(raw):
                    continue
                content = raw.decode("utf-8", errors="replace")
                content_hash = hashlib.sha256(raw).hexdigest()
                loc = len(content.splitlines())
                discovered_paths.add(rel_path)
                total_loc += loc
                indexed_files_count += 1

                existing = existing_files.get(rel_path)
                if existing and existing.content_hash == content_hash:
                    unchanged_count += 1
                    existing_chunks = (
                        db.query(CodeChunk).filter(CodeChunk.source_file_id == existing.id).all()
                    )
                    all_chunks_for_rag.extend(existing_chunks)
                    continue

                if existing:
                    existing.content_hash = content_hash
                    existing.size_bytes = len(raw)
                    existing.loc = loc
                    existing.content = content
                    existing.language = language
                    existing.indexed_at = datetime.now(timezone.utc)
                    db.query(CodeChunk).filter(CodeChunk.source_file_id == existing.id).delete()
                    source_file = existing
                    updated_count += 1
                else:
                    source_file = SourceFile(
                        repository_id=repo.id,
                        file_path=rel_path,
                        language=language,
                        content_hash=content_hash,
                        size_bytes=len(raw),
                        loc=loc,
                        content=content,
                        is_binary=False,
                    )
                    db.add(source_file)
                    db.flush()
                    added_count += 1

                parse_res = code_parser.parse_file(rel_path, content, language)
                for chunk in parse_res.chunks:
                    db_chunk = CodeChunk(
                        repository_id=repo.id,
                        source_file_id=source_file.id,
                        file_path=rel_path,
                        language=language,
                        symbol_name=chunk.symbol_name,
                        symbol_type=chunk.symbol_type,
                        start_line=chunk.start_line,
                        end_line=chunk.end_line,
                        signature=chunk.signature,
                        docstring=chunk.docstring,
                        imports_json=chunk.imports,
                        calls_json=chunk.calls,
                        variables_json=chunk.variables,
                        chunk_text=chunk.chunk_text,
                    )
                    db.add(db_chunk)
                    db.flush()
                    all_chunks_for_rag.append(db_chunk)

        # Remove deleted files
        deleted_count = 0
        for rel_path, old_file in existing_files.items():
            if rel_path not in discovered_paths:
                db.delete(old_file)
                deleted_count += 1

        # Ensure selected branch record exists
        branch_rec = (
            db.query(RepositoryBranch)
            .filter(
                RepositoryBranch.repository_id == repo.id,
                RepositoryBranch.name == repo.selected_branch,
            )
            .first()
        )
        if not branch_rec:
            db.add(
                RepositoryBranch(
                    repository_id=repo.id,
                    name=repo.selected_branch,
                    commit_sha=repo.last_commit_sha,
                    is_default=True,
                    is_selected=True,
                    last_synced_at=datetime.now(timezone.utc),
                )
            )

        repo.file_count = indexed_files_count
        repo.total_loc = total_loc
        repo.status = "ready"
        repo.last_indexed_at = datetime.now(timezone.utc)
        db.commit()

        # Index chunks into Qdrant + BM25 for repository-level hybrid RAG
        rag_stats = rag_service.index_repository_chunks(repo.id, all_chunks_for_rag, db)

        return {
            "repository_id": repo.id,
            "file_count": indexed_files_count,
            "total_loc": total_loc,
            "added_files": added_count,
            "updated_files": updated_count,
            "unchanged_files": unchanged_count,
            "deleted_files": deleted_count,
            "chunks_indexed": len(all_chunks_for_rag),
            "rag_stats": rag_stats,
        }

    def build_directory_tree(self, files: list[SourceFile]) -> list[dict[str, Any]]:
        """Build nested directory tree JSON from indexed SourceFile rows."""
        root: dict[str, Any] = {"dirs": {}, "files": []}
        for sf in sorted(files, key=lambda f: f.file_path):
            parts = sf.file_path.split("/")
            curr = root
            for folder in parts[:-1]:
                if folder not in curr["dirs"]:
                    curr["dirs"][folder] = {"dirs": {}, "files": []}
                curr = curr["dirs"][folder]
            curr["files"].append(
                {
                    "id": sf.id,
                    "name": parts[-1],
                    "path": sf.file_path,
                    "language": sf.language,
                    "loc": sf.loc,
                    "type": "file",
                }
            )

        def _convert(node: dict[str, Any], prefix: str = "") -> list[dict[str, Any]]:
            items: list[dict[str, Any]] = []
            for dname in sorted(node["dirs"].keys()):
                dpath = f"{prefix}/{dname}" if prefix else dname
                items.append(
                    {
                        "name": dname,
                        "path": dpath,
                        "type": "directory",
                        "children": _convert(node["dirs"][dname], dpath),
                    }
                )
            items.extend(node["files"])
            return items

        return _convert(root)


ingestion_service = RepositoryIngestionService()
