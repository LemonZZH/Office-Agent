import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.chart.data import ChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/office-agent/scripts"
sys.path.insert(0, str(SCRIPTS))
import animate
import build_deck
import fix_svg_fallbacks
import make_bg
import make_motion
import qa_check


def presentation():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333333), Inches(7.5)
    return prs, prs.slides.add_slide(prs.slide_layouts[6])


def text(slide, name, y=2, x=1, value="Body"):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(4), Inches(0.6))
    shape.name = name
    shape.text = value
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            run.font.size = Pt(18)
    return shape


def chart(slide):
    data = ChartData()
    data.categories = ["A", "B"]
    data.add_series("Sales", [1, 2])
    shape = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(7), Inches(2),
                                   Inches(5), Inches(4), data)
    shape.name = "chart"
    return shape


def replace_part(path, member, data):
    buffer = io.BytesIO()
    with ZipFile(path) as archive, ZipFile(buffer, "w") as output:
        for entry in archive.infolist():
            output.writestr(entry, data if entry.filename == member else archive.read(entry.filename))
    path.write_bytes(buffer.getvalue())


def effect_starts(slide):
    result = []
    for node in slide._element.xpath("./p:timing//p:cTn[@presetID]"):
        start = 0
        for parent in [*node.iterancestors(qn("p:cTn")), node]:
            for cond in parent.findall(f"{qn('p:stCondLst')}/{qn('p:cond')}"):
                delay = cond.get("delay", "")
                if delay.isdigit():
                    start += int(delay)
        for sid in {target.get("spid") for target in node.iter(qn("p:spTgt"))}:
            result.append((int(sid), node.get("presetClass"), start))
    return result


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def apply(self, prs, effects, **options):
        path, spec = self.directory / "deck.pptx", self.directory / "anim.json"
        prs.save(path)
        spec.write_text(json.dumps({"slides": {"1": effects}, **options}))
        with contextlib.redirect_stdout(io.StringIO()):
            animate.apply(path, spec)
        return Presentation(path).slides[0]

    def test_chart_filter_keeps_mixed_targets_and_delays(self):
        prs, slide = presentation()
        first, last = text(slide, "first"), text(slide, "last", y=4)
        graph = chart(slide)
        result = self.apply(prs, [
            {"target": "first", "effect": "fade", "dur": 100},
            {"target": "chart", "effect": "wipe", "dir": "up"},
            {"target": "last", "effect": "fade", "delay": 50},
        ])
        starts = effect_starts(result)
        self.assertEqual({sid for sid, _kind, _start in starts}, {first.shape_id, last.shape_id})
        self.assertNotIn(graph.shape_id, [row[0] for row in starts])
        self.assertIn((last.shape_id, "entr", 150), starts)

    def test_chart_build_can_be_enabled_explicitly(self):
        prs, slide = presentation()
        graph = chart(slide)
        result = self.apply(prs, [{"target": "chart", "effect": "wipe", "dir": "up", "chart": "category"}],
                            animate_charts=True)
        self.assertIn(graph.shape_id, [row[0] for row in effect_starts(result)])
        self.assertTrue(result._element.xpath("./p:timing/p:bldLst/p:bldGraphic/p:bldSub/a:bldChart[@bld='category']"))

    def test_auto_respects_rows_offset_and_duration_budget(self):
        _prs, slide = presentation()
        text(slide, "top", y=2)
        text(slide, "bottom", y=5)
        with contextlib.redirect_stdout(io.StringIO()):
            result = animate.build_auto(slide, animate.shapes_of(slide), set(), {}, 1, t0=1500)
        first, second = result["items"]
        self.assertEqual(first[2], 1500)
        self.assertGreaterEqual(second[2], first[2] + first[0]["dur"])
        for i in range(40):
            text(slide, f"body-{i}", y=1.6 + i * 0.12)
        with contextlib.redirect_stdout(io.StringIO()):
            result = animate.build_auto(slide, animate.shapes_of(slide), set(), {}, 1)
        self.assertLessEqual(max(start + eff["dur"] for eff, _item, start in result["items"]), 3600)

    def test_auto_follows_named_effect_without_restarting(self):
        prs, slide = presentation()
        first = text(slide, "first")
        last = text(slide, "last", y=4)
        result = self.apply(prs, [{"target": "first", "effect": "fade", "dur": 800},
                                  {"target": "*", "effect": "auto"}])
        starts = effect_starts(result)
        self.assertIn((first.shape_id, "entr", 0), starts)
        self.assertIn((last.shape_id, "entr", 800), starts)

    def test_auto_enters_value_before_named_emphasis(self):
        prs, slide = presentation()
        value = text(slide, "value", value="71.9")
        value.text_frame.paragraphs[0].runs[0].font.size = Pt(48)
        result = self.apply(prs, [{"target": "*", "effect": "auto", "dur": 600},
                                  {"target": "value", "effect": "pulse", "dur": 300}])
        starts = effect_starts(result)
        self.assertIn((value.shape_id, "entr", 0), starts)
        emphasis = [t for sid, kind, t in starts if sid == value.shape_id and kind == "emph"]
        self.assertEqual(len(emphasis), 1)
        self.assertGreaterEqual(emphasis[0], 600)

    def test_after_previous_waits_for_long_simultaneous_effect(self):
        prs, slide = presentation()
        for name, y in [("a", 2), ("b", 3), ("c", 4)]:
            text(slide, name, y=y)
        result = self.apply(prs, [{"target": "a", "effect": "fade", "dur": 100},
                                  {"target": "b", "effect": "fade", "trigger": "withPrev", "dur": 700},
                                  {"target": "c", "effect": "fade", "dur": 100}])
        self.assertIn((4, "entr", 700), effect_starts(result))

    def test_named_card_and_content_enter_and_exit_together(self):
        prs, slide = presentation()
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1), Inches(2), Inches(5), Inches(2))
        card.name = "card"
        body = text(slide, "body", y=2.3, x=1.2)
        outside = text(slide, "outside", y=5)
        result = self.apply(prs, [{"target": "card", "effect": "fade", "dur": 400},
                                  {"target": "card", "effect": "fadeOut", "dur": 400}])
        starts = effect_starts(result)
        for sid in (card.shape_id, body.shape_id):
            self.assertIn((sid, "entr", 0), starts)
            self.assertIn((sid, "exit", 400), starts)
        self.assertNotIn(outside.shape_id, [row[0] for row in starts])

    def test_after_previous_waits_for_pulse_repeats_and_reverse(self):
        prs, slide = presentation()
        text(slide, "value")
        last = text(slide, "last", y=4)
        result = self.apply(prs, [{"target": "value", "effect": "pulse", "dur": 100, "repeat": 2},
                                  {"target": "last", "effect": "fade"}])
        self.assertIn((last.shape_id, "entr", 400), effect_starts(result))

    def test_auto_includes_container_once_and_ignores_glow(self):
        _prs, slide = presentation()
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1), Inches(2), Inches(5), Inches(3))
        text(slide, "one", y=2.3, x=1.2)
        text(slide, "two", y=3.3, x=1.2)
        with contextlib.redirect_stdout(io.StringIO()):
            result = animate.build_auto(slide, animate.shapes_of(slide), set(), {}, 1)
        ids = [item[1] for _eff, item, _start in result["items"]]
        self.assertEqual(ids.count(card.shape_id), 1)
        self.assertEqual(len(ids), 3)

    def test_filter_out_and_paragraph_targets_are_valid(self):
        prs, slide = presentation()
        shape = text(slide, "bullets", value="One\nTwo\nThree")
        result = self.apply(prs, [{"target": "bullets", "effect": "fade", "byPara": True, "trigger": "click"},
                                  {"target": "bullets", "effect": "checkerboard", "out": True}])
        ranges = result._element.xpath("./p:timing//p:spTgt/p:txEl/p:pRg")
        self.assertEqual({(p.get("st"), p.get("end")) for p in ranges}, {("0", "0"), ("1", "1"), ("2", "2")})
        self.assertFalse(result._element.xpath("./p:timing/p:tnLst//p:tgtEl/p:txEl"))
        exit_nodes = result._element.xpath("./p:timing//p:cTn[@presetClass='exit']")
        self.assertTrue(any(e.get("transition") == "out" for e in exit_nodes[0].iter(qn("p:animEffect"))))
        self.assertFalse(qa_check.check_timing(result, 1))

    def test_repeat_uses_ooxml_units_and_unique_time_ids(self):
        prs, slide = presentation()
        text(slide, "value")
        result = self.apply(prs, [{"target": "value", "effect": "pulse", "repeat": 2},
                                  {"target": "value", "effect": "move", "trigger": "ambient", "repeat": "indefinite"}])
        repeats = result._element.xpath("./p:timing//p:cTn/@repeatCount")
        self.assertIn("2000", repeats)
        self.assertIn("indefinite", repeats)
        self.assertFalse(qa_check.check_timing(result, 1))

    def test_missing_target_preserves_existing_presentation(self):
        prs, slide = presentation()
        text(slide, "existing")
        path, spec = self.directory / "deck.pptx", self.directory / "anim.json"
        prs.save(path)
        before = path.read_bytes()
        spec.write_text(json.dumps({"slides": {"1": [{"target": "missing", "effect": "fade"}]}}))
        with self.assertRaisesRegex(ValueError, "missing"):
            animate.apply(path, spec)
        self.assertEqual(path.read_bytes(), before)

    def image_deck(self):
        prs, slide = presentation()
        source = self.directory / "image.png"
        Image.new("RGBA", (32, 32), (200, 20, 40, 128)).save(source)
        picture = slide.shapes.add_picture(str(source), Inches(1), Inches(2), Inches(2), Inches(2))
        path = self.directory / "deck.pptx"
        prs.save(path)
        return path, source, picture

    def test_svg_fallback_is_real_png_and_keeps_other_parts(self):
        path, source, _picture = self.image_deck()
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32"><rect width="32" height="32" fill="red"/></svg>'
        source.with_suffix(".svg").write_bytes(svg)
        with ZipFile(path) as archive:
            media = next(name for name in archive.namelist() if name.endswith(".png"))
            slide_before = archive.read("ppt/slides/slide1.xml")
        replace_part(path, media, svg)
        self.assertTrue(any("媒体无效" in issue for issue in qa_check.check(path)))
        self.assertEqual(fix_svg_fallbacks.repair(path, self.directory), 1)
        with ZipFile(path) as archive:
            self.assertTrue(archive.read(media).startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(archive.read("ppt/slides/slide1.xml"), slide_before)
        self.assertFalse(qa_check.check(path))

    def test_missing_svg_companion_fails_without_changing_file(self):
        path, source, _picture = self.image_deck()
        source.unlink()
        with ZipFile(path) as archive:
            media = next(name for name in archive.namelist() if name.endswith(".png"))
        replace_part(path, media, b'<svg xmlns="http://www.w3.org/2000/svg"/>')
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            fix_svg_fallbacks.repair(path, self.directory)
        self.assertEqual(before, path.read_bytes())

    def test_qa_checks_picture_chart_and_table_content(self):
        path, _source, _picture = self.image_deck()
        prs = Presentation(path)
        slide = prs.slides[0]
        slide.shapes[0].left = Inches(13)
        graph = chart(slide)
        graph.left = Inches(12)
        table = slide.shapes.add_table(1, 1, Inches(1), Inches(1), Inches(3), Inches(1)).table
        table.cell(0, 0).text = "TODO"
        prs.save(path)
        issues = qa_check.check(path)
        self.assertEqual(sum("越界" in issue for issue in issues), 2)
        self.assertTrue(any("表格占位符" in issue for issue in issues))

    def test_qa_uses_group_transform_for_picture_bounds(self):
        prs, slide = presentation()
        image = self.directory / "picture.png"
        Image.new("RGB", (20, 20), "red").save(image)
        group = slide.shapes.add_group_shape()
        group.shapes.add_picture(str(image), Inches(10), Inches(2), Inches(2), Inches(2))
        group.left = Inches(1)
        path = self.directory / "group.pptx"
        prs.save(path)
        self.assertFalse(qa_check.check(path))
        group.left = Inches(13)
        prs.save(path)
        self.assertTrue(any("越界" in issue for issue in qa_check.check(path)))

    def test_qa_uses_table_grid_when_shape_dimensions_are_stale(self):
        prs, slide = presentation()
        shape = slide.shapes.add_table(2, 2, Inches(10), Inches(5), Inches(2), Inches(1))
        path = self.directory / "table.pptx"
        prs.save(path)
        self.assertFalse(qa_check.check(path))
        for column in shape.table.columns:
            column.width = Inches(2)
        shape.width = Inches(2)  # Reproduce the stale graphicFrame width.
        prs.save(path)
        self.assertTrue(any("越界" in issue for issue in qa_check.check(path)))
        for column in shape.table.columns:
            column.width = Inches(1)
        for row in shape.table.rows:
            row.height = Inches(1.5)
        shape.height = Inches(1)  # Reproduce the stale graphicFrame height.
        prs.save(path)
        self.assertTrue(any("越界" in issue for issue in qa_check.check(path)))

    def test_qa_rejects_invalid_animation_references_and_repeat(self):
        prs, slide = presentation()
        text(slide, "value")
        result = self.apply(prs, [{"target": "value", "effect": "pulse", "repeat": 2}])
        result._element.xpath("./p:timing//p:spTgt")[0].set("spid", "999")
        result._element.xpath("./p:timing//p:cTn[@repeatCount]")[0].set("repeatCount", "2x")
        issues = qa_check.check_timing(result, 1)
        self.assertTrue(any("999" in issue for issue in issues))
        self.assertTrue(any("repeatCount" in issue for issue in issues))

    def test_theme_extraction_handles_black_gray_and_color_images(self):
        for name, color in [("black", (0, 0, 0)), ("gray", (32, 32, 32)), ("white", (255, 255, 255))]:
            with self.subTest(name=name):
                image = Image.new("RGB", (320, 180), color)
                if name == "gray":
                    ImageDraw.Draw(image).rectangle((70, 60, 250, 120), fill=(230, 230, 230))
                source = self.directory / (name + ".png")
                image.save(source)
                output = self.directory / (name + ".js")
                subprocess.run([sys.executable, str(SCRIPTS / "theme_from_image.py"), str(source), "--out", str(output)],
                               check=True, capture_output=True)
                tokens = json.loads(subprocess.check_output(["node", "-e", "console.log(JSON.stringify(require(process.argv[1])))", str(output)], text=True))
                self.assertEqual(len(tokens["PRIMARY"]), 6)
                self.assertEqual(len(tokens["ACCENT"]), 6)
                self.assertEqual(tokens["BG"], "".join(f"{c:02X}" for c in color))
        subprocess.run([sys.executable, str(SCRIPTS / "theme_from_image.py"),
                        str(ROOT / "examples/style-from-image/reference-poster.jpg")], check=True, capture_output=True)

    def test_still_and_motion_glows_have_fully_transparent_edges(self):
        masks = [make_bg.radial_alpha((256, 256)),
                 make_motion.orb_layer((256, 256), (200, 100, 50), .4).getchannel("A")]
        for mask in masks:
            with self.subTest(mode=mask.getextrema()):
                for box in [(0, 0, 256, 1), (0, 255, 256, 256),
                            (0, 0, 1, 256), (255, 0, 256, 256)]:
                    self.assertEqual(mask.crop(box).getextrema(), (0, 0))
                self.assertGreater(mask.getpixel((128, 128)), 90)

    def test_background_roles_are_distinct_and_repeatable(self):
        for name in ("quarterly-report", "pitch-lingxi", "premium-st2"):
            theme = make_bg.load_theme(ROOT / "examples" / name / "theme.js")
            with self.subTest(style=theme["BACKGROUND_STYLE"]):
                assets = [make_bg.background(theme, role, size=(480, 270))
                          for role in ("cover", "dark", "light", "end")]
                self.assertEqual(len({image.tobytes() for image, _svg in assets}), 4)
                image, svg = make_bg.background(theme, "cover", size=(480, 270))
                self.assertEqual((image.tobytes(), svg), (assets[0][0].tobytes(), assets[0][1]))

    def test_auto_ignores_background_and_ambient_glow_images(self):
        _prs, slide = presentation()
        source = self.directory / "glow.png"
        Image.new("RGBA", (32, 32), (30, 80, 160, 20)).save(source)
        ids = []
        for name in ("decor-bg", "amb-orb-1", "product-photo"):
            shape = slide.shapes.add_picture(str(source), Inches(1), Inches(2), Inches(2), Inches(2))
            shape.name = name
            ids.append(shape.shape_id)
        roles = animate.classify(slide, animate.shapes_of(slide))
        self.assertEqual([roles[sid] for sid in ids], ["static", "static", "focal"])

    def test_auto_keeps_named_chrome_static_between_font_heuristics(self):
        _prs, slide = presentation()
        chrome = [text(slide, name, y=.4, value=name)
                  for name in ("brand", "eyebrow", "page-number")]
        for shape in chrome:
            shape.text_frame.paragraphs[0].runs[0].font.size = Pt(17)
        body = text(slide, "body", y=2)
        result = animate.build_auto(slide, animate.shapes_of(slide), set(), {}, 1)
        targets = {item[1] for _eff, item, _start in result["items"]}
        self.assertEqual(targets, {body.shape_id})

    def test_public_build_supports_caller_relative_theme_and_precise_edit(self):
        # Keep the normal two-level workspace layout so the public build is exercised unchanged.
        with tempfile.TemporaryDirectory(prefix=".test-", dir=ROOT) as temporary:
            parent = Path(temporary)
            workspace = parent / "report"
            workspace.mkdir()
            for source in (ROOT / "examples/quarterly-report").glob("*.js"):
                shutil.copy2(source, workspace / source.name)
            env = dict(os.environ, PYTHON=sys.executable)
            outputs = []
            for theme, name in [("theme.js", "base.pptx"), ("theme-dark.js", "dark.pptx")]:
                env.update(THEME="report/" + theme, OUT=name)
                subprocess.run(["node", str(workspace / "build.js")], cwd=parent, env=env, check=True, capture_output=True)
                outputs.append(parent / name)
            self.assertEqual(len(Presentation(outputs[0]).slides), 11)
            self.assertEqual(str(Presentation(outputs[0]).slides[1].background.fill.fore_color.rgb), "F6F8FB")
            self.assertEqual(str(Presentation(outputs[1]).slides[1].background.fill.fore_color.rgb), "0B1B33")
            for output in outputs:
                self.assertFalse(qa_check.check(output))
            script = workspace / "build.js"
            source = script.read_text()
            self.assertIn('bigNum(s, "4.8 天"', source)
            script.write_text(source.replace('bigNum(s, "4.8 天"', 'bigNum(s, "4.9 天"'))
            env.update(THEME="report/theme.js", OUT="edited.pptx")
            subprocess.run(["node", str(script)], cwd=parent, env=env, check=True, capture_output=True)
            with ZipFile(outputs[0]) as before, ZipFile(parent / "edited.pptx") as after:
                changed = [i for i in range(1, 12) if before.read(f"ppt/slides/slide{i}.xml") != after.read(f"ppt/slides/slide{i}.xml")]
            self.assertEqual(changed, [6])

    def test_pipeline_qa_failure_keeps_previous_deliverable(self):
        with tempfile.TemporaryDirectory(prefix=".test-", dir=ROOT) as temporary:
            workspace = Path(temporary) / "broken"
            workspace.mkdir()
            shutil.copy2(ROOT / "examples/quarterly-report/theme.js", workspace / "theme.js")
            (workspace / "build.js").write_text('''
const PptxGenJS = require("pptxgenjs");
const {writeDeck} = require("../../.agents/skills/office-agent/scripts/deck_workspace.js")(__dirname, "deck.pptx");
const p = new PptxGenJS(); p.layout = "LAYOUT_WIDE";
p.addSlide().addText("outside", {x:14, y:2, w:2, h:1});
writeDeck(p).catch(error => { console.error(error); process.exitCode = 1; });
''')
            (workspace / "anim.json").write_text(json.dumps({"static_reason": "静态 QA 回归夹具"}))
            output = workspace / "deck.pptx"
            prs, _slide = presentation()
            prs.save(output)
            before = output.read_bytes()
            result = subprocess.run([sys.executable, str(SCRIPTS / "build_deck.py"), str(workspace),
                                     "--out", str(output)], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(output.read_bytes(), before)
            self.assertFalse(list(workspace.glob(".build-*")))

    def test_pipeline_rejects_missing_or_incomplete_motion_before_replacing_output(self):
        with tempfile.TemporaryDirectory(prefix=".test-", dir=ROOT) as temporary:
            workspace = Path(temporary) / "motion"
            workspace.mkdir()
            (workspace / "theme.js").write_text('module.exports = {BACKGROUND_STYLE:"solid"};')
            (workspace / "build.js").write_text('''
const PptxGenJS = require("pptxgenjs");
const {writeDeck} = require("../../.agents/skills/office-agent/scripts/deck_workspace.js")(__dirname, "deck.pptx");
const p = new PptxGenJS(); p.layout = "LAYOUT_WIDE";
for (let i=0; i<2; i++) {
  const s = p.addSlide();
  s.addText("Body", {objectName:"body",x:1,y:2,w:4,h:.6,fontSize:18});
  s.addText("Decoration", {objectName:"decor-label",x:1,y:4,w:4,h:.6,fontSize:18});
}
writeDeck(p).catch(error => { console.error(error); process.exitCode = 1; });
''')
            output = workspace / "deck.pptx"
            old, _slide = presentation()
            old.save(output)
            before = output.read_bytes()
            command = [sys.executable, str(SCRIPTS / "build_deck.py"), str(workspace), "--out", str(output)]
            specs = [None, {"transition": {"type": "fade"}},
                     {"slides": {"1": [{"target": "body", "effect": "fade"}]}},
                     {"slides": {str(n): [{"target": "decor-label", "effect": "fade"}]
                                 for n in (1, 2)}}]
            for spec in specs:
                with self.subTest(spec=spec):
                    if spec is not None:
                        (workspace / "anim.json").write_text(json.dumps(spec))
                    result = subprocess.run(command, capture_output=True)
                    self.assertNotEqual(result.returncode, 0, result.stdout.decode())
                    self.assertIn("动效", result.stderr.decode())
                    self.assertEqual(output.read_bytes(), before)
                    self.assertFalse(list(workspace.glob(".build-*")))
            spec = {"slides": {"1": [{"target": "body", "effect": "fade"}]},
                    "static_slides": {"2": "收束页保留完整画面"}}
            (workspace / "anim.json").write_text(json.dumps(spec))
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            slides = Presentation(output).slides
            self.assertTrue(slides[0]._element.xpath("./p:timing"))
            self.assertFalse(slides[1]._element.xpath("./p:timing"))
            self.assertNotEqual(output.read_bytes(), before)

    def test_motion_gate_supports_explicit_static_and_checks_exception_reasons(self):
        prs, slide = presentation()
        text(slide, "body")
        path = self.directory / "static.pptx"
        prs.save(path)
        report = build_deck.check_motion(path, {"static_reason": "用户要求静态讲义"})
        self.assertEqual(report[0]["content_effects"], 0)
        self.assertEqual(report[0]["static_reason"], "用户要求静态讲义")
        for spec in ({"static_reason": " "}, {"static_slides": {"1": ""}},
                     {"static_slides": {"2": "不存在的页面"}},
                     {"slides": {"2": []}, "static_reason": "用户要求静态讲义"}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                build_deck.check_motion(path, spec)
        config = self.directory / "anim.json"
        config.write_text(json.dumps({"slides": {"1": [{"target": "body", "effect": "fade"}]}}))
        with contextlib.redirect_stdout(io.StringIO()):
            animate.apply(path, config)
        for spec in ({"static_reason": "用户要求静态讲义"}, {"static_slides": {"1": "静态结尾"}}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                build_deck.check_motion(path, spec)


if __name__ == "__main__":
    unittest.main()
