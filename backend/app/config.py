from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration. Copy .env.example to .env for local use."""

    model_config = SettingsConfigDict(
        env_prefix="RESOLVEFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    # Accepted so older .env files that use RESOLVEFLOW_ENV still work.
    env: Literal["development", "test", "production"] | None = None
    database_url: str = "sqlite:///./data/resolveflow.db"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    upload_dir: Path = Path("./data/uploads")
    max_upload_bytes: int = 12 * 1024 * 1024
    max_document_chars: int = 200_000
    chunk_size: int = 1100
    chunk_overlap: int = 160
    max_documents_per_case: int = 20

    llm_provider: Literal["auto", "google", "openai", "demo"] = "auto"
    llm_model: str = "gemini-3.8-flash"
    google_api_key: str | None = None
    openai_api_key: str | None = None
    tavily_api_key: str | None = None
    embedding_provider: Literal["auto", "google", "openai", "demo"] = "auto"
    embedding_model: str = "models/gemini-embedding-001"
    openai_embedding_model: str = "text-embedding-3-small"
    temperature: float = 0.2
    llm_timeout_seconds: float = 60
    llm_max_retries: int = 2
    max_agent_iterations: int = 6
    max_search_queries: int = 3
    max_case_tokens: int = 80_000
    daily_analysis_limit: int = 25

    # When true, provider keys are ignored and specialists use deterministic fixtures.
    # Fixtures are labelled demo and are never described as live model or web output.
    demo_mode: bool = True

    session_ttl_hours: int = 24 * 14
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    checkpoint_path: Path = Path("./data/checkpoints.sqlite")
    run_jobs_inline: bool = True
    embedded_worker: bool = True
    job_lease_seconds: int = 900
    max_concurrent_jobs: int = 1
    rate_limit_per_minute: int = 120

    secret_key: str = Field(default="dev-only-change-me-before-production")

    @model_validator(mode="after")
    def _merge_env_alias(self) -> Settings:
        if self.env is not None:
            object.__setattr__(self, "environment", self.env)
        if self.environment == "production" and self.cookie_samesite == "none":
            object.__setattr__(self, "cookie_secure", True)
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip().rstrip("/") for value in self.cors_origins.split(",") if value.strip()]

    @property
    def live_llm_requested(self) -> bool:
        if self.demo_mode or self.llm_provider == "demo":
            return False
        if self.llm_provider == "google":
            return bool(self.google_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key)
        return bool(self.google_api_key or self.openai_api_key)

    @property
    def resolved_llm_provider(self) -> str:
        if not self.live_llm_requested:
            return "demo"
        if self.llm_provider == "google" or (self.llm_provider == "auto" and self.google_api_key):
            return "google"
        if self.openai_api_key:
            return "openai"
        return "demo"

    @property
    def resolved_embedding_provider(self) -> str:
        if self.demo_mode or self.embedding_provider == "demo":
            return "demo"
        if self.embedding_provider == "google" and self.google_api_key:
            return "google"
        if self.embedding_provider == "openai" and self.openai_api_key:
            return "openai"
        if self.embedding_provider == "auto":
            if self.google_api_key:
                return "google"
            if self.openai_api_key:
                return "openai"
        return "demo"

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url.removeprefix("postgres://")
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url.removeprefix("postgresql://")
        return url

    @property
    def checkpoint_postgres_url(self) -> str | None:
        url = self.sqlalchemy_database_url
        if url.startswith("postgresql+psycopg://"):
            return "postgresql://" + url.removeprefix("postgresql+psycopg://")
        if url.startswith("postgresql://"):
            return url
        return None

    @property
    def is_postgres(self) -> bool:
        return self.checkpoint_postgres_url is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
