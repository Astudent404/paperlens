"""Workspace layout management and path-safety enforcement (architecture doc §98)."""

import re
import uuid
from pathlib import Path

from paperlens.core.config import Settings
from paperlens.core.constants import (
    JOBS_DIRNAME,
    PAPER_ID_PATTERN,
    PAPERS_DIRNAME,
    TMP_DIRNAME,
)
from paperlens.core.exceptions import PathSecurityError

_PAPER_ID_RE = re.compile(PAPER_ID_PATTERN)


class WorkspaceManager:
    """Owns the on-disk workspace layout and all path safety checks."""

    def __init__(self, settings: Settings) -> None:
        self._root = settings.WORKSPACE_DIR

    @property
    def root(self) -> Path:
        return self._root

    @property
    def papers_dir(self) -> Path:
        return self._root / PAPERS_DIRNAME

    @property
    def jobs_dir(self) -> Path:
        return self._root / JOBS_DIRNAME

    @property
    def tmp_dir(self) -> Path:
        return self._root / TMP_DIRNAME

    def initialize(self) -> None:
        """Create the workspace directory skeleton if missing."""
        self._root.mkdir(parents=True, exist_ok=True)
        self.papers_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    def is_writable(self) -> bool:
        """Probe writability by creating and removing a temp file."""
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            probe = self._root / ".paperlens_write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError:
            return False
        return True

    def new_paper_id(self) -> str:
        """Generate a paper id: 'paper_' + first 12 hex chars of a uuid4."""
        return f"paper_{uuid.uuid4().hex[:12]}"

    def validate_paper_id(self, paper_id: str) -> str:
        """Whitelist-validate the paper_id format before any path use."""
        if not _PAPER_ID_RE.fullmatch(paper_id):
            raise PathSecurityError(detail={"paper_id": paper_id})
        return paper_id

    def paper_dir(self, paper_id: str) -> Path:
        """Return papers/<paper_id>/ after id validation and containment check."""
        self.validate_paper_id(paper_id)
        return self.resolve_under_workspace(self.papers_dir / paper_id)

    def resolve_under_workspace(self, path: Path) -> Path:
        """Resolve a path and enforce containment inside the workspace root."""
        resolved = path.resolve()
        if resolved != self._root and self._root not in resolved.parents:
            raise PathSecurityError(detail={"path": str(path)})
        return resolved
