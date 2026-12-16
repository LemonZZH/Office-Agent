import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from lxml import etree
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/office-agent/scripts"
sys.path.insert(0, str(SCRIPTS))
from init_workspace import create
from build_deck import build, sanitize_local_media_descriptions


class PortableWorkspaceTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Native Windows symlink permissions need separate acceptance.")
    def test_output_symlink_is_rejected_before_resolving_its_target(self):
        with tempfile.TemporaryDirectory(prefix="office output link ") as temporary:
            workspace = Path(temporary) / "workspace"
            create(workspace)
            outside = Path(temporary) / "unrelated.pptx"
            outside.write_bytes(b"unrelated content")
            output = workspace / "linked.pptx"
            output.symlink_to(outside)
            with self.assertRaises(ValueError):
                build(workspace, output)
            self.assertTrue(output.is_symlink())
            self.assertEqual(outside.read_bytes(), b"unrelated content")

    def test_source_paths_are_removed_without_changing_media_or_meaningful_alt_text(self):
        with tempfile.TemporaryDirectory(prefix="office metadata ") as temporary:
            deck = Path(temporary) / "output.pptx"
            ns = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
            root = etree.Element(ns + "sld", nsmap={"p": ns[1:-1]})
            descriptions = ["/Users/private-user/client/image.svg", r"C:\Users\private-user\client\photo.png",
                            r"\\server\private-share\diagram.png", "file:///home/private-user/a%20b.png",
                            "设备接线示意图", "https://example.com/public.png"]
            for value in descriptions:
                etree.SubElement(root, ns + "cNvPr", descr=value)
            media, notes = b"unchanged image bytes", b"unchanged notes"
            with ZipFile(deck, "w") as archive:
                archive.writestr("ppt/slides/slide1.xml", etree.tostring(root))
                archive.writestr("ppt/media/image1.png", media)
                archive.writestr("ppt/notesSlides/notesSlide1.xml", notes)
            self.assertEqual(sanitize_local_media_descriptions(deck), 4)
            with ZipFile(deck) as archive:
                after = etree.fromstring(archive.read("ppt/slides/slide1.xml"))
                self.assertEqual([e.get("descr") for e in after],
                                 ["image.svg", "photo.png", "diagram.png", "a b.png", *descriptions[4:]])
                self.assertEqual(archive.read("ppt/media/image1.png"), media)
                self.assertEqual(archive.read("ppt/notesSlides/notesSlide1.xml"), notes)
            before = deck.read_bytes()
            self.assertEqual(sanitize_local_media_descriptions(deck), 0)
            self.assertEqual(deck.read_bytes(), before)

    def test_report_publication_failure_preserves_previous_deck_and_report(self):
        with tempfile.TemporaryDirectory(prefix="office publish ") as temporary:
            workspace = Path(temporary) / "workspace"
            create(workspace)
            output = workspace / "client.pptx"
            report = output.with_suffix(".validation.json")
            output.write_bytes(b"previous deck")
            report.mkdir()
            with self.assertRaises(ValueError):
                build(workspace, output)
            self.assertEqual(output.read_bytes(), b"previous deck")
            report.rmdir()
            report.write_bytes(b"previous report")
            import os
            real_replace = os.replace
            def fail_report(source, destination):
                if Path(source).name == "validation.json":
                    raise OSError("simulated report publication failure")
                return real_replace(source, destination)
            with patch("build_deck.os.replace", side_effect=fail_report):
                with self.assertRaises(OSError):
                    build(workspace, output)
            self.assertEqual(output.read_bytes(), b"previous deck")
            self.assertEqual(report.read_bytes(), b"previous report")

    def test_external_unicode_workspace_builds_without_repository_relative_imports(self):
        with tempfile.TemporaryDirectory(prefix="outside office ") as temporary:
            workspace = Path(temporary) / "中文 客户方案"
            create(workspace, 'A "quoted" 客户方案', "technical")
            output = workspace / "客户 演示.pptx"
            subprocess.run([sys.executable, str(SCRIPTS / "build_deck.py"), str(workspace),
                            "--out", str(output)], check=True, capture_output=True, cwd=temporary)
            prs = Presentation(output)
            self.assertEqual(len(prs.slides), 3)
            self.assertTrue(all(s.has_notes_slide for s in prs.slides))
            self.assertEqual(len({str(s.background.fill.fore_color.rgb) for s in prs.slides}), 1)
            report = json.loads(output.with_suffix(".validation.json").read_text())
            self.assertEqual(report["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertEqual(report["static_render"], "not_run")
            self.assertEqual(report["native_playback"], "not_run")
            self.assertEqual([r["content_effects"] > 0 for r in report["motion"]], [True, True, False])
            self.assertNotIn(temporary, json.dumps(report))
            before = (workspace / "build.js").read_bytes()
            with self.assertRaises(ValueError):
                create(workspace)
            self.assertEqual(before, (workspace / "build.js").read_bytes())


if __name__ == "__main__":
    unittest.main()
