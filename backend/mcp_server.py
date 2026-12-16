"""Standard Model Context Protocol (MCP) JSON-RPC 2.0 stdio server for Office-Agent.

Exposes Office-Agent's document creation, surgical patching, re-theming, QA
build/validation, local Hybrid BM25 RAG document search, template catalog, and
long-term preference memory as standard MCP tools and resources.

Usage:
    python3 -m backend.mcp_server [--workspace <dir>] [--workspace-root <dir>]
    python3 -m backend.mcp_server --list-tools

Protocol compliance:
  - MCP JSON-RPC 2.0 over stdio (newline-delimited JSON lines by default, with
    transparent fallback support for ``Content-Length`` framed requests).
  - Strictly keeps all logs and diagnostics on ``sys.stderr`` so ``sys.stdout``
    carries 100% valid JSON-RPC frames.
  - Also exposes ``OfficeAgentMCPServer`` with ``async handle_message(msg)``
    for clean in-process unit testing without subprocess overhead.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any

from backend.config import (
    DB_PATH,
    MEMORY_ROOT,
    SCRIPTS_DIR,
    SKILL_ROOT,
    WORKSPACES_ROOT,
    get_node_path,
)
from backend.ingestion.file_reader import ingest_file
from backend.ingestion.rag_index import get_rag_stats, search_workspace_docs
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
    list_templates as registry_list_templates,
    save_template_from_workspace,
)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO: dict[str, str] = {
    "name": "office-agent-mcp",
    "version": "0.3.0",
}

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603
MCP_RESOURCE_NOT_FOUND = -32002

logger = logging.getLogger("office_agent.mcp")


def _configure_stderr_logging() -> None:
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("[office-agent-mcp] %(levelname)s: %(message)s"))
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _sanitize_workspace_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", (name or "").strip()).strip(".-")
    if not cleaned or cleaned in {".", ".."}:
        return "mcp-default"
    return cleaned[:96]


def _detect_artifact_type(workspace_dir: Path, fallback: str = "pptx") -> str:
    manifest = workspace_dir / "artifact.json"
    if manifest.is_file():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            atype = str(data.get("artifact_type") or "").strip().lower()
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


def _json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _tool_result(payload: dict[str, Any], *, is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [
            {
                "type": "text",
                "text": _json_dumps(payload),
            }
        ],
        "isError": bool(is_error),
    }


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": err,
    }


# ---------------------------------------------------------------------------
# MCP Tool & Resource Definitions (15 tools + 3 resources)
# ---------------------------------------------------------------------------


def _build_tool_schemas() -> list[dict[str, Any]]:
    workspace_prop = {
        "type": "string",
        "description": "Optional workspace folder name under workspace_root (defaults to server --workspace or 'mcp-default').",
    }
    return [
        {
            "name": "office_list_templates",
            "description": "List built-in high-aesthetic Office-Agent templates and user-saved custom templates.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                    "include_custom": {"type": "boolean", "default": True},
                },
            },
        },
        {
            "name": "office_read_memory",
            "description": "Read user long-term preference memory, active events, and recent deliveries.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                    "scenario": {"type": "string"},
                    "template_id": {"type": "string"},
                },
            },
        },
        {
            "name": "office_record_preference",
            "description": "Record a durable user preference into Office-Agent long-term memory.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "description": "Preference key (e.g. 'theme', 'tone', 'motion_style')."},
                    "value": {"description": "Preference value (string, number, boolean, or object)."},
                    "polarity": {"type": "string", "enum": ["prefer", "avoid"], "default": "prefer"},
                    "source": {"type": "string", "default": "explicit"},
                    "confidence": {"type": "number"},
                    "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                    "scenario": {"type": "string"},
                    "template_id": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
        {
            "name": "office_ingest_file",
            "description": "Ingest a local file (PDF/DOCX/XLSX/PPTX/MD/TXT/CSV/JSON/image) into a workspace and auto-index it for Hybrid BM25 RAG search.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to the source file on disk."},
                    "workspace_name": workspace_prop,
                },
                "required": ["file_path"],
            },
        },
        {
            "name": "office_search_docs",
            "description": "Search indexed workspace documents with Hybrid BM25 (CJK + English) and return ranked evidence chunks with provenance citations.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Chinese and/or English search query."},
                    "workspace_name": workspace_prop,
                    "top_k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                    "filename": {"type": "string", "description": "Optional filename filter."},
                },
                "required": ["query"],
            },
        },
        {
            "name": "office_create_pptx",
            "description": "Compose an editable PPTX presentation workspace (theme.js, build.js, anim.json, deck-spec.json) and optionally build & validate it.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "title": {"type": "string"},
                    "subtitle": {"type": "string"},
                    "template_id": {"type": "string"},
                    "scenario": {"type": "string"},
                    "motion_style": {"type": "string", "enum": ["narrative", "subtle", "static"]},
                    "slides": {"type": "array", "items": {"type": "object"}},
                    "sources": {"type": "array", "items": {"type": "object"}},
                    "build": {"type": "boolean", "default": False},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["title", "slides"],
            },
        },
        {
            "name": "office_patch_pptx_slide",
            "description": "Surgically patch a single 1-indexed slide in an existing PPTX workspace while preserving all other slides and theme, then optionally rebuild.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "slide_number": {"type": "integer", "minimum": 1},
                    "patch": {"type": "object"},
                    "build": {"type": "boolean", "default": True},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["slide_number", "patch"],
            },
        },
        {
            "name": "office_create_docx",
            "description": "Compose a themed Word DOCX workspace (document.json, artifact.json) with headings, tables, callouts, charts, and diagrams, and optionally build & validate it.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "title": {"type": "string"},
                    "subtitle": {"type": "string"},
                    "template_id": {"type": "string"},
                    "toc": {"type": "boolean"},
                    "cover_meta": {},
                    "blocks": {"type": "array", "items": {"type": "object"}},
                    "sources": {"type": "array", "items": {"type": "object"}},
                    "revisions": {"type": "array", "items": {"type": "object"}},
                    "build": {"type": "boolean", "default": False},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["title", "blocks"],
            },
        },
        {
            "name": "office_patch_docx_section",
            "description": "Surgically patch an existing DOCX workspace (replace_section, append_block, insert_after, update_table, add_chart, add_diagram) and optionally rebuild.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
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
                    },
                    "target": {"type": "string"},
                    "section_index": {"type": "integer", "minimum": 1},
                    "table_index": {"type": "integer", "minimum": 0},
                    "new_title": {"type": "string"},
                    "block": {"type": "object"},
                    "blocks": {"type": "array", "items": {"type": "object"}},
                    "rows": {"type": "array"},
                    "chart": {"type": "object"},
                    "diagram": {"type": "object"},
                    "build": {"type": "boolean", "default": True},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["action"],
            },
        },
        {
            "name": "office_create_xlsx",
            "description": "Compose a multi-sheet Excel XLSX workspace (workbook.json, artifact.json) with formulas, number formats, conditional formatting, and charts, and optionally build & validate it.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "title": {"type": "string"},
                    "template_id": {"type": "string"},
                    "sheets": {"type": "array", "items": {"type": "object"}},
                    "sources": {"type": "array", "items": {"type": "object"}},
                    "build": {"type": "boolean", "default": False},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["title", "sheets"],
            },
        },
        {
            "name": "office_patch_xlsx_workbook",
            "description": "Surgically patch an existing XLSX workspace (add_sheet, update_sheet_rows, upsert_formulas, add_chart, update_cells, remove_sheet) and optionally rebuild.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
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
                    },
                    "sheet_name": {"type": "string"},
                    "sheet": {"type": "object"},
                    "rows": {"type": "array"},
                    "formulas": {"type": "array", "items": {"type": "object"}},
                    "cells": {},
                    "chart": {"type": "object"},
                    "totals_row": {},
                    "number_formats": {"type": "object"},
                    "conditional_formats": {"type": "array", "items": {"type": "object"}},
                    "build": {"type": "boolean", "default": True},
                    "render": {"type": "boolean", "default": False},
                },
                "required": ["action"],
            },
        },
        {
            "name": "office_retheme_workspace",
            "description": "Re-theme an existing PPTX/DOCX/XLSX workspace with another template or palette override while preserving content, and optionally rebuild.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "template_id": {"type": "string"},
                    "palette_override": {"type": "object"},
                    "build": {"type": "boolean", "default": True},
                    "render": {"type": "boolean", "default": False},
                },
            },
        },
        {
            "name": "office_inspect_workspace",
            "description": "Inspect the current PPTX/DOCX/XLSX structure inventory and local RAG index stats for a workspace.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                },
            },
        },
        {
            "name": "office_build_and_validate",
            "description": "Run build_deck.py / build_docx.py / build_xlsx.py for a workspace and return QA validation results (.validation.json).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "artifact_type": {"type": "string", "enum": ["pptx", "docx", "xlsx"]},
                    "render": {"type": "boolean", "default": False},
                },
            },
        },
        {
            "name": "office_save_template",
            "description": "Extract palette/theme and structural skeleton from a workspace and save it as a reusable custom template.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "workspace_name": workspace_prop,
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name"],
            },
        },
    ]


_RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "office-agent://templates",
        "name": "Office-Agent Templates",
        "description": "All built-in and custom PPTX, DOCX, and XLSX templates.",
        "mimeType": "application/json",
    },
    {
        "uri": "office-agent://memory/profile",
        "name": "User Preference Memory Profile",
        "description": "Long-term preference memory overview and profile.md.",
        "mimeType": "application/json",
    },
    {
        "uri": "office-agent://workspaces",
        "name": "Office-Agent Workspaces",
        "description": "List of existing studio workspaces under workspace_root.",
        "mimeType": "application/json",
    },
]


# ---------------------------------------------------------------------------
# In-Process & Stdio MCP Server
# ---------------------------------------------------------------------------


class OfficeAgentMCPServer:
    """Standard MCP JSON-RPC 2.0 server wrapping Office-Agent capabilities."""

    def __init__(
        self,
        *,
        workspace_root: str | Path | None = None,
        default_workspace: str | Path | None = None,
        memory_root: str | Path | None = None,
        db_path: str | Path | None = None,
    ) -> None:
        self.workspace_root: Path = (
            Path(workspace_root).resolve() if workspace_root is not None else WORKSPACES_ROOT.resolve()
        )
        self.default_workspace: Path | None = (
            Path(default_workspace).resolve() if default_workspace is not None else None
        )
        self.memory_root: Path = (
            Path(memory_root).resolve() if memory_root is not None else MEMORY_ROOT.resolve()
        )
        if db_path is not None:
            self.db_path: Path = Path(db_path).resolve()
        elif memory_root is not None:
            self.db_path = (self.memory_root / "studio.sqlite3").resolve()
        else:
            self.db_path = DB_PATH.resolve()

        self._store: StudioStore | None = None
        self._tools: list[dict[str, Any]] = _build_tool_schemas()

    @property
    def store(self) -> StudioStore:
        if self._store is None:
            self._store = StudioStore(
                db_path=self.db_path,
                workspaces_root=self.workspace_root,
                memory_root=self.memory_root,
            )
        return self._store

    def list_tools(self) -> list[dict[str, Any]]:
        return list(self._tools)

    def list_resources(self) -> list[dict[str, Any]]:
        return list(_RESOURCES)

    def _resolve_workspace(self, workspace_name: str | None = None) -> Path:
        if workspace_name and str(workspace_name).strip():
            safe = _sanitize_workspace_name(str(workspace_name))
            ws = (self.workspace_root / safe).resolve()
            if not ws.is_relative_to(self.workspace_root.resolve()):
                raise ValueError(f"Invalid workspace_name: {workspace_name!r}")
        elif self.default_workspace is not None:
            ws = self.default_workspace
        else:
            ws = (self.workspace_root / "mcp-default").resolve()
        ws.mkdir(parents=True, exist_ok=True)
        return ws

    async def _build_workspace(
        self,
        workspace_dir: Path,
        *,
        artifact_type: str | None = None,
        render: bool = False,
    ) -> dict[str, Any]:
        atype = (artifact_type or "").strip().lower()
        if atype not in {"pptx", "docx", "xlsx"}:
            atype = _detect_artifact_type(workspace_dir)

        script_map = {
            "pptx": SCRIPTS_DIR / "build_deck.py",
            "docx": SCRIPTS_DIR / "build_docx.py",
            "xlsx": SCRIPTS_DIR / "build_xlsx.py",
        }
        script = script_map[atype]
        cmd = [sys.executable, str(script), str(workspace_dir)]
        if render:
            cmd.append("--render")

        stale_render_dir = workspace_dir / "render" / workspace_dir.name
        if render and stale_render_dir.is_dir():
            shutil.rmtree(stale_render_dir, ignore_errors=True)

        env = dict(
            os.environ,
            OFFICE_AGENT_SKILL_ROOT=str(SKILL_ROOT),
            NODE_PATH=get_node_path(),
            OFFICE_AGENT_MEMORY_ROOT=str(self.memory_root),
            PYTHONIOENCODING="utf-8",
        )

        started = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(workspace_dir),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=180.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            return {
                "ok": False,
                "artifact_type": atype,
                "error": "Build subprocess timed out after 180s",
                "qa_status": "failed",
            }

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        stdout = stdout_b.decode("utf-8", errors="replace").strip()
        stderr = stderr_b.decode("utf-8", errors="replace").strip()

        ext = {"pptx": "pptx", "docx": "docx", "xlsx": "xlsx"}[atype]
        output_file = workspace_dir / f"{workspace_dir.name}.{ext}"
        if not output_file.is_file():
            candidates = sorted(
                workspace_dir.glob(f"*.{ext}"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            output_file = candidates[0] if candidates else output_file

        validation: dict[str, Any] | None = None
        val_file = output_file.with_suffix(".validation.json")
        if not val_file.is_file():
            val_candidates = sorted(
                workspace_dir.glob("*.validation.json"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if val_candidates:
                val_file = val_candidates[0]
        if val_file.is_file():
            try:
                validation = json.loads(val_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                validation = None

        issues = (validation or {}).get("issues") or []
        formula_errors = (validation or {}).get("formula_errors") or []
        qa_status = "passed"
        if proc.returncode != 0 or (isinstance(validation, dict) and (validation.get("structure") == "failed" or formula_errors)):
            qa_status = "failed"
        elif issues:
            qa_status = "warning"

        preview_files: list[str] = []
        render_root = workspace_dir / "render" / output_file.stem
        if render_root.is_dir():
            preview_files = [str(p) for p in sorted(render_root.rglob("*.png"))]

        ok = proc.returncode == 0 and qa_status != "failed" and output_file.is_file()
        result: dict[str, Any] = {
            "ok": ok,
            "artifact_type": atype,
            "workspace_dir": str(workspace_dir),
            "filename": output_file.name if output_file.is_file() else None,
            "output_path": str(output_file) if output_file.is_file() else None,
            "returncode": proc.returncode,
            "duration_ms": elapsed_ms,
            "qa_status": qa_status,
            "validation": validation,
            "issues": issues,
            "formula_errors": formula_errors,
            "preview_files": preview_files,
        }
        if not ok:
            result["error"] = (
                "; ".join(str(i) for i in issues)
                if issues
                else (stderr or stdout or f"Build failed with exit code {proc.returncode}")[-800:]
            )
            if stdout:
                result["stdout"] = stdout[-500:]
            if stderr:
                result["stderr"] = stderr[-700:]
        return result

    # ------------------------------------------------------------------
    # JSON-RPC 2.0 Dispatcher
    # ------------------------------------------------------------------

    async def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Handle a single decoded JSON-RPC 2.0 message and return a response dict or None."""
        if not isinstance(msg, dict):
            return _jsonrpc_error(None, JSONRPC_INVALID_REQUEST, "Request must be a JSON object")

        method = msg.get("method")
        has_id = "id" in msg
        req_id = msg.get("id")
        params = msg.get("params")
        if params is None:
            params = {}

        if not isinstance(method, str) or not method:
            if not has_id:
                return None
            return _jsonrpc_error(req_id, JSONRPC_INVALID_REQUEST, "Missing or invalid 'method'")

        # Notifications produce no response per JSON-RPC 2.0 / MCP spec
        if method == "notifications/initialized" or (method.startswith("notifications/") and not has_id):
            return None

        if not isinstance(params, dict):
            if not has_id:
                return None
            return _jsonrpc_error(req_id, JSONRPC_INVALID_PARAMS, "'params' must be an object")

        try:
            if method == "initialize":
                res = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {},
                        "resources": {},
                    },
                    "serverInfo": dict(SERVER_INFO),
                }
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": self.list_tools()}
            elif method == "tools/call":
                tool_name = params.get("name")
                arguments = params.get("arguments") or {}
                if not isinstance(tool_name, str) or not tool_name.strip():
                    return _jsonrpc_error(req_id, JSONRPC_INVALID_PARAMS, "tools/call requires string 'name'")
                if not isinstance(arguments, dict):
                    return _jsonrpc_error(req_id, JSONRPC_INVALID_PARAMS, "tools/call 'arguments' must be an object")
                res = await self._dispatch_tool(tool_name.strip(), arguments)
            elif method == "resources/list":
                res = {"resources": self.list_resources()}
            elif method == "resources/read":
                uri = params.get("uri")
                if not isinstance(uri, str) or not uri.strip():
                    return _jsonrpc_error(req_id, JSONRPC_INVALID_PARAMS, "resources/read requires string 'uri'")
                res = self._read_resource(uri.strip())
                if res is None:
                    return _jsonrpc_error(req_id, MCP_RESOURCE_NOT_FOUND, f"Resource not found: {uri}")
            else:
                if not has_id:
                    return None
                return _jsonrpc_error(req_id, JSONRPC_METHOD_NOT_FOUND, f"Method not found: {method}")
        except Exception as exc:
            logger.exception("Error handling MCP method %s", method)
            if not has_id:
                return None
            return _jsonrpc_error(req_id, JSONRPC_INTERNAL_ERROR, str(exc))

        if not has_id:
            return None
        return _jsonrpc_result(req_id, res)

    # ------------------------------------------------------------------
    # Resources
    # ------------------------------------------------------------------

    def _read_resource(self, uri: str) -> dict[str, Any] | None:
        if uri == "office-agent://templates":
            templates = registry_list_templates(include_custom=True)
            payload = {
                "count": len(templates),
                "templates": templates,
            }
        elif uri == "office-agent://memory/profile":
            payload = self.store.get_memory_overview()
        elif uri == "office-agent://workspaces":
            workspaces: list[dict[str, Any]] = []
            if self.workspace_root.is_dir():
                for entry in sorted(self.workspace_root.iterdir(), key=lambda p: p.name.lower()):
                    if not entry.is_dir() or entry.name.startswith("."):
                        continue
                    inv = inspect_workspace_artifact(entry)
                    rag = get_rag_stats(entry)
                    workspaces.append(
                        {
                            "name": entry.name,
                            "path": str(entry.resolve()),
                            "artifact_type": inv.get("artifact_type"),
                            "title": inv.get("title"),
                            "rag_file_count": rag.get("file_count", 0),
                            "rag_total_chunks": rag.get("total_chunks", 0),
                        }
                    )
            payload = {
                "workspace_root": str(self.workspace_root),
                "count": len(workspaces),
                "workspaces": workspaces,
            }
        else:
            return None

        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": _json_dumps(payload),
                }
            ]
        }

    # ------------------------------------------------------------------
    # Tool Execution Dispatch (15 tools)
    # ------------------------------------------------------------------

    async def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None:
            return _tool_result({"ok": False, "error": f"Unknown tool: {name}"}, is_error=True)
        try:
            payload = await handler(args)
            is_err = not bool(payload.get("ok", True))
            return _tool_result(payload, is_error=is_err)
        except Exception as exc:
            logger.exception("Tool %s failed", name)
            return _tool_result({"ok": False, "tool": name, "error": str(exc)}, is_error=True)

    async def _tool_office_list_templates(self, args: dict[str, Any]) -> dict[str, Any]:
        atype = args.get("artifact_type")
        include_custom = bool(args.get("include_custom", True))
        templates = registry_list_templates(artifact_type=atype, include_custom=include_custom)
        return {
            "ok": True,
            "count": len(templates),
            "templates": [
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
                for t in templates
            ],
        }

    async def _tool_office_read_memory(self, args: dict[str, Any]) -> dict[str, Any]:
        overview = self.store.get_memory_overview(
            artifact_type=args.get("artifact_type"),
            scenario=args.get("scenario"),
            template_id=args.get("template_id"),
        )
        return {"ok": True, **overview}

    async def _tool_office_record_preference(self, args: dict[str, Any]) -> dict[str, Any]:
        key = str(args.get("key") or "").strip()
        if not key:
            return {"ok": False, "error": "'key' is required"}
        if "value" not in args:
            return {"ok": False, "error": "'value' is required"}
        res = self.store.record_preference(
            key=key,
            value=args["value"],
            polarity=str(args.get("polarity") or "prefer"),
            source=str(args.get("source") or "explicit"),
            confidence=args.get("confidence"),
            artifact_type=args.get("artifact_type"),
            scenario=args.get("scenario"),
            template_id=args.get("template_id"),
            evidence=args.get("evidence"),
        )
        return {"ok": True, "event": res["event"], "stats": res["overview"].get("stats")}

    async def _tool_office_ingest_file(self, args: dict[str, Any]) -> dict[str, Any]:
        file_path = str(args.get("file_path") or "").strip()
        if not file_path:
            return {"ok": False, "error": "'file_path' is required"}
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        ingested = ingest_file(file_path, workspace_dir=ws_dir)
        return {
            "ok": True,
            "workspace_dir": str(ws_dir),
            "filename": ingested["filename"],
            "kind": ingested["kind"],
            "summary": ingested["summary"],
            "rag_chunks": ingested.get("rag_chunks", 0),
            "stored_path": ingested["stored_path"],
            "parsed_json_path": ingested["parsed_json_path"],
            "palette_hint": ingested.get("palette_hint"),
        }

    async def _tool_office_search_docs(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query") or "").strip()
        if not query:
            return {"ok": False, "error": "'query' is required"}
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        top_k = int(args.get("top_k", 5))
        filename = args.get("filename")
        res = search_workspace_docs(ws_dir, query, top_k=top_k, filename=filename)
        return {"ok": True, "workspace_dir": str(ws_dir), **res}

    async def _tool_office_create_pptx(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        spec = {
            k: v
            for k, v in args.items()
            if k not in {"workspace_name", "build", "render"} and v is not None
        }
        composed = compose_pptx_workspace(ws_dir, spec)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **composed}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", False)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="pptx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_patch_pptx_slide(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        slide_number = int(args.get("slide_number") or 0)
        patch = args.get("patch")
        if not isinstance(patch, dict) or not patch:
            return {"ok": False, "error": "'patch' must be a non-empty object"}
        patched = patch_pptx_slide(ws_dir, slide_number, patch)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **patched}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", True)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="pptx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_create_docx(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        spec = {
            k: v
            for k, v in args.items()
            if k not in {"workspace_name", "build", "render"} and v is not None
        }
        composed = compose_docx_workspace(ws_dir, spec)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **composed}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", False)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="docx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_patch_docx_section(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        patch = {
            k: v
            for k, v in args.items()
            if k not in {"workspace_name", "build", "render"} and v is not None
        }
        patched = patch_docx_section(ws_dir, patch)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **patched}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", True)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="docx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_create_xlsx(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        spec = {
            k: v
            for k, v in args.items()
            if k not in {"workspace_name", "build", "render"} and v is not None
        }
        composed = compose_xlsx_workspace(ws_dir, spec)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **composed}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", False)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="xlsx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_patch_xlsx_workbook(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        patch = {
            k: v
            for k, v in args.items()
            if k not in {"workspace_name", "build", "render"} and v is not None
        }
        patched = patch_xlsx_workbook(ws_dir, patch)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **patched}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", True)) or render
        if should_build:
            build_res = await self._build_workspace(ws_dir, artifact_type="xlsx", render=render)
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_retheme_workspace(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        target = args.get("template_id") or args.get("palette_override")
        if not target:
            return {"ok": False, "error": "Provide 'template_id' or 'palette_override'"}
        rethemed = retheme_workspace(ws_dir, target)
        out: dict[str, Any] = {"ok": True, "workspace_dir": str(ws_dir), **rethemed}
        render = bool(args.get("render", False))
        should_build = bool(args.get("build", True)) or render
        if should_build:
            build_res = await self._build_workspace(
                ws_dir,
                artifact_type=rethemed.get("artifact_type"),
                render=render,
            )
            out["build"] = build_res
            if not build_res.get("ok"):
                out["ok"] = False
                out["error"] = build_res.get("error")
        return out

    async def _tool_office_inspect_workspace(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        inventory = inspect_workspace_artifact(ws_dir)
        rag_stats = get_rag_stats(ws_dir)
        return {
            "ok": True,
            "workspace_dir": str(ws_dir),
            **inventory,
            "rag_stats": rag_stats,
        }

    async def _tool_office_build_and_validate(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        return await self._build_workspace(
            ws_dir,
            artifact_type=args.get("artifact_type"),
            render=bool(args.get("render", False)),
        )

    async def _tool_office_save_template(self, args: dict[str, Any]) -> dict[str, Any]:
        ws_dir = self._resolve_workspace(args.get("workspace_name"))
        name = str(args.get("name") or "").strip()
        if not name:
            return {"ok": False, "error": "'name' is required"}
        saved = save_template_from_workspace(
            ws_dir,
            name=name,
            description=str(args.get("description") or ""),
            tags=args.get("tags"),
        )
        return {"ok": True, "template": saved}


# ---------------------------------------------------------------------------
# Stdio Transport Loop (Newline-Delimited JSON-RPC + Content-Length Fallback)
# ---------------------------------------------------------------------------


def _read_next_frame_sync(stream: Any) -> tuple[str | None, bool]:
    """Read one JSON-RPC message from ``stream`` (binary).

    Returns ``(raw_json_str, use_content_length_framing)`` or ``(None, False)`` on EOF.
    """
    while True:
        raw_line = stream.readline()
        if not raw_line:
            return None, False
        line = raw_line.decode("utf-8", errors="replace").strip()
        if not line:
            continue

        if line.lower().startswith("content-length:"):
            try:
                length = int(line.split(":", 1)[1].strip())
            except ValueError:
                return line, False
            # Consume remaining headers until blank line
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            return body.decode("utf-8", errors="replace"), True

        return line, False


def _write_frame_sync(stream: Any, payload: dict[str, Any], *, framed: bool = False) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stream.write(header + encoded)
    else:
        stream.write(encoded + b"\n")
    stream.flush()


async def serve_stdio(server: OfficeAgentMCPServer) -> None:
    """Run the MCP JSON-RPC 2.0 server over stdin/stdout until EOF."""
    _configure_stderr_logging()
    logger.info(
        "Starting %s v%s (workspace_root=%s)",
        SERVER_INFO["name"],
        SERVER_INFO["version"],
        server.workspace_root,
    )
    in_stream = sys.stdin.buffer
    out_stream = sys.stdout.buffer

    while True:
        raw_text, use_framed = await asyncio.to_thread(_read_next_frame_sync, in_stream)
        if raw_text is None:
            break
        try:
            msg = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            err_resp = _jsonrpc_error(None, JSONRPC_PARSE_ERROR, f"Parse error: {exc}")
            await asyncio.to_thread(_write_frame_sync, out_stream, err_resp, framed=use_framed)
            continue

        response = await server.handle_message(msg)
        if response is not None:
            await asyncio.to_thread(_write_frame_sync, out_stream, response, framed=use_framed)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 -m backend.mcp_server",
        description="Office-Agent standard MCP JSON-RPC 2.0 stdio server",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        help="Default workspace directory to operate on when workspace_name is omitted.",
    )
    parser.add_argument(
        "--workspace-root",
        default=None,
        help="Root directory containing named workspaces (default: decks/studio).",
    )
    parser.add_argument(
        "--memory-root",
        default=None,
        help="Override long-term memory root directory (default: memory/).",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Print available MCP tools as JSON and exit.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    server = OfficeAgentMCPServer(
        workspace_root=args.workspace_root,
        default_workspace=args.workspace,
        memory_root=args.memory_root,
    )
    if args.list_tools:
        sys.stdout.write(_json_dumps({"serverInfo": SERVER_INFO, "tools": server.list_tools()}) + "\n")
        sys.stdout.flush()
        return 0

    try:
        asyncio.run(serve_stdio(server))
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
