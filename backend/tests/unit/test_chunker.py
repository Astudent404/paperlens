"""Chunker: block atomicity, overlap, heading chains, ids, offsets, chunks.json."""

import json
import re
from pathlib import Path

import pytest

from paperlens.core.config import Settings
from paperlens.domain.models import DocumentSection
from paperlens.services.retrieval.chunker import Chunker, _split_blocks, write_chunks
from paperlens.services.retrieval.section_parser import parse_sections

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def chunker() -> Chunker:
    settings = Settings(
        _env_file=None, CHUNK_TARGET_CHARS=200, CHUNK_OVERLAP_CHARS=60
    )
    return Chunker(settings)


def _section(
    section_id: str, heading: str, level: int, content: str, parent: str | None, order: int
) -> DocumentSection:
    return DocumentSection(
        section_id=section_id,
        heading=heading,
        level=level,
        content=content,
        parent_id=parent,
        order=order,
    )


class TestSplitBlocks:
    def test_paragraph_table_math_code(self) -> None:
        text = (
            "para one\nstill one\n\n"
            "| a | b |\n|---|---|\n\n"
            "$$\nx = y\n\nz = w\n$$\n\n"
            "```python\n# c\n\nprint(1)\n```\n"
        )
        blocks = _split_blocks(text)
        assert blocks[0] == "para one\nstill one"
        assert blocks[1] == "| a | b |\n|---|---|"
        assert "x = y\n\nz = w" in blocks[2]  # math 空行保留、整体原子
        assert blocks[3].startswith("```python")
        assert "# c\n\nprint(1)" in blocks[3]  # code 空行保留


class TestChunking:
    def test_ids_and_order_stable(self, chunker: Chunker) -> None:
        sections = [
            _section("sec_000", "A", 1, "alpha text " * 30, None, 0),
            _section("sec_001", "B", 1, "beta text " * 30, None, 1),
        ]
        chunks = chunker.chunk(sections)
        assert [c.chunk_id for c in chunks] == [f"chk_{i:04d}" for i in range(len(chunks))]
        assert [c.order for c in chunks] == list(range(len(chunks)))
        assert len(chunks) > 1  # 200 字符目标下必然多块

    def test_table_never_split(self) -> None:
        # 表格 ~139 字符，介于 1x 与 1.5x target(100) 之间：保持原子不切
        rows = "\n".join(f"| row {i} | value {i} |" for i in range(7))
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=100, CHUNK_OVERLAP_CHARS=20)
        chunker = Chunker(settings)
        sections = [_section("sec_000", "T", 1, f"intro para\n\n{rows}", None, 0)]
        chunks = chunker.chunk(sections)
        table_chunks = [c for c in chunks if "| row 0 |" in c.content]
        assert len(table_chunks) == 1
        assert "| row 6 |" in table_chunks[0].content  # 表格完整在一个 chunk

    def test_giant_table_split_at_row_boundaries(self) -> None:
        # 超过 1.5x target 的巨型表格按行硬切，但绝不切断某一行
        rows = "\n".join(f"| row {i} | value {i} |" for i in range(30))
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=120, CHUNK_OVERLAP_CHARS=0)
        chunker = Chunker(settings)
        sections = [_section("sec_000", "T", 1, rows, None, 0)]
        chunks = chunker.chunk(sections)
        assert len(chunks) > 1
        all_rows = [
            line for chunk in chunks for line in chunk.content.split("\n") if line.startswith("|")
        ]
        assert len(all_rows) == 30
        assert all(re.fullmatch(r"\| row \d+ \| value \d+ \|", line) for line in all_rows)

    def test_oversized_block_hard_split(self) -> None:
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=100, CHUNK_OVERLAP_CHARS=10)
        chunker = Chunker(settings)
        giant = "\n".join(f"line {i} " + "x" * 40 for i in range(20))  # 单段 ~1000 字符
        sections = [_section("sec_000", "G", 1, giant, None, 0)]
        chunks = chunker.chunk(sections)
        assert len(chunks) > 1
        assert all(len(c.content) <= 100 for c in chunks)

    def test_overlap_uses_previous_tail_blocks(self) -> None:
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=120, CHUNK_OVERLAP_CHARS=40)
        chunker = Chunker(settings)
        paragraphs = [f"para{i} " + "w" * 30 for i in range(10)]
        sections = [_section("sec_000", "S", 1, "\n\n".join(paragraphs), None, 0)]
        chunks = chunker.chunk(sections)
        assert len(chunks) >= 2
        # 第二个 chunk 的开头应包含上一个 chunk 的尾部段落
        first_own = chunks[0].content.split("\n\n")[-1]
        assert chunks[1].content.split("\n\n")[0] in chunks[0].content
        assert first_own in chunks[1].content or chunks[1].content.startswith("para")

    def test_heading_chain(self) -> None:
        # target 只够容纳一个 section，保证两块各自成 chunk
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=50, CHUNK_OVERLAP_CHARS=0)
        chunker = Chunker(settings)
        sections = [
            _section("sec_000", "Method", 1, "m" * 40, None, 0),
            _section("sec_001", "Retrieval Module", 2, "r" * 40, "sec_000", 1),
        ]
        chunks = chunker.chunk(sections)
        by_section = {c.section_id: c for c in chunks}
        assert by_section["sec_001"].section_heading == "Method / Retrieval Module"

    def test_max_three_sections_per_chunk(self) -> None:
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=10000, CHUNK_OVERLAP_CHARS=0)
        chunker = Chunker(settings)
        sections = [
            _section(f"sec_{i:03d}", f"S{i}", 1, "content " * 5, None, i) for i in range(5)
        ]
        chunks = chunker.chunk(sections)
        assert len(chunks) == 2  # 5 个短 section，每 chunk 最多 3 个 -> 3+2

    def test_char_offsets(self) -> None:
        settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=10000, CHUNK_OVERLAP_CHARS=0)
        chunker = Chunker(settings)
        text = "# A\n\nhello world paragraph\n\n# B\n\nsecond section body\n"
        sections = parse_sections(text)
        chunks = chunker.chunk(sections, text)
        previous_start = -1
        for chunk in chunks:
            assert chunk.char_start is not None and chunk.char_end is not None
            assert chunk.char_start < chunk.char_end
            assert chunk.char_start > previous_start
            previous_start = chunk.char_start
            # chunk 的首个自有块位于 char_start 处
            first_own_line = chunk.content.split("\n")[0]
            assert text[chunk.char_start :].startswith(first_own_line)


def test_write_chunks_roundtrip(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=100, CHUNK_OVERLAP_CHARS=10)
    chunker = Chunker(settings)
    sections = parse_sections("# A\n\nsome content here\n\n# B\n\nother content\n")
    chunks = chunker.chunk(sections)
    path = write_chunks(tmp_path / "normalized" / "chunks.json", chunks)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert len(data) == len(chunks)
    assert data[0]["chunk_id"] == "chk_0000"
    assert {"chunk_id", "section_id", "section_heading", "content", "order"} <= set(data[0])


def test_sample_fixture_chunks() -> None:
    settings = Settings(_env_file=None, CHUNK_TARGET_CHARS=6000, CHUNK_OVERLAP_CHARS=500)
    text = (FIXTURES / "sample_paper.md").read_text(encoding="utf-8")
    sections = parse_sections(text)
    chunks = Chunker(settings).chunk(sections, text)
    assert chunks
    assert chunks[0].chunk_id == "chk_0000"
    assert any("BLEU" in c.content for c in chunks)  # 表格内容进入 chunk
    assert all(c.char_start is not None for c in chunks)
