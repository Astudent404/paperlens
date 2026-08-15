#!/usr/bin/env bash
# PaperLens macOS 一键安装脚本（Apple Silicon）。
# 幂等：每一步都先检查，已就绪则跳过；重复运行安全。
# 不做的事：修改 shell 配置、上传任何数据、写入 API key。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MINERU_VENV="$HOME/.paperlens/mineru-venv"

step() { printf '\n\033[1m== %s ==\033[0m\n' "$1"; }
ok()   { echo "  [✓] $1"; }
skip() { echo "  [-] $1（已就绪，跳过）"; }
die()  { echo "  [✗] $1" >&2; exit 1; }

# ---------- 0. 平台检查 ----------
step "检查运行平台"
[ "$(uname -s)" = "Darwin" ] || die "本脚本仅支持 macOS。其他平台请参考 docs/setup_macos.md 手动安装。"
[ "$(uname -m)" = "arm64" ] || echo "  [!] 非 Apple Silicon（Intel Mac）。MinerU 可用但无 MPS 加速，解析会慢一些。"
ok "macOS / $(uname -m)"

# ---------- 1. Homebrew ----------
step "检查 Homebrew"
if command -v brew >/dev/null 2>&1; then
  ok "brew 已安装（$(brew --version | head -1)）"
else
  die "未找到 brew。请先安装 Homebrew：https://brew.sh ，然后重新运行本脚本。"
fi

# ---------- 2. Python 3.12+ ----------
step "检查 Python 3.12+"
PY_OK=0
for py in python3.13 python3.12 python3; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    ok "$("$py" --version)（${py}）"
    PY_OK=1
    break
  fi
done
if [ "$PY_OK" = "0" ]; then
  echo "  未找到 Python 3.12+，通过 brew 安装 python@3.13 …"
  brew install python@3.13
  ok "python@3.13 安装完成"
fi

# ---------- 3. Node.js ----------
step "检查 Node.js 20+"
if command -v node >/dev/null 2>&1 && [ "$(node -e 'process.stdout.write(process.versions.node.split(".")[0])')" -ge 20 ]; then
  ok "Node $(node --version)"
else
  echo "  未找到 Node.js 20+，通过 brew 安装 node …"
  brew install node
  ok "Node $(node --version) 安装完成"
fi

# ---------- 4. uv ----------
step "检查 uv"
export PATH="$HOME/.local/bin:$PATH"
if command -v uv >/dev/null 2>&1; then
  ok "uv 已安装（$(uv --version)）"
else
  echo "  安装 uv 到 ~/.local/bin …"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || die "uv 安装失败，请手动安装：https://docs.astral.sh/uv/"
  ok "uv $(uv --version)"
fi

# ---------- 5. MinerU 独立 venv ----------
# MinerU 依赖链很重（torch 等），按方案 M3 装入独立 venv，不污染 backend。
# 官方 Quick Start 推荐 extras 为 [all]（含全部后端，2026-08 核对
# github.com/opendatalab/MinerU 与 PyPI）；轻量方案为 [core]（core+pipeline）。
step "安装 MinerU（独立 venv: ${MINERU_VENV}）"
if [ -x "$MINERU_VENV/bin/mineru" ]; then
  skip "MinerU 已安装（$("$MINERU_VENV/bin/mineru" --version 2>/dev/null | head -1 || echo 版本未知)）"
else
  echo "  创建 venv 并安装 mineru[all]（依赖较大，需要几分钟）…"
  uv venv "$MINERU_VENV" --python 3.12
  uv pip install --python "$MINERU_VENV/bin/python" -U "mineru[all]"
  ok "MinerU 安装完成"
  echo "  [!] 首次解析论文时 MinerU 会下载数 GB 模型权重，请耐心等待（仅一次）。"
fi

# ---------- 6. backend 依赖 ----------
step "安装 backend 依赖（uv sync）"
(cd "$REPO_ROOT/backend" && uv sync)
ok "backend 依赖就绪"

# ---------- 7. frontend 依赖 ----------
step "安装 frontend 依赖（npm install）"
(cd "$REPO_ROOT/frontend" && npm install)
ok "frontend 依赖就绪"

# ---------- 8. .env ----------
step "准备 .env 配置"
if [ -f "$REPO_ROOT/.env" ]; then
  skip ".env 已存在"
else
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  # 把 MINERU_COMMAND 指向独立 venv 的绝对路径
  sed -i '' "s|^MINERU_COMMAND=.*|MINERU_COMMAND=$MINERU_VENV/bin/mineru|" "$REPO_ROOT/.env"
  ok "已从 .env.example 生成 .env（MINERU_COMMAND 已指向独立 venv）"
fi

# ---------- 完成 ----------
printf '\n\033[1m安装完成！\033[0m 接下来：\n\n'
cat <<EOF
  1. 编辑 .env，填入你的 DeepSeek API Key：
       DEEPSEEK_API_KEY=sk-...
     （在 https://platform.deepseek.com 申请；Key 只保存在本地，不会上传）

  2. 启动开发环境：
       ./scripts/dev.sh
     然后打开 http://localhost:3000

  3. 可选自检：
       python3 scripts/check_environment.py
       python3 scripts/check_mineru.py          # --smoke 会真跑一次 MinerU（首次下载模型）
EOF
