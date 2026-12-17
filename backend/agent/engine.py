"""Transparent Async ReAct / Plan-Execute-Verify Agent Orchestrator.

This module is the beating heart of Office-Agent Chatroom Studio. For each user
turn, `run_agent_turn` yields `(event_type, payload)` SSE tuples in real time:

    run_start -> plan -> [optional R1 thinking] ->
      loop (up to 8 iterations):
        thinking -> tool_start -> (outline_preview / artifact_progress /
        artifact_ready / memory_suggestion) -> tool_result -> plan update
    -> token* -> run_complete

All trace events and the final artifact summary are persisted to SQLite so
reloading any session replays the full process timeline and preview card.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
from typing import Any, AsyncIterator
import uuid

from backend.agent.guardrails import (
    format_guardrail_error,
    parse_tool_arguments,
    validate_tool_arguments,
)
from backend.agent.tools import TOOL_LABELS, ToolContext, ToolRegistry, _atomic_write
from backend.agent.visual_critic import format_visual_feedback_for_agent, review_rendered_pages
from backend.config import get_effective_api_key, get_effective_vision_config, get_runtime_model_config
from backend.llm.prompts import (
    build_layered_messages,
    build_reasoner_planning_prompt,
)
from backend.llm.provider import BaseLLMProvider, StreamChunk, create_provider
from backend.memory.context_engine import (
    DEFAULT_MAX_CONTEXT_TOKENS,
    auto_compact_if_needed,
    build_pinned_workspace_card,
    extract_ambiguous_preferences,
    prune_tool_observations,
    trim_older_assistant_prose,
)
from backend.memory.store import StudioStore, get_store
from backend.templates.pptx_composer import SUPPORTED_LAYOUTS
from backend.templates.registry import list_templates as registry_list_templates


MAX_TOOL_ITERATIONS = 8
DEFAULT_SESSION_TITLES = {"", "新对话", "新建对话", "未命名对话", "New Chat"}
OUTLINE_APPROVAL_MESSAGE = "大纲已规划完成，可直接编辑条目后点击「确认大纲并继续生成」"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _auto_session_title(message: str) -> str:
    cleaned = re.sub(
        r"^(?:(?:请帮我|帮我|请为我|给我|制作一份|生成一份|做一份|写一份)\s*)+",
        "",
        (message or "").strip(),
    )
    cleaned = re.sub(r"\s+", " ", cleaned)
    if len(cleaned) > 28:
        cleaned = cleaned[:28].rstrip("，,、。 ") + "…"
    return cleaned or "新对话"


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if not raw_args:
        return {}
    try:
        parsed = json.loads(str(raw_args))
        return parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        return {"raw": str(raw_args)}


def _tool_parameter_schemas(registry: ToolRegistry) -> dict[str, dict[str, Any]]:
    """Map every registered tool name to its JSON-schema ``parameters`` object."""
    schemas: dict[str, dict[str, Any]] = {}
    for tool in registry.get_openai_tools():
        fn = tool.get("function") or {}
        if fn.get("name") and isinstance(fn.get("parameters"), dict):
            schemas[str(fn["name"])] = fn["parameters"]
    return schemas


def _guard_tool_call(
    schemas: dict[str, dict[str, Any]],
    fn_name: str,
    raw_args: Any,
) -> tuple[dict[str, Any], list[str]]:
    """Structured-output guardrail: repair/parse JSON arguments then validate vs schema.

    Returns ``(args, violations)``; a non-empty ``violations`` list means the tool
    must NOT be executed and the formatted error is fed back to the LLM.
    """
    args, parse_error = parse_tool_arguments(raw_args)
    if parse_error:
        return {}, [parse_error]
    schema = schemas.get(fn_name)
    if schema is None:
        return args, []
    return args, validate_tool_arguments(fn_name, args, schema)


async def _rejected_tool_result(
    fn_name: str,
    violations: list[str],
) -> tuple[bool, str, dict[str, Any]]:
    """Awaitable stand-in for ``registry.execute`` when guardrails reject a call."""
    output = json.loads(format_guardrail_error(fn_name, violations))
    return False, f"参数校验未通过：{violations[0]}"[:200], output


def _normalize_pinned_target(raw: Any) -> dict[str, Any] | None:
    """Sanitize the UI-provided ``pinned_target`` (``@Slide N`` / ``@Sheet: x``)."""
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    if kind not in {"slide", "section", "sheet"}:
        return None
    target: dict[str, Any] = {"kind": kind}
    try:
        index = int(raw["index"]) if raw.get("index") is not None else None
    except (TypeError, ValueError):
        index = None
    if index is not None and index >= 1:
        target["index"] = index
    name = str(raw.get("name") or "").strip()
    if name:
        target["name"] = name[:120]
    if "index" not in target and "name" not in target:
        return None
    label = str(raw.get("label") or "").strip()
    if not label:
        label = (
            f"Slide {target['index']}" if kind == "slide" and "index" in target
            else f"Sheet: {target.get('name', target.get('index'))}" if kind == "sheet"
            else f"Section {target.get('name') or target.get('index')}"
        )
    target["label"] = label[:120]
    return target


def _read_json_file(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _extract_pinned_slice(workspace_dir: Path, target: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """Return ``(json_slice, extra_meta)`` for the pinned slide/section/sheet from workspace IR."""
    kind = target["kind"]
    index = target.get("index")
    name = str(target.get("name") or "").strip()
    extra: dict[str, Any] = {}

    if kind == "slide":
        spec = _read_json_file(workspace_dir / "deck-spec.json")
        slides = spec.get("slides") if isinstance(spec, dict) else None
        if isinstance(slides, list) and index and 1 <= index <= len(slides):
            extra["total"] = len(slides)
            return slides[index - 1], extra
        if isinstance(slides, list):
            extra["total"] = len(slides)
        return None, extra

    if kind == "sheet":
        wb = _read_json_file(workspace_dir / "workbook.json")
        sheets = wb.get("sheets") if isinstance(wb, dict) else None
        if not isinstance(sheets, list):
            return None, extra
        found = None
        for i, sh in enumerate(sheets, 1):
            if not isinstance(sh, dict):
                continue
            if (name and str(sh.get("name") or "").strip() == name) or (not name and index == i):
                found = sh
                break
        if found is None and name:
            for sh in sheets:
                if isinstance(sh, dict) and name.lower() in str(sh.get("name") or "").lower():
                    found = sh
                    break
        if found is None:
            return None, extra
        rows = found.get("rows") if isinstance(found.get("rows"), list) else []
        extra["row_count"] = len(rows)
        extra["name"] = found.get("name")
        sliced = dict(found)
        if len(rows) > 40:
            sliced["rows"] = rows[:40]
            sliced["rows_truncated"] = f"仅展示前 40 行，共 {len(rows)} 行"
        return sliced, extra

    # section: group document.json blocks by level-1 headings
    doc = _read_json_file(workspace_dir / "document.json")
    blocks = doc.get("blocks") if isinstance(doc, dict) else None
    if not isinstance(blocks, list):
        return None, extra
    sections: list[dict[str, Any]] = []
    for blk in blocks:
        if not isinstance(blk, dict):
            continue
        if blk.get("kind") == "heading" and int(blk.get("level") or 1) == 1:
            sections.append({"heading": blk.get("text"), "blocks": [blk]})
        elif sections:
            sections[-1]["blocks"].append(blk)
    extra["total"] = len(sections)
    chosen = None
    if index and 1 <= index <= len(sections):
        chosen = sections[index - 1]
    elif name:
        for sec in sections:
            if name.lower() in str(sec.get("heading") or "").lower():
                chosen = sec
                break
    return chosen, extra


def _build_pinned_target_block(workspace_dir: Path, target: dict[str, Any], *, max_chars: int = 4000) -> str:
    """Layer-3 ``## 本轮用户定向锚定目标`` block with only the pinned IR slice."""
    kind = target["kind"]
    tool_hint = {
        "slide": f"`patch_pptx_slide`（slide_number={target.get('index', '?')}）",
        "section": "`patch_docx_section`（优先 action=replace_section，并带上 section_index 或 target 章节标题）",
        "sheet": f"`patch_xlsx_workbook`（sheet_name=\"{target.get('name', '')}\"，如 update_cells / upsert_formulas / update_sheet_rows / add_chart）",
    }[kind]
    sliced, extra = _extract_pinned_slice(workspace_dir, target)
    lines = [
        "## 本轮用户定向锚定目标",
        f"用户已在界面锚定改稿目标：**{target['label']}**。本轮修改只允许作用于该目标，其余内容必须保持不变。",
        f"请直接调用 {tool_hint} 完成修改，无需先调用 read_memory_context / list_templates，也不要整篇重写；改完后调用 build_and_render_artifact 验证。",
    ]
    if sliced is not None:
        raw = json.dumps(sliced, ensure_ascii=False, indent=2)
        if len(raw) > max_chars:
            raw = json.dumps(sliced, ensure_ascii=False)[:max_chars] + "…(truncated)"
        lines.append("该目标当前的 JSON 切片：")
        lines.append("```json\n" + raw + "\n```")
    else:
        lines.append("（未能在当前工作区源码中定位该目标切片，请先调用 inspect_current_artifact 确认其存在。）")
    marker = {**target, **{k: v for k, v in extra.items() if k in {"row_count", "total"}}}
    lines.append("锚定参数 JSON：" + json.dumps(marker, ensure_ascii=False))
    return "\n".join(lines)


def _inject_pinned_target_block(llm_messages: list[dict[str, Any]], block: str) -> list[dict[str, Any]]:
    """Insert the pinned block as a system message right before the final user message."""
    result = list(llm_messages)
    msg = {"role": "system", "content": block}
    for i in range(len(result) - 1, -1, -1):
        if result[i].get("role") == "user":
            result.insert(i, msg)
            return result
    result.append(msg)
    return result


def _sanitize_tool_output_for_trace(output: dict[str, Any]) -> dict[str, Any]:
    """Keep UI trace payloads crisp while preserving rich inspection data."""
    compact: dict[str, Any] = {}
    for k, v in output.items():
        if k == "evidence_block" and isinstance(v, str) and len(v) > 800:
            compact[k] = v[:800] + "…"
        elif k == "preview_text" and isinstance(v, str) and len(v) > 600:
            compact[k] = v[:600] + "…"
        elif k == "sheets" and isinstance(v, list):
            compact[k] = [{"name": s.get("name"), "row_count": s.get("row_count"), "formula_count": s.get("formula_count")} for s in v if isinstance(s, dict)]
        else:
            compact[k] = v
    return compact


def _summarize_tool_result_for_llm(tool_name: str, output: dict[str, Any]) -> str:
    """Serialize tool output cleanly for the next LLM reasoning iteration."""
    trimmed = dict(output)
    # Remove bulky preview arrays that the LLM does not need to inspect byte-for-byte
    if tool_name == "build_and_render_artifact":
        trimmed.pop("sheets", None)
        qa_status = str(trimmed.get("qa_status") or "").lower()
        issues = trimmed.get("issues") or (trimmed.get("validation") or {}).get("issues") or []
        formula_errors = trimmed.get("formula_errors") or (trimmed.get("validation") or {}).get("formula_errors") or []
        if not trimmed.get("ok", True) or qa_status == "failed" or formula_errors or issues:
            atype = str(trimmed.get("artifact_type") or "").lower()
            patch_hint = {
                "xlsx": "patch_xlsx_workbook（如 upsert_formulas / update_cells）",
                "docx": "patch_docx_section",
                "pptx": "patch_pptx_slide",
            }.get(atype, "对应局部修改工具")
            trimmed["self_repair_instruction"] = (
                f"QA 门禁未通过（qa_status={qa_status or 'failed'}）。请立即检查 error / issues / formula_errors 中的精确位置，"
                f"调用 {patch_hint} 修复问题后，再次调用 build_and_render_artifact 验证通过。"
            )
    raw = json.dumps(trimmed, ensure_ascii=False)
    if len(raw) > 8000:
        return raw[:8000] + "…(truncated)"
    return raw


def _make_initial_plan() -> list[dict[str, Any]]:
    return [
        {"id": "context", "title": "读取偏好记忆与参考资料", "status": "in_progress"},
        {"id": "outline", "title": "规划文档结构与视觉模板", "status": "pending"},
        {"id": "compose", "title": "编写受控源码工作区", "status": "pending"},
        {"id": "build_qa", "title": "编译产物、执行 QA 与渲染", "status": "pending"},
        {"id": "deliver", "title": "整理交付摘要与改稿建议", "status": "pending"},
    ]


def _advance_plan(steps: list[dict[str, Any]], tool_name: str, ok: bool) -> list[dict[str, Any]]:
    """Update plan step states deterministically as real tools execute."""
    updated = [dict(s) for s in steps]
    by_id = {s["id"]: s for s in updated}

    if tool_name in (
        "read_memory_context",
        "list_templates",
        "read_uploaded_file",
        "search_uploaded_docs",
        "inspect_current_artifact",
    ):
        by_id["context"]["status"] = "done" if ok else "error"
        if by_id["outline"]["status"] == "pending":
            by_id["outline"]["status"] = "in_progress"
    elif tool_name == "write_outline":
        by_id["context"]["status"] = "done"
        by_id["outline"]["status"] = "done" if ok else "error"
        if by_id["compose"]["status"] == "pending":
            by_id["compose"]["status"] = "in_progress"
    elif tool_name in (
        "generate_pptx_project",
        "patch_pptx_slide",
        "generate_docx_project",
        "patch_docx_section",
        "generate_xlsx_project",
        "patch_xlsx_workbook",
        "retheme_current_artifact",
    ):
        by_id["context"]["status"] = "done"
        by_id["outline"]["status"] = "done"
        by_id["compose"]["status"] = "done" if ok else "error"
        if by_id["build_qa"]["status"] == "pending":
            by_id["build_qa"]["status"] = "in_progress"
    elif tool_name == "build_and_render_artifact":
        by_id["context"]["status"] = "done"
        by_id["outline"]["status"] = "done"
        by_id["compose"]["status"] = "done"
        by_id["build_qa"]["status"] = "done" if ok else "error"
        if ok and by_id["deliver"]["status"] == "pending":
            by_id["deliver"]["status"] = "in_progress"
    return updated


def _has_cross_format_intent(user_message: str, locked_type: str | None) -> bool:
    """Detect whether the user is explicitly asking to convert to a different Office format."""
    if locked_type not in {"pptx", "docx", "xlsx"}:
        return False
    low = (user_message or "").lower()
    mentions_docx = any(k in low for k in ("word", "docx", "配套文档", "转成文档", "做成文档", "分析报告", "会议纪要"))
    mentions_xlsx = any(k in low for k in ("excel", "xlsx", "工作簿", "电子表格", "kpi看板", "预算表"))
    mentions_pptx = any(k in low for k in ("ppt", "pptx", "幻灯片", "演示文稿", "转成演示"))
    if locked_type == "pptx" and (mentions_docx or mentions_xlsx):
        return True
    if locked_type == "docx" and (mentions_pptx or mentions_xlsx):
        return True
    if locked_type == "xlsx" and (mentions_pptx or mentions_docx):
        return True
    return False


def _normalize_outline_payload(
    outline: dict[str, Any],
    *,
    fallback_artifact_type: str = "pptx",
    fallback_template_name: str = "默认模板",
) -> dict[str, Any]:
    """Normalize an outline payload into the canonical OutlinePreview shape."""
    title = str(outline.get("title") or "文档大纲").strip() or "文档大纲"
    atype = str(outline.get("artifact_type") or fallback_artifact_type or "pptx").strip().lower()
    if atype not in {"pptx", "docx", "xlsx"}:
        atype = fallback_artifact_type if fallback_artifact_type in {"pptx", "docx", "xlsx"} else "pptx"
    template_name = str(outline.get("template_name") or fallback_template_name or "默认模板").strip()
    raw_items = outline.get("items") or []
    normalized_items: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, 1):
        if not isinstance(item, dict):
            item = {"index": idx, "title": str(item)}
        item_title = str(item.get("title") or f"第 {idx} 节").strip()
        item_summary = str(item.get("summary") or "").strip()
        layout = str(item.get("layout") or "").strip() or None
        points = [str(p).strip() for p in (item.get("points") or []) if str(p).strip()] or None
        normalized_items.append(
            {
                "index": idx,
                "title": item_title,
                "summary": item_summary,
                "layout": layout,
                "points": points,
            }
        )
    return {
        "title": title,
        "artifact_type": atype,
        "template_name": template_name,
        "items": normalized_items,
    }


def _write_outline_markdown(workspace_dir: Path, outline: dict[str, Any]) -> None:
    """Persist normalized outline JSON to ``workspace_dir/outline.md`` atomically."""
    title = str(outline.get("title") or "文档大纲")
    atype = str(outline.get("artifact_type") or "pptx").upper()
    template_name = str(outline.get("template_name") or "默认模板")
    items = outline.get("items") or []
    lines = [f"# {title}", "", f"> 类型：`{atype}` · 模板：`{template_name}` · 共 {len(items)} 项", ""]
    for idx, item in enumerate(items, 1):
        if not isinstance(item, dict):
            continue
        num = int(item.get("index") or idx)
        item_title = str(item.get("title") or f"第 {num} 节")
        item_summary = str(item.get("summary") or "")
        layout = str(item.get("layout") or "")
        points = [str(p) for p in (item.get("points") or []) if p]
        lines.append(f"## {num}. {item_title}" + (f" (`{layout}`)" if layout else ""))
        if item_summary:
            lines.append(f"- {item_summary}")
        for pt in points:
            lines.append(f"  - {pt}")
        lines.append("")
    _atomic_write(workspace_dir / "outline.md", "\n".join(lines).rstrip() + "\n")


def _apply_approved_outline_to_demo_spec(
    tool_name: str,
    spec: dict[str, Any],
    approved_outline: dict[str, Any],
    original_outline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Patch DemoRuleProvider's generated project spec with user-edited outline fields."""
    patched = dict(spec)
    outline_title = str(approved_outline.get("title") or "").strip()
    orig_title = str((original_outline or {}).get("title") or "").strip()
    outline_items = [it for it in (approved_outline.get("items") or []) if isinstance(it, dict)]
    orig_items = [it for it in ((original_outline or {}).get("items") or []) if isinstance(it, dict)]

    if outline_title:
        patched["title"] = outline_title

    if tool_name == "generate_pptx_project":
        slides = [dict(s) for s in (patched.get("slides") or []) if isinstance(s, dict)]
        if outline_items:
            new_slides: list[dict[str, Any]] = []
            for idx, item in enumerate(outline_items):
                item_title = str(item.get("title") or "").strip()
                item_summary = str(item.get("summary") or "").strip()
                item_layout = str(item.get("layout") or "").strip()
                item_points = [str(p).strip() for p in (item.get("points") or []) if str(p).strip()]
                orig_item_title = str(orig_items[idx].get("title") or "").strip() if idx < len(orig_items) else ""

                if idx < len(slides):
                    slide = dict(slides[idx])
                    if idx == 0:
                        if item_title and item_title != orig_item_title:
                            slide["title"] = item_title
                        elif outline_title and outline_title != orig_title:
                            slide["title"] = outline_title
                        elif item_title:
                            slide["title"] = item_title
                    elif item_title:
                        slide["title"] = item_title
                    if item_summary:
                        slide["subtitle"] = item_summary
                    new_slides.append(slide)
                else:
                    chosen_layout = (
                        item_layout
                        if item_layout in SUPPORTED_LAYOUTS and item_layout != "cover"
                        else "cards"
                    )
                    pts = item_points or [item_summary or item_title or "核心执行要点", "阶段目标与量化验收标准"]
                    new_slides.append(
                        {
                            "layout": "cards" if chosen_layout not in ("cards", "quote", "closing") else chosen_layout,
                            "title": item_title or f"新增页面 {idx + 1}",
                            "subtitle": item_summary or "按审核确认大纲新增内容",
                            "cards": [{"title": pt[:24], "detail": pt} for pt in pts[:3]],
                        }
                    )
            patched["slides"] = new_slides
        elif outline_title and slides:
            slides[0]["title"] = outline_title
            patched["slides"] = slides

    elif tool_name == "generate_docx_project":
        blocks = [dict(b) for b in (patched.get("blocks") or []) if isinstance(b, dict)]
        heading_indices = [i for i, b in enumerate(blocks) if b.get("kind") == "heading"]
        for pos, b_idx in enumerate(heading_indices):
            if pos < len(outline_items):
                item_title = str(outline_items[pos].get("title") or "").strip()
                if item_title:
                    blocks[b_idx]["text"] = item_title
        patched["blocks"] = blocks

    return patched


class _ResumedDemoProvider(BaseLLMProvider):
    """Wraps DemoRuleProvider on HITL resume so it respects checkpoints & edited outlines."""

    def __init__(
        self,
        inner: BaseLLMProvider,
        *,
        approved_outline: dict[str, Any],
        original_outline: dict[str, Any] | None,
        skip_msg_idx: int,
    ) -> None:
        self._inner = inner
        self.provider_name = inner.provider_name
        self.default_model = inner.default_model
        self.reasoner_model = inner.reasoner_model
        self._approved_outline = approved_outline
        self._original_outline = original_outline
        self._skip_msg_idx = skip_msg_idx

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
    ) -> AsyncIterator[StreamChunk]:
        # Omit the synthetic confirmation user message so DemoRuleProvider sees
        # all pre-checkpoint tool calls (including write_outline) as already completed.
        filtered = [
            m for idx, m in enumerate(messages)
            if idx != self._skip_msg_idx
        ]
        orig_title = str((self._original_outline or {}).get("title") or "").strip()
        new_title = str(self._approved_outline.get("title") or "").strip()

        async for chunk in self._inner.stream_chat(
            filtered,
            tools=tools,
            model=model,
            temperature=temperature,
        ):
            if chunk.type == "tool_calls" and chunk.tool_calls:
                patched_calls: list[dict[str, Any]] = []
                for tc in chunk.tool_calls:
                    fn = dict(tc.get("function") or {})
                    fn_name = str(fn.get("name") or "")
                    if fn_name in (
                        "generate_pptx_project",
                        "generate_docx_project",
                        "generate_xlsx_project",
                    ):
                        args = _parse_tool_arguments(fn.get("arguments"))
                        patched_args = _apply_approved_outline_to_demo_spec(
                            fn_name,
                            args,
                            self._approved_outline,
                            self._original_outline,
                        )
                        fn["arguments"] = json.dumps(patched_args, ensure_ascii=False)
                        patched_calls.append({**tc, "function": fn})
                    else:
                        patched_calls.append(tc)
                yield StreamChunk(
                    type="tool_calls",
                    tool_calls=patched_calls,
                    finish_reason=chunk.finish_reason,
                    usage=chunk.usage,
                )
            elif (
                chunk.type == "content"
                and chunk.delta
                and orig_title
                and new_title
                and orig_title != new_title
                and orig_title in chunk.delta
            ):
                yield StreamChunk(
                    type="content",
                    delta=chunk.delta.replace(orig_title, new_title),
                    finish_reason=chunk.finish_reason,
                    usage=chunk.usage,
                )
            else:
                yield chunk

    async def test_connection(self, model: str | None = None) -> dict[str, Any]:
        return await self._inner.test_connection(model=model)


async def run_agent_turn(
    *,
    session_id: str,
    user_message: str,
    artifact_type: str | None = None,
    template_id: str | None = None,
    use_reasoner: bool = False,
    enable_visual_critic: bool | None = None,
    require_outline_approval: bool = False,
    pinned_target: dict[str, Any] | None = None,
    run_id: str | None = None,
    store: StudioStore | None = None,
    max_context_tokens: int = DEFAULT_MAX_CONTEXT_TOKENS,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Execute one full conversational Agent turn and yield `(event_type, data)` tuples."""
    store = store or get_store()
    session = store.get_session(session_id, include_details=True)
    if session is None:
        yield ("error", {"message": f"会话不存在：{session_id}"})
        return

    run_id = run_id or f"run-{uuid.uuid4().hex[:10]}"
    started_at = _now_iso()
    t0 = time.perf_counter()

    workspace_name = session["workspace_name"]
    workspace_dir = Path(session["workspace_path"]).resolve()
    workspace_dir.mkdir(parents=True, exist_ok=True)

    # Persist user turn immediately & update title if still default
    session_title = session.get("title") or "新对话"
    if session_title in DEFAULT_SESSION_TITLES:
        session_title = _auto_session_title(user_message)
        store.update_session(session_id, title=session_title)

    # Update session metadata if user explicitly selected artifact_type/template_id
    patch: dict[str, Any] = {}
    if artifact_type and artifact_type in {"pptx", "docx", "xlsx", "auto"}:
        patch["artifact_type"] = artifact_type
    if template_id is not None:
        patch["template_id"] = template_id
    if patch:
        store.update_session(session_id, **patch)

    store.append_message(session_id, "user", user_message)

    # Load runtime model config & instantiate provider
    model_cfg = get_runtime_model_config(include_secret=False)
    vision_cfg = get_effective_vision_config()
    visual_critic_active = (
        bool(enable_visual_critic)
        if enable_visual_critic is not None
        else bool(vision_cfg.get("enabled", False))
    )
    api_key = get_effective_api_key()
    provider = create_provider(model_cfg, api_key=api_key)
    active_model = provider.reasoner_model if (use_reasoner and provider.provider_name != "demo") else provider.default_model

    # Gather runtime context snapshot
    effective_atype = artifact_type if artifact_type in {"pptx", "docx", "xlsx"} else None
    memory_overview = store.get_memory_overview(artifact_type=effective_atype)
    ambiguous_preferences = extract_ambiguous_preferences(memory_overview)
    templates = registry_list_templates()
    uploaded_files = store.list_files(session_id)
    memory_applied = [
        f"{p.get('key')}: {p.get('value')}" for p in (memory_overview.get("preferences") or [])[:6]
    ]

    # Inspect live disk ground-truth workspace state (Pinned Workspace Card)
    pinned_workspace_card = build_pinned_workspace_card(workspace_dir)
    existing_manifest: dict[str, Any] = {}
    manifest_path = workspace_dir / "artifact.json"
    if manifest_path.is_file():
        try:
            existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing_manifest = {}

    workspace_info = {
        "workspace_name": workspace_name,
        "artifact_type": (pinned_workspace_card or {}).get("artifact_type") or existing_manifest.get("artifact_type"),
        "template_id": (pinned_workspace_card or {}).get("template_id") or existing_manifest.get("template") or template_id or session.get("template_id"),
        "files": sorted(
            p.name for p in workspace_dir.iterdir()
            if p.is_file() and not p.name.startswith(".")
        ),
    }

    # Prepare trace & token telemetry accumulators
    recorded_events: list[dict[str, Any]] = []
    thinking_chunks: list[str] = []
    turn_prompt_tokens = 0
    turn_completion_tokens = 0
    turn_cache_hit_tokens = 0
    turn_cache_miss_tokens = 0
    turn_tokens_saved_pruning = 0

    def _accumulate_usage(usage: dict[str, Any] | None) -> None:
        nonlocal turn_prompt_tokens, turn_completion_tokens, turn_cache_hit_tokens, turn_cache_miss_tokens
        if not isinstance(usage, dict) or not usage:
            return
        turn_prompt_tokens += int(usage.get("prompt_tokens") or 0)
        turn_completion_tokens += int(usage.get("completion_tokens") or 0)
        turn_cache_hit_tokens += int(usage.get("prompt_cache_hit_tokens") or 0)
        turn_cache_miss_tokens += int(usage.get("prompt_cache_miss_tokens") or 0)

    def record(ev_type: str, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        if ev_type == "thinking":
            thinking_chunks.append(str(data.get("delta") or ""))
        elif ev_type not in ("token", "artifact_progress"):
            recorded_events.append({"type": ev_type, "data": data})
        return (ev_type, data)

    # 1. Emit run_start
    yield record(
        "run_start",
        {
            "run_id": run_id,
            "session_id": session_id,
            "model": active_model,
            "provider": provider.provider_name,
            "memory_applied": memory_applied,
            "started_at": started_at,
        },
    )

    # 2. Automatic Watermark Compaction (Pillar 2) before assembling prompt context
    compaction_report = await auto_compact_if_needed(
        store,
        session_id,
        provider=provider,
        max_context_tokens=max_context_tokens,
        keep_recent=4,
    )
    if compaction_report is not None:
        yield record("context_compacted", compaction_report)

    # Refresh post-compaction context stats & structured anchor
    context_stats = store.get_context_stats(session_id, max_context_tokens=max_context_tokens)
    anchor = store.get_anchor(session_id)

    # 3. Emit initial plan
    plan_steps = _make_initial_plan()
    yield record("plan", {"steps": plan_steps})

    # 4. Optional Phase-1 Hybrid Reasoner Planning (`R1 深度规划`)
    reasoner_plan_note = ""
    if use_reasoner:
        plan_messages = build_reasoner_planning_prompt(
            user_message=user_message,
            artifact_type_hint=artifact_type,
            template_id_hint=template_id,
            uploaded_files=uploaded_files,
        )
        plan_text_parts: list[str] = []
        try:
            async for chunk in provider.stream_chat(
                plan_messages,
                tools=None,
                model=provider.reasoner_model,
            ):
                if chunk.type == "thinking" and chunk.delta:
                    yield record("thinking", {"delta": chunk.delta})
                elif chunk.type == "content" and chunk.delta:
                    plan_text_parts.append(chunk.delta)
                    yield record("thinking", {"delta": chunk.delta})
                elif chunk.type == "done" and chunk.usage:
                    _accumulate_usage(chunk.usage)
            if plan_text_parts:
                reasoner_plan_note = "".join(plan_text_parts).strip()
                yield record("thinking", {"delta": "\n\n---\n开始按规划执行工具调用…\n"})
        except Exception as exc:
            # Non-fatal: continue smoothly with chat model
            yield record("thinking", {"delta": f"\n（深度规划阶段已回退到主模型：{exc}）\n"})

    # 5. Assemble 3-Layer Cache-Aligned Messages (Pillar 1 + Pillar 3)
    recent_history = store.get_llm_context_messages(
        session_id,
        max_chars=24000,
        include_summary_message=False,
    )
    if context_stats.get("watermark_zone") == "yellow":
        recent_history, soft_saved = trim_older_assistant_prose(recent_history, keep_recent=4)
        turn_tokens_saved_pruning += soft_saved

    resolved_hint = artifact_type or session.get("artifact_type")
    if _has_cross_format_intent(user_message, resolved_hint):
        prompt_artifact_hint = "auto"
    else:
        prompt_artifact_hint = resolved_hint

    llm_messages: list[dict[str, Any]] = build_layered_messages(
        recent_messages=recent_history,
        artifact_type_hint=prompt_artifact_hint,
        template_id_hint=template_id or session.get("template_id"),
        memory_overview=memory_overview,
        ambiguous_preferences=ambiguous_preferences,
        templates=templates,
        uploaded_files=uploaded_files,
        workspace_info=workspace_info,
        pinned_workspace_card=pinned_workspace_card,
        anchor=anchor,
        compacted_summary=context_stats.get("summary_preview") or None,
        reasoner_plan_note=reasoner_plan_note or None,
    )

    # 5b. Contextual Target Pinning: inject ONLY the pinned slide/section/sheet IR slice (Layer 3)
    pinned = _normalize_pinned_target(pinned_target)
    if pinned is not None and pinned_workspace_card:
        llm_messages = _inject_pinned_target_block(
            llm_messages,
            _build_pinned_target_block(workspace_dir, pinned),
        )
        yield record("thinking", {"delta": f"已锚定改稿目标：{pinned['label']}，仅注入该目标源码切片。\n"})

    # 6. ReAct Tool-Calling Loop with Dynamic Tool Filtering & Intra-Turn Tool Observation Masking
    registry = ToolRegistry()
    tool_schemas = _tool_parameter_schemas(registry)
    tool_filter_atype = (
        prompt_artifact_hint
        if prompt_artifact_hint in {"pptx", "docx", "xlsx"}
        else None
    )
    openai_tools = registry.get_openai_tools(
        artifact_type=tool_filter_atype,
        has_existing_artifact=bool(pinned_workspace_card),
        has_uploaded_files=bool(uploaded_files),
    )
    side_queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
    tool_ctx = ToolContext(
        session_id=session_id,
        workspace_name=workspace_name,
        workspace_dir=workspace_dir,
        store=store,
        event_queue=side_queue,
        artifact_type=effective_atype or existing_manifest.get("artifact_type") or "pptx",
        template_id=template_id or session.get("template_id"),
    )

    final_answer_parts: list[str] = []
    temperature = float(model_cfg.get("temperature", 0.3))
    visual_repair_count = 0
    last_outline_preview: dict[str, Any] | None = None
    active_exec_task: asyncio.Task[Any] | None = None

    try:
        for iteration in range(MAX_TOOL_ITERATIONS):
            if iteration > 0:
                llm_messages, pruned_tokens = prune_tool_observations(
                    llm_messages,
                    keep_recent_tool_msgs=2,
                )
                turn_tokens_saved_pruning += pruned_tokens

            iter_content_parts: list[str] = []
            iter_tool_calls: list[dict[str, Any]] = []

            async for chunk in provider.stream_chat(
                llm_messages,
                tools=openai_tools,
                model=provider.default_model,
                temperature=temperature,
            ):
                if chunk.type == "thinking" and chunk.delta:
                    yield record("thinking", {"delta": chunk.delta})
                elif chunk.type == "content" and chunk.delta:
                    iter_content_parts.append(chunk.delta)
                    yield ("token", {"delta": chunk.delta})
                elif chunk.type == "tool_calls" and chunk.tool_calls:
                    iter_tool_calls = chunk.tool_calls
                elif chunk.type == "done" and chunk.usage:
                    _accumulate_usage(chunk.usage)

            iter_content = "".join(iter_content_parts)

            if not iter_tool_calls:
                final_answer_parts.append(iter_content)
                break

            # Append assistant tool_call turn to LLM message list
            llm_messages.append(
                {
                    "role": "assistant",
                    "content": iter_content or "",
                    "tool_calls": iter_tool_calls,
                }
            )
            if iter_content.strip():
                final_answer_parts.append(iter_content)

            # Execute each requested tool sequentially, draining side-channel SSE events live
            for tc_idx, tc in enumerate(iter_tool_calls):
                tc_id = str(tc.get("id") or f"call_{uuid.uuid4().hex[:10]}")
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "")
                fn_args, guard_violations = _guard_tool_call(tool_schemas, fn_name, fn.get("arguments"))
                if isinstance(tc.get("function"), dict):
                    # Keep assistant history valid JSON even when arguments were repaired/rejected
                    tc["function"]["arguments"] = json.dumps(fn_args, ensure_ascii=False)

                yield record(
                    "tool_start",
                    {
                        "tool_call_id": tc_id,
                        "name": fn_name,
                        "label": TOOL_LABELS.get(fn_name, fn_name),
                        "arguments": fn_args,
                    },
                )

                t_tool = time.perf_counter()
                exec_task = asyncio.create_task(
                    _rejected_tool_result(fn_name, guard_violations)
                    if guard_violations
                    else registry.execute(fn_name, fn_args, tool_ctx)
                )
                active_exec_task = exec_task

                # Stream any live side-channel events (e.g. artifact_progress / outline_preview) while tool runs
                while not exec_task.done():
                    try:
                        ev_type, ev_data = await asyncio.wait_for(side_queue.get(), timeout=0.08)
                        if ev_type == "outline_preview" and isinstance(ev_data, dict):
                            last_outline_preview = ev_data
                        yield record(ev_type, ev_data)
                    except asyncio.TimeoutError:
                        continue

                ok, summary, output = await exec_task
                # Drain any remaining side-channel events queued right before completion
                while not side_queue.empty():
                    ev_type, ev_data = side_queue.get_nowait()
                    if ev_type == "outline_preview" and isinstance(ev_data, dict):
                        last_outline_preview = ev_data
                    yield record(ev_type, ev_data)

                duration_ms = int((time.perf_counter() - t_tool) * 1000)

                yield record(
                    "tool_result",
                    {
                        "tool_call_id": tc_id,
                        "name": fn_name,
                        "ok": ok,
                        "summary": summary,
                        "duration_ms": duration_ms,
                        "output": _sanitize_tool_output_for_trace(output),
                    },
                )

                # Update plan steps dynamically
                new_plan = _advance_plan(plan_steps, fn_name, ok)
                if new_plan != plan_steps:
                    plan_steps = new_plan
                    yield record("plan", {"steps": plan_steps})

                # Optional Multi-Agent Visual Critic pass after successful build & render
                output_for_llm: dict[str, Any] = output
                if (
                    fn_name == "build_and_render_artifact"
                    and ok
                    and visual_critic_active
                    and (output.get("preview_urls") or (tool_ctx.last_artifact or {}).get("preview_urls"))
                ):
                    preview_urls = output.get("preview_urls") or (tool_ctx.last_artifact or {}).get("preview_urls") or []
                    built_atype = str(output.get("artifact_type") or tool_ctx.artifact_type or "pptx")
                    built_title = str(
                        existing_manifest.get("title")
                        or session_title
                        or output.get("filename")
                        or workspace_name
                    )
                    visual_review = await review_rendered_pages(
                        workspace_dir,
                        preview_urls,
                        artifact_type=built_atype,
                        title=built_title,
                        vision_cfg=vision_cfg,
                    )
                    yield record("visual_review", visual_review)

                    if isinstance(tool_ctx.last_artifact, dict):
                        tool_ctx.last_artifact["visual_review"] = visual_review

                    output_for_llm = dict(output)
                    output_for_llm["visual_review"] = visual_review

                    has_real_vlm_high = visual_review.get("mode") == "vlm" and any(
                        isinstance(it, dict) and it.get("severity") == "high"
                        for it in (visual_review.get("issues") or [])
                    )
                    if (
                        visual_review.get("verdict") == "revise"
                        and visual_repair_count == 0
                        and (provider.provider_name != "demo" or has_real_vlm_high)
                    ):
                        feedback = format_visual_feedback_for_agent(visual_review, built_atype)
                        if feedback:
                            visual_repair_count += 1
                            output_for_llm["visual_review_feedback"] = feedback

                # Feed tool result back into LLM context
                llm_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": _summarize_tool_result_for_llm(fn_name, output_for_llm),
                    }
                )

                # HITL Outline Approval Checkpoint — interrupt cleanly right after write_outline
                if fn_name == "write_outline" and ok and require_outline_approval:
                    # Ensure any remaining batched tool_call_ids have valid stub tool messages
                    for skipped_tc in iter_tool_calls[tc_idx + 1 :]:
                        skipped_id = str(skipped_tc.get("id") or "")
                        if skipped_id:
                            llm_messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": skipped_id,
                                    "content": json.dumps(
                                        {"ok": False, "paused": True, "reason": "Awaiting user outline approval"},
                                        ensure_ascii=False,
                                    ),
                                }
                            )

                    outline_data = (
                        last_outline_preview
                        or (output.get("outline") if isinstance(output, dict) else None)
                        or {}
                    )
                    resolved_atype = str(
                        outline_data.get("artifact_type")
                        or tool_ctx.artifact_type
                        or effective_atype
                        or "pptx"
                    )
                    checkpoint_state = {
                        "loop_messages": llm_messages,
                        "plan_steps": plan_steps,
                        "outline_preview": outline_data,
                        "artifact_type": resolved_atype,
                        "template_id": tool_ctx.template_id or template_id or session.get("template_id"),
                        "use_reasoner": use_reasoner,
                        "enable_visual_critic": visual_critic_active,
                        "recorded_events": recorded_events,
                        "thinking_chunks": thinking_chunks,
                        "session_title": session_title,
                        "user_message": user_message,
                        "active_model": active_model,
                        "provider_name": provider.provider_name,
                        "prompt_tokens_turn": turn_prompt_tokens,
                        "completion_tokens_turn": turn_completion_tokens,
                        "cache_hit_tokens_turn": turn_cache_hit_tokens,
                        "cache_miss_tokens_turn": turn_cache_miss_tokens,
                        "pruning_tokens_saved": turn_tokens_saved_pruning,
                        "max_context_tokens": max_context_tokens,
                        "started_at": started_at,
                        "elapsed_ms_before_pause": int((time.perf_counter() - t0) * 1000),
                        "approval_message": OUTLINE_APPROVAL_MESSAGE,
                    }
                    chk = store.save_checkpoint(
                        run_id,
                        session_id,
                        "outline_approval",
                        checkpoint_state,
                    )
                    approval_payload = {
                        "run_id": run_id,
                        "checkpoint_id": chk["id"],
                        "checkpoint_type": "outline_approval",
                        "artifact_type": resolved_atype,
                        "outline": outline_data,
                        "message": OUTLINE_APPROVAL_MESSAGE,
                    }
                    yield record("approval_required", approval_payload)
                    return
        else:
            # Safety fallback if iteration cap reached without final text reply
            if not final_answer_parts:
                fallback_msg = "已完成所有工具执行步骤。你可以在上方卡片预览或下载最新交付物，并在右侧工作台查看源码与质检详情。"
                final_answer_parts.append(fallback_msg)
                yield ("token", {"delta": fallback_msg})

        # Mark all plan steps complete before finishing
        final_plan = [
            {**s, "status": "done" if s["status"] in ("pending", "in_progress") else s["status"]}
            for s in plan_steps
        ]
        if final_plan != plan_steps:
            plan_steps = final_plan
            yield record("plan", {"steps": plan_steps})

        final_text = "\n\n".join(p.strip() for p in final_answer_parts if p and p.strip()).strip()
        if not final_text:
            final_text = "已完成处理，请查看上方预览卡片或右侧工作台。"
            yield ("token", {"delta": final_text})

        # Consolidate thinking chunks into a single compact event for persistence replay
        persisted_events: list[dict[str, Any]] = []
        if thinking_chunks:
            persisted_events.append({"type": "thinking", "data": {"delta": "".join(thinking_chunks)}})
        persisted_events.extend(recorded_events)

        total_ms = int((time.perf_counter() - t0) * 1000)
        persisted_events.append({"type": "run_complete", "data": {"run_id": run_id, "duration_ms": total_ms}})

        saved_msg = store.append_message(
            session_id,
            "assistant",
            final_text,
            events=persisted_events,
            artifact=tool_ctx.last_artifact,
        )
        # Persist cumulative token usage, KV prefix cache hits, and pruning savings
        if (
            turn_prompt_tokens
            or turn_completion_tokens
            or turn_cache_hit_tokens
            or turn_tokens_saved_pruning
        ):
            store.record_token_usage(
                session_id,
                prompt_tokens=turn_prompt_tokens,
                completion_tokens=turn_completion_tokens,
                cache_hit_tokens=turn_cache_hit_tokens,
                cache_miss_tokens=turn_cache_miss_tokens,
                tokens_saved_by_pruning=turn_tokens_saved_pruning,
            )

        updated_stats = store.get_context_stats(session_id, max_context_tokens=max_context_tokens)

        yield (
            "run_complete",
            {
                "run_id": run_id,
                "message_id": saved_msg["id"],
                "session_title": session_title,
                "duration_ms": total_ms,
                "context_stats": updated_stats,
            },
        )

    except asyncio.CancelledError:
        # True cancellation: stop any in-flight tool, persist a clean marker, then
        # re-raise so RunManager records ``run_cancelled`` and the task ends cancelled.
        if active_exec_task is not None and not active_exec_task.done():
            active_exec_task.cancel()
        try:
            store.append_message(
                session_id,
                "assistant",
                "（已中止本次生成）",
                events=recorded_events,
                artifact=tool_ctx.last_artifact,
            )
        except Exception:
            pass
        raise
    except Exception as exc:
        err_text = str(exc) or "Agent 执行异常"
        yield ("error", {"message": err_text, "detail": repr(exc)})
        # Persist partial error message so conversation history stays consistent
        try:
            store.append_message(
                session_id,
                "assistant",
                f"执行中断：{err_text}",
                events=recorded_events,
                artifact=tool_ctx.last_artifact,
            )
        except Exception:
            pass


async def resume_agent_turn(
    *,
    session_id: str,
    run_id: str,
    approved: bool = True,
    edited_outline: dict[str, Any] | None = None,
    feedback: str = "",
    store: StudioStore | None = None,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Resume a paused HITL outline-approval checkpoint cleanly."""
    store = store or get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        yield ("error", {"message": f"会话不存在：{session_id}"})
        return

    chk = store.get_checkpoint(run_id)
    if chk is None or chk.get("session_id") != session_id:
        yield ("error", {"message": f"未找到可恢复的断点：{run_id}"})
        return
    if chk.get("status") != "awaiting_approval":
        yield ("error", {"message": f"断点状态不可恢复（当前状态：{chk.get('status')}）"})
        return

    state = chk.get("payload") if isinstance(chk.get("payload"), dict) else {}
    t_resume = time.perf_counter()
    prior_elapsed_ms = int(state.get("elapsed_ms_before_pause") or 0)
    max_context_tokens = int(state.get("max_context_tokens") or DEFAULT_MAX_CONTEXT_TOKENS)
    session_title = str(state.get("session_title") or session.get("title") or "新对话")
    recorded_events: list[dict[str, Any]] = list(state.get("recorded_events") or [])
    thinking_chunks: list[str] = list(state.get("thinking_chunks") or [])

    if not approved:
        store.update_checkpoint_status(run_id, "cancelled")
        cancel_text = "已取消本次生成，你可以调整需求后重新发起。"
        yield ("token", {"delta": cancel_text})
        total_ms = prior_elapsed_ms + int((time.perf_counter() - t_resume) * 1000)
        persisted_events: list[dict[str, Any]] = []
        if thinking_chunks:
            persisted_events.append({"type": "thinking", "data": {"delta": "".join(thinking_chunks)}})
        persisted_events.extend(recorded_events)
        persisted_events.append({"type": "run_complete", "data": {"run_id": run_id, "duration_ms": total_ms, "cancelled": True}})
        saved_msg = store.append_message(
            session_id,
            "assistant",
            cancel_text,
            events=persisted_events,
            artifact=None,
        )
        updated_stats = store.get_context_stats(session_id, max_context_tokens=max_context_tokens)
        yield (
            "run_complete",
            {
                "run_id": run_id,
                "message_id": saved_msg["id"],
                "session_title": session_title,
                "duration_ms": total_ms,
                "cancelled": True,
                "context_stats": updated_stats,
            },
        )
        return

    # Approved — transition checkpoint state and continue the ReAct loop
    store.update_checkpoint_status(run_id, "resumed")

    workspace_name = session["workspace_name"]
    workspace_dir = Path(session["workspace_path"]).resolve()
    workspace_dir.mkdir(parents=True, exist_ok=True)

    llm_messages: list[dict[str, Any]] = list(state.get("loop_messages") or [])
    plan_steps: list[dict[str, Any]] = list(state.get("plan_steps") or _make_initial_plan())
    original_outline: dict[str, Any] = dict(state.get("outline_preview") or {})
    resolved_atype = str(
        state.get("artifact_type")
        or original_outline.get("artifact_type")
        or session.get("artifact_type")
        or "pptx"
    )
    resolved_template_id = state.get("template_id") or session.get("template_id")
    visual_critic_active = bool(state.get("enable_visual_critic", False))

    turn_prompt_tokens = int(state.get("prompt_tokens_turn") or 0)
    turn_completion_tokens = int(state.get("completion_tokens_turn") or 0)
    turn_cache_hit_tokens = int(state.get("cache_hit_tokens_turn") or 0)
    turn_cache_miss_tokens = int(state.get("cache_miss_tokens_turn") or 0)
    turn_tokens_saved_pruning = int(state.get("pruning_tokens_saved") or 0)

    def _accumulate_usage(usage: dict[str, Any] | None) -> None:
        nonlocal turn_prompt_tokens, turn_completion_tokens, turn_cache_hit_tokens, turn_cache_miss_tokens
        if not isinstance(usage, dict) or not usage:
            return
        turn_prompt_tokens += int(usage.get("prompt_tokens") or 0)
        turn_completion_tokens += int(usage.get("completion_tokens") or 0)
        turn_cache_hit_tokens += int(usage.get("prompt_cache_hit_tokens") or 0)
        turn_cache_miss_tokens += int(usage.get("prompt_cache_miss_tokens") or 0)

    def record(ev_type: str, data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        if ev_type == "thinking":
            thinking_chunks.append(str(data.get("delta") or ""))
        elif ev_type not in ("token", "artifact_progress"):
            recorded_events.append({"type": ev_type, "data": data})
        return (ev_type, data)

    # Apply edited outline if provided (rewrite outline.md + emit refreshed outline_preview)
    final_outline = original_outline
    if isinstance(edited_outline, dict) and edited_outline:
        final_outline = _normalize_outline_payload(
            edited_outline,
            fallback_artifact_type=resolved_atype,
            fallback_template_name=str(original_outline.get("template_name") or resolved_template_id or "默认模板"),
        )
        resolved_atype = final_outline["artifact_type"]
        _write_outline_markdown(workspace_dir, final_outline)
        yield record("outline_preview", final_outline)

    # Append crisp user confirmation message to loop_messages for LLM adherence
    confirm_msg_idx = len(llm_messages)
    confirm_parts = [
        "用户已审核并确认最终大纲，请严格按确认后的大纲生成源码并完成构建、QA 与渲染。"
    ]
    if final_outline:
        confirm_parts.append(
            "确认后的大纲 JSON：\n" + json.dumps(final_outline, ensure_ascii=False, indent=2)
        )
    if feedback and feedback.strip():
        confirm_parts.append(f"用户补充意见：{feedback.strip()}")
    llm_messages.append({"role": "user", "content": "\n\n".join(confirm_parts)})

    # Re-instantiate provider (with DemoRuleProvider checkpoint adapter if in demo mode)
    model_cfg = get_runtime_model_config(include_secret=False)
    vision_cfg = get_effective_vision_config()
    api_key = get_effective_api_key()
    base_provider = create_provider(model_cfg, api_key=api_key)
    provider: BaseLLMProvider = (
        _ResumedDemoProvider(
            base_provider,
            approved_outline=final_outline,
            original_outline=original_outline,
            skip_msg_idx=confirm_msg_idx,
        )
        if base_provider.provider_name == "demo"
        else base_provider
    )

    pinned_workspace_card = build_pinned_workspace_card(workspace_dir)
    uploaded_files = store.list_files(session_id)
    registry = ToolRegistry()
    tool_schemas = _tool_parameter_schemas(registry)
    openai_tools = registry.get_openai_tools(
        artifact_type=resolved_atype if resolved_atype in {"pptx", "docx", "xlsx"} else None,
        has_existing_artifact=bool(pinned_workspace_card),
        has_uploaded_files=bool(uploaded_files),
    )
    side_queue: asyncio.Queue[tuple[str, dict[str, Any]]] = asyncio.Queue()
    tool_ctx = ToolContext(
        session_id=session_id,
        workspace_name=workspace_name,
        workspace_dir=workspace_dir,
        store=store,
        event_queue=side_queue,
        artifact_type=resolved_atype,
        template_id=resolved_template_id,
    )

    final_answer_parts: list[str] = []
    temperature = float(model_cfg.get("temperature", 0.3))
    visual_repair_count = 0
    active_exec_task: asyncio.Task[Any] | None = None

    try:
        for iteration in range(MAX_TOOL_ITERATIONS):
            if iteration > 0:
                llm_messages, pruned_tokens = prune_tool_observations(
                    llm_messages,
                    keep_recent_tool_msgs=2,
                )
                turn_tokens_saved_pruning += pruned_tokens

            iter_content_parts: list[str] = []
            iter_tool_calls: list[dict[str, Any]] = []

            async for chunk in provider.stream_chat(
                llm_messages,
                tools=openai_tools,
                model=provider.default_model,
                temperature=temperature,
            ):
                if chunk.type == "thinking" and chunk.delta:
                    yield record("thinking", {"delta": chunk.delta})
                elif chunk.type == "content" and chunk.delta:
                    iter_content_parts.append(chunk.delta)
                    yield ("token", {"delta": chunk.delta})
                elif chunk.type == "tool_calls" and chunk.tool_calls:
                    iter_tool_calls = chunk.tool_calls
                elif chunk.type == "done" and chunk.usage:
                    _accumulate_usage(chunk.usage)

            iter_content = "".join(iter_content_parts)
            if not iter_tool_calls:
                final_answer_parts.append(iter_content)
                break

            llm_messages.append(
                {
                    "role": "assistant",
                    "content": iter_content or "",
                    "tool_calls": iter_tool_calls,
                }
            )
            if iter_content.strip():
                final_answer_parts.append(iter_content)

            for tc in iter_tool_calls:
                tc_id = str(tc.get("id") or f"call_{uuid.uuid4().hex[:10]}")
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "")
                fn_args, guard_violations = _guard_tool_call(tool_schemas, fn_name, fn.get("arguments"))
                if isinstance(tc.get("function"), dict):
                    # Keep assistant history valid JSON even when arguments were repaired/rejected
                    tc["function"]["arguments"] = json.dumps(fn_args, ensure_ascii=False)

                yield record(
                    "tool_start",
                    {
                        "tool_call_id": tc_id,
                        "name": fn_name,
                        "label": TOOL_LABELS.get(fn_name, fn_name),
                        "arguments": fn_args,
                    },
                )

                t_tool = time.perf_counter()
                exec_task = asyncio.create_task(
                    _rejected_tool_result(fn_name, guard_violations)
                    if guard_violations
                    else registry.execute(fn_name, fn_args, tool_ctx)
                )
                active_exec_task = exec_task

                while not exec_task.done():
                    try:
                        ev_type, ev_data = await asyncio.wait_for(side_queue.get(), timeout=0.08)
                        yield record(ev_type, ev_data)
                    except asyncio.TimeoutError:
                        continue

                ok, summary, output = await exec_task
                while not side_queue.empty():
                    ev_type, ev_data = side_queue.get_nowait()
                    yield record(ev_type, ev_data)

                duration_ms = int((time.perf_counter() - t_tool) * 1000)
                yield record(
                    "tool_result",
                    {
                        "tool_call_id": tc_id,
                        "name": fn_name,
                        "ok": ok,
                        "summary": summary,
                        "duration_ms": duration_ms,
                        "output": _sanitize_tool_output_for_trace(output),
                    },
                )

                new_plan = _advance_plan(plan_steps, fn_name, ok)
                if new_plan != plan_steps:
                    plan_steps = new_plan
                    yield record("plan", {"steps": plan_steps})

                output_for_llm: dict[str, Any] = output
                if (
                    fn_name == "build_and_render_artifact"
                    and ok
                    and visual_critic_active
                    and (output.get("preview_urls") or (tool_ctx.last_artifact or {}).get("preview_urls"))
                ):
                    preview_urls = output.get("preview_urls") or (tool_ctx.last_artifact or {}).get("preview_urls") or []
                    built_atype = str(output.get("artifact_type") or tool_ctx.artifact_type or "pptx")
                    built_title = str(
                        final_outline.get("title")
                        or session_title
                        or output.get("filename")
                        or workspace_name
                    )
                    visual_review = await review_rendered_pages(
                        workspace_dir,
                        preview_urls,
                        artifact_type=built_atype,
                        title=built_title,
                        vision_cfg=vision_cfg,
                    )
                    yield record("visual_review", visual_review)

                    if isinstance(tool_ctx.last_artifact, dict):
                        tool_ctx.last_artifact["visual_review"] = visual_review

                    output_for_llm = dict(output)
                    output_for_llm["visual_review"] = visual_review

                    has_real_vlm_high = visual_review.get("mode") == "vlm" and any(
                        isinstance(it, dict) and it.get("severity") == "high"
                        for it in (visual_review.get("issues") or [])
                    )
                    if (
                        visual_review.get("verdict") == "revise"
                        and visual_repair_count == 0
                        and (provider.provider_name != "demo" or has_real_vlm_high)
                    ):
                        vr_feedback = format_visual_feedback_for_agent(visual_review, built_atype)
                        if vr_feedback:
                            visual_repair_count += 1
                            output_for_llm["visual_review_feedback"] = vr_feedback

                llm_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": _summarize_tool_result_for_llm(fn_name, output_for_llm),
                    }
                )
        else:
            if not final_answer_parts:
                fallback_msg = "已完成所有工具执行步骤。你可以在上方卡片预览或下载最新交付物，并在右侧工作台查看源码与质检详情。"
                final_answer_parts.append(fallback_msg)
                yield ("token", {"delta": fallback_msg})

        final_plan = [
            {**s, "status": "done" if s["status"] in ("pending", "in_progress") else s["status"]}
            for s in plan_steps
        ]
        if final_plan != plan_steps:
            plan_steps = final_plan
            yield record("plan", {"steps": plan_steps})

        final_text = "\n\n".join(p.strip() for p in final_answer_parts if p and p.strip()).strip()
        if not final_text:
            final_text = "已完成处理，请查看上方预览卡片或右侧工作台。"
            yield ("token", {"delta": final_text})

        persisted_events = []
        if thinking_chunks:
            persisted_events.append({"type": "thinking", "data": {"delta": "".join(thinking_chunks)}})
        persisted_events.extend(recorded_events)

        total_ms = prior_elapsed_ms + int((time.perf_counter() - t_resume) * 1000)
        persisted_events.append({"type": "run_complete", "data": {"run_id": run_id, "duration_ms": total_ms}})

        saved_msg = store.append_message(
            session_id,
            "assistant",
            final_text,
            events=persisted_events,
            artifact=tool_ctx.last_artifact,
        )
        if (
            turn_prompt_tokens
            or turn_completion_tokens
            or turn_cache_hit_tokens
            or turn_tokens_saved_pruning
        ):
            store.record_token_usage(
                session_id,
                prompt_tokens=turn_prompt_tokens,
                completion_tokens=turn_completion_tokens,
                cache_hit_tokens=turn_cache_hit_tokens,
                cache_miss_tokens=turn_cache_miss_tokens,
                tokens_saved_by_pruning=turn_tokens_saved_pruning,
            )

        updated_stats = store.get_context_stats(session_id, max_context_tokens=max_context_tokens)
        yield (
            "run_complete",
            {
                "run_id": run_id,
                "message_id": saved_msg["id"],
                "session_title": session_title,
                "duration_ms": total_ms,
                "context_stats": updated_stats,
            },
        )
    except asyncio.CancelledError:
        if active_exec_task is not None and not active_exec_task.done():
            active_exec_task.cancel()
        try:
            store.append_message(
                session_id,
                "assistant",
                "（已中止本次生成）",
                events=recorded_events,
                artifact=tool_ctx.last_artifact,
            )
        except Exception:
            pass
        raise
    except Exception as exc:
        err_text = str(exc) or "Agent 恢复执行异常"
        yield ("error", {"message": err_text, "detail": repr(exc)})
        try:
            store.append_message(
                session_id,
                "assistant",
                f"恢复执行中断：{err_text}",
                events=recorded_events,
                artifact=tool_ctx.last_artifact,
            )
        except Exception:
            pass
