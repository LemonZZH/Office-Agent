# Office-Agent v0.4.0 发布说明（Release Notes）

> **发布日期**：`2026-12-16`  
> **核心主题**：将 Office-Agent Chatroom Studio 从“可观测 ReAct 工作台”升级为 **生产级可恢复 Agent 状态机**，正式落地 **工作区产物版本快照 / 语义 Diff / 一键非破坏性回滚**、**HITL 大纲先审断点暂停与恢复（Interrupt & Resume）**、**后台解耦 RunManager 与 `Last-Event-ID` 断线续流 SSE**，并同步完成 **GitHub Actions 全栈 CI（122 项回归 + 前端编译 + 6 项 Eval 门禁）** 与 **README 实机预览画廊**。

---

## 一、v0.4.0 核心亮点

### 1. 工作区产物版本快照、语义 Diff 与一键非破坏性回滚
- **自动不可变 IR 快照（`backend/templates/versioning.py`）**：每当 `build_and_render_artifact` 通过确定性 QA 校验后，自动将当前工作区的权威 IR 源文件（`artifact.json`、`deck-spec.json` / `document.json` / `workbook.json`、`outline.md`、`theme.js`、`anim.json` 等）原子快照到隐藏目录 `<workspace>/.versions/v{N}/` 并更新 `.versions/index.json`（不污染工作区文件列表）。
- **结构化语义 Diff 与非破坏性回滚**：提供 `create_version_snapshot`、`list_versions`、`diff_versions` 与 `restore_version_snapshot` 四大原语，按格式输出结构级变更摘要（如 PPTX 逐页增删改、DOCX 章节与图表/图示变化、XLSX 工作表与公式变化）+ 统一文本 Diff；回滚操作会自动将目标版本重新编译构建并落盘为全新递增版本号 `v{N+1}`，完整保留全部审计历史。
- **REST API 与前端 Workbench「版本 Versions」页签**：新增 `GET /api/sessions/{id}/versions`、`GET /api/sessions/{id}/versions/diff` 与 `POST /api/sessions/{id}/versions/{version}/rollback`，右侧工作台扩展至 4 个页签，新增 **「版本 Versions」** 面板，支持一键对比任意两版语义差异并回退。

### 2. HITL 大纲先审断点审批（Interrupt & Resume State Machine）
- **SQLite 持久化检查点（`pending_checkpoints`，全库升至 7 张表）**：在 `backend/memory/store.py` 新增 `pending_checkpoints` 表，完整保存暂停时的会话上下文、大纲结构与执行状态，支持服务重启后继续恢复。
- **第 15 类 SSE 事件 `approval_required` 与恢复接口**：`POST /api/sessions/{id}/chat` 支持 `require_outline_approval` 开关；当 Agent 完成 `write_outline` 后自动挂起循环、写入检查点并发射 `approval_required` 事件；前端确认或修改后，通过 `POST /api/sessions/{id}/runs/{run_id}/resume` 触发 `resume_agent_turn` 无缝续跑后续编排、构建与 QA 渲染闭环。
- **内联可编辑大纲审批卡**：前端 Composer 新增 **「大纲先审」** 切换按钮，暂停时在 `ProcessTimeline.tsx` 内联渲染可交互编辑的 **`OutlineApprovalCard`**，用户可直接增删或改写大纲条目后一键确认继续生成，彻底杜绝“跑完 25 秒才发现大纲方向偏了”的返工浪费。

### 3. 后台解耦 `RunManager` 与 `Last-Event-ID` 断线续流 SSE
- **独立生命周期的后台任务引擎（`backend/agent/run_manager.py`）**：将 ReAct 生成循环从 HTTP 请求连接中彻底解耦至后台 `asyncio.Task`，并为每个事件分配 1-based 单调递增序号 `id: <seq>` 写入内存环形缓冲——客户端断开连接、刷新浏览器或切换会话均不会中止正在进行的文档编译与 LibreOffice 渲染。
- **断线精准补放与跨重启恢复**：
  - `GET /api/runs/{run_id}/events?after_seq=0`（同时兼容标准 `Last-Event-ID` 请求头）先按序补放缺失事件，再无缝衔接实时事件流直至终态（`run_complete` / `approval_required` / `error`）；
  - `GET /api/sessions/{id}/active-run` 同时联合检索内存活跃 Run 与 SQLite `pending_checkpoints`，确保未完成任务与挂起待审批检查点即使跨越服务重启也可精确恢复；
  - 前端 `App.tsx` 在会话加载或页面刷新时自动探测活跃 Run 并静默续接 SSE 流。

### 4. GitHub Actions 全栈 CI 升级与 README 实机预览画廊
- **全栈自动化 CI（`.github/workflows/ci.yml`）**：
  - 既有 `portable` 作业新增 `python3 -m pip install -r backend/requirements.txt`，确保全部 **122 项**回归测试（含 FastAPI Studio / HITL / Versioning / RunManager / MCP / RAG 测试）在 GitHub Actions 100% 实跑通过；
  - 新增独立作业 **`studio-frontend-eval`**：自动执行前端依赖安装、TypeScript 零错误校验（`tsc --noEmit`）与 Vite 生产打包，随后在完整 LibreOffice + Poppler + Noto CJK 环境下运行 6 项 Studio Agent Eval（`npm run eval:studio`），并强断言 `benchmarks/reports/latest-eval.json` 中 `aggregate.pass_rate == 1.0`。
- **README 实机预览画廊与架构/面试文档同步**：在 `README.md` 新增 6 图实机预览画廊（Studio 实时聊天室、14 套模板库、启动欢迎页、Word 柱状图与 KPI 报告页、Word 分层架构图页、Excel 跨表绿字公式与双图看板页），并同步升级架构精读指南与面试指南（新增问题 8：HITL 断点 + 版本回滚 + 断线续流）。

---

## 二、实测验证指标（Verified Metrics）

| 验证维度 | 实测结果 | 说明与出处 |
|---|---:|---|
| **全量自动化回归测试（`npm test`）** | **122 / 122 PASS (`OK`)** | 86 项核心办公与分发回归 + 36 项 Studio / 上下文治理 / 三格式 / RAG / 视觉审查官 / MCP / HITL / 版本回滚 / 断线续流测试 |
| **前端类型检查与生产构建** | **0 errors** | `frontend/`: `npx tsc --noEmit && npm run build` 通过 |
| **便携技能分发回归（`test_distribution.py`）** | **15 / 15 PASS** | 零私有状态泄漏、跨目录安装与校验完整通过 |
| **自动化 Agent Eval（`npm run eval:studio`）** | **6 / 6 (100.0%) PASS** | `benchmarks/reports/latest-eval.json`（`pass_rate == 1.0`，RAG 省 67.4% Token，红线压缩降 56.4%，Excel 自修复 100%） |
| **SSE 语义事件 / SQLite 核心表 / 工具规模** | **15 类 SSE · 7 张表 · 16 工具** | 新增 `approval_required` SSE 与 `pending_checkpoints` 表 |

### 快速复现验证

```bash
# 1. 安装核心、Studio 后端与前端依赖
npm ci
python3 -m pip install -r requirements.txt -r backend/requirements.txt
npm ci --prefix frontend

# 2. 运行全量 122 项自动化回归与前端类型/构建检查
npm test
npm --prefix frontend exec tsc -- --noEmit && npm --prefix frontend run build

# 3. 运行 6 项 Studio Agent 自动化评测
npm run eval:studio
```

---

## 三、相关文档与延伸阅读

- [项目总览与实机预览画廊](../README.md)
- [Office-Agent 工程架构精读指南（含 4.7 节状态机详解）](agent-architecture-guide.md)
- [上下文压缩、记忆稳定性与 Token 经济性工程实践指南（含问题 8 面试回答框架）](context-memory-token-engineering.md)
- [v0.3.0 发布说明（三形态架构、本地 RAG、Visual Critic 与 MCP Server）](RELEASE_NOTES_v0.3.0.md)
- [MCP Server 集成指南](mcp-server-guide.md)
- [最新自动化评测报告](../benchmarks/reports/latest-eval.md)
