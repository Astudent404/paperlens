"""Catalog column schema: ordered (Chinese header, CatalogEntry field) pairs.

Column order follows the "scan path" (M12): what problem -> how -> how well ->
caveats -> what I can reuse -> classification -> provenance -> human notes.
"""

CATALOG_COLUMNS: list[tuple[str, str]] = [
    ("Paper ID", "paper_id"),
    ("标题", "title"),
    ("一句话结论", "takeaway"),
    ("研究问题", "research_problem"),
    ("核心方法", "core_method"),
    ("方法标签", "method_tags"),
    ("关键贡献", "key_contributions"),
    ("主要实验结果", "main_results"),
    ("局限性", "limitations"),
    ("可复用Idea", "reusable_ideas"),
    ("未来工作", "future_work"),
    ("作者", "authors"),
    ("年份", "year"),
    ("发表Venue", "venue"),
    ("论文类型", "paper_type"),
    ("一级分类", "primary_category"),
    ("二级分类", "secondary_category"),
    ("任务标签", "task_tags"),
    ("应用标签", "application_tags"),
    ("数据集", "datasets"),
    ("指标", "metrics"),
    ("代码地址", "code_url"),
    ("DOI", "doi"),
    ("arXiv ID", "arxiv_id"),
    ("来源URL", "source_url"),
    ("原始PDF", "pdf_path"),
    ("知识文档", "doc_path"),
    ("状态", "status"),
    ("导入时间", "imported_at"),
    ("分析时间", "analyzed_at"),
    ("模型", "model"),
    ("Prompt Version", "prompt_version"),
    ("SHA256", "sha256"),
    ("人工备注", "notes"),
]

HEADERS = [header for header, _ in CATALOG_COLUMNS]
FIELDS = [field for _, field in CATALOG_COLUMNS]
NOTES_HEADER = "人工备注"
