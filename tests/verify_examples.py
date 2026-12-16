"""Rebuild the public examples and optional local workspaces through the real pipeline."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills/office-agent/scripts"))
from build_deck import build, check_motion, check_style_consistency


def cases(include_local):
    examples = ROOT / "examples"
    rows = [
        ("quarterly-report", examples / "quarterly-report", None, "Q3经营汇报-智能喂食器业务.pptx", 11, 3),
        ("pitch-lingxi", examples / "pitch-lingxi", None, "灵犀会议机-天使轮路演.pptx", 12, 1),
        ("premium-st2", examples / "premium-st2", None, "星尘ST2-发布会.pptx", 10, 0),
        ("effects-showcase", examples / "effects-showcase", None, "动效能力演示.pptx", 9, 2),
    ]
    result = [(name, workspace, theme, workspace / filename, count, charts) for name, workspace, theme, filename, count, charts in rows]
    report = examples / "quarterly-report"
    for skin, label in [("dark", "深空蓝金"), ("gold", "曜石金")]:
        result.append(("quarterly-" + skin, report, report / f"theme-{skin}.js",
                       report / "skins" / skin / f"Q3经营汇报-{label}.pptx", 11, 3))
    result.append(("quarterly-solid", report, report / "theme-solid.js",
                   report / "skins/solid/Q3经营汇报-原生浅底.pptx", 11, 3))
    reference = examples / "style-from-image"
    result.append(("style-from-image", report, reference / "theme-from-ref.js",
                   reference / "Q3经营汇报-深海季风参考.pptx", 11, 3))
    # Finish the public builds with the default theme so checked-in assets match theme.js.
    result.append(result.pop(0))
    friendly = examples / "friendly-product"
    result.extend([
        ("friendly-sage", friendly, None, friendly / "亲和型产品介绍-暖米绿模板.pptx", 6, 0),
        ("friendly-apricot", friendly, friendly / "theme-apricot.js",
         friendly / "skins/apricot/亲和型产品介绍-奶油杏橙模板.pptx", 6, 0),
        ("friendly-teal", friendly, friendly / "theme-teal.js",
         friendly / "skins/teal/亲和型产品介绍-柔和青绿模板.pptx", 6, 0),
    ])
    customers = examples / "customer-solutions"
    for case, filename in [("grafana-observability", "Grafana-客户观测方案.pptx"),
                           ("arduino-opta", "Arduino-Opta-工业控制方案.pptx"),
                           ("aws-well-architected-review", "AWS-Well-Architected-Review-服务方案.pptx")]:
        workspace = customers / case
        result.append((case, workspace, None, workspace / filename, 10, 0))
    if include_local:
        for name, _workspace, _theme, filename, count, charts in rows:
            workspace = ROOT / "decks" / name
            if workspace.is_dir():
                result.append(("local-" + name, workspace, None, workspace / filename, count, charts))
    return result


def publish_previews(name, workspace, output, render_dir):
    selections = {"quarterly-report": [1, 4, 5], "pitch-lingxi": [1, 4, 7],
                  "premium-st2": [1, 5, 7], "effects-showcase": [1, 2, 3, 5, 9],
                  "friendly-sage": [1, 4, 5]}
    if workspace.parent.name == "customer-solutions":
        selections[name] = [1, 5, 8]
    if name.startswith("local-"):
        return
    destination = workspace / "preview" if name in selections else output.parent
    destination.mkdir(parents=True, exist_ok=True)
    for page in selections.get(name, [1, 4]):
        source = next(p for p in render_dir.glob("slide-*.png") if int(p.stem.split("-")[-1]) == page)
        filename = f"slide-{page}.png" if name == "effects-showcase" else f"slide-{page:02}.png"
        shutil.copy2(source, destination / filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--include-local", action="store_true")
    parser.add_argument("--case", action="append", help="Rebuild only this named case; may be repeated.")
    parser.add_argument("--report", type=Path, help="Write a separate result file for a targeted recheck.")
    args = parser.parse_args()
    evidence = ROOT / ".verification"
    evidence.mkdir(exist_ok=True)
    selected = cases(args.include_local)
    if args.case:
        unknown = set(args.case) - {row[0] for row in selected}
        if unknown:
            parser.error("unknown case: " + ", ".join(sorted(unknown)))
        selected = [row for row in selected if row[0] in args.case]
    result_file = args.report or evidence / "results.json"
    result_file.parent.mkdir(parents=True, exist_ok=True)
    if any(row[0] == "style-from-image" for row in selected):
        subprocess.run([sys.executable, str(ROOT / ".agents/skills/office-agent/scripts/theme_from_image.py"),
                        "examples/style-from-image/reference-poster.jpg", "--out",
                        "examples/style-from-image/theme-from-ref.js"], cwd=ROOT, check=True)
    results = []
    for name, workspace, theme, output, count, charts in selected:
        print(f"\n[{name}]", flush=True)
        record = {"name": name, "output": str(output), "expected_slides": count}
        try:
            render_dir = output.parent / "render" / output.stem
            build(workspace, output, theme, args.render, render_dir)
            prs = Presentation(output)
            actual_charts = sum(shape.has_chart for slide in prs.slides for shape in slide.shapes)
            assert len(prs.slides) == count, f"slide count: {len(prs.slides)} != {count}"
            assert actual_charts == charts, f"native chart count: {actual_charts} != {charts}"
            style = check_style_consistency(output)
            backgrounds = {style["background_color"]}
            for slide in prs.slides:
                for shape in slide.shapes:
                    if shape.has_chart:
                        for area in ("./c:spPr", "./c:chart/c:plotArea/c:spPr"):
                            assert shape.chart._chartSpace.xpath(
                                area + "/a:noFill | " + area + "/a:solidFill/*/a:alpha[@val='0']"
                            ), "opaque chart background obscures the slide surface"
                        slices = shape.chart._chartSpace.xpath(
                            ".//c:doughnutChart/c:ser/c:dPt/c:spPr/a:solidFill/a:srgbClr"
                        )
                        colors = [color.get("val") for color in slices]
                        assert len(colors) == len(set(colors)), "doughnut categories use duplicate colors"
            assert all(slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip()
                       for slide in prs.slides), "speaker notes missing"
            if workspace.parent.name == "customer-solutions":
                material = json.loads((workspace / "source.json").read_text())
                story = json.loads((workspace / "content.json").read_text())
                claims = {item["id"]: item for item in material["claims"]}
                sources = {item["id"]: item for item in material["sources"]}
                assert len(story["pages"]) == len(prs.slides), "source plan page count mismatch"
                for slide, page in zip(prs.slides, story["pages"]):
                    notes = slide.notes_slide.notes_text_frame.text
                    for claim_id in page["claims"]:
                        assert claim_id in claims and claim_id in notes, f"missing claim mapping: {claim_id}"
                        for source_id in claims[claim_id]["source_ids"]:
                            assert source_id in sources and sources[source_id]["url"] in notes, f"missing source: {source_id}"
                record["source_mapping"] = "passed (references only; not an automated fact check)"
            motion = check_motion(output, json.loads((workspace / "anim.json").read_text()))
            record.update(slides=len(prs.slides), native_charts=actual_charts,
                          background_color=next(iter(backgrounds)), uniform_background=True,
                          style_consistency=style,
                          animated_slides=sum(bool(s._element.xpath("./p:timing")) for s in prs.slides),
                          transitions=sum(bool(s._element.xpath("./p:transition")) for s in prs.slides),
                          motion_coverage=motion,
                          sha256=hashlib.sha256(output.read_bytes()).hexdigest())
            if args.render:
                pages = list(render_dir.glob("slide-*.png"))
                assert len(pages) == count, f"render count: {len(pages)} != {count}"
                record["render_dir"] = str(render_dir)
                record["rendered_pages"] = len(pages)
                publish_previews(name, workspace, output, render_dir)
            record["status"] = "pass"
        except Exception as exc:
            record.update(status="fail", error=str(exc))
            print(f"FAILED: {exc}", file=sys.stderr, flush=True)
        results.append(record)
        result_file.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(json.dumps([{k: r[k] for k in ("name", "status", "slides", "rendered_pages") if k in r}
                      for r in results], ensure_ascii=False, indent=2))
    return int(any(r["status"] != "pass" for r in results))


if __name__ == "__main__":
    sys.exit(main())
