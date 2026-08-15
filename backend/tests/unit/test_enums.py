"""Enums: JobStatus helpers and JSON serialization of all domain enums."""

import json

from paperlens.domain.enums import JobStatus, PaperStatus, SourceType


def test_job_status_full_set() -> None:
    expected = {
        "PENDING", "RESOLVING", "DOWNLOADING", "DOWNLOADED", "PARSING", "PARSED",
        "NORMALIZING", "ANALYZING_METADATA", "ANALYZING_PROBLEM", "ANALYZING_METHOD",
        "ANALYZING_EXPERIMENTS", "ANALYZING_LIMITATIONS", "ANALYZING_CLASSIFICATION",
        "SYNTHESIZING", "RENDERING", "EXPORTING", "READY", "FAILED_RESOLVE",
        "FAILED_DOWNLOAD", "FAILED_PARSE", "FAILED_ANALYSIS", "FAILED_EXPORT",
        "INTERRUPTED",
    }
    assert {status.value for status in JobStatus} == expected


def test_terminal_statuses() -> None:
    for status in (
        JobStatus.READY,
        JobStatus.FAILED_RESOLVE,
        JobStatus.FAILED_DOWNLOAD,
        JobStatus.FAILED_PARSE,
        JobStatus.FAILED_ANALYSIS,
        JobStatus.FAILED_EXPORT,
        JobStatus.INTERRUPTED,
    ):
        assert status.is_terminal()
        assert not status.is_active()


def test_active_statuses() -> None:
    for status in (
        JobStatus.PENDING,
        JobStatus.RESOLVING,
        JobStatus.DOWNLOADING,
        JobStatus.PARSING,
        JobStatus.ANALYZING_METHOD,
        JobStatus.SYNTHESIZING,
        JobStatus.EXPORTING,
    ):
        assert status.is_active()
        assert not status.is_terminal()


def test_terminal_and_active_partition_all_statuses() -> None:
    for status in JobStatus:
        assert status.is_terminal() != status.is_active()


def test_enum_serialization() -> None:
    assert json.dumps(JobStatus.PARSING) == '"PARSING"'
    assert json.dumps(PaperStatus.READY) == '"READY"'
    assert json.dumps(SourceType.ARXIV) == '"ARXIV"'
    assert JobStatus("PARSING") is JobStatus.PARSING
    assert SourceType("LOCAL_FILE") is SourceType.LOCAL_FILE
