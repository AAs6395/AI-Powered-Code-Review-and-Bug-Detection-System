"""Pytest fixtures configuring an isolated SQLite database and FastAPI TestClient."""

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TMP_ROOT = tempfile.mkdtemp(prefix="codeguard_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_ROOT) / 'test_codeguard.db'}"
os.environ["QDRANT_LOCAL_PATH"] = str(Path(_TMP_ROOT) / "qdrant")
os.environ["REPO_STORAGE_PATH"] = str(Path(_TMP_ROOT) / "repos")
os.environ["USE_LOCAL_EMBEDDINGS"] = "false"
os.environ["SECRET_KEY"] = "test-secret-key-at-least-32-bytes-long"
os.environ["GITHUB_WEBHOOK_SECRET"] = "test-webhook-secret"

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client() -> TestClient:
    """Return FastAPI TestClient instance."""
    with TestClient(app) as tc:
        yield tc


def register_and_login(client: TestClient, email: str, username: str, password: str = "StrongPass123!") -> str:
    """Helper to register a user and return a valid JWT bearer token."""
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "username": username, "password": password, "full_name": username},
    )
    if resp.status_code == 201:
        return resp.json()["access_token"]
    login_resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200
    return login_resp.json()["access_token"]
