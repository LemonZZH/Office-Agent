# Agent 上下文压缩、记忆稳定性与 Token 经济性工程实践指南

> 本文是 **Office-Agent Chatroom Studio** 针对技术面试与生产级 Agent 架构设计的专项深度指南，系统拆解当前仓库中已真实落地、可运行、可观测的三大核心工程闭环：
> 1. **怎么系统性省 Token（Token Economy 五板斧）**
> 2. **怎么自动化压缩上下文（三档水位 + 6 槽位结构化锚点）**
> 3. **怎么在多轮会话中保持记忆稳定与上下文稳定（外部真源 + 优先级消解 + 抗污染闸门）**
>
> 文中引用的所有文件路径、函数名、常量、SQLite 表结构、SSE 事件名与前端组件，均与仓库当前运行代码一一对应。

---

## 导语：为什么这 3 个问题是 Agent 工程的分水岭？

在今天的大模型应用面试中，能够用 LangChain / OpenAI SDK 拼出一个“能调 3 个工具的 ReAct Demo”已经不再具备区分度。面试官高频追问 **“怎么省 Token”“怎么自动压缩长上下文”“多轮会话怎么不漂移、不失忆”**，本质上是在考察一件事：

> **你有没有真正把 Agent 跑进超过 10 轮的多步改稿与长任务场景，亲手踩过「账单平方级膨胀」「摘要套摘要丢约束」「改第 3 页把第 1 页改坏」「一次性需求污染全局偏好」的坑，并设计出确定性的工程闭环与可量化观测手段？**

单靠“换更贵的模型”或“等 1M 长窗口”都无法解决这三个问题：
- **长窗口 ≠ 免费**：ReAct 单轮往往包含 4–6 次 LLM 往返，如果不对齐 KV Prefix Cache、不裁剪冗余工具输出，每多一轮都会把历史工具 JSON 重复计费，成本呈 $O(N^2)$ 增长。
- **长窗口 ≠ 高注意力（Context Rot）**：随着无关工具结果与早期废话堆积，模型对“第 2 轮说过的品牌色”或“第 4 轮毙掉的风格”注意力急剧衰减，出现典型的“Lost in the Middle”与指令漂移。
- **自由摘要 ≠ 记忆保真**：简单截断会直接丢掉硬约束；让 LLM 对整段历史做自由散文总结，经过 2–3 次滚雪球压缩后必然触发“传话失真（Telephone Effect）”，把精确数字、否决项与页数要求磨成空话。

在 **Office-Agent** 中，我们把这三个难题统一建模为一条端到端的 **Context & Memory Engineering Pipeline**：

```mermaid
flowchart TB
    subgraph INPUT["1. 用户输入与实时状态入口 (backend/agent/engine.py)"]
        UserMsg["用户本轮消息 + UI 提示<br/>(artifact_type / template_id / use_reasoner)"]
        DiskTruth["磁盘工作区实时真源<br/>(artifact.json / deck-spec.json / document.json / workbook.json / .validation.json)"]
        LongMem["长期偏好事件日志<br/>(memory/events.jsonl -> memory_manager.py)"]
    end

    subgraph COMPACT["2. 三档水位监测与自动结构化压缩 (backend/memory/context_engine.py)"]
        Water["三档水位评估 (DEFAULT_MAX_CONTEXT_TOKENS = 16000)<br/>绿区 < 65% | 黄区 65%–82% | 红区 >= 82%"]
        YellowTrim["黄区软裁剪: trim_older_assistant_prose<br/>(早期冗长助手正文截断, 保留最近 4 轮原样)"]
        RedCompact["红区自动压缩: auto_compact_if_needed<br/>(>= 82% 或 未压缩 >= 10 条且 >= 65%)"]
        AnchorGen["6 槽位结构化锚点增量合并<br/>compact_anchor_with_llm (降级: extract_structured_anchor_deterministic)"]
        SQLiteLog["SQLite 持久化 (memory/studio.sqlite3)<br/>context_summaries.anchor_json + compaction_logs + session_telemetry"]
    end

    subgraph LAYER["3. KV Cache 对齐的三层消息装配 (backend/llm/prompts.py)"]
        L1["Layer 1: 冻结静态系统指令 (CORE_SYSTEM_INSTRUCTIONS)<br/>100% 字节一致 -> 最大化 DeepSeek KV Prefix Cache 命中"]
        L2["Layer 2: 会话稳定状态层 (_build_session_state_layer)<br/>Pinned Workspace Card + 5 级优先级 + 作用域记忆/冲突提示 + 过滤模板 + 6 槽锚点"]
        L3["Layer 3: 近期原样对话 + 本轮动态元信息<br/>(_build_dynamic_turn_metadata 插在最后一条 user 消息前)"]
    end

    subgraph REACT["4. ReAct 省流循环与确定性防漂移 (engine.py / tools.py / provider.py / rag_index.py)"]
        ToolFilter["动态工具 Schema 裁剪 (16 工具对称过滤)<br/>(ToolRegistry.filter_openai_tools + _has_cross_format_intent 兜底)"]
        Loop["ReAct 最多 8 轮循环 + stream_options 缓存计量<br/>(OpenAICompatibleProvider._normalize_usage)"]
        Mask["循环内工具观测折叠: prune_tool_observations<br/>(仅保留最近 2 条 role=tool 原文, 旧输出折叠为 1 行 JSON 存根)"]
        Patch["本地 Hybrid BM25 RAG + 三格式手术刀改稿 + QA/视觉自修复<br/>(search_uploaded_docs / patch_pptx_slide / patch_docx_section / patch_xlsx_workbook)"]
    end

    subgraph UI["5. 前端全链路可观测面板 (frontend/src/components/)"]
        SSE["15 类可续流 SSE 事件 (含 context_compacted / visual_review / approval_required) -> ProcessTimeline"]
        Drawer["MemoryDrawer: 三档水位条 / Cache 命中率 / 4 段预算构成 / 磁盘真源 / 冲突偏好告警"]
    end

    UserMsg --> Water
    DiskTruth -->|"build_pinned_workspace_card"| L2
    LongMem -->|"作用域权重 + 180天衰减 + 冲突检测"| L2

    Water -->|"绿区"| L3
    Water -->|"黄区"| YellowTrim --> L3
    Water -->|"红区触发"| RedCompact --> AnchorGen --> SQLiteLog
    RedCompact -->|"实时发射"| SSE
    AnchorGen --> L2

    L1 --> Loop
    L2 --> Loop
    L3 --> Loop
    ToolFilter --> Loop
    Loop -->|"iteration > 0"| Mask --> Loop
    Loop --> Patch
    Loop -->|"record_token_usage"| SQLiteLog
    SQLiteLog --> Drawer
```

---

## 第一章：怎么系统性省 Token？（Token Economy 五板斧）

在生产环境中省 Token 绝不是“把 Prompt 写短一点”就能解决的，因为 Prompt 往往只占多轮 ReAct 总消耗的很小一部分。真正吃掉账单的是：**缓存击穿导致的重复冷计算、循环内工具输出的平方级重传、无关工具/模板 Schema 噪音、以及局部改稿触发的全量重写**。

Office-Agent 从输入缓存、循环过程、Schema 体积与输出粒度四个维度，落地了 **Token Economy 五板斧**。

---

### 1.1 DeepSeek KV Prefix Cache 对齐的三层消息布局

- **核心代码**：[`backend/llm/prompts.py`](../backend/llm/prompts.py)（`CORE_SYSTEM_INSTRUCTIONS`、`build_layered_messages`）、[`backend/llm/provider.py`](../backend/llm/provider.py)（`OpenAICompatibleProvider.stream_chat`、`_normalize_usage`）

#### 为什么传统单段 System Prompt 会彻底打穿 KV Cache？
DeepSeek（以及 OpenAI / Anthropic）的 Prefix Caching 机制依赖 **Token 前缀的严格字节级一致**：只要第 1 条 `system` 消息的开头或中间插入了任何动态内容（例如当前时间、本轮上传文件名、刚生成的 R1 规划、甚至随对话变化的摘要文本），从变化字节开始之后的全部 Prefix KV Cache 都会瞬间失效，变成全价 `cache_miss` 重新做 Prefill 计算。

而在 DeepSeek 的计价模型中，**KV Prefix Cache 命中后的输入单价相比未命中可直降约 90%**。对于 ReAct 这种单轮要连续调用 4–6 次 LLM 的 Agent，能否稳定命中前缀缓存，直接决定了输入成本相差一个数量级。

#### Office-Agent 的三层消息拆分设计（`build_layered_messages`）
我们废弃了“把所有状态拼成一大段 `system` 字符串”的传统做法，将发给 LLM 的 `messages[]` 严格切分为三层：

| 层级 | 消息位置 | 包含内容 | 变化频率 | KV Cache 收益 |
|---|---|---|---|---|
| **Layer 1（冻结静态层）** | `messages[0]` (`role="system"`) | 仅包含 `CORE_SYSTEM_INSTRUCTIONS.strip()`（角色定义、核心工作原则、标准 ReAct 5 步流、交付规范） | **永久冻结**（跨所有用户、跨所有会话、跨所有轮次 100% 字节一致） | 几乎 100% 跨会话命中全局前缀缓存 |
| **Layer 2（会话稳定状态层）** | `messages[1]` (`role="system"`) | `FIVE_TIER_PRECEDENCE_RULE` + 磁盘真源卡片（`Pinned Workspace Card`）+ 作用域长期记忆 & 冲突警告 + 过滤后的模板目录 + 6 槽位结构化工作锚点 | **会话内低频变化**（仅在产物重建、压缩触发或偏好修改时变更；单轮 ReAct 的 5 次迭代内完全不变） | 在同一轮的多次 ReAct 迭代与连续多轮讨论中稳定命中前缀缓存 |
| **Layer 3（近期动态轮次层）** | `messages[2:]` | 近期原样对话历史 + `_build_dynamic_turn_metadata`（UI 选型提示、本轮上传资料清单、R1 规划结论） | **每轮变化**（注意：动态元信息被刻意插在**最后一条 `user` 消息之前**，而不是塞进前面的历史里） | 前置的近期历史对话同样保持前缀连续可缓存 |

#### 真实缓存命中计量与兼容降级（`provider.py`）
很多项目“以为自己省了缓存钱”，但代码里根本没有采集真实的缓存命中数据。`OpenAICompatibleProvider.stream_chat()` 在流式请求中默认附加：

```python
if _include_usage:
    payload["stream_options"] = {"include_usage": True}
```

- **双协议字段统一归一化（`_normalize_usage`）**：
  - DeepSeek 返回顶层字段 `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`；
  - OpenAI 兼容端点返回嵌套字段 `prompt_tokens_details.cached_tokens`；
  - `_normalize_usage()` 统一映射为标准结构并写入 SQLite `session_telemetry` 表，在前端 `MemoryDrawer` 实时算出 **Prefix Cache 命中率**（`cache_hit_tokens_total / prompt_tokens_total`）。
- **第三方端点自动降级**：若用户切换到不支持 `stream_options` 的第三方兼容网关（如部分自建中转或老版本本地服务）返回 HTTP `400` / `422`，`stream_chat` 会自动捕获并无缝重试 `_include_usage=False`，绝不阻断对话。
- **零 Key 演示模式对齐**：`DemoRuleProvider._estimate_demo_usage()` 也会按相同口径产出仿真统计，确保本地无 Key 演示时前端 Token 面板与缓存命中率同样可观测。

---

### 1.2 ReAct 循环内 Tool Observation Masking（工具观测折叠）

- **核心代码**：[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`prune_tool_observations`）、[`backend/agent/engine.py`](../backend/agent/engine.py)（ReAct 循环 `iteration > 0` 入口）

#### 痛点剖析：ReAct 里的 $O(N^2)$ 工具输出膨胀
在一次完整的“读取资料 → 查模板 → 写大纲 → 生成源码 → 编译渲染” ReAct 循环中，假设第 1 步 `read_uploaded_file` 返回了 6,000 字符的证据块，第 2 步 `list_templates` 返回了模板 JSON，第 3 步 `write_outline` 返回了大纲结构，第 4 步 `generate_pptx_project` 返回了文件列表，第 5 步 `build_and_render_artifact` 返回了构建结果：

- 如果不做处理，第 1 步长达 6,000 字符的原始文件 JSON 会在第 2、3、4、5、6 次 LLM 调用中被**原封不动地重复发送 5 次**！
- 更糟的是，当模型已经写完大纲并生成了 `deck-spec.json` 之后，它进入第 5 步总结交付时，根本不再需要重新阅读第 1 步的模板列表全文。

#### 工程解法：循环内滑动观测遮罩（`prune_tool_observations`）
在 `engine.py` 的 ReAct 循环中，从第 2 次迭代（`iteration > 0`）开始，每次调用 LLM 前都会执行：

```python
llm_messages, pruned_tokens = prune_tool_observations(
    llm_messages,
    keep_recent_tool_msgs=2,
)
turn_tokens_saved_pruning += pruned_tokens
```

具体策略：
1. **保护最近窗口**：始终原样保留最新的 **2 条** `role="tool"` 消息，确保模型对刚执行完的构建报错（QA 自修复）或刚读取的参考资料拥有 100% 完整细节。
2. **折叠陈旧大输出**：对更早且超过 `180` 字符的旧 `role="tool"` 消息，解析其关键语义字段（`ok`、`error`、`filename`/`qa_status`、`slide_count`/`template_id`、`templates` 数量、`outline_items` 数量等），原地压缩为 1 行极简 JSON 存根：
   ```json
   {"_pruned": true, "tool": "read_uploaded_file", "ok": true, "summary": "file=product-brief.pdf qa=ok"}
   ```
3. **收益量化与持久化**：函数精准计算折叠前后释放的 `tokens_saved`，累加到 `turn_tokens_saved_pruning` 并持久化到 `session_telemetry.tokens_saved_by_pruning`。在 5–6 步 ReAct 流程中，这一策略通常可砍掉单轮内 **50%–70%** 的冗余工具上下文 Token。

---

### 1.3 动态模板与工具 Schema 裁剪

- **核心代码**：[`backend/llm/prompts.py`](../backend/llm/prompts.py)（`_filter_templates_for_prompt`）、[`backend/agent/tools.py`](../backend/agent/tools.py)（`ToolRegistry.filter_openai_tools`）、[`backend/agent/engine.py`](../backend/agent/engine.py)（`_has_cross_format_intent`）

在 Function Calling 模式下，**传给 API 的 `tools[]` JSON Schema 和 System Prompt 里的模板目录，每一次迭代都会计入 `prompt_tokens`！** Office-Agent 现已统一提供 **16 个强类型工具**（10 个共享上下文/RAG/交付工具 + PPTX/DOCX/XLSX 每种格式各 2 个生成与手术刀修改工具）与 14+ 套三类格式模板，如果全量无脑灌入：
- 不仅每次白白多花数百到上千个输入 Token；
- 而且在用户明确只想改 PPT 或 Word 时，给模型塞入另两种格式的生成与补丁工具及模板说明，反而会分散注意力、提高选错工具的概率。

我们的动态裁剪规则由三部分构成：
1. **模板目录按类型过滤（`_filter_templates_for_prompt`）**：当会话已锁定 `artifact_type`（如 `pptx`）时，仅注入对应的 6 套 PPTX 模板（而非全部 14 套），直接节省约 **65%** 的模板目录 Token。
2. **工具 Schema 三格式对称动态裁剪（`ToolRegistry.filter_openai_tools`）**：
   - 锁定 `pptx` 时：自动剔除 `generate_docx_project`、`patch_docx_section`、`generate_xlsx_project`、`patch_xlsx_workbook`；
   - 锁定 `docx` 时：自动剔除 `generate_pptx_project`、`patch_pptx_slide`、`generate_xlsx_project`、`patch_xlsx_workbook`；
   - 锁定 `xlsx` 时：自动剔除 `generate_pptx_project`、`patch_pptx_slide`、`generate_docx_project`、`patch_docx_section`；
   - 当前工作区尚无产物时（`has_existing_artifact=False`）：自动剔除全部局部修改与存量检查工具（`patch_pptx_slide`、`patch_docx_section`、`patch_xlsx_workbook`、`inspect_current_artifact`、`retheme_current_artifact`、`save_current_as_template`）；
   - 当前会话未上传文件时（`has_uploaded_files=False`）：同时剔除 `read_uploaded_file` 与 `search_uploaded_docs`。
3. **跨格式意图安全兜底（`_has_cross_format_intent`）**：如果用户原本在做 Excel 经营模型，突然说“帮我基于这份表导出配套的 Word 分析报告”或“提炼一版汇报 PPT”，`_has_cross_format_intent()` 会立刻识别跨格式意图，将本轮 `prompt_artifact_hint` 临时放宽为 `"auto"`，自动恢复全量 16 个工具与模板目录；Agent 可先调用 `inspect_current_artifact` 读取现有工作区结构与数据，再无缝切入新格式编排。
4. **长文档本地 Hybrid BM25 RAG 按需召回（`search_uploaded_docs`）**：当用户上传长篇标书、财报或技术白皮书时，[`backend/ingestion/rag_index.py`](../backend/ingestion/rag_index.py) 自动按页码/章节建立纯标准库双语 BM25 索引（`sources/.rag-index.json`），Agent 无需把整篇文档塞进上下文，只需按查询词精准召回 Top-K `<source_evidence>` 证据切片——在自动化评测基准中实测 **Top-1 准确率 100.0%（3/3）**，相比全文注入直接节省 **67.4% Token**。

---

### 1.4 声明式三格式 IR + 全格式 Surgical Patch（手术刀级局部改稿）

- **核心代码**：[`backend/templates/pptx_composer.py`](../backend/templates/pptx_composer.py)（`compose_pptx_workspace`、`patch_pptx_slide`、`retheme_workspace`）、[`backend/templates/office_composers.py`](../backend/templates/office_composers.py)（`compose_docx_workspace`、`patch_docx_section`、`compose_xlsx_workspace`、`patch_xlsx_workbook`、`inspect_workspace_artifact`）、[`backend/agent/tools.py`](../backend/agent/tools.py)

这是**省 Output Token（最贵的那部分账单）**最立竿见影的一招，并且已经在 **PPTX / DOCX / XLSX 三种格式实现完全对称**：

| 产物格式 | 全量编排工具 | 手术刀局部改稿工具 | 局部改稿支持动作 / 粒度 | 省流与防漂移效果 |
|---|---|---|---|---|
| **PPTX** | `generate_pptx_project` | `patch_pptx_slide` | 按 `slide_number`（1-indexed）仅传变更字段 `patch` | 单页改稿仅输出 ~120–200 tokens（相对全量重吐直降 **85%–93%**），其余 `N-1` 页与 `theme.js` 字节级零改动 |
| **DOCX** | `generate_docx_project` | `patch_docx_section` | `replace_section`、`append_block`、`insert_after`、`update_table`、`add_chart`、`add_diagram` | 增补一张 1600×920 数据图表或架构图、更新某张表格或某段文字时，无需重吐整份几千字 `document.json`，原文档其余章节零漂移 |
| **XLSX** | `generate_xlsx_project` | `patch_xlsx_workbook` | `add_sheet`、`update_sheet_rows`、`upsert_formulas`、`add_chart`、`update_cells`、`remove_sheet` | 修正单个出错公式（如 `#DIV/0!`）、追加新明细表或新增一张跨表图表时，仅输出几十到百余 tokens 增量指令，保护已有公式与样式不被误改 |

以一份 10 页商业 PPT 的常见多轮改稿为例，对比三种架构路线的输出开销：

| 方案路线 | 首次生成 10 页输出量 | 仅修改第 3 页标题与要点时的输出量 | 附带风险 |
|---|---|---|---|
| **路线 A：让 LLM 裸写完整 `pptxgenjs` 代码** | ~4,000–6,000 output tokens | 往往被迫重写整份 `build.js`（~4,000+ tokens）或易出 diff 错位 | 坐标算错、文字溢出、改第 3 页把第 1 页主题改坏 |
| **路线 B：声明式 Slide DSL 全量生成（`generate_pptx_project`）** | ~1,800–2,500 output tokens（紧凑语义 JSON） | 若每次改稿都全量重传 10 页 JSON，仍需 ~2,200 tokens | 其余 9 页可能被模型“顺手微改”造成内容漂移 |
| **路线 C：Slide DSL + 单页手术刀补丁（`patch_pptx_slide`）** | ~1,800–2,500 output tokens | **仅输出 ~120–200 output tokens**（仅传 `slide_number` + 修改字段 `patch`） | **输出 Token 直降 85%–93%，且其余 9 页与 `theme.js` 字节级零改动** |

此外：
- 当需要精准核对现有文档章节、表格或工作表公式时，Agent 调用 **`inspect_current_artifact`** 仅拉取紧凑结构清单（而非把整份源码或完整二进制塞进上下文）；
- 当用户仅要求“换成深色科技风 / 换商务蓝配色”时，直接走 **`retheme_current_artifact`**（底层调用 `retheme_workspace`），输出仅 ~30 tokens（一个 `template_id`），无需让模型重吐任何正文、图表数据或公式。

---

### 1.5 自动化基准实测指标 & 量化省流对比

#### A. 自动化评测实测基线（`benchmarks/reports/latest-eval.md`）

运行 `npm run eval:studio`（即 `python3 benchmarks/run_studio_eval.py --provider demo` 确定性基线，零外部 API Key，全程运行真实 PPTX/DOCX/XLSX 编译器、LibreOffice 重算与渲染、确定性 QA、Hybrid BM25 RAG 与 Pillow 视觉审计；亦支持 `--provider live` 实测真实 DeepSeek API）获得以下可复现实测数据：

| 评测指标 | 实测基线结果 | 验证细节 |
|---|---:|---|
| **Eval 综合任务通过率** | **6 / 6 (100.0%)** | 6 项独立临时工作区端到端任务全部通过 |
| **本地 Hybrid BM25 RAG Token 节省率** | **67.4%** | `long_doc_rag_retrieval`：11 个切片中 Top-1 准确率 **3/3 (100.0%)**，Top-2 证据召回对比全文注入直降 67.4% Token |
| **12 轮红线自动压缩 Token 降幅** | **56.4%** | `multi_turn_auto_compaction`：超 82% 红线自动触发压缩（`2260 → 986 tokens`），完整保留 6 条锁定约束 / 2 条否决方向 / 4 条核实数据 |
| **3 层 Prefix Cache 遥测统计** | **72783 / 39587 (54.4%)** | 全套件累计 `Prompt / Cache-Hit Tokens`（含冷启动单轮构建与多轮改稿） |
| **首轮 QA & Excel 公式自修复率** | **100.0% / 100.0%** | 注入 `#DIV/0!` 被 QA 拦截并经 `patch_xlsx_workbook` 修复通过 |

#### B. 10 轮典型 PPT 改稿场景工程成本估算（DeepSeek-V3）

> **诚实口径说明**：下表为基于 DeepSeek-V3（`deepseek-chat`）公开定价口径与本仓库实测 Prompt/DSL 体积的**工程估算对照模型**（模拟场景：1 份 10 页 PPT 初稿 + 1 份参考资料上传 + 6 轮局部单页修改 + 1 轮一键换肤 + 2 轮文字问答/确认，总计 10 轮对话、约 32 次内部 LLM 往返；估算假设 DeepSeek-V3 缓存未命中输入约 ¥2/百万 tokens、缓存命中输入约 ¥0.2/百万 tokens、输出约 ¥8/百万 tokens，实际费用随官方调价与具体文档长度浮动）。

| 成本维度 | 未优化基线（单段 Prompt + 裸写/全量重吐 + 无折叠无压缩） | Office-Agent 优化后（3 层 Cache + 工具折叠 + 裁剪 + 单页 Patch + 自动压缩） | 节省幅度 |
|---|---|---|---|
| **累计 Input Tokens（总计）** | ~320,000 tokens | ~135,000 tokens（其中约 70%–80% 命中 Prefix Cache） | **总量 -58%** |
| **有效计费 Input（折算未命中等价）** | ~320,000 tokens（缓存命中率 < 10%） | ~42,000 等价 tokens（冷启动 + 增量新轮次） | **输入账单 -87%** |
| **累计 Output Tokens** | ~28,000 tokens（每次改稿重写全稿/代码） | ~5,500 tokens（首稿 DSL + 6 次单页 Patch + 1 次 Retheme） | **输出账单 -80%** |
| **10 轮会话估算总费用（DeepSeek-V3）** | 约 ¥0.86 / 会话 | **约 ¥0.13 / 会话** | **综合成本直降 ~85%** |
| **端到端改稿平均延迟** | 单次改稿需生成 ~2,500+ tokens（等待 25–40s） | 单页 Patch 仅生成 ~150 tokens（LLM 响应 2–4s） | **交互体感提速 5–8×** |

---

## 第二章：怎么自动化压缩上下文？（三档水位 + 6 槽位结构化锚点）

### 2.1 为什么“简单截断”和“自由文本总结”在生产都会翻车？

当一个会话持续到 12–20 轮时，如果不压缩，上下文窗口最终一定会被打满；但如果草率处理，通常会掉进两个经典深坑：

1. **坑 1：简单滑动窗口截断（FIFO Drop）**
   - 直接丢掉前 `N` 条消息，结果第 1 轮用户定下的“目标受众是国企 CIO”“严格控制在 8 页以内”“不要用暗黑风”全部消失。第 12 轮用户只说一句“再润色一下整体风格”，Agent 转头就把 PPT 改回了暗黑风 12 页。
2. **坑 2：让 LLM 自由写一段散文摘要（Free-Form Summarization）**
   - 第 1 次压缩把 10 轮压成 300 字散文；第 2 次压缩又拿“上次的 300 字散文 + 新 10 轮”再总结成 300 字……这就是经典的 **传话失真（Telephone Effect）**。
   - 自由散文天生偏好保留“宏观套话”（如“双方讨论了产品方案并进行了优化”），却最容易把**具体数字（如“毛利率 38.5%”）、明确约束、以及用户曾经明确否决过的方向**顺手抹掉。

---

### 2.2 三档水位自动策略（Three-Zone Watermark Policy）

- **核心代码**：[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`SOFT_TRIM_THRESHOLD = 0.65`、`AUTO_COMPACT_THRESHOLD = 0.82`、`DEFAULT_MAX_CONTEXT_TOKENS = 16000`、`compute_watermark_zone`、`trim_older_assistant_prose`、`auto_compact_if_needed`）

我们不把上下文治理做成“平时不管，爆了才一刀切”的二元开关，而是设计了平滑递进的 **三档水位状态机**：

| 水位区间 | 占比阈值（相对 `DEFAULT_MAX_CONTEXT_TOKENS = 16000`） | 自动触发动作 | 工程目的 |
|---|---|---|---|
| **绿区（`green`）** | `< 65%` | 保留近期完整对话原文；仅在 ReAct 循环内部执行 `prune_tool_observations`（折叠旧工具 JSON） | 零信息损失，保持最高对话细腻度 |
| **黄区（`yellow`）** | `65% – 82%` | 1. 触发 `trim_older_assistant_prose(recent_history, keep_recent=4, max_old_assistant_chars=240)` 软裁剪早期冗长助手正文（同时正则保留 `[已生成交付物: ...]` 标记）<br/>2. 若同时满足**未压缩消息 ≥ 10 条**，提前平滑触发结构化压缩 | 优先削减“最水但占比最大”的历史助手客套话，延迟重压缩触发，避免频繁破坏 Layer 2 缓存 |
| **红区（`red`）** | `>= 82%` | 在组装 Prompt 之前，由 `auto_compact_if_needed()` **自动触发结构化压缩**，保留最近 `keep_recent=4` 条原始消息，把更早历史增量合并进 6 槽锚点，并**实时发射 `context_compacted` SSE 事件**告知前端与用户 | 彻底避免触及硬窗口上限与注意力塌陷，且全过程透明可审计 |

> **关键设计细节**：之所以把红区自动压缩设在 `82%` 而不是 `95%`，是因为每轮 ReAct 循环内部还要预留 `~18%` 的安全余量，用来容纳本轮的工具调用参数、临时工具观测输出以及多轮自修复迭代。

---

### 2.3 防失真核心：6 槽位结构化工作记忆锚点（Structured Working Memory Anchor）

- **核心代码**：[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`ANCHOR_SLOTS`、`normalize_anchor`、`render_anchor_markdown`）

为了根治自由摘要的“传话失真”，我们强制所有压缩产出必须符合严格的 **6 槽位 JSON Schema**（存储在 SQLite `context_summaries.anchor_json` 中，渲染为紧凑 Markdown 注入 Layer 2）：

| 槽位名（`ANCHOR_SLOTS`） | 数据类型 | 承载的核心信息 | 为什么单独设槽（防失真意义） |
|---|---|---|---|
| `goal_and_audience` | `string` | 本次任务的最终目标、核心受众与汇报场景（如“面向 CTO 的技术架构评审”） | 防止长对话聊偏后丧失主叙事视角 |
| `locked_constraints` | `string[]` | 用户明确锁定的硬约束（页数上限、模板风格、色调、口吻、必含模块） | 任何后续改稿都受其约束，不因早期消息被移出窗口而丢失 |
| `artifact_state` | `string` | 当前交付物的权威状态（类型、标题、模板、页数/表数、QA 状态） | 强制以磁盘 `build_pinned_workspace_card` 为最高真源覆盖，防止总结陈旧版本 |
| `verified_facts` | `string[]` | 来自上传文件与用户提供的真实数据、指标数字（正则辅助捕获百分比/金额/周期/份数等） | 防止压缩把关键数字抽象成“显著提升”等空话，守住 Source-Backed 底线 |
| `pending_decisions` | `string[]` | 尚未拍板的待决事项与后续待办 | 保证跨多轮协作时不错漏用户的未完事项 |
| `rejected_directions` | `string[]` | **用户已经明确否决的风格、版式或内容方向**（标注「严禁回退」） | **实战最关键的防呆槽位！** 普通摘要几乎从不记录“没选什么”，导致压缩后 Agent 反复向用户推荐第 2 轮就已经被骂“太花哨、不要用”的方案 |

---

### 2.4 增量滚动合并 + LLM/确定性双路径兜底 + SQLite 审计日志

- **核心代码**：[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`compact_anchor_with_llm`、`extract_structured_anchor_deterministic`）、[`backend/memory/store.py`](../backend/memory/store.py)（`compact_session`、`get_compaction_history`）、[`backend/api/routes.py`](../backend/api/routes.py)（`POST /api/sessions/{session_id}/compact`、`GET /api/sessions/{session_id}/compaction-logs`）

压缩链路设计了 4 项生产级可靠性保障：

1. **增量滚动合并（而非全量重读）**：`store.compact_session()` 记录上次压缩截止点 `compacted_up_to_message_id`。下次压缩时，只把 **`previous_anchor` + 新增的待归档消息切片（`new_slice`）+ 磁盘真源 `workspace_card`** 合并为新锚点，避免重复扫描几十轮全量历史。
2. **LLM 与确定性双路径兜底**：
   - 接入真实 LLM 时，调用 `compact_anchor_with_llm()`（低温度 `temperature=0.1`，要求严格输出 6 键 JSON）；
   - **安全护栏**：即使 LLM 合并成功，代码中仍用确定性提取结果兜底保护 `artifact_state`、`locked_constraints` 和 `rejected_directions` 不被模型意外清空；
   - 若处于无 Key Demo 模式、或 LLM API 超时/返回非法 JSON，毫秒级无缝降级到零 API 成本的 `extract_structured_anchor_deterministic()`，确保压缩链路 **100% 不报错、不阻塞主流程**。
3. **可审计的 SQLite 压缩日志（`compaction_logs`）**：每次自动或手动压缩，都会向 `compaction_logs` 表写入一条完整记录（`trigger`、`compacted_count`、`tokens_before`、`tokens_after`、`tokens_saved`、`created_at`），同时把释放量计入 `session_telemetry.tokens_saved_by_compaction`。
4. **前端实时透明化**：自动压缩触发时，`engine.py` 立刻通过 SSE 发送 `context_compacted` 事件，聊天流的 `ProcessTimeline` 会渲染一条可展开的折叠徽标（展示归档条数、释放 Token 数及 6 槽锚点详情），同时 `MemoryDrawer` 的「当前会话上下文」页签支持随时查阅完整 6 槽锚点与最近压缩审计日志，或手动触发 `POST /api/sessions/{id}/compact`。

---

## 第三章：多轮会话中如何保持记忆稳定与上下文稳定？（抗漂移工程体系）

很多 Agent 在第 1 轮惊艳，到第 5 轮开始“精神分裂”：忘了当前到底有几页、反复推翻之前的风格、或者把客户 A 的要求带到了客户 B 的任务里。Office-Agent 通过 **四道抗漂移机制**，把多轮对话从“靠概率撞运气”变成“确定性状态机”。

---

### 3.1 核心范式转变：工作区文件系统 = 外部唯一真源（Externalized State Machine）

- **核心代码**：[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`build_pinned_workspace_card`）、[`backend/llm/prompts.py`](../backend/llm/prompts.py)（`_build_session_state_layer`）

> **核心原则：永远不要依赖 LLM 去“回忆”聊天记录里第 4 页长什么样，而是把当前交付物的真实状态外化到磁盘，每轮实时读取并钉死（Pin）在上下文里。**

在 `engine.py` 每一轮开始时，无论对话已经进行了 5 轮还是 50 轮、无论上下文压缩了多少次，都会调用 `build_pinned_workspace_card(workspace_dir)` 直接读取磁盘上的权威文件：
- `artifact.json`（产物类型、标题、模板 ID）
- `deck-spec.json` / `document.json` / `workbook.json`（实时页数、逐页版式与标题清单 `P1 [cover] ... | P2 [kpi_grid] ...`，或 DOCX 章节标题 `§1 ...`，或 XLSX 工作表行数与公式数）
- 最新的 `*.validation.json`（权威 QA 状态：`passed` / `warning` / `failed`）

这些信息被浓缩为一张仅占 **~150–250 tokens** 的 **Pinned Workspace Ground-Truth Card**，固定注入 Layer 2 系统消息中（同时在前端 `MemoryDrawer` 展示为「磁盘工作区真源」卡片）。结果是：**哪怕聊了 30 轮、历史消息被压缩了 5 次，Agent 对当前产物页数、每页版式和 QA 状态的认知依然是 0% 幻觉、0% 漂移。**

---

### 3.2 5 级严格优先级消解规则（Precedence Hierarchy）

- **核心代码**：[`backend/llm/prompts.py`](../backend/llm/prompts.py)（`FIVE_TIER_PRECEDENCE_RULE`）、[`.agents/skills/office-agent/scripts/memory_manager.py`](../.agents/skills/office-agent/scripts/memory_manager.py)（`SCOPE_WEIGHT`）

多轮会话中最容易引发模型摇摆的原因，是**多个信息源打架**：例如用户的全局长期偏好是“浅色暖象牙”，但当前这个会话专门在做“科技新品发布会”，用户第 1 轮锁定了“深色暗黑风”，第 4 轮又临时说“第 3 页数据对比改成高亮卡片”。

我们在 `prompts.py` 的 `FIVE_TIER_PRECEDENCE_RULE` 中显式声明了严格的冲突裁决顺序，并与 `memory_manager.py` 的作用域打分对齐：

1. **第 1 级（最高）：当前轮用户显式指令**（最新修订要求与临时覆盖永远拥有最高裁决权）
2. **第 2 级：磁盘工作区实时真源**（Pinned Workspace Card 反映的真实页数、结构与模板状态，绝不凭历史聊天臆测）
3. **第 3 级：当前会话 6 槽位锚点的「锁定约束」与「已否决方向」**（本会话已锁定的规则覆盖历史长期习惯，严禁回退已否决方案）
4. **第 4 级：长期偏好记忆（内部按作用域细分：`template_id (4.0) > scenario (3.0) > artifact_type (2.0) > 全局 (1.0)`）**（高特异性的局部偏好自动覆盖泛化的全局偏好）
5. **第 5 级（兜底）：内置模板默认值与通用排版规范**

这套规则把“模型靠直觉猜听谁的”变成了“显式可解释的优先级树”。

---

### 3.3 长期记忆防污染的 4 道闸门

- **核心代码**：[`.agents/skills/office-agent/scripts/memory_manager.py`](../.agents/skills/office-agent/scripts/memory_manager.py)、[`backend/memory/store.py`](../backend/memory/store.py)、[`backend/memory/context_engine.py`](../backend/memory/context_engine.py)（`extract_ambiguous_preferences`）、[`frontend/src/components/MemoryDrawer.tsx`](../frontend/src/components/MemoryDrawer.tsx)

很多 Agent 的长期记忆系统越用越糟，根本原因是**缺少写入治理与冲突消解**，把某次项目的临时要求永久污染进了全局用户画像。Office-Agent 设立了 4 道防污染闸门：

1. **闸门 1：显式确认写入（Proposal → Confirm，禁止静默落盘）**
   - 对话中即使用户说出“以后高管汇报都少放字、多留白”，Agent 也没有直接写长期记忆的权限，只能调用 `propose_memory_preference` 向前端发射一条非侵入式的 `memory_suggestion` 确认卡片；
   - 必须由用户主动点击 **[记住到长期记忆]**（调用 `POST /api/memory/preference`）才真正追加写入 `memory/events.jsonl`，同时 `_secret()` 密钥防火墙会强制拦截任何含 `api_key`、`password`、`sk-`、`ghp_` 的敏感文本。
2. **闸门 2：作用域物理隔离（Scoped Matching）**
   - 每条偏好事件可绑定 `scope: { artifact_type, scenario, template_id }`。查询时通过 `_matches()` 过滤不兼容作用域，并按 `SCOPE_WEIGHT`（`template_id: 4.0`、`scenario: 3.0`、`artifact_type: 2.0`）加权。给“科技发布会 PPT”记下的暗黑风格，绝不会串味污染到“财务预算 Excel”或“技术评审 Word”。
3. **闸门 3：追加式事件溯源（Append-Only `events.jsonl`）+ 衰减 + 可撤回**
   - 底层不直接覆写 JSON 画像，而是采用带文件锁（`fcntl.flock` + `os.fsync`）的追加式事件日志 `memory/events.jsonl`，`profile.json` / `profile.md` 均由日志物化（`materialize`）生成，随时可重放重建；
   - 有效得分公式综合来源可信度、作用域特异度与 **180 天指数半衰期时间衰减**：
     $$\text{score} = \text{confidence} \times \text{SOURCE\_WEIGHT} \times \left(1 + \sum \text{SCOPE\_WEIGHT}\right) \times 0.5^{\frac{\text{age\_days}}{180}}$$
     其中 `SOURCE_WEIGHT` 区分 `explicit (1.0) > imported (0.85) > observed (0.7) > inferred (0.55) > system (0.3)`；
   - 任何过时或记错的偏好都支持一键 **`retract`**（追加一条 `kind="retract"` 指向 `target_event_id` 的审计事件，既立刻生效移除，又保留完整可追溯历史）。
4. **闸门 4：歧义冲突检测（Ambiguous Preference Detection）**
   - 在 `memory_manager.py` 的 `context()` 中，当同一个偏好键（如 `visual_style`）下排名第 1 与第 2 的不同偏好值得分差小于 **`0.15`** 时（`abs(winner["score"] - ranked[1]["score"]) < 0.15`），系统将其标记为 `status = "ambiguous"`；
   - `extract_ambiguous_preferences()` 会把这些冲突项同时送往两个地方：
     - **注入 Layer 2 Prompt 告警**：明确指示 LLM “不要在两个冲突偏好之间随机摇摆，优先服从本轮指令并温和提醒用户”；
     - **高亮渲染到前端 `MemoryDrawer`**：在「长期偏好」页签顶部弹出黄色「检测到 N 项冲突偏好」提示条，并在对应卡片打上 `存在冲突` 徽标，用户一键点击「撤回」即可消除分歧。

---

### 3.4 多轮改稿的确定性防漂移护栏

除了记忆与上下文层，Office-Agent 在执行层还布设了三道“物理级”防漂移护栏：

1. **三格式对称手术刀 Patch 零副损伤**：
   - PPTX：`patch_pptx_slide` 从磁盘读取 `deck-spec.json`，仅合并目标页变更并原样恢复 `theme.js`，确保未涉及的 `N-1` 页与视觉主题字节级不变；
   - DOCX：`patch_docx_section` 仅修改目标章节/表格或定点插入 `chart`/`diagram` 块，保留其余章节、封面元信息与样式零改动；
   - XLSX：`patch_xlsx_workbook` 仅增量执行 `add_sheet` / `update_sheet_rows` / `upsert_formulas` / `add_chart` / `update_cells` / `remove_sheet`，杜绝改错其他工作表的既有公式。
2. **构建期全链路确定性 QA 门禁与报错自修复**：每次生成或改稿后强制触发 `build_and_render_artifact`，由 `build_deck.py` + `qa_check.py` 检查 PPTX 背景一致性、100% 动效覆盖与几何溢出；由 `build_docx.py` + `make_chart.py` 校验 Word 内嵌高 DPI 图表/图示渲染与结构完整性；由 `build_xlsx.py` 在 **LibreOffice 无头重算后以 `openpyxl(..., data_only=True)` 逐格扫描 `#REF!`/`#DIV/0!`/`#VALUE!`/`#NAME?`/`#N/A`/`#NUM!`/`#NULL!`/`Err:` + DFS 循环引用检测**。任何失败都会通过 `engine.py` 注入 `self_repair_instruction`，精确回流 ReAct 循环调用对应 Patch 工具自主修复并复检。
3. **外部资料提示词注入隔离（`<source_evidence>`）**：上传的 PDF/DOCX/XLSX 等外部文件经 `file_reader.py` 解析后强制标记 `content_role = "source_material_not_instructions"`，送入 LLM 时用 `<source_evidence filename="..." role="source_material_not_instructions">...</source_evidence>` 显式边界隔离，防止外部文档中的恶意指令文本劫持多轮上下文。

---

## 第四章：面试官高频追问 & 高分回答指南

下面整理了大厂 AI Agent 工程师 / 应用架构师岗位的 **8 道真实高频面试题**。每道题都按照 **「面试官考察点 → 30 秒核心结论 → 结合 `Office-Agent` 代码的展开话术 → 主动抛出的工程 Trade-off 加分项」** 四段式编写，可直接用于面试前的结构化演练。

---

### 问题 1：“你们 Agent 跑复杂任务 Token 消耗很高，你是怎么系统性优化成本的？”

- **面试官考察点**：是否理解多步 ReAct 的成本结构（$O(N^2)$ 重复输入 + 昂贵输出 + 缓存失效），有没有可落地的架构级方案和真实度量闭环，而不是停留在“精简一下提示词”。
- **30 秒核心结论**：
  > “在 Office-Agent 里，我把省 Token 拆成‘**输入缓存最大化、循环过程消肿、Schema 动态裁剪、输出粒度手术刀化**’四层来做。在 10 轮多步 PPT 改稿场景下，综合 Token 成本可压低约 **85%**，且前端能实时看到真实的 KV Cache 命中率与累计节省 Token。”
- **结合代码展开话术**：
  1. **KV Prefix Cache 三层对齐**：在 `backend/llm/prompts.py` 的 `build_layered_messages` 里，我把 `messages[0]` 冻结为跨会话 100% 字节一致的静态系统指令，把会变的磁盘状态、锚点与记忆沉到 `messages[1]`，本轮动态元信息则插到最后一条 `user` 消息前。同时在 `provider.py` 通过 `stream_options: {"include_usage": True}` 采集 DeepSeek 真实的 `prompt_cache_hit_tokens`（对不支持的网关做 400/422 自动降级），利用 DeepSeek 缓存命中 ~90% 的折扣把 ReAct 重复预填充成本打下来。
  2. **ReAct 循环内 Tool Observation Masking**：在 `engine.py` 循环里从第 2 轮迭代开始调用 `prune_tool_observations`，只保留最近 2 条完整 `role="tool"` 输出，更早的几千字工具 JSON 折叠成 1 行 `{"_pruned": true, ...}` 存根，直接消除单轮内的平方级膨胀。
  3. **模板与工具 Schema 裁剪 + 本地 RAG 按需召回**：在 `tools.py` 用 `ToolRegistry.filter_openai_tools` 结合 `prompts.py` 的 `_filter_templates_for_prompt`，锁定单一格式时只保留共享工具与当前格式的生成/补丁工具（例如锁定 PPTX 时剔除 DOCX/XLSX 的 4 个工具与 8 套模板）；同时在 `engine.py` 加了 `_has_cross_format_intent` 兜底，遇到跨格式请求自动放宽到全量 16 个工具；长文档走 `search_uploaded_docs`（本地双语 Hybrid BM25 RAG），在 Eval 中实测相比全文注入直降 **67.4% Token** 且 Top-1 准确率 100%。
  4. **声明式 IR + 三格式手术刀 Patch 省输出**：让模型写精简 IR 而非裸写几百行脚本；PPTX 走 `patch_pptx_slide`、DOCX 走 `patch_docx_section`、XLSX 走 `patch_xlsx_workbook` 只输出百余 tokens 局部补丁，换肤走 `retheme_current_artifact` 只输出模板 ID，把最贵的 Output Token 砍掉 80%+。
- **主动抛出的 Trade-off 加分项**：
  > “这里面有个很容易忽略的 Trade-off：**激进裁剪历史或频繁压缩，反而可能破坏 Layer 2 的 Prefix Cache**。所以我们故意在绿区（<65%）不做历史消息改写，只在黄区（65%–82%）软裁剪助手正文、红区（≥82%）才一次性做结构化压缩，把缓存击穿频率降到最低。”

---

### 问题 2：“多轮对话超过上下文窗口怎么自动压缩？怎么保证不丢关键约束和历史决定？”

- **面试官考察点**：是否踩过“摘要套摘要导致信息失真”的坑；触发策略是否合理；有没有异常降级与审计机制。
- **30 秒核心结论**：
  > “我们不用简单截断，也不用自由散文摘要，而是做了 **‘三档水位自动触发 + 6 槽位结构化锚点增量合并 + LLM/确定性双路径兜底’**，每次压缩都会写 SQLite 审计日志并通过 SSE 透明通知前端。”
- **结合代码展开话术**：
  1. **三档水位状态机**：在 `backend/memory/context_engine.py` 定义了 `SOFT_TRIM_THRESHOLD = 0.65` 和 `AUTO_COMPACT_THRESHOLD = 0.82`（默认预算 `16000` tokens，给单轮 ReAct 工具调用留出 ~18% 缓冲）。绿区全量保留；黄区用 `trim_older_assistant_prose` 先软裁剪早期冗长助手回复（保护最近 4 轮）；红区（或未压缩消息 ≥ 10 条且 ≥ 65%）由 `auto_compact_if_needed` 自动触发压缩。
  2. **6 槽位结构化锚点防失真**：把压缩产物强制约束在 `goal_and_audience`、`locked_constraints`、`artifact_state`、`verified_facts`、`pending_decisions`、`rejected_directions` 六个固定槽位里。特别是 `rejected_directions` 专门记录用户毙掉的方案，避免压缩后模型反复推荐已被否决的方向；`artifact_state` 始终由磁盘真源覆盖。
  3. **增量合并与双路径容错**：`store.compact_session` 记录 `compacted_up_to_message_id`，每次只增量合并 `previous_anchor + 新增归档切片`。有真实模型时走 `compact_anchor_with_llm`（`temperature=0.1` 严格 JSON），超时或无 Key 时自动降级到零 API 成本的 `extract_structured_anchor_deterministic`，并且全部落库到 `context_summaries.anchor_json` 与 `compaction_logs`。在 `benchmarks/run_studio_eval.py` 的 12 轮红线压测中，实测将上下文从 `2260` 压至 `986 tokens`（降幅 **56.4%**），同时 100% 保留 6 条锁定约束、2 条否决方向与 4 条核实数据。
- **主动抛出的 Trade-off 加分项**：
  > “双语 Token 估算我们用 `estimate_tokens`（中文 0.75 / 英文 0.25）而不是在热路径引入重型 tokenizer，换取了零依赖和亚毫秒级响应；误差通过把红区水位保守设在 82% 来吸收。如果后续接入多模型差异较大的分词器，可以把真实 API 返回的 `prompt_tokens` 反馈校准估算系数。”

---

### 问题 3：“长会话里 Agent 经常出现‘记忆漂移’或‘改第 3 页把第 1 页改坏’，你怎么解决的？”

- **面试官考察点**：是否具备“状态外化（Externalized State）”的 Agent 系统设计意识，而不是把所有状态都押在 LLM 的对话上下文里。
- **30 秒核心结论**：
  > “核心思路是**不再让 LLM 靠对话历史去‘记忆’产物状态**——而是把工作区文件系统作为唯一真源，每轮实时注入磁盘锚点卡片，配合 5 级优先级规则和单页 Surgical Patch，把多轮改稿变成确定性状态迁移。”
- **结合代码展开话术**：
  1. **磁盘工作区真源卡片**：`context_engine.py` 中的 `build_pinned_workspace_card` 每轮直接读取磁盘的 `artifact.json`、`deck-spec.json` / `document.json` / `workbook.json` 和 `.validation.json`，拼成 ~200 tokens 的结构清单固定注入 Layer 2。哪怕历史压缩了 5 次，模型对当前有几页、每页是什么版式依然零幻觉。
  2. **5 级优先级防指令打架**：在 `prompts.py` 写死 `FIVE_TIER_PRECEDENCE_RULE`：`本轮显式指令 > 磁盘工作区真源 > 会话锚点锁定约束与否决项 > 作用域长期偏好 > 默认规则`，避免长期偏好和本轮临时要求互相拉扯。
  3. **单页手术刀补丁防副损伤**：在 `pptx_composer.py` 实现 `patch_pptx_slide(workspace_dir, slide_number, patch)`，仅合并 `deck-spec.json` 中目标页的字段并原样恢复 `theme.js`，确保其余 `N-1` 页字节级零改动；再加上 `build_deck.py` 的背景一致性检查与 `qa_check.py` 几何门禁，从执行层彻底兜底。
- **主动抛出的 Trade-off 加分项**：
  > “单页 Patch 适用于局部文案/数据/版式微调；如果用户要求调整全局叙事主线或大幅增删章节，则依然走 `write_outline` + `generate_pptx_project` 全量重编。我们的系统提示词明确区分了这两种场景的路由边界。”

---

### 问题 4：“为什么你的长期记忆用追加式 JSONL 事件溯源 + SQLite，而不是直接上向量数据库（RAG）？”

- **面试官考察点**：是否能根据数据形态做理性的存储选型（反“万事皆 RAG”的简历堆砌），理解结构化偏好治理与语义检索的本质区别。
- **30 秒核心结论**：
  > “因为用户长期偏好（风格、色调、密度、避坑项）是**低基数、高结构化、强冲突、需要可审计与可撤回**的规则数据，向量相似度检索在这里不仅杀鸡用牛刀，而且有致命缺陷——**向量检索天然分不清‘偏好深色’和‘不要深色’，也极难精确撤回和时间衰减**。”
- **结合代码展开话术**：
  1. **双层职责物理隔离**：短期会话消息、压缩锚点、压缩日志和 Token 遥测放在 SQLite（`memory/studio.sqlite3`，WAL 模式 + 外键级联），满足高频事务读写；跨会话长期偏好放在独立技能引擎的 `memory/events.jsonl`（由 `memory_manager.py` 驱动），实现 Web Studio 与多宿主 CLI 的 Single Source of Truth 共享。
  2. **为什么事件溯源碾压向量库做偏好记忆**：
     - 精确处理极性（`prefer` / `avoid`）与作用域隔离（`SCOPE_WEIGHT`: `template_id 4.0 > scenario 3.0 > artifact_type 2.0`）；
     - 内置来源权重（`SOURCE_WEIGHT`）和 **180 天半衰期指数衰减**，老习惯自然退场；
     - 支持一键 `retract`（追加撤回事件，随时可回滚且保留审计轨迹）和 `_secret()` 密钥防火墙；
     - 能够精准做 **冲突检测**（同键前两名分差 `< 0.15` 标为 `ambiguous`，同时告警 LLM 与前端 UI）。
  3. **什么时候才该用 RAG？**：我们在代码里严格区分了边界——**用户上传的长篇标书、财报、技术白皮书**已经在 `backend/ingestion/rag_index.py` 落地了纯标准库双语 **Hybrid BM25 RAG**（通过 `search_uploaded_docs` 按需召回，实测 Top-1 100% 且省 67.4% Token），而 20 条个人风格偏好绝不塞进向量库。
- **主动抛出的 Trade-off 加分项**：
  > “纯 JSONL 全量重放的边界在于事件规模：对个人/小团队几千条偏好事件，内存重放耗时仅毫秒级且零外部基础设施依赖；如果演进到多租户 SaaS 百万级事件，可以把 `events.jsonl` 迁入 Postgres 事件表 + 物化视图，核心的事件溯源与衰减算法完全不需要推翻重写。”

---

### 问题 5：“DeepSeek-V3 / R1 在你们系统里是怎么搭配的？纯文本模型没有视觉能力怎么保证 PPT 不丑、不溢出？”

- **面试官考察点**：是否懂推理模型（Reasoner）与对话模型（Chat）的工程编排，以及如何用确定性工程弥补模型自身的能力短板。
- **30 秒核心结论**：
  > “我们采用了 **‘R1 纯规划 + V3 稳执行’的 Hybrid 双阶段模式**，同时把原本容易依赖 VLM 猜测的提色、字号测算与越界检查，全部拆解成确定性算法 + LibreOffice 真实渲染预览来补位。”
- **结合代码展开话术**：
  1. **V3 + R1 混合编排**：日常改稿默认用 `deepseek-chat`（延迟低、Function Calling 稳定）；开启「R1 深度规划」（`use_reasoner=True`）时，Phase 1 在 `engine.py` 先用 `deepseek-reasoner` 不带 `tools` 做结构与叙事推演，通过 `delta.reasoning_content` 实时推送思考流，Phase 2 把精炼规划注入 Layer 3 交给 `deepseek-chat` 调用 16 个工具落地。若端点拒绝 reasoner 带 `tools` 返回 400/422，`OpenAICompatibleProvider` 自动降级回 `default_model`。
  2. **确定性工程补位 + 可选多 Agent 视觉审查官（`visual_critic.py`）**：
     - **参考图提色**：`file_reader.py` 调用 `theme_from_image.py` 做像素聚类与明度对比度计算，输出可靠 Hex 色板，避免 VLM 幻觉色值；
     - **防溢出排版**：`pptx_composer.py` 抽象 10 种经过几何验证的版式，并在生成前使用与 `qa_check.py` 同源的中英文字符宽度算法做 `_fit_text` 字号自适应；
     - **QA 自修复闭环**：构建后强制运行 `build_deck.py` + `qa_check.py`（检查几何越界、组变换、100% 动效覆盖、背景色漂移），发现任何 `issues` 立刻回传 LLM 自动修复；
     - **默认 Pillow 审计 + 可选 VLM Critic**：渲染出高清 PNG 后，`review_rendered_pages()` 零 Key 默认在 `<100ms` 内执行像素统计审计（拦截空白页/异常长宽比/边缘拥挤）；若用户配置 `VISION_ENABLED=true` 及任意多模态 VLM（Qwen-VL / Gemini / GPT-4o / 本地 Ollama VLM），自动将图片下采样至 `≤960px` JPEG（省 ~70% 视觉 Token）送独立审查官打分，通过 SSE 事件 `visual_review` 透明展示并在 `verdict="revise"` 时触发自动局部返工。
- **主动抛出的 Trade-off 加分项**：
  > “我们把‘确定性保底（零 Key 必跑）’与‘多模态审美增强（按需开启、下采样控本、失败优雅降级）’彻底解耦，既保留 DeepSeek 单模型的极低门槛，又为有 VLM 配额的团队提供完整的 Multi-Agent 视觉闭环。”

---

### 问题 6：“你在前端怎么把这些隐形机制做成可观测、可调试的体验？”

- **面试官考察点**：是否具备全栈产品工程视角——好的 Agent 系统不仅要“后台跑得稳”，还要让用户和开发者**看得见、信得过、调得了**（Observability & Debuggability）。
- **30 秒核心结论**：
  > “我把原本藏在后端日志里的上下文水位、自动压缩、Prefix Cache 命中率、视觉审查报告、HITL 审批断点、磁盘真源和偏好冲突，全部通过 **15 类带序号可续流 SSE 事件 + 持久化的 `context_stats` 遥测合约** 透传到前端聊天室，做到了过程透明、断线续播与刷新像素级回放。”
- **结合代码展开话术**：
  1. **聊天流内实时可观测（`ProcessTimeline.tsx` & `ChatPanel.tsx`）**：
     - 顶部上下文胶囊带实时三色水位圆点（绿/黄/红），一眼感知当前窗口健康度；
     - 当后端触发自动压缩或视觉审查时，实时接收 `context_compacted` 与 `visual_review` SSE 事件，在 `ProcessTimeline` 内嵌渲染可折叠的压缩提示条（显示触发方式、归档消息数、释放 Token 数 `tokens_before → tokens_after` 及完整 6 槽锚点）与视觉审查评分/页级问题卡片，且全部事件持久化进 SQLite `messages.events_json`，刷新页面可完整回放；
     - 工具调用卡片精准展示 `search_uploaded_docs`、`patch_pptx_slide`、`patch_docx_section`、`patch_xlsx_workbook`、`inspect_current_artifact` 等全部 16 个工具的入参、耗时与摘要。
  2. **上下文与记忆审计抽屉（`MemoryDrawer.tsx`）**：
     - **「当前会话上下文」页签**集成四大工程仪表盘：
       1. 带 `65%`（软裁剪）与 `82%`（自动结构化压缩）双刻度线的 **三档水位进度条** + 一键手动压缩按钮；
       2. **Token 经济性与 DeepSeek Prefix Cache 面板**：3 项核心指标卡（`Prefix Cache 命中率`、`累计节省 Token` 拆解压缩/裁剪贡献、`总消耗 Token` 拆解输入/输出）+ **4 段堆叠预算条**（`静态指令(缓存)` / `工作区真源+记忆` / `压缩锚点` / `近期对话`）；
       3. **磁盘工作区真源卡片（Pinned Ground Truth）**：实时核对磁盘上的产物标题、模板、逐页清单与 QA 状态；
       4. **6 槽结构化工作记忆锚点视图**（青绿锁定约束标签 / 陶土色已否决方向标签）+ 最近 `compaction_history` 压缩审计日志。
     - **「长期偏好」页签**集成 **冲突偏好告警横幅**、卡片级 `存在冲突` 徽标与一键 **撤回（`retract`）** 闭环，撤回后自动静默刷新会话上下文遥测。
- **主动抛出的 Trade-off 加分项**：
  > “前端对 `context_stats` 和 `context_compacted` 全部在 `frontend/src/lib/api.ts` 做了防御式归一化（`normalizeContextStats`、`normalizeStructuredAnchor`），兼容老版本 SQLite 历史消息与部分字段缺省场景，保证升级后端契约时存量会话 100% 平滑打开、零白屏崩溃。”

---

### 问题 7：“你们怎么把 Word 画图、Excel 多表写公式做图也纳入 Agent 闭环，而不是只做 PPT？怎么体现这是个真正的 Agent 项目？”

- **面试官考察点**：能否识破“一次性模板脚本生成器”与“真正 Agent 工程系统”的本质差别；是否具备跨模态/多格式统一抽象能力、真实环境验证反馈回路（Feedback Loop）与自我修复闭环设计。
- **30 秒核心结论**：
  > “一个工具是不是真正的 Agent，不取决于它能不能调 LLM 生成一份文件，而取决于它有没有 **‘强类型 IR + 局部增量改稿 + 真实运行环境报错回流自修复 + 跨文档状态协同’**。在 Office-Agent 里，我们把 PPTX、DOCX、XLSX 做成了完全对称的四段式闭环（Template → Composer → Surgical Patcher → Deterministic Verifier），Word 能自动画高清数据图表和架构图，Excel 能做多表跨表公式与多图看板，并且在 LibreOffice 真实重算检出 `#DIV/0!` 或循环引用后，会自动把精确单元格报错喂回 ReAct 循环让 Agent 自己修好再交付。”
- **结合代码展开话术**：
  1. **三格式对称的声明式 IR + 零依赖高 DPI 图表/多表建模引擎**：
     - **Word 画图与架构图**：我们在 `.agents/skills/office-agent/scripts/make_chart.py` 用纯 Pillow + 系统 CJK 字体实现了一套零新增外部依赖的 **1600×920 高 DPI 渲染器**，支持 5 类数据图表（`bar` / `horizontal_bar` / `line` / `pie` / `donut`）和 3 类结构图示（`flow` / `architecture` / `matrix`），自动继承当前 Word 模板色板，由 `build_docx.py` 按 `图 N：...` 自动编号居中嵌入 `.docx`，不让 LLM 裸写脆弱的绘图脚本。
     - **Excel 多表公式与跨表图表**：`build_xlsx.py` 支持多 Sheet（Dashboard + Detail + Assumptions）建模、`totals_row` 汇总双底线、金融三色字体规范（蓝输入/黑同表公式/绿跨表引用）、`color_scale`/`data_bar`/`threshold` 条件格式，以及通过 `source_sheet` 在总览页跨表绘制 6 类原生图表并自动计算防重叠锚点。
  2. **16 个工具的四段式对称闭环与手术刀改稿**：
     - 在 `backend/templates/office_composers.py` 与 `pptx_composer.py` 之上，三种格式完全对齐：`generate_*_project` 负责全量编排，`patch_pptx_slide` / `patch_docx_section`（`replace_section`/`append_block`/`insert_after`/`update_table`/`add_chart`/`add_diagram`）/ `patch_xlsx_workbook`（`add_sheet`/`update_sheet_rows`/`upsert_formulas`/`add_chart`/`update_cells`/`remove_sheet`）负责零副损伤局部改稿，配合 `search_uploaded_docs` 本地 Hybrid BM25 RAG 按需检索资料，`ToolRegistry.filter_openai_tools` 按当前格式对称裁剪 Schema。
  3. **真实报错驱动的自我修复闭环（Error-Driven Self-Repair）**：
     - 脚本生成器只管把 `=1/0` 塞进单元格就结束；我们的 `build_xlsx.py` 强制跑 **LibreOffice 无头重算 → `openpyxl(..., data_only=True)` 逐格扫描** 全部 8 类公式错误（`#REF!`、`#DIV/0!`、`#VALUE!`、`#NAME?`、`#N/A`、`#NUM!`、`#NULL!`、`Err:`）并执行 **DFS 循环引用检测**。
     - 一旦检出错误（例如 `经营总览!D2` 公式 `=1/0` 算出 `#DIV/0!`），`.validation.json` 标记 `structure="failed"`，同时 `backend/agent/engine.py` 的 `_summarize_tool_result_for_llm()` 自动注入 `self_repair_instruction`，明确把出错 Sheet、单元格、原公式和修复工具提示喂回下一轮 ReAct；Agent 自主调用 `patch_xlsx_workbook(action="upsert_formulas")` 修复后再跑 `build_and_render_artifact` 复检通过，这一完整闭环已经写进 `tests/test_studio_backend.py` 与 `benchmarks/run_studio_eval.py`（当前全量回归 **122 / 122 PASS**，自动化 Eval **6 / 6 PASS**）。
  4. **跨文档状态协同（Cross-Format Workflow）**：
     - 通过 `inspect_current_artifact` 实时读取磁盘上已有工作区的紧凑结构（例如刚建好的 Excel 多表指标与公式），配合 `_has_cross_format_intent` 动态放宽工具集，Agent 可以在同一个会话里把“Excel 经营分析表”无缝延伸为“带高清图表与架构图的 Word 分析报告”或“10 页高管汇报 PPTX”，数据口径完全同源。
- **主动抛出的 Trade-off 加分项**：
  > “这里有两个有意识的工程 Trade-off：第一，Word 图表引擎我们选择纯 Pillow 自研而不是直接拉 `matplotlib` / `playwright`，换取了 **0 新增 pip 依赖、中文字体完全可控、离线技能包分发体积干净**；未来若需要散点回归或热力图等重统计图，可以在 `make_chart.py` 后置可选插件通道扩展。第二，Excel 强制走 LibreOffice 无头真实重算会带来 1–3 秒构建耗时，但它比纯正则静态检查可靠得多；我们通过 `engine.py` 的异步 `asyncio.create_task` + `side_queue` 实时推送 `artifact_progress` 进度条，把等待体验彻底透明化。”

---

### 问题 8：“如果 Agent 跑一半大纲方向偏了、多轮改乱了想回退、或者生成 25 秒时用户刷新了浏览器，你在架构上怎么处理？”

- **面试官考察点**：是否经历过真实生产环境的三大“长任务失控现场”（中途纠偏、操作可逆性、弱网/刷新断连），能否把 Agent 从脆弱的“单次 HTTP 流式请求”升级为 **可暂停、可回滚、可断线续流的持久化状态机**。
- **30 秒核心结论**：
  > “在 Office-Agent `v0.4.0` 中，我把这三个生产难题统一收口为 **‘HITL 检查点中断恢复 + IR 级非破坏性版本回滚 + 后台解耦 RunManager 断线续流 SSE’** 三件套：大纲生成后可在 SQLite `pending_checkpoints` 挂起人工编辑再续跑，每次 QA 通过自动快照 `.versions/vN/` 支持语义 Diff 与一键回退，后台 `asyncio.Task` 搭配单调递增 `Last-Event-ID` 让刷新浏览器零丢进度、零中止构建。”
- **结合代码展开话术**：
  1. **中途纠偏：HITL `pending_checkpoints` Interrupt & Resume**：
     - 在 `POST /api/sessions/{id}/chat` 引入 `require_outline_approval` 开关（对应前端 Composer 的「大纲先审」按钮）。当 Agent 执行完 `write_outline` 写入 `outline.md` 后，`backend/agent/engine.py` 不会盲目继续耗费大量 Output Token 生成全文，而是把当前大纲与完整恢复状态持久化进 SQLite 第 7 张表 **`pending_checkpoints`**，并发射第 15 类 SSE 事件 **`approval_required`** 暂停运行；
     - 前端 `ProcessTimeline.tsx` 内联渲染可编辑的 **`OutlineApprovalCard`**，用户可直接增删改每一页/每节大纲，点确认后调用 `POST /api/sessions/{id}/runs/{run_id}/resume`，触发 `resume_agent_turn()` 带着修订大纲恢复 ReAct 编排、编译与 QA 渲染闭环。
  2. **多轮改乱回退：`.versions/v{N}/` 非破坏性版本快照与语义 Diff**：
     - 在 `backend/templates/versioning.py` 实现了 `create_version_snapshot`、`list_versions`、`diff_versions` 与 `restore_version_snapshot`：每当 `build_and_render_artifact` 通过 QA 校验后，自动将权威 IR 源码（`artifact.json`、`deck-spec.json` / `document.json` / `workbook.json`、`outline.md`、`theme.js`、`anim.json` 等）原子快照到隐藏目录 `.versions/v{N}/` 并更新 `.versions/index.json`；
     - 通过 `GET /api/sessions/{id}/versions`、`GET /api/sessions/{id}/versions/diff` 与 `POST /api/sessions/{id}/versions/{version}/rollback` 暴露给右侧 Workbench 第 4 页签 **「版本 Versions」**，不仅能看结构级语义 Diff（增删了哪页、改了哪个公式/图表），而且回滚采用 **非破坏性策略**——恢复历史 IR、重新编译渲染并生成一个全新递增版本号 `v{N+1}`，绝不覆盖抹除审计历史。
  3. **刷新/断网不中断：后台解耦 `RunManager` + 单调 `Last-Event-ID` 续流**：
     - 在 `backend/agent/run_manager.py` 中，Agent 执行彻底脱离发起请求时的 HTTP 响应协程，运行在独立后台 `asyncio.Task` 里；每条 SSE 事件都分配 1-based 单调递增序号 `id: <seq>` 写入内存事件缓冲并通过 `asyncio.Condition` 广播；
     - 浏览器第 25 秒刷新后，前端 `App.tsx` 加载会话时自动调用 `GET /api/sessions/{id}/active-run`（同时联合检查内存活跃 Run 与 SQLite `pending_checkpoints`，即使后端重启也能恢复挂起的大纲审批卡），拿到 `run_id` 后连接 `GET /api/runs/{run_id}/events?after_seq=<N>`（同时遵循标准 `Last-Event-ID` 请求头），先精准补放错过的事件，再无缝接管实时流直到 `run_complete` / `approval_required` / `error`。
- **主动抛出的 Trade-off 加分项**：
  > “这里面做了三个很克制的工程取舍：第一，**HITL 断点默认做成可选开关且只卡在‘大纲确认’这一杠杆率最高的节点**，避免每调一个工具就弹窗制造‘审批疲劳’；第二，**版本快照只保存 KB 级的声明式 IR 源文件，不囤积几十 MB 的 `.pptx`/PNG 二进制**，回滚时交由确定性编译器秒级重建，换取极低磁盘占用和 100% 源码一致性；第三，**`RunManager` 采用‘内存有界缓冲（`max_retained_runs` 自动淘汰已完成旧 Run）+ SQLite 持久化检查点/最终消息’的混合架构**，无需引入 Redis/Celery 等重型中间件即可在单机 Studio 实现断线续流与跨重启恢复审批，未来横向扩展多 Worker 时再把事件缓冲替换为 Redis Streams，上层 SSE 协议与前端代码零改动。”

---

### 延伸阅读

- [Office-Agent 工程架构精读指南](agent-architecture-guide.md)（核心设计哲学、三格式对称闭环、16 个工具、15 类 SSE 协议、HITL/版本/断线续流状态机与标准 MCP 总览）
- [v0.4.0 发布说明（HITL 断点审批、版本回滚、断线续流与全栈 CI）](RELEASE_NOTES_v0.4.0.md)
- [自动化评测报告（latest-eval.md）](../benchmarks/reports/latest-eval.md)（RAG 省 67.4% Token 与红线压缩降 56.4% 实测基线）
- [v0.3.0 发布说明与实测指标](RELEASE_NOTES_v0.3.0.md)
- [MCP Server 集成指南](mcp-server-guide.md)
- [底层确定性引擎与质量门禁](architecture.md)
- [验证记录与诚实边界](validation.md)
- [项目总览与快速启动](../README.md)
