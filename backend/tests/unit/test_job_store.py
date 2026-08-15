"""JobStore: id generation, save/load/list round-trip, error paths."""

import pytest

from paperlens.core.exceptions import NotFoundError, PathSecurityError
from paperlens.domain.enums import JobStatus
from paperlens.domain.models import JobRecord
from paperlens.services.jobs.persistence import JobStore


def test_new_job_id_format(store_dirs) -> None:
    import re

    store = JobStore(store_dirs)
    job_id = store.new_job_id()
    assert re.fullmatch(r"^job_[a-f0-9]{12}$", job_id)
    assert store.new_job_id() != job_id


def test_save_load_roundtrip(store_dirs) -> None:
    store = JobStore(store_dirs)
    record = JobRecord(
        job_id=store.new_job_id(),
        paper_id="paper_0123456789ab",
        status=JobStatus.DOWNLOADING,
        progress=30,
        current_step="下载 PDF",
    )
    store.save(record)
    loaded = store.load(record.job_id)
    assert loaded.job_id == record.job_id
    assert loaded.paper_id == "paper_0123456789ab"
    assert loaded.status is JobStatus.DOWNLOADING
    assert loaded.progress == 30
    assert loaded.current_step == "下载 PDF"


def test_list_newest_first(store_dirs) -> None:
    store = JobStore(store_dirs)
    first = JobRecord(job_id=store.new_job_id())
    store.save(first)
    second = JobRecord(job_id=store.new_job_id())
    store.save(second)
    listed = store.list()
    assert [record.job_id for record in listed] == [second.job_id, first.job_id]


def test_load_missing_raises_not_found(store_dirs) -> None:
    store = JobStore(store_dirs)
    with pytest.raises(NotFoundError) as exc_info:
        store.load("job_000000000000")
    assert exc_info.value.http_status == 404


def test_load_invalid_id_rejected(store_dirs) -> None:
    store = JobStore(store_dirs)
    with pytest.raises(PathSecurityError):
        store.load("../../etc/passwd")
    with pytest.raises(PathSecurityError):
        store.load("job_NOTHEX!!")


def test_corrupt_job_file_skipped_in_list(store_dirs, caplog) -> None:
    store = JobStore(store_dirs)
    store.save(JobRecord(job_id=store.new_job_id()))
    (store_dirs / "job_ffffffffffff.json").write_text("{broken", encoding="utf-8")
    listed = store.list()
    assert len(listed) == 1
    assert "corrupt job file" in caplog.text
