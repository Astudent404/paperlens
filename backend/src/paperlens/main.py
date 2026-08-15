"""FastAPI application factory: wiring, CORS, routes, error contract."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from paperlens.api.errors import register_error_handlers
from paperlens.api.routes import export, health, jobs, papers, system
from paperlens.core.config import get_settings
from paperlens.core.logging import configure_logging, get_logger
from paperlens.services.jobs.persistence import JobStore
from paperlens.services.jobs.recovery import recover_interrupted_jobs
from paperlens.services.workspace import WorkspaceManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup: logging, workspace skeleton, crash recovery for jobs."""
    configure_logging()
    # Honor dependency overrides so tests get their isolated workspace here too.
    settings_factory = app.dependency_overrides.get(get_settings, get_settings)
    settings = settings_factory()
    workspace = WorkspaceManager(settings)
    workspace.initialize()
    recovered = recover_interrupted_jobs(JobStore(workspace.jobs_dir))
    if recovered:
        get_logger(__name__).info("startup recovery: %d job(s) marked INTERRUPTED", recovered)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="PaperLens", version="0.1.0", lifespan=lifespan)

    # Strict CORS: only the configured frontend origin, never "*".
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_ORIGIN],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(system.router, prefix="/api")
    app.include_router(papers.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(export.router, prefix="/api")

    register_error_handlers(app)
    return app


app = create_app()
