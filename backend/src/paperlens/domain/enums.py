"""Domain enumerations: job/paper lifecycle states and source types."""

from enum import StrEnum


class JobStatus(StrEnum):
    """Full job state machine (architecture doc §47)."""

    PENDING = "PENDING"
    RESOLVING = "RESOLVING"
    DOWNLOADING = "DOWNLOADING"
    DOWNLOADED = "DOWNLOADED"
    PARSING = "PARSING"
    PARSED = "PARSED"
    NORMALIZING = "NORMALIZING"
    ANALYZING_METADATA = "ANALYZING_METADATA"
    ANALYZING_PROBLEM = "ANALYZING_PROBLEM"
    ANALYZING_METHOD = "ANALYZING_METHOD"
    ANALYZING_EXPERIMENTS = "ANALYZING_EXPERIMENTS"
    ANALYZING_LIMITATIONS = "ANALYZING_LIMITATIONS"
    ANALYZING_CLASSIFICATION = "ANALYZING_CLASSIFICATION"
    SYNTHESIZING = "SYNTHESIZING"
    RENDERING = "RENDERING"
    EXPORTING = "EXPORTING"
    READY = "READY"
    FAILED_RESOLVE = "FAILED_RESOLVE"
    FAILED_DOWNLOAD = "FAILED_DOWNLOAD"
    FAILED_PARSE = "FAILED_PARSE"
    FAILED_ANALYSIS = "FAILED_ANALYSIS"
    FAILED_EXPORT = "FAILED_EXPORT"
    INTERRUPTED = "INTERRUPTED"

    def is_terminal(self) -> bool:
        """True when the job has reached a final state (success, failure or interrupted)."""
        return self in _TERMINAL_STATUSES

    def is_active(self) -> bool:
        """True when the job is queued or running (not terminal)."""
        return self in _ACTIVE_STATUSES


_TERMINAL_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.READY,
        JobStatus.FAILED_RESOLVE,
        JobStatus.FAILED_DOWNLOAD,
        JobStatus.FAILED_PARSE,
        JobStatus.FAILED_ANALYSIS,
        JobStatus.FAILED_EXPORT,
        JobStatus.INTERRUPTED,
    }
)

_ACTIVE_STATUSES: frozenset[JobStatus] = frozenset(set(JobStatus) - _TERMINAL_STATUSES)


class PaperStatus(StrEnum):
    """Lifecycle state of a paper in the library."""

    INGESTING = "INGESTING"
    DOWNLOADED = "DOWNLOADED"
    PARSING = "PARSING"
    PARSED = "PARSED"
    ANALYZING = "ANALYZING"
    READY = "READY"
    FAILED = "FAILED"


class SourceType(StrEnum):
    """How the paper's PDF was obtained."""

    LOCAL_FILE = "LOCAL_FILE"
    DIRECT_PDF = "DIRECT_PDF"
    ARXIV = "ARXIV"
