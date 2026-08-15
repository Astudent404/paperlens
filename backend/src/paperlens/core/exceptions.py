"""Unified exception hierarchy. Every error maps to the API error contract."""

from typing import Any


class PaperLensError(Exception):
    """Base error carrying the API error contract fields.

    Attributes:
        code: Stable machine-readable error code (e.g. "PAPER_NOT_FOUND").
        message: Human-readable, user-facing message (Simplified Chinese).
        detail: Optional structured extra context for debugging.
        retryable: Whether the operation may succeed if retried.
        http_status: HTTP status code used by the global error handler.
    """

    code: str = "INTERNAL_ERROR"
    message: str = "内部错误"
    retryable: bool = False
    http_status: int = 500

    def __init__(
        self,
        message: str | None = None,
        *,
        detail: dict[str, Any] | None = None,
        retryable: bool | None = None,
        code: str | None = None,
        http_status: int | None = None,
    ) -> None:
        if message is not None:
            self.message = message
        if retryable is not None:
            self.retryable = retryable
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        self.detail = detail
        super().__init__(self.message)


class ConfigError(PaperLensError):
    code = "CONFIG_ERROR"
    message = "配置错误"
    retryable = False
    http_status = 500


class NotFoundError(PaperLensError):
    code = "NOT_FOUND"
    message = "资源不存在"
    retryable = False
    http_status = 404


class PathSecurityError(PaperLensError):
    code = "PATH_SECURITY_ERROR"
    message = "非法路径：访问被拒绝"
    retryable = False
    http_status = 400


class ValidationError(PaperLensError):
    code = "VALIDATION_ERROR"
    message = "输入校验失败"
    retryable = False
    http_status = 422


class SourceResolveError(PaperLensError):
    code = "SOURCE_RESOLVE_ERROR"
    message = "无法解析论文来源"
    retryable = True
    http_status = 502


class DownloadError(PaperLensError):
    code = "DOWNLOAD_ERROR"
    message = "PDF 下载失败"
    retryable = True
    http_status = 502


class ParseError(PaperLensError):
    code = "PARSE_ERROR"
    message = "PDF 解析失败"
    retryable = True
    http_status = 500


class LLMError(PaperLensError):
    code = "LLM_ERROR"
    message = "大模型调用失败"
    retryable = True
    http_status = 502


class LLMAuthError(LLMError):
    code = "LLM_AUTH_FAILED"
    message = "DeepSeek API Key 未配置或无效，请检查 .env 中的 DEEPSEEK_API_KEY"
    retryable = False
    http_status = 500


class LLMRateLimitError(LLMError):
    code = "LLM_RATE_LIMIT"
    message = "大模型限流，稍后自动重试"
    retryable = True


class LLMTimeoutError(LLMError):
    code = "LLM_TIMEOUT"
    message = "大模型调用超时"
    retryable = True


class LLMUnavailableError(LLMError):
    code = "LLM_UNAVAILABLE"
    message = "大模型服务暂时不可用"
    retryable = True


class LLMEmptyError(LLMError):
    code = "LLM_EMPTY_RESPONSE"
    message = "大模型返回了空内容"
    retryable = True


class LLMJsonError(LLMError):
    """Model output was not parseable JSON; raw_text kept for repair prompts."""

    code = "LLM_INVALID_JSON"
    message = "大模型返回的内容不是有效 JSON"
    retryable = True

    def __init__(self, message: str | None = None, *, raw_text: str = "", **kwargs: Any) -> None:
        super().__init__(message, detail={"raw_text": raw_text[:2000]}, **kwargs)
        self.raw_text = raw_text[:2000]


class ExportError(PaperLensError):
    code = "EXPORT_ERROR"
    message = "导出失败"
    retryable = True
    http_status = 500


class AnalysisError(PaperLensError):
    code = "ANALYSIS_ERROR"
    message = "论文分析失败"
    retryable = True
    http_status = 500


class CatalogError(PaperLensError):
    code = "CATALOG_ERROR"
    message = "目录读写失败"
    retryable = True
    http_status = 500


class ConflictError(PaperLensError):
    code = "CONFLICT"
    message = "操作与当前状态冲突"
    retryable = False
    http_status = 409


class JobError(PaperLensError):
    code = "JOB_ERROR"
    message = "任务执行失败"
    retryable = False
    http_status = 500
