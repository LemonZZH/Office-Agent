"""FastAPI REST & SSE API routes for Office-Agent Chatroom Studio."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
import re
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.agent.engine import run_agent_turn
from backend.agent.tools import (
    _detect_workspace_artifact_type,
    _list_editable_source_files,
    build_artifact_payload,
)
from backend.config import (
    SCRIPTS_DIR,
    WORKSPACES_ROOT,
    check_environment,
    get_effective_api_key,
    get_runtime_model_config,
    save_runtime_model_config,
)
from backend.ingestion.file_reader import ingest_uploaded_bytes
from backend.ingestion.rag_index import get_rag_stats, search_workspace_docs
from backend.llm.provider import create_provider
from backend.memory.store import get_store
from backend.templates.registry import (
    create_custom_template,
    delete_custom_template,
    list_templates as registry_list_templates,
    save_template_from_workspace,
)


router = APIRouter(prefix="/api", tags=["studio"])

MAX_UPLOAD_BYTES = 30 * 1024 * 1024  # 30 MB
_WORKSPACE_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")
_DOCTOR_CACHE: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------------------------


class ModelSettingsPatch(BaseModel):
    mode: str | None = None
    provider: str | None = None
    base_url: str | None = None
    model: str | None = None
    reasoner_model: str | None = None
    api_key: str | None = None
    temperature: float | None = None
    clear_api_key: bool | None = None
    vision_enabled: bool | None = None
    vision_base_url: str | None = None
    vision_api_key: str | None = None
    vision_model: str | None = None
    clear_vision_api_key: bool | None = None


class CreateSessionRequest(BaseModel):
    title: str = "新建对话"
    artifact_type: str = "auto"
    template_id: str | None = None


class UpdateSessionRequest(BaseModel):
    title: str | None = None
    artifact_type: str | None = None
    template_id: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    artifact_type: str | None = None
    template_id: str | None = None
    use_reasoner: bool = False
    enable_visual_critic: bool | None = None


class CreateTemplateRequest(BaseModel):
    id: str | None = None
    artifact_type: str = "pptx"
    name: str
    subtitle: str | None = None
    description: str | None = None
    scenario: str | None = None
    tags: list[str] | None = None
    palette: dict[str, Any] | None = None
    theme: dict[str, Any] | None = None
    layout_highlights: list[str] | None = None
    blueprint: list[dict[str, Any]] | None = None


class SaveTemplateFromSessionRequest(BaseModel):
    session_id: str
    name: str
    description: str = ""
    scenario: str | None = None
    tags: list[str] | None = None


class AddMemoryPreferenceRequest(BaseModel):
    key: str
    value: Any
    polarity: str = "prefer"
    artifact_type: str | None = None
    scenario: str | None = None
    template_id: str | None = None
    source: str = "explicit"
    note: str | None = None
    evidence: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_provider_alias(raw: str | None) -> str | None:
    if raw is None:
        return None
    low = raw.strip().lower()
    if low in ("openai_compatible", "openai_compat"):
        return "openai"
    return low


def _safe_workspace_dir(workspace_name: str) -> Path:
    """Resolve `<WORKSPACES_ROOT>/<workspace_name>` with strict traversal protection."""
    name = (workspace_name or "").strip()
    if not _WORKSPACE_NAME_RE.match(name) or ".." in name:
        raise HTTPException(status_code=400, detail="Invalid workspace name")
    root = WORKSPACES_ROOT.resolve()
    target = (root / name).resolve()
    if target.parent != root or not target.is_dir():
        raise HTTPException(status_code=404, detail=f"Workspace not found: {name}")
    return target


def _safe_child_path(base_dir: Path, relative_path: str) -> Path:
    """Resolve a relative path strictly inside `base_dir`, blocking symlinks and `..`."""
    rel = (relative_path or "").strip().lstrip("/")
    if not rel or "\x00" in rel:
        raise HTTPException(status_code=400, detail="Invalid file path")
    root = base_dir.resolve()
    candidate = (root / rel).resolve()
    if root not in candidate.parents:
        raise HTTPException(status_code=403, detail="Path traversal blocked")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {rel}")
    return candidate


def _guess_language(path: Path) -> str:
    ext = path.suffix.lower()
    return {
        ".js": "javascript",
        ".json": "json",
        ".md": "markdown",
        ".py": "python",
        ".csv": "csv",
        ".txt": "text",
        ".html": "html",
        ".css": "css",
    }.get(ext, "text")


def _get_doctor_status() -> dict[str, Any]:
    """Return cached environment readiness status enriched with CJK font check."""
    global _DOCTOR_CACHE
    if _DOCTOR_CACHE is not None:
        return _DOCTOR_CACHE
    env_info = check_environment()
    checks = dict(env_info.get("checks") or {})
    missing = list(env_info.get("missing") or [])

    # Check CJK font availability via office_agent.py helper (best-effort)
    try:
        import importlib.util

        spec = importlib.util.spec_from_file_location("office_agent_doctor", SCRIPTS_DIR / "office_agent.py")
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            font_path = mod.cjk_font()
            checks["cjk_font"] = {"ok": bool(font_path), "detail": font_path or "未检测到 CJK 字体"}
            if not font_path and "cjk_font" not in missing:
                missing.append("cjk_font")
    except Exception:
        pass

    _DOCTOR_CACHE = {
        "build_ready": bool(env_info.get("build_ready")),
        "render_ready": bool(env_info.get("render_ready")),
        "pdf_ingest_ready": bool(env_info.get("pdf_ingest_ready")),
        "missing": missing,
        "checks": checks,
    }
    return _DOCTOR_CACHE


def _enrich_context_stats(stats: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(stats, dict):
        return stats
    out = dict(stats)
    out.setdefault("max_tokens", out.get("max_context_tokens", 16000))
    out.setdefault("char_count", out.get("active_chars", 0))
    out.setdefault("compacted_summary", out.get("summary_preview") or None)
    out.setdefault("watermark_zone", "green")
    out.setdefault("auto_compact_threshold", 0.82)
    out.setdefault("soft_trim_threshold", 0.65)
    out.setdefault("anchor", None)
    out.setdefault("pinned_workspace_card", None)
    out.setdefault("compaction_history", [])
    out.setdefault("ambiguous_preferences", [])
    return out


def _enrich_session_detail(session: dict[str, Any]) -> dict[str, Any]:
    out = dict(session)
    out["context_stats"] = _enrich_context_stats(out.get("context_stats"))
    out["compacted_summary"] = (out.get("context_stats") or {}).get("compacted_summary")
    ws_path = Path(out.get("workspace_path") or (WORKSPACES_ROOT / out["workspace_name"]))
    last_artifact = None
    for msg in reversed(out.get("messages") or []):
        if msg.get("artifact"):
            last_artifact = msg["artifact"]
            break
    if last_artifact is None and ws_path.is_dir():
        last_artifact = build_artifact_payload(ws_path, out["workspace_name"])
    out["last_artifact"] = last_artifact
    return out


def _enrich_memory_overview(overview: dict[str, Any]) -> dict[str, Any]:
    """Normalize memory_manager output to match MemoryDrawer.tsx fields cleanly."""
    events_by_id = {
        evt.get("id"): evt
        for evt in (overview.get("active_events") or [])
        if isinstance(evt, dict) and evt.get("id")
    }

    normalized_prefs: list[dict[str, Any]] = []
    for pref in overview.get("preferences") or []:
        if not isinstance(pref, dict):
            continue
        event_ids = pref.get("event_ids") or []
        latest_id = event_ids[-1] if event_ids else pref.get("event_id") or ""
        raw_evt = events_by_id.get(latest_id) or {}
        scope_dict = raw_evt.get("scope") if isinstance(raw_evt.get("scope"), dict) else {}
        scope_parts = [str(v) for v in (scope_dict.get("artifact_type"), scope_dict.get("scenario")) if v]
        normalized_prefs.append(
            {
                **pref,
                "event_id": latest_id,
                "polarity": pref.get("decision") or raw_evt.get("polarity") or "prefer",
                "source": raw_evt.get("source") or "memory",
                "confidence": raw_evt.get("confidence"),
                "artifact_type": scope_dict.get("artifact_type"),
                "scenario": scope_dict.get("scenario"),
                "scope": " / ".join(scope_parts) if scope_parts else "全局",
                "note": raw_evt.get("evidence") or "",
                "created_at": raw_evt.get("created_at"),
            }
        )

    normalized_deliveries: list[dict[str, Any]] = []
    for evt in overview.get("deliveries") or []:
        if not isinstance(evt, dict):
            continue
        val = evt.get("value") if isinstance(evt.get("value"), dict) else {}
        path_str = str(val.get("path") or evt.get("artifact") or "")
        normalized_deliveries.append(
            {
                "id": evt.get("id"),
                "event_id": evt.get("id"),
                "title": val.get("name") or Path(path_str).name or "交付产物",
                "filename": Path(path_str).name if path_str else "",
                "artifact_type": val.get("artifact_type") or (evt.get("scope") or {}).get("artifact_type") or "pptx",
                "workspace_name": Path(path_str).parent.name if path_str else "",
                "template_id": val.get("template_id") or evt.get("template_id"),
                "scenario": val.get("scenario") or "",
                "summary": val.get("summary") or "",
                "created_at": evt.get("created_at") or val.get("date"),
                "qa_status": "passed",
            }
        )

    return {
        **overview,
        "preferences": normalized_prefs,
        "deliveries": normalized_deliveries,
    }


# ---------------------------------------------------------------------------
# Health & Model Settings
# ---------------------------------------------------------------------------


@router.get("/health")
async def health():
    cfg = get_runtime_model_config(include_secret=False)
    doctor = _get_doctor_status()
    return {
        "ok": True,
        "version": "1.0.0",
        "provider": {
            "mode": cfg["mode"],
            "provider": cfg["provider"],
            "model": cfg["model"],
            "reasoner_model": cfg["reasoner_model"],
            "base_url": cfg["base_url"],
            "has_api_key": cfg["has_api_key"],
            "api_key_masked": cfg["api_key_masked"],
            "vision_enabled": cfg.get("vision_enabled", False),
            "vision_base_url": cfg.get("vision_base_url", ""),
            "vision_model": cfg.get("vision_model", ""),
            "has_vision_api_key": cfg.get("has_vision_api_key", False),
            "vision_api_key_masked": cfg.get("vision_api_key_masked", ""),
            "has_vlm": cfg.get("has_vlm", False),
        },
        "doctor": doctor,
    }


@router.get("/settings/model")
async def get_model_settings():
    return get_runtime_model_config(include_secret=False)


@router.put("/settings/model")
async def update_model_settings(body: ModelSettingsPatch):
    patch = body.model_dump(exclude_none=True)
    if "mode" in patch and "provider" not in patch:
        patch["provider"] = _normalize_provider_alias(patch.pop("mode"))
    elif "provider" in patch:
        patch["provider"] = _normalize_provider_alias(patch["provider"])
        patch.pop("mode", None)
    try:
        return save_runtime_model_config(patch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/settings/model/test")
async def test_model_settings(body: ModelSettingsPatch | None = None):
    cfg = get_runtime_model_config(include_secret=False)
    api_key = get_effective_api_key()

    if body is not None:
        raw = body.model_dump(exclude_none=True)
        chosen_mode = _normalize_provider_alias(raw.get("provider") or raw.get("mode"))
        if chosen_mode:
            cfg["provider"] = chosen_mode
            cfg["mode"] = chosen_mode
        if raw.get("base_url"):
            cfg["base_url"] = raw["base_url"]
        if raw.get("model"):
            cfg["model"] = raw["model"]
        if raw.get("reasoner_model"):
            cfg["reasoner_model"] = raw["reasoner_model"]
        candidate_key = raw.get("api_key")
        if candidate_key is not None and "•" not in candidate_key:
            api_key = candidate_key.strip()

    provider = create_provider(cfg, api_key=api_key)
    return await provider.test_connection(model=cfg.get("model"))


# ---------------------------------------------------------------------------
# Sessions & Chat SSE
# ---------------------------------------------------------------------------


@router.get("/sessions")
async def list_sessions():
    store = get_store()
    sessions = store.list_sessions(limit=80)
    return {"sessions": sessions}


@router.post("/sessions")
async def create_session(body: CreateSessionRequest | None = None):
    store = get_store()
    req = body or CreateSessionRequest()
    created = store.create_session(
        title=req.title,
        artifact_type=req.artifact_type,
        template_id=req.template_id,
    )
    detail = store.get_session(created["id"], include_details=True) or created
    return _enrich_session_detail(detail)


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    store = get_store()
    session = store.get_session(session_id, include_details=True)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return _enrich_session_detail(session)


@router.patch("/sessions/{session_id}")
async def patch_session(session_id: str, body: UpdateSessionRequest):
    store = get_store()
    updated = store.update_session(
        session_id,
        **body.model_dump(exclude_none=True),
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return updated


@router.delete("/sessions/{session_id}")
async def remove_session(session_id: str):
    store = get_store()
    deleted = store.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"ok": True, "deleted": session_id}


@router.post("/sessions/{session_id}/compact")
async def compact_session_endpoint(session_id: str):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    result = store.compact_session(session_id, trigger="manual")
    return {
        "ok": True,
        "trigger": result.get("trigger", "manual"),
        "zone": result.get("zone", "green"),
        "summary": result.get("summary_text", ""),
        "anchor": result.get("anchor"),
        "compacted_count": result.get("compacted_count", 0),
        "kept_count": result.get("kept_count", 0),
        "tokens_before": result.get("tokens_before", 0),
        "tokens_after": result.get("tokens_after", 0),
        "tokens_saved": result.get("tokens_saved", 0),
        "context_stats": _enrich_context_stats(result.get("context_stats")),
    }


@router.get("/sessions/{session_id}/compaction-logs")
async def get_compaction_logs_endpoint(session_id: str, limit: int = Query(default=20, ge=1, le=100)):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": session_id,
        "logs": store.get_compaction_history(session_id, limit=limit),
        "anchor": store.get_anchor(session_id),
    }


@router.post("/sessions/{session_id}/chat")
async def chat_stream(session_id: str, body: ChatRequest):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    async def event_generator():
        async for event_type, payload in run_agent_turn(
            session_id=session_id,
            user_message=body.message,
            artifact_type=body.artifact_type,
            template_id=body.template_id,
            use_reasoner=body.use_reasoner,
            enable_visual_critic=body.enable_visual_critic,
            store=store,
        ):
            data_str = json.dumps(payload, ensure_ascii=False)
            yield f"event: {event_type}\ndata: {data_str}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# File Upload & Ingestion
# ---------------------------------------------------------------------------


@router.post("/sessions/{session_id}/files")
async def upload_session_file(session_id: str, file: UploadFile = File(...)):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 30MB 限制")
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="上传文件为空")

    workspace_dir = Path(session["workspace_path"]).resolve()
    try:
        ingested = ingest_uploaded_bytes(
            workspace_dir=workspace_dir,
            original_filename=file.filename or "uploaded.txt",
            content_bytes=raw_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"文件解析失败：{exc}") from exc

    saved = store.attach_file(session_id, ingested)
    # Include preview_text & metadata for immediate UI chip display
    return {
        **saved,
        "preview_text": ingested.get("preview_text", "")[:1200],
        "metadata": ingested.get("metadata"),
        "rag_chunks": ingested.get("rag_chunks", 0),
    }


@router.get("/sessions/{session_id}/files/search")
async def search_session_files(
    session_id: str,
    q: str = Query(..., min_length=1),
    top_k: int = Query(default=5, ge=1, le=20),
    filename: str | None = Query(default=None),
):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    workspace_dir = Path(session["workspace_path"]).resolve()
    result = search_workspace_docs(
        workspace_dir,
        q,
        top_k=top_k,
        filename=filename,
    )
    return {
        "ok": True,
        "session_id": session_id,
        **result,
        "rag_stats": get_rag_stats(workspace_dir),
    }


# ---------------------------------------------------------------------------
# Workspace Inspection & Safe Artifact Downloads / Render Previews
# ---------------------------------------------------------------------------


@router.get("/sessions/{session_id}/workspace")
async def get_session_workspace(session_id: str):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    ws_name = session["workspace_name"]
    ws_dir = Path(session["workspace_path"]).resolve()
    ws_dir.mkdir(parents=True, exist_ok=True)

    atype = _detect_workspace_artifact_type(ws_dir, fallback=session.get("artifact_type") or "pptx")
    source_names = _list_editable_source_files(ws_dir)
    file_nodes: list[dict[str, Any]] = []
    for rel in source_names:
        p = ws_dir / rel
        if p.is_file():
            file_nodes.append(
                {
                    "path": rel,
                    "name": p.name,
                    "size_bytes": p.stat().st_size,
                    "ext": p.suffix.lstrip("."),
                    "kind": "source",
                }
            )

    artifact = build_artifact_payload(ws_dir, ws_name, artifact_type=atype)
    validation = artifact.get("validation") if artifact else None
    decision_record = None
    dr_path = ws_dir / "decision-record.json"
    if dr_path.is_file():
        try:
            decision_record = json.loads(dr_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            decision_record = None

    return {
        "workspace_name": ws_name,
        "artifact_type": atype,
        "files": file_nodes,
        "artifact": artifact,
        "validation": validation,
        "decision_record": decision_record,
    }


@router.get("/sessions/{session_id}/workspace/file")
async def get_workspace_file(session_id: str, path: str = Query(..., min_length=1)):
    store = get_store()
    session = store.get_session(session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    ws_dir = Path(session["workspace_path"]).resolve()
    target = _safe_child_path(ws_dir, path)
    if target.stat().st_size > 1024 * 1024:
        raise HTTPException(status_code=413, detail="文件过大，暂不支持在线文本预览")
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="该文件为二进制格式，请直接下载查看")

    return {
        "path": path,
        "content": content,
        "language": _guess_language(target),
    }


@router.get("/workspaces/{workspace_name}/download/{filename}")
async def download_workspace_artifact(workspace_name: str, filename: str):
    ws_dir = _safe_workspace_dir(workspace_name)
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    target = _safe_child_path(ws_dir, filename)
    media_type, _ = mimetypes.guess_type(target.name)
    return FileResponse(
        path=target,
        filename=target.name,
        media_type=media_type or "application/octet-stream",
    )


@router.get("/workspaces/{workspace_name}/render/{subpath:path}")
async def serve_workspace_render(workspace_name: str, subpath: str):
    ws_dir = _safe_workspace_dir(workspace_name)
    render_root = (ws_dir / "render").resolve()
    if not render_root.is_dir():
        raise HTTPException(status_code=404, detail="Render directory not found")
    target = _safe_child_path(render_root, subpath)
    media_type, _ = mimetypes.guess_type(target.name)
    return FileResponse(
        path=target,
        media_type=media_type or "image/png",
        headers={"Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------------------
# Templates Catalog & Custom Templates
# ---------------------------------------------------------------------------


@router.get("/templates")
async def list_templates_endpoint(artifact_type: str | None = Query(default=None)):
    items = registry_list_templates(artifact_type=artifact_type)
    enriched = [{**t, "is_custom": not bool(t.get("builtin", True))} for t in items]
    return {"templates": enriched}


@router.post("/templates")
async def create_template_endpoint(body: CreateTemplateRequest):
    try:
        saved = create_custom_template(body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "template": {**saved, "is_custom": True}}


@router.post("/templates/save-from-session")
async def save_template_from_session_endpoint(body: SaveTemplateFromSessionRequest):
    store = get_store()
    session = store.get_session(body.session_id, include_details=False)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    ws_dir = Path(session["workspace_path"]).resolve()
    try:
        saved = save_template_from_workspace(
            workspace_dir=ws_dir,
            name=body.name,
            description=body.description,
            tags=body.tags,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "template": {**saved, "is_custom": True}}


@router.delete("/templates/{template_id}")
async def delete_template_endpoint(template_id: str):
    try:
        deleted = delete_custom_template(template_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Custom template not found")
    return {"ok": True, "deleted": template_id}


# ---------------------------------------------------------------------------
# Long-Term Memory Endpoints
# ---------------------------------------------------------------------------


@router.get("/memory")
async def get_memory_endpoint(
    artifact_type: str | None = Query(default=None),
    scenario: str | None = Query(default=None),
):
    store = get_store()
    overview = store.get_memory_overview(artifact_type=artifact_type, scenario=scenario)
    return _enrich_memory_overview(overview)


@router.post("/memory/preference")
async def add_memory_preference_endpoint(body: AddMemoryPreferenceRequest):
    store = get_store()
    try:
        res = store.record_preference(
            key=body.key,
            value=body.value,
            polarity=body.polarity,
            source=body.source or "explicit",
            artifact_type=body.artifact_type,
            scenario=body.scenario,
            template_id=body.template_id,
            evidence=body.evidence or body.note,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "event": res["event"],
        "overview": _enrich_memory_overview(res["overview"]),
    }


@router.post("/memory/retract/{event_id}")
async def retract_memory_event_endpoint(event_id: str):
    store = get_store()
    try:
        res = store.retract_event(event_id)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "ok": True,
        "event": res["event"],
        "overview": _enrich_memory_overview(res["overview"]),
    }
