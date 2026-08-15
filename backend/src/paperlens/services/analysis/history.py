"""Analysis history retention (M7): archive before reanalysis, keep the last N."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

from paperlens.core.constants import ANALYSIS_DIRNAME, ANALYSIS_JSON_FILENAME, ANALYSIS_MD_FILENAME


def archive_analysis(paper_dir: Path, keep: int) -> Path | None:
    """Move current analysis.json/analysis.md into analysis/history/<utc_ts>/.

    Returns the archive directory, or None when there was nothing to archive.
    Prunes oldest archives beyond `keep`.
    """
    analysis_dir = paper_dir / ANALYSIS_DIRNAME
    current = [
        analysis_dir / name
        for name in (ANALYSIS_JSON_FILENAME, ANALYSIS_MD_FILENAME)
        if (analysis_dir / name).is_file()
    ]
    if not current:
        return None

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    archive_dir = analysis_dir / "history" / timestamp
    archive_dir.mkdir(parents=True, exist_ok=True)
    for path in current:
        shutil.move(str(path), archive_dir / path.name)

    history_dir = analysis_dir / "history"
    archives = sorted(p for p in history_dir.iterdir() if p.is_dir())
    while len(archives) > keep:
        shutil.rmtree(archives.pop(0))
    return archive_dir
