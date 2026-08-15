"""Domain models: pydantic v2 records shared across services."""

from paperlens.domain.models.analysis import (
    Claim,
    Classification,
    DatasetInfo,
    EvidenceRef,
    ExperimentAnalysis,
    LimitationAnalysis,
    LimitationStageOutput,
    MethodAnalysis,
    MethodComponent,
    PaperAnalysis,
    PaperMetadata,
    ReproducibilityInfo,
    ResearchProblemAnalysis,
    ResultClaim,
    SynthesisResult,
)
from paperlens.domain.models.catalog import CatalogEntry
from paperlens.domain.models.chunk import DocumentChunk, DocumentSection
from paperlens.domain.models.job import JobRecord
from paperlens.domain.models.llm import LLMMessage, LLMResult, LLMUsage
from paperlens.domain.models.paper import PaperManifest, TokenUsage
from paperlens.domain.models.parsed import ParsedDocument
from paperlens.domain.models.source import ResolvedSource

__all__ = [
    "CatalogEntry",
    "Claim",
    "Classification",
    "DatasetInfo",
    "DocumentChunk",
    "DocumentSection",
    "EvidenceRef",
    "ExperimentAnalysis",
    "JobRecord",
    "LLMMessage",
    "LLMResult",
    "LLMUsage",
    "LimitationAnalysis",
    "LimitationStageOutput",
    "MethodAnalysis",
    "MethodComponent",
    "PaperAnalysis",
    "PaperManifest",
    "PaperMetadata",
    "ParsedDocument",
    "ReproducibilityInfo",
    "ResearchProblemAnalysis",
    "ResolvedSource",
    "ResultClaim",
    "SynthesisResult",
    "TokenUsage",
]
