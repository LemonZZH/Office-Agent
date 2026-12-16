#!/usr/bin/env python3
"""Replay the two authorized edit scenarios in a fresh workspace.

Only Python's standard library is used here. The supplied skill CLI performs the
actual PPTX build, motion injection, QA and LibreOffice rendering.
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

CASES = {
    "grafana-observability": "Grafana-客户观测方案.pptx",
    "arduino-opta": "Arduino-Opta-工业控制方案.pptx",
    "aws-well-architected-review": "AWS-Well-Architected-Review-服务方案.pptx",
}
SOURCES = ("content.json", "theme.js", "outline.md", "source.json", "source.md")
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def public_receipt(receipt, skill, external):
    """Keep exact hashes/times while omitting the executor's machine paths."""
    text = json.dumps(receipt, ensure_ascii=False)
    text = text.replace(str(skill.resolve()), "<skill-root>")
    text = text.replace(str(external.resolve()), "<output-root>")
    return json.loads(text)


def source_hashes(workspace):
    names = (*SOURCES, "brief.md", "motion.md", "build.js", "anim.json", "assets/license.json")
    return {name: sha(workspace / name) for name in names}


def inspect(pptx):
    slides, notes, no_color, geometry, effects, backgrounds = {}, {}, {}, {}, {}, {}
    with ZipFile(pptx) as z:
        for page in range(1, 11):
            raw = z.read(f"ppt/slides/slide{page}.xml")
            node = ET.fromstring(raw)
            slides[page] = hashlib.sha256(raw).hexdigest()
            notes[page] = hashlib.sha256(z.read(f"ppt/notesSlides/notesSlide{page}.xml")).hexdigest()
            geometry[page] = hashlib.sha256(b"".join(ET.tostring(n) for n in node.findall(".//a:xfrm", NS))).hexdigest()
            backgrounds[page] = [n.attrib["val"] for n in node.findall("./p:cSld/p:bg//a:srgbClr", NS)]
            shape_names = {n.attrib["id"]: n.attrib["name"] for n in node.findall(".//p:cNvPr", NS)}
            targets = []
            for n in node.findall(".//p:cTn[@presetClass='entr']", NS):
                targets.extend(dict.fromkeys(shape_names[t.attrib["spid"]] for t in n.findall(".//p:spTgt", NS)))
            duplicates = [name for name, count in collections.Counter(targets).items() if count > 1]
            if duplicates:
                raise AssertionError(f"p{page} repeated entrance targets: {duplicates}")
            effects[page] = targets
            for n in node.findall(".//a:srgbClr", NS):
                n.attrib["val"] = "COLOR"
            no_color[page] = hashlib.sha256(ET.tostring(node)).hexdigest()
        native_charts = len([n for n in z.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n)])
    return dict(slide_xml=slides, notes_xml=notes, without_colors=no_color, geometry=geometry,
                entrance_targets=effects, background=backgrounds, native_charts=native_charts)


def outline(story):
    text = f"# {story['title']} · 逐页内容与来源\n\n10页。内容维护事实源；原生示意图均由本方案创作。\n\n"
    for number, page in enumerate(story["pages"], 1):
        refs = ", ".join(f"[{c}](source.md#{c})" for c in page["claims"])
        text += (f"## p{number} {page['title']}\n- 目的：{page['purpose']}\n- 来源：{refs}\n"
                 f"- 口径：{page['limit']}\n- 主视觉与读序：{page['visual']}\n- 动效：{page['motion']}\n\n")
    return text


def local_edit(workspace, request):
    story = json.loads((workspace / "content.json").read_text())
    assert story["local_detail"] == request["before"]
    story["local_detail"] = request["after"]
    story["pages"][request["page"] - 1]["claims"].append(request["added_claim"])
    dump(workspace / "content.json", story)
    (workspace / "outline.md").write_text(outline(story))
    material = json.loads((workspace / "source.json").read_text())
    source_md = (workspace / "source.md").read_text()
    for claim in material["claims"]:
        claim["pages"] = [n for n, p in enumerate(story["pages"], 1) if claim["id"] in p["claims"]]
        pattern = r"(### " + re.escape(claim["id"]) + r" · .*?\n.*?\n\n)适用页：[^。]*。"
        pages = ", ".join(str(x) for x in claim["pages"]) or "资料包备用（改稿前未入片）"
        source_md = re.sub(pattern, lambda m: m.group(1) + "适用页：" + pages + "。", source_md, flags=re.S)
    dump(workspace / "source.json", material)
    (workspace / "source.md").write_text(source_md)


def brand_edit(workspace, request):
    path = workspace / "theme.js"
    text = path.read_text()
    marker = "  BACKGROUND_STYLE: \"solid\",\n"
    assert marker in text
    tokens = "  // Applied from revisions/requests.json round_2.\n"
    tokens += "".join(f"  {key}: {json.dumps(value, ensure_ascii=False)},\n" for key, value in request["tokens"].items())
    path.write_text(text.replace(marker, marker + tokens))


def build(workspace, skill, out_dir, filename):
    out_dir.mkdir(parents=True, exist_ok=True)
    pptx = out_dir / filename
    command = ["python3", str(skill / "scripts/office_agent.py"), "build", str(workspace),
               "--out", str(pptx), "--render", "--render-dir", str(out_dir / "render")]
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    hashes = source_hashes(workspace)
    result = subprocess.run(command, cwd=workspace, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (out_dir / "build.log").write_text(result.stdout)
    if result.returncode:
        raise RuntimeError(result.stdout)
    validation = json.loads(pptx.with_suffix(".validation.json").read_text())
    assert validation["sha256"] == sha(pptx)
    assert validation["structure"] == validation["static_render"] == "passed"
    parsed = inspect(pptx)
    assert parsed["native_charts"] == 0
    assert len([p for p, targets in parsed["entrance_targets"].items() if targets]) == 9
    assert not parsed["entrance_targets"][10]
    return dict(command=command, cwd=str(workspace), started_at=started,
                finished_at=dt.datetime.now(dt.timezone.utc).isoformat(), exit_code=result.returncode,
                pptx_sha256=sha(pptx), source_hashes=hashes, structure=parsed, validation=validation,
                png_sha256={p: sha(out_dir / "render" / f"slide-{p:02d}.png") for p in range(1, 11)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--skill-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True, help="Fresh directory outside the repository")
    parser.add_argument("--executor", default="CLI reproduction; not an Agent generation run",
                        help="Truthful caller attribution to record; defaults to ordinary CLI reproduction")
    parser.add_argument("--model", help="Actual caller model identifier, if known; otherwise recorded as null")
    parser.add_argument("--publish", action="store_true", help="Copy final source/output/evidence into this case")
    args = parser.parse_args()
    case_dir = Path(__file__).resolve().parent / args.case
    work_root = args.output_root.resolve() / args.case
    if work_root.exists():
        raise SystemExit(f"Output already exists: {work_root}")
    workspace = work_root / "source workspace"
    workspace.mkdir(parents=True)
    for item in case_dir.iterdir():
        if item.is_file() and item.name in (*SOURCES, "brief.md", "motion.md", "build.js", "anim.json"):
            shutil.copy2(item, workspace / item.name)
    shutil.copytree(case_dir / "assets", workspace / "assets")
    for name in SOURCES:
        shutil.copy2(case_dir / "revisions/baseline-source" / name, workspace / name)
    requests = json.loads((case_dir / "revisions/requests.json").read_text())
    runs = {"baseline": build(workspace, args.skill_root, work_root / "baseline", CASES[args.case])}
    local_edit(workspace, requests["round_1"])
    snapshot = work_root / "round-1-source"
    snapshot.mkdir()
    for name in SOURCES:
        shutil.copy2(workspace / name, snapshot / name)
    runs["round_1"] = build(workspace, args.skill_root, work_root / "round-1", CASES[args.case])
    first, second = runs["baseline"], runs["round_1"]
    local_diff = {key: [p for p in range(1, 11) if first["structure"][key][p] != second["structure"][key][p]]
                  for key in ("slide_xml", "notes_xml", "geometry", "entrance_targets", "background")}
    local_diff["png"] = [p for p in range(1, 11) if first["png_sha256"][p] != second["png_sha256"][p]]
    assert local_diff["slide_xml"] == local_diff["notes_xml"] == local_diff["png"] == [8], local_diff
    assert not any(local_diff[k] for k in ("geometry", "entrance_targets", "background")), local_diff
    brand_edit(workspace, requests["round_2"])
    runs["round_2"] = build(workspace, args.skill_root, work_root / "round-2", CASES[args.case])
    final = runs["round_2"]
    brand_diff = {key: [p for p in range(1, 11) if second["structure"][key][p] != final["structure"][key][p]]
                  for key in ("slide_xml", "notes_xml", "without_colors", "geometry", "entrance_targets", "background")}
    brand_diff["png"] = [p for p in range(1, 11) if second["png_sha256"][p] != final["png_sha256"][p]]
    assert brand_diff["slide_xml"] == brand_diff["png"] == list(range(1, 11)), brand_diff
    assert not any(brand_diff[k] for k in ("notes_xml", "without_colors", "geometry", "entrance_targets", "background")), brand_diff
    receipt = dict(case=args.case, executor=args.executor,
                   model=args.model,
                   skill_root=str(args.skill_root.resolve()), skill_sha256=sha(args.skill_root / "SKILL.md"),
                   build_entry_sha256=sha(args.skill_root / "scripts/office_agent.py"),
                   run_kind="CLI reproduction; each round freshly built from source with the supplied skill root",
                   font_dir=os.environ.get("PPT_FONT_DIR") or "system",
                   requests=requests, local_difference=local_diff, brand_difference=brand_diff, runs=runs,
                   hash_scope="Hashes identify these executions. ZIP metadata may differ after rebuild; semantic/XML comparisons describe edit isolation.",
                   visual_review="pending final per-page self review", converted_playback="not_run", native_playback="not_run")
    dump(work_root / "execution.json", receipt)
    if args.publish:
        for name in SOURCES:
            shutil.copy2(workspace / name, case_dir / name)
        shutil.copytree(snapshot, case_dir / "revisions/round-1-source", dirs_exist_ok=True)
        dump(case_dir / "revisions/execution.json", public_receipt(receipt, args.skill_root, args.output_root))
        for suffix in (".pptx", ".validation.json"):
            output = Path(CASES[args.case]).with_suffix(suffix)
            shutil.copy2(work_root / "round-2" / output, case_dir / output)
        shutil.copytree(work_root / "round-2/render", case_dir / "render", dirs_exist_ok=True)
        preview = case_dir / "preview"
        preview.mkdir(exist_ok=True)
        feature = {"grafana-observability": 2, "arduino-opta": 4, "aws-well-architected-review": 3}[args.case]
        for number in (1, feature, 8):
            shutil.copy2(work_root / "round-2/render" / f"slide-{number:02d}.png", preview / f"slide-{number:02d}.png")
    print(json.dumps(dict(case=args.case, final=str(work_root / "round-2" / CASES[args.case]),
                         local_difference=local_diff, brand_difference=brand_diff), ensure_ascii=False))


if __name__ == "__main__":
    main()
