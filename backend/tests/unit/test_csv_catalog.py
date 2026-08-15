"""CsvCatalogRepository: round-trip, BOM, notes preservation, filters, corruption."""

import csv

import pytest

from paperlens.domain.models import CatalogEntry
from paperlens.services.catalog.base import HEADERS
from paperlens.services.catalog.csv_catalog import CsvCatalogRepository
from paperlens.services.workspace import WorkspaceManager


@pytest.fixture
def repo(workspace: WorkspaceManager) -> CsvCatalogRepository:
    return CsvCatalogRepository(workspace)


def _entry(paper_id: str, **overrides: str) -> CatalogEntry:
    base = {
        "paper_id": paper_id,
        "title": f"标题-{paper_id}",
        "imported_at": "2026-01-01T00:00:00",
        "status": "READY",
    }
    base.update(overrides)
    return CatalogEntry(**base)


class TestRoundTrip:
    def test_upsert_and_read_back(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa", takeaway="结论"))
        repo.upsert_paper(_entry("paper_bbbbbbbbbbbb"))
        entries = repo.list_papers()
        assert len(entries) == 2
        found = repo.get_paper("paper_aaaaaaaaaaaa")
        assert found is not None
        assert found.takeaway == "结论"

    def test_bom_and_headers(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        raw = repo.path.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM
        text = raw.decode("utf-8-sig")
        assert text.splitlines()[0].split(",")[:2] == ["Paper ID", "标题"]
        assert "人工备注" in text.splitlines()[0]

    def test_upsert_replaces_in_place(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa", title="旧标题"))
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa", title="新标题"))
        entries = repo.list_papers()
        assert len(entries) == 1
        assert entries[0].title == "新标题"

    def test_remove(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        repo.remove_paper("paper_aaaaaaaaaaaa")
        assert repo.list_papers() == []
        repo.remove_paper("paper_aaaaaaaaaaaa")  # 幂等


class TestNotesPreservation:
    def test_human_notes_survive_upsert(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        # 模拟用户在 Excel 里填写了人工备注
        with repo.path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        rows[0]["人工备注"] = "值得一读，复现成本低"
        with repo.path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=HEADERS)
            writer.writeheader()
            writer.writerows(rows)

        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa", title="重新分析后的标题"))
        entry = repo.get_paper("paper_aaaaaaaaaaaa")
        assert entry is not None
        assert entry.title == "重新分析后的标题"
        assert entry.notes == "值得一读，复现成本低"


class TestReplaceAll:
    def test_replace_all_writes_exact_set(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        repo.upsert_paper(_entry("paper_bbbbbbbbbbbb"))
        # 全量重建：旧行被丢弃，只保留传入的 entries
        repo.replace_all([_entry("paper_cccccccccccc", notes="人工备注保留")])
        entries = repo.list_papers()
        assert [e.paper_id for e in entries] == ["paper_cccccccccccc"]
        assert entries[0].notes == "人工备注保留"

    def test_replace_all_empty(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        repo.replace_all([])
        assert repo.list_papers() == []


class TestFiltersAndSort:
    @pytest.fixture
    def filled(self, repo: CsvCatalogRepository) -> CsvCatalogRepository:
        repo.upsert_paper(
            _entry(
                "paper_aaaaaaaaaaaa",
                title="Attention Survey",
                authors="Alice",
                primary_category="Machine Learning",
                year="2024",
                imported_at="2026-01-02T00:00:00",
            )
        )
        repo.upsert_paper(
            _entry(
                "paper_bbbbbbbbbbbb",
                title="Retrieval Paper",
                authors="Bob",
                primary_category="Computer Science",
                year="2023",
                imported_at="2026-01-01T00:00:00",
                status="DOWNLOADED",
            )
        )
        return repo

    def test_search_case_insensitive(self, filled: CsvCatalogRepository) -> None:
        assert len(filled.list_papers(search="attention")) == 1
        assert len(filled.list_papers(search="ALICE")) == 1
        assert len(filled.list_papers(search="不存在的词")) == 0

    def test_status_and_category_and_year(self, filled: CsvCatalogRepository) -> None:
        assert len(filled.list_papers(status="DOWNLOADED")) == 1
        assert len(filled.list_papers(category="Machine Learning")) == 1
        assert len(filled.list_papers(year=2023)) == 1
        assert len(filled.list_papers(year=2000)) == 0

    def test_sorts(self, filled: CsvCatalogRepository) -> None:
        default = filled.list_papers()
        assert default[0].paper_id == "paper_aaaaaaaaaaaa"  # imported_at_desc
        by_year = filled.list_papers(sort="year_asc")
        assert by_year[0].year == "2023"
        by_title = filled.list_papers(sort="title_asc")
        assert by_title[0].title == "Attention Survey"


class TestCorruptionTolerance:
    def test_missing_columns_tolerated(self, repo: CsvCatalogRepository) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        # 手工破坏：删掉几列重写
        with repo.path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        with repo.path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["Paper ID", "标题"])
            writer.writeheader()
            writer.writerows([{"Paper ID": r["Paper ID"], "标题": r["标题"]} for r in rows])
        entries = repo.list_papers()
        assert len(entries) == 1
        assert entries[0].paper_id == "paper_aaaaaaaaaaaa"
        assert entries[0].takeaway == ""

    def test_empty_catalog(self, repo: CsvCatalogRepository) -> None:
        assert repo.list_papers() == []
        assert repo.get_paper("paper_aaaaaaaaaaaa") is None

    def test_export(self, repo: CsvCatalogRepository, tmp_path) -> None:
        repo.upsert_paper(_entry("paper_aaaaaaaaaaaa"))
        out = repo.export(tmp_path / "copy.csv")
        assert out.read_bytes().startswith(b"\xef\xbb\xbf")
