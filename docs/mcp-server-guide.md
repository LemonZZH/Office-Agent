# Office-Agent MCP Server 集成指南（`office-agent-mcp`）

`backend/mcp_server.py` 是 **Office-Agent** 内置的标准 **Model Context Protocol (MCP)** JSON-RPC 2.0 `stdio` 服务端，让任何支持 MCP 的宿主（**Claude Code、Cursor、Codex、Antigravity** 等）都能直接调用 Office-Agent 的三格式文档编排、局部手术刀改稿、一键换肤、本地 Hybrid BM25 RAG 检索、模板库、长期偏好记忆与确定性 QA 构建流水线。

---

## 一、核心特性与协议规范

| 属性 | 说明 |
|---|---|
| **服务标识** | `office-agent-mcp` · `v0.3.0` |
| **MCP 协议版本** | `2024-11-05`（标准 JSON-RPC 2.0 over `stdio`） |
| **外部 SDK 依赖** | **零新增 MCP SDK 依赖**（纯 Python 标准库实现；复用项目已有核心办公与 Studio 后端依赖） |
| **帧格式兼容** | 默认换行分隔 JSON Lines，透明兼容 `Content-Length` 头部帧 |
| **日志隔离** | 所有运行日志严格输出至 `stderr`，保证 `stdout` 100% 仅包含合法 JSON-RPC 帧 |
| **能力范围** | **15 个标准 MCP Tools** + **3 个只读 MCP Resources** |
| **路径安全** | 通过 `_sanitize_workspace_name` 与 `is_relative_to(workspace_root)` 阻止目录穿越 |

---

## 二、快速自检与启动命令

在仓库根目录执行以下命令，可立即检查依赖并打印全部 15 个工具的完整 JSON Schema：

```bash
# 查看全部 15 个 MCP Tools 与 serverInfo（立即退出，不阻塞 stdio）
python3 -m backend.mcp_server --list-tools

# 通过 npm 快捷脚本启动 MCP stdio 服务
npm run studio:mcp
```

### 支持的 CLI 参数

```bash
python3 -m backend.mcp_server \
  [--workspace <dir>] \
  [--workspace-root <dir>] \
  [--memory-root <dir>] \
  [--list-tools]
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--workspace <dir>` | `<workspace-root>/mcp-default` | 调用工具省略 `workspace_name` 时的默认工作区目录 |
| `--workspace-root <dir>` | `decks/studio` | 命名工作区根目录（传入 `workspace_name` 时在此目录下隔离创建） |
| `--memory-root <dir>` | `memory/` | 长期偏好记忆与 `studio.sqlite3` 存放根目录 |
| `--list-tools` | `false` | 以 JSON 格式输出 `serverInfo` 与全部 15 个工具 Schema 后退出 |

---

## 三、主流客户端开箱配置（直接复制使用）

> 请将示例中的 `/path/to/Office-Agent` 替换为你本机的实际仓库绝对路径（确保该环境已安装 `npm ci` 与 `python3 -m pip install -r requirements.txt -r backend/requirements.txt`）。

### 1. Claude Code（项目 `.mcp.json` 或 `~/.claude.json`）

```json
{
  "mcpServers": {
    "office-agent": {
      "command": "python3",
      "args": ["-m", "backend.mcp_server"],
      "cwd": "/path/to/Office-Agent"
    }
  }
}
```

### 2. Cursor（`.cursor/mcp.json` 或全局 Cursor MCP 设置）

```json
{
  "mcpServers": {
    "office-agent": {
      "command": "python3",
      "args": ["-m", "backend.mcp_server"],
      "cwd": "/path/to/Office-Agent"
    }
  }
}
```

### 3. Antigravity（MCP Servers 配置）

```json
{
  "mcpServers": {
    "office-agent": {
      "command": "python3",
      "args": ["-m", "backend.mcp_server"],
      "cwd": "/path/to/Office-Agent"
    }
  }
}
```

### 4. Codex CLI（`~/.codex/config.toml`）

```toml
[mcp_servers.office-agent]
command = "python3"
args = ["-m", "backend.mcp_server"]
cwd = "/path/to/Office-Agent"
```

> 若使用独立虚拟环境（如 `.venv`），将 `command` 改为 `/path/to/Office-Agent/.venv/bin/python` 即可。

---

## 四、全部 15 个 MCP Tools 速查表

所有工作区类工具均支持可选参数 `workspace_name`（隔离于 `workspace_root/<workspace_name>`），未传时默认落在 `--workspace` 或 `mcp-default`。

| # | 分类 | MCP Tool 名称 | 必填参数 | 核心能力说明 |
|---:|---|---|---|---|
| 1 | 模板与记忆 | `office_list_templates` | — | 列出内置 14 套高审美模板及用户自定义模板（可按 `artifact_type`、`include_custom` 过滤） |
| 2 | 模板与记忆 | `office_read_memory` | — | 读取跨会话长期偏好记忆、活跃事件与近期交付记录（支持按 `artifact_type` / `scenario` / `template_id` 作用域匹配） |
| 3 | 模板与记忆 | `office_record_preference` | `key`, `value` | 将明确的用户偏好追加写入事件溯源长期记忆（支持 `polarity: prefer|avoid`、作用域与置信度，自动经密钥防火墙校验） |
| 4 | 资料与 RAG | `office_ingest_file` | `file_path` | 摄入本地文件（PDF / DOCX / XLSX / XLSM / PPTX / MD / TXT / CSV / JSON / 参考图）至工作区，并自动构建本地 Hybrid BM25 索引 |
| 5 | 资料与 RAG | `office_search_docs` | `query` | 在工作区索引上执行双语（CJK + EN）Hybrid BM25 检索，返回带出处引用的 Top-K 证据切片（支持 `top_k`、`filename` 过滤） |
| 6 | PPTX 编排 | `office_create_pptx` | `title`, `slides` | 按声明式 Slide DSL 生成可编辑 PPTX 源码工作区（`theme.js` / `build.js` / `anim.json` / `deck-spec.json`），支持 `build` / `render` |
| 7 | PPTX 改稿 | `office_patch_pptx_slide` | `slide_number`, `patch` | 单页手术刀改稿（1-indexed），仅修订目标页并保持其余页与 `theme.js` 不变，默认 `build=true` |
| 8 | DOCX 编排 | `office_create_docx` | `title`, `blocks` | 生成带封面元信息、目录、表格、Callout、5 类高 DPI 数据图表与 3 类结构图示的 Word 工作区（`document.json`），支持 `build` / `render` |
| 9 | DOCX 改稿 | `office_patch_docx_section` | `action` | 手术刀修订 Word 文档，支持 `replace_section` / `append_block` / `insert_after` / `update_table` / `add_chart` / `add_diagram`，默认 `build=true` |
| 10 | XLSX 编排 | `office_create_xlsx` | `title`, `sheets` | 生成多 Sheet、跨表公式、汇总双底线、数字/条件格式与原生多图的 Excel 工作区（`workbook.json`），支持 `build` / `render` |
| 11 | XLSX 改稿 | `office_patch_xlsx_workbook` | `action` | 增量修订工作簿，支持 `add_sheet` / `update_sheet_rows` / `upsert_formulas` / `add_chart` / `update_cells` / `remove_sheet`，默认 `build=true` |
| 12 | 换肤与检查 | `office_retheme_workspace` | — | 跨 PPTX / DOCX / XLSX 一键切换模板（`template_id`）或色板覆盖（`palette_override`），正文与公式完整保留 |
| 13 | 换肤与检查 | `office_inspect_workspace` | — | 读取当前工作区的紧凑结构清单（逐页版式/章节/工作表公式/最新 QA 摘要）与本地 RAG 索引统计 |
| 14 | 编译与 QA | `office_build_and_validate` | — | 运行 `build_deck.py` / `build_docx.py` / `build_xlsx.py` 编译产物、执行确定性 QA（含 Excel LibreOffice 重算公式查错）并可选渲染 PNG |
| 15 | 模板沉淀 | `office_save_template` | `name` | 从现有工作区提取配色与结构骨架，持久化为可复用的自定义模板（`memory/custom-templates/`） |

---

## 五、全部 3 个只读 MCP Resources

客户端可通过 `resources/list` 与 `resources/read` 直接订阅或读取以下只读状态资源（均返回 `application/json`）：

| Resource URI | 名称 | 返回内容 |
|---|---|---|
| `office-agent://templates` | Office-Agent Templates | 全部内置 14 套模板与用户已保存自定义模板的完整元数据列表 |
| `office-agent://memory/profile` | User Preference Memory Profile | 长期偏好记忆概览、物化规则与可读 `profile.md` 内容 |
| `office-agent://workspaces` | Office-Agent Workspaces | 当前 `workspace_root` 下已有工作区目录及其产物状态列表 |

---

## 六、典型调用链路示例

在支持 MCP 的宿主对话中，可以直接提出复合办公需求，例如：

1. **资料入库 + 精准检索**：`office_ingest_file` 摄入 50 页 PDF 白皮书 → `office_search_docs` 按中英双语关键词召回 Top-3 证据切片（避免全文塞爆上下文）。
2. **三格式生成 + 确定性验证**：`office_list_templates` 选定模板 → `office_create_pptx` / `office_create_docx` / `office_create_xlsx` 生成源码工作区 → `office_build_and_validate(render=true)` 完成编译、QA 门禁与 PNG 渲染。
3. **局部改稿 + 故障公式自修**：`office_inspect_workspace` 读取当前结构 → `office_patch_pptx_slide` / `office_patch_docx_section` / `office_patch_xlsx_workbook` 精准修补并自动重检。

---

### 延伸阅读

- [项目总览与三种使用形态](../README.md)
- [v0.3.0 发布说明与实测指标](RELEASE_NOTES_v0.3.0.md)
- [Office-Agent 工程架构精读指南](agent-architecture-guide.md)
- [自动化评测报告（latest-eval.md）](../benchmarks/reports/latest-eval.md)
