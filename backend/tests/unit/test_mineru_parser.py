"""MinerUParser against the fake CLI: success, failure, timeout, output discovery."""

from pathlib import Path

import pytest

from paperlens.core.config import Settings
from paperlens.core.exceptions import ParseError
from paperlens.services.parsing.mineru import MinerUParser

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FAKE_MINERU = FIXTURES / "fake_mineru"
FAKE_MINERU_FAIL = FIXTURES / "fake_mineru_fail"


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "original.pdf"
    path.write_bytes(b"%PDF-1.4 fake\n%%EOF")
    return path


def _parser(command: Path, timeout: int = 60) -> MinerUParser:
    settings = Settings(
        _env_file=None, MINERU_COMMAND=str(command), PARSE_TIMEOUT_SECONDS=timeout
    )
    return MinerUParser(settings)


async def test_success(pdf: Path, tmp_path: Path) -> None:
    parser = _parser(FAKE_MINERU)
    result = await parser.parse(pdf, tmp_path / "parsed")
    assert result.parser == "mineru"
    assert result.parser_version == "2.5.0-fake"
    assert result.markdown_path == tmp_path / "parsed" / "document.md"
    assert "Fake Paper Title" in result.markdown_path.read_text(encoding="utf-8")
    assert result.assets_dir is not None
    assert (result.assets_dir / "fake_fig1.jpg").exists()
    assert result.markdown_char_count and result.markdown_char_count > 0
    # 原始输出保留在 raw/ 供追溯
    assert (tmp_path / "parsed" / "raw" / "original" / "auto" / "original.md").exists()


async def test_cli_not_found(pdf: Path, tmp_path: Path) -> None:
    parser = _parser(Path("/nonexistent/mineru"))
    with pytest.raises(ParseError) as exc_info:
        await parser.parse(pdf, tmp_path / "parsed")
    assert exc_info.value.code == "MINERU_NOT_FOUND"
    assert exc_info.value.retryable is False
    assert "MinerU" in exc_info.value.message


async def test_nonzero_exit(pdf: Path, tmp_path: Path) -> None:
    parser = _parser(FAKE_MINERU_FAIL)
    with pytest.raises(ParseError) as exc_info:
        await parser.parse(pdf, tmp_path / "parsed")
    assert exc_info.value.code == "MINERU_FAILED"
    assert exc_info.value.detail is not None
    assert "layout model" in exc_info.value.detail["stderr_tail"]
    assert exc_info.value.detail["exit_code"] == 3


async def test_timeout(pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_MINERU_SLEEP", "5")
    parser = _parser(FAKE_MINERU, timeout=1)
    with pytest.raises(ParseError) as exc_info:
        await parser.parse(pdf, tmp_path / "parsed")
    assert exc_info.value.code == "MINERU_TIMEOUT"
    assert exc_info.value.retryable is True


async def test_no_markdown_output(
    pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_MINERU_NO_MD", "1")
    parser = _parser(FAKE_MINERU)
    with pytest.raises(ParseError) as exc_info:
        await parser.parse(pdf, tmp_path / "parsed")
    assert exc_info.value.code == "MINERU_NO_MARKDOWN"
    assert exc_info.value.retryable is False


async def test_multiple_markdown_picks_largest(
    pdf: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    monkeypatch.setenv("FAKE_MINERU_EXTRA_MD", "1")
    parser = _parser(FAKE_MINERU)
    with caplog.at_level("WARNING"):
        result = await parser.parse(pdf, tmp_path / "parsed")
    assert "Fake Paper Title" in result.markdown_path.read_text(encoding="utf-8")
    assert "multiple markdown files" in caplog.text


async def test_version_probe_failure_is_unknown(pdf: Path, tmp_path: Path) -> None:
    """fake_mineru_fail exits non-zero on --version; version falls back to None."""
    parser = _parser(FAKE_MINERU_FAIL)
    assert await parser._probe_version() is None
