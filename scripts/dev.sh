#!/usr/bin/env bash
# PaperLens 本地开发启动脚本：同时拉起 backend(8200) 与 frontend dev(3000)。
# 端口可用环境变量覆盖：BACKEND_PORT=8300 FRONTEND_PORT=3100 ./scripts/dev.sh
# Ctrl+C 退出时两个进程一起清理。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8200}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

BACKEND_PID=""
FRONTEND_PID=""
cleanup() {
  echo ""
  echo "正在停止 PaperLens…"
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# ---------- backend ----------
# uv 重建 editable 安装可能给 _editable_impl_paperlens.pth 打 UF_HIDDEN 标志，
# 导致 import paperlens 失败。优先 chflags 修复；仍失败则 fallback 到 PYTHONPATH=src。
cd "$REPO_ROOT/backend"
PTH_FILE="$(find .venv/lib -name '_editable_impl_paperlens.pth' 2>/dev/null | head -1 || true)"
if [ -n "$PTH_FILE" ] && ls -lO "$PTH_FILE" 2>/dev/null | grep -q hidden; then
  echo "[backend] 修复被 UF_HIDDEN 隐藏的 $PTH_FILE"
  chflags nohidden "$PTH_FILE" || true
fi

UVICORN=(./.venv/bin/python -m uvicorn paperlens.main:app --host 127.0.0.1 --port "$BACKEND_PORT")
if ./.venv/bin/python -c "import paperlens" 2>/dev/null; then
  "${UVICORN[@]}" &
else
  echo "[backend] editable 安装不可用，使用 PYTHONPATH=src 启动"
  PYTHONPATH=src "${UVICORN[@]}" &
fi
BACKEND_PID=$!

# ---------- frontend ----------
cd "$REPO_ROOT/frontend"
BACKEND_URL="http://127.0.0.1:$BACKEND_PORT" npm run dev -- --port "$FRONTEND_PORT" &
FRONTEND_PID=$!

echo ""
echo "PaperLens 开发环境已启动："
echo "  backend   http://127.0.0.1:$BACKEND_PORT/api/health"
echo "  frontend  http://localhost:$FRONTEND_PORT"
echo "按 Ctrl+C 同时停止两个服务。"
echo ""

wait
