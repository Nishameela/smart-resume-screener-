"""
Centralized application configuration.

All runtime-tunable values (LLM model selection, retry/timeout behavior,
database location, upload limits, CORS) live here and are sourced from
environment variables / a .env file. Nothing here should ever be
hardcoded elsewhere in the codebase -- if a module needs a tunable
value, it imports `settings` from this module.
"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- LLM ---
    anthropic_api_key: str = ""
    llm_model_default: str = "claude-sonnet-5"
    llm_model_extraction: str | None = None
    llm_model_evaluation: str | None = None
    llm_max_retries: int = 2
    llm_timeout_seconds: int = 30

    # --- Database ---
    database_url: str = "sqlite:///./data/app.db"

    # --- Uploads ---
    max_upload_size_mb: int = 5

    # --- CORS --- (both "localhost" and "127.0.0.1" for Vite's dev/preview ports;
    # browsers treat these as distinct origins even when they resolve identically)
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173"
    )

    @property
    def model_for_extraction(self) -> str:
        return self.llm_model_extraction or self.llm_model_default

    @property
    def model_for_evaluation(self) -> str:
        return self.llm_model_evaluation or self.llm_model_default

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
