"""HybridRetriever: BM25 ranking with heading-priority boosts (architecture doc Q2).

Boost tuning notes:
- HEADING_BOOST_RATIO (0.5): a chunk whose section heading chain matches a stage
  hint gets +50% of the query's max BM25 score. Strong enough to beat a marginal
  content match elsewhere, weak enough that a clearly relevant content hit still wins.
- QUERY_HEADING_BOOST_RATIO (0.1): small extra when query terms appear in the
  heading chain itself.
"""

import json
from collections.abc import Sequence
from pathlib import Path

from rank_bm25 import BM25Okapi

from paperlens.core.constants import CHUNKS_FILENAME, NORMALIZED_DIRNAME
from paperlens.domain.models import DocumentChunk
from paperlens.services.retrieval.tokenizer import tokenize

DEFAULT_TOP_K = 8
HEADING_BOOST_RATIO = 0.5
QUERY_HEADING_BOOST_RATIO = 0.1
_EXCERPT_CONTEXT_CHARS = 80


def load_chunks(paper_dir: Path) -> list[DocumentChunk]:
    """Load normalized/chunks.json for a paper."""
    path = paper_dir / NORMALIZED_DIRNAME / CHUNKS_FILENAME
    data = json.loads(path.read_text(encoding="utf-8"))
    return [DocumentChunk.model_validate(item) for item in data]


class HybridRetriever:
    """Ranks a paper's chunks per query; holds chunks at construction time."""

    def __init__(
        self,
        chunks: Sequence[DocumentChunk],
        *,
        default_budget_chars: int | None = None,
    ) -> None:
        self._chunks = list(chunks)
        self._tokenized = [tokenize(chunk.content) for chunk in self._chunks]
        self._heading_tokens = [set(tokenize(chunk.section_heading)) for chunk in self._chunks]
        self._headings_lower = [chunk.section_heading.lower() for chunk in self._chunks]
        self._default_budget_chars = default_budget_chars
        self._bm25 = BM25Okapi(self._tokenized) if self._chunks else None

    @property
    def chunks(self) -> list[DocumentChunk]:
        """Read-only view of the loaded chunks."""
        return list(self._chunks)

    def retrieve(
        self,
        query: str,
        *,
        top_k: int = DEFAULT_TOP_K,
        section_hints: Sequence[str] | None = None,
    ) -> list[DocumentChunk]:
        scored = self._score(query, section_hints)
        return [chunk for _, chunk in scored[:top_k]]

    def retrieve_with_budget(
        self,
        query: str,
        *,
        top_k: int = DEFAULT_TOP_K,
        section_hints: Sequence[str] | None = None,
        budget_chars: int | None = None,
    ) -> list[DocumentChunk]:
        """Retrieve, then truncate to whole chunks within the char budget.

        At least one chunk is always kept (even if it alone exceeds the budget).
        """
        budget = budget_chars or self._default_budget_chars
        ranked = self.retrieve(query, top_k=top_k, section_hints=section_hints)
        if budget is None:
            return ranked
        kept: list[DocumentChunk] = []
        total = 0
        for chunk in ranked:
            if kept and total + len(chunk.content) > budget:
                break
            kept.append(chunk)
            total += len(chunk.content)
        return kept

    def search_exact(
        self, term: str, *, max_results: int = 5
    ) -> list[tuple[DocumentChunk, str]]:
        """Case-insensitive substring search; returns (chunk, ~80-char excerpt)."""
        needle = term.lower()
        if not needle:
            return []
        results: list[tuple[DocumentChunk, str]] = []
        for chunk in self._chunks:
            index = chunk.content.lower().find(needle)
            if index == -1:
                continue
            start = max(0, index - _EXCERPT_CONTEXT_CHARS)
            end = min(len(chunk.content), index + len(term) + _EXCERPT_CONTEXT_CHARS)
            results.append((chunk, chunk.content[start:end]))
            if len(results) >= max_results:
                break
        return results

    def _score(
        self, query: str, section_hints: Sequence[str] | None
    ) -> list[tuple[float, DocumentChunk]]:
        if self._bm25 is None:
            return []
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scores = [float(s) for s in self._bm25.get_scores(query_tokens)]
        max_score = max(scores, default=0.0)
        if max_score <= 0:
            return []

        hints_lower = [hint.lower() for hint in (section_hints or [])]
        query_token_set = set(query_tokens)
        scored: list[tuple[float, DocumentChunk]] = []
        for score, chunk, heading_lower, heading_tokens in zip(
            scores, self._chunks, self._headings_lower, self._heading_tokens, strict=True
        ):
            if any(hint in heading_lower for hint in hints_lower):
                score += max_score * HEADING_BOOST_RATIO
            if query_token_set & heading_tokens:
                score += max_score * QUERY_HEADING_BOOST_RATIO
            if score > 0:
                scored.append((score, chunk))
        # Deterministic: score desc, then document order asc.
        scored.sort(key=lambda item: (-item[0], item[1].order))
        return scored
