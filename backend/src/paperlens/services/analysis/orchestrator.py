"""AnalysisOrchestrator: deterministic 7-stage pipeline (Q6).

Per stage: retrieve (chunk stages) -> format context -> generate_json ->
pydantic validation -> on failure: one json_repair attempt -> retry the
original prompt -> give up after ANALYSIS_MAX_ATTEMPTS with AnalysisError.
Stage debug JSON (output, used chunk ids, usage, attempts, validator notes,
dropped evidence) is written to analysis/stages/<stage>.json; the final
PaperAnalysis is assembled in code and atomically written to analysis/analysis.json.
"""

import json
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from paperlens.core.config import Settings
from paperlens.core.constants import (
    ANALYSIS_DIRNAME,
    ANALYSIS_JSON_FILENAME,
    ANALYSIS_STAGES_DIRNAME,
    PROMPT_VERSION,
)
from paperlens.core.exceptions import AnalysisError, LLMError, LLMJsonError
from paperlens.core.logging import get_logger
from paperlens.domain.enums import JobStatus, PaperStatus
from paperlens.domain.models import (
    Classification,
    ExperimentAnalysis,
    LimitationAnalysis,
    LimitationStageOutput,
    LLMMessage,
    LLMUsage,
    MethodAnalysis,
    PaperAnalysis,
    PaperManifest,
    PaperMetadata,
    ReproducibilityInfo,
    ResearchProblemAnalysis,
    SynthesisResult,
    TokenUsage,
)
from paperlens.domain.protocols import LLMProvider
from paperlens.services.analysis.context import format_chunks
from paperlens.services.analysis.prompt_loader import load_prompt, render
from paperlens.services.analysis.stages import RETRIEVAL_TOP_K, STAGES, StageDef
from paperlens.services.analysis.taxonomy import Taxonomy
from paperlens.services.analysis.validator import AnalysisValidator, StageValidation
from paperlens.services.ingestion.service import read_manifest, write_manifest
from paperlens.services.retrieval.retriever import HybridRetriever

logger = get_logger(__name__)

ProgressCallback = Callable[[JobStatus, int, str], None]
_PREVIOUS_RESPONSE_MAX_CHARS = 4000
_VALIDATION_ERROR_MAX_ITEMS = 10


@dataclass
class AnalysisRunResult:
    analysis: PaperAnalysis
    total_usage: LLMUsage
    attempts: dict[str, int] = field(default_factory=dict)


class AnalysisOrchestrator:
    def __init__(
        self,
        llm: LLMProvider,
        retriever: HybridRetriever,
        settings: Settings,
        taxonomy: Taxonomy,
        *,
        prompt_version: str = PROMPT_VERSION,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        self._llm = llm
        self._retriever = retriever
        self._settings = settings
        self._taxonomy = taxonomy
        self._prompt_version = prompt_version
        self._on_progress = on_progress
        self._validator = AnalysisValidator(taxonomy)

    async def run(self, paper_dir: Path) -> AnalysisRunResult:
        if not self._retriever.chunks:
            raise AnalysisError(
                "文档内容为空，无法分析（可能是扫描版 PDF 解析失败）",
                code="EMPTY_DOCUMENT",
                retryable=False,
            )

        manifest = read_manifest(paper_dir)
        manifest.status = PaperStatus.ANALYZING
        manifest.model = self._settings.DEEPSEEK_MODEL
        manifest.prompt_version = self._prompt_version
        manifest.analysis_started_at = datetime.now()
        manifest.updated_at = datetime.now()
        write_manifest(paper_dir, manifest)

        outputs: dict[str, BaseModel] = {}
        total_usage = LLMUsage()
        attempts: dict[str, int] = {}
        previous_used_ids: set[str] = set()
        for stage in STAGES:
            output, debug, stage_usage = await self._run_stage(stage, outputs, previous_used_ids)
            outputs[stage.name] = output
            attempts[stage.name] = debug["attempts"]
            previous_used_ids |= set(debug["used_chunk_ids"])
            self._accumulate(total_usage, stage_usage)
            self._write_stage_debug(paper_dir, stage, debug)

        analysis = self._assemble(outputs)
        self._backfill_from_manifest(analysis, manifest)
        self._write_json_atomic(
            paper_dir / ANALYSIS_DIRNAME / ANALYSIS_JSON_FILENAME,
            analysis.model_dump(mode="json"),
        )

        manifest = read_manifest(paper_dir)
        manifest.analysis_finished_at = datetime.now()
        manifest.token_usage = TokenUsage(
            prompt_tokens=total_usage.input_tokens,
            completion_tokens=total_usage.output_tokens,
            total_tokens=total_usage.input_tokens + total_usage.output_tokens,
        )
        manifest.updated_at = datetime.now()
        write_manifest(paper_dir, manifest)

        return AnalysisRunResult(analysis=analysis, total_usage=total_usage, attempts=attempts)

    async def _run_stage(
        self,
        stage: StageDef,
        previous: dict[str, BaseModel],
        previous_used_ids: set[str],
    ) -> tuple[BaseModel, dict[str, Any], LLMUsage]:
        self._report(stage.job_status, stage.progress, f"分析中：{stage.name}")

        if stage.input_kind == "chunks":
            selected = self._retriever.retrieve_with_budget(
                stage.query,
                top_k=RETRIEVAL_TOP_K,
                section_hints=stage.section_hints,
                budget_chars=self._settings.STAGE_CONTEXT_BUDGET_CHARS,
            )
            if not selected:
                # Tiny corpora can zero out BM25 idf (overlap duplicates terms
                # across chunks); guarantee context by taking chunks in order.
                selected = self._first_chunks_within_budget()
                logger.warning(
                    "stage %s: retrieval returned nothing; using first %d chunks",
                    stage.name,
                    len(selected),
                )
            used_chunk_ids = {chunk.chunk_id for chunk in selected}
            user_prompt = render(
                load_prompt(stage.prompt_file), document_chunks=format_chunks(selected)
            )
        else:
            used_chunk_ids = set()
            user_prompt = self._render_previous_prompt(stage, previous)

        # Evidence in chunk stages must reference this stage's context; evidence
        # carried forward into classification/synthesis may reference anything
        # earlier stages actually used.
        allowed_chunk_ids = used_chunk_ids if stage.input_kind == "chunks" else previous_used_ids

        messages = [
            LLMMessage(role="system", content=load_prompt("system")),
            LLMMessage(role="user", content=user_prompt),
        ]

        max_attempts = self._settings.ANALYSIS_MAX_ATTEMPTS
        failure_summary: str | None = None
        failure_raw = ""
        repaired = False
        attempts = 0
        usage = LLMUsage()

        while attempts < max_attempts:
            attempts += 1
            if failure_summary is not None and not repaired:
                attempt_messages = [
                    LLMMessage(role="system", content=load_prompt("system")),
                    LLMMessage(
                        role="user",
                        content=render(
                            load_prompt("json_repair"),
                            validation_errors=failure_summary,
                            schema=json.dumps(
                                stage.output_model.model_json_schema(), ensure_ascii=False
                            ),
                            previous_response=failure_raw[:_PREVIOUS_RESPONSE_MAX_CHARS],
                        ),
                    ),
                ]
                repaired = True
            else:
                attempt_messages = messages

            try:
                data, result = await self._llm.generate_json(attempt_messages)
            except LLMJsonError as exc:
                logger.warning("stage %s attempt %d: invalid JSON", stage.name, attempts)
                failure_summary = "输出不是合法 JSON"
                failure_raw = exc.raw_text
                continue
            except LLMError as exc:
                raise AnalysisError(
                    f"分析阶段 {stage.name} 的模型调用失败：{exc.message}",
                    code="ANALYSIS_STAGE_FAILED",
                    retryable=exc.retryable,
                    detail={"stage": stage.name, "reason": exc.code},
                ) from exc
            self._accumulate(usage, result.usage)

            try:
                model = stage.output_model.model_validate(data)
            except ValidationError as exc:
                logger.warning("stage %s attempt %d: schema invalid", stage.name, attempts)
                failure_summary = _summarize_validation_errors(exc)
                failure_raw = result.text
                continue

            validation: StageValidation = self._validator.validate_stage(
                stage.name, model, allowed_chunk_ids
            )
            debug = {
                "stage": stage.name,
                "attempts": attempts,
                "used_chunk_ids": sorted(used_chunk_ids),
                "usage": usage.model_dump(),
                "validator_notes": validation.notes,
                "dropped_evidence": validation.dropped_evidence,
                "output": validation.model.model_dump(mode="json"),
            }
            return validation.model, debug, usage

        raise AnalysisError(
            f"分析阶段 {stage.name} 在 {attempts} 次尝试后仍失败",
            code="ANALYSIS_STAGE_FAILED",
            retryable=True,
            detail={
                "stage": stage.name,
                "attempts": attempts,
                "last_error": failure_summary,
            },
        )

    def _first_chunks_within_budget(self) -> list[Any]:
        """Document-order chunks truncated to the stage budget (fallback)."""
        budget = self._settings.STAGE_CONTEXT_BUDGET_CHARS
        selected: list[Any] = []
        total = 0
        for chunk in self._retriever.chunks:
            if selected and total + len(chunk.content) > budget:
                break
            selected.append(chunk)
            total += len(chunk.content)
        return selected

    def _render_previous_prompt(self, stage: StageDef, previous: dict[str, BaseModel]) -> str:
        def dump(names: list[str]) -> str:
            return json.dumps(
                {name: previous[name].model_dump(mode="json") for name in names},
                ensure_ascii=False,
                indent=2,
            )

        if stage.name == "classification":
            return render(
                load_prompt(stage.prompt_file),
                taxonomy=self._taxonomy.format_for_prompt(),
                paper_analysis=dump(["metadata", "problem", "method", "experiments"]),
            )
        return render(
            load_prompt(stage.prompt_file),
            previous_analysis=dump(
                ["metadata", "problem", "method", "experiments", "limitations", "classification"]
            ),
        )

    @staticmethod
    def _backfill_from_manifest(analysis: PaperAnalysis, manifest: PaperManifest) -> None:
        """Ingestion-time identifiers are ground truth: backfill values the LLM
        could not extract from the PDF body. Never overwrite an LLM-found value."""
        if not analysis.metadata.arxiv_id and manifest.arxiv_id:
            analysis.metadata.arxiv_id = manifest.arxiv_id

    def _assemble(self, outputs: dict[str, BaseModel]) -> PaperAnalysis:
        limitations_output = cast("LimitationStageOutput", outputs["limitations"])
        synthesis = cast("SynthesisResult", outputs["synthesis"])
        limitations = LimitationAnalysis.model_validate(
            limitations_output.model_dump(include=set(LimitationAnalysis.model_fields))
        )
        return PaperAnalysis(
            metadata=cast("PaperMetadata", outputs["metadata"]),
            one_sentence_takeaway=synthesis.one_sentence_takeaway,
            executive_summary=synthesis.executive_summary,
            research_problem=cast("ResearchProblemAnalysis", outputs["problem"]),
            method=cast("MethodAnalysis", outputs["method"]),
            experiments=cast("ExperimentAnalysis", outputs["experiments"]),
            contributions=synthesis.contributions,
            limitations=limitations,
            reproducibility=limitations_output.reproducibility or ReproducibilityInfo(),
            classification=cast("Classification", outputs["classification"]),
            important_figures_or_tables=synthesis.important_figures_or_tables,
            reusable_ideas=synthesis.reusable_ideas,
            reading_notes=synthesis.reading_notes,
            prompt_version=self._prompt_version,
            model=self._settings.DEEPSEEK_MODEL,
        )

    def _write_stage_debug(
        self, paper_dir: Path, stage: StageDef, debug: dict[str, Any]
    ) -> None:
        path = paper_dir / ANALYSIS_DIRNAME / ANALYSIS_STAGES_DIRNAME / f"{stage.name}.json"
        self._write_json_atomic(path, debug)

    @staticmethod
    def _write_json_atomic(path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp_path, path)

    @staticmethod
    def _accumulate(total: LLMUsage, usage: LLMUsage | None) -> None:
        if usage is None:
            return
        total.input_tokens += usage.input_tokens
        total.output_tokens += usage.output_tokens
        if usage.reasoning_tokens:
            total.reasoning_tokens = (total.reasoning_tokens or 0) + usage.reasoning_tokens

    def _report(self, status: JobStatus, progress: int, step: str) -> None:
        if self._on_progress is not None:
            self._on_progress(status, progress, step)


def _summarize_validation_errors(exc: ValidationError) -> str:
    lines = [
        f"{'.'.join(str(loc) for loc in error['loc'])}: {error['msg']}"
        for error in exc.errors()[:_VALIDATION_ERROR_MAX_ITEMS]
    ]
    return "\n".join(lines)
