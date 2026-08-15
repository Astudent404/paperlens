"""WorkspaceManager: initialization, paper_id generation, path traversal rejection."""

from pathlib import Path

import pytest

from paperlens.core.constants import PAPER_ID_PATTERN
from paperlens.core.exceptions import PathSecurityError
from paperlens.services.workspace import WorkspaceManager


def test_initialize_creates_skeleton(workspace: WorkspaceManager) -> None:
    assert workspace.root.is_dir()
    assert workspace.papers_dir.is_dir()
    assert workspace.jobs_dir.is_dir()
    assert workspace.is_writable()


def test_new_paper_id_format(workspace: WorkspaceManager) -> None:
    import re

    paper_id = workspace.new_paper_id()
    assert re.fullmatch(PAPER_ID_PATTERN, paper_id)
    assert workspace.new_paper_id() != paper_id


def test_paper_dir_inside_workspace(workspace: WorkspaceManager) -> None:
    paper_dir = workspace.paper_dir("paper_0123456789ab")
    assert paper_dir.parent == workspace.papers_dir
    assert workspace.root in paper_dir.parents


@pytest.mark.parametrize(
    "bad_id",
    [
        "../x",
        "paper_../x",
        "../../etc",
        "paper_0123456789ab/../..",
        "paper_0123456789a",  # too short
        "paper_0123456789abc",  # too long
        "paper_0123456789AB",  # uppercase hex not allowed
        "paper_0123456789ag",  # non-hex char
        "",
        "paper_0123456789ab/extra",
    ],
)
def test_invalid_paper_id_rejected(workspace: WorkspaceManager, bad_id: str) -> None:
    with pytest.raises(PathSecurityError):
        workspace.paper_dir(bad_id)


def test_absolute_path_injection_rejected(workspace: WorkspaceManager, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    with pytest.raises(PathSecurityError):
        workspace.resolve_under_workspace(outside)


def test_resolve_inside_workspace_ok(workspace: WorkspaceManager) -> None:
    resolved = workspace.resolve_under_workspace(workspace.papers_dir / "paper_0123456789ab")
    assert resolved == workspace.papers_dir / "paper_0123456789ab"


def test_resolve_workspace_root_ok(workspace: WorkspaceManager) -> None:
    assert workspace.resolve_under_workspace(workspace.root) == workspace.root
