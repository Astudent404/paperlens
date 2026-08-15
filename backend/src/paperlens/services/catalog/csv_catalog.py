"""CsvCatalogRepository: library.csv as the catalog (M11).

UTF-8 with BOM (so Excel/Numbers open Chinese correctly), stdlib csv, atomic
writes (tmp + os.replace), threading lock around mutations. The 人工备注
column survives upserts (M8/M10). Corrupt rows and stale headers are tolerated:
unknown columns are dropped, missing ones default to "".
"""

import csv
import os
import shutil
import threading
import uuid
from pathlib import Path

from paperlens.core.constants import LIBRARY_CSV_FILENAME
from paperlens.core.exceptions import CatalogError
from paperlens.core.logging import get_logger
from paperlens.domain.models import CatalogEntry
from paperlens.services.catalog.base import CATALOG_COLUMNS, FIELDS, HEADERS
from paperlens.services.workspace import WorkspaceManager

logger = get_logger(__name__)

_SEARCH_FIELDS = ("title", "authors", "method_tags", "task_tags", "application_tags")
_SORTS = ("imported_at_desc", "year_desc", "year_asc", "title_asc")


class CsvCatalogRepository:
    def __init__(self, workspace: WorkspaceManager) -> None:
        self._path = workspace.root / LIBRARY_CSV_FILENAME
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def list_papers(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        category: str | None = None,
        year: int | None = None,
        sort: str = "imported_at_desc",
    ) -> list[CatalogEntry]:
        entries = self._read_all()
        if search:
            needle = search.casefold()
            entries = [
                entry
                for entry in entries
                if any(needle in getattr(entry, field).casefold() for field in _SEARCH_FIELDS)
            ]
        if status:
            entries = [entry for entry in entries if entry.status == status]
        if category:
            entries = [
                entry
                for entry in entries
                if entry.primary_category == category or entry.secondary_category == category
            ]
        if year is not None:
            entries = [entry for entry in entries if entry.year == str(year)]
        return self._sort(entries, sort)

    def get_paper(self, paper_id: str) -> CatalogEntry | None:
        for entry in self._read_all():
            if entry.paper_id == paper_id:
                return entry
        return None

    def upsert_paper(self, entry: CatalogEntry) -> None:
        with self._lock:
            entries = self._read_all()
            for index, existing in enumerate(entries):
                if existing.paper_id == entry.paper_id:
                    entry.notes = existing.notes  # 人工备注保留（M8/M10）
                    entries[index] = entry
                    break
            else:
                entries.append(entry)
            self._write_all(entries)

    def remove_paper(self, paper_id: str) -> None:
        with self._lock:
            entries = [entry for entry in self._read_all() if entry.paper_id != paper_id]
            self._write_all(entries)

    def replace_all(self, entries: list[CatalogEntry]) -> None:
        """全量替换目录（scripts/rebuild_catalog.py 用）。

        与 upsert 不同，这会丢弃不在 entries 中的行；调用方负责把旧行的
        人工备注填进 entries（rebuild 脚本已处理）。
        """
        with self._lock:
            self._write_all(entries)

    def export(self, destination: Path) -> Path:
        if not self._path.exists():
            self._write_all([])
        if destination.resolve() != self._path.resolve():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self._path, destination)
        return destination

    def _read_all(self) -> list[CatalogEntry]:
        if not self._path.exists():
            return []
        try:
            with self._path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                headers = reader.fieldnames or []
                if headers and set(headers) != set(HEADERS):
                    logger.warning(
                        "library.csv header mismatch; known columns are mapped, extras dropped"
                    )
                entries: list[CatalogEntry] = []
                for row in reader:
                    if row is None:
                        continue
                    try:
                        data = {
                            field: (row.get(header) or "")
                            for header, field in CATALOG_COLUMNS
                        }
                        if not data["paper_id"]:
                            continue
                        entries.append(CatalogEntry(**data))
                    except (ValueError, TypeError) as exc:
                        logger.warning("skipping corrupt catalog row: %s", exc)
                return entries
        except OSError as exc:
            raise CatalogError(
                "无法读取 library.csv", code="CATALOG_READ_FAILED", retryable=True
            ) from exc

    def _write_all(self, entries: list[CatalogEntry]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            with tmp_path.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(HEADERS)
                for entry in entries:
                    writer.writerow([getattr(entry, field) for field in FIELDS])
            os.replace(tmp_path, self._path)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise CatalogError(
                "目录文件写入失败，请关闭 library.csv 后重试",
                code="CATALOG_WRITE_FAILED",
                retryable=True,
            ) from exc

    @staticmethod
    def _sort(entries: list[CatalogEntry], sort: str) -> list[CatalogEntry]:
        if sort == "title_asc":
            return sorted(entries, key=lambda entry: entry.title.casefold())
        if sort == "year_desc":
            return sorted(entries, key=lambda entry: entry.year or "0000", reverse=True)
        if sort == "year_asc":
            return sorted(entries, key=lambda entry: entry.year or "9999")
        # imported_at_desc（默认）：ISO 时间戳字典序即时间序
        return sorted(entries, key=lambda entry: entry.imported_at, reverse=True)
