"""FastAPI application entrypoint for CodeGuard AI."""

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analysis, analytics, auth, evaluation, github, rag, repositories, tests_routes
from app.core.config import get_settings
from app.core.database import engine, init_db
from sqlalchemy import text


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize relational tables and storage directories on startup."""
    init_db()
    yield


settings = get_settings()

app = FastAPI(
    title="CodeGuard AI API",
    description=(
        "Intelligent Code Review, Bug Detection, Security Scanning, "
        "Automated Test Generation, and Repository-Level Hybrid RAG System."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(github.router)
app.include_router(repositories.router)
app.include_router(analysis.router)
app.include_router(rag.router)
app.include_router(tests_routes.router)
app.include_router(analytics.router)
app.include_router(evaluation.router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, Any]:
    """Liveness health check endpoint."""
    return {"status": "ok", "service": settings.APP_NAME, "env": settings.APP_ENV}


@app.get("/health/ready", tags=["Health"])
def readiness_check() -> dict[str, Any]:
    """Readiness probe verifying database connectivity."""
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_ok = True
    except Exception:
        db_ok = False

    return {
        "status": "ready" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
    }
