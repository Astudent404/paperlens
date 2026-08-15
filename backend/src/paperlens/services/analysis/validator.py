"""Stage output validation and conservative auto-correction.

Rules (architecture doc §22/§32-33, M2/M12):
- evidence chunk_ids must belong to the chunk set actually supplied to the
  stage; foreign ids are dropped (the claim itself is kept, with a warning).
- classification tags/keywords are trimmed, alias-normalized, deduplicated
  case-insensitively, and truncated to MAX_TAGS_PER_DIMENSION.
- primary/secondary category must come from the taxonomy closed set.
- confidence is clamped to [0, 1]; implausible years and malformed URLs are
  nulled. Every correction is recorded as a note.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel

from paperlens.core.constants import MAX_TAGS_PER_DIMENSION
from paperlens.core.logging import get_logger
from paperlens.services.analysis.taxonomy import Taxonomy

logger = get_logger(__name__)

_TAG_GROUPS = ("task_tags", "method_tags", "application_tags", "keywords")
_URL_FIELDS = ("code_url", "data_url", "model_or_checkpoint_url")
_MIN_YEAR = 1900


@dataclass
class StageValidation:
    model: BaseModel
    notes: list[str] = field(default_factory=list)
    dropped_evidence: list[str] = field(default_factory=list)


class AnalysisValidator:
    def __init__(self, taxonomy: Taxonomy) -> None:
        self._taxonomy = taxonomy

    def validate_stage(
        self, stage_name: str, model: BaseModel, allowed_chunk_ids: set[str]
    ) -> StageValidation:
        data = model.model_dump(mode="python")
        result = StageValidation(model=model)

        self._clean_evidence(data, allowed_chunk_ids, result)
        if stage_name == "classification":
            self._validate_classification(data, result)
        elif stage_name == "metadata":
            self._validate_metadata(data, result)
        elif stage_name == "limitations":
            reproducibility = data.get("reproducibility")
            if isinstance(reproducibility, dict):
                self._validate_urls(reproducibility, result)

        for note in result.notes:
            logger.warning("validator[%s]: %s", stage_name, note)
        result.model = type(model).model_validate(data)
        return result

    def _clean_evidence(
        self, node: Any, allowed: set[str], result: StageValidation
    ) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "evidence" and isinstance(value, list):
                    kept = []
                    for item in value:
                        chunk_id = item.get("chunk_id") if isinstance(item, dict) else None
                        if chunk_id is not None and chunk_id not in allowed:
                            result.dropped_evidence.append(str(chunk_id))
                            result.notes.append(f"剔除无效 evidence chunk_id: {chunk_id}")
                        else:
                            kept.append(item)
                    if value and not kept and any(
                        k in node for k in ("statement", "claim", "name")
                    ):
                        result.notes.append(
                            "Claim 的全部 evidence 被剔除，陈述保留但已无证据引用"
                        )
                    node[key] = kept
                else:
                    self._clean_evidence(value, allowed, result)
        elif isinstance(node, list):
            for item in node:
                self._clean_evidence(item, allowed, result)

    def _validate_classification(self, data: dict[str, Any], result: StageValidation) -> None:
        names = self._taxonomy.category_names
        primary = data.get("primary_category")
        if primary not in names:
            result.notes.append(f"非法 primary_category {primary!r}，改为 Other")
            data["primary_category"] = "Other"
        secondary = data.get("secondary_category")
        if secondary is not None and secondary not in names:
            result.notes.append(f"非法 secondary_category {secondary!r}，置为 None")
            data["secondary_category"] = None

        confidence: Any = data.get("confidence")
        try:
            clamped = min(1.0, max(0.0, float(confidence)))
        except (TypeError, ValueError):
            clamped = 0.5
            result.notes.append(f"confidence {confidence!r} 不可解析，置为 0.5")
        if clamped != confidence:
            result.notes.append(f"confidence {confidence!r} clamp 到 {clamped}")
        data["confidence"] = clamped

        for group in _TAG_GROUPS:
            data[group] = self._normalize_tags(data.get(group) or [], result)

    def _normalize_tags(self, tags: list[Any], result: StageValidation) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for raw in tags:
            if not isinstance(raw, str):
                continue
            tag = raw.strip()
            if not tag:
                continue
            canonical = self._taxonomy.alias_for(tag) or tag
            key = canonical.casefold()
            if key in seen:
                result.notes.append(f"标签去重: {tag}")
                continue
            seen.add(key)
            if canonical != tag:
                result.notes.append(f"标签归一: {tag} -> {canonical}")
            normalized.append(canonical)
        if len(normalized) > MAX_TAGS_PER_DIMENSION:
            result.notes.append(f"标签截断 {len(normalized)} -> {MAX_TAGS_PER_DIMENSION}")
            normalized = normalized[:MAX_TAGS_PER_DIMENSION]
        return normalized

    def _validate_metadata(self, data: dict[str, Any], result: StageValidation) -> None:
        year = data.get("year")
        if year is not None:
            max_year = datetime.now().year + 1
            if not isinstance(year, int) or not (_MIN_YEAR <= year <= max_year):
                result.notes.append(f"异常年份 {year!r}，置为 None")
                data["year"] = None

    def _validate_urls(self, data: dict[str, Any], result: StageValidation) -> None:
        for field_name in _URL_FIELDS:
            value = data.get(field_name)
            if value is not None and not _is_http_url(str(value)):
                result.notes.append(f"非法 URL {field_name}={value!r}，置为 None")
                data[field_name] = None


def _is_http_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)
