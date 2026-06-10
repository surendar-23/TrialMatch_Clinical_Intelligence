from __future__ import annotations

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────────
    APP_NAME: str = "TrialMatch Backend"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False

    # ── MySQL ─────────────────────────────────────────────────────────────────
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str  # required — set in .env
    DB_PASSWORD: str  # required — set in .env
    DB_NAME: str = "clinical_trial_matching_nlp"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # ── Claude CLI ───────────────────────────────────────────────────────────
    # NLP parsing uses the local `claude --print` subprocess (Claude Code CLI).
    # No API key needed — Claude Code handles authentication.
    CLAUDE_CLI_TIMEOUT: int = 120  # seconds per criterion parse call

    # ── Security ──────────────────────────────────────────────────────────────
    SECRET_KEY: str  # required — set in .env, generate with: python -c "import secrets; print(secrets.token_hex(32))"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── CORS ──────────────────────────────────────────────────────────────────
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # ── Worker ───────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def split_cors(cls, v: str | list[str]) -> list[str]:
        """Allow comma-separated string in .env as well as a list."""
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @property
    def database_url(self) -> str:
        """Async SQLAlchemy connection URL for aiomysql."""
        return (
            f"mysql+aiomysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )


settings = Settings()
