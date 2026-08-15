"""HybridRetriever: hint boosts, filtering, budget truncation, exact search.

Chunks are produced by the real section parser + chunker over the sample
fixture (integration-style unit tests, no mocks).
"""

from pathlib import Path

import pytest

from paperlens.core.config import Settings
from paperlens.services.retrieval.chunker import Chunker
from paperlens.services.retrieval.hints import SECTION_HINTS
from paperlens.services.retrieval.retriever import HybridRetriever
from paperlens.services.retrieval.section_parser import parse_sections

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(scope="module")
def fixture_chunks():
    text = (FIXTURES / "sample_paper.md").read_text(encoding="utf-8")
    settings = Settings(
        _env_file=None, CHUNK_TARGET_CHARS=600, CHUNK_OVERLAP_CHARS=50
    )
    sections = parse_sections(text)
    return Chunker(settings).chunk(sections, text)


@pytest.fixture
def retriever(fixture_chunks) -> HybridRetriever:
    return HybridRetriever(fixture_chunks)


class TestFixtureRetrieval:
    def test_attention_query_hits_attention_sections(self, retriever) -> None:
        results = retriever.retrieve("scaled dot-product attention", top_k=3)
        assert results
        assert any("Attention" in chunk.section_heading for chunk in results)

    def test_method_hint_surfaces_method_section(self, retriever) -> None:
        results = retriever.retrieve(
            "core method architecture", top_k=3, section_hints=SECTION_HINTS["method"]
        )
        assert results
        assert any(
            "Model Architecture" in chunk.section_heading for chunk in results
        ), [chunk.section_heading for chunk in results]

    def test_experiments_hint_hits_ablation_table(self, retriever) -> None:
        results = retriever.retrieve(
            "ablation accuracy", top_k=3, section_hints=SECTION_HINTS["experiments"]
        )
        assert results
        top = results[0]
        assert "Ablation" in top.section_heading or "Experiments" in top.section_heading
        assert "Accuracy" in top.content or "ablation" in top.content.lower()

    def test_pure_bm25_without_hints(self, retriever) -> None:
        results = retriever.retrieve("BLEU score", top_k=3)
        assert results
        assert any("BLEU" in chunk.content for chunk in results)

    def test_chinese_query(self, retriever) -> None:
        results = retriever.retrieve("检索增强", top_k=3)
        assert results
        assert "检索增强" in results[0].content

    def test_zero_score_filtered(self, retriever) -> None:
        assert retriever.retrieve("zzzqqq nonexistentterm", top_k=5) == []

    def test_deterministic(self, retriever) -> None:
        query = "attention mechanism"
        first = [c.chunk_id for c in retriever.retrieve(query, top_k=5)]
        second = [c.chunk_id for c in retriever.retrieve(query, top_k=5)]
        assert first == second


class TestHeadingBoost:
    @staticmethod
    def _chunks(*specs: tuple[str, str]) -> list:
        """Build chunks from (section_heading, content) pairs; the filler keeps
        BM25 idf positive on tiny corpora."""
        from paperlens.domain.models import DocumentChunk

        chunks = [
            DocumentChunk(
                chunk_id=f"chk_{i:04d}",
                section_id=f"sec_{i:03d}",
                section_heading=heading,
                content=content,
                order=i,
            )
            for i, (heading, content) in enumerate(specs)
        ]
        chunks.append(
            DocumentChunk(
                chunk_id=f"chk_{len(specs):04d}",
                section_id=f"sec_{len(specs):03d}",
                section_heading="Appendix",
                content="unrelated appendix filler text",
                order=len(specs),
            )
        )
        return chunks

    def test_hint_changes_ranking(self) -> None:
        """A hint-matching chunk with weaker content match must outrank a
        stronger pure-content match once the boost applies."""
        chunks = self._chunks(
            ("Introduction", "ranking scoring " * 3),
            ("Method", "retrieval"),
        )
        retriever = HybridRetriever(chunks)

        plain = retriever.retrieve("ranking scoring retrieval", top_k=3)
        assert plain[0].section_heading == "Introduction"  # 内容匹配更强

        boosted = retriever.retrieve(
            "ranking scoring retrieval", top_k=3, section_hints=SECTION_HINTS["method"]
        )
        assert boosted[0].section_heading == "Method"  # hint 加成反超
        assert [c.chunk_id for c in boosted] != [c.chunk_id for c in plain]

    def test_query_term_in_heading_small_boost(self) -> None:
        chunks = self._chunks(
            ("Overview", "transformer " * 3),
            ("Transformer Details", "transformer " * 3),
        )
        results = HybridRetriever(chunks).retrieve("transformer", top_k=3)
        # 内容打平，query 词命中 heading 的块应排前
        assert results[0].section_heading == "Transformer Details"

    def test_no_hint_match_keeps_document_order_on_tie(self) -> None:
        chunks = self._chunks(
            ("Overview", "transformer " * 3),
            ("Details", "transformer " * 3),
        )
        results = HybridRetriever(chunks).retrieve("transformer", top_k=3)
        assert results[0].section_heading == "Overview"  # 同分按 order 升序


class TestBudget:
    def test_budget_truncates_to_whole_chunks(self, fixture_chunks) -> None:
        retriever = HybridRetriever(fixture_chunks)
        budget = 1000
        results = retriever.retrieve_with_budget(
            "attention", top_k=8, budget_chars=budget
        )
        assert results
        assert sum(len(c.content) for c in results) <= budget
        full = retriever.retrieve("attention", top_k=8)
        assert len(results) < len(full)

    def test_budget_keeps_at_least_one_chunk(self, fixture_chunks) -> None:
        retriever = HybridRetriever(fixture_chunks)
        results = retriever.retrieve_with_budget("attention", top_k=8, budget_chars=10)
        assert len(results) == 1

    def test_default_budget_from_constructor(self, fixture_chunks) -> None:
        retriever = HybridRetriever(fixture_chunks, default_budget_chars=1)
        results = retriever.retrieve_with_budget("attention", top_k=8)
        assert len(results) == 1


class TestSearchExact:
    def test_excerpt_around_match(self, retriever) -> None:
        results = retriever.search_exact("BLEU")
        assert results
        chunk, excerpt = results[0]
        assert "BLEU" in excerpt
        assert "BLEU" in chunk.content
        assert len(excerpt) <= 80 * 2 + len("BLEU") + 1

    def test_case_insensitive(self, retriever) -> None:
        assert retriever.search_exact("bleu")
        assert retriever.search_exact("BlEu")

    def test_no_match(self, retriever) -> None:
        assert retriever.search_exact("nonexistentterm") == []

    def test_max_results(self, retriever) -> None:
        results = retriever.search_exact("attention", max_results=2)
        assert len(results) <= 2
