"""Tool Registry and async tool executors for the Office-Agent Studio ReAct loop.

Each tool exposes an OpenAI-compatible JSON Schema (consumed by DeepSeek V3 /
OpenAI-compatible models / DemoRuleProvider) and executes real Office-Agent
engine operations inside the session's isolated workspace.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any
from urllib.parse import quote
import uuid

from openpyxl import load_workbook

from backend.config import MEMORY_ROOT, SCRIPTS_DIR, SKILL_ROOT, get_node_path
from backend.ingestion.file_reader import format_file_for_prompt, load_ingested_file
from backend.ingestion.rag_index import search_workspace_docs
from backend.memory.store import StudioStore
from backend.templates.office_composers import (
    compose_docx_workspace,
    compose_xlsx_workspace,
    inspect_workspace_artifact,
    patch_docx_section,
    patch_xlsx_workbook,
)
from backend.templates.pptx_composer import (
    compose_pptx_workspace,
    patch_pptx_slide,
    retheme_workspace,
)
from backend.templates.registry import (
    get_default_template,
    get_template,
    list_templates as registry_list_templates,
    save_template_from_workspace,
)
from backend.templates.versioning import create_version_snapshot


TOOL_LABELS: dict[str, str] = {
    "read_memory_context": "读取长期偏好记忆",
    "list_templates": "浏览设计模板库",
    "read_uploaded_file": "解析已上传参考资料",
    "search_uploaded_docs": "RAG 检索参考文档切片",
    "write_outline": "规划结构大纲",
    "inspect_current_artifact": "检查当前文档结构",
    "generate_pptx_project": "编排 PPTX 演示源码",
    "patch_pptx_slide": "精准修订单页幻灯片",
    "generate_docx_project": "生成 DOCX 文档源码",
    "patch_docx_section": "局部修改 Word 章节/插图",
    "generate_xlsx_project": "构建 XLSX 工作簿源码",
    "patch_xlsx_workbook": "增量修改 Excel 表/公式/图表",
    "retheme_current_artifact": "一键切换视觉模板风格",
    "build_and_render_artifact": "编译产物、执行 QA 与渲染预览",
    "save_current_as_template": "保存为自定义模板",
    "propose_memory_preference": "提议记录长期偏好",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _natural_sort_key(path: Path) -> tuple[Any, ...]:
    parts = re.split(r"(\d+)", path.name.lower())
    return tuple(int(p) if p.isdigit() else p for p in parts)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _detect_workspace_artifact_type(workspace_dir: Path, fallback: str = "pptx") -> str:
    manifest_path = workspace_dir / "artifact.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            atype = str(manifest.get("artifact_type") or "").strip().lower()
            if atype in {"pptx", "docx", "xlsx"}:
                return atype
        except (OSError, json.JSONDecodeError):
            pass
    if (workspace_dir / "build.js").is_file() or (workspace_dir / "deck-spec.json").is_file():
        return "pptx"
    if (workspace_dir / "document.json").is_file():
        return "docx"
    if (workspace_dir / "workbook.json").is_file():
        return "xlsx"
    return fallback if fallback in {"pptx", "docx", "xlsx"} else "pptx"


def _list_editable_source_files(workspace_dir: Path) -> list[str]:
    """Return relative paths of human-inspectable source files in the workspace."""
    priority = [
        "outline.md",
        "brief.md",
        "deck-spec.json",
        "theme.js",
        "build.js",
        "anim.json",
        "document.json",
        "workbook.json",
        "artifact.json",
        "decision-record.json",
    ]
    found: list[str] = []
    seen: set[str] = set()
    for name in priority:
        if (workspace_dir / name).is_file():
            found.append(name)
            seen.add(name)
    for item in sorted(workspace_dir.iterdir(), key=lambda p: p.name.lower()):
        if not item.is_file() or item.name in seen or item.name.startswith("."):
            continue
        if item.suffix.lower() in {".json", ".md", ".js", ".txt", ".csv"}:
            found.append(item.name)
            seen.add(item.name)
    return found


def _extract_xlsx_sheets_preview(xlsx_path: Path, max_rows: int = 40, max_cols: int = 16) -> list[dict[str, Any]]:
    """Extract interactive sheet table previews + formula list from a built XLSX."""
    if not xlsx_path.is_file():
        return []
    sheets: list[dict[str, Any]] = []
    try:
        wb_val = load_workbook(xlsx_path, data_only=True, read_only=True)
        wb_f = load_workbook(xlsx_path, data_only=False, read_only=True)
    except Exception:
        return []

    try:
        for name in wb_f.sheetnames:
            ws_f = wb_f[name]
            ws_v = wb_val[name] if name in wb_val.sheetnames else ws_f

            raw_rows_v = list(ws_v.iter_rows(max_row=max_rows, max_col=max_cols, values_only=True))
            raw_rows_f = list(ws_f.iter_rows(max_row=max_rows, max_col=max_cols, values_only=True))

            # Trim completely empty trailing rows
            while raw_rows_f and all(c is None for c in raw_rows_f[-1]):
                raw_rows_f.pop()
                if len(raw_rows_v) > len(raw_rows_f):
                    raw_rows_v.pop()

            max_c = 0
            for row in raw_rows_f:
                for idx in range(len(row) - 1, -1, -1):
                    if row[idx] is not None:
                        max_c = max(max_c, idx + 1)
                        break
            max_c = max(max_c, 1)

            display_rows: list[list[Any]] = []
            formulas: list[dict[str, Any]] = []
            for r_idx, f_row in enumerate(raw_rows_f):
                v_row = raw_rows_v[r_idx] if r_idx < len(raw_rows_v) else f_row
                out_row: list[Any] = []
                for c_idx in range(max_c):
                    f_val = f_row[c_idx] if c_idx < len(f_row) else None
                    v_val = v_row[c_idx] if c_idx < len(v_row) else None
                    if isinstance(f_val, str) and f_val.startswith("="):
                        col_letter = chr(ord("A") + c_idx) if c_idx < 26 else f"C{c_idx + 1}"
                        formulas.append(
                            {
                                "cell": f"{col_letter}{r_idx + 1}",
                                "formula": f_val,
                                "value": v_val,
                            }
                        )
                        val = v_val if v_val is not None else f_val
                    else:
                        val = v_val if v_val is not None else f_val

                    if isinstance(val, float):
                        val = round(val, 4)
                    elif val is not None and not isinstance(val, (str, int, float, bool)):
                        val = str(val)
                    out_row.append(val)
                display_rows.append(out_row)

            columns = [str(c) if c is not None else f"列{i + 1}" for i, c in enumerate(display_rows[0])] if display_rows else []
            sheets.append(
                {
                    "name": name,
                    "columns": columns,
                    "rows": display_rows,
                    "row_count": len(display_rows),
                    "formula_count": len(formulas),
                    "formulas": formulas,
                }
            )
    finally:
        wb_val.close()
        wb_f.close()

    return sheets


def _extract_docx_summary(workspace_dir: Path) -> dict[str, Any] | None:
    doc_path = workspace_dir / "document.json"
    if not doc_path.is_file():
        return None
    try:
        spec = json.loads(doc_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    blocks = spec.get("blocks") or []
    headings = [str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("kind") == "heading"]
    table_count = sum(1 for b in blocks if isinstance(b, dict) and b.get("kind") in {"table", "kv_grid"})
    chart_count = sum(1 for b in blocks if isinstance(b, dict) and b.get("kind") == "chart")
    diagram_count = sum(1 for b in blocks if isinstance(b, dict) and b.get("kind") == "diagram")
    word_count = 0
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if b.get("text"):
            word_count += len(str(b["text"]))
        for item in b.get("items") or []:
            word_count += len(str(item))
    return {
        "headings": headings[:12],
        "table_count": table_count,
        "chart_count": chart_count,
        "diagram_count": diagram_count,
        "has_toc": bool(spec.get("toc", True)),
        "word_count": word_count,
    }


def build_artifact_payload(
    workspace_dir: Path,
    workspace_name: str,
    artifact_type: str | None = None,
) -> dict[str, Any] | None:
    """Inspect a built workspace and assemble the frontend `ArtifactPayload`."""
    atype = artifact_type or _detect_workspace_artifact_type(workspace_dir)
    ext = {"pptx": "pptx", "docx": "docx", "xlsx": "xlsx"}.get(atype, "pptx")
    output_file = workspace_dir / f"{workspace_name}.{ext}"
    if not output_file.is_file():
        # Fall back to any file matching *.ext in workspace root
        candidates = sorted(workspace_dir.glob(f"*.{ext}"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            return None
        output_file = candidates[0]

    validation_file = output_file.with_suffix(".validation.json")
    validation: dict[str, Any] | None = None
    if validation_file.is_file():
        try:
            validation = json.loads(validation_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            validation = None

    # Discover rendered PNG previews
    cache_ver = int(output_file.stat().st_mtime)
    render_root = workspace_dir / "render" / output_file.stem
    preview_urls: list[str] = []
    if render_root.is_dir():
        pngs = sorted(render_root.rglob("*.png"), key=_natural_sort_key)
        for png in pngs:
            rel = png.relative_to(workspace_dir / "render").as_posix()
            encoded_rel = "/".join(quote(part) for part in rel.split("/"))
            preview_urls.append(f"/api/workspaces/{quote(workspace_name)}/render/{encoded_rel}?v={cache_ver}")

    qa_status = "passed"
    if isinstance(validation, dict):
        if validation.get("structure") == "failed" or validation.get("formula_errors"):
            qa_status = "failed"
        elif validation.get("issues"):
            qa_status = "warning"
        elif validation.get("structure") == "passed":
            qa_status = "passed"

    sheets = _extract_xlsx_sheets_preview(output_file) if atype == "xlsx" else None
    doc_summary = _extract_docx_summary(workspace_dir) if atype == "docx" else None

    if atype == "xlsx":
        page_count = len(sheets or [])
    elif preview_urls:
        page_count = len(preview_urls)
    elif isinstance(validation, dict) and isinstance(validation.get("motion"), list):
        page_count = len(validation["motion"])
    elif atype == "pptx" and (workspace_dir / "deck-spec.json").is_file():
        try:
            ds = json.loads((workspace_dir / "deck-spec.json").read_text(encoding="utf-8"))
            page_count = len(ds.get("slides") or [])
        except Exception:
            page_count = 0
    else:
        page_count = max(1, len(preview_urls))

    payload: dict[str, Any] = {
        "workspace_name": workspace_name,
        "artifact_type": atype,
        "filename": output_file.name,
        "download_url": f"/api/workspaces/{quote(workspace_name)}/download/{quote(output_file.name)}?v={cache_ver}",
        "preview_urls": preview_urls,
        "page_count": page_count,
        "qa_status": qa_status,
        "validation": validation,
        "source_files": _list_editable_source_files(workspace_dir),
    }
    if sheets is not None:
        payload["sheets"] = sheets
    if doc_summary is not None:
        payload["doc_summary"] = doc_summary
    return payload


@dataclass
class ToolContext:
    """Mutable per-turn execution context shared across all tool invocations."""

    session_id: str
    workspace_name: str
    workspace_dir: Path
    store: StudioStore
    event_queue: asyncio.Queue[tuple[str, dict[str, Any]]] | None = None
    artifact_type: str = "pptx"
    template_id: str | None = None
    last_artifact: dict[str, Any] | None = None

    async def emit(self, event_type: str, data: dict[str, Any]) -> None:
        if self.event_queue is not None:
            await self.event_queue.put((event_type, data))


class ToolRegistry:
    """Registers OpenAI-compatible tool definitions and dispatches async execution."""

    def get_openai_tools(
        self,
        *,
        artifact_type: str | None = None,
        has_existing_artifact: bool | None = None,
        has_uploaded_files: bool | None = None,
    ) -> list[dict[str, Any]]:
        """Return OpenAI / DeepSeek function-calling schemas (16 tools total).

        Supports dynamic filtering by locked ``artifact_type``,
        ``has_existing_artifact``, and ``has_uploaded_files`` to trim unused
        tool schemas and save prompt tokens.
        """
        all_tools = [
            {
                "type": "function",
                "function": {
                    "name": "read_memory_context",
                    "description": "读取用户的长期偏好记忆和历史交付记录，用于保持个人风格一致性。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                            "scenario": {"type": "string", "description": "可选业务场景，如 report / software / governance / technical"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "list_templates",
                    "description": "列出可用的内置高审美设计模板及用户自定义保存的模板。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_uploaded_file",
                    "description": "读取当前会话中用户上传并已解析的参考文件全文摘要、数据片段或参考图配色。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filename": {"type": "string", "description": "文件名或文件 ID"},
                        },
                        "required": ["filename"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "search_uploaded_docs",
                    "description": (
                        "使用本地 Hybrid BM25（中英双语）在当前会话已上传的参考文档切片中精准检索关键事实、数据与章节，"
                        "返回带出处引用（[文件名 | 页码/章节]）的受控证据片段。面对长文档或多份资料时优先使用此工具以节省上下文 Token。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "中文或英文检索问题/关键词"},
                            "top_k": {
                                "type": "integer",
                                "default": 5,
                                "minimum": 1,
                                "maximum": 20,
                                "description": "返回最相关的切片数量（默认 5）",
                            },
                            "filename": {"type": "string", "description": "可选：限定在某个已上传文件名内检索"},
                        },
                        "required": ["query"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "write_outline",
                    "description": "将规划好的分页/分节/工作表大纲写入 outline.md，并在聊天室中实时渲染大纲预览卡片。生成新文档前必须先调用此工具。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                            "template_id": {"type": "string"},
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "index": {"type": "integer"},
                                        "title": {"type": "string"},
                                        "summary": {"type": "string"},
                                        "layout": {"type": "string"},
                                        "points": {"type": "array", "items": {"type": "string"}},
                                    },
                                    "required": ["index", "title"],
                                },
                            },
                        },
                        "required": ["title", "artifact_type", "items"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "inspect_current_artifact",
                    "description": (
                        "读取当前工作区已有 PPTX / DOCX / XLSX 产物的紧凑结构清单（页面/章节/图表/工作表/公式摘要），"
                        "用于执行精准局部改稿或跨格式转换（如将 Excel 看板转成 Word 分析报告或 PPT 汇报）。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {},
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_pptx_project",
                    "description": (
                        "根据结构化幻灯片规格生成完整的 PPTX 源码工作区（theme.js、build.js、anim.json、outline.md、artifact.json）。"
                        "支持的页面 layout：cover, agenda, kpi_grid, two_column, process, cards, chart_insight, table_summary, quote, closing。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "subtitle": {"type": "string"},
                            "template_id": {"type": "string", "description": "模板 ID，例如 pptx-executive-ivory / pptx-midnight-keynote"},
                            "scenario": {"type": "string"},
                            "motion_style": {"type": "string", "enum": ["narrative", "subtle", "static"]},
                            "slides": {
                                "type": "array",
                                "description": "每页幻灯片配置，建议 5-8 页，连续两页尽量不重复相同 layout",
                                "items": {"type": "object"},
                            },
                            "sources": {"type": "array", "items": {"type": "object"}},
                        },
                        "required": ["title", "slides"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "patch_pptx_slide",
                    "description": (
                        "外科手术式精准修改已有 PPTX 工作区中的单页幻灯片（1-indexed），保留其余所有页面与 theme.js 配色不变，大幅节省重写 Token。"
                        "修改完成后请调用 build_and_render_artifact 重新编译渲染。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "slide_number": {"type": "integer", "minimum": 1, "description": "要修改的页码（从 1 开始）"},
                            "patch": {
                                "type": "object",
                                "description": "要局部更新的字段（如 title, subtitle, layout, bullets, metrics, columns, steps, cards, chart, headers, rows, table, quote, takeaway, notes）",
                            },
                        },
                        "required": ["slide_number", "patch"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_docx_project",
                    "description": (
                        "生成带品牌主题配色、高分辨率数据图表与架构/流程示意图的 Word 文档源码（document.json、artifact.json、outline.md、brief.md）。"
                        "blocks 支持 kind：heading (level 1-3)、paragraph、bullets (items[])、callout (title, text)、"
                        "kv_grid (items: [[k,v],...])、table (rows: [[...]])、quote (text, attribution)、page_break、"
                        "chart (chart_type: bar|horizontal_bar|line|pie|donut, title, categories, series:[{name,values}], unit?, caption?)、"
                        "diagram (diagram_type: flow|architecture|matrix, title, nodes|layers|quadrants, caption?)。"
                        "建议每份方案/报告至少配置 1 张 chart 与 1 张 diagram。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "subtitle": {"type": "string"},
                            "template_id": {"type": "string", "description": "DOCX 模板 ID，如 docx-executive-proposal / docx-tech-spec / docx-annual-report / docx-meeting-minutes"},
                            "toc": {"type": "boolean"},
                            "cover_meta": {
                                "description": "可选封面元信息键值对（对象或 [{label, value}] 数组）",
                                "oneOf": [
                                    {"type": "object"},
                                    {"type": "array", "items": {"type": "object"}},
                                ],
                            },
                            "blocks": {
                                "type": "array",
                                "description": "文档内容块数组，支持 heading/paragraph/bullets/callout/kv_grid/table/quote/chart/diagram/page_break",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "kind": {
                                            "type": "string",
                                            "enum": [
                                                "heading",
                                                "paragraph",
                                                "bullets",
                                                "callout",
                                                "kv_grid",
                                                "table",
                                                "quote",
                                                "chart",
                                                "diagram",
                                                "page_break",
                                            ],
                                        },
                                        "level": {"type": "integer"},
                                        "text": {"type": "string"},
                                        "title": {"type": "string"},
                                        "subtitle": {"type": "string"},
                                        "caption": {"type": "string"},
                                        "items": {"type": "array"},
                                        "rows": {"type": "array"},
                                        "chart_type": {"type": "string", "enum": ["bar", "horizontal_bar", "line", "pie", "donut"]},
                                        "categories": {"type": "array", "items": {"type": "string"}},
                                        "series": {"type": "array", "items": {"type": "object"}},
                                        "unit": {"type": "string"},
                                        "diagram_type": {"type": "string", "enum": ["flow", "architecture", "matrix"]},
                                        "nodes": {"type": "array", "items": {"type": "object"}},
                                        "layers": {"type": "array", "items": {"type": "object"}},
                                        "quadrants": {"type": "array", "items": {"type": "object"}},
                                    },
                                    "required": ["kind"],
                                },
                            },
                            "sources": {"type": "array", "items": {"type": "object"}},
                            "revisions": {"type": "array", "items": {"type": "object"}},
                        },
                        "required": ["title", "blocks"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "patch_docx_section",
                    "description": (
                        "外科手术式增量修改已有 Word 文档（新增数据图表、新增架构/流程图、更新表格、替换或插入指定章节），"
                        "保留其余所有章节与主题配色不变。修改完成后请调用 build_and_render_artifact 重新编译渲染。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "enum": [
                                    "replace_section",
                                    "append_block",
                                    "insert_after",
                                    "update_table",
                                    "add_chart",
                                    "add_diagram",
                                ],
                                "description": "增量修改操作类型",
                            },
                            "target": {"type": "string", "description": "目标章节标题（支持模糊匹配，用于 replace_section/insert_after/add_chart/add_diagram/update_table）"},
                            "section_index": {"type": "integer", "minimum": 1, "description": "目标一级章节序号（1-indexed，可选）"},
                            "table_index": {"type": "integer", "minimum": 0, "description": "目标表格索引（0-indexed，用于 update_table）"},
                            "new_title": {"type": "string", "description": "replace_section 时可选替换章节标题"},
                            "block": {"type": "object", "description": "单个新增或替换块（用于 append_block/insert_after）"},
                            "blocks": {"type": "array", "items": {"type": "object"}, "description": "多个块（用于 replace_section/insert_after/append_block）"},
                            "rows": {"type": "array", "description": "新的二维表格行数据（用于 update_table）"},
                            "chart": {"type": "object", "description": "图表规格（用于 add_chart，含 chart_type/title/categories/series/unit/caption）"},
                            "diagram": {"type": "object", "description": "结构图规格（用于 add_diagram，含 diagram_type/title/nodes|layers|quadrants/caption）"},
                        },
                        "required": ["action"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "generate_xlsx_project",
                    "description": (
                        "生成带主题配色、多表联动、原生 Excel 公式、金融数字格式、条件格式与多图表的工作簿源码（workbook.json、artifact.json、outline.md、brief.md）。"
                        "建议采用多表结构（如 经营总览 Dashboard + 月度明细 + 预算假设）："
                        "支持 totals_row、number_formats、conditional_formats (color_scale|data_bar|threshold)、"
                        "charts[]（type: bar|line|pie|doughnut|area，支持 source_sheet 跨表引用绘制看板图表）、freeze_panes、auto_filter。"
                        "请确保公式引用的每个单元格与工作表名全部有效且无除以零错误。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "template_id": {"type": "string", "description": "XLSX 模板 ID，如 xlsx-ops-kpi / xlsx-financial-pl / xlsx-project-budget / xlsx-sales-pipeline"},
                            "sheets": {
                                "type": "array",
                                "description": "工作表列表，建议 2-4 张表（含跨表公式联动）",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "rows": {"type": "array"},
                                        "formulas": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "cell": {"type": "string"},
                                                    "value": {"type": "string"},
                                                },
                                                "required": ["cell", "value"],
                                            },
                                        },
                                        "totals_row": {"oneOf": [{"type": "boolean"}, {"type": "integer"}]},
                                        "number_formats": {"type": "object"},
                                        "conditional_formats": {"type": "array", "items": {"type": "object"}},
                                        "charts": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "type": {"type": "string", "enum": ["bar", "line", "pie", "doughnut", "area"]},
                                                    "title": {"type": "string"},
                                                    "source_sheet": {"type": "string", "description": "可选跨表数据源名称（用于总览看板跨表画图）"},
                                                    "min_col": {"type": "integer"},
                                                    "max_col": {"type": "integer"},
                                                    "min_row": {"type": "integer"},
                                                    "max_row": {"type": "integer"},
                                                    "cat_col": {"type": "integer"},
                                                    "cat_row": {"type": "integer"},
                                                    "anchor": {"type": "string"},
                                                },
                                            },
                                        },
                                        "freeze_panes": {"type": "string"},
                                        "auto_filter": {"type": "string"},
                                        "show_gridlines": {"type": "boolean"},
                                    },
                                    "required": ["name", "rows"],
                                },
                            },
                            "sources": {"type": "array", "items": {"type": "object"}},
                        },
                        "required": ["title", "sheets"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "patch_xlsx_workbook",
                    "description": (
                        "外科手术式增量修改已有 Excel 工作簿（新增工作表、更新行列数据/单元格、新增或修复公式、新增图表、删除工作表），"
                        "保留其余工作表与主题配置不变。尤其适用于修复公式报错（#DIV/0!、#REF! 等）或增量加表/加图。"
                        "修改完成后请调用 build_and_render_artifact 重新编译重算。"
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "enum": [
                                    "add_sheet",
                                    "update_sheet_rows",
                                    "upsert_formulas",
                                    "add_chart",
                                    "update_cells",
                                    "remove_sheet",
                                ],
                                "description": "增量修改操作类型",
                            },
                            "sheet_name": {"type": "string", "description": "目标工作表名称"},
                            "sheet": {"type": "object", "description": "完整新工作表对象（用于 add_sheet）"},
                            "rows": {"type": "array", "description": "完整行数据（用于 update_sheet_rows）"},
                            "formulas": {
                                "type": "array",
                                "description": "新增或覆盖的公式列表 [{cell, value}]（用于 upsert_formulas）",
                                "items": {"type": "object"},
                            },
                            "cells": {
                                "description": "单元格修改列表 [{cell, value}] 或 {A1: val} 字典（用于 update_cells）",
                                "oneOf": [
                                    {"type": "array", "items": {"type": "object"}},
                                    {"type": "object"},
                                ],
                            },
                            "chart": {"type": "object", "description": "图表规格（用于 add_chart，支持 type/title/source_sheet/min_col/max_col/min_row/max_row/cat_col/cat_row/anchor）"},
                            "totals_row": {"oneOf": [{"type": "boolean"}, {"type": "integer"}]},
                            "number_formats": {"type": "object"},
                            "conditional_formats": {"type": "array", "items": {"type": "object"}},
                        },
                        "required": ["action"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "retheme_current_artifact",
                    "description": "在不丢失现有正文内容的前提下，将当前工作区一键切换为另一个模板或色板。切换后请调用 build_and_render_artifact 重新编译渲染。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "template_id": {"type": "string", "description": "目标模板 ID"},
                            "palette_override": {"type": "object", "description": "可选局部色板覆写，如 {bg, primary, accent}"},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "build_and_render_artifact",
                    "description": "编译当前工作区源码，执行动效注入/公式重算/QA 门禁，并通过 LibreOffice 渲染为高清 PNG 预览图。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "render": {"type": "boolean", "default": True},
                        },
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "save_current_as_template",
                    "description": "把当前工作区的配色与结构骨架保存为用户的自定义模板，供未来复用。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "description": {"type": "string"},
                            "tags": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["name"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "propose_memory_preference",
                    "description": "当用户在对话中明确表达可复用的风格或格式偏好时，向界面发送一条可一键确认的长期记忆建议卡片（不会擅自写入）。",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string"},
                            "value": {"type": "string"},
                            "label": {"type": "string", "description": "给用户看的中文偏好描述"},
                            "reason": {"type": "string", "description": "建议记住该偏好的简短理由"},
                            "polarity": {"type": "string", "enum": ["prefer", "avoid"], "default": "prefer"},
                            "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                            "scenario": {"type": "string"},
                        },
                        "required": ["key", "value", "label"],
                    },
                },
            },
        ]
        return self.filter_openai_tools(
            all_tools,
            artifact_type=artifact_type,
            has_existing_artifact=has_existing_artifact,
            has_uploaded_files=has_uploaded_files,
        )

    @staticmethod
    def filter_openai_tools(
        tools: list[dict[str, Any]],
        *,
        artifact_type: str | None = None,
        has_existing_artifact: bool | None = None,
        has_uploaded_files: bool | None = None,
    ) -> list[dict[str, Any]]:
        """Dynamically filter OpenAI tool schemas to avoid sending irrelevant tools."""
        excluded: set[str] = set()
        if artifact_type == "pptx":
            excluded.update(
                {
                    "generate_docx_project",
                    "patch_docx_section",
                    "generate_xlsx_project",
                    "patch_xlsx_workbook",
                }
            )
        elif artifact_type == "docx":
            excluded.update(
                {
                    "generate_pptx_project",
                    "patch_pptx_slide",
                    "generate_xlsx_project",
                    "patch_xlsx_workbook",
                }
            )
        elif artifact_type == "xlsx":
            excluded.update(
                {
                    "generate_pptx_project",
                    "patch_pptx_slide",
                    "generate_docx_project",
                    "patch_docx_section",
                }
            )

        if has_existing_artifact is False:
            excluded.update(
                {
                    "patch_pptx_slide",
                    "patch_docx_section",
                    "patch_xlsx_workbook",
                    "inspect_current_artifact",
                    "retheme_current_artifact",
                    "save_current_as_template",
                }
            )
        if has_uploaded_files is False:
            excluded.update({"read_uploaded_file", "search_uploaded_docs"})

        if not excluded:
            return tools
        return [
            t for t in tools
            if (t.get("function") or {}).get("name") not in excluded
        ]

    def get_label(self, tool_name: str) -> str:
        return TOOL_LABELS.get(tool_name, tool_name)

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        ctx: ToolContext,
    ) -> tuple[bool, str, dict[str, Any]]:
        """Execute a registered tool and return `(ok, short_summary, output_dict)`."""
        handler = getattr(self, f"_tool_{tool_name}", None)
        if handler is None:
            return False, f"未知工具：{tool_name}", {"ok": False, "error": f"Unknown tool: {tool_name}"}
        try:
            return await handler(arguments or {}, ctx)
        except Exception as exc:
            return False, f"执行失败：{exc}", {"ok": False, "error": str(exc)}

    # ------------------------------------------------------------------
    # Tool Implementations
    # ------------------------------------------------------------------

    async def _tool_read_memory_context(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        overview = ctx.store.get_memory_overview(
            artifact_type=args.get("artifact_type"),
            scenario=args.get("scenario"),
        )
        prefs = overview.get("preferences") or []
        deliveries = overview.get("deliveries") or []
        summary = f"读取到 {len(prefs)} 条长期偏好与 {len(deliveries)} 条历史交付"
        return True, summary, {
            "ok": True,
            "preferences": prefs[:12],
            "applied_event_ids": overview.get("applied_event_ids", []),
            "recent_deliveries": deliveries[:5],
        }

    async def _tool_list_templates(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        atype = args.get("artifact_type")
        items = registry_list_templates(artifact_type=atype)
        compact = [
            {
                "id": t["id"],
                "name": t["name"],
                "artifact_type": t["artifact_type"],
                "scenario": t.get("scenario"),
                "is_dark": t.get("is_dark", False),
                "builtin": t.get("builtin", True),
                "tags": t.get("tags", []),
                "description": t.get("description", ""),
            }
            for t in items
        ]
        summary = f"加载 {len(compact)} 套可用{(atype or '').upper()}模板"
        return True, summary, {"ok": True, "templates": compact}

    async def _tool_read_uploaded_file(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        filename = str(args.get("filename") or "").strip()
        record = ctx.store.get_file(ctx.session_id, filename)
        if record is None:
            # Try fuzzy match by filename substring
            for candidate in ctx.store.list_files(ctx.session_id):
                if filename and filename.lower() in candidate["filename"].lower():
                    record = candidate
                    break
        if record is None:
            return False, f"未找到上传文件：{filename}", {"ok": False, "error": f"File not found: {filename}"}

        ingested = load_ingested_file(record["parsed_json_path"])
        if not ingested:
            return True, f"读取文件摘要：{record['filename']}", {
                "ok": True,
                "filename": record["filename"],
                "summary": record["summary"],
                "preview_text": record["summary"],
                "palette_hint": record.get("palette_hint"),
            }

        formatted = format_file_for_prompt(ingested, max_chars=6000)
        summary = f"已读取《{ingested['filename']}》({ingested.get('kind', 'file')}) · {len(ingested.get('chunks', []))} 个内容片段"
        return True, summary, {
            "ok": True,
            "filename": ingested["filename"],
            "kind": ingested.get("kind"),
            "summary": ingested.get("summary", ""),
            "preview_text": ingested.get("preview_text", "")[:2400],
            "palette_hint": ingested.get("palette_hint"),
            "evidence_block": formatted,
        }

    async def _tool_search_uploaded_docs(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        query = str(args.get("query") or "").strip()
        if not query:
            return False, "检索关键词不能为空", {"ok": False, "error": "Missing required parameter: query"}
        try:
            top_k = max(1, min(20, int(args.get("top_k") or 5)))
        except (TypeError, ValueError):
            top_k = 5
        filename = str(args.get("filename") or "").strip() or None

        result = search_workspace_docs(
            ctx.workspace_dir,
            query,
            top_k=top_k,
            filename=filename,
        )
        hits = result.get("hits") or []
        total_chunks = int(result.get("total_chunks") or 0)
        if hits:
            top_hit = hits[0]
            summary = (
                f"RAG 检索「{query[:22]}」命中 {len(hits)}/{total_chunks} 个切片"
                f"（Top1: {top_hit.get('filename', '')} · {top_hit.get('section', '')[:20]}）"
            )
        else:
            summary = f"RAG 检索「{query[:22]}」未在 {total_chunks} 个文档切片中命中直接相关片段"
        return True, summary, {"ok": True, **result}

    async def _tool_write_outline(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        title = str(args.get("title") or "文档大纲").strip()
        atype = str(args.get("artifact_type") or ctx.artifact_type or "pptx").strip().lower()
        template_id = args.get("template_id") or ctx.template_id
        tpl = get_template(template_id) if template_id else None
        template_name = tpl["name"] if tpl else (template_id or "默认模板")
        items = args.get("items") or []

        lines = [f"# {title}", "", f"> 类型：`{atype.upper()}` · 模板：`{template_name}` · 共 {len(items)} 项", ""]
        normalized_items: list[dict[str, Any]] = []
        for idx, item in enumerate(items, 1):
            if not isinstance(item, dict):
                item = {"index": idx, "title": str(item)}
            num = int(item.get("index") or idx)
            item_title = str(item.get("title") or f"第 {num} 节")
            item_summary = str(item.get("summary") or "")
            layout = str(item.get("layout") or "")
            points = [str(p) for p in (item.get("points") or []) if p]
            normalized_items.append(
                {
                    "index": num,
                    "title": item_title,
                    "summary": item_summary,
                    "layout": layout or None,
                    "points": points or None,
                }
            )
            lines.append(f"## {num}. {item_title}" + (f" (`{layout}`)" if layout else ""))
            if item_summary:
                lines.append(f"- {item_summary}")
            for pt in points:
                lines.append(f"  - {pt}")
            lines.append("")

        _atomic_write(ctx.workspace_dir / "outline.md", "\n".join(lines).rstrip() + "\n")

        outline_payload = {
            "title": title,
            "artifact_type": atype,
            "template_name": template_name,
            "items": normalized_items,
        }
        await ctx.emit("outline_preview", outline_payload)
        return True, f"已规划 {len(normalized_items)} 项结构大纲并写入 outline.md", {
            "ok": True,
            "outline": outline_payload,
        }

    async def _tool_inspect_current_artifact(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        inventory = inspect_workspace_artifact(ctx.workspace_dir)
        atype = str(inventory.get("artifact_type") or "none").upper()
        title = str(inventory.get("title") or "未命名")
        count = (
            inventory.get("slide_count")
            if atype == "PPTX"
            else (inventory.get("block_count") if atype == "DOCX" else inventory.get("sheet_count"))
        )
        if not count:
            return True, "当前工作区尚未生成文档产物", {"ok": True, **inventory}
        summary = f"已检查当前 {atype} 产物《{title[:24]}》结构清单（共 {count} 项）"
        return True, summary, {"ok": True, **inventory}

    async def _tool_generate_pptx_project(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        await ctx.emit("artifact_progress", {"stage": "composing", "label": "正在生成 PPTX 主题与页面源码…", "percent": 20})
        result = compose_pptx_workspace(ctx.workspace_dir, args)
        ctx.artifact_type = "pptx"
        ctx.template_id = result["template_id"]
        ctx.store.update_session(ctx.session_id, artifact_type="pptx", template_id=result["template_id"])
        summary = f"已写入 {result['slide_count']} 页 PPTX 源码（模板：{result['template_name']}）"
        return True, summary, {"ok": True, **result}

    async def _tool_patch_pptx_slide(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        slide_number = int(args.get("slide_number") or 0)
        patch = args.get("patch")
        if not isinstance(patch, dict) or not patch:
            # Allow flat arguments if LLM put title/bullets directly alongside slide_number
            patch = {k: v for k, v in args.items() if k != "slide_number" and v is not None}
        await ctx.emit(
            "artifact_progress",
            {"stage": "composing", "label": f"正在局部修订第 {slide_number} 页幻灯片源码…", "percent": 25},
        )
        result = patch_pptx_slide(ctx.workspace_dir, slide_number, patch)
        ctx.artifact_type = "pptx"
        ctx.template_id = result["template_id"]
        updated_title = (result.get("updated_slide") or {}).get("title") or f"第 {slide_number} 页"
        summary = f"已精准修订第 {slide_number} 页「{updated_title[:24]}」（其余 {result['slide_count'] - 1} 页与主题零改动）"
        return True, summary, {"ok": True, **result}

    async def _tool_generate_docx_project(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        await ctx.emit("artifact_progress", {"stage": "composing", "label": "正在生成 DOCX 文档结构、图表与主题配置…", "percent": 20})
        spec = dict(args)
        if not spec.get("template_id") and ctx.template_id:
            spec["template_id"] = ctx.template_id
        result = compose_docx_workspace(ctx.workspace_dir, spec)
        ctx.artifact_type = "docx"
        ctx.template_id = result["template_id"]
        ctx.store.update_session(ctx.session_id, artifact_type="docx", template_id=result["template_id"])
        charts = int(result.get("chart_count") or 0)
        diagrams = int(result.get("diagram_count") or 0)
        visual_note = f" · {charts} 图表 · {diagrams} 示意图" if (charts or diagrams) else ""
        summary = f"已写入 DOCX 源码（{result['block_count']} 个结构块{visual_note}，模板：{result['template_name']}）"
        return True, summary, {"ok": True, **result}

    async def _tool_patch_docx_section(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        patch_args = dict(args)
        if patch_args.get("heading_text") and not patch_args.get("target"):
            patch_args["target"] = patch_args["heading_text"]
        if patch_args.get("new_heading") and not patch_args.get("new_title"):
            patch_args["new_title"] = patch_args["new_heading"]
        action = str(patch_args.get("action") or "append_block")
        await ctx.emit(
            "artifact_progress",
            {"stage": "composing", "label": f"正在局部修改 Word 文档（{action}）…", "percent": 25},
        )
        result = patch_docx_section(ctx.workspace_dir, patch_args)
        ctx.artifact_type = "docx"
        summary = str(
            result.get("summary")
            or f"已完成 Word 局部修改（{action}，当前共 {result.get('block_count', 0)} 个内容块）"
        )
        return True, summary, {"ok": True, **result}

    async def _tool_generate_xlsx_project(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        await ctx.emit("artifact_progress", {"stage": "composing", "label": "正在生成 XLSX 多表模型、公式与图表定义…", "percent": 20})
        spec = dict(args)
        if not spec.get("template_id") and ctx.template_id:
            spec["template_id"] = ctx.template_id
        result = compose_xlsx_workspace(ctx.workspace_dir, spec)
        ctx.artifact_type = "xlsx"
        ctx.template_id = result["template_id"]
        ctx.store.update_session(ctx.session_id, artifact_type="xlsx", template_id=result["template_id"])
        charts = int(result.get("chart_count") or 0)
        summary = (
            f"已写入 XLSX 源码（{result['sheet_count']} 个工作表 · "
            f"{result['formula_count']} 个公式 · {charts} 个图表，模板：{result['template_name']}）"
        )
        return True, summary, {"ok": True, **result}

    async def _tool_patch_xlsx_workbook(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        action = str(args.get("action") or "upsert_formulas")
        await ctx.emit(
            "artifact_progress",
            {"stage": "composing", "label": f"正在增量修改 Excel 工作簿（{action}）…", "percent": 25},
        )
        result = patch_xlsx_workbook(ctx.workspace_dir, args)
        ctx.artifact_type = "xlsx"
        summary = str(
            result.get("summary")
            or f"已完成 Excel 增量修改（{action}，当前 {result.get('sheet_count', 0)} 表 · {result.get('formula_count', 0)} 公式）"
        )
        return True, summary, {"ok": True, **result}

    async def _tool_retheme_current_artifact(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        target: str | dict[str, Any] = args.get("template_id") or args.get("palette_override") or "pptx-midnight-keynote"
        result = retheme_workspace(ctx.workspace_dir, target)
        ctx.artifact_type = result["artifact_type"]
        ctx.template_id = result["template_id"]
        ctx.store.update_session(ctx.session_id, template_id=result["template_id"])
        summary = f"已切换至模板「{result['template_name']}」(`{result['template_id']}`)，正文内容完整保留"
        return True, summary, {"ok": True, **result}

    async def _tool_build_and_render_artifact(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        render = bool(args.get("render", True))
        atype = _detect_workspace_artifact_type(ctx.workspace_dir, fallback=ctx.artifact_type)
        ctx.artifact_type = atype

        script_map = {
            "pptx": SCRIPTS_DIR / "build_deck.py",
            "docx": SCRIPTS_DIR / "build_docx.py",
            "xlsx": SCRIPTS_DIR / "build_xlsx.py",
        }
        script = script_map[atype]
        cmd = [sys.executable, str(script), str(ctx.workspace_dir)]
        if render:
            cmd.append("--render")

        # Clean stale PNG renders for this workspace stem so removed slides/pages never linger
        stale_render_dir = ctx.workspace_dir / "render" / ctx.workspace_name
        if render and stale_render_dir.is_dir():
            shutil.rmtree(stale_render_dir, ignore_errors=True)

        await ctx.emit(
            "artifact_progress",
            {
                "stage": "building",
                "label": f"正在编译 {atype.upper()} 产物并执行自动化质检与渲染…",
                "percent": 45,
            },
        )

        env = dict(
            os.environ,
            OFFICE_AGENT_SKILL_ROOT=str(SKILL_ROOT),
            NODE_PATH=get_node_path(),
            OFFICE_AGENT_MEMORY_ROOT=str(MEMORY_ROOT),
            PYTHONIOENCODING="utf-8",
        )

        started = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(ctx.workspace_dir),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=180.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            return False, "构建渲染超时（>180s）", {"ok": False, "error": "Build subprocess timed out after 180s"}

        stdout = stdout_b.decode("utf-8", errors="replace").strip()
        stderr = stderr_b.decode("utf-8", errors="replace").strip()
        elapsed_ms = int((time.perf_counter() - started) * 1000)

        if proc.returncode != 0:
            err_msg = (stderr or stdout or f"exit code {proc.returncode}")[-900:]
            val_candidates = sorted(
                ctx.workspace_dir.glob("*.validation.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            disk_validation: dict[str, Any] | None = None
            if val_candidates:
                try:
                    disk_validation = json.loads(val_candidates[0].read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    disk_validation = None
            issues = (disk_validation or {}).get("issues") or []
            formula_errors = (disk_validation or {}).get("formula_errors") or []
            await ctx.emit("artifact_progress", {"stage": "error", "label": "构建或质检未通过，准备诊断修复…", "percent": 100})
            return False, f"构建/质检失败（{elapsed_ms}ms）", {
                "ok": False,
                "artifact_type": atype,
                "qa_status": "failed",
                "returncode": proc.returncode,
                "error": "; ".join(str(i) for i in issues) if issues else err_msg,
                "issues": issues,
                "formula_errors": formula_errors,
                "validation": disk_validation,
                "stdout": stdout[-500:],
                "stderr": stderr[-700:],
            }

        await ctx.emit("artifact_progress", {"stage": "finalizing", "label": "质检通过，正在装载高清预览与元数据…", "percent": 90})
        payload = build_artifact_payload(ctx.workspace_dir, ctx.workspace_name, artifact_type=atype)
        if payload is None:
            return False, "构建完成但未找到目标产物文件", {"ok": False, "error": "Built artifact file not found"}

        # Record delivery in long-term memory (best-effort)
        try:
            manifest_path = ctx.workspace_dir / "artifact.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
            ctx.store.record_delivery(
                name=str(manifest.get("title") or payload["filename"]),
                path=str((ctx.workspace_dir / payload["filename"]).resolve()),
                scenario=str(manifest.get("studio_scenario") or manifest.get("scenario") or atype),
                summary=f"{payload['page_count']} 页/表 · QA {payload['qa_status']}",
                artifact_type=atype,
                template_id=manifest.get("template") or ctx.template_id,
            )
        except Exception:
            pass

        ctx.last_artifact = payload

        # If validation found formula/structure issues, surface them cleanly so LLM can self-repair!
        validation = payload.get("validation") or {}
        issues = validation.get("issues") or []
        formula_errors = validation.get("formula_errors") or []
        charts_count = validation.get("charts")
        if charts_count is None:
            charts_count = validation.get("chart_count")
        diagrams_count = validation.get("diagrams")

        qa_metrics: dict[str, Any] = {}
        if charts_count is not None:
            qa_metrics["charts"] = charts_count
        if diagrams_count is not None:
            qa_metrics["diagrams"] = diagrams_count
        if formula_errors:
            qa_metrics["formula_errors"] = formula_errors

        if payload.get("qa_status") == "failed" or issues or formula_errors:
            await ctx.emit("artifact_progress", {"stage": "ready", "label": "交付物已生成（存在待修复项）", "percent": 100})
            await ctx.emit("artifact_ready", payload)
            err_parts = [str(i) for i in issues]
            if not err_parts and formula_errors:
                err_parts = [str(fe) for fe in formula_errors]
            return False, f"产物已生成，但质检发现 {len(err_parts) or 1} 项待修复问题", {
                "ok": False,
                "error": "; ".join(err_parts) or "QA validation failed",
                "issues": issues,
                "formula_errors": formula_errors,
                **qa_metrics,
                **payload,
            }

        # Auto-create immutable workspace version snapshot after successful build & QA
        if bool(args.get("create_snapshot", True)):
            try:
                snap = create_version_snapshot(
                    ctx.workspace_dir,
                    summary=str(args.get("snapshot_summary") or ""),
                    qa_status=str(payload.get("qa_status") or "passed"),
                )
                payload["version"] = snap["version"]
            except Exception:
                pass

        await ctx.emit("artifact_progress", {"stage": "ready", "label": "交付物已就绪", "percent": 100})
        await ctx.emit("artifact_ready", payload)

        extra_bits: list[str] = []
        if atype == "docx" and (charts_count or diagrams_count):
            extra_bits.append(f"{charts_count or 0} 图表 / {diagrams_count or 0} 示意图")
        elif atype == "xlsx" and charts_count:
            extra_bits.append(f"{charts_count} 个原生图表 · 0 公式错误")
        extra_str = (" · " + " · ".join(extra_bits)) if extra_bits else ""
        summary = (
            f"构建与质检通过（{elapsed_ms}ms）：{payload['filename']} · "
            f"{payload['page_count']} 页/表 · {len(payload['preview_urls'])} 张预览图{extra_str}"
        )
        return True, summary, {"ok": True, "duration_ms": elapsed_ms, **qa_metrics, **payload}

    async def _tool_save_current_as_template(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        name = str(args.get("name") or "").strip() or f"自定义模板 {ctx.workspace_name}"
        saved = save_template_from_workspace(
            ctx.workspace_dir,
            name=name,
            description=str(args.get("description") or ""),
            tags=args.get("tags"),
        )
        return True, f"已保存自定义模板「{saved['name']}」(`{saved['id']}`)", {"ok": True, "template": saved}

    async def _tool_propose_memory_preference(
        self, args: dict[str, Any], ctx: ToolContext
    ) -> tuple[bool, str, dict[str, Any]]:
        suggestion = {
            "id": f"memsug-{uuid.uuid4().hex[:8]}",
            "key": str(args.get("key") or "preference"),
            "value": str(args.get("value") or ""),
            "label": str(args.get("label") or f"{args.get('key')}: {args.get('value')}"),
            "reason": str(args.get("reason") or "记住此偏好后，后续新建文档将自动沿用。"),
            "polarity": str(args.get("polarity") or "prefer"),
            "artifact_type": args.get("artifact_type"),
            "scenario": args.get("scenario"),
        }
        await ctx.emit("memory_suggestion", suggestion)
        return True, f"已向用户发送偏好建议：{suggestion['label']}", {"ok": True, "suggestion": suggestion}
