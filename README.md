# PaperLens

本地优先的 AI 论文知识提取工作台。粘贴一个 arXiv 链接或上传 PDF，PaperLens 自动完成下载、解析（MinerU）、分阶段 LLM 知识提取（DeepSeek），生成结构化的知识文档与可检索的论文库目录——全部数据保存在你本地的 `workspace/` 目录里。

<!-- 截图占位 -->
<!-- ![PaperLens 论文详情页](docs/screenshots/paper-detail.png) -->

## Features

- **一键导入**：arXiv 链接 / PDF 直链 / 本地 PDF 上传，SHA256 去重，重复导入秒回
- **高质量解析**：MinerU 把 PDF 解析为带图片、表格、公式的 Markdown
- **七阶段 LLM 分析**：元数据 → 研究问题 → 方法 → 实验 → 局限性 → 分类 → 综合，逐阶段结构化校验（Pydantic + evidence chunk_id 强制回指原文）
- **知识文档**：程序渲染（Jinja2）的精读级 Markdown，KaTeX 公式与论文插图完整呈现
- **论文库目录**：`library.csv` 聚合全部论文的一句话结论、方法标签、关键贡献、可复用 Idea 等 34 列，可导出、可用 Excel 直接打开
- **任务流水线**：异步任务 + 状态机 + 断点恢复 + 失败重试，进度实时可见
- **隐私可控**：本地运行，API Key 只存在本地 `.env`，不出本机（见下文隐私声明）

## 架构

```
┌─────────────────────────────────────────────────────────────┐
│ Next.js 16 (App Router, TS, Tailwind, TanStack Query)        │
│   论文库 / 导入 / 任务 / 论文详情 / 导出 / 设置                 │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP（/api 代理，typed client）
┌──────────────────────────▼──────────────────────────────────┐
│ FastAPI                                                      │
│   PipelineOrchestrator（确定性状态机）                         │
│     Ingestion   (Resolver / Downloader / 去重)               │
│     Parsing     (MinerU CLI → Normalizer → Chunker)          │
│     Analysis    (Retriever → 7-stage LLM → Pydantic 校验)     │
│     Render      (analysis.json → analysis.md)                │
│     Catalog     (library.csv，原子写入)                       │
│   LocalJobRunner (asyncio，并发=1，jobs/*.json 持久化)        │
└──────────────────────────┬──────────────────────────────────┘
                           │
        workspace/  (papers/<paper_id>/…, jobs/, library.csv)
        外部: MinerU CLI subprocess · DeepSeek HTTPS API
```

详见 [docs/architecture.md](docs/architecture.md)。

## Requirements

- macOS（Apple Silicon 推荐；Intel 可用但解析慢）
- Python 3.12+、Node.js 20+、Homebrew
- DeepSeek API Key（[platform.deepseek.com](https://platform.deepseek.com) 申请）
- 磁盘：MinerU 依赖 + 模型约需 10–20 GB

## Quick Start

```bash
# 1. 一键安装（幂等，已装的部分会跳过）
./scripts/setup_macos.sh

# 2. 填入 DeepSeek API Key
$EDITOR .env        # DEEPSEEK_API_KEY=sk-...

# 3. 启动（backend :8200 + frontend :3000，Ctrl+C 一起停）
./scripts/dev.sh
```

打开 http://localhost:3000 ，在「导入论文」页粘贴一个 arXiv 链接（如 `https://arxiv.org/abs/2608.03692`）或上传 PDF。首次解析会下载 MinerU 模型（数 GB，仅一次）；之后每篇论文约需 1–3 分钟完成解析 + 分析，进度在「任务」页实时可见。

### 手动安装

如果不用一键脚本，也可以分步安装（细节见 [docs/setup_macos.md](docs/setup_macos.md)）：

```bash
# MinerU 独立 venv（官方文档：https://github.com/opendatalab/MinerU ）
uv venv ~/.paperlens/mineru-venv --python 3.12
uv pip install --python ~/.paperlens/mineru-venv/bin/python -U "mineru[all]"

# backend
cd backend && uv sync

# frontend
cd frontend && npm install

# 配置
cp .env.example .env   # 填入 DEEPSEEK_API_KEY，并把 MINERU_COMMAND 指向上面的 venv
```

## Workspace 结构

```
workspace/
├── library.csv                 # 论文库目录（34 列，UTF-8 BOM，Excel 可直接打开）
├── papers/<paper_id>/
│   ├── original.pdf            # 原始 PDF
│   ├── manifest.json           # 导入/分析元数据（状态机事实来源）
│   ├── parsed/document.md      # MinerU 解析结果（assets/ 插图）
│   ├── normalized/             # 清洗 + 分块（chunks.json）
│   └── analysis/
│       ├── analysis.json       # 结构化知识（单篇事实来源）
│       ├── analysis.md         # 渲染后的知识文档
│       ├── stages/             # 各阶段 LLM 原始输出
│       └── history/            # 重新分析的历史版本（保留最近 3 份）
├── jobs/<job_id>.json          # 任务状态（断点恢复用）
└── tmp/                        # 下载临时文件
```

字段含义见 [docs/data_format.md](docs/data_format.md)。

## 导出 CSV

「导出」页一键下载 `library.csv`；也可用命令行从磁盘产物全量重建目录（人工备注列会保留）：

```bash
cd backend && uv run python ../scripts/rebuild_catalog.py --dry-run   # 先预览
cd backend && uv run python ../scripts/rebuild_catalog.py             # 真跑
```

## 隐私声明

PaperLens 全部数据（PDF、解析结果、分析结果、API Key）保存在本地 `workspace/` 与 `.env`，不会上传任何数据到第三方。**唯一的例外**：AI 分析阶段会把论文的文本片段（分块后的正文）通过 HTTPS 发送给你在 `.env` 中配置的大模型 API（默认 DeepSeek，`DEEPSEEK_BASE_URL` 可改）。如果论文涉及保密内容，请确认你使用的模型服务条款，或改用私有部署的 OpenAI 兼容端点（见 Roadmap）。

## Troubleshooting（摘要）

| 症状 | 处理 |
|---|---|
| `MinerU 不可用` | `python3 scripts/check_mineru.py`；确认 `.env` 的 `MINERU_COMMAND` 指向 `~/.paperlens/mineru-venv/bin/mineru` |
| 首次解析很久 / 超时 | MinerU 首次运行下载数 GB 模型，正常；之后解析约 30–90 秒 |
| `DeepSeek 401 / LLM_AUTH_FAILED` | 检查 `.env` 的 `DEEPSEEK_API_KEY` 是否正确、账户余额 |
| `import paperlens` 失败 | uv 重建 editable 安装的 UF_HIDDEN 坑：`chflags nohidden backend/.venv/lib/python*/site-packages/_editable_impl_paperlens.pth`，或启动时 `PYTHONPATH=src`（dev.sh 已自动处理） |
| `library.csv` 写入失败 | 文件被 Excel/Numbers 占用，关闭后重试 |

完整版：[docs/troubleshooting.md](docs/troubleshooting.md)。

## Development

```bash
# 环境自检
python3 scripts/check_environment.py
python3 scripts/check_mineru.py          # --smoke 会真跑一次 MinerU（首次下载模型）

# backend（cd backend）
uv run pytest -q        # 275 测试，FakeLLM/FakeParser，不依赖外部服务
uv run ruff check .
uv run mypy
uv run pytest -m external   # 外部冒烟测试（需要真实 MinerU/DeepSeek/网络；目前暂无标记用例，marker 已注册）

# frontend（cd frontend）
npm run lint
npx tsc --noEmit
npm run build
```

## Testing 哲学

CI 与本地单测不依赖 MinerU / DeepSeek / 网络：LLM 用 FakeLLM、解析器用 fake_mineru fixture，集成测试走完整 HTTP 管线（真实 FastAPI TestClient + 临时 workspace）。真实外部链路的冒烟验证用 `pytest -m external`（预留 marker）与 `scripts/check_mineru.py --smoke` 承担。

## Roadmap

- **V1.1**：Final Review 阶段（`FINAL_REVIEW_ENABLED` 配置位已预留）、分析质量对比视图
- **V1.2**：embedding 检索替换 BM25（`DocumentRetriever` 接口位已预留）
- **私有服务器化替换点**：`LLMProvider`（换任意 OpenAI 兼容端点）、`CatalogRepository`（CSV → Postgres）、`JobRunner`（asyncio → Celery）等六个接口，见 [docs/architecture.md](docs/architecture.md#扩展点)

## License

[MIT](LICENSE) © 2026 PaperLens Contributors
