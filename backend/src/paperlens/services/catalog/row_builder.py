"""row_builder: PaperManifest + PaperAnalysis -> CatalogEntry (flatten rules, M12).

Cell rules: lists join with "; "; newlines/CR inside cells become spaces;
contributions/results/ideas/future_work are truncated to the first 3 items and
each item to 120 chars with an ellipsis.
"""

import re

from paperlens.core.constants import (
    ANALYSIS_DIRNAME,
    ANALYSIS_MD_FILENAME,
    ORIGINAL_PDF_FILENAME,
    PAPERS_DIRNAME,
)
from paperlens.domain.models import CatalogEntry, PaperAnalysis, PaperManifest, ResultClaim

_CELL_CLIP_CHARS = 120
_TOP_ITEMS = 3
_WHITESPACE_RUN_RE = re.compile(r"\s+")


def _clean(text: str) -> str:
    """No newlines inside CSV cells; collapse whitespace runs."""
    return _WHITESPACE_RUN_RE.sub(" ", text.replace("\r", " ").replace("\n", " ")).strip()


def _clip(text: str, limit: int = _CELL_CLIP_CHARS) -> str:
    text = _clean(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _join(items: list[str]) -> str:
    return "; ".join(_clean(item) for item in items if item.strip())


def _result_cell(result: ResultClaim) -> str:
    parts = []
    if result.metric and result.value:
        parts.append(f"{result.metric}={result.value}")
    elif result.metric:
        parts.append(result.metric)
    if result.comparison:
        parts.append(f"vs {result.comparison}")
    suffix = f"（{'; '.join(parts)}）" if parts else ""
    return f"{result.claim}{suffix}"


def build_entry(
    manifest: PaperManifest,
    analysis: PaperAnalysis | None,
) -> CatalogEntry:
    """Build one catalog row. Unanalyzed papers still produce a row with empty
    analysis columns and the manifest status. Paths are workspace-relative."""
    paper_dir_rel = f"{PAPERS_DIRNAME}/{manifest.paper_id}"
    entry = CatalogEntry(
        paper_id=manifest.paper_id,
        authors="",
        source_url=manifest.source_url or "",
        arxiv_id=manifest.arxiv_id or "",
        pdf_path=f"{paper_dir_rel}/{ORIGINAL_PDF_FILENAME}",
        status=str(manifest.status),
        imported_at=manifest.created_at.isoformat(timespec="seconds"),
        analyzed_at=(
            manifest.analysis_finished_at.isoformat(timespec="seconds")
            if manifest.analysis_finished_at
            else ""
        ),
        model=manifest.model or "",
        prompt_version=manifest.prompt_version or "",
        sha256=manifest.file_sha256 or "",
    )
    if analysis is None:
        return entry

    metadata = analysis.metadata
    classification = analysis.classification
    experiments = analysis.experiments
    limitations = analysis.limitations

    limitation_items = [_clip(c.statement) for c in limitations.author_stated_limitations[:2]]
    limitation_items += [
        _clip(c.statement) + "（AI 推断）" for c in limitations.analyst_inferred_limitations[:1]
    ]

    entry.title = _clean(metadata.title)
    entry.takeaway = _clean(analysis.one_sentence_takeaway)
    entry.research_problem = _clean(analysis.research_problem.one_sentence_problem)
    entry.core_method = _clip(analysis.method.core_idea)
    entry.method_tags = _join(classification.method_tags)
    entry.key_contributions = _join(
        [_clip(c.statement) for c in analysis.contributions[:_TOP_ITEMS]]
    )
    entry.main_results = _join(
        [_clip(_result_cell(r)) for r in experiments.main_results[:_TOP_ITEMS]]
    )
    entry.limitations = _join(limitation_items)
    entry.reusable_ideas = _join([_clip(i) for i in analysis.reusable_ideas[:_TOP_ITEMS]])
    entry.future_work = _join([_clip(c.statement) for c in limitations.future_work[:_TOP_ITEMS]])
    entry.authors = _join(metadata.authors)
    entry.year = str(metadata.year) if metadata.year else ""
    entry.venue = _clean(metadata.venue or "")
    entry.paper_type = _clean(classification.paper_type)
    entry.primary_category = classification.primary_category
    entry.secondary_category = classification.secondary_category or ""
    entry.task_tags = _join(classification.task_tags)
    entry.application_tags = _join(classification.application_tags)
    entry.datasets = _join([d.name for d in experiments.datasets])
    entry.metrics = _join(experiments.metrics)
    entry.code_url = analysis.reproducibility.code_url or ""
    entry.doi = metadata.doi or ""
    entry.doc_path = f"{paper_dir_rel}/{ANALYSIS_DIRNAME}/{ANALYSIS_MD_FILENAME}"
    return entry
