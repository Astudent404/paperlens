"""Settings: defaults, env override, workspace resolution, secret handling."""

from pathlib import Path

import pytest

from paperlens.core.config import REPO_ROOT, Settings


def test_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.API_HOST == "127.0.0.1"
    assert settings.API_PORT == 8200
    assert settings.FRONTEND_ORIGIN == "http://localhost:3000"
    assert settings.DEEPSEEK_BASE_URL == "https://api.deepseek.com"
    assert settings.DEEPSEEK_MODEL == "deepseek-v4-flash"
    assert settings.DEEPSEEK_THINKING == "enabled"
    assert settings.LLM_TIMEOUT_SECONDS == 180
    assert settings.LLM_MAX_RETRIES == 3
    assert settings.MINERU_COMMAND == "mineru"
    assert settings.PARSE_TIMEOUT_SECONDS == 1800
    assert settings.MAX_PDF_MB == 100
    assert settings.DOWNLOAD_TIMEOUT_SECONDS == 60
    assert settings.DOWNLOAD_RETRIES == 3
    assert settings.CHUNK_TARGET_CHARS == 6000
    assert settings.CHUNK_OVERLAP_CHARS == 500
    assert settings.STAGE_CONTEXT_BUDGET_CHARS == 60000
    assert settings.ANALYSIS_MAX_ATTEMPTS == 3
    assert settings.RETRIEVAL_ROUNDS == 2
    assert settings.TOOL_CALLS_MAX == 3
    assert settings.JOB_MAX_CONCURRENCY == 1
    assert settings.HISTORY_KEEP == 3
    assert settings.FINAL_REVIEW_ENABLED is False


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_PORT", "9001")
    monkeypatch.setenv("DEEPSEEK_MODEL", "DeepSeek-Other")
    monkeypatch.setenv("FINAL_REVIEW_ENABLED", "true")
    settings = Settings(_env_file=None)
    assert settings.API_PORT == 9001
    assert settings.DEEPSEEK_MODEL == "DeepSeek-Other"
    assert settings.FINAL_REVIEW_ENABLED is True


def test_relative_workspace_resolves_against_repo_root() -> None:
    settings = Settings(_env_file=None, WORKSPACE_DIR=Path("./workspace"))
    assert settings.WORKSPACE_DIR.is_absolute()
    assert (REPO_ROOT / "workspace").resolve() == settings.WORKSPACE_DIR


def test_absolute_workspace_preserved(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, WORKSPACE_DIR=tmp_path / "ws")
    assert (tmp_path / "ws").resolve() == settings.WORKSPACE_DIR


def test_api_key_never_leaks_in_repr() -> None:
    secret = "sk-test-secret-0123456789"
    settings = Settings(_env_file=None, DEEPSEEK_API_KEY=secret)
    assert secret not in repr(settings)
    assert secret not in str(settings)
    assert secret not in repr(settings.DEEPSEEK_API_KEY)
    assert settings.DEEPSEEK_API_KEY.get_secret_value() == secret


def test_deepseek_configured_flag() -> None:
    assert Settings(_env_file=None).deepseek_configured is False
    assert Settings(_env_file=None, DEEPSEEK_API_KEY="sk-x").deepseek_configured is True
