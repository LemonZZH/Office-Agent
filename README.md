# Office-Agent

**从真实产品资料，到专业可编辑的 PPTX / DOCX / XLSX —— 统一提供独立聊天室 Web Studio、标准 MCP Server 与可移植 Agent 技能包三种形态。**

[v0.5.0 发布说明](docs/RELEASE_NOTES_v0.5.0.md) · [v0.4.0 发布说明](docs/RELEASE_NOTES_v0.4.0.md) · [v0.3.0 发布说明](docs/RELEASE_NOTES_v0.3.0.md) · [MCP Server 集成指南](docs/mcp-server-guide.md) · [自动化评测报告](benchmarks/reports/latest-eval.md) · [Agent 架构精读指南](docs/agent-architecture-guide.md) · [省 Token / 自动压缩 / 记忆稳定深度指南](docs/context-memory-token-engineering.md) · [English](README.en.md) · [产品目标](docs/product-goal.md) · [宿主兼容](docs/compatibility.md) · [贡献](CONTRIBUTING.md)

面向售前、产品负责人与 AI Agent 工程师，把文档、产品能力和数据证据组织成可编辑、可追溯、通过自动化 QA 校验的 **PPTX、DOCX 和 XLSX**。PPT 重点是客户决策叙事与原生动效，DOCX 重点是结构化报告与来源，XLSX 重点是公式驱动的经营分析模板；三者都保留可继续改稿的源码工作区与来源记录。

`0.2.0-rc.1` 是公开版本候选。安装与路径适配不等于所有宿主实际运行通过；三名独立真人盲评、竞品偏好结果及原生放映均以实际记录为准。

---

## 三种使用形态（共享同一确定性办公引擎）

### 模式一：Office-Agent Chatroom Studio（独立全栈聊天室 Web 应用）

无需依赖第三方 IDE 或闭源宿主，本地即可启动完整的 **React 19 + FastAPI + SSE** 聊天室工作台，默认支持 **DeepSeek-V3 / R1**（可无缝切换 OpenAI / Qwen / Kimi / Ollama / LM Studio），**无 API Key 时自动启用全链路本地演示模式（Demo Mode）**，同样跑通真实 ReAct 工具调用、产物构建、QA 校验、本地 RAG 与 LibreOffice 渲染：

- **实时透明的 ReAct 过程流（16 个工具 · 16 类 SSE 事件）**：聊天室内实时展示 5 阶段计划清单、DeepSeek-R1 思维链、16 个结构化工具调用（含本地 Hybrid BM25 RAG `search_uploaded_docs`、三格式局部手术刀改稿 `patch_pptx_slide` / `patch_docx_section` / `patch_xlsx_workbook` 与跨格式结构检查 `inspect_current_artifact`）与耗时、16 类 SSE 事件流（含自动上下文压缩卡片、`visual_review` 视觉审查报告、`approval_required` HITL 大纲审批断点与 `run_cancelled` 取消通知）、结构大纲及构建渲染进度。
- **生产级可恢复 Agent 状态机（v0.4.0 新增）**：
  - **HITL 大纲先审（Interrupt & Resume）**：Composer 一键开启「大纲先审」（`require_outline_approval`）后，Agent 写完大纲自动触发第 15 类 SSE 事件 `approval_required` 并将检查点持久化到 SQLite `pending_checkpoints` 表；用户可直接在聊天流内联 `OutlineApprovalCard` 编辑增删大纲条目，再一键恢复生成；
  - **产物版本快照、语义 Diff 与一键回滚**：每次 QA 通过构建自动落盘 `.versions/v{N}/` 不可变 IR 快照，右侧工作台新增 **「版本 Versions」** 第 4 页签，支持查看版本列表、结构化语义 Diff 与非破坏性一键回滚；
  - **后台解耦 `RunManager` 与 `Last-Event-ID` 断线续流 SSE**：Agent 运行解耦至独立后台 `asyncio.Task` 并附带单调递增 `id: <seq>` 事件缓冲，生成途中刷新浏览器或切换会话不中断后台构建，重新打开自动重连续播全部事件与待审批检查点。
- **生产级加固与更顺手的改稿体验（v0.5.0 新增）**：
  - **模型输出 JSON 护栏 + 429/5xx 退避重试**：工具调用参数与模型 JSON 回复经防御式校验与修复，供应商临时性错误（`429` / `5xx`）自动退避重试，而不是直接让整轮生成失败；
  - **真·取消与 TTL**：点击「停止」调用 `POST /api/runs/{run_id}/cancel`，后端真正中止 DeepSeek 流与 LibreOffice 构建（不再只是断开浏览器连接）并推送第 16 类 SSE 事件 `run_cancelled`；已结束 Run 的事件缓冲保留 30 分钟 TTL 后回收；
  - **`@Slide N` / `@Sheet: 名称` 定向改稿**：在幻灯片或工作表预览上一键「定向修改此页 / 此表」，Composer 出现可移除的目标标签，请求携带 `pinned_target`，Agent 只改被锚定的那一页或那张表；
  - **自带企业 `.pptx` / 参考图主题提取**：上传 `.pptx`（主题色 / 字体）或参考图后可一键「提取为模板」（`POST /api/templates/from-file`），沉淀为可复用的自定义模板；
  - **Docker 一键部署**：`docker compose up --build` 即得内置 LibreOffice / Poppler / Noto CJK 字体的完整 Studio 环境。
- **统一三格式 Agent 闭环（PPTX + Word 图表/图示 + Excel 多表公式自修复）**：
  - **PPTX 演示文稿**：声明式 Slide DSL 覆盖 10 种几何验证版式、`_fit_text` 字号自适应、100% 原生 OOXML 动效覆盖与单页零重写改稿；
  - **Word 内置高 DPI 图表与结构图示**：零新增外部依赖纯 Pillow + CJK 字体 1600×920 渲染，内置 5 类数据图表（`bar` / `horizontal_bar` / `line` / `pie` / `donut`）与 3 类结构图示（`flow` / `architecture` / `matrix`），自动继承模板色板、按 `图 N` 自动编号并嵌入 `.docx`；
  - **Excel 多表建模、跨表公式、多图看板与报错自修复 QA**：支持 Dashboard + Detail + Assumptions 多 Sheet、`totals_row` 双底线、金融三色字体、条件格式与跨表 `source_sheet` 多图自动防重叠锚点；每次构建经 LibreOffice 无头重算后逐格扫描 `#REF!` / `#DIV/0!` 等 8 类公式错误 + DFS 循环引用，检出错误自动回流 ReAct 闭环由 Agent 自主修复并复检。
- **本地 Hybrid BM25 RAG + 可选多 Agent 视觉审查官**：
  - **本地双语 RAG（`search_uploaded_docs`）**：纯 Python 标准库双语 CJK+EN 分词与工作区隔离索引，实测 Top-1 准确率 **100.0%**，对比全文注入节省 **67.4% Token**，并强制 `<source_evidence>` 防注入隔离；
  - **可选视觉审查官（`visual_review`）**：零 Key 默认运行 `<100ms` Pillow 像素启发式审计（拦截空白页/分辨率异常/边缘拥挤）；配置 `VISION_ENABLED=true` 与任意多模态 VLM（Qwen-VL / Gemini / GPT-4o / Ollama VLM）后自动启用独立视觉审查官并在 `verdict="revise"` 时回流自动返工。
- **Token 经济性与自动上下文压缩引擎**：三层消息布局对齐 DeepSeek KV Prefix Cache（实时采集 `prompt_cache_hit_tokens`）、ReAct 循环内工具观测折叠、动态模板与 16 工具对称 Schema 裁剪、三档水位（`65%` 软裁剪 / `82%` 自动结构化压缩，12 轮红线实测降幅 **56.4%**）+ 6 槽位工作记忆锚点 + 磁盘工作区真源钉选（Pinned Ground Truth），并在 `MemoryDrawer` 透明可观测。
- **在线交互预览 + 源码工作台 + 14 套内置模板**：聊天内直接轮播预览真实渲染的 PPTX 幻灯片、DOCX 分页与 XLSX 交互数据表/公式；右侧一键展开源码与 `.validation.json` 质检报告；支持对话一键换肤与自定义模板沉淀。
- **多格式资料拖拽上传 + 双层抗漂移记忆**：支持 `.docx` / `.xlsx` / `.xlsm` / `.pptx` / `.pdf` / `.md` / `.txt` / `.csv` / `.json` 及参考图片（自动提色）；SQLite 短期窗口/压缩审计/Token 遥测 + 可撤回、带作用域隔离与冲突告警的事件溯源长期偏好记忆。

**方式 A：Docker 一键启动（推荐，镜像内置 LibreOffice / Poppler / Noto CJK 字体 / Node 22）**：

```bash
git clone https://github.com/LemonZZH/Office-Agent.git && cd Office-Agent
cp .env.example .env   # 可选：填入 DEEPSEEK_API_KEY；跳过则以零 Key 本地演示模式运行
docker compose up --build
# 浏览器打开 http://127.0.0.1:8787
```

`./memory`（SQLite、设置、自定义模板）与 `./decks`（工作区与产物）以卷挂载到宿主机，重建镜像不丢数据。容器内服务固定绑定 `STUDIO_HOST=0.0.0.0`（不受 `.env` 中 `127.0.0.1` 影响），并提供 `/api/health` 健康检查。

**方式 B：源码 3 步启动 Chatroom Studio**：

```bash
# 1. 安装核心与 Studio 后端依赖（Node 依赖 + Python 依赖）
npm ci
python3 -m pip install -r requirements.txt -r backend/requirements.txt

# 2. 构建前端静态资源（或开发时使用 npm run studio:dev:frontend）
npm run studio:build

# 3. 可选：配置 DeepSeek API Key（跳过此步则自动以零 Key 本地演示模式运行）
cp .env.example .env
# 在 .env 中填入 DEEPSEEK_API_KEY=...，也可启动后在界面左下角「模型设置」中配置

# 启动 Studio 服务，浏览器打开 http://127.0.0.1:8787
npm run studio:start
```

> 想深入了解「怎么把 Office 工具做成真正的 Agent 项目」、三格式对称闭环、16 类 SSE 协议、16 个工具、HITL 断点审批、版本回滚、断线续流 RunManager、本地 RAG 与视觉审查官？请阅读 **[Agent 工程架构精读指南（docs/agent-architecture-guide.md）](docs/agent-architecture-guide.md)**。
>
> 想系统掌握 **怎么省 Token、怎么自动压缩长上下文、多轮会话怎么保持记忆稳定、HITL 暂停恢复与断线续流怎么设计**（含 8 道高频技术面试回答框架与 Eval 实测数据）？请阅读 **[上下文压缩、记忆稳定性与 Token 经济性工程实践指南（docs/context-memory-token-engineering.md）](docs/context-memory-token-engineering.md)**。

#### Studio 实机预览画廊

| Studio 实时 ReAct 聊天室 & 工作台 | 14 套三格式视觉模板库 | Studio 启动欢迎页 |
|---|---|---|
| ![Studio 实时 ReAct 聊天室与工作台](docs/previews/studio/studio-chat-live.jpg) | ![14 套视觉模板库](docs/previews/studio/studio-templates.jpg) | ![Studio 启动欢迎页](docs/previews/studio/studio-welcome.jpg) |

| Word 高管报告（内置高 DPI 柱状图 + KPI 表） | Word 分层架构图 + 来源标注 | Excel 多表看板（跨表绿字公式 + 双图表） |
|---|---|---|
| ![Word 内置柱状图与 KPI 表格](docs/previews/studio/docx-chart-page.jpg) | ![Word 内置分层架构图](docs/previews/studio/docx-arch-page.jpg) | ![Excel 多表公式与双图看板](docs/previews/studio/xlsx-dashboard-page.jpg) |

### 模式二：Standard MCP Server（标准 MCP 协议服务端 · `office-agent-mcp`）

内置零外部 MCP SDK 依赖的标准 **JSON-RPC 2.0 `stdio` MCP Server**（[`backend/mcp_server.py`](backend/mcp_server.py)，`protocolVersion: 2024-11-05`），直接向 **Claude Code、Cursor、Codex、Antigravity** 等支持 MCP 的客户端暴露 **15 个 MCP Tools**（模板/记忆/文件摄入/双语 BM25 RAG/三格式生成与局部手术刀改稿/换肤/检查/QA 构建与模板保存）与 **3 个只读 MCP Resources**（`office-agent://templates`、`office-agent://memory/profile`、`office-agent://workspaces`）：

```bash
# 打印全部 15 个 MCP Tools 的 JSON Schema
python3 -m backend.mcp_server --list-tools

# 启动标准 MCP stdio 服务
npm run studio:mcp
```

完整客户端开箱 JSON / TOML 配置与 15 工具参数速查表见 **[MCP Server 集成指南（docs/mcp-server-guide.md）](docs/mcp-server-guide.md)**。

### 模式三：Portable Agent Skill & CLI（可移植技能包）

核心技能采用标准 `SKILL.md` 与独立脚本，可直接安装到 **Codex、Claude Code、Cursor、Gemini CLI、OpenCode、ZCode、TRAE、Qoder、CodeBuddy** 等宿主，或作为纯命令行构建工具独立使用（详见下方「[安装到国内外 Agent](#安装到国内外-agent)」与「[使用与验证](#使用与验证)」）。

---

## 三类客户方案

| 企业软件：Grafana | 工业产品：Arduino Opta | 专业服务：AWS Well-Architected |
|---|---|---|
| ![Grafana](examples/customer-solutions/grafana-observability/preview/slide-01.png) | ![Opta](examples/customer-solutions/arduino-opta/preview/slide-01.png) | ![AWS服务](examples/customer-solutions/aws-well-architected-review/preview/slide-01.png) |

[公开资料、源码与成品](examples/customer-solutions/)：三份各 10 页，事实来自各产品官方文档；客户情境和原生图示明确标注为演示。每份保留逐页来源、动效规划、演讲备注及两轮改稿记录。没有把虚构的 ROI、客户或性能测试当成证据。

## 交付什么

- **客户决策叙事**：连接客户问题、产品价值、证据、落地条件和下一步，避免按产品功能目录逐页搬运。
- **按内容完成设计**：六套内容场景色板；每份 PPT 一套背景，构建时再次检查底色和背景素材是否漂移，图文比例、流程和比较布局随信息改变。用户品牌与参考优先。
- **能讲解的动效**：分组进入、流程推进、比较揭晓；点击节点与备注同步。切换和装饰运动不能代替内容编排。
- **可继续工作的文件**：原生可编辑文字、形状、图示与数据图表；截图保留原图，源码工作区可重建。来源限制与假设显式记录。
- **实际质量检查**：构建、动画引用与覆盖、布局启发式检查、渲染和视觉审查分开执行；输出验证报告包含文件哈希。

## 三类 Office 产物

| 产物 | 工作区声明式 IR 与核心引擎 | 手术刀局部改稿与确定性 QA | 适用场景 |
|---|---|---|---|
| **PPTX** | `deck-spec.json`、`outline.md`、`theme.js`、`build.js`、`anim.json` | `patch_pptx_slide`；背景漂移、100% 原生动效覆盖、`qa_check.py` 几何溢出检查 | 客户方案、发布会、汇报和路演 |
| **DOCX** | `document.json`、`build_docx.py`、`make_chart.py`（1600×920 高清图） | `patch_docx_section`（改章节/表格、定点插 5 类图表与 3 类架构/流程图）；自动图注编号与结构验证 | 结构化方案、带图分析报告、技术文档与纪要 |
| **XLSX** | `workbook.json`、`build_xlsx.py`（多 Sheet + 跨表公式 + 多图） | `patch_xlsx_workbook`（增删表、改公式、补图表）；LibreOffice 重算后 8 类公式错误扫描 + DFS 循环引用检测 + 自动自修复 | 多表经营看板、财务模型、预算与销售预测 |

DOCX 内置零依赖高 DPI 图表/图示引擎（`make_chart.py`），自动继承模板色板生成可编辑标题层级、封面元信息、目录、指标网格、表格、高清数据图表与架构流程图；XLSX 支持多 Sheet 建模、金融三色字体、汇总双底线、条件格式、跨表公式与跨表图表，并在可用时通过 LibreOffice 无头重算执行真实公式求值错误扫描与静态渲染。三类格式均可借助 `inspect_current_artifact` 实现单会话跨文档协同（如“Excel 经营表 → 带图 Word 分析报告 / 高管 PPT”）。

现有汇报、路演、高端、动效和亲和模板保留在 [examples](examples/)。它们是构建与样式样例，不冒充独立真人评测。

## 安装到国内外 Agent

要求宿主能读取技能、读写本地文件并执行命令。核心采用 `SKILL.md`，不绑定宿主或模型；配置入口覆盖 Codex、Claude Code、Cursor、Gemini CLI、OpenCode、ZCode、TRAE、Qoder、CodeBuddy，并提供其他 Agent 的通用技能目录入口。具体目录、差异与验证级别见[兼容表](docs/compatibility.md)。

```bash
git clone https://github.com/LemonZZH/Office-Agent.git
cd Office-Agent
python3 tools/office_agent.py install --client codex --scope project --project /path/to/your/project --with-deps
```

将 `--client` 改成目标宿主。已有技能默认不覆盖；`--with-deps` 在技能内安装私有 Python 环境和 Node 依赖，不修改全局环境。其他宿主可使用 `--client generic --skills-dir /path/to/skills`。不确定时先运行 `--help`。

系统依赖：Python ≥3.10、Node ≥18、Bash、LibreOffice、Poppler，以及可用的中文字体。建议 Noto Sans CJK SC / Noto Sans。字体独立安装，不随技能包或 PPTX 再分发。

```bash
# macOS
brew install --cask libreoffice
brew install poppler fontconfig
# Ubuntu / Debian
sudo apt-get install libreoffice-impress poppler-utils fonts-noto-cjk fontconfig
```

Windows 的实际执行范围见兼容表；使用 WSL 时应在同一环境安装上述依赖。不会把复制文件成功等同 Windows 原生工作流已验证。

## 使用与验证

安装后，让 Agent 执行：

> 使用 office-agent，根据这些产品资料做一份给客户技术负责人的方案。先明确客户要决定什么，保留关键来源和条件，生成 10 页可编辑 PPT，安排讲解动效，完整构建、渲染并检查。缺少客户背景时标注假设，不编造效果数据。

继续在同一工作区修改，例如“只修改第 5 页的部署条件，保持其他页不变”，或“全稿改为指定品牌色，保留内容和讲解关系”。

命令行也可独立使用。把 `<skill-root>` 换成安装后的 `office-agent` 目录：

```bash
python3 <skill-root>/scripts/office_agent.py doctor --json
python3 <skill-root>/scripts/office_agent.py init /path/to/new-workspace --type pptx --scenario software
python3 <skill-root>/scripts/office_agent.py init /path/to/report-workspace --type docx
python3 <skill-root>/scripts/office_agent.py init /path/to/analysis-workspace --type xlsx
python3 <skill-root>/scripts/office_agent.py build /path/to/new-workspace --type auto --render
python3 <skill-root>/scripts/office_agent.py validate /path/to/report.docx --type auto
python3 <skill-root>/scripts/office_agent.py memory init /path/to/user-workspace
python3 <skill-root>/scripts/office_agent.py memory context /path/to/user-workspace --artifact-type pptx --scenario software --materialize
```

初始化是三页演示，不是客户成品。正式任务须由 Agent 读取材料并重写 brief、outline、theme、build 和 anim。新工作区从 `OFFICE_AGENT_SKILL_ROOT` 加载共享资源，可位于任意目录。额外字体可设置 `PPT_FONT_DIR`。

每次构建生成对应的 `.pptx`、`.docx` 或 `.xlsx` 和同名 `.validation.json`，渲染按需生成 PDF/PNG。结构、静态渲染、转换播放和目标软件原生 UI 是不同证据；`validate` 只在产物 SHA-256 未变化时保留已有验证记录，产物变化后相关层级回到 `not_run`。静态预览不会播放 PPT 原生动效，也不等同于 Word/Excel 客户端兼容性。

记忆系统默认保存在用户工作区的 `memory/`，长期写入需要用户明确授权。`events.jsonl` 保留追加式偏好、反馈、模板和交付事件，`context` 按作用域、来源、置信度和时间衰减生成当前建议，`retract` 可撤回旧偏好而保留历史。构建只读取偏好快照，不在构建过程中偷偷修改长期记忆。

## 开发与公开评测

> `v0.5.0` 全量验证：**`141 / 141` 项回归全部通过**（86 项核心办公与分发回归 + 55 项 Studio 测试，含 `v0.5.0` 新增的 19 项 JSON 护栏、429/5xx 退避重试、真·取消与 TTL、定向改稿及企业 `.pptx` 主题提取测试）；Docker 镜像已在单台宿主（macOS Docker Desktop，linux/arm64）完成真实构建与冒烟：容器达到 `healthy`，`/api/health` 显示 Node / pptxgenjs / LibreOffice / Poppler 工具链就绪并正常托管前端；未做其他平台或 CPU 架构的评测。

最近一次完整基线验证（`v0.4.0`）：`npm test` **122 / 122 项回归通过**（86 项核心办公与分发回归 + 36 项 Studio / 上下文治理 / 三格式 Word 图表与 Excel 公式自修复 / 本地 Hybrid BM25 RAG / 视觉审查官 / MCP Server / HITL 大纲先审与版本回滚 / 后台断线续流 RunManager / Eval 端到端测试）；前端 TypeScript 与生产构建（`npx tsc --noEmit && npm run build`）**0 错误**；自动化评测套件 `npm run eval:studio`（`--provider demo` 确定性基线，真实编译器 / LibreOffice 渲染 / QA / RAG / Pillow 视觉审计）实现 **6 / 6 (100.0%) PASS**（RAG 节省 67.4% Token、12 轮红线压缩降幅 56.4%、Excel `#DIV/0!` 自修复率 100.0%，亦支持 `--provider live` 实测 DeepSeek API）；GitHub Actions CI 同时覆盖全量 122 项回归、便携技能包仓库外安装验证、Studio 前端编译检查与 6 项 Eval 门禁；14 份公开 PPT 输出、1 份 DOCX 报告和 1 份 XLSX 分析模板完成构建与验证；Word / WPS 原生打开、分页或工作表切换、公式重算和退出流程已对两份 Office 样例完成代表性检查；独立安装包在仓库外完成三类产物构建。详见 [v0.5.0 发布说明](docs/RELEASE_NOTES_v0.5.0.md) · [v0.4.0 发布说明](docs/RELEASE_NOTES_v0.4.0.md) · [v0.3.0 发布说明](docs/RELEASE_NOTES_v0.3.0.md) · [自动化评测报告](benchmarks/reports/latest-eval.md) · [验证记录](docs/validation.md) · [Word / Excel 原生验证](docs/office-native-validation.md) · [WPS 原生放映检查](docs/wps-native-playback.md)。

```bash
npm ci
python3 -m pip install -r requirements.txt
npm test
npm run eval:studio
npm run verify:examples -- --render
npm run pack:skill
```

技能 ZIP 只包含核心技能、运行时清单与许可；不打包客户工作稿、用户记忆、缓存、依赖目录或凭据。首次安装依赖仍需要访问包注册表，模型服务与可选联网素材遵循所选宿主配置。

对照评测使用相同资料与可比预算，对模型、权限、提示和人工干预留档。盲评工具见[评测协议](docs/benchmark.md)：至少三名独立真人，目标至少两个场景获得多数偏好。无真实基线或真人评分时保持待验证，不生成胜率宣传。

[v0.5.0 发布说明](docs/RELEASE_NOTES_v0.5.0.md) · [v0.4.0 发布说明](docs/RELEASE_NOTES_v0.4.0.md) · [v0.3.0 发布说明](docs/RELEASE_NOTES_v0.3.0.md) · [MCP Server 集成指南](docs/mcp-server-guide.md) · [自动化评测报告](benchmarks/reports/latest-eval.md) · [验证记录](docs/validation.md) · [Agent 架构精读指南](docs/agent-architecture-guide.md) · [省 Token / 自动压缩 / 记忆稳定指南](docs/context-memory-token-engineering.md) · [底层引擎架构](docs/architecture.md) · [DOCX 样例](examples/office-report/) · [XLSX 样例](examples/office-analysis/) · [安全报告](SECURITY.md) · [第三方说明](THIRD_PARTY_NOTICES.md)

## 许可

本项目代码为 [MIT](LICENSE)。依赖、字体、来源文档和外部素材遵循各自条款。公开示例为原创转述与图示，产品名称不表示官方合作或认可；私有资料放在被 Git 忽略的工作区，不进入公开样例。
