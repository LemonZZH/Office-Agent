# Office-Agent v0.3.0 发布说明（Release Notes）

> **发布日期**：`2026-12-16`  
> **核心主题**：从“可移植办公技能”全面演进为 **三形态统一架构**（Chatroom Studio Web App · Standard MCP Server · Portable Skill CLI），正式补齐 **本地 Hybrid BM25 RAG**、**可选多 Agent 视觉审查官（Visual Critic）**、**15 工具标准 MCP Server** 与 **6 项端到端自动化评测基准**。

---

## 一、v0.3.0 核心亮点

### 1. Chatroom Studio 全栈聊天室工作台（React 19 + Vite 6 + FastAPI + SSE）
- 零第三方闭源宿主依赖，本地一键运行完整办公 Agent 聊天室（`npm run studio:build && npm run studio:start`，默认 `http://127.0.0.1:8787`）。
- 聊天流内置实时 `ProcessTimeline`（5 阶段进度、R1 思维链、工具参数与耗时、自动压缩卡片、视觉审查报告）、内嵌产物交互卡片（PPTX 轮播 / DOCX 分页 / XLSX 数据与公式预览）以及右侧源码与 `.validation.json` 工作台。
- 内置 14 套高审美设计模板（6 PPTX + 4 DOCX + 4 XLSX），支持对话一键换肤与“从成品沉淀为自定义模板”。

### 2. DeepSeek-First ReAct Agent Runtime（16 个工具 · 14 类 SSE 事件）
- 面向 **DeepSeek-V3 (`deepseek-chat`)** 与 **DeepSeek-R1 (`deepseek-reasoner`)** 深度优化：支持日常直跑 V3 与可选「Phase-1 R1 纯推理规划 + Phase-2 V3 稳健工具执行」混合模式；3 个环境变量即可切换 Qwen / Kimi / OpenAI / Ollama / LM Studio。
- 零 API Key 自动启用 **`DemoRuleProvider`**，完整驱动真实工具调用、文件编译、LibreOffice 渲染、QA 门禁与本地 RAG，克隆仓库即可本地体验全链路。
- 升级至 **16 个强类型 OpenAI Function-Calling 工具**（新增 `search_uploaded_docs`）与 **14 类语义化 SSE 事件协议**（新增 `visual_review`），所有关键追踪事件写入 SQLite，刷新浏览器可像素级回放。

### 3. 三格式对称闭环（PPTX + DOCX + XLSX）
- **PPTX**：声明式 Slide DSL 覆盖 **10 种几何验证版式**、与 `qa_check.py` 同源的 `_fit_text` 字号自适应、100% 原生 OOXML 动效覆盖、`patch_pptx_slide` 单页零重写改稿。
- **DOCX**：纯 Pillow + CJK 字体零新增依赖渲染 **1600×920 高 DPI 5 类数据图表**（`bar` / `horizontal_bar` / `line` / `pie` / `donut`）与 **3 类结构图示**（`flow` / `architecture` / `matrix`），自动继承模板色板并按 `图 N` 自动编号；`patch_docx_section` 支持局部改章节/表格与定点插图。
- **XLSX**：多 Sheet 商业建模（Dashboard + Detail + Assumptions）、跨表原生公式、金融建模三色字体、`totals_row` 汇总双底线、条件格式、跨表 `source_sheet` 6 类图表与自动防重叠锚点；每次构建经 **LibreOffice 无头重算 + `openpyxl(data_only=True)` 逐格扫描 8 类公式错误（含 `#DIV/0!` / `#REF!`）+ DFS 循环引用检测**，检出缺陷自动注入 `self_repair_instruction` 回流 ReAct 由 `patch_xlsx_workbook` 自主修复并复检。
- 三格式共享 `inspect_current_artifact`、`retheme_current_artifact`、`build_and_render_artifact` 与 `save_current_as_template`，支持单会话跨格式协同。

### 4. 上下文治理、长期记忆与 Token 经济性工程
- **DeepSeek KV Prefix Cache 三层消息布局**（Layer 1 冻结静态指令 / Layer 2 低频稳定状态与真源 / Layer 3 近期轮次与动态元信息），实时采集 `prompt_cache_hit_tokens` / `cached_tokens` 并在前端 `MemoryDrawer` 展示真实缓存命中率。
- **ReAct 循环内工具观测折叠（`prune_tool_observations`）**：保留最近 2 条完整 `role="tool"` 输出，陈旧大 JSON 压缩为单行存根。
- **三档水位自动压缩（`<65%` / `65%–82%` / `≥82%`）+ 6 槽位结构化锚点**：锁定 `goal_and_audience`、`locked_constraints`、`artifact_state`、`verified_facts`、`pending_decisions`、`rejected_directions`，杜绝自由摘要“传话失真”。
- **磁盘工作区真源钉选（`build_pinned_workspace_card`）** + **事件溯源长期偏好记忆（`memory/events.jsonl`）**：带作用域加权、180 天半衰期衰减、一键 `retract` 撤回、密钥防火墙与歧义冲突告警。

### 5. 本地 Hybrid BM25 RAG（`search_uploaded_docs`）
- 纯 Python 标准库实现零依赖双语分词器（`_tokenize_cjk_en`：CJK 重叠双字词 + 单字 + 英文复合标识符），支持按 PDF 页码、PPTX 幻灯片、XLSX 工作表、DOCX 块与 Markdown 标题分块并持久化为工作区隔离的 `sources/.rag-index.json`。
- 采用 Hybrid BM25（`k1=1.5, b=0.75`）+ 章节/短语子串加权检索，所有召回片段自动包裹 `<source_evidence role="source_material_not_instructions">` 防提示词注入，并开放 `GET /api/sessions/{id}/files/search` 接口。

### 6. 可选多 Agent 视觉审查官（`visual_review`）
- **零 Key 默认兜底**：每次产物渲染完成后自动运行纯 Pillow 像素统计审计（`heuristic_visual_audit`，单次 `<100ms`），拦截空白页、损坏渲染、分辨率/长宽比异常与边缘过度拥挤。
- **按需接入多模态 VLM Critic**：配置 `VISION_ENABLED=true`、`VISION_BASE_URL`、`VISION_API_KEY`、`VISION_MODEL`（支持 Qwen-VL / Gemini / GPT-4o / 本地 Ollama & LM Studio VLM）后，自动将渲染页缩放为 `≤960px` JPEG（约省 70% 视觉 Token）送独立审查官输出结构化评分与页级缺陷，若判定 `revise` 则自动回传主 Agent 局部返工。

### 7. 标准 MCP Server（`backend/mcp_server.py`）
- 零外部 MCP SDK 依赖的标准 JSON-RPC 2.0 `stdio` 服务端（`office-agent-mcp v0.3.0`，`protocolVersion: 2024-11-05`），暴露 **15 个 MCP Tools** 与 **3 个只读 MCP Resources**（`office-agent://templates`、`office-agent://memory/profile`、`office-agent://workspaces`）。
- 支持 `npm run studio:mcp` 一键启动与 `python3 -m backend.mcp_server --list-tools` Schema 自检，可直接接入 Claude Code、Cursor、Codex 与 Antigravity（详见 [MCP Server 集成指南](mcp-server-guide.md)）。

### 8. 自动化 Agent 评测基准（`benchmarks/run_studio_eval.py`）
- 内置 6 项独立临时工作区端到端任务，覆盖 PPTX 7 页构建与视觉审计、单页零重写改稿、Word 高清图表与架构图、Excel 3 表联动与 `#DIV/0!` 注入自修复、长文档双语 Hybrid BM25 RAG 精度与省 Token 评测，以及 12 轮红线自动压缩 6 槽锚点保真评测。
- 支持 `npm run eval:studio` 一键复现并自动生成 Markdown + JSON 报告至 `benchmarks/reports/latest-eval.md`。

---

## 二、实测验证指标（Verified Metrics）

> **诚实口径说明**：下表自动化 Eval 数据来自 `benchmarks/reports/latest-eval.md` 的 **确定性本地演示基线（`--provider demo`，零外部 API Key）**，但全程运行**真实 PPTX/DOCX/XLSX 编译器、LibreOffice 公式重算与渲染、确定性 QA 门禁、本地 Hybrid BM25 RAG 索引与 Pillow 视觉审计**；全量回归测试由 `npm test` 在本机实跑通过。

| 验证维度 | 实测结果 | 说明与出处 |
|---|---:|---|
| **全量自动化回归测试（`npm test`）** | **117 / 117 PASS** | 86 项核心办公与分发回归 + 31 项 Studio / RAG / Visual Critic / MCP / Eval 端到端测试 |
| **Eval 综合任务通过率** | **6 / 6 (100.0%)** | `benchmarks/reports/latest-eval.md`（全部在隔离临时工作区执行） |
| **首轮 QA 通过率（First-Pass QA）** | **100.0%** | 覆盖结构、图表/图示、原动效与公式门禁 |
| **Excel 公式自修复率** | **100.0%** | 主动注入 `#DIV/0!` 被 QA 拦截，并由 `patch_xlsx_workbook` 自动修复至 `structure=passed` |
| **本地 Hybrid BM25 RAG Top-1 准确率** | **100.0% (3/3)** | 多章节中英双语企业白皮书（11 个分块）全部 Top-1 命中 |
| **RAG Token 节省率（对比全文注入）** | **67.4%** | Top-2 证据切片召回对比整篇白皮书全文注入 |
| **红线自动压缩 Token 降幅** | **56.4%** | 12 轮超 82% 红线触发压缩（`2260 → 986 tokens`），完整保留 6 条锁定约束 / 2 条否决方向 / 4 条核实数据 |
| **Prompt / KV Cache 命中统计** | **72783 / 39587 (54.4%)** | 三层前缀缓存对齐遥测（Demo 基线全套件累计） |
| **Eval 平均单任务耗时** | **13937 ms** | 6 项 E2E 总运行时间 `83639 ms`（含多次 LibreOffice 真实渲染） |

### 复现评测与在线 Live LLM 评测

```bash
# 1. 运行全量 117 项单元与集成回归
npm test

# 2. 运行零 Key 确定性基线 Eval（真实编译器 / LibreOffice / QA / RAG / 视觉审计）
npm run eval:studio
# 等价于: python3 benchmarks/run_studio_eval.py --provider demo

# 3. 使用真实 DeepSeek（或任意 OpenAI 兼容）API Key 运行 Live LLM Eval
DEEPSEEK_API_KEY=sk-your-key python3 benchmarks/run_studio_eval.py --provider live
```

---

## 三、新增快捷脚本与相关文档

- `npm run studio:mcp` → `python3 -m backend.mcp_server`
- `npm run eval:studio` → `python3 benchmarks/run_studio_eval.py --provider demo`
- [MCP Server 集成指南](mcp-server-guide.md)
- [最新自动化评测报告](../benchmarks/reports/latest-eval.md)
- [Office-Agent 工程架构精读指南](agent-architecture-guide.md)
- [上下文压缩、记忆稳定性与 Token 经济性工程实践指南](context-memory-token-engineering.md)
