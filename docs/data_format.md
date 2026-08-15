# 数据格式

PaperLens 的全部数据在 `workspace/` 目录，纯文件，无数据库。三类文件：`library.csv`（聚合目录）、每篇论文的 `manifest.json` 与 `analysis.json`。

## library.csv

- 编码 **UTF-8 with BOM**（Excel / Numbers 双击打开中文不乱码）
- 单元格内**没有换行**（拍平时 `\n`/`\r` 替换为空格）；list 字段用 **`; `** 分隔；长文本截断（贡献/结果/Idea/未来工作各取前 3 条，每条 ≤120 字符）
- 原子写入（tmp → os.replace），写失败不会产生半个文件
- **只有「人工备注」列允许人工编辑**（M8）：upsert 与 `scripts/rebuild_catalog.py` 重建时按 Paper ID 保留该列旧值；其余 33 列由程序全权重写，手改会被覆盖

### 全部 34 列（顺序即文件列序）

| # | 列名 | 含义 |
|---|---|---|
| 1 | Paper ID | 论文唯一 ID（`paper_<12位hex>`），目录名、API 路径都用它 |
| 2 | 标题 | 论文标题 |
| 3 | 一句话结论 | 这篇论文最核心的贡献（综合阶段产出） |
| 4 | 研究问题 | 一句话研究问题 |
| 5 | 核心方法 | 方法核心思想（≤120 字符） |
| 6 | 方法标签 | 方法维度标签，`; ` 分隔（如 `cross-attention; semantic quantization`） |
| 7 | 关键贡献 | 前 3 条贡献，`; ` 分隔 |
| 8 | 主要实验结果 | 前 3 条主结果（含指标数值与对比），`; ` 分隔 |
| 9 | 局限性 | 作者自认局限前 2 条 + AI 推断 1 条（标注「（AI 推断）」） |
| 10 | 可复用Idea | 可迁移到自己工作的想法，前 3 条 |
| 11 | 未来工作 | 作者/推断的未来方向，前 3 条 |
| 12 | 作者 | `; ` 分隔 |
| 13 | 年份 | 发表年份（字符串） |
| 14 | 发表Venue | 会议/期刊 |
| 15 | 论文类型 | 如 empirical / method / survey（分类阶段产出） |
| 16 | 一级分类 | 取自 `config/taxonomy.yaml` 的 20 个封闭类别 |
| 17 | 二级分类 | 同上，可空 |
| 18 | 任务标签 | 任务维度标签 |
| 19 | 应用标签 | 应用场景标签 |
| 20 | 数据集 | 实验用数据集名 |
| 21 | 指标 | 评估指标名 |
| 22 | 代码地址 | 官方代码仓库 URL（可空） |
| 23 | DOI | 可空 |
| 24 | arXiv ID | 可空 |
| 25 | 来源URL | 导入来源（arXiv 页面 / PDF 直链） |
| 26 | 原始PDF | workspace 相对路径 `papers/<id>/original.pdf` |
| 27 | 知识文档 | workspace 相对路径 `papers/<id>/analysis/analysis.md` |
| 28 | 状态 | INGESTING / DOWNLOADED / PARSING / PARSED / ANALYZING / READY / FAILED |
| 29 | 导入时间 | ISO 时间戳 |
| 30 | 分析时间 | ISO 时间戳（未分析为空） |
| 31 | 模型 | 分析所用 LLM（如 deepseek-v4-flash） |
| 32 | Prompt Version | 分析所用 prompt 版本 |
| 33 | SHA256 | 原始 PDF 文件哈希（去重依据） |
| 34 | 人工备注 | **唯一可手改列**，程序永不覆盖 |

> 列顺序按「扫描动线」设计（M12）：解决什么 → 怎么做 → 效果如何 → 有什么坑 → 我能借什么 → 分类溯源。

## manifest.json（papers/\<id\>/manifest.json）

导入与分析元数据，论文状态机的事实来源：

| 字段 | 含义 |
|---|---|
| `paper_id` / `source_type` / `source_url` / `canonical_url` | ID 与来源（LOCAL_FILE / DIRECT_PDF / ARXIV） |
| `arxiv_id` / `original_filename` / `file_sha256` | 来源标识与去重哈希 |
| `status` | 论文状态机当前状态 |
| `created_at` / `updated_at` | 创建/更新时间 |
| `parser` / `parser_version` | 解析器（如 mineru / 2.5.0） |
| `model` / `prompt_version` | 分析所用模型与 prompt 版本 |
| `analysis_started_at` / `analysis_finished_at` | 分析耗时区间 |
| `token_usage` | LLM token 消耗（prompt/completion/total） |

## analysis.json（papers/\<id\>/analysis/analysis.json）

单篇论文分析的**唯一事实来源**（`analysis.md` 由它程序渲染，`library.csv` 行由它拍平，均可重建）。结构对应 `backend/src/paperlens/domain/models/analysis.py`：

- `metadata`：标题、作者列表、摘要、venue、年份、DOI、arXiv ID、关键词
- `one_sentence_takeaway` / `executive_summary`：综合阶段产出
- `research_problem`：背景、研究问题、动机、现有方法不足（带 evidence）、研究问题列表
- `method`：核心思想、方法概述、架构/流程、关键组件（含机制与 evidence）、算法步骤、假设、重要公式
- `experiments`：数据集、基线、指标、实验设置、主结果/消融/鲁棒性/效率（ResultClaim，带 evidence）
- `contributions`：贡献列表（Claim，带 evidence）
- `limitations`：作者自认 / AI 推断的局限、未来工作、效度威胁
- `reproducibility`：代码/数据/模型权重可得性与链接
- `classification`：一级/二级分类、论文类型、任务/方法/应用标签、置信度
- `important_figures_or_tables` / `reusable_ideas` / `reading_notes`
- `prompt_version` / `model`：分析溯源

**Evidence 约定**：所有 `Claim.evidence[].chunk_id` 必须存在于 `normalized/chunks.json`（validator 强制），保证每条论断可回指原文位置。

## 重建与修复

```bash
# library.csv 损坏/手滑改坏时，从磁盘产物全量重建（人工备注保留）
cd backend && uv run python ../scripts/rebuild_catalog.py --dry-run
cd backend && uv run python ../scripts/rebuild_catalog.py
```
