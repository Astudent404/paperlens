"""Resume-point matrix, crash recovery, history retention, job deletion."""

from pathlib import Path

from paperlens.domain.enums import JobStatus
from paperlens.domain.models import JobRecord
from paperlens.services.analysis.history import archive_analysis
from paperlens.services.jobs.persistence import JobStore
from paperlens.services.jobs.recovery import recover_interrupted_jobs
from paperlens.services.pipeline import determine_resume_point


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")


class TestResumePoints:
    def test_no_pdf_starts_from_ingest(self, tmp_path: Path) -> None:
        assert determine_resume_point(tmp_path) == "ingest"

    def test_pdf_only_starts_parsing(self, tmp_path: Path) -> None:
        _touch(tmp_path / "original.pdf")
        assert determine_resume_point(tmp_path) == "parsing"

    def test_parsed_starts_normalizing(self, tmp_path: Path) -> None:
        _touch(tmp_path / "original.pdf")
        _touch(tmp_path / "parsed" / "document.md")
        assert determine_resume_point(tmp_path) == "normalizing"

    def test_chunks_start_analyzing(self, tmp_path: Path) -> None:
        _touch(tmp_path / "original.pdf")
        _touch(tmp_path / "parsed" / "document.md")
        _touch(tmp_path / "normalized" / "chunks.json")
        assert determine_resume_point(tmp_path) == "analyzing"

    def test_analysis_json_starts_rendering(self, tmp_path: Path) -> None:
        _touch(tmp_path / "original.pdf")
        _touch(tmp_path / "parsed" / "document.md")
        _touch(tmp_path / "normalized" / "chunks.json")
        _touch(tmp_path / "analysis" / "analysis.json")
        assert determine_resume_point(tmp_path) == "rendering"

    def test_analysis_md_starts_exporting(self, tmp_path: Path) -> None:
        _touch(tmp_path / "original.pdf")
        _touch(tmp_path / "parsed" / "document.md")
        _touch(tmp_path / "normalized" / "chunks.json")
        _touch(tmp_path / "analysis" / "analysis.json")
        _touch(tmp_path / "analysis" / "analysis.md")
        assert determine_resume_point(tmp_path) == "exporting"


class TestRecovery:
    def test_active_jobs_marked_interrupted(self, store_dirs: Path) -> None:
        store = JobStore(store_dirs)
        active = JobRecord(job_id=store.new_job_id(), status=JobStatus.ANALYZING_METHOD)
        parsed_mid = JobRecord(job_id=store.new_job_id(), status=JobStatus.PARSED)
        done = JobRecord(job_id=store.new_job_id(), status=JobStatus.READY)
        failed = JobRecord(job_id=store.new_job_id(), status=JobStatus.FAILED_PARSE)
        already = JobRecord(job_id=store.new_job_id(), status=JobStatus.INTERRUPTED)
        for record in (active, parsed_mid, done, failed, already):
            store.save(record)

        recovered = recover_interrupted_jobs(store)
        assert recovered == 2  # ANALYZING_METHOD + PARSED（崩溃即中断点）

        after = {record.job_id: record for record in store.list()}
        assert after[active.job_id].status is JobStatus.INTERRUPTED
        assert after[active.job_id].retryable is True
        assert "中断" in after[active.job_id].error
        assert after[parsed_mid.job_id].status is JobStatus.INTERRUPTED
        # 终态不动
        assert after[done.job_id].status is JobStatus.READY
        assert after[failed.job_id].status is JobStatus.FAILED_PARSE
        assert after[failed.job_id].error is None

    def test_nothing_to_recover(self, store_dirs: Path) -> None:
        store = JobStore(store_dirs)
        store.save(JobRecord(job_id=store.new_job_id(), status=JobStatus.READY))
        assert recover_interrupted_jobs(store) == 0


class TestHistoryRetention:
    def test_archive_and_prune(self, tmp_path: Path) -> None:
        analysis_dir = tmp_path / "analysis"
        archives = []
        for i in range(4):
            _touch(analysis_dir / "analysis.json")
            _touch(analysis_dir / "analysis.md")
            (analysis_dir / "analysis.md").write_text(f"version {i}", encoding="utf-8")
            archive = archive_analysis(tmp_path, keep=3)
            assert archive is not None
            archives.append(archive)

        history = analysis_dir / "history"
        remaining = sorted(p.name for p in history.iterdir() if p.is_dir())
        assert len(remaining) == 3  # 只留最近 3 份
        assert archives[0].name not in remaining  # 最旧的被删
        # 归档内容完整
        latest = history / remaining[-1]
        assert (latest / "analysis.json").is_file()
        assert (latest / "analysis.md").read_text(encoding="utf-8") == "version 3"

    def test_nothing_to_archive(self, tmp_path: Path) -> None:
        assert archive_analysis(tmp_path, keep=3) is None


class TestJobDeletion:
    def test_delete_for_paper(self, store_dirs: Path) -> None:
        store = JobStore(store_dirs)
        mine = JobRecord(job_id=store.new_job_id(), paper_id="paper_aaaaaaaaaaaa")
        other = JobRecord(job_id=store.new_job_id(), paper_id="paper_bbbbbbbbbbbb")
        orphan = JobRecord(job_id=store.new_job_id(), paper_id=None)
        for record in (mine, other, orphan):
            store.save(record)
        assert store.delete_for_paper("paper_aaaaaaaaaaaa") == 1
        remaining = store.list()
        assert {r.job_id for r in remaining} == {other.job_id, orphan.job_id}
