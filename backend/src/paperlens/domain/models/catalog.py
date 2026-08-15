"""CatalogEntry: one row of the library catalog (internal English field names).

The CSV presentation mapping (Chinese headers) lives in services/catalog/base.py.
"""

from pydantic import BaseModel


class CatalogEntry(BaseModel):
    paper_id: str
    title: str = ""
    takeaway: str = ""
    research_problem: str = ""
    core_method: str = ""
    method_tags: str = ""
    key_contributions: str = ""
    main_results: str = ""
    limitations: str = ""
    reusable_ideas: str = ""
    future_work: str = ""
    authors: str = ""
    year: str = ""
    venue: str = ""
    paper_type: str = ""
    primary_category: str = ""
    secondary_category: str = ""
    task_tags: str = ""
    application_tags: str = ""
    datasets: str = ""
    metrics: str = ""
    code_url: str = ""
    doi: str = ""
    arxiv_id: str = ""
    source_url: str = ""
    pdf_path: str = ""
    doc_path: str = ""
    status: str = ""
    imported_at: str = ""
    analyzed_at: str = ""
    model: str = ""
    prompt_version: str = ""
    sha256: str = ""
    notes: str = ""  # 人工备注：唯一允许人工编辑的列（M8）
