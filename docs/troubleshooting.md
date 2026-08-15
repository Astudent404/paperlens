# Troubleshooting

按症状索引。每条给出原因与处理。自检工具优先：

```bash
python3 scripts/check_environment.py   # 全量自检
python3 scripts/check_mineru.py        # MinerU 专项；--smoke 真跑一个最小 PDF
```

## MinerU not found / 设置页 MinerU 红叉

- **原因**：`MINERU_COMMAND` 指向的路径不存在，且 PATH 上没有 `mineru`
- **处理**：确认独立 venv 存在：`ls ~/.paperlens/mineru-venv/bin/mineru`；`.env` 里写绝对路径。没装过则运行 `./scripts/setup_macos.sh`

## 首次解析超时 / 任务卡在「解析中」很久

- **原因**：MinerU 首次运行要下载数 GB 模型权重，30 分钟内都算正常（`PARSE_TIMEOUT_SECONDS=1800`）
- **处理**：耐心等；或先跑 `python3 scripts/check_mineru.py --smoke` 提前完成下载。后续每篇解析约 30–90 秒。网络差可先配 HuggingFace/ModelScope 镜像再手动跑一次 MinerU

## DeepSeek 401 / LLM_AUTH_FAILED

- **原因**：`DEEPSEEK_API_KEY` 未填、填错、或账户欠费
- **处理**：检查 `.env`；到 [platform.deepseek.com](https://platform.deepseek.com) 确认 key 有效与余额。改完 `.env` 重启 backend 生效

## 分析阶段反复失败（LLM_RATE_LIMIT / LLM_TIMEOUT / LLM_INVALID_JSON）

- 限流与超时是 `retryable`，任务页点「重试」会从失败点续跑（不会重新解析 PDF）
- `LLM_INVALID_JSON` 表示模型输出无法修复为合法 JSON，重试通常会换一批采样结果；持续失败可切换 `DEEPSEEK_MODEL=deepseek-v4-pro` 或调低并发（默认已=1）

## library.csv 被占用 / 导出失败

- **原因**：library.csv 正被 Excel / Numbers 打开（macOS 文件锁）
- **处理**：关闭表格软件后重试。目录写入是原子的，失败不会产生半个文件

## import paperlens 失败（UF_HIDDEN .pth 坑）

- **现象**：`uv sync` 后 `python -c "import paperlens"` 报 ModuleNotFoundError
- **原因**：uv 重建 editable 安装时，macOS 给 `_editable_impl_paperlens.pth` 打上 UF_HIDDEN 文件标志，Python 解释器跳过隐藏文件
- **处理**（`scripts/dev.sh` 已自动做）：

```bash
chflags nohidden backend/.venv/lib/python*/site-packages/_editable_impl_paperlens.pth
# 兜底：PYTHONPATH=src uvicorn paperlens.main:app ...
```

## 扫描版 PDF 解析效果差

- MinerU 对扫描件走 OCR，准确率取决于扫描质量；纯图片型 PDF（无文本层）的表格/公式识别可能出错
- 建议：优先找文本版 PDF（arXiv 原始文件）；扫描件可适当降低对表格结果的预期，分析阶段的 evidence 校验会兜底明显的编造

## 前端打不开 / 页面一直「检测中…」

- 确认 backend 在跑：`curl http://127.0.0.1:8200/api/health`
- 经 `127.0.0.1` 与 `localhost` 混用时 dev chunk 可能被拦：`next.config.ts` 已配置 `allowedDevOrigins`，如改了端口需同步
- 端口被占：`BACKEND_PORT=8300 FRONTEND_PORT=3100 ./scripts/dev.sh`

## 任务显示「已中断」（INTERRUPTED）

- **原因**：backend 在任务运行中被重启/崩溃，启动恢复把未完成任务标记为 INTERRUPTED
- **处理**：任务页点「重试」，从断点续跑
