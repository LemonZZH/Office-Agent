"""Symmetric DOCX & XLSX declarative composers, surgical patchers, and workspace IR inspector.

Provides the same clean declarative workspace workflow for Word (DOCX) and
Excel (XLSX) that ``pptx_composer.py`` provides for PowerPoint (PPTX):

- ``compose_docx_workspace(workspace_dir, spec)``
- ``patch_docx_section(workspace_dir, patch)``
- ``compose_xlsx_workspace(workspace_dir, spec)``
- ``patch_xlsx_workbook(workspace_dir, patch)``
- ``inspect_workspace_artifact(workspace_dir)``
"""
from __future__ import annotations

import copy
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl.utils import column_index_from_string

from backend.templates.registry import get_default_template, get_template

_PLACEHOLDER_PAT = re.compile(r"TODO|xxx|lorem|\[insert|占位|待补充", re.IGNORECASE)
_CELL_COORD_RE = re.compile(r"^\$?([A-Z]{1,3})\$?(\d+)$", re.IGNORECASE)
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _today_str() -> str:
    return _now_iso()[:10]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _clean_text(value: Any, fallback: str = "") -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        return fallback
    if _PLACEHOLDER_PAT.search(text):
        text = _PLACEHOLDER_PAT.sub("核心信息", text)
    return text


def _to_number(value: Any) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    cleaned = re.sub(r"[,¥$€£%\s]", "", str(value or ""))
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _sanitize_sheet_name(name: str, fallback: str = "Sheet1") -> str:
    cleaned = _INVALID_SHEET_CHARS.sub("", str(name or "").strip()).strip("'")
    cleaned = cleaned[:31].strip()
    return cleaned or fallback


# ---------------------------------------------------------------------------
# DOCX Block Normalization & Outline Rendering
# ---------------------------------------------------------------------------


def _normalize_chart_block(raw: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(raw.get("chart_type") or raw.get("type") or "bar").strip().lower()
    alias = {
        "bar": "bar",
        "column": "bar",
        "horizontal_bar": "horizontal_bar",
        "hbar": "horizontal_bar",
        "line": "line",
        "trend": "line",
        "pie": "pie",
        "donut": "donut",
        "doughnut": "donut",
    }
    chart_type = alias.get(raw_type, "bar")
    title = _clean_text(raw.get("title"), fallback="核心数据对比")
    categories = [_clean_text(c) for c in (raw.get("categories") or raw.get("labels") or []) if _clean_text(c)]

    series: list[dict[str, Any]] = []
    raw_series = raw.get("series")
    if isinstance(raw_series, list) and raw_series:
        for idx, item in enumerate(raw_series, 1):
            if isinstance(item, dict):
                vals = [_to_number(v) for v in (item.get("values") or item.get("data") or [])]
                if vals:
                    series.append({
                        "name": _clean_text(item.get("name"), fallback=f"系列 {idx}"),
                        "values": vals,
                    })
    elif raw.get("values"):
        vals = [_to_number(v) for v in raw["values"]]
        if vals:
            series.append({
                "name": _clean_text(raw.get("series_name") or title),
                "values": vals,
            })

    if not categories and series:
        categories = [f"项目 {i}" for i in range(1, len(series[0]["values"]) + 1)]
    if categories and series:
        n = min(len(categories), min(len(s["values"]) for s in series))
        categories = categories[:n]
        for s in series:
            s["values"] = s["values"][:n]

    block: dict[str, Any] = {
        "kind": "chart",
        "chart_type": chart_type,
        "title": title,
        "categories": categories,
        "series": series,
    }
    if raw.get("subtitle"):
        block["subtitle"] = _clean_text(raw["subtitle"])
    if raw.get("unit"):
        block["unit"] = _clean_text(raw["unit"])
    if raw.get("caption"):
        block["caption"] = _clean_text(raw["caption"])
    if raw.get("width"):
        block["width"] = float(raw["width"])
    return block


def _normalize_diagram_block(raw: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(raw.get("diagram_type") or raw.get("type") or "flow").strip().lower()
    alias = {
        "flow": "flow",
        "process": "flow",
        "steps": "flow",
        "timeline": "flow",
        "architecture": "architecture",
        "arch": "architecture",
        "layers": "architecture",
        "system": "architecture",
        "matrix": "matrix",
        "quadrant": "matrix",
        "2x2": "matrix",
    }
    diagram_type = alias.get(raw_type, "flow")
    title = _clean_text(raw.get("title"), fallback="方案结构示意图")
    block: dict[str, Any] = {
        "kind": "diagram",
        "diagram_type": diagram_type,
        "title": title,
    }
    if raw.get("subtitle"):
        block["subtitle"] = _clean_text(raw["subtitle"])

    if diagram_type == "architecture":
        raw_layers = raw.get("layers") or raw.get("nodes") or []
        layers: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_layers[:5], 1):
            if isinstance(item, dict):
                comps = item.get("components") or item.get("items") or []
                if not comps and item.get("detail"):
                    comps = [c.strip() for c in re.split(r"[、,，/]", str(item["detail"])) if c.strip()]
                layers.append({
                    "name": _clean_text(item.get("name") or item.get("title"), fallback=f"第 {idx} 层"),
                    "components": [_clean_text(c) for c in comps if _clean_text(c)] or ["核心组件"],
                    "note": _clean_text(item.get("note") or item.get("tag")),
                })
        block["layers"] = layers
    elif diagram_type == "matrix":
        block["x_label"] = _clean_text(raw.get("x_label"), fallback="实施复杂度 / 周期 →")
        block["y_label"] = _clean_text(raw.get("y_label"), fallback="业务价值 / 影响力")
        raw_quads = raw.get("quadrants") or raw.get("nodes") or []
        quads: list[dict[str, Any]] = []
        for idx, q in enumerate(raw_quads[:4], 1):
            if isinstance(q, dict):
                items = [_clean_text(x) for x in (q.get("items") or q.get("points") or []) if _clean_text(x)]
                quads.append({
                    "title": _clean_text(q.get("title") or q.get("name"), fallback=f"象限 {idx}"),
                    "items": items or ["核心策略要点"],
                })
        block["quadrants"] = quads
    else:  # flow
        raw_nodes = raw.get("nodes") or raw.get("steps") or raw.get("items") or []
        nodes: list[dict[str, str]] = []
        for idx, node in enumerate(raw_nodes[:6], 1):
            if isinstance(node, dict):
                nodes.append({
                    "title": _clean_text(node.get("title") or node.get("name"), fallback=f"阶段 {idx}"),
                    "detail": _clean_text(node.get("detail") or node.get("desc") or node.get("description")),
                    "tag": _clean_text(node.get("tag") or node.get("badge")),
                })
            else:
                nodes.append({"title": _clean_text(node, fallback=f"阶段 {idx}"), "detail": "", "tag": ""})
        block["nodes"] = nodes

    if raw.get("caption"):
        block["caption"] = _clean_text(raw["caption"])
    if raw.get("width"):
        block["width"] = float(raw["width"])
    return block


def _normalize_docx_block(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, str):
        text = _clean_text(raw)
        return {"kind": "paragraph", "text": text} if text else None
    if not isinstance(raw, dict):
        return None

    kind = str(raw.get("kind") or raw.get("type") or "paragraph").strip().lower()
    if kind in {"h1", "h2", "h3"}:
        return {
            "kind": "heading",
            "level": int(kind[1]),
            "text": _clean_text(raw.get("text") or raw.get("title"), fallback="核心章节"),
        }
    if kind == "heading":
        level = max(1, min(3, int(raw.get("level", 1))))
        return {"kind": "heading", "level": level, "text": _clean_text(raw.get("text") or raw.get("title"), fallback="核心章节")}
    if kind == "paragraph":
        text = _clean_text(raw.get("text") or raw.get("content") or raw.get("body"))
        return {"kind": "paragraph", "text": text} if text else None
    if kind in {"bullets", "list"}:
        raw_items = raw.get("items") or raw.get("points") or []
        items: list[Any] = []
        for item in raw_items:
            if isinstance(item, dict):
                lead = _clean_text(item.get("title") or item.get("label"))
                detail = _clean_text(item.get("text") or item.get("detail") or item.get("desc"))
                if lead or detail:
                    items.append({"title": lead, "detail": detail})
            else:
                cleaned = _clean_text(item)
                if cleaned:
                    items.append(cleaned)
        return {"kind": "bullets", "items": items} if items else None
    if kind == "callout":
        out: dict[str, Any] = {
            "kind": "callout",
            "text": _clean_text(raw.get("text") or raw.get("content") or raw.get("body")),
        }
        if raw.get("title"):
            out["title"] = _clean_text(raw["title"])
        return out if (out.get("title") or out["text"]) else None
    if kind == "quote":
        out = {
            "kind": "quote",
            "text": _clean_text(raw.get("text") or raw.get("quote")),
        }
        if raw.get("attribution") or raw.get("author"):
            out["attribution"] = _clean_text(raw.get("attribution") or raw.get("author"))
        return out if out["text"] else None
    if kind == "kv_grid":
        raw_items = raw.get("items") or raw.get("pairs") or []
        pairs: list[dict[str, str]] = []
        if isinstance(raw_items, dict):
            for k, v in raw_items.items():
                pairs.append({"label": _clean_text(k), "value": _clean_text(v)})
        else:
            for item in raw_items:
                if isinstance(item, dict):
                    lbl = _clean_text(item.get("label") or item.get("key"))
                    val = _clean_text(item.get("value"))
                    if lbl or val:
                        pairs.append({"label": lbl, "value": val})
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    pairs.append({"label": _clean_text(item[0]), "value": _clean_text(item[1])})
        return {"kind": "kv_grid", "items": pairs} if pairs else None
    if kind == "table":
        headers = [_clean_text(h) for h in (raw.get("headers") or [])]
        raw_rows = raw.get("rows") or []
        rows: list[list[str]] = []
        if headers:
            rows.append(headers)
        for row in raw_rows:
            if isinstance(row, (list, tuple)):
                rows.append([_clean_text(c) for c in row])
        if not rows:
            return None
        col_count = max(len(r) for r in rows)
        rows = [(r + [""] * col_count)[:col_count] for r in rows]
        return {"kind": "table", "rows": rows}
    if kind == "chart":
        return _normalize_chart_block(raw)
    if kind == "diagram":
        return _normalize_diagram_block(raw)
    if kind == "image":
        if not raw.get("path"):
            return None
        out = {"kind": "image", "path": str(raw["path"])}
        if raw.get("width"):
            out["width"] = float(raw["width"])
        if raw.get("caption"):
            out["caption"] = _clean_text(raw["caption"])
        return out
    if kind == "page_break":
        return {"kind": "page_break"}

    text = _clean_text(raw.get("text") or raw.get("content"))
    return {"kind": "paragraph", "text": text} if text else None


def _normalize_heading_hierarchy(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ensure heading levels never jump by more than +1 (e.g. H1 -> H3)."""
    last_level = 0
    for b in blocks:
        if b.get("kind") == "heading":
            lvl = max(1, min(3, int(b.get("level", 1))))
            if last_level == 0 and lvl > 1:
                lvl = 1
            elif lvl > last_level + 1:
                lvl = last_level + 1
            b["level"] = lvl
            last_level = lvl
    return blocks


def _count_docx_stats(blocks: list[dict[str, Any]]) -> tuple[int, int, int]:
    chart_count = sum(1 for b in blocks if b.get("kind") == "chart")
    diagram_count = sum(1 for b in blocks if b.get("kind") == "diagram")
    table_count = sum(1 for b in blocks if b.get("kind") in {"table", "kv_grid"})
    return chart_count, diagram_count, table_count


def _render_docx_outline_md(doc_spec: dict[str, Any], template_name: str) -> str:
    title = doc_spec.get("title") or "专业文档"
    blocks = doc_spec.get("blocks") or []
    chart_count, diagram_count, table_count = _count_docx_stats(blocks)
    lines = [
        f"# {title}",
        "",
        f"> 类型：`DOCX` · 模板：`{template_name}` · 结构块：{len(blocks)} · 图表：{chart_count} · 架构/流程图：{diagram_count} · 表格：{table_count}",
        "",
    ]
    sec_idx = 0
    for block in blocks:
        kind = block.get("kind")
        if kind == "heading":
            lvl = int(block.get("level", 1))
            if lvl == 1:
                sec_idx += 1
                lines.append(f"## {sec_idx}. {block.get('text', '')}")
            else:
                lines.append(f"{'#' * (lvl + 1)} {block.get('text', '')}")
        elif kind == "chart":
            lines.append(f"- [数据图表 · {block.get('chart_type', 'bar')}] {block.get('title', '')}")
        elif kind == "diagram":
            lines.append(f"- [示意图 · {block.get('diagram_type', 'flow')}] {block.get('title', '')}")
        elif kind == "table":
            headers = block.get("rows", [[]])[0] if block.get("rows") else []
            lines.append(f"- [表格 · {len(block.get('rows', []))} 行] {' / '.join(headers[:5])}")
        elif kind == "kv_grid":
            lines.append(f"- [核心指标网格 · {len(block.get('items', []))} 项]")
        elif kind == "callout":
            lines.append(f"- [重点提示] {block.get('title') or str(block.get('text', ''))[:40]}")
    return "\n".join(lines).rstrip() + "\n"


def _render_docx_brief_md(doc_spec: dict[str, Any], tpl: dict[str, Any]) -> str:
    blocks = doc_spec.get("blocks") or []
    chart_count, diagram_count, table_count = _count_docx_stats(blocks)
    return (
        f"# {doc_spec.get('title', '专业文档')}\n\n"
        f"- **类型**: DOCX\n"
        f"- **模板**: {tpl['name']} (`{tpl['id']}`)\n"
        f"- **结构块数**: {len(blocks)}\n"
        f"- **数据图表**: {chart_count}\n"
        f"- **架构/流程图**: {diagram_count}\n"
        f"- **表格/指标卡**: {table_count}\n"
    )


def compose_docx_workspace(workspace_dir: str | Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Compile a declarative DOCX spec into a complete editable Office-Agent workspace."""
    workspace = Path(workspace_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    tpl = get_template(spec.get("template_id")) if spec.get("template_id") else None
    if tpl is None or tpl.get("artifact_type") != "docx":
        tpl = get_default_template("docx")

    title = _clean_text(spec.get("title"), fallback="专业商业方案")
    subtitle = _clean_text(spec.get("subtitle"), fallback=f"模板：{tpl['name']}")

    theme = dict(tpl.get("theme", {}))
    if isinstance(spec.get("theme"), dict):
        theme.update({k: v for k, v in spec["theme"].items() if v is not None})

    blocks: list[dict[str, Any]] = []
    for raw_block in spec.get("blocks") or []:
        norm = _normalize_docx_block(raw_block)
        if norm is not None:
            blocks.append(norm)
    blocks = _normalize_heading_hierarchy(blocks)

    sources = spec.get("sources") if isinstance(spec.get("sources"), list) else []
    revisions = spec.get("revisions") if isinstance(spec.get("revisions"), list) and spec.get("revisions") else [
        {"date": _today_str(), "change": f"基于「{tpl['name']}」模板生成初稿"}
    ]

    doc_spec: dict[str, Any] = {
        "title": title,
        "subtitle": subtitle,
        "toc": bool(spec.get("toc", True)),
        "theme": theme,
        "blocks": blocks,
        "sources": sources,
        "revisions": revisions,
    }
    if spec.get("cover_meta"):
        doc_spec["cover_meta"] = spec["cover_meta"]

    manifest = {
        "artifact_type": "docx",
        "title": title,
        "template": tpl["id"],
        "scenario": str(spec.get("scenario") or tpl.get("scenario", "governance")),
        "updated_at": _now_iso(),
    }
    decision = {
        "schema_version": 1,
        "artifact_type": "docx",
        "title": title,
        "template": tpl["id"],
        "scenario": manifest["scenario"],
        "applied_memory_event_ids": [],
        "decisions": [
            {
                "kind": "template",
                "choice": tpl["id"],
                "reason": f"采用「{tpl['name']}」Word 排版色阶、原生数据图表与架构示意图体系。",
            }
        ],
        "updated_at": _now_iso(),
    }

    _atomic_write(workspace / "artifact.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "document.json", json.dumps(doc_spec, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "brief.md", _render_docx_brief_md(doc_spec, tpl))
    _atomic_write(workspace / "outline.md", _render_docx_outline_md(doc_spec, tpl["name"]))
    _atomic_write(workspace / "decision-record.json", json.dumps(decision, ensure_ascii=False, indent=2) + "\n")

    chart_count, diagram_count, table_count = _count_docx_stats(blocks)
    return {
        "workspace_dir": str(workspace),
        "title": title,
        "template_id": tpl["id"],
        "template_name": tpl["name"],
        "block_count": len(blocks),
        "chart_count": chart_count,
        "diagram_count": diagram_count,
        "table_count": table_count,
        "files": ["artifact.json", "document.json", "brief.md", "outline.md", "decision-record.json"],
    }


def _find_heading_index(blocks: list[dict[str, Any]], *, title_query: str | None = None, section_index: int | None = None) -> int | None:
    headings = [(i, b) for i, b in enumerate(blocks) if isinstance(b, dict) and b.get("kind") == "heading"]
    if section_index is not None:
        h1s = [(i, b) for i, b in headings if int(b.get("level", 1)) == 1]
        pool = h1s if h1s else headings
        if 1 <= section_index <= len(pool):
            return pool[section_index - 1][0]
        return None
    if title_query:
        q = title_query.strip().lower()
        # Exact match first, then substring match
        for i, b in headings:
            if str(b.get("text", "")).strip().lower() == q:
                return i
        for i, b in headings:
            if q in str(b.get("text", "")).strip().lower():
                return i
    return None


def _section_span(blocks: list[dict[str, Any]], heading_idx: int) -> tuple[int, int]:
    """Return ``(heading_idx, exclusive_end_idx)`` for the section starting at ``heading_idx``."""
    base_level = int(blocks[heading_idx].get("level", 1))
    end = len(blocks)
    for i in range(heading_idx + 1, len(blocks)):
        b = blocks[i]
        if isinstance(b, dict) and b.get("kind") == "heading" and int(b.get("level", 1)) <= base_level:
            end = i
            break
    return heading_idx, end


def patch_docx_section(workspace_dir: str | Path, patch: dict[str, Any]) -> dict[str, Any]:
    """Surgically patch an existing DOCX workspace without rewriting untouched sections."""
    workspace = Path(workspace_dir).resolve()
    doc_path = workspace / "document.json"
    if not doc_path.is_file():
        raise ValueError(f"DOCX workspace missing document.json: {workspace}")

    doc = json.loads(doc_path.read_text(encoding="utf-8"))
    blocks: list[dict[str, Any]] = list(doc.get("blocks") or [])
    action = str(patch.get("action") or "append_block").strip().lower()

    artifact_path = workspace / "artifact.json"
    manifest = json.loads(artifact_path.read_text(encoding="utf-8")) if artifact_path.is_file() else {}
    tpl = get_template(manifest.get("template")) or get_default_template("docx")

    def _collect_new_blocks() -> list[dict[str, Any]]:
        raw_list: list[Any] = []
        if isinstance(patch.get("blocks"), list):
            raw_list.extend(patch["blocks"])
        elif isinstance(patch.get("block"), dict):
            raw_list.append(patch["block"])
        elif patch.get("text") or patch.get("content"):
            raw_list.append({"kind": "paragraph", "text": patch.get("text") or patch.get("content")})
        return [b for b in (_normalize_docx_block(item) for item in raw_list) if b is not None]

    target_label = str(patch.get("target") or patch.get("section_title") or patch.get("after_heading") or "").strip()
    section_index = int(patch["section_index"]) if patch.get("section_index") is not None else None
    summary = ""

    if action == "replace_section":
        h_idx = _find_heading_index(blocks, title_query=target_label or patch.get("heading"), section_index=section_index)
        if h_idx is None:
            raise ValueError(f"未找到要替换的章节: {target_label or section_index}")
        start, end = _section_span(blocks, h_idx)
        old_heading = copy.deepcopy(blocks[start])
        if patch.get("new_title"):
            old_heading["text"] = _clean_text(patch["new_title"], fallback=old_heading.get("text", ""))
        new_blocks = _collect_new_blocks()
        if not new_blocks:
            raise ValueError("replace_section 需要提供 blocks / block / text 内容")
        if new_blocks[0].get("kind") == "heading":
            replacement = new_blocks
        else:
            replacement = [old_heading, *new_blocks]
        blocks[start:end] = replacement
        target_label = old_heading.get("text", target_label)
        summary = f"已替换章节「{target_label}」（写入 {len(new_blocks)} 个内容块）"

    elif action == "append_block":
        new_blocks = _collect_new_blocks()
        if not new_blocks:
            raise ValueError("append_block 需要提供 block 或 blocks")
        blocks.extend(new_blocks)
        target_label = target_label or "文档末尾"
        summary = f"已在文档末尾追加 {len(new_blocks)} 个内容块"

    elif action == "insert_after":
        new_blocks = _collect_new_blocks()
        if not new_blocks:
            raise ValueError("insert_after 需要提供 block 或 blocks")
        if patch.get("block_index") is not None:
            b_idx = int(patch["block_index"])
            insert_pos = max(0, min(len(blocks), b_idx + 1))
            target_label = f"block#{b_idx}"
        else:
            h_idx = _find_heading_index(blocks, title_query=target_label or patch.get("heading"), section_index=section_index)
            if h_idx is None:
                insert_pos = len(blocks)
                target_label = target_label or "文档末尾"
            else:
                _, end = _section_span(blocks, h_idx)
                insert_pos = (h_idx + 1) if patch.get("position") == "start" else end
                target_label = blocks[h_idx].get("text", target_label)
        blocks[insert_pos:insert_pos] = new_blocks
        summary = f"已在「{target_label}」后插入 {len(new_blocks)} 个内容块"

    elif action == "update_table":
        table_indices = [i for i, b in enumerate(blocks) if isinstance(b, dict) and b.get("kind") == "table"]
        if not table_indices:
            raise ValueError("当前文档中不存在可更新的表格")
        chosen_block_idx: int | None = None
        if patch.get("table_index") is not None:
            t_idx = int(patch["table_index"])
            if 0 <= t_idx < len(table_indices):
                chosen_block_idx = table_indices[t_idx]
            elif 1 <= t_idx <= len(table_indices):
                chosen_block_idx = table_indices[t_idx - 1]
        elif target_label or section_index is not None:
            h_idx = _find_heading_index(blocks, title_query=target_label, section_index=section_index)
            if h_idx is not None:
                start, end = _section_span(blocks, h_idx)
                for idx_t in table_indices:
                    if start <= idx_t < end:
                        chosen_block_idx = idx_t
                        break
        if chosen_block_idx is None:
            chosen_block_idx = table_indices[0]

        table_block = blocks[chosen_block_idx]
        if patch.get("rows") or patch.get("headers"):
            norm_tbl = _normalize_docx_block({"kind": "table", "headers": patch.get("headers"), "rows": patch.get("rows") or []})
            if norm_tbl:
                blocks[chosen_block_idx] = norm_tbl
        elif isinstance(patch.get("append_rows"), list):
            rows = list(table_block.get("rows") or [])
            for r in patch["append_rows"]:
                if isinstance(r, list):
                    rows.append([_clean_text(c) for c in r])
            col_n = max((len(r) for r in rows), default=1)
            table_block["rows"] = [(r + [""] * col_n)[:col_n] for r in rows]
        target_label = target_label or f"table#{table_indices.index(chosen_block_idx) + 1}"
        summary = f"已更新表格「{target_label}」（当前 {len(blocks[chosen_block_idx].get('rows', []))} 行）"

    elif action == "add_chart":
        chart_raw = copy.deepcopy(patch.get("chart") if isinstance(patch.get("chart"), dict) else patch)
        chart_block = _normalize_chart_block(chart_raw)
        h_idx = _find_heading_index(blocks, title_query=target_label, section_index=section_index) if (target_label or section_index is not None) else None
        if h_idx is not None:
            _, end = _section_span(blocks, h_idx)
            blocks.insert(end, chart_block)
            target_label = blocks[h_idx].get("text", target_label)
        else:
            blocks.append(chart_block)
            target_label = target_label or "文档末尾"
        summary = f"已在「{target_label}」插入 {chart_block['chart_type']} 图表「{chart_block['title']}」"

    elif action == "add_diagram":
        diag_raw = copy.deepcopy(patch.get("diagram") if isinstance(patch.get("diagram"), dict) else patch)
        diag_block = _normalize_diagram_block(diag_raw)
        h_idx = _find_heading_index(blocks, title_query=target_label, section_index=section_index) if (target_label or section_index is not None) else None
        if h_idx is not None:
            _, end = _section_span(blocks, h_idx)
            blocks.insert(end, diag_block)
            target_label = blocks[h_idx].get("text", target_label)
        else:
            blocks.append(diag_block)
            target_label = target_label or "文档末尾"
        summary = f"已在「{target_label}」插入 {diag_block['diagram_type']} 示意图「{diag_block['title']}」"

    else:
        raise ValueError(f"Unsupported patch_docx_section action: {action!r}")

    blocks = _normalize_heading_hierarchy(blocks)
    doc["blocks"] = blocks
    if patch.get("title") and action not in {"add_chart", "add_diagram"}:
        doc["title"] = _clean_text(patch["title"], fallback=doc.get("title", ""))
    if patch.get("subtitle") and action not in {"add_chart", "add_diagram"}:
        doc["subtitle"] = _clean_text(patch["subtitle"], fallback=doc.get("subtitle", ""))
    if isinstance(patch.get("cover_meta"), (dict, list)):
        doc["cover_meta"] = patch["cover_meta"]
    if isinstance(patch.get("sources"), list):
        doc["sources"] = patch["sources"]

    revisions = list(doc.get("revisions") or [])
    revisions.append({"date": _today_str(), "change": summary})
    doc["revisions"] = revisions

    _atomic_write(doc_path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "outline.md", _render_docx_outline_md(doc, tpl["name"]))
    _atomic_write(workspace / "brief.md", _render_docx_brief_md(doc, tpl))
    if artifact_path.is_file():
        manifest["updated_at"] = _now_iso()
        manifest["title"] = doc.get("title", manifest.get("title", ""))
        _atomic_write(artifact_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    chart_count, diagram_count, _ = _count_docx_stats(blocks)
    return {
        "workspace_dir": str(workspace),
        "action": action,
        "target": target_label,
        "block_count": len(blocks),
        "chart_count": chart_count,
        "diagram_count": diagram_count,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# XLSX Sheet Normalization, Composer & Surgical Patcher
# ---------------------------------------------------------------------------


def _normalize_xlsx_chart(raw: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(raw.get("type") or raw.get("chart_type") or "bar").strip().lower()
    alias = {
        "bar": "bar",
        "column": "bar",
        "horizontal_bar": "horizontal_bar",
        "hbar": "horizontal_bar",
        "line": "line",
        "pie": "pie",
        "doughnut": "doughnut",
        "donut": "doughnut",
        "area": "area",
    }
    chart: dict[str, Any] = {
        "type": alias.get(raw_type, "bar"),
        "title": _clean_text(raw.get("title"), fallback="数据趋势"),
    }
    for key in (
        "source_sheet",
        "min_col",
        "max_col",
        "min_row",
        "max_row",
        "cat_col",
        "cat_row",
        "anchor",
        "horizontal",
        "stacked",
        "grouping",
        "width",
        "height",
        "y_title",
        "x_title",
        "legend_position",
    ):
        if raw.get(key) is not None:
            chart[key] = raw[key]
    return chart


def _normalize_xlsx_formulas(raw_formulas: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if isinstance(raw_formulas, dict):
        for cell, val in raw_formulas.items():
            coord = str(cell).strip().upper()
            fval = str(val or "").strip()
            if coord and fval:
                if not fval.startswith("="):
                    fval = "=" + fval
                out.append({"cell": coord, "value": fval})
    elif isinstance(raw_formulas, list):
        for item in raw_formulas:
            if not isinstance(item, dict):
                continue
            coord = str(item.get("cell") or "").strip().upper()
            fval = str(item.get("value") if item.get("value") is not None else item.get("formula") or "").strip()
            if coord and fval:
                if not fval.startswith("="):
                    fval = "=" + fval
                out.append({"cell": coord, "value": fval})
    return out


def _normalize_xlsx_sheet(raw: dict[str, Any], index: int, seen_names: set[str]) -> dict[str, Any]:
    base_name = _sanitize_sheet_name(raw.get("name"), fallback=f"工作表{index}")
    name = base_name
    suffix = 2
    while name in seen_names:
        name = f"{base_name[:28]}_{suffix}"
        suffix += 1
    seen_names.add(name)

    rows: list[list[Any]] = []
    if isinstance(raw.get("headers"), list) and raw["headers"]:
        rows.append(list(raw["headers"]))
    for r in raw.get("rows") or []:
        if isinstance(r, (list, tuple)):
            rows.append(list(r))

    formulas = _normalize_xlsx_formulas(raw.get("formulas"))
    charts = [_normalize_xlsx_chart(c) for c in (raw.get("charts") or []) if isinstance(c, dict)]

    sheet: dict[str, Any] = {
        "name": name,
        "rows": rows,
        "formulas": formulas,
        "freeze_panes": raw.get("freeze_panes") or ("A2" if rows else None),
    }
    if raw.get("auto_filter"):
        sheet["auto_filter"] = str(raw["auto_filter"])
        if not sheet["freeze_panes"]:
            sheet["freeze_panes"] = "A2"
    if raw.get("totals_row") is not None:
        sheet["totals_row"] = raw["totals_row"]
    if isinstance(raw.get("number_formats"), dict) and raw["number_formats"]:
        sheet["number_formats"] = dict(raw["number_formats"])
    if isinstance(raw.get("conditional_formats"), list) and raw["conditional_formats"]:
        sheet["conditional_formats"] = [c for c in raw["conditional_formats"] if isinstance(c, dict)]
    if charts:
        sheet["charts"] = charts
    if isinstance(raw.get("column_widths"), dict) and raw["column_widths"]:
        sheet["column_widths"] = dict(raw["column_widths"])
    if raw.get("show_gridlines") is not None:
        sheet["show_gridlines"] = bool(raw["show_gridlines"])
    return sheet


def _count_xlsx_stats(sheets: list[dict[str, Any]]) -> tuple[int, int]:
    formula_count = 0
    chart_count = 0
    for s in sheets:
        if not isinstance(s, dict):
            continue
        explicit_cells = {str(f.get("cell", "")).upper() for f in (s.get("formulas") or []) if isinstance(f, dict)}
        inline_formulas = 0
        for r_idx, row in enumerate(s.get("rows") or [], 1):
            if not isinstance(row, list):
                continue
            for c_idx, val in enumerate(row, 1):
                if isinstance(val, str) and val.startswith("="):
                    coord = f"{chr(ord('A') + c_idx - 1) if c_idx <= 26 else f'C{c_idx}'}{r_idx}"
                    if coord not in explicit_cells:
                        inline_formulas += 1
        formula_count += len(explicit_cells) + inline_formulas
        chart_count += len(s.get("charts") or [])
    return formula_count, chart_count


def _render_xlsx_outline_md(wb_spec: dict[str, Any], template_name: str) -> str:
    title = wb_spec.get("title") or "业务数据分析工作簿"
    sheets = wb_spec.get("sheets") or []
    formula_count, chart_count = _count_xlsx_stats(sheets)
    lines = [
        f"# {title}",
        "",
        f"> 类型：`XLSX` · 模板：`{template_name}` · 工作表：{len(sheets)} (+ 来源与口径) · 公式：{formula_count} · 图表：{chart_count}",
        "",
    ]
    for idx, s in enumerate(sheets, 1):
        rows = s.get("rows") or []
        headers = [str(c) for c in rows[0]] if rows else []
        f_cnt = len(s.get("formulas") or [])
        c_cnt = len(s.get("charts") or [])
        lines.append(f"## {idx}. {s.get('name', f'Sheet{idx}')}")
        lines.append(f"- 字段：{' / '.join(headers[:8]) or '（空）'}")
        lines.append(f"- 规模：{len(rows)} 行 · {f_cnt} 个显式公式 · {c_cnt} 个图表" + (" · 含合计行" if s.get("totals_row") else ""))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_xlsx_brief_md(wb_spec: dict[str, Any], tpl: dict[str, Any]) -> str:
    sheets = wb_spec.get("sheets") or []
    formula_count, chart_count = _count_xlsx_stats(sheets)
    return (
        f"# {wb_spec.get('title', '数据分析工作簿')}\n\n"
        f"- **类型**: XLSX\n"
        f"- **模板**: {tpl['name']} (`{tpl['id']}`)\n"
        f"- **工作表数**: {len(sheets)}\n"
        f"- **公式数**: {formula_count}\n"
        f"- **原生图表数**: {chart_count}\n"
    )


def compose_xlsx_workspace(workspace_dir: str | Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Compile a declarative multi-sheet XLSX spec into a complete editable workspace."""
    workspace = Path(workspace_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    tpl = get_template(spec.get("template_id")) if spec.get("template_id") else None
    if tpl is None or tpl.get("artifact_type") != "xlsx":
        tpl = get_default_template("xlsx")

    title = _clean_text(spec.get("title"), fallback="业务数据分析工作簿")
    theme = dict(tpl.get("theme", {}))
    if isinstance(spec.get("theme"), dict):
        theme.update({k: v for k, v in spec["theme"].items() if v is not None})

    seen_names: set[str] = set()
    sheets: list[dict[str, Any]] = []
    for idx, raw_sheet in enumerate(spec.get("sheets") or [], 1):
        if isinstance(raw_sheet, dict):
            sheets.append(_normalize_xlsx_sheet(raw_sheet, idx, seen_names))

    sources = spec.get("sources") if isinstance(spec.get("sources"), list) else []

    wb_spec: dict[str, Any] = {
        "title": title,
        "theme": theme,
        "sheets": sheets,
        "sources": sources,
    }
    manifest = {
        "artifact_type": "xlsx",
        "title": title,
        "template": tpl["id"],
        "scenario": str(spec.get("scenario") or tpl.get("scenario", "report")),
        "updated_at": _now_iso(),
    }
    decision = {
        "schema_version": 1,
        "artifact_type": "xlsx",
        "title": title,
        "template": tpl["id"],
        "scenario": manifest["scenario"],
        "applied_memory_event_ids": [],
        "decisions": [
            {
                "kind": "template",
                "choice": tpl["id"],
                "reason": f"采用「{tpl['name']}」Excel 多表看板配色、跨表联动公式与原生图表体系。",
            }
        ],
        "updated_at": _now_iso(),
    }

    _atomic_write(workspace / "artifact.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "workbook.json", json.dumps(wb_spec, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "brief.md", _render_xlsx_brief_md(wb_spec, tpl))
    _atomic_write(workspace / "outline.md", _render_xlsx_outline_md(wb_spec, tpl["name"]))
    _atomic_write(workspace / "decision-record.json", json.dumps(decision, ensure_ascii=False, indent=2) + "\n")

    formula_count, chart_count = _count_xlsx_stats(sheets)
    return {
        "workspace_dir": str(workspace),
        "title": title,
        "template_id": tpl["id"],
        "template_name": tpl["name"],
        "sheet_count": len(sheets),
        "formula_count": formula_count,
        "chart_count": chart_count,
        "files": ["artifact.json", "workbook.json", "brief.md", "outline.md", "decision-record.json"],
    }


def _find_sheet_index(sheets: list[dict[str, Any]], sheet_name: str | None) -> int | None:
    if not sheet_name:
        return 0 if sheets else None
    wanted = sheet_name.strip()
    for idx, s in enumerate(sheets):
        if str(s.get("name", "")).strip() == wanted:
            return idx
    for idx, s in enumerate(sheets):
        if str(s.get("name", "")).strip().lower() == wanted.lower():
            return idx
    return None


def _set_cell_in_rows(rows: list[list[Any]], coord: str, value: Any) -> None:
    match = _CELL_COORD_RE.match(coord.strip())
    if not match:
        raise ValueError(f"非法单元格坐标: {coord}")
    col_idx = column_index_from_string(match.group(1).upper())
    row_idx = int(match.group(2))
    while len(rows) < row_idx:
        rows.append([])
    target_row = rows[row_idx - 1]
    while len(target_row) < col_idx:
        target_row.append(None)
    target_row[col_idx - 1] = value


def patch_xlsx_workbook(workspace_dir: str | Path, patch: dict[str, Any]) -> dict[str, Any]:
    """Surgically patch an existing XLSX workspace (sheets, rows, formulas, cells, charts)."""
    workspace = Path(workspace_dir).resolve()
    wb_path = workspace / "workbook.json"
    if not wb_path.is_file():
        raise ValueError(f"XLSX workspace missing workbook.json: {workspace}")

    wb = json.loads(wb_path.read_text(encoding="utf-8"))
    sheets: list[dict[str, Any]] = list(wb.get("sheets") or [])
    action = str(patch.get("action") or "upsert_formulas").strip().lower()

    artifact_path = workspace / "artifact.json"
    manifest = json.loads(artifact_path.read_text(encoding="utf-8")) if artifact_path.is_file() else {}
    tpl = get_template(manifest.get("template")) or get_default_template("xlsx")

    target_sheet_name = str(patch.get("sheet_name") or patch.get("name") or patch.get("target") or "").strip()
    summary = ""

    if action == "add_sheet":
        raw_sheet = copy.deepcopy(patch.get("sheet") if isinstance(patch.get("sheet"), dict) else patch)
        if not raw_sheet.get("name") and target_sheet_name:
            raw_sheet["name"] = target_sheet_name
        existing_idx = _find_sheet_index(sheets, raw_sheet.get("name")) if raw_sheet.get("name") else None
        if existing_idx is not None and patch.get("overwrite"):
            seen = {s["name"] for i, s in enumerate(sheets) if i != existing_idx}
            norm = _normalize_xlsx_sheet(raw_sheet, existing_idx + 1, seen)
            sheets[existing_idx] = norm
            target_sheet_name = norm["name"]
            summary = f"已覆盖工作表「{target_sheet_name}」"
        else:
            seen = {s["name"] for s in sheets}
            norm = _normalize_xlsx_sheet(raw_sheet, len(sheets) + 1, seen)
            insert_idx = patch.get("insert_index")
            if insert_idx is not None:
                pos = max(0, min(len(sheets), int(insert_idx)))
                sheets.insert(pos, norm)
            else:
                sheets.append(norm)
            target_sheet_name = norm["name"]
            summary = f"已新增工作表「{target_sheet_name}」（{len(norm.get('rows', []))} 行）"

    elif action == "update_sheet_rows":
        s_idx = _find_sheet_index(sheets, target_sheet_name)
        if s_idx is None:
            raise ValueError(f"未找到目标工作表: {target_sheet_name}")
        sheet = sheets[s_idx]
        target_sheet_name = sheet["name"]
        new_rows = [list(r) for r in (patch.get("rows") or []) if isinstance(r, (list, tuple))]
        mode = str(patch.get("mode") or "replace").strip().lower()
        if mode == "append":
            sheet["rows"] = list(sheet.get("rows") or []) + new_rows
        else:
            if isinstance(patch.get("headers"), list) and patch["headers"]:
                new_rows = [list(patch["headers"]), *new_rows]
            sheet["rows"] = new_rows
        for opt in ("totals_row", "number_formats", "auto_filter", "freeze_panes", "conditional_formats"):
            if patch.get(opt) is not None:
                sheet[opt] = patch[opt]
        if patch.get("formulas") is not None:
            sheet["formulas"] = _normalize_xlsx_formulas(patch["formulas"])
        summary = f"已更新工作表「{target_sheet_name}」数据（当前共 {len(sheet['rows'])} 行）"

    elif action == "upsert_formulas":
        s_idx = _find_sheet_index(sheets, target_sheet_name)
        if s_idx is None:
            raise ValueError(f"未找到目标工作表: {target_sheet_name}")
        sheet = sheets[s_idx]
        target_sheet_name = sheet["name"]
        incoming = _normalize_xlsx_formulas(patch.get("formulas"))
        if not incoming and patch.get("cell") and (patch.get("value") or patch.get("formula")):
            incoming = _normalize_xlsx_formulas([{"cell": patch["cell"], "value": patch.get("value") or patch.get("formula")}])
        if not incoming:
            raise ValueError("upsert_formulas 需要提供 formulas 列表或映射")

        existing = list(sheet.get("formulas") or [])
        by_cell = {str(f["cell"]).upper(): idx for idx, f in enumerate(existing) if isinstance(f, dict) and f.get("cell")}
        rows = list(sheet.get("rows") or [])
        for item in incoming:
            coord = item["cell"].upper()
            if coord in by_cell:
                existing[by_cell[coord]] = item
            else:
                by_cell[coord] = len(existing)
                existing.append(item)
            # Clear stale conflicting inline formula at the same coordinate in rows if present
            match = _CELL_COORD_RE.match(coord)
            if match:
                col_i = column_index_from_string(match.group(1))
                row_i = int(match.group(2))
                if 1 <= row_i <= len(rows) and 1 <= col_i <= len(rows[row_i - 1]):
                    if isinstance(rows[row_i - 1][col_i - 1], str) and rows[row_i - 1][col_i - 1].startswith("="):
                        rows[row_i - 1][col_i - 1] = None
        sheet["formulas"] = existing
        sheet["rows"] = rows
        if isinstance(patch.get("number_formats"), dict):
            nf = dict(sheet.get("number_formats") or {})
            nf.update(patch["number_formats"])
            sheet["number_formats"] = nf
        summary = f"已在「{target_sheet_name}」更新 {len(incoming)} 个公式"

    elif action == "add_chart":
        s_idx = _find_sheet_index(sheets, target_sheet_name)
        if s_idx is None:
            raise ValueError(f"未找到目标工作表: {target_sheet_name}")
        sheet = sheets[s_idx]
        target_sheet_name = sheet["name"]
        chart_raw = copy.deepcopy(patch.get("chart") if isinstance(patch.get("chart"), dict) else patch)
        chart = _normalize_xlsx_chart(chart_raw)
        charts = list(sheet.get("charts") or [])
        charts.append(chart)
        sheet["charts"] = charts
        summary = f"已在「{target_sheet_name}」添加 {chart['type']} 图表「{chart['title']}」"

    elif action == "update_cells":
        s_idx = _find_sheet_index(sheets, target_sheet_name)
        if s_idx is None:
            raise ValueError(f"未找到目标工作表: {target_sheet_name}")
        sheet = sheets[s_idx]
        target_sheet_name = sheet["name"]
        raw_cells = patch.get("cells")
        pairs: list[tuple[str, Any]] = []
        if isinstance(raw_cells, dict):
            pairs = [(str(k).upper(), v) for k, v in raw_cells.items()]
        elif isinstance(raw_cells, list):
            for item in raw_cells:
                if isinstance(item, dict) and item.get("cell"):
                    pairs.append((str(item["cell"]).upper(), item.get("value")))
        if not pairs:
            raise ValueError("update_cells 需要提供 cells 字典或列表")

        rows = [list(r) for r in (sheet.get("rows") or [])]
        formulas = list(sheet.get("formulas") or [])
        by_cell = {str(f["cell"]).upper(): idx for idx, f in enumerate(formulas) if isinstance(f, dict) and f.get("cell")}

        for coord, val in pairs:
            if isinstance(val, str) and val.strip().startswith("="):
                entry = {"cell": coord, "value": val.strip()}
                if coord in by_cell:
                    formulas[by_cell[coord]] = entry
                else:
                    by_cell[coord] = len(formulas)
                    formulas.append(entry)
                _set_cell_in_rows(rows, coord, None)
            else:
                _set_cell_in_rows(rows, coord, val)
                if coord in by_cell:
                    formulas = [f for f in formulas if str(f.get("cell", "")).upper() != coord]
                    by_cell = {str(f["cell"]).upper(): idx for idx, f in enumerate(formulas)}

        sheet["rows"] = rows
        sheet["formulas"] = formulas
        summary = f"已更新「{target_sheet_name}」的 {len(pairs)} 个单元格"

    elif action == "remove_sheet":
        s_idx = _find_sheet_index(sheets, target_sheet_name)
        if s_idx is None:
            raise ValueError(f"未找到目标工作表: {target_sheet_name}")
        if len(sheets) <= 1:
            raise ValueError("不能删除最后一个工作表")
        removed = sheets.pop(s_idx)
        target_sheet_name = removed["name"]
        summary = f"已删除工作表「{target_sheet_name}」"

    else:
        raise ValueError(f"Unsupported patch_xlsx_workbook action: {action!r}")

    wb["sheets"] = sheets
    if isinstance(patch.get("sources"), list):
        wb["sources"] = patch["sources"]

    _atomic_write(wb_path, json.dumps(wb, ensure_ascii=False, indent=2) + "\n")
    _atomic_write(workspace / "outline.md", _render_xlsx_outline_md(wb, tpl["name"]))
    _atomic_write(workspace / "brief.md", _render_xlsx_brief_md(wb, tpl))
    if artifact_path.is_file():
        manifest["updated_at"] = _now_iso()
        _atomic_write(artifact_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    formula_count, chart_count = _count_xlsx_stats(sheets)
    return {
        "workspace_dir": str(workspace),
        "action": action,
        "sheet_name": target_sheet_name,
        "sheet_count": len(sheets),
        "formula_count": formula_count,
        "chart_count": chart_count,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# Unified Workspace IR Inspector (PPTX / DOCX / XLSX)
# ---------------------------------------------------------------------------


def _load_latest_validation(workspace: Path) -> dict[str, Any] | None:
    candidates = sorted(workspace.glob("*.validation.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        return None
    try:
        return json.loads(candidates[0].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def inspect_workspace_artifact(workspace_dir: str | Path) -> dict[str, Any]:
    """Return a compact, structured inventory of the current PPTX/DOCX/XLSX workspace."""
    workspace = Path(workspace_dir).resolve()
    if not workspace.is_dir():
        raise ValueError(f"Workspace not found: {workspace}")

    artifact_path = workspace / "artifact.json"
    manifest = json.loads(artifact_path.read_text(encoding="utf-8")) if artifact_path.is_file() else {}
    atype = str(manifest.get("artifact_type") or "").strip().lower()
    if atype not in {"pptx", "docx", "xlsx"}:
        if (workspace / "document.json").is_file():
            atype = "docx"
        elif (workspace / "workbook.json").is_file():
            atype = "xlsx"
        else:
            atype = "pptx"

    validation = _load_latest_validation(workspace)
    val_summary: dict[str, Any] | None = None
    if isinstance(validation, dict):
        val_summary = {
            "structure": validation.get("structure"),
            "static_render": validation.get("static_render"),
            "recalculation": validation.get("recalculation"),
            "issues": validation.get("issues") or [],
            "formula_errors": validation.get("formula_errors") or [],
        }

    base: dict[str, Any] = {
        "workspace_dir": str(workspace),
        "artifact_type": atype,
        "title": manifest.get("title") or workspace.name,
        "template_id": manifest.get("template"),
        "updated_at": manifest.get("updated_at"),
        "has_validation": val_summary is not None,
        "validation_summary": val_summary,
    }

    if atype == "pptx":
        deck_path = workspace / "deck-spec.json"
        if deck_path.is_file():
            deck = json.loads(deck_path.read_text(encoding="utf-8"))
            slides = deck.get("slides") or []
            base["title"] = deck.get("title") or base["title"]
            base["slide_count"] = len(slides)
            base["slides"] = [
                {
                    "index": s.get("index", idx),
                    "layout": s.get("layout"),
                    "title": s.get("title"),
                    "subtitle": s.get("subtitle"),
                    "takeaway": s.get("takeaway"),
                    "has_chart": bool(s.get("chart")),
                    "has_table": bool(s.get("headers") or s.get("rows")),
                }
                for idx, s in enumerate(slides, 1)
                if isinstance(s, dict)
            ]
            base["sources"] = deck.get("sources") or []
        else:
            base["slide_count"] = 0
            base["slides"] = []
        return base

    if atype == "docx":
        doc_path = workspace / "document.json"
        if doc_path.is_file():
            doc = json.loads(doc_path.read_text(encoding="utf-8"))
            blocks = doc.get("blocks") or []
            chart_count, diagram_count, table_count = _count_docx_stats(blocks)
            sections: list[dict[str, Any]] = []
            charts: list[dict[str, Any]] = []
            diagrams: list[dict[str, Any]] = []
            tables: list[dict[str, Any]] = []

            for idx, b in enumerate(blocks):
                if not isinstance(b, dict):
                    continue
                kind = b.get("kind")
                if kind == "heading":
                    start, end = _section_span(blocks, idx)
                    inner_kinds = [blocks[j].get("kind") for j in range(start + 1, end) if isinstance(blocks[j], dict)]
                    sections.append({
                        "block_index": idx,
                        "level": b.get("level", 1),
                        "title": b.get("text", ""),
                        "block_span": [start, end],
                        "child_kinds": inner_kinds,
                    })
                elif kind == "chart":
                    charts.append({
                        "block_index": idx,
                        "chart_type": b.get("chart_type", "bar"),
                        "title": b.get("title", ""),
                        "categories": b.get("categories", []),
                        "series_names": [s.get("name", "") for s in (b.get("series") or []) if isinstance(s, dict)],
                    })
                elif kind == "diagram":
                    diagrams.append({
                        "block_index": idx,
                        "diagram_type": b.get("diagram_type", "flow"),
                        "title": b.get("title", ""),
                    })
                elif kind == "table":
                    rows = b.get("rows") or []
                    tables.append({
                        "table_index": len(tables),
                        "block_index": idx,
                        "headers": rows[0] if rows else [],
                        "row_count": len(rows),
                    })

            base.update({
                "title": doc.get("title") or base["title"],
                "subtitle": doc.get("subtitle", ""),
                "toc": bool(doc.get("toc", True)),
                "cover_meta": doc.get("cover_meta"),
                "block_count": len(blocks),
                "chart_count": chart_count,
                "diagram_count": diagram_count,
                "table_count": table_count,
                "sections": sections,
                "charts": charts,
                "diagrams": diagrams,
                "tables": tables,
                "sources": doc.get("sources") or [],
            })
        else:
            base.update({"block_count": 0, "sections": [], "charts": [], "diagrams": [], "tables": []})
        return base

    # xlsx
    wb_path = workspace / "workbook.json"
    if wb_path.is_file():
        wb = json.loads(wb_path.read_text(encoding="utf-8"))
        sheets = wb.get("sheets") or []
        formula_count, chart_count = _count_xlsx_stats(sheets)
        sheet_summaries: list[dict[str, Any]] = []
        for s in sheets:
            if not isinstance(s, dict):
                continue
            rows = s.get("rows") or []
            sheet_summaries.append({
                "name": s.get("name", ""),
                "row_count": len(rows),
                "col_count": max((len(r) for r in rows if isinstance(r, list)), default=0),
                "headers": rows[0] if rows else [],
                "sample_rows": rows[1:6],
                "totals_row": s.get("totals_row"),
                "formula_count": len(s.get("formulas") or []),
                "formulas": s.get("formulas") or [],
                "charts": s.get("charts") or [],
                "number_formats": s.get("number_formats") or {},
                "conditional_formats": s.get("conditional_formats") or [],
            })
        base.update({
            "title": wb.get("title") or base["title"],
            "sheet_count": len(sheets),
            "formula_count": formula_count,
            "chart_count": chart_count,
            "sheets": sheet_summaries,
            "sources": wb.get("sources") or [],
        })
    else:
        base.update({"sheet_count": 0, "formula_count": 0, "chart_count": 0, "sheets": []})
    return base
