"""Workspace Artifact Versioning, Semantic Structural Diff, and Non-Destructive Rollback.

Snapshots are stored under ``<workspace_dir>/.versions/v{N}/`` (a hidden
dot-directory so regular workspace file listings remain clean). Each snapshot
captures all authoritative Intermediate Representation (IR) files alongside a
``manifest.json`` and updates ``.versions/index.json`` atomically.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.templates.pptx_composer import compose_pptx_workspace

VERSIONS_DIR_NAME = ".versions"
INDEX_FILENAME = "index.json"
MANIFEST_FILENAME = "manifest.json"
MAX_UNIFIED_DIFF_CHARS = 4000

IR_FILES: tuple[str, ...] = (
    "artifact.json",
    "deck-spec.json",
    "document.json",
    "workbook.json",
    "outline.md",
    "brief.md",
    "theme.js",
    "anim.json",
    "decision-record.json",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _versions_root(workspace_dir: str | Path) -> Path:
    return Path(workspace_dir).resolve() / VERSIONS_DIR_NAME


def _compute_files_sha256(base_dir: Path, filenames: list[str]) -> str:
    hasher = hashlib.sha256()
    for name in sorted(filenames):
        p = base_dir / name
        if p.is_file():
            hasher.update(name.encode("utf-8"))
            hasher.update(b"\x00")
            hasher.update(p.read_bytes())
            hasher.update(b"\x00")
    return hasher.hexdigest()


def _detect_workspace_meta(workspace_dir: Path) -> dict[str, Any]:
    manifest = _read_json(workspace_dir / "artifact.json")
    artifact_type = str(manifest.get("artifact_type") or "").strip().lower()
    if artifact_type not in {"pptx", "docx", "xlsx"}:
        if (workspace_dir / "deck-spec.json").is_file() or (workspace_dir / "build.js").is_file():
            artifact_type = "pptx"
        elif (workspace_dir / "document.json").is_file():
            artifact_type = "docx"
        elif (workspace_dir / "workbook.json").is_file():
            artifact_type = "xlsx"
        else:
            artifact_type = "pptx"

    title = str(manifest.get("title") or "").strip()
    template_id = manifest.get("template") or manifest.get("template_id")
    auto_summary = ""

    if artifact_type == "pptx":
        spec = _read_json(workspace_dir / "deck-spec.json")
        title = title or str(spec.get("title") or "").strip()
        template_id = template_id or spec.get("template_id")
        slides = spec.get("slides") if isinstance(spec.get("slides"), list) else []
        auto_summary = f"PPTX · {len(slides)} 页幻灯片"
    elif artifact_type == "docx":
        spec = _read_json(workspace_dir / "document.json")
        title = title or str(spec.get("title") or "").strip()
        blocks = spec.get("blocks") if isinstance(spec.get("blocks"), list) else []
        headings = sum(1 for b in blocks if isinstance(b, dict) and b.get("kind") == "heading")
        auto_summary = f"DOCX · {headings} 节 / {len(blocks)} 个内容块"
    elif artifact_type == "xlsx":
        spec = _read_json(workspace_dir / "workbook.json")
        title = title or str(spec.get("title") or "").strip()
        sheets = spec.get("sheets") if isinstance(spec.get("sheets"), list) else []
        formulas = sum(
            len(sh.get("formulas") or []) for sh in sheets if isinstance(sh, dict)
        )
        auto_summary = f"XLSX · {len(sheets)} 张工作表 · {formulas} 个公式"

    return {
        "artifact_type": artifact_type,
        "title": title or workspace_dir.name,
        "template_id": str(template_id) if template_id else None,
        "auto_summary": auto_summary or f"{artifact_type.upper()} 版本快照",
    }


def _load_index(workspace_dir: Path) -> dict[str, Any]:
    vroot = _versions_root(workspace_dir)
    index_path = vroot / INDEX_FILENAME
    data = _read_json(index_path)
    versions = data.get("versions")
    if isinstance(versions, list):
        latest = int(data.get("latest_version") or 0)
        if not latest and versions:
            latest = max(int(v.get("version") or 0) for v in versions if isinstance(v, dict))
        return {"latest_version": latest, "versions": versions}

    # Fallback: reconstruct from existing v*/manifest.json directories if index missing
    recovered: list[dict[str, Any]] = []
    if vroot.is_dir():
        for child in vroot.iterdir():
            if not child.is_dir() or not child.name.startswith("v"):
                continue
            num_str = child.name[1:]
            if not num_str.isdigit():
                continue
            m = _read_json(child / MANIFEST_FILENAME)
            if m:
                m.setdefault("version", int(num_str))
                recovered.append(m)
    recovered.sort(key=lambda item: int(item.get("version") or 0))
    latest = max((int(item.get("version") or 0) for item in recovered), default=0)
    return {"latest_version": latest, "versions": recovered}


def _format_version_entry(entry: dict[str, Any], *, latest_version: int) -> dict[str, Any]:
    ver = int(entry.get("version") or 0)
    return {
        "version": ver,
        "created_at": str(entry.get("created_at") or ""),
        "artifact_type": str(entry.get("artifact_type") or "pptx"),
        "title": str(entry.get("title") or ""),
        "template_id": entry.get("template_id"),
        "summary": str(entry.get("summary") or ""),
        "qa_status": str(entry.get("qa_status") or "passed"),
        "sha256": str(entry.get("sha256") or ""),
        "is_current": ver == latest_version,
    }


def create_version_snapshot(
    workspace_dir: str | Path,
    *,
    summary: str = "",
    qa_status: str = "passed",
    sha256: str = "",
) -> dict[str, Any]:
    """Atomically snapshot the workspace's authoritative IR files as ``v{N}``."""
    ws = Path(workspace_dir).resolve()
    if not ws.is_dir():
        raise ValueError(f"Workspace directory not found: {ws}")

    vroot = _versions_root(ws)
    vroot.mkdir(parents=True, exist_ok=True)

    index = _load_index(ws)
    next_version = int(index.get("latest_version") or 0) + 1
    while (vroot / f"v{next_version}").exists():
        next_version += 1

    snap_dir = vroot / f"v{next_version}"
    tmp_dir = vroot / f".v{next_version}.{os.getpid()}.tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    copied_files: list[str] = []
    for fname in IR_FILES:
        src = ws / fname
        if src.is_file():
            shutil.copy2(src, tmp_dir / fname)
            copied_files.append(fname)

    meta = _detect_workspace_meta(ws)
    digest = (sha256 or "").strip() or _compute_files_sha256(tmp_dir, copied_files)
    created_at = _now_iso()
    manifest_data: dict[str, Any] = {
        "version": next_version,
        "created_at": created_at,
        "artifact_type": meta["artifact_type"],
        "title": meta["title"],
        "template_id": meta["template_id"],
        "summary": (summary or "").strip() or meta["auto_summary"],
        "qa_status": str(qa_status or "passed"),
        "sha256": digest,
        "files": copied_files,
    }
    _atomic_write(
        tmp_dir / MANIFEST_FILENAME,
        json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n",
    )
    os.replace(tmp_dir, snap_dir)

    versions_list = [
        v for v in index["versions"]
        if isinstance(v, dict) and int(v.get("version") or 0) != next_version
    ]
    versions_list.append(manifest_data)
    versions_list.sort(key=lambda item: int(item.get("version") or 0))
    new_index = {
        "latest_version": next_version,
        "versions": versions_list,
    }
    _atomic_write(
        vroot / INDEX_FILENAME,
        json.dumps(new_index, ensure_ascii=False, indent=2) + "\n",
    )
    return _format_version_entry(manifest_data, latest_version=next_version)


def list_versions(workspace_dir: str | Path) -> list[dict[str, Any]]:
    """Return workspace version snapshots ordered newest-first."""
    ws = Path(workspace_dir).resolve()
    if not ws.is_dir():
        return []
    index = _load_index(ws)
    latest = int(index.get("latest_version") or 0)
    entries = [
        _format_version_entry(v, latest_version=latest)
        for v in index["versions"]
        if isinstance(v, dict) and int(v.get("version") or 0) > 0
    ]
    entries.sort(key=lambda item: item["version"], reverse=True)
    return entries


def _primary_ir_filename(artifact_type: str, snap_dir: Path) -> str:
    preferred = {
        "pptx": "deck-spec.json",
        "docx": "document.json",
        "xlsx": "workbook.json",
    }.get(artifact_type, "artifact.json")
    if (snap_dir / preferred).is_file():
        return preferred
    for fallback in ("deck-spec.json", "document.json", "workbook.json", "artifact.json"):
        if (snap_dir / fallback).is_file():
            return fallback
    return "artifact.json"


def _diff_pptx_specs(old_spec: dict[str, Any], new_spec: dict[str, Any]) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    old_tpl = old_spec.get("template_id")
    new_tpl = new_spec.get("template_id")
    if old_tpl != new_tpl:
        changes.append(
            {
                "kind": "modified",
                "target": "设计模板",
                "detail": f"模板切换：`{old_tpl or '默认'}` → `{new_tpl or '默认'}`",
            }
        )

    old_title = str(old_spec.get("title") or "")
    new_title = str(new_spec.get("title") or "")
    if old_title != new_title:
        changes.append(
            {
                "kind": "modified",
                "target": "演示标题",
                "detail": f"「{old_title}」→「{new_title}」",
            }
        )

    old_slides = old_spec.get("slides") if isinstance(old_spec.get("slides"), list) else []
    new_slides = new_spec.get("slides") if isinstance(new_spec.get("slides"), list) else []
    if len(old_slides) != len(new_slides):
        changes.append(
            {
                "kind": "added" if len(new_slides) > len(old_slides) else "removed",
                "target": "页面总数",
                "detail": f"页数变化：{len(old_slides)} 页 → {len(new_slides)} 页",
            }
        )

    max_len = max(len(old_slides), len(new_slides))
    for idx in range(max_len):
        page_label = f"第 {idx + 1} 页"
        if idx >= len(old_slides):
            ns = new_slides[idx] if isinstance(new_slides[idx], dict) else {}
            changes.append(
                {
                    "kind": "added",
                    "target": page_label,
                    "detail": f"新增「{ns.get('title', '未命名')}」（版式：{ns.get('layout', 'cards')}）",
                }
            )
            continue
        if idx >= len(new_slides):
            os_slide = old_slides[idx] if isinstance(old_slides[idx], dict) else {}
            changes.append(
                {
                    "kind": "removed",
                    "target": page_label,
                    "detail": f"移除「{os_slide.get('title', '未命名')}」（版式：{os_slide.get('layout', 'cards')}）",
                }
            )
            continue

        os_slide = old_slides[idx] if isinstance(old_slides[idx], dict) else {}
        ns_slide = new_slides[idx] if isinstance(new_slides[idx], dict) else {}
        if os_slide == ns_slide:
            continue

        diffs: list[str] = []
        if os_slide.get("title") != ns_slide.get("title"):
            diffs.append(f"标题「{os_slide.get('title', '')}」→「{ns_slide.get('title', '')}」")
        if os_slide.get("layout") != ns_slide.get("layout"):
            diffs.append(f"版式 `{os_slide.get('layout', '')}` → `{ns_slide.get('layout', '')}`")
        if os_slide.get("subtitle") != ns_slide.get("subtitle"):
            diffs.append("副标题更新")
        if not diffs:
            diffs.append("页面正文/图表/要点内容已更新")
        changes.append(
            {
                "kind": "modified",
                "target": page_label,
                "detail": "；".join(diffs),
            }
        )
    return changes


def _diff_docx_specs(
    old_spec: dict[str, Any],
    new_spec: dict[str, Any],
    old_manifest: dict[str, Any],
    new_manifest: dict[str, Any],
) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    old_tpl = old_manifest.get("template_id")
    new_tpl = new_manifest.get("template_id")
    if old_tpl != new_tpl:
        changes.append(
            {
                "kind": "modified",
                "target": "文档模板",
                "detail": f"模板切换：`{old_tpl or '默认'}` → `{new_tpl or '默认'}`",
            }
        )
    if str(old_spec.get("title") or "") != str(new_spec.get("title") or ""):
        changes.append(
            {
                "kind": "modified",
                "target": "文档标题",
                "detail": f"「{old_spec.get('title', '')}」→「{new_spec.get('title', '')}」",
            }
        )

    old_blocks = [b for b in (old_spec.get("blocks") or []) if isinstance(b, dict)]
    new_blocks = [b for b in (new_spec.get("blocks") or []) if isinstance(b, dict)]

    old_headings = [str(b.get("text") or "") for b in old_blocks if b.get("kind") == "heading"]
    new_headings = [str(b.get("text") or "") for b in new_blocks if b.get("kind") == "heading"]
    for h in new_headings:
        if h and h not in old_headings:
            changes.append({"kind": "added", "target": f"章节「{h}」", "detail": "新增文档章节"})
    for h in old_headings:
        if h and h not in new_headings:
            changes.append({"kind": "removed", "target": f"章节「{h}」", "detail": "删除文档章节"})

    def _titles_by_kind(blocks: list[dict[str, Any]], kinds: set[str]) -> list[str]:
        return [str(b.get("title") or b.get("caption") or f"未命名({b.get('kind')})") for b in blocks if b.get("kind") in kinds]

    for label, kinds in (("数据图表", {"chart"}), ("结构示意图", {"diagram"}), ("数据表格", {"table", "kv_grid"})):
        old_items = _titles_by_kind(old_blocks, kinds)
        new_items = _titles_by_kind(new_blocks, kinds)
        if len(old_items) != len(new_items) or old_items != new_items:
            kind_str = "added" if len(new_items) > len(old_items) else ("removed" if len(new_items) < len(old_items) else "modified")
            detail = f"数量 {len(old_items)} → {len(new_items)}"
            added_titles = [t for t in new_items if t not in old_items]
            if added_titles:
                detail += f"（新增：{', '.join(added_titles[:3])}）"
            changes.append({"kind": kind_str, "target": label, "detail": detail})

    if not changes and old_blocks != new_blocks:
        changes.append(
            {
                "kind": "modified",
                "target": "文档正文",
                "detail": f"正文内容块已更新（总块数 {len(old_blocks)} → {len(new_blocks)}）",
            }
        )
    return changes


def _diff_xlsx_specs(
    old_spec: dict[str, Any],
    new_spec: dict[str, Any],
    old_manifest: dict[str, Any],
    new_manifest: dict[str, Any],
) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    old_tpl = old_manifest.get("template_id")
    new_tpl = new_manifest.get("template_id")
    if old_tpl != new_tpl:
        changes.append(
            {
                "kind": "modified",
                "target": "工作簿模板",
                "detail": f"模板切换：`{old_tpl or '默认'}` → `{new_tpl or '默认'}`",
            }
        )
    if str(old_spec.get("title") or "") != str(new_spec.get("title") or ""):
        changes.append(
            {
                "kind": "modified",
                "target": "工作簿标题",
                "detail": f"「{old_spec.get('title', '')}」→「{new_spec.get('title', '')}」",
            }
        )

    old_sheets = {
        str(s.get("name") or f"Sheet{i+1}"): s
        for i, s in enumerate(old_spec.get("sheets") or [])
        if isinstance(s, dict)
    }
    new_sheets = {
        str(s.get("name") or f"Sheet{i+1}"): s
        for i, s in enumerate(new_spec.get("sheets") or [])
        if isinstance(s, dict)
    }

    for name, sh in new_sheets.items():
        if name not in old_sheets:
            changes.append(
                {
                    "kind": "added",
                    "target": f"工作表「{name}」",
                    "detail": (
                        f"新增工作表（{len(sh.get('rows') or [])} 行 · "
                        f"{len(sh.get('formulas') or [])} 公式 · {len(sh.get('charts') or [])} 图表）"
                    ),
                }
            )
    for name in old_sheets:
        if name not in new_sheets:
            changes.append(
                {
                    "kind": "removed",
                    "target": f"工作表「{name}」",
                    "detail": "移除工作表",
                }
            )

    for name, nsh in new_sheets.items():
        osh = old_sheets.get(name)
        if osh is None or osh == nsh:
            continue
        diffs: list[str] = []
        o_rows, n_rows = len(osh.get("rows") or []), len(nsh.get("rows") or [])
        if o_rows != n_rows:
            diffs.append(f"行数 {o_rows} → {n_rows}")
        o_f, n_f = len(osh.get("formulas") or []), len(nsh.get("formulas") or [])
        if o_f != n_f or (osh.get("formulas") != nsh.get("formulas")):
            diffs.append(f"公式 {o_f} → {n_f}")
        o_c, n_c = len(osh.get("charts") or []), len(nsh.get("charts") or [])
        if o_c != n_c or (osh.get("charts") != nsh.get("charts")):
            diffs.append(f"图表 {o_c} → {n_c}")
        if not diffs:
            diffs.append("单元格数据或样式已更新")
        changes.append(
            {
                "kind": "modified",
                "target": f"工作表「{name}」",
                "detail": "；".join(diffs),
            }
        )
    return changes


def diff_versions(workspace_dir: str | Path, from_v: int, to_v: int) -> dict[str, Any]:
    """Compute semantic structural diff + unified IR JSON diff between two versions."""
    ws = Path(workspace_dir).resolve()
    vroot = _versions_root(ws)
    from_dir = vroot / f"v{int(from_v)}"
    to_dir = vroot / f"v{int(to_v)}"

    if not from_dir.is_dir():
        raise ValueError(f"Version v{from_v} not found")
    if not to_dir.is_dir():
        raise ValueError(f"Version v{to_v} not found")

    from_manifest = _read_json(from_dir / MANIFEST_FILENAME)
    to_manifest = _read_json(to_dir / MANIFEST_FILENAME)
    from_type = str(from_manifest.get("artifact_type") or "pptx")
    to_type = str(to_manifest.get("artifact_type") or from_type)

    changes: list[dict[str, str]] = []
    if from_type != to_type:
        changes.append(
            {
                "kind": "modified",
                "target": "产物格式",
                "detail": f"格式转换：`{from_type.upper()}` → `{to_type.upper()}`",
            }
        )
    elif to_type == "pptx":
        changes.extend(
            _diff_pptx_specs(
                _read_json(from_dir / "deck-spec.json"),
                _read_json(to_dir / "deck-spec.json"),
            )
        )
    elif to_type == "docx":
        changes.extend(
            _diff_docx_specs(
                _read_json(from_dir / "document.json"),
                _read_json(to_dir / "document.json"),
                from_manifest,
                to_manifest,
            )
        )
    elif to_type == "xlsx":
        changes.extend(
            _diff_xlsx_specs(
                _read_json(from_dir / "workbook.json"),
                _read_json(to_dir / "workbook.json"),
                from_manifest,
                to_manifest,
            )
        )

    from_ir = _primary_ir_filename(from_type, from_dir)
    to_ir = _primary_ir_filename(to_type, to_dir)
    from_lines = (
        json.dumps(_read_json(from_dir / from_ir), ensure_ascii=False, indent=2).splitlines(keepends=True)
        if (from_dir / from_ir).is_file()
        else []
    )
    to_lines = (
        json.dumps(_read_json(to_dir / to_ir), ensure_ascii=False, indent=2).splitlines(keepends=True)
        if (to_dir / to_ir).is_file()
        else []
    )
    diff_lines = list(
        difflib.unified_diff(
            from_lines,
            to_lines,
            fromfile=f"v{from_v}/{from_ir}",
            tofile=f"v{to_v}/{to_ir}",
            n=2,
        )
    )
    unified_diff = "".join(diff_lines)
    if len(unified_diff) > MAX_UNIFIED_DIFF_CHARS:
        unified_diff = unified_diff[: MAX_UNIFIED_DIFF_CHARS - 20].rstrip() + "\n... (truncated)"

    return {
        "from_version": int(from_v),
        "to_version": int(to_v),
        "artifact_type": to_type,
        "changes": changes,
        "unified_diff": unified_diff,
    }


def restore_version_snapshot(workspace_dir: str | Path, version: int) -> dict[str, Any]:
    """Restore snapshot ``v{version}`` IR files back into ``workspace_dir``.

    For PPTX workspaces, recompiles ``build.js`` cleanly via
    ``compose_pptx_workspace`` (while preserving the snapshot's exact
    ``theme.js`` if present) so the workspace is immediately ready to rebuild.
    """
    ws = Path(workspace_dir).resolve()
    snap_dir = _versions_root(ws) / f"v{int(version)}"
    if not snap_dir.is_dir():
        raise ValueError(f"Version v{version} not found")

    manifest = _read_json(snap_dir / MANIFEST_FILENAME)
    snap_files = [
        p.name for p in snap_dir.iterdir()
        if p.is_file() and p.name != MANIFEST_FILENAME
    ]

    # Remove stale IR files not belonging to the restored snapshot (e.g., cross-format rollback)
    for fname in IR_FILES:
        if fname not in snap_files and (ws / fname).is_file():
            (ws / fname).unlink(missing_ok=True)

    restored_files: list[str] = []
    for fname in snap_files:
        shutil.copy2(snap_dir / fname, ws / fname)
        restored_files.append(fname)

    artifact_type = str(manifest.get("artifact_type") or _detect_workspace_meta(ws)["artifact_type"])
    if artifact_type == "pptx" and (ws / "deck-spec.json").is_file():
        preserved_theme_js = (
            (snap_dir / "theme.js").read_text(encoding="utf-8")
            if (snap_dir / "theme.js").is_file()
            else None
        )
        deck_spec = _read_json(ws / "deck-spec.json")
        if deck_spec:
            compose_pptx_workspace(ws, deck_spec)
            if preserved_theme_js is not None:
                _atomic_write(ws / "theme.js", preserved_theme_js)

    return {
        "restored_from": int(version),
        "artifact_type": artifact_type,
        "title": str(manifest.get("title") or ""),
        "template_id": manifest.get("template_id"),
        "restored_files": sorted(restored_files),
    }
