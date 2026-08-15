import type { JobStatus, PaperStatus } from "./types";

/**
 * 分类常量：与 backend config/taxonomy.yaml 的 20 个封闭类别一一对应。
 * 注意：值为英文原名 —— CatalogEntry.primary_category 存的就是该值，
 * 筛选参数必须原样传给后端。
 */
export const CATEGORIES = [
  "Computer Science",
  "Artificial Intelligence",
  "Machine Learning",
  "Natural Language Processing",
  "Computer Vision",
  "Robotics",
  "Data Science",
  "Systems",
  "Security",
  "Human-Computer Interaction",
  "Mathematics",
  "Physics",
  "Chemistry",
  "Biology",
  "Medicine",
  "Materials Science",
  "Engineering",
  "Economics",
  "Social Science",
  "Other",
] as const;

// ---------- 论文状态 ----------

export const PAPER_STATUS_LABELS: Record<string, string> = {
  INGESTING: "导入中",
  DOWNLOADED: "已下载",
  PARSING: "解析中",
  PARSED: "已解析",
  ANALYZING: "分析中",
  READY: "已完成",
  FAILED: "失败",
};

export function paperStatusLabel(status: string): string {
  return PAPER_STATUS_LABELS[status] ?? status ?? "未知";
}

/** 供状态筛选下拉使用的可选项（值与后端 PaperStatus 一致）。 */
export const PAPER_STATUS_OPTIONS: { value: PaperStatus | ""; label: string }[] = [
  { value: "", label: "全部状态" },
  { value: "READY", label: "已完成" },
  { value: "ANALYZING", label: "分析中" },
  { value: "PARSING", label: "解析中" },
  { value: "INGESTING", label: "导入中" },
  { value: "FAILED", label: "失败" },
];

// ---------- 任务状态 ----------

export function isJobFailed(status: JobStatus): boolean {
  return status.startsWith("FAILED") || status === "INTERRUPTED";
}

export function isJobDone(status: JobStatus): boolean {
  return status === "READY";
}

export function isJobActive(status: JobStatus): boolean {
  return !isJobFailed(status) && !isJobDone(status);
}

export const JOB_STATUS_LABELS: Partial<Record<JobStatus, string>> = {
  PENDING: "排队中",
  READY: "已完成",
  INTERRUPTED: "已中断",
  FAILED_RESOLVE: "解析来源失败",
  FAILED_DOWNLOAD: "下载失败",
  FAILED_PARSE: "解析失败",
  FAILED_ANALYSIS: "分析失败",
  FAILED_EXPORT: "导出失败",
};

export function jobStatusLabel(status: JobStatus): string {
  return JOB_STATUS_LABELS[status] ?? "进行中";
}
