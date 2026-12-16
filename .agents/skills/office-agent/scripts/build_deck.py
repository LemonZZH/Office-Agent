#!/usr/bin/env python3
"""从源码构建、注入动画、执行 QA，可选渲染；任何一步失败即停止。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from pathlib import PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation
from pptx.oxml.ns import qn

from office_common import read_json, write_json


def _memory_directory(workspace):
    """Find an existing user memory directory without creating one during build."""
    explicit = os.environ.get("OFFICE_AGENT_MEMORY_ROOT")
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        return candidate if (candidate / "events.jsonl").is_file() else None
    workspace = Path(workspace).resolve()
    for ancestor in (workspace, *workspace.parents[:5]):
        candidate = ancestor / "memory"
        if (candidate / "events.jsonl").is_file():
            return candidate
    return None


def _memory_context(workspace, manifest, decision):
    """Read the current scoped preference snapshot for this build."""
    scenario = manifest.get("scenario") or decision.get("scenario") or os.environ.get("OFFICE_AGENT_SCENARIO")
    memory = _memory_directory(workspace)
    if not scenario or memory is None:
        return None
    from memory_manager import context
    return context(memory, artifact_type="pptx", scenario=scenario)


def _decision_record(workspace, manifest, existing, memory_context, selection):
    decision = dict(existing or {})
    decision.update({"schema_version": 1, "artifact_type": "pptx",
                     "title": manifest.get("title", workspace.name),
                     "template": manifest.get("template", decision.get("template")),
                     "scenario": manifest.get("scenario") or decision.get("scenario"),
                     "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z")})
    decision["selected_palette"] = selection.get("palette_id") if selection else decision.get("selected_palette")
    decision["candidate_rankings"] = (selection.get("selection") or {}).get("ranking", []) if selection else decision.get("candidate_rankings", [])
    decision["applied_memory_event_ids"] = (memory_context or {}).get("applied_event_ids", [])
    decision.setdefault("decisions", [])
    decision.setdefault("unresolved", [])
    return decision


def sanitize_local_media_descriptions(path):
    """PptxGenJS defaults image alt text to its source path; keep only the filename."""
    replacements = {}
    count = 0
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if not re.fullmatch(r"ppt/slides/slide\d+\.xml", name):
                continue
            root = etree.fromstring(archive.read(name), parser)
            changed = False
            for element in root.iter(qn("p:cNvPr")):
                value = element.get("descr", "")
                if not re.match(r"^(?:/|[A-Za-z]:[\\/]|\\\\|file:)", value):
                    continue
                filename = PureWindowsPath(unquote(urlsplit(value).path) if value.startswith("file:") else value).name
                element.set("descr", filename)
                changed = True
                count += 1
            if changed:
                replacements[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        if replacements:
            temporary = Path(path).with_suffix(".sanitized.pptx")
            try:
                with ZipFile(temporary, "w") as output:
                    for entry in archive.infolist():
                        output.writestr(entry, replacements.get(entry.filename, archive.read(entry.filename)))
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
    if replacements:
        try:
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return count


def check_motion(path, spec):
    """Check actual content effects; transitions and decorative motion do not count."""
    prs = Presentation(path)
    static_reason = spec.get("static_reason")
    if "static_reason" in spec and (not isinstance(static_reason, str) or not static_reason.strip()):
        raise ValueError("static_reason 必须说明用户要求整份静态的理由")
    static_slides = spec.get("static_slides", {})
    for field in ("slides", "static_slides"):
        pages = spec.get(field, {})
        if not isinstance(pages, dict):
            raise ValueError(f"{field} 必须按页码配置")
        for page, value in pages.items():
            if not page.isdigit() or str(int(page)) != page or not 1 <= int(page) <= len(prs.slides):
                raise ValueError(f"{field} 页码超出范围或格式无效: {page}")
            if field == "static_slides" and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"第 {page} 页 static_slides 必须提供静态理由")
    report = []
    for number, slide in enumerate(prs.slides, 1):
        names = {str(shape.shape_id): shape.name.lower() for shape in slide.shapes}
        effects = [effect for effect in slide._element.xpath("./p:timing//p:cTn[@presetClass]")
                   if any(target.get("spid") in names
                          and not names[target.get("spid")].startswith(("decor-", "amb-orb-", "glow"))
                          for target in effect.iter(qn("p:spTgt")))]
        reason = static_reason or static_slides.get(str(number))
        if static_reason and slide._element.xpath("./p:timing | ./p:transition"):
            raise ValueError("整份静态声明与实际动画/切换冲突，请同步 anim.json")
        if effects and reason:
            raise ValueError(f"第 {number} 页同时声明静态和内容动效，请同步 anim.json")
        if not effects and not reason:
            raise ValueError(f"第 {number} 页缺少内容动效；请补充编排或在 static_slides 说明理由，切换/装饰动效不能替代")
        report.append({"page": number, "content_effects": len(effects), "static_reason": reason})
    return report


def _background_color(slide):
    """Return a stable description of a slide background fill.

    A missing/inherited fill is intentionally represented as ``None``.  The
    consistency gate compares the value across slides; it does not try to
    infer a theme colour from an inherited master, which would create a false
    sense of certainty for hand-authored decks.
    """
    try:
        fill = slide.background.fill
        value = fill.fore_color.rgb
        return str(value) if value is not None else None
    except (AttributeError, ValueError, TypeError):
        return None


def check_style_consistency(path):
    """Verify that one deck keeps one canvas and one generated background art.

    The Agent promises a coherent visual system per deck.  This check is
    deliberately small and evidence-based: it compares the actual slide
    background fills and the bytes of any ``decor-bg`` image inserted by the
    shared workspace writer.  It does not judge typography, layout quality or
    foreground photos, which still require visual review.
    """
    prs = Presentation(path)
    colors = [_background_color(slide) for slide in prs.slides]
    if len(set(colors)) > 1:
        raise ValueError(f"整套 PPT 的底色不一致: {colors}")

    art_hashes = []
    art_counts = []
    for slide in prs.slides:
        backgrounds = [shape for shape in slide.shapes if shape.name == "decor-bg"]
        art_counts.append(len(backgrounds))
        for shape in backgrounds:
            try:
                art_hashes.append(hashlib.sha256(shape.image.blob).hexdigest())
            except (AttributeError, ValueError):
                raise ValueError("decor-bg 背景素材无法读取")
    if len(set(art_counts)) > 1:
        raise ValueError(f"整套 PPT 的背景素材覆盖不一致: 每页 decor-bg 数量为 {art_counts}")
    if art_hashes and len(set(art_hashes)) > 1:
        raise ValueError("整套 PPT 使用了不同的 decor-bg 背景素材")
    return {
        "background_color": colors[0] if colors else None,
        "background_art": "consistent" if art_hashes else "not_applicable",
        "slides": len(prs.slides),
    }


def build(workspace, output=None, theme=None, render=False, render_dir=None):
    workspace = Path(workspace).resolve()
    if not (workspace / "build.js").is_file():
        raise ValueError(f"没有 build.js: {workspace}")
    manifest = read_json(workspace / "artifact.json", {}) or {}
    existing_decision = read_json(workspace / "decision-record.json", {}) or {}
    memory_context = _memory_context(workspace, manifest, existing_decision)
    animation = workspace / "anim.json"
    if not animation.is_file():
        raise ValueError(f"缺少动效规划: {animation}；默认必须补充 anim.json，整份静态使用 static_reason 说明用户要求")
    spec = json.loads(animation.read_text())
    if not isinstance(spec, dict):
        raise ValueError("anim.json 须为对象")
    output = Path(output).expanduser().absolute() if output else workspace / (workspace.name + ".pptx")
    for target in (output, output.with_suffix(".validation.json")):
        if target.is_dir() or target.is_symlink():
            raise ValueError(f"交付目标必须是普通文件，不能是目录或符号链接: {target}")
    output = output.resolve()
    report_output = output.with_suffix(".validation.json")
    theme = Path(theme).resolve() if theme else workspace / "theme.js"
    scripts = Path(__file__).resolve().parent
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep the previous deliverable until the complete requested gate succeeds.
    with tempfile.TemporaryDirectory(prefix=".build-", dir=output.parent) as temporary:
        staging = Path(temporary) / output.name
        decision_selection = Path(temporary) / "decision-selection.json"
        skill_root = scripts.parent
        module_paths = [str(skill_root / "node_modules")]
        development_root = skill_root.parent.parent.parent
        if (development_root / ".agents/skills/office-agent").resolve() == skill_root:
            module_paths.append(str(development_root / "node_modules"))
        if os.environ.get("NODE_PATH"):
            module_paths.append(os.environ["NODE_PATH"])
        env = dict(os.environ, THEME=str(theme), OUT=str(staging), PYTHON=sys.executable,
                   OFFICE_AGENT_SKILL_ROOT=str(skill_root), NODE_PATH=os.pathsep.join(module_paths))
        if memory_context is not None:
            env["OFFICE_AGENT_MEMORY_CONTEXT"] = json.dumps(memory_context, ensure_ascii=False)
        env["OFFICE_AGENT_DECISION_OUTPUT"] = str(decision_selection)
        subprocess.run(["node", str(workspace / "build.js")], cwd=workspace, env=env, check=True)
        local_media_paths = sanitize_local_media_descriptions(staging)
        subprocess.run([sys.executable, str(scripts / "animate.py"), str(staging), str(animation)], check=True)
        motion = check_motion(staging, spec)
        style = check_style_consistency(staging)
        print(f"motion coverage: {sum(row['content_effects'] > 0 for row in motion)}/{len(motion)} pages; "
              f"documented static: {sum(bool(row['static_reason']) for row in motion)}", flush=True)
        print(f"style consistency: {style['background_art']} background; "
              f"color={style['background_color'] or 'inherited'}", flush=True)
        subprocess.run([sys.executable, str(scripts / "qa_check.py"), str(staging)], check=True)
        if render:
            destination = Path(render_dir).resolve() if render_dir else output.parent / "render" / output.stem
            subprocess.run(["bash", str(scripts / "render.sh"), str(staging), str(destination)], check=True)
        report = {"artifact_type": "pptx", "file": output.name, "sha256": hashlib.sha256(staging.read_bytes()).hexdigest(),
                  "structure": "passed", "content": "not_run", "sources": "not_run", "external_links": "not_run",
                  "motion": motion, "static_render": "passed" if render else "not_run",
                  "style_consistency": style,
                  "local_media_paths_removed": local_media_paths,
                  "converted_playback": "not_run", "native_playback": "not_run", "native_ui": "not_run",
                  "fact_check": "source mapping requires review; not automatically verified"}
        report_file = Path(temporary) / "validation.json"
        report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # The report and deck describe one result. Restore both if either publication fails.
        backups = {}
        for index, target in enumerate((output, report_output)):
            backup = Path(temporary) / f"previous-{index}"
            if target.exists():
                shutil.copy2(target, backup)
                backups[target] = backup
        try:
            os.replace(staging, output)
            os.replace(report_file, report_output)
        except OSError:
            for target in (output, report_output):
                if target in backups:
                    os.replace(backups[target], target)
                else:
                    target.unlink(missing_ok=True)
            raise
        selection = json.loads(decision_selection.read_text(encoding="utf-8")) if decision_selection.is_file() else None
        decision_path = workspace / "decision-record.json"
        write_json(decision_path, _decision_record(workspace, manifest, existing_decision, memory_context, selection))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("--theme")
    parser.add_argument("--out")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--render-dir")
    args = parser.parse_args()
    build(args.workspace, args.out, args.theme, args.render, args.render_dir)
