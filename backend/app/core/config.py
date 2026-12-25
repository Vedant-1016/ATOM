from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core runtime
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "ATOM — Vedant's PA1"
    debug: bool = True
    secret_key: str = "dev-insecure-secret-key-change-in-production"
    encryption_key: str = ""
    frontend_origin: str = "http://localhost:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    access_token_expire_minutes: int = 60 * 24 * 7
    cookie_secure: bool = False
    cookie_name: str = "atom_session"

    # Initial owner seed
    seed_default_owner: bool = True
    owner_email: str = "vedant@local.atom"
    owner_password: str = "ChangeMeNow!123"

    # Database
    database_url: str = "sqlite:///./data/atom_dev.db"
    auto_create_tables: bool = True

    # Background Queue (Celery + Redis/Valkey)
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Free & Open-Source LLM settings
    llm_mode: Literal["mock", "openai_compat"] = "mock"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model_primary: str = "qwen2.5:14b"
    llm_model_light: str = "qwen2.5:3b"
    llm_timeout_seconds: float = 60.0

    # Open-Source Embeddings (768-dim)
    embedding_mode: Literal["mock", "ollama", "sentence_transformers"] = "mock"
    embedding_model: str = "nomic-ai/nomic-embed-text-v1.5"
    embedding_dim: int = 768
    ollama_base_url: str = "http://localhost:11434"

    # File Storage (Cloudflare R2 / S3-compatible / local fallback)
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./data/storage"
    max_resume_upload_mb: int = 10
    s3_endpoint_url: str = ""
    s3_region: str = "auto"
    s3_bucket_name: str = "atom-resumes"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    # Safety & Mock-First Modes
    discovery_mode: Literal["fixtures", "live"] = "fixtures"
    gmail_mode: Literal["mock", "sandbox", "live"] = "mock"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/settings/gmail/callback"
    gmail_test_account: str = ""
    browser_submit_mode: Literal["dry_run", "live"] = "dry_run"
    approval_ttl_email_hours: int = 24
    approval_ttl_app_hours: int = 12
    user_agent: str = "ATOM-PersonalCareerAssistant/0.1 (respectful-crawler)"

    @field_validator("database_url")
    @classmethod
    def normalize_db_url(cls, value: str) -> str:
        if value.startswith("postgresql+asyncpg://"):
            # Sync SQLAlchemy engine uses psycopg driver by default in Phase 1
            return value.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_resume_upload_bytes(self) -> int:
        return self.max_resume_upload_mb * 1024 * 1024

    def effective_secret_key(self) -> str:
        if self.app_env == "production" and "change" in self.secret_key.lower():
            raise ValueError("SECRET_KEY must be set to a strong random value in production.")
        return self.secret_key or secrets.token_urlsafe(32)


@lru_cache
def get_settings() -> Settings:
    return Settings()
