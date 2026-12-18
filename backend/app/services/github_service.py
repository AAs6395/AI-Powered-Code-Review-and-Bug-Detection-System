"""GitHub REST API, OAuth, PR review, and webhook signature verification service."""

import hashlib
import hmac
import urllib.parse
from typing import Any

import httpx

from app.core.config import get_settings


class GitHubService:
    """Async/sync wrapper around GitHub OAuth and REST API v3."""

    API_BASE = "https://api.github.com"

    def __init__(self) -> None:
        self._settings = get_settings()

    def build_oauth_authorize_url(self, state: str, include_private: bool = False) -> str:
        """Build GitHub OAuth authorization URL requesting minimal required scopes."""
        scope = "read:user repo" if include_private else "read:user public_repo"
        params = {
            "client_id": self._settings.GITHUB_CLIENT_ID,
            "redirect_uri": self._settings.GITHUB_REDIRECT_URI,
            "scope": scope,
            "state": state,
        }
        return f"https://github.com/login/oauth/authorize?{urllib.parse.urlencode(params)}"

    def exchange_code_for_token(self, code: str) -> dict[str, Any]:
        """Exchange OAuth authorization code for an access token."""
        if not self._settings.GITHUB_CLIENT_ID or not self._settings.GITHUB_CLIENT_SECRET:
            raise ValueError("GitHub OAuth client ID/secret are not configured.")

        resp = httpx.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": self._settings.GITHUB_CLIENT_ID,
                "client_secret": self._settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": self._settings.GITHUB_REDIRECT_URI,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise ValueError(data.get("error_description") or data["error"])
        return data

    def _headers(self, token: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CodeGuard-AI",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def get_authenticated_user(self, token: str) -> dict[str, Any]:
        """Fetch GitHub user profile for a token."""
        resp = httpx.get(f"{self.API_BASE}/user", headers=self._headers(token), timeout=15.0)
        resp.raise_for_status()
        return resp.json()

    def list_user_repositories(self, token: str, per_page: int = 50) -> list[dict[str, Any]]:
        """List repositories accessible to the authenticated GitHub user."""
        resp = httpx.get(
            f"{self.API_BASE}/user/repos",
            headers=self._headers(token),
            params={"sort": "updated", "per_page": per_page, "affiliation": "owner,collaborator"},
            timeout=20.0,
        )
        resp.raise_for_status()
        return resp.json()

    def get_repository_metadata(self, full_name: str, token: str | None = None) -> dict[str, Any]:
        """Fetch repository metadata (default branch, visibility, etc.)."""
        resp = httpx.get(
            f"{self.API_BASE}/repos/{full_name}",
            headers=self._headers(token),
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()

    def list_branches(self, full_name: str, token: str | None = None) -> list[dict[str, Any]]:
        """List branches for a GitHub repository."""
        resp = httpx.get(
            f"{self.API_BASE}/repos/{full_name}/branches",
            headers=self._headers(token),
            params={"per_page": 100},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()

    def compare_commits(
        self, full_name: str, base: str, head: str, token: str | None = None
    ) -> dict[str, Any]:
        """Compare two commits or branches via GitHub REST API."""
        resp = httpx.get(
            f"{self.API_BASE}/repos/{full_name}/compare/{base}...{head}",
            headers=self._headers(token),
            timeout=20.0,
        )
        resp.raise_for_status()
        return resp.json()

    def list_pull_requests(
        self, full_name: str, state: str = "open", token: str | None = None
    ) -> list[dict[str, Any]]:
        """List pull requests for a repository."""
        resp = httpx.get(
            f"{self.API_BASE}/repos/{full_name}/pulls",
            headers=self._headers(token),
            params={"state": state, "per_page": 30},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()

    def get_pull_request_files(
        self, full_name: str, pr_number: int, token: str | None = None
    ) -> list[dict[str, Any]]:
        """Fetch changed files and patches for a GitHub pull request."""
        resp = httpx.get(
            f"{self.API_BASE}/repos/{full_name}/pulls/{pr_number}/files",
            headers=self._headers(token),
            params={"per_page": 100},
            timeout=20.0,
        )
        resp.raise_for_status()
        return resp.json()

    def post_pull_request_comment(
        self, full_name: str, pr_number: int, body: str, token: str
    ) -> dict[str, Any]:
        """Post a human-approved review comment to a GitHub pull request."""
        resp = httpx.post(
            f"{self.API_BASE}/repos/{full_name}/issues/{pr_number}/comments",
            headers=self._headers(token),
            json={"body": body},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()

    def verify_webhook_signature(self, payload_body: bytes, signature_header: str | None) -> bool:
        """Verify GitHub X-Hub-Signature-256 HMAC signature in constant time."""
        secret = self._settings.GITHUB_WEBHOOK_SECRET
        if not secret or not signature_header:
            return False
        if not signature_header.startswith("sha256="):
            return False
        expected_sig = "sha256=" + hmac.new(
            secret.encode("utf-8"), payload_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected_sig, signature_header)


github_service = GitHubService()
