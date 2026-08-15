#!/usr/bin/env python3
"""MinerU 环境检查（纯 stdlib）。用法: python3 scripts/check_mineru.py [--smoke]

--smoke 会用一个极小的 PDF 实跑一次 MinerU（首次运行需下载数 GB 模型，可能很慢）。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PASS = "[✓]"
FAIL = "[✗]"
SKIP = "[-]"

MINIMAL_PDF = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>
endobj
trailer
<< /Root 1 0 R >>
%%EOF
"""


def read_env_file(path: Path) -> dict[str, str]:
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


def find_mineru(env: dict[str, str]) -> str | None:
    command = env.get("MINERU_COMMAND") or "mineru"
    if shutil.which(command):
        return shutil.which(command)
    if Path(command).exists():
        return str(Path(command).resolve())
    return None


def run_cli(path: str, args: list[str], timeout: int = 60) -> tuple[int, str]:
    result = subprocess.run(
        [path, *args], capture_output=True, text=True, timeout=timeout, check=False
    )
    return result.returncode, (result.stdout + result.stderr).strip()


def check_workspace_writable() -> bool:
    workspace = REPO_ROOT / "workspace"
    try:
        workspace.mkdir(parents=True, exist_ok=True)
        probe = workspace / ".check_mineru_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return report(True, f"workspace 可写: {workspace}")
    except OSError as exc:
        return report(False, f"workspace 不可写: {exc}", "请检查目录权限")


def smoke_test(mineru_path: str) -> bool:
    print("\n开始 MinerU 冒烟测试（首次运行需下载模型，可能需要很长时间）…")
    with tempfile.TemporaryDirectory(prefix="paperlens_mineru_smoke_") as tmp:
        pdf = Path(tmp) / "smoke.pdf"
        out = Path(tmp) / "out"
        pdf.write_bytes(MINIMAL_PDF)
        start = time.monotonic()
        try:
            code, output = run_cli(mineru_path, ["-p", str(pdf), "-o", str(out)], timeout=1800)
        except subprocess.TimeoutExpired:
            return report(False, "MinerU 冒烟超时（30 分钟）", "请检查模型下载与硬件状态后重试")
        elapsed = time.monotonic() - start
        if code != 0:
            return report(False, f"MinerU 冒烟失败（退出码 {code}）: {output[-300:]}", "")
        markdown_files = list(out.glob("**/*.md"))
        return report(
            bool(markdown_files),
            f"MinerU 冒烟通过（{elapsed:.0f} 秒，产出 {len(markdown_files)} 个 md）",
            "未找到输出的 Markdown 文件，请查看 MinerU 日志",
        )


def main() -> int:
    smoke = "--smoke" in sys.argv
    print("MinerU 环境检查\n")
    env = read_env_file(REPO_ROOT / ".env")

    results: list[bool] = []
    mineru_path = find_mineru(env)
    install_hint = (
        "按 M3 方案在独立 venv 安装: uv venv ~/.paperlens/mineru-venv && "
        "uv pip install --python ~/.paperlens/mineru-venv/bin/python -U \"mineru[all]\"，"
        "然后把 .env 的 MINERU_COMMAND 指向 ~/.paperlens/mineru-venv/bin/mineru"
    )
    results.append(report(mineru_path is not None, f"MinerU 可执行文件: {mineru_path or '未找到'}", install_hint))

    if mineru_path:
        try:
            code, version_out = run_cli(mineru_path, ["--version"])
            results.append(report(code == 0, f"版本: {version_out.splitlines()[0] if version_out else '未知'}"))
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append(report(False, f"--version 执行失败: {exc}", install_hint))
        try:
            code, _ = run_cli(mineru_path, ["--help"])
            results.append(report(code == 0, "--help 可正常运行"))
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append(report(False, f"--help 执行失败: {exc}", install_hint))
    else:
        print(f"{SKIP} 跳过版本与 --help 检查（MinerU 未安装）")

    results.append(check_workspace_writable())

    key = env.get("DEEPSEEK_API_KEY", "")
    results.append(
        report(bool(key.strip()), "DEEPSEEK_API_KEY 已配置", "在 .env 中填入 DeepSeek API Key")
    )

    if smoke:
        if mineru_path:
            results.append(smoke_test(mineru_path))
        else:
            print(f"\n{SKIP} 跳过冒烟测试（MinerU 未安装）")

    print()
    if all(results):
        print("全部检查通过。")
        return 0
    print("存在未通过的检查项，请按提示修复。")
    return 1


if __name__ == "__main__":
    sys.exit(main())
