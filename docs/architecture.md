# PaperLens 架构

## System Overview

PaperLens 是本地优先的单机应用：FastAPI backend（8200）+ Next.js frontend（3000）+ 文件系统 workspace。无数据库，无外部存储；唯一的外部依赖是 MinerU CLI（本地 subprocess）和 DeepSeek HTTPS API。

```
浏览器 ──► Next.js :3000 ──/api/* 代理──► FastAPI :8200
                                              │
                     ┌────────────────────────┼────────────────────────┐
                     ▼                        ▼                        ▼
               workspace/ 文件系统      MinerU CLI (subprocess)   DeepSeek API (HTTPS)
               papers/ jobs/ library.csv
```

依赖方向：`api → services → domain(protocols/models)`。基础设施（MinerU、DeepSeek、CSV 读写）只出现在 `providers/` 与 services 适配层，业务核心不 import 它们。

## Data Flow

1. **导入**：前端 POST `/api/papers/import/url|file` → 创建 PENDING job → 202 返回 `job_id`
2. **解析来源**：`SourceResolver`（arXiv / 直链 PDF / 本地文件）→ 规范化 URL
3. **去重**：SHA256 / arXiv ID 比对已有 manifest，命中则直接关联，job 快速 READY
4. **下载**：SSRF 防护 + magic header + 大小上限 + atomic move → `papers/<id>/original.pdf`
5. **解析**：MinerU CLI subprocess（独立 venv，超时 30min）→ `parsed/document.md + assets/`
6. **标准化**：清洗、切 section、分块 → `normalized/chunks.json`
7. **分析**：7 阶段 LLM 流水线（见下）→ `analysis/analysis.json`
8. **渲染**：Jinja2 模板程序渲染 → `analysis/analysis.md`（不经 LLM，零幻觉）
9. **目录**：`row_builder` 拍平 → `library.csv` 原子写入（tmp → os.replace）

前端通过 `GET /api/jobs` 轮询（2s）获得 progress/current_step；完成后读 `/api/papers/{id}`、`/analysis/markdown` 等。

## Directory Structure

```
paperlens/
├── backend/src/paperlens/
│   ├── api/            # FastAPI 路由、统一错误契约、依赖注入
│   ├── core/           # config（pydantic-settings）、常量、异常、日志
│   ├── domain/         # models（Pydantic）、enums（状态机）、protocols（接口）
│   ├── providers/      # llm/deepseek.py、source/arxiv.py、direct_pdf.py
│   └── services/
│       ├── ingestion/  # 解析来源、下载、去重
│       ├── parsing/    # MinerU 适配、normalizer、section parser、chunker
│       ├── analysis/   # orchestrator、stages、retriever、validator、renderer、history
│       ├── catalog/    # csv_catalog（原子写）、row_builder
│       ├── jobs/       # store（jobs/*.json）、recovery（启动扫描 INTERRUPTED）
│       └── pipeline/   # 状态机编排、断点续跑
├── frontend/src/
│   ├── app/(app)/      # library / import / tasks / papers/[id] / export / settings
│   ├── components/     # ui/（shadcn 风格）、layout/、paper/
│   └── lib/            # types.ts（与 backend 逐字段对齐）、api-client.ts
├── config/taxonomy.yaml      # 20 个封闭分类 + 标签别名
├── scripts/                  # setup_macos.sh / dev.sh / rebuild_catalog.py / check_*.py
└── workspace/                # 全部运行数据（gitignore）
```

## Pipeline 状态机

```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> RESOLVING
    RESOLVING --> DOWNLOADING
    RESOLVING --> FAILED_RESOLVE
    DOWNLOADING --> PARSING
    DOWNLOADING --> FAILED_DOWNLOAD
    PARSING --> NORMALIZING
    PARSING --> FAILED_PARSE
    NORMALIZING --> ANALYZING_METADATA
    ANALYZING_METADATA --> ANALYZING_PROBLEM --> ANALYZING_METHOD
    ANALYZING_METHOD --> ANALYZING_EXPERIMENTS --> ANALYZING_LIMITATIONS
    ANALYZING_LIMITATIONS --> ANALYZING_CLASSIFICATION --> SYNTHESIZING
    SYNTHESIZING --> RENDERING --> EXPORTING --> READY
    ANALYZING_METADATA --> FAILED_ANALYSIS
    EXPORTING --> FAILED_EXPORT
    FAILED_RESOLVE --> PENDING : retry（断点续跑）
    FAILED_DOWNLOAD --> PENDING : retry
    FAILED_PARSE --> PENDING : retry
    FAILED_ANALYSIS --> PENDING : retry
```

规则（对应 `domain/enums.py`）：

- `FAILED_*` / `READY` / `INTERRUPTED` 是终态；其余为活跃态
- backend 重启时把活跃态 job 标记为 `INTERRUPTED`（崩溃恢复）
- 重试从失败点续跑（如下载已完成则不重新下载），解析与分析产物不会重复生成
- 并发 = 1（`JOB_MAX_CONCURRENCY`），规避 CSV 写冲突与 LLM 限流

## 七阶段 LLM 分析

固定顺序（`services/analysis/stages.py`），每阶段独立 prompt（`prompts/*.md`，版本化）：

| # | 阶段 | 输入 | 输出（Pydantic 校验） |
|---|---|---|---|
| 1 | metadata | 全文前部 | 标题/作者/摘要/年份/DOI 等 |
| 2 | problem | 检索相关 chunks | 背景、研究问题、现有方法不足 |
| 3 | method | 检索相关 chunks | 核心思想、组件、算法步骤、公式 |
| 4 | experiments | 检索相关 chunks | 数据集、基线、指标、主结果 |
| 5 | limitations | 检索相关 chunks | 作者自认 + AI 推断局限、未来工作、可复现性 |
| 6 | classification | 前序阶段 JSON | 一级/二级分类（taxonomy 封闭集）、标签 |
| 7 | synthesis | 前序阶段 JSON | 一句话结论、执行摘要、贡献、可复用 Idea |

关键约束：

- **Evidence 规则**：Claim 的 `chunk_id` 必须存在于该阶段上下文（validator 强制），无法引用不存在的原文位置——这是防幻觉的核心机制
- 每阶段输出经 Pydantic 校验，失败走 JSON 修复 prompt 重试（`ANALYSIS_MAX_ATTEMPTS`）
- 检索：`HybridRetriever`（heading 优先 + BM25），`STAGE_CONTEXT_BUDGET_CHARS` 控制上下文预算

## 存储布局

- `analysis.json` 是单篇论文分析的**唯一事实来源**；`analysis.md` 是它的程序渲染产物；`library.csv` 是聚合目录（可由 `scripts/rebuild_catalog.py` 全量重建）
- `library.csv`：UTF-8 with BOM、原子写入、单元格内无换行、list 以 `; ` 分隔；**仅「人工备注」列允许人工编辑**（upsert/rebuild 时按 paper_id 保留），其余列程序全权重写
- 重新分析前旧 analysis 归档到 `analysis/history/<timestamp>/`，保留最近 `HISTORY_KEEP`（默认 3）份

## 扩展点

六个接口（`domain/protocols.py`），是仅有的抽象缝，不过度设计：

| 接口 | V1 实现 | 未来替换 |
|---|---|---|
| `DocumentParser` | `MinerUParser`（CLI subprocess） | Docling 等 |
| `LLMProvider` | `DeepSeekProvider` | 任意 OpenAI 兼容 API |
| `CatalogRepository` | `CsvCatalogRepository` | Postgres |
| `JobRunner` | `LocalJobRunner`（asyncio） | Celery / RQ |
| `DocumentRetriever` | `HybridRetriever`（heading+BM25） | embedding 检索 |
| `SourceResolver` | `ArxivResolver` / `DirectPdfResolver` | 更多来源 |

## Future Server Migration

单机 → 私有服务器时的最小路径：

1. `LLMProvider` 指向私有 OpenAI 兼容端点（`.env` 改 `DEEPSEEK_BASE_URL` 即可，零代码）
2. `CsvCatalogRepository` → Postgres（catalog 接口只有 list/get/upsert/remove/replace_all/export）
3. `LocalJobRunner` → Celery（job 状态已持久化在 `jobs/*.json`，天然可迁移）
4. workspace 目录 → 对象存储（所有路径访问集中在 `WorkspaceManager`，单点替换）
5. 前端无需改动（API 契约不变）
