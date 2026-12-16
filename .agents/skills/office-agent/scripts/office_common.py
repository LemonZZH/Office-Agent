"""Shared source, artifact and validation helpers for Office-Agent."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def artifact_type(workspace: Path) -> str:
    manifest = read_json(workspace / "artifact.json", {}) or {}
    value = manifest.get("artifact_type")
    if value in {"pptx", "docx", "xlsx"}:
        return value
    if (workspace / "build_docx.py").is_file() or (workspace / "document.json").is_file():
        return "docx"
    if (workspace / "build_xlsx.py").is_file() or (workspace / "workbook.json").is_file():
        return "xlsx"
    return "pptx"


def source_manifest(workspace: Path) -> dict[str, Any]:
    manifest = read_json(workspace / "artifact.json", {}) or {}
    return manifest if isinstance(manifest, dict) else {}


def base_report(output: Path, kind: str) -> dict[str, Any]:
    return {
        "artifact_type": kind,
        "file": output.name,
        "sha256": sha256(output),
        "structure": "passed",
        "content": "not_run",
        "sources": "not_run",
        "external_links": "not_run",
        "static_render": "not_run",
        "native_ui": "not_run",
    }
