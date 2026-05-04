from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    app_name: str = "Text-to-SQL Agent"
    app_version: str = "1.0.0"
    debug: bool = False

    # ── API Server ─────────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # ── Database ───────────────────────────────────────────────────────────────
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "textsql_db"
    db_user: str = "readonly_user"
    db_password: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_query_timeout: int = 30  # seconds

    # ── LLM (OpenAI-compatible; works with Gemini free API) ───────────────────
    openai_api_key: str = Field(default="", description="API key (Gemini or OpenAI)")
    openai_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    openai_model: str = "gemini-2.0-flash"
    openai_temperature: float = 0.0
    openai_max_tokens: int = 2048

    # ── Agent / Query ─────────────────────────────────────────────────────────
    default_query_limit: int = 100
    max_query_limit: int = 1000
    max_retries: int = 2

    # ── Cache ─────────────────────────────────────────────────────────────────
    cache_ttl: int = 300         # query result cache TTL (seconds)
    schema_cache_ttl: int = 600  # schema cache TTL (seconds)

    # ── Access Control ────────────────────────────────────────────────────────
    # Comma-separated list of allowed table names; empty string = all public tables
    allowed_tables: str = ""

    @field_validator("openai_temperature")
    @classmethod
    def clamp_temperature(cls, v: float) -> float:
        return max(0.0, min(2.0, v))

    @property
    def db_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def db_url_sync(self) -> str:
        return (
            f"postgresql+psycopg2://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def allowed_tables_list(self) -> List[str]:
        if not self.allowed_tables.strip():
            return []
        return [t.strip().lower() for t in self.allowed_tables.split(",") if t.strip()]


@lru_cache()
def get_settings() -> Settings:
    return Settings()
