"""FastAPI dependency providers. Settings come from the cached core accessor."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends

from paperlens.core.config import Settings, get_settings
from paperlens.providers.llm.deepseek import DeepSeekProvider
from paperlens.providers.source.arxiv import ArxivResolver
from paperlens.providers.source.direct_pdf import DirectPdfResolver
from paperlens.services.analysis.taxonomy import Taxonomy, load_taxonomy
from paperlens.services.catalog.csv_catalog import CsvCatalogRepository
from paperlens.services.ingestion.downloader import Downloader
from paperlens.services.ingestion.duplicate_detector import DuplicateDetector
from paperlens.services.ingestion.service import IngestionService
from paperlens.services.ingestion.source_resolver import SourceResolverChain
from paperlens.services.jobs.persistence import JobStore
from paperlens.services.jobs.runner import LocalJobRunner
from paperlens.services.parsing.mineru import MinerUParser
from paperlens.services.parsing.service import ParsingService
from paperlens.services.pipeline import PipelineDeps
from paperlens.services.workspace import WorkspaceManager


def get_workspace(settings: Annotated[Settings, Depends(get_settings)]) -> WorkspaceManager:
    """Build a WorkspaceManager for the configured workspace."""
    return WorkspaceManager(settings)


SettingsDep = Annotated[Settings, Depends(get_settings)]
WorkspaceDep = Annotated[WorkspaceManager, Depends(get_workspace)]


def get_job_store(workspace: WorkspaceDep) -> JobStore:
    return JobStore(workspace.jobs_dir)


def get_ingestion_service(settings: SettingsDep, workspace: WorkspaceDep) -> IngestionService:
    chain = SourceResolverChain([ArxivResolver(), DirectPdfResolver()])
    return IngestionService(
        settings=settings,
        workspace=workspace,
        resolvers=chain,
        downloader=Downloader(settings, workspace),
        detector=DuplicateDetector(workspace),
    )


JobStoreDep = Annotated[JobStore, Depends(get_job_store)]
IngestionDep = Annotated[IngestionService, Depends(get_ingestion_service)]


def get_parsing_service(settings: SettingsDep, workspace: WorkspaceDep) -> ParsingService:
    return ParsingService(settings, workspace, MinerUParser(settings))


ParsingDep = Annotated[ParsingService, Depends(get_parsing_service)]


def get_llm_provider(settings: SettingsDep) -> DeepSeekProvider:
    """Real DeepSeek provider; tests override this dependency with FakeLLMProvider."""
    return DeepSeekProvider(settings)


LLMProviderDep = Annotated[DeepSeekProvider, Depends(get_llm_provider)]


def get_llm_factory(settings: SettingsDep) -> Callable[[], DeepSeekProvider]:
    """Deferred provider construction so import works without an API key;
    the pipeline surfaces LLMAuthError as FAILED_ANALYSIS instead."""
    return lambda: DeepSeekProvider(settings)


def get_taxonomy() -> Taxonomy:
    return load_taxonomy()


def get_catalog(workspace: WorkspaceDep) -> CsvCatalogRepository:
    return CsvCatalogRepository(workspace)


CatalogDep = Annotated[CsvCatalogRepository, Depends(get_catalog)]


def get_pipeline_deps(
    settings: SettingsDep,
    workspace: WorkspaceDep,
    ingestion: IngestionDep,
    parsing: ParsingDep,
    store: JobStoreDep,
    catalog: CatalogDep,
    llm_factory: Annotated[Callable[[], DeepSeekProvider], Depends(get_llm_factory)],
    taxonomy: Annotated[Taxonomy, Depends(get_taxonomy)],
) -> PipelineDeps:
    return PipelineDeps(
        settings=settings,
        workspace=workspace,
        ingestion=ingestion,
        parsing=parsing,
        store=store,
        llm_factory=llm_factory,
        taxonomy=taxonomy,
        catalog=catalog,
    )


PipelineDepsDep = Annotated[PipelineDeps, Depends(get_pipeline_deps)]


def get_job_runner(settings: SettingsDep, store: JobStoreDep) -> LocalJobRunner:
    return LocalJobRunner(settings, store)


JobRunnerDep = Annotated[LocalJobRunner, Depends(get_job_runner)]
