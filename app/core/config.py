from __future__ import annotations

from typing import Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── FastAPI / server ──────────────────────────────────────────────────────
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    APP_RELOAD: bool = True
    LOG_LEVEL: str = "info"
    API_V1_PREFIX: str = "/api/v1"

    CORS_ORIGINS: list[str] = ["*"]
    CORS_ALLOW_CREDENTIALS: bool = True
    CORS_ALLOW_METHODS: list[str] = ["*"]
    CORS_ALLOW_HEADERS: list[str] = ["*"]

    # ── Auth (app/core/security.py) ──────────────────────────────────────────
    AUTH_JWT_SECRET: str = ""        # ≥ 32 caracteres; firma los JWT
    AUTH_CLIENT_ID: str = ""
    AUTH_CLIENT_SECRET: str = ""
    AUTH_TOKEN_TTL_SECONDS: int = 3600

    # ── LLM ──────────────────────────────────────────────────────────────────
    MODEL: str = Field(default="gpt-4.1", validation_alias="LC_MODEL")
    TEMPERATURE: float = Field(default=0.0, validation_alias="LC_TEMPERATURE")

    OPENAI_API_KEY: Optional[str] = None

    AZURE_OPENAI_ENDPOINT: Optional[str] = None
    AZURE_OPENAI_DEPLOYMENT_NAME: Optional[str] = None
    OPENAI_API_VERSION: Optional[str] = None
    REASONING_EFFORT: str = "low"

    # ── SQL Agent ─────────────────────────────────────────────────────────────
    TOP_K: int = Field(default=7, validation_alias="SQL_AGENT_TOP_K")

    # ── Azure SQL ─────────────────────────────────────────────────────────────
    AZURE_SQL_SERVER: Optional[str] = None
    AZURE_SQL_DATABASE: Optional[str] = None
    AZURE_SQL_USER: Optional[str] = None
    AZURE_SQL_PASSWORD: Optional[str] = None
    AZURE_SQL_PORT: int = 1433
    AZURE_SQL_SCHEMA: str = "dbo"
    AZURE_SQL_TABLE: Optional[str] = None

    # Legacy DATABASE_URI (kept for SQLite fallback / local dev)
    DATABASE_URI: Optional[str] = None

    # ── Checkpoints ───────────────────────────────────────────────────────────
    CHECKPOINT_SCHEMA: str = "PERSISTENCE_IA"
    CHECKPOINT_TABLE_NAME: str = "CHECKPOINTS"
    CHECKPOINT_BLOBS_TABLE_NAME: str = "CHECKPOINT_BLOBS"
    CHECKPOINT_WRITES_TABLE_NAME: str = "CHECKPOINT_WRITES"

    # ── LangSmith ─────────────────────────────────────────────────────────────
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "sql-chatbot-monitoring"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"

    # ── Validators ───────────────────────────────────────────────────────────
    @field_validator("OPENAI_API_KEY", "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_DEPLOYMENT_NAME",
                     "OPENAI_API_VERSION", mode="before")
    @classmethod
    def _empty_str_to_none(cls, v: object) -> object:
        if v == "":
            return None
        return v

    def is_azure(self) -> bool:
        return bool(
            self.AZURE_OPENAI_ENDPOINT
            and self.OPENAI_API_VERSION
            and self.AZURE_OPENAI_DEPLOYMENT_NAME
        )

    def validate_llm_config(self) -> None:
        if self.is_azure():
            if not self.OPENAI_API_KEY:
                raise ValueError(
                    "OPENAI_API_KEY is required for Azure OpenAI. "
                    "Please set it in your environment variables."
                )
        else:
            if not self.OPENAI_API_KEY:
                raise ValueError(
                    "OPENAI_API_KEY is required. "
                    "Please set it in your environment variables."
                )

    def build_azure_sql_url(self) -> str:
        return (
            f"mssql+pymssql://{self.AZURE_SQL_USER}:{self.AZURE_SQL_PASSWORD}"
            f"@{self.AZURE_SQL_SERVER}:{self.AZURE_SQL_PORT}/{self.AZURE_SQL_DATABASE}"
        )


settings = AppSettings()
