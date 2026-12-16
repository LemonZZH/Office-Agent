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

from backend.agent.tools import TOOL_LABELS, ToolContext, ToolRegistry
from backend.agent.visual_critic import format_visual_feedback_for_agent, review_rendered_pages
from backend.config import get_effective_api_key, get_effective_vision_config, get_runtime_model_config
from backend.llm.prompts import (
    build_layered_messages,
    build_reasoner_planning_prompt,
)
from backend.llm.provider import create_provider
from backend.memory.context_engine import (
    DEFAULT_MAX_CONTEXT_TOKENS,
    auto_compact_if_needed,
    build_pinned_workspace_card,
    extract_ambiguous_preferences,
    prune_tool_observations,
    trim_older_assistant_prose,
)
from backend.memory.store import StudioStore, get_store
from backend.templates.registry import list_templates as registry_list_templates


MAX_TOOL_ITERATIONS = 8
DEFAULT_SESSION_TITLES = {"", "新对话", "新建对话", "未命名对话", "New Chat"}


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


async def run_agent_turn(
    *,
    session_id: str,
    user_message: str,
    artifact_type: str | None = None,
    template_id: str | None = None,
    use_reasoner: bool = False,
    enable_visual_critic: bool | None = None,
    store: StudioStore | None = None,
    max_context_tokens: int = DEFAULT_MAX_CONTEXT_TOKENS,
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """Execute one full conversational Agent turn and yield `(event_type, data)` tuples."""
    store = store or get_store()
    session = store.get_session(session_id, include_details=True)
    if session is None:
        yield ("error", {"message": f"会话不存在：{session_id}"})
        return

    run_id = f"run-{uuid.uuid4().hex[:10]}"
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

    # 6. ReAct Tool-Calling Loop with Dynamic Tool Filtering & Intra-Turn Tool Observation Masking
    registry = ToolRegistry()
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
            for tc in iter_tool_calls:
                tc_id = str(tc.get("id") or f"call_{uuid.uuid4().hex[:10]}")
                fn = tc.get("function") or {}
                fn_name = str(fn.get("name") or "")
                fn_args = _parse_tool_arguments(fn.get("arguments"))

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
                exec_task = asyncio.create_task(registry.execute(fn_name, fn_args, tool_ctx))

                # Stream any live side-channel events (e.g. artifact_progress / outline_preview) while tool runs
                while not exec_task.done():
                    try:
                        ev_type, ev_data = await asyncio.wait_for(side_queue.get(), timeout=0.08)
                        yield record(ev_type, ev_data)
                    except asyncio.TimeoutError:
                        continue

                ok, summary, output = await exec_task
                # Drain any remaining side-channel events queued right before completion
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
