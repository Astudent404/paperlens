"""DocumentNormalizer: blank collapsing, protected blocks, asset rewrite, scanned detection."""

from pathlib import Path

import pytest

from paperlens.services.parsing.normalizer import DocumentNormalizer

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def normalizer() -> DocumentNormalizer:
    return DocumentNormalizer()


def _normalize(normalizer: DocumentNormalizer, tmp_path: Path, text: str) -> str:
    src = tmp_path / "in.md"
    src.write_text(text, encoding="utf-8")
    result = normalizer.normalize(src, tmp_path / "normalized")
    return result.path.read_text(encoding="utf-8")


def test_blank_lines_collapsed(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "a\n\n\n\n\nb\n")
    assert "a\n\nb" in out
    assert "\n\n\n" not in out


def test_trailing_whitespace_stripped(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "line one   \nline two\t\n")
    assert "line one   " not in out
    assert "line two\t" not in out


def test_crlf_unified(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "a\r\nb\r\nc\r\n")
    assert "\r" not in out


def test_heading_gets_space(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "#NoSpace Title\n\n##Another\n")
    assert "# NoSpace Title" in out
    assert "## Another" in out


def test_code_fence_content_untouched(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    text = "before\n\n```python\n# comment\n\n\n\ndef f():\n    pass\n```\n\nafter\n"
    out = _normalize(normalizer, tmp_path, text)
    assert "# comment\n\n\n\ndef f():" in out  # fence 内空行不折叠、# 不加空格


def test_math_block_content_untouched(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    text = "before\n\n$$\na = b\n\n\nc = d\n$$\n\nafter\n"
    out = _normalize(normalizer, tmp_path, text)
    assert "a = b\n\n\nc = d" in out


def test_table_content_preserved(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    text = "| A | B |\n|---|---|\n| 1 | 2 |\n"
    out = _normalize(normalizer, tmp_path, text)
    assert "| A | B |\n|---|---|\n| 1 | 2 |" in out


def test_image_path_rewritten(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "![Figure 1](images/abc.jpg)\n")
    assert "![Figure 1](../parsed/assets/abc.jpg)" in out


def test_image_path_with_dot_prefix_rewritten(
    normalizer: DocumentNormalizer, tmp_path: Path
) -> None:
    out = _normalize(normalizer, tmp_path, "![x](./assets/pic.png)\n")
    assert "![x](../parsed/assets/pic.png)" in out


def test_html_img_src_rewritten(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, '<img src="images/p.jpg" alt="p">\n')
    assert 'src="../parsed/assets/p.jpg"' in out


def test_non_asset_links_untouched(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    out = _normalize(normalizer, tmp_path, "[ref](https://example.com/x.pdf)\n")
    assert "https://example.com/x.pdf" in out


def test_likely_scanned_detection(normalizer: DocumentNormalizer, tmp_path: Path) -> None:
    src = tmp_path / "in.md"
    src.write_text("# Title\n\n\n\n", encoding="utf-8")
    result = normalizer.normalize(src, tmp_path / "n1")
    assert result.likely_scanned is True

    sample = (FIXTURES / "sample_paper.md").read_text(encoding="utf-8")
    src.write_text(sample, encoding="utf-8")
    result = normalizer.normalize(src, tmp_path / "n2")
    assert result.likely_scanned is False
    assert result.char_count > 500
