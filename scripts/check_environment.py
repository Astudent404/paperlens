#!/usr/bin/env python3
"""PaperLens 环境自检（初版）。仅依赖标准库，可直接 `python3 scripts/check_environment.py` 运行。"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PASS = "[✓]"
FAIL = "[✗]"


def read_env_file(path: Path) -> dict[str, str]:
    """手动解析 .env（KEY=VALUE 行，忽略注释与空行），避免依赖 backend 包。"""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def report(ok: bool, label: str, hint: str = "") -> bool:
    print(f"{PASS if ok else FAIL} {label}")
    if not ok and hint:
        print(f"     提示: {hint}")
    return ok


def check_python() -> bool:
    v = sys.version_info
    return report(
        v >= (3, 12),
        f"Python 版本 {v.major}.{v.minor}.{v.micro}（要求 >= 3.12）",
        "请安装 Python 3.12+，例如: brew install python@3.13",
    )


def check_command(name: str, hint: str) -> bool:
    return report(shutil.which(name) is not None, f"命令可用: {name}", hint)


def check_workspace(env: dict[str, str]) -> bool:
    workspace = Path(env.get("WORKSPACE_DIR") or "./workspace")
    if not workspace.is_absolute():
        workspace = REPO_ROOT / workspace
    try:
        workspace.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=workspace, delete=True):
            pass
        return report(True, f"workspace 可写: {workspace}")
    except OSError as exc:
        return report(False, f"workspace 不可写: {workspace}（{exc}）", "请检查目录权限或修改 WORKSPACE_DIR")


def check_deepseek_key(env: dict[str, str]) -> bool:
    key = os.environ.get("DEEPSEEK_API_KEY") or env.get("DEEPSEEK_API_KEY") or ""
    return report(
        bool(key.strip()),
        "DEEPSEEK_API_KEY 已配置",
        "在 .env 中填入 DeepSeek API Key（https://platform.deepseek.com 获取）",
    )


def check_mineru(env: dict[str, str]) -> bool:
    command = os.environ.get("MINERU_COMMAND") or env.get("MINERU_COMMAND") or "mineru"
    found = shutil.which(command) is not None or Path(command).exists()
    return report(
        found,
        f"MinerU 可找到: {command}",
        "运行 scripts/setup_macos.sh 将 MinerU 安装到独立 venv，并把 MINERU_COMMAND 指向其绝对路径",
    )


def main() -> int:
    print("PaperLens 环境自检\n")
    env = read_env_file(REPO_ROOT / ".env")

    results = [
        check_python(),
        check_command("uv", "请安装 uv: curl -LsSf https://astral.sh/uv/install.sh | sh"),
        check_command("node", "请安装 Node.js 20+，例如: brew install node"),
        check_command("npm", "npm 通常随 Node.js 一起安装，请检查 Node 安装"),
        check_workspace(env),
        check_deepseek_key(env),
        check_mineru(env),
    ]

    print()
    if all(results):
        print("全部检查通过，可以开始开发。")
        return 0
    print("存在未通过的检查项，请按上方提示修复后重试。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
