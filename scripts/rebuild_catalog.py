#!/usr/bin/env python3
"""rebuild_catalog.py — 从 workspace/papers/*/ 全量重建 library.csv（方案 Q5）。

数据源：每篇论文的 manifest.json（必有）+ analysis/analysis.json（可选）。
人工备注列在重建前从旧 library.csv 读出并按 paper_id 保留（M8/M10）。

用法（在仓库根目录）：
    cd backend && uv run python ../scripts/rebuild_catalog.py [--dry-run]
    # 或显式指定 workspace：
    WORKSPACE_DIR=/path/to/workspace uv run --project backend python scripts/rebuild_catalog.py

脚本会把 backend/src 插入 sys.path，因此不受 editable 安装 UF_HIDDEN 坑影响；
但仍需 backend 的依赖（pydantic 等），所以请在 backend 的 uv 环境中运行。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = REPO_ROOT / "backend" / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

try:
    from paperlens.core.config import Settings
    from paperlens.domain.models import PaperAnalysis, PaperManifest
    from paperlens.services.catalog.csv_catalog import CsvCatalogRepository
    from paperlens.services.catalog.row_builder import build_entry
    from paperlens.services.workspace import WorkspaceManager
except ImportError as exc:  # pragma: no cover - 运行环境提示
    print(f"[✗] 依赖缺失：{exc}")
    print("    请在 backend 的 uv 环境中运行：cd backend && uv run python ../scripts/rebuild_catalog.py")
    sys.exit(2)


def main() -> int:
    parser = argparse.ArgumentParser(description="从 papers/*/ 全量重建 library.csv")
    parser.add_argument("--dry-run", action="store_true", help="只打印将写入的行，不落盘")
    args = parser.parse_args()

    settings = Settings()
    workspace = WorkspaceManager(settings)
    papers_dir = workspace.papers_dir
    if not papers_dir.is_dir():
        print(f"[✗] papers 目录不存在：{papers_dir}")
        return 1

    catalog = CsvCatalogRepository(workspace)
    # 重建前读出旧的人工备注，按 paper_id 保留
    notes_by_id = {entry.paper_id: entry.notes for entry in catalog.list_papers() if entry.notes}

    entries = []
    skipped: list[str] = []
    for manifest_path in sorted(papers_dir.glob("*/manifest.json")):
        paper_dir = manifest_path.parent
        try:
            manifest = PaperManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as exc:
            skipped.append(f"{paper_dir.name}（manifest 读取失败：{exc}）")
            continue
        analysis_path = paper_dir / "analysis" / "analysis.json"
        analysis = None
        if analysis_path.is_file():
            try:
                analysis = PaperAnalysis.model_validate_json(
                    analysis_path.read_text(encoding="utf-8")
                )
            except (ValueError, OSError) as exc:
                print(f"    [!] {paper_dir.name} 的 analysis.json 读取失败，按未分析处理：{exc}")
        entry = build_entry(manifest, analysis)
        entry.notes = notes_by_id.get(entry.paper_id, "")
        entries.append(entry)

    print(f"扫描 {papers_dir}")
    print(f"将写入 {len(entries)} 行（其中 {sum(1 for e in entries if e.notes)} 行带人工备注）")
    for entry in entries:
        title = entry.title or "（未命名）"
        print(f"    - {entry.paper_id}  {entry.status:<10}  {title[:60]}")
    for item in skipped:
        print(f"    [跳过] {item}")

    if args.dry_run:
        print("\n--dry-run：未写入 library.csv")
        return 0

    catalog.replace_all(entries)
    print(f"\n[✓] 已重建 {catalog.path}（{len(entries)} 行）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
