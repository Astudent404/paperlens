/**
 * PaperLens API 类型定义。
 * 逐字段对齐 backend/src/paperlens/{schemas,domain/models}，不要凭记忆改动。
 * Pydantic datetime 序列化为 ISO 字符串，这里统一用 string。
 */

// ---------- 枚举（domain/enums.py） ----------

export type JobStatus =
  | "PENDING"
  | "RESOLVING"
  | "DOWNLOADING"
  | "DOWNLOADED"
  | "PARSING"
  | "PARSED"
  | "NORMALIZING"
  | "ANALYZING_METADATA"
  | "ANALYZING_PROBLEM"
  | "ANALYZING_METHOD"
  | "ANALYZING_EXPERIMENTS"
  | "ANALYZING_LIMITATIONS"
  | "ANALYZING_CLASSIFICATION"
  | "SYNTHESIZING"
  | "RENDERING"
  | "EXPORTING"
  | "READY"
  | "FAILED_RESOLVE"
  | "FAILED_DOWNLOAD"
  | "FAILED_PARSE"
  | "FAILED_ANALYSIS"
  | "FAILED_EXPORT"
  | "INTERRUPTED";

export type PaperStatus =
  | "INGESTING"
  | "DOWNLOADED"
  | "PARSING"
  | "PARSED"
  | "ANALYZING"
  | "READY"
  | "FAILED";

export type SourceType = "LOCAL_FILE" | "DIRECT_PDF" | "ARXIV";

// ---------- 系统（schemas/api.py） ----------

export interface ErrorDetail {
  code: string;
  message: string;
  detail: Record<string, unknown> | null;
  retryable: boolean;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

export interface HealthResponse {
  status: string;
}

export interface SystemStatusResponse {
  backend: boolean;
  workspace: boolean;
  mineru: boolean;
  deepseek_configured: boolean;
}

// ---------- 目录条目（domain/models/catalog.py） ----------

export interface CatalogEntry {
  paper_id: string;
  title: string;
  takeaway: string;
  research_problem: string;
  core_method: string;
  method_tags: string;
  key_contributions: string;
  main_results: string;
  limitations: string;
  reusable_ideas: string;
  future_work: string;
  authors: string;
  year: string;
  venue: string;
  paper_type: string;
  primary_category: string;
  secondary_category: string;
  task_tags: string;
  application_tags: string;
  datasets: string;
  metrics: string;
  code_url: string;
  doi: string;
  arxiv_id: string;
  source_url: string;
  pdf_path: string;
  doc_path: string;
  status: string;
  imported_at: string;
  analyzed_at: string;
  model: string;
  prompt_version: string;
  sha256: string;
  notes: string;
}

// services/catalog/csv_catalog.py 支持的排序值
export type PaperSort = "imported_at_desc" | "year_desc" | "year_asc" | "title_asc";

export interface PaperListParams {
  search?: string;
  status?: string;
  category?: string;
  year?: number;
  sort?: PaperSort;
}

// ---------- Manifest（domain/models/paper.py） ----------

export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface PaperManifest {
  paper_id: string;
  source_type: SourceType;
  source_url: string | null;
  canonical_url: string | null;
  arxiv_id: string | null;
  original_filename: string | null;
  file_sha256: string | null;
  status: PaperStatus;
  created_at: string;
  updated_at: string;
  parser: string | null;
  parser_version: string | null;
  model: string | null;
  prompt_version: string | null;
  analysis_started_at: string | null;
  analysis_finished_at: string | null;
  token_usage: TokenUsage | null;
}

// ---------- 论文端点 DTO（schemas/paper.py） ----------

export interface ImportUrlRequest {
  url: string;
}

export interface ImportAcceptedResponse {
  job_id: string;
  paper_id: string | null;
  duplicate: boolean;
}

export interface PaperDetailResponse {
  entry: CatalogEntry | null;
  manifest: PaperManifest;
}

export interface ReanalyzeResponse {
  job_id: string;
  paper_id: string;
}

// ---------- 任务（schemas/job.py + domain/models/job.py） ----------

export interface JobResponse {
  job_id: string;
  paper_id: string | null;
  status: JobStatus;
  progress: number;
  current_step: string;
  created_at: string;
  updated_at: string;
  error: string | null;
  retryable: boolean;
  duplicate: boolean;
}

// ---------- 分析结果（domain/models/analysis.py） ----------

export interface EvidenceRef {
  chunk_id: string;
  section_heading: string | null;
  excerpt: string | null;
}

export interface Claim {
  statement: string;
  evidence: EvidenceRef[];
}

export interface PaperMetadata {
  title: string;
  authors: string[];
  abstract: string | null;
  publication_type: string | null;
  venue: string | null;
  publication_date: string | null;
  year: number | null;
  doi: string | null;
  arxiv_id: string | null;
  language: string | null;
  keywords: string[];
}

export interface ResearchProblemAnalysis {
  background: string;
  research_problem: string;
  motivation: string;
  existing_method_limitations: Claim[];
  research_questions: string[];
  one_sentence_problem: string;
}

export interface MethodComponent {
  name: string;
  purpose: string;
  mechanism: string;
  evidence: EvidenceRef[];
}

export interface MethodAnalysis {
  core_idea: string;
  method_overview: string;
  architecture_or_pipeline: string[];
  key_components: MethodComponent[];
  algorithm_steps: string[];
  training_or_optimization: string | null;
  inference_or_usage: string | null;
  assumptions: string[];
  important_formulas: string[];
}

export interface DatasetInfo {
  name: string;
  purpose: string | null;
}

export interface ResultClaim {
  claim: string;
  metric: string | null;
  value: string | null;
  comparison: string | null;
  evidence: EvidenceRef[];
}

export interface ExperimentAnalysis {
  datasets: DatasetInfo[];
  baselines: string[];
  metrics: string[];
  experimental_setup: string;
  main_results: ResultClaim[];
  ablations: ResultClaim[];
  robustness_or_generalization: ResultClaim[];
  efficiency: ResultClaim[];
}

export interface LimitationAnalysis {
  author_stated_limitations: Claim[];
  analyst_inferred_limitations: Claim[];
  future_work: Claim[];
  threats_to_validity: string[];
}

export interface ReproducibilityInfo {
  code_available: boolean | null;
  code_url: string | null;
  data_available: boolean | null;
  data_url: string | null;
  model_or_checkpoint_url: string | null;
  implementation_notes: string[];
}

export interface Classification {
  primary_category: string;
  secondary_category: string | null;
  paper_type: string;
  task_tags: string[];
  method_tags: string[];
  application_tags: string[];
  keywords: string[];
  confidence: number;
}

export interface PaperAnalysis {
  metadata: PaperMetadata;
  one_sentence_takeaway: string;
  executive_summary: string;
  research_problem: ResearchProblemAnalysis;
  method: MethodAnalysis;
  experiments: ExperimentAnalysis;
  contributions: Claim[];
  limitations: LimitationAnalysis;
  reproducibility: ReproducibilityInfo;
  classification: Classification;
  important_figures_or_tables: string[];
  reusable_ideas: string[];
  reading_notes: string[];
  prompt_version: string;
  model: string;
}
