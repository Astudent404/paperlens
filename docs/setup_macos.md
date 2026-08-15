# macOS 安装指南

本文是 `scripts/setup_macos.sh` 的详细版。建议优先直接跑脚本（幂等，可重复运行）：

```bash
./scripts/setup_macos.sh
```

以下为每一步的细节与手动操作方式。

## 1. 系统要求

- macOS，Apple Silicon（M 系列）推荐。Intel Mac 可用，但 MinerU 没有 MPS 加速，解析明显变慢
- 磁盘预留 10–20 GB（MinerU Python 依赖 + 模型权重）
- 内存建议 16 GB+

## 2. 基础工具

```bash
# Homebrew（如已安装跳过）：https://brew.sh
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

brew install python@3.13 node
curl -LsSf https://astral.sh/uv/install.sh | sh   # uv 装到 ~/.local/bin
```

## 3. MinerU（独立 venv）

MinerU 依赖链很重（torch 等），按设计装进独立虚拟环境 `~/.paperlens/mineru-venv/`，不污染 backend 环境：

```bash
uv venv ~/.paperlens/mineru-venv --python 3.12
uv pip install --python ~/.paperlens/mineru-venv/bin/python -U "mineru[all]"
```

关于 extras（2026-08 核对 [官方 Quick Start](https://github.com/opendatalab/MinerU) 与 [PyPI](https://pypi.org/project/mineru/)）：

- `mineru[all]` —— 官方推荐，包含全部解析后端（hybrid / pipeline / vlm）
- `mineru[core]` —— 轻量方案（core + pipeline），磁盘紧张时可用，但 V1 默认按 `[all]` 验证

然后把 `.env` 里的 `MINERU_COMMAND` 指向绝对路径（setup 脚本在生成 .env 时已自动写入）：

```
MINERU_COMMAND=/Users/<你>/.paperlens/mineru-venv/bin/mineru
```

### 模型下载

**首次解析论文时** MinerU 会自动下载数 GB 模型权重（HuggingFace / ModelScope），可能持续几十分钟，取决于网络。这是一次性成本。可以用冒烟脚本提前触发并验证：

```bash
python3 scripts/check_mineru.py --smoke
```

### Apple Silicon 加速（MPS）

MinerU 在 Apple Silicon 上默认尝试使用 MPS（Metal Performance Shaders）加速。无需额外配置；如果解析异常缓慢或报错，可在 MinerU 命令行加 `-b pipeline` 强制 CPU 后端排查（PaperLens 的 `MINERU_COMMAND` 不支持追加参数，排障时直接手动跑 CLI 对比）。

## 4. backend

```bash
cd backend
uv sync                 # 创建 .venv 并安装依赖（含 dev 工具）
```

已知坑：uv 重建 editable 安装时可能给 `_editable_impl_paperlens.pth` 打上 macOS 的 UF_HIDDEN 标志，导致 `import paperlens` 失败。`scripts/dev.sh` 会自动 `chflags nohidden` 修复；手动修复：

```bash
chflags nohidden backend/.venv/lib/python*/site-packages/_editable_impl_paperlens.pth
# 或启动时加 PYTHONPATH=src
```

## 5. frontend

```bash
cd frontend
npm install
```

frontend 通过 `next.config.ts` 的 rewrites 把 `/api/*` 代理到 backend，默认目标 `http://127.0.0.1:8200`，可用环境变量 `BACKEND_URL` 覆盖。

## 6. 配置 .env

```bash
cp .env.example .env
```

必填：

- `DEEPSEEK_API_KEY` —— 在 [platform.deepseek.com](https://platform.deepseek.com) 申请

常用可选项：

- `DEEPSEEK_MODEL` —— 默认 `deepseek-v4-flash`（低成本），可切 `deepseek-v4-pro`（旗舰）
- `MAX_PDF_MB` —— PDF 大小上限，默认 100
- `WORKSPACE_DIR` —— 数据目录，默认 `./workspace`

## 7. 启动与自检

```bash
./scripts/dev.sh                     # backend :8200 + frontend :3000
python3 scripts/check_environment.py # 全量自检
python3 scripts/check_mineru.py      # MinerU 专项（--smoke 真跑一次）
```

## 常见安装错误

- **`uv: command not found`**：安装脚本装到了 `~/.local/bin`，新开一个终端或 `export PATH="$HOME/.local/bin:$PATH"`
- **MinerU 安装卡在 torch 下载**：网络问题，可给 uv 配镜像：`UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple uv pip install ...`
- **`mineru --version` 正常但 PaperLens 报不可用**：`.env` 的 `MINERU_COMMAND` 没指向 venv 绝对路径（PATH 里的 mineru 可能是别的环境）
- **前端 `npm install` 报引擎版本错**：需要 Node.js 20+，`node --version` 检查

更多运行期问题见 [troubleshooting.md](troubleshooting.md)。
