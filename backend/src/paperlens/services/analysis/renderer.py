"""AnalysisRenderer: PaperAnalysis -> analysis.md via Jinja2 (no LLM involved).

LLM-produced text fields are inserted as plain text (R8: never trusted as
HTML/instructions). Evidence lines are attached only to the designated
important-claim groups; the Evidence Index lists exactly the chunk ids that
were rendered.
"""

import os
import uuid
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from paperlens.core.constants import ANALYSIS_DIRNAME, ANALYSIS_MD_FILENAME
from paperlens.domain.models import (
    Claim,
    EvidenceRef,
    MethodComponent,
    PaperAnalysis,
    ResultClaim,
)

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_EMPTY_NOTE = "论文未明确提供相关信息。"


class AnalysisRenderer:
    def __init__(self) -> None:
        self._env = Environment(
            loader=FileSystemLoader(_TEMPLATE_DIR),
            autoescape=False,  # markdown output; fields are plain text by design
            trim_blocks=True,
            lstrip_blocks=True,
            keep_trailing_newline=True,
        )

    def render(self, analysis: PaperAnalysis) -> str:
        template = self._env.get_template("analysis.md.j2")
        context = self._build_context(analysis)
        return template.render(**context)

    def render_to_file(self, analysis: PaperAnalysis, paper_dir: Path) -> Path:
        path = paper_dir / ANALYSIS_DIRNAME / ANALYSIS_MD_FILENAME
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        tmp_path.write_text(self.render(analysis), encoding="utf-8")
        os.replace(tmp_path, path)
        return path

    def _build_context(self, analysis: PaperAnalysis) -> dict[str, Any]:
        evidence_index: list[tuple[str, str]] = []
        seen: set[str] = set()

        def index(evidence: list[EvidenceRef]) -> str:
            ids: list[str] = []
            for ref in evidence:
                ids.append(ref.chunk_id)
                if ref.chunk_id not in seen:
                    seen.add(ref.chunk_id)
                    evidence_index.append((ref.chunk_id, ref.section_heading or ""))
            return ", ".join(ids)

        def claims(items: list[Claim]) -> list[dict[str, str]]:
            return [
                {"text": item.statement, "evidence": index(item.evidence)}
                for item in items
            ]

        def components(items: list[MethodComponent]) -> list[dict[str, str]]:
            return [
                {
                    "name": item.name,
                    "purpose": item.purpose,
                    "mechanism": item.mechanism,
                    "evidence": index(item.evidence),
                }
                for item in items
            ]

        def results(items: list[ResultClaim]) -> list[dict[str, str]]:
            rendered = []
            for item in items:
                detail_parts = []
                if item.metric and item.value:
                    detail_parts.append(f"{item.metric}={item.value}")
                elif item.metric:
                    detail_parts.append(item.metric)
                elif item.value:
                    detail_parts.append(item.value)
                if item.comparison:
                    detail_parts.append(f"对比 {item.comparison}")
                rendered.append(
                    {
                        "claim": item.claim,
                        "detail": "；".join(detail_parts),
                        "evidence": index(item.evidence),
                    }
                )
            return rendered

        metadata = analysis.metadata
        meta_rows = [
            ("作者", ", ".join(metadata.authors)),
            ("年份", str(metadata.year) if metadata.year else ""),
            ("Venue", metadata.venue or ""),
            ("发表类型", metadata.publication_type or ""),
            ("发表日期", metadata.publication_date or ""),
            ("DOI", metadata.doi or ""),
            ("arXiv", metadata.arxiv_id or ""),
            ("语言", metadata.language or ""),
            ("关键词", ", ".join(metadata.keywords)),
        ]

        return {
            "a": analysis,
            "empty_note": _EMPTY_NOTE,
            "meta_rows": [(label, value) for label, value in meta_rows if value],
            "problem_limitations": claims(
                analysis.research_problem.existing_method_limitations
            ),
            "components": components(analysis.method.key_components),
            "main_results": results(analysis.experiments.main_results),
            "ablations": results(analysis.experiments.ablations),
            "robustness": results(analysis.experiments.robustness_or_generalization),
            "efficiency": results(analysis.experiments.efficiency),
            "contributions": claims(analysis.contributions),
            "author_limitations": claims(analysis.limitations.author_stated_limitations),
            "inferred_limitations": claims(analysis.limitations.analyst_inferred_limitations),
            "future_work": claims(analysis.limitations.future_work),
            "evidence_index": evidence_index,
        }
