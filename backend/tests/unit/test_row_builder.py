"""row_builder: flatten rules, truncation, newline cleaning, unanalyzed rows."""

from test_renderer import full_analysis

from paperlens.domain.enums import PaperStatus, SourceType
from paperlens.domain.models import PaperManifest
from paperlens.services.catalog.row_builder import build_entry


def _manifest() -> PaperManifest:
    return PaperManifest(
        paper_id="paper_0123456789ab",
        source_type=SourceType.ARXIV,
        source_url="https://arxiv.org/abs/2401.00001",
        file_sha256="abc123",
        status=PaperStatus.READY,
        model="fake-model",
        prompt_version="paper_analysis_v1",
    )


class TestFullFlatten:
    def test_core_fields(self) -> None:
        entry = build_entry(_manifest(), full_analysis())
        assert entry.paper_id == "paper_0123456789ab"
        assert entry.title == "测试论文标题"
        assert entry.takeaway == "一句话结论"
        assert entry.research_problem == "一句话问题"
        assert entry.authors == "Alice; Bob"
        assert entry.year == "2024"
        assert entry.venue == "ACL"
        assert entry.primary_category == "Machine Learning"
        assert entry.datasets == "MS MARCO"
        assert entry.metrics == "nDCG@10"
        assert entry.code_url == "https://github.com/a/b"
        assert entry.pdf_path == "papers/paper_0123456789ab/original.pdf"
        assert entry.doc_path == "papers/paper_0123456789ab/analysis/analysis.md"
        assert entry.status == "READY"
        assert entry.sha256 == "abc123"

    def test_result_cell_format(self) -> None:
        entry = build_entry(_manifest(), full_analysis())
        assert entry.main_results == "超过基线（nDCG@10=0.45; vs BM25）"

    def test_limitations_mix_with_ai_label(self) -> None:
        entry = build_entry(_manifest(), full_analysis())
        assert "仅英文数据集" in entry.limitations
        assert "可能存在评测泄漏（AI 推断）" in entry.limitations

    def test_truncation_and_top_n(self) -> None:
        analysis = full_analysis()
        long_ideas = ["x" * 200 + str(i) for i in range(5)]
        analysis.reusable_ideas = long_ideas
        entry = build_entry(_manifest(), analysis)
        cells = entry.reusable_ideas.split("; ")
        assert len(cells) == 3  # 前 3 条
        assert all(len(cell) <= 120 for cell in cells)
        assert cells[0].endswith("…")


class TestNewlineCleaning:
    def test_newlines_become_spaces(self) -> None:
        analysis = full_analysis()
        analysis.one_sentence_takeaway = "第一行\n第二行\r\n第三行"
        analysis.metadata.title = "标题\n换行"
        entry = build_entry(_manifest(), analysis)
        assert "\n" not in entry.takeaway and "\r" not in entry.takeaway
        assert entry.takeaway == "第一行 第二行 第三行"
        assert "\n" not in entry.title


class TestUnanalyzedRow:
    def test_empty_analysis_columns(self) -> None:
        manifest = _manifest()
        manifest.status = PaperStatus.DOWNLOADED
        manifest.analysis_finished_at = None
        entry = build_entry(manifest, None)
        assert entry.title == ""
        assert entry.takeaway == ""
        assert entry.status == "DOWNLOADED"
        assert entry.doc_path == ""
        assert entry.pdf_path == "papers/paper_0123456789ab/original.pdf"
        assert entry.imported_at
        assert entry.analyzed_at == ""
