"""SHA256-based duplicate detection across all ingested papers."""

import json

from paperlens.core.constants import MANIFEST_FILENAME
from paperlens.core.logging import get_logger
from paperlens.services.workspace import WorkspaceManager

logger = get_logger(__name__)


class DuplicateDetector:
    """Builds a sha256 -> paper_id index by scanning papers/*/manifest.json.

    Rebuilt on every call: V1 scale makes this trivially cheap and always correct.
    """

    def __init__(self, workspace: WorkspaceManager) -> None:
        self._papers_dir = workspace.papers_dir

    def build_index(self) -> dict[str, str]:
        index: dict[str, str] = {}
        if not self._papers_dir.is_dir():
            return index
        for manifest_path in sorted(self._papers_dir.glob(f"*/{MANIFEST_FILENAME}")):
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                sha256 = data["file_sha256"]
                paper_id = data["paper_id"]
            except (OSError, ValueError, KeyError) as exc:
                logger.warning("skipping corrupt manifest %s: %s", manifest_path, exc)
                continue
            if sha256:
                index[str(sha256)] = str(paper_id)
        return index

    def find(self, sha256: str) -> str | None:
        """Return the existing paper_id for this file hash, or None."""
        return self.build_index().get(sha256)
