"""Per-stage section hint presets for the HybridRetriever (bilingual).

Keys match the analysis stage names used by the Phase 6 orchestrator.
"""

SECTION_HINTS: dict[str, list[str]] = {
    "metadata": [
        "Title", "Abstract", "Authors", "Affiliation",
        "摘要", "作者", "标题",
    ],
    "problem": [
        "Introduction", "Background", "Motivation", "Related Work", "Preliminaries",
        "引言", "背景", "相关工作", "动机",
    ],
    "method": [
        "Method", "Methods", "Approach", "Architecture", "Model", "Framework",
        "Algorithm", "Design", "Implementation",
        "方法", "模型", "架构", "算法", "设计", "实现",
    ],
    "experiments": [
        "Experiments", "Experiment", "Evaluation", "Results", "Ablation",
        "Dataset", "Datasets", "Benchmark", "Benchmarks", "Setup",
        "实验", "评估", "结果", "消融", "数据集", "评测",
    ],
    "limitations": [
        "Limitations", "Discussion", "Future Work", "Conclusion", "Threats",
        "局限", "讨论", "未来工作", "结论",
    ],
}
