"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized typed settings for CodeGuard AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CodeGuard AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "codeguard-dev-secret-key-change-in-production-32bytes"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    DATABASE_URL: str = "sqlite:///./data/codeguard.db"

    QDRANT_URL: str = ""
    QDRANT_API_KEY: str = ""
    QDRANT_LOCAL_PATH: str = "./data/qdrant"
    QDRANT_COLLECTION: str = "codeguard_chunks"

    REDIS_URL: str = "redis://localhost:6379/0"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5-coder:7b"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    USE_LOCAL_EMBEDDINGS: bool = True

    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    GITHUB_REDIRECT_URI: str = "http://localhost:5173/auth/github/callback"
    GITHUB_WEBHOOK_SECRET: str = ""

    REPO_STORAGE_PATH: str = "./data/repos"
    MAX_UPLOAD_SIZE_MB: int = 50
    TEST_EXECUTION_TIMEOUT_SECONDS: int = 30
    USE_DOCKER_SANDBOX: bool = False
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120

    def ensure_directories(self) -> None:
        """Create required local storage directories if missing."""
        Path(self.REPO_STORAGE_PATH).mkdir(parents=True, exist_ok=True)
        Path("./data").mkdir(parents=True, exist_ok=True)
        if self.QDRANT_LOCAL_PATH:
            Path(self.QDRANT_LOCAL_PATH).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings
