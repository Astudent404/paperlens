"""AnalysisRenderer: full structure, evidence index, empty sections, AI labels."""

from paperlens.domain.models.analysis import (
    Claim,
    Classification,
    DatasetInfo,
    EvidenceRef,
    ExperimentAnalysis,
    LimitationAnalysis,
    MethodAnalysis,
    MethodComponent,
    PaperAnalysis,
    PaperMetadata,
    ReproducibilityInfo,
    ResearchProblemAnalysis,
    ResultClaim,
)
from paperlens.services.analysis.renderer import AnalysisRenderer


def full_analysis() -> PaperAnalysis:
    ev = [EvidenceRef(chunk_id="chk_0001", section_heading="Method / Retrieval Module")]
    ev2 = [EvidenceRef(chunk_id="chk_0002", section_heading="Experiments")]
    return PaperAnalysis(
        metadata=PaperMetadata(
            title="测试论文标题",
            authors=["Alice", "Bob"],
            year=2024,
            venue="ACL",
            arxiv_id="2401.00001",
            keywords=["retrieval"],
        ),
        one_sentence_takeaway="一句话结论",
        executive_summary="执行摘要内容",
        research_problem=ResearchProblemAnalysis(
            background="背景内容",
            research_problem="核心问题",
            motivation="作者动机",
            one_sentence_problem="一句话问题",
            existing_method_limitations=[Claim(statement="旧方法慢", evidence=ev)],
        ),
        method=MethodAnalysis(
            core_idea="核心思想",
            method_overview="整体架构描述",
            key_components=[
                MethodComponent(name="检索模块", purpose="找证据", mechanism="BM25", evidence=ev)
            ],
            algorithm_steps=["第一步", "第二步"],
            important_formulas=["softmax(QK^T)V"],
        ),
        experiments=ExperimentAnalysis(
            datasets=[DatasetInfo(name="MS MARCO", purpose="检索评测")],
            baselines=["BM25"],
            metrics=["nDCG@10"],
            experimental_setup="实验设置",
            main_results=[
                ResultClaim(
                    claim="超过基线",
                    metric="nDCG@10",
                    value="0.45",
                    comparison="BM25",
                    evidence=ev2,
                )
            ],
            ablations=[ResultClaim(claim="去掉模块掉点", evidence=ev2)],
        ),
        contributions=[Claim(statement="提出新框架", evidence=ev)],
        limitations=LimitationAnalysis(
            author_stated_limitations=[Claim(statement="仅英文数据集", evidence=ev2)],
            analyst_inferred_limitations=[Claim(statement="可能存在评测泄漏", evidence=ev)],
            future_work=[Claim(statement="扩展到多语言")],
        ),
        reproducibility=ReproducibilityInfo(
            code_available=True, code_url="https://github.com/a/b"
        ),
        classification=Classification(
            primary_category="Machine Learning", paper_type="empirical", confidence=0.9
        ),
        reusable_ideas=["可复用思路"],
        important_figures_or_tables=["Figure 1"],
        prompt_version="paper_analysis_v1",
        model="fake-model",
    )


def minimal_analysis() -> PaperAnalysis:
    return PaperAnalysis(
        metadata=PaperMetadata(title="只有标题"),
        one_sentence_takeaway="",
        executive_summary="",
        research_problem=ResearchProblemAnalysis(
            background="", research_problem="", motivation="", one_sentence_problem=""
        ),
        method=MethodAnalysis(core_idea="", method_overview=""),
        experiments=ExperimentAnalysis(experimental_setup=""),
        limitations=LimitationAnalysis(),
        reproducibility=ReproducibilityInfo(),
        classification=Classification(
            primary_category="Other", paper_type="unknown", confidence=0.0
        ),
        prompt_version="paper_analysis_v1",
        model="fake-model",
    )


class TestFullRender:
    def test_all_18_sections_present(self) -> None:
        md = AnalysisRenderer().render(full_analysis())
        for heading in (
            "# 测试论文标题",
            "> 一句话结论",
            "## 1. 基本信息", "## 2. 执行摘要", "## 3. 研究背景",
            "## 4. 论文试图解决什么问题", "## 5. 核心 Idea", "## 6. 方法详解",
            "## 7. 实验设计", "## 8. 核心实验结果", "## 9. Ablation Study",
            "## 10. 鲁棒性 / 泛化", "## 11. 效率", "## 12. 论文的主要贡献",
            "## 13. Limitations", "## 14. Future Work", "## 15. 可复现性",
            "## 16. 可以复用的研究 Idea", "## 17. 重要图表", "## 18. Evidence Index",
        ):
            assert heading in md, heading

    def test_evidence_lines_and_index(self) -> None:
        md = AnalysisRenderer().render(full_analysis())
        assert "> Evidence: chk_0001" in md
        assert "> Evidence: chk_0002" in md
        index_section = md.split("## 18. Evidence Index")[1]
        assert "`chk_0001` — Method / Retrieval Module" in index_section
        assert "`chk_0002` — Experiments" in index_section
        # 去重：每个 id 只出现一次
        assert index_section.count("`chk_0001`") == 1

    def test_result_claim_formatting(self) -> None:
        md = AnalysisRenderer().render(full_analysis())
        assert "超过基线（nDCG@10=0.45；对比 BM25）" in md

    def test_ai_inference_labeled(self) -> None:
        md = AnalysisRenderer().render(full_analysis())
        assert "可能存在评测泄漏（AI 推断）" in md
        assert "并非作者陈述" in md

    def test_optional_subsections_hidden_when_empty(self) -> None:
        md = AnalysisRenderer().render(full_analysis())
        assert "6.4 训练 / 优化" not in md  # training_or_optimization 为 None
        assert "6.5 推理 / 使用" not in md


class TestEmptyRender:
    def test_placeholder_and_no_dangling_headings(self) -> None:
        md = AnalysisRenderer().render(minimal_analysis())
        assert "论文未明确提供相关信息。" in md
        assert "# 只有标题" in md
        # 空 section 保留标题并带占位文本（无连续两个 heading 的空 section）
        assert "## 12. 论文的主要贡献" in md
        contributions_section = md.split("## 12. 论文的主要贡献")[1]
        assert contributions_section.lstrip().startswith("论文未明确提供相关信息。")

    def test_no_evidence_index_entries(self) -> None:
        md = AnalysisRenderer().render(minimal_analysis())
        index_section = md.split("## 18. Evidence Index")[1]
        assert "chk_" not in index_section


class TestRenderToFile:
    def test_atomic_write(self, tmp_path) -> None:
        from pathlib import Path

        path = AnalysisRenderer().render_to_file(full_analysis(), Path(tmp_path))
        assert path.is_file()
        assert path.name == "analysis.md"
        assert not list(path.parent.glob("*.tmp"))
