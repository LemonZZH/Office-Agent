# Office-Agent v0.5.0 发布说明（Release Notes）

> **发布日期**：`2026-12-17`  
> **核心主题**：开源分发与生产加固。新增 **Docker 一键部署**、**完整英文 README**，并把 Studio 从“可恢复”推进到“更抗造、更可控”：**模型输出 JSON 护栏**、**`429`/`5xx` 退避重试**、**真·取消 + TTL**、**`@Slide N` / `@Sheet` 定向改稿**、**自带企业 `.pptx` 主题提取**。

---

## 一、v0.5.0 核心亮点

### 1. Docker 一键部署
- 新增 [`Dockerfile`](../Dockerfile)（多阶段）：阶段 1 使用 `node:22-slim` 执行 `npm ci && npm run build` 产出前端静态资源；阶段 2 基于 `python:3.12-slim`，复制 Node 22 二进制（仅复制 `node` 与 `npm`，不覆盖 Python），并安装 LibreOffice（Impress / Writer / Calc）、Poppler、`fonts-noto-cjk` 与 fontconfig，再安装 Node 与 Python 依赖。
- 新增 [`docker-compose.yml`](../docker-compose.yml)：服务 `office-agent-studio`，端口 `8787:8787`；`.env` 为可选（`required: false`），透传 `DEEPSEEK_API_KEY`、`LLM_PROVIDER`、`LLM_BASE_URL`、`LLM_MODEL`、`LLM_REASONER_MODEL`、`VISION_*`；`./memory` 与 `./decks` 以卷挂载持久化；`restart: unless-stopped`。
- 容器内以 `STUDIO_HOST=0.0.0.0`、`STUDIO_PORT=8787` 启动 `python3 -m backend.main`（与 `backend/config.py` 实际读取的环境变量一致），并配置基于 `/api/health` 的 `HEALTHCHECK`。
- 新增 [`.dockerignore`](../.dockerignore)，排除 `.git`、`node_modules`、`frontend/dist`、`memory`、`decks`、`.env` 等，避免把个人数据与密钥打进镜像。

```bash
cp .env.example .env   # 可选：填入 DEEPSEEK_API_KEY；不填则零 Key 本地演示模式
docker compose up --build
# 打开 http://127.0.0.1:8787
```

### 2. 模型输出 JSON 护栏与 `429` / `5xx` 退避重试
- 模型返回的工具调用参数先经 `backend/agent/guardrails.py` 做 JSON 修复与按工具 Schema 的参数校验；无法修复时把明确错误回流给 ReAct 循环让模型重试，而不是中断整轮生成。
- 对 `429 / 500 / 502 / 503 / 504`、超时与连接错误做带抖动的指数退避重试（优先遵循 `Retry-After`，上限 30 秒；仅在尚未产出任何流式分片时重试）；其余 `4xx` 配置类错误不重试，直接给出可读提示。

### 3. 真·取消 + TTL
- 前端「停止」按钮调用 `POST /api/runs/{run_id}/cancel`，后端取消后台 Run，真正停止 DeepSeek 流式调用与 LibreOffice 构建，并推送第 16 类 SSE 事件 **`run_cancelled`**（`{ run_id, reason? }`）；聊天内显示「已中止本次生成」。
- 已结束（完成 / 出错 / 取消）Run 的事件缓冲默认保留 30 分钟（`DEFAULT_RUN_TTL_SECONDS = 1800`）后回收并限制总数，避免长期运行后内存持续增长。

### 4. `@Slide N` / `@Sheet: 名称` 定向改稿
- 幻灯片预览（Workbench 与聊天内嵌卡片）提供「定向修改此页」，工作表预览提供「定向修改此表」；Composer 显示可移除的目标标签，输入框提示“针对当前锚定的 Slide 4 输入修改要求...”。
- 请求体携带 `pinned_target`：`{ kind: 'slide' | 'section' | 'sheet', index?, name?, label }`，Agent 将改动锁定在被锚定的页或表，发送后自动清除锚点。

### 5. 自带企业 `.pptx` / 参考图主题提取
- 上传 `.pptx` 时解析主题色与字体（`pptx_theme_hint`），参考图沿用 `palette_hint`；文件卡片上的「提取为模板」调用 `POST /api/templates/from-file`（`{ session_id, filename, name, description? }`），沉淀为可复用的自定义模板。

### 6. 英文 README 与文档同步
- [`README.en.md`](../README.en.md) 与中文 `README.md` 在结构与能力上对齐到 `v0.5.0`（三种形态、Docker、预览画廊、三格式对称、上下文工程、HITL、版本回滚、生产加固与诚实验证边界）。
- 同步更新 [Agent 架构精读指南](agent-architecture-guide.md)（新增 4.8 节，SSE 增至 16 类，REST 速查表新增取消与模板提取端点）。

---

## 二、验证说明（诚实边界）

| 验证维度 | 说明 |
|---|---|
| **全量回归** | **`141 / 141` 项回归全部通过**（`86` 项核心技能与分发回归 + `55` 项 Studio 端到端测试，含 19 项 `v0.5.0` 新增护栏/重试/取消/TTL/定向改稿/企业模板提色测试）。 |
| **便携技能分发** | `python3 -m unittest tests/test_distribution.py -v`（15 项）。 |
| **前端** | `cd frontend && npx tsc --noEmit && npm run build`。 |
| **Docker** | 提供 `Dockerfile` / `docker-compose.yml`；已在单台宿主（macOS Docker Desktop，linux/arm64）完成镜像构建与冒烟：容器 `healthy`，`/api/health` 的 doctor 显示 Node / pptxgenjs / LibreOffice / Poppler 就绪、前端页面正常托管；未做其他平台 / CPU 架构的验证与性能基准。容器默认以 root 运行，以避免卷挂载权限问题；公网暴露请自行加反向代理与鉴权（Studio 本身不含用户认证）。 |
| **自动化 Eval** | `npm run eval:studio`（`--provider demo` 确定性基线）；`--provider live` 需自备真实 API Key。 |

### 快速复现

```bash
npm ci
python3 -m pip install -r requirements.txt -r backend/requirements.txt
npm ci --prefix frontend
npm test
npm --prefix frontend exec tsc -- --noEmit && npm --prefix frontend run build
npm run eval:studio
```

---

## 三、相关文档与延伸阅读

- [项目总览（中文）](../README.md) · [Project overview (English)](../README.en.md)
- [Office-Agent 工程架构精读指南（含 4.8 节生产加固）](agent-architecture-guide.md)
- [v0.4.0 发布说明（HITL、版本回滚、断线续流）](RELEASE_NOTES_v0.4.0.md)
- [v0.3.0 发布说明](RELEASE_NOTES_v0.3.0.md)
- [MCP Server 集成指南](mcp-server-guide.md)
- [上下文压缩、记忆稳定性与 Token 经济性指南](context-memory-token-engineering.md)
- [最新自动化评测报告](../benchmarks/reports/latest-eval.md)
