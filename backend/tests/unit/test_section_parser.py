"""SectionParser: hierarchy, parent links, fence/math safety, front matter."""

from pathlib import Path

import pytest

from paperlens.services.retrieval.section_parser import parse_sections

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def sample_sections():
    text = (FIXTURES / "sample_paper.md").read_text(encoding="utf-8")
    return parse_sections(text)


def test_front_matter_becomes_sec_000(sample_sections) -> None:
    first = sample_sections[0]
    assert first.section_id == "sec_000"
    assert first.heading == "(front matter)"
    assert first.level == 0
    assert first.parent_id is None
    assert "Ashish Vaswani" in first.content


def test_headings_and_order(sample_sections) -> None:
    titles = [s.heading for s in sample_sections]
    assert "1 Introduction" in titles
    assert "1.1 Background" in titles
    assert "2.1.1 Scaled Dot-Product Attention" in titles
    assert "4 Conclusion" in titles
    orders = [s.order for s in sample_sections]
    assert orders == list(range(len(sample_sections)))
    ids = [s.section_id for s in sample_sections]
    assert ids == [f"sec_{i:03d}" for i in range(len(sample_sections))]


def test_parent_links(sample_sections) -> None:
    by_heading = {s.heading: s for s in sample_sections}
    intro = by_heading["1 Introduction"]
    background = by_heading["1.1 Background"]
    assert background.parent_id == intro.section_id
    assert background.level == 2
    sdpa = by_heading["2.1.1 Scaled Dot-Product Attention"]
    attention = by_heading["2.1 Attention"]
    assert sdpa.parent_id == attention.section_id
    assert sdpa.level == 3
    assert attention.parent_id == by_heading["2 Model Architecture"].section_id
    # 一级标题没有父节点
    assert intro.parent_id is None
    assert by_heading["4 Conclusion"].parent_id is None


def test_section_own_content_excludes_subsections(sample_sections) -> None:
    by_heading = {s.heading: s for s in sample_sections}
    intro = by_heading["1 Introduction"]
    assert "dominant sequence transduction" in intro.content
    assert "fundamental challenge" not in intro.content  # 属于 1.1


def test_hash_inside_code_fence_not_a_heading(sample_sections) -> None:
    for section in sample_sections:
        assert "This comment starts with a hash" not in section.heading
    training = next(s for s in sample_sections if s.heading == "3 Training")
    assert "# This comment starts with a hash" in training.content


def test_no_front_matter() -> None:
    sections = parse_sections("# Title\n\nbody\n")
    assert sections[0].heading == "Title"
    assert all(s.heading != "(front matter)" for s in sections)


def test_math_block_content_preserved_in_section() -> None:
    text = "# A\n\n$$\nx = y\n\nz = w\n$$\n\n# B\n\ntail\n"
    sections = parse_sections(text)
    a = next(s for s in sections if s.heading == "A")
    assert "z = w" in a.content  # $$ 内的空行不影响切分
    assert [s.heading for s in sections] == ["A", "B"]
