"""Global exception handlers enforcing the unified error contract."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from paperlens.core.exceptions import PaperLensError
from paperlens.core.logging import get_logger
from paperlens.schemas.api import ErrorDetail, ErrorResponse

logger = get_logger(__name__)


def register_error_handlers(app: FastAPI) -> None:
    """Attach handlers: PaperLensError -> contract JSON; unknown -> generic 500."""

    @app.exception_handler(PaperLensError)
    async def paperlens_error_handler(request: Request, exc: PaperLensError) -> JSONResponse:
        logger.warning(
            "request failed: %s %s -> %s", request.method, request.url.path, exc.code
        )
        body = ErrorResponse(
            error=ErrorDetail(
                code=exc.code,
                message=exc.message,
                detail=exc.detail,
                retryable=exc.retryable,
            )
        )
        return JSONResponse(status_code=exc.http_status, content=body.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        # Log server-side only; never leak traceback details to the client.
        logger.exception("unhandled error: %s %s", request.method, request.url.path)
        body = ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="服务器内部错误，请稍后重试",
                detail=None,
                retryable=True,
            )
        )
        return JSONResponse(status_code=500, content=body.model_dump())
