"""Application settings loaded from environment variables and .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/src/paperlens/core/config.py -> repo root is 4 levels up from this file's parent chain
REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Central configuration. Every tunable lives here; business code never hardcodes values."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"

    # API server
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8200
    FRONTEND_ORIGIN: str = "http://localhost:3000"

    # Workspace (resolved to an absolute path under the repo root when relative)
    WORKSPACE_DIR: Path = Path("./workspace")

    # DeepSeek LLM
    # Official API model ids (verified 2026-08 against api-docs.deepseek.com):
    # "deepseek-v4-flash" / "deepseek-v4-pro". The Phase-0 placeholder
    # "DeepSeek-V4-Flash-0731" is NOT a real API id and was corrected here.
    DEEPSEEK_API_KEY: SecretStr = SecretStr("")
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-v4-flash"
    DEEPSEEK_THINKING: str = "enabled"
    LLM_TIMEOUT_SECONDS: int = 180
    LLM_MAX_RETRIES: int = 3

    # MinerU parser
    MINERU_COMMAND: str = "mineru"
    PARSE_TIMEOUT_SECONDS: int = 1800

    # Ingestion
    MAX_PDF_MB: int = 100
    DOWNLOAD_TIMEOUT_SECONDS: int = 60
    DOWNLOAD_RETRIES: int = 3

    # Retrieval / chunking
    CHUNK_TARGET_CHARS: int = 6000
    CHUNK_OVERLAP_CHARS: int = 500
    STAGE_CONTEXT_BUDGET_CHARS: int = 60000

    # Analysis orchestration
    ANALYSIS_MAX_ATTEMPTS: int = 3
    RETRIEVAL_ROUNDS: int = 2
    TOOL_CALLS_MAX: int = 3
    FINAL_REVIEW_ENABLED: bool = False

    # Jobs
    JOB_MAX_CONCURRENCY: int = 1

    # Reanalysis history retention
    HISTORY_KEEP: int = 3

    @field_validator("WORKSPACE_DIR", mode="after")
    @classmethod
    def resolve_workspace_dir(cls, value: Path) -> Path:
        """Resolve relative workspace paths against the repo root."""
        if not value.is_absolute():
            value = REPO_ROOT / value
        return value.resolve()

    @property
    def deepseek_configured(self) -> bool:
        """True when a non-empty API key is configured. Never exposes the key itself."""
        return bool(self.DEEPSEEK_API_KEY.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    """Cached settings accessor used as the single DI entry point."""
    return Settings()
