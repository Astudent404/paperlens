import type {
  CatalogEntry,
  ErrorDetail,
  ErrorResponse,
  HealthResponse,
  ImportAcceptedResponse,
  JobResponse,
  PaperAnalysis,
  PaperDetailResponse,
  PaperListParams,
  ReanalyzeResponse,
  SystemStatusResponse,
} from "./types";

/** 后端统一错误契约（schemas/api.py ErrorDetail）对应的客户端异常。 */
export class ApiError extends Error {
  readonly code: string;
  readonly retryable: boolean;
  readonly detail: Record<string, unknown> | null;
  readonly httpStatus: number;

  constructor(httpStatus: number, error: ErrorDetail) {
    super(error.message);
    this.name = "ApiError";
    this.code = error.code;
    this.retryable = error.retryable;
    this.detail = error.detail;
    this.httpStatus = httpStatus;
  }
}

/** 网络层失败（后端不可达等，不走错误契约）。 */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super("无法连接到后端服务，请确认 backend 正在运行");
    this.name = "NetworkError";
    this.cause = cause;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  // 代理层 5xx（后端未运行/不可达）拿不到错误契约，给出可操作的提示
  const gatewayDown = res.status >= 500;
  const fallback: ErrorDetail = {
    code: "HTTP_ERROR",
    message: gatewayDown
      ? `无法连接到后端服务，请确认 backend 正在运行（HTTP ${res.status}）`
      : `请求失败（HTTP ${res.status}）`,
    detail: null,
    retryable: gatewayDown,
  };
  try {
    const body = (await res.json()) as Partial<ErrorResponse>;
    if (body.error && typeof body.error.code === "string") {
      return new ApiError(res.status, {
        code: body.error.code,
        message: body.error.message ?? fallback.message,
        detail: body.error.detail ?? null,
        retryable: body.error.retryable ?? false,
      });
    }
  } catch {
    // 非 JSON 错误体（如代理层 502），走 fallback
  }
  return new ApiError(res.status, fallback);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch (cause) {
    throw new NetworkError(cause);
  }
  if (!res.ok) throw await parseError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

async function requestText(path: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`);
  } catch (cause) {
    throw new NetworkError(cause);
  }
  if (!res.ok) throw await parseError(res);
  return res.text();
}

// ---------- 系统 ----------

export const getHealth = () => request<HealthResponse>("/health");

export const getSystemStatus = () =>
  request<SystemStatusResponse>("/system/status");

// ---------- 论文 ----------

export function listPapers(params: PaperListParams = {}): Promise<CatalogEntry[]> {
  const qs = new URLSearchParams();
  if (params.search) qs.set("search", params.search);
  if (params.status) qs.set("status", params.status);
  if (params.category) qs.set("category", params.category);
  if (params.year !== undefined) qs.set("year", String(params.year));
  if (params.sort) qs.set("sort", params.sort);
  const query = qs.toString();
  return request<CatalogEntry[]>(`/papers${query ? `?${query}` : ""}`);
}

export const getPaper = (paperId: string) =>
  request<PaperDetailResponse>(`/papers/${paperId}`);

export const getAnalysis = (paperId: string) =>
  request<PaperAnalysis>(`/papers/${paperId}/analysis`);

export const getAnalysisMarkdown = (paperId: string) =>
  requestText(`/papers/${paperId}/analysis/markdown`);

export const getParsedMarkdown = (paperId: string) =>
  requestText(`/papers/${paperId}/parsed`);

/** 原始 PDF 是 FileResponse，直接用 URL（<iframe>/<a> 均可）。 */
export const paperPdfUrl = (paperId: string) => `/api/papers/${paperId}/pdf`;

export const importUrl = (url: string) =>
  request<ImportAcceptedResponse>("/papers/import/url", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });

export const importFile = (file: File) => {
  const form = new FormData();
  form.append("file", file); // 后端字段名：file（routes/papers.py import_file）
  return request<ImportAcceptedResponse>("/papers/import/file", {
    method: "POST",
    body: form,
  });
};

export const reanalyzePaper = (paperId: string) =>
  request<ReanalyzeResponse>(`/papers/${paperId}/reanalyze`, { method: "POST" });

export const deletePaper = (paperId: string) =>
  request<void>(`/papers/${paperId}`, { method: "DELETE" });

// ---------- 任务 ----------

export const listJobs = () => request<JobResponse[]>("/jobs");

export const getJob = (jobId: string) => request<JobResponse>(`/jobs/${jobId}`);

export const retryJob = (jobId: string) =>
  request<JobResponse>(`/jobs/${jobId}/retry`, { method: "POST" });

// ---------- 导出 ----------

/** CSV 导出是 FileResponse，直接以 URL 触发浏览器下载。 */
export const exportCsvUrl = "/api/export/csv";
