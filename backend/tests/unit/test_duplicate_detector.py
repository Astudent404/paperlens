"""DuplicateDetector: sha256 index, corrupt manifest tolerance."""

import json

from paperlens.domain.enums import PaperStatus, SourceType
from paperlens.domain.models import PaperManifest
from paperlens.services.ingestion.duplicate_detector import DuplicateDetector
from paperlens.services.ingestion.service import write_manifest
from paperlens.services.workspace import WorkspaceManager


def _make_paper(workspace: WorkspaceManager, paper_id: str, sha256: str) -> None:
    paper_dir = workspace.paper_dir(paper_id)
    paper_dir.mkdir(parents=True)
    write_manifest(
        paper_dir,
        PaperManifest(
            paper_id=paper_id,
            source_type=SourceType.ARXIV,
            file_sha256=sha256,
            status=PaperStatus.DOWNLOADED,
        ),
    )


def test_find_hit(workspace: WorkspaceManager) -> None:
    _make_paper(workspace, "paper_aaaaaaaaaaaa", "sha-1")
    _make_paper(workspace, "paper_bbbbbbbbbbbb", "sha-2")
    detector = DuplicateDetector(workspace)
    assert detector.find("sha-1") == "paper_aaaaaaaaaaaa"
    assert detector.find("sha-2") == "paper_bbbbbbbbbbbb"
    assert detector.find("sha-missing") is None


def test_corrupt_manifest_skipped(workspace: WorkspaceManager, caplog) -> None:
    _make_paper(workspace, "paper_aaaaaaaaaaaa", "sha-1")
    broken_dir = workspace.paper_dir("paper_cccccccccccc")
    broken_dir.mkdir(parents=True)
    (broken_dir / "manifest.json").write_text("{not valid json", encoding="utf-8")

    detector = DuplicateDetector(workspace)
    assert detector.find("sha-1") == "paper_aaaaaaaaaaaa"  # 坏文件不影响其它条目
    assert "corrupt manifest" in caplog.text


def test_manifest_without_sha_skipped(workspace: WorkspaceManager) -> None:
    paper_dir = workspace.paper_dir("paper_dddddddddddd")
    paper_dir.mkdir(parents=True)
    (paper_dir / "manifest.json").write_text(
        json.dumps({"paper_id": "paper_dddddddddddd", "file_sha256": None}),
        encoding="utf-8",
    )
    detector = DuplicateDetector(workspace)
    assert detector.build_index() == {}
