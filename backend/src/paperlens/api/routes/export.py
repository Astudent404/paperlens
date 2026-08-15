"""Catalog export endpoint."""

from fastapi import APIRouter
from fastapi.responses import FileResponse

from paperlens.api.dependencies import CatalogDep

router = APIRouter(tags=["export"])


@router.get("/export/csv")
async def export_csv(catalog: CatalogDep) -> FileResponse:
    path = catalog.path
    if not path.exists():
        catalog.export(path)  # 生成空表（仅表头）
    return FileResponse(
        path,
        media_type="text/csv; charset=utf-8",
        filename="library.csv",
    )
