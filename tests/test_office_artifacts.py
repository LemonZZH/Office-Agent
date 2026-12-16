"""Regression coverage for the unified DOCX/XLSX artifact pipeline."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

from lxml import etree as ET

from openpyxl import Workbook, load_workbook
from docx import Document

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/office-agent/scripts"
sys.path.insert(0, str(SCRIPTS))


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


init_office = load("init_office")
build_docx = load("build_docx")
build_xlsx = load("build_xlsx")
validate_office = load("validate_office")
ingest_docx = load("ingest_docx")
ingest_xlsx = load("ingest_xlsx")


class OfficeArtifactTests(unittest.TestCase):
    def test_docx_workspace_builds_editable_report_with_sources_and_toc(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "报告工作区"
            init_office.create_docx(workspace, "测试报告")
            spec = json.loads((workspace / "document.json").read_text())
            spec["sources"] = [{"id": "S1", "label": "fixture source"}]
            (workspace / "document.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            output = build_docx.build(workspace)
            document = Document(output)
            self.assertTrue(any(p.style.name == "Heading 1" for p in document.paragraphs))
            self.assertEqual(len(document.tables), 1)
            report = validate_office.validate(output)
            self.assertEqual(report["structure"], "passed")
            self.assertTrue(report["toc_field"])
            self.assertEqual(report["sources"], "passed")

    def test_docx_fields_are_wrapped_in_runs_for_word_compatibility(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "字段工作区"
            init_office.create_docx(workspace, "字段测试")
            output = build_docx.build(workspace)
            with ZipFile(output) as archive:
                root = ET.fromstring(archive.read("word/document.xml"))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            field_nodes = root.findall(".//w:fldChar", ns)
            self.assertGreaterEqual(len(field_nodes), 3)
            self.assertTrue(all(node.getparent().tag.endswith("}r") for node in field_nodes))

    def test_xlsx_workspace_builds_cross_sheet_formulas_chart_and_filters(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "分析工作区"
            init_office.create_xlsx(workspace, "测试分析")
            output = build_xlsx.build(workspace)
            workbook = load_workbook(output, data_only=False)
            self.assertIn("汇总", workbook.sheetnames)
            self.assertEqual(workbook["数据"].freeze_panes, "A2")
            self.assertEqual(workbook["数据"].auto_filter.ref, "A1:C3")
            self.assertTrue(workbook["汇总"]["B2"].value.startswith("=SUM(数据!"))
            report = validate_office.validate(output)
            self.assertEqual(report["structure"], "passed")
            self.assertEqual(len(report["formulas"]), 1)
            self.assertEqual(report["sources"], "passed")

    def test_validate_preserves_same_hash_render_and_native_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "验证保留"
            init_office.create_docx(workspace, "验证保留")
            output = build_docx.build(workspace)
            report_path = output.with_suffix(".validation.json")
            report = json.loads(report_path.read_text())
            report.update({
                "static_render": "passed",
                "native_ui": "passed_representative_flow",
                "native_ui_details": {"application": "fixture", "status": "passed"},
            })
            report_path.write_text(json.dumps(report), encoding="utf-8")
            refreshed = validate_office.validate(output)
            self.assertEqual(refreshed["static_render"], "passed")
            self.assertEqual(refreshed["native_ui"], "passed_representative_flow")
            self.assertEqual(refreshed["native_ui_details"]["application"], "fixture")

    def test_validate_discards_stale_evidence_after_hash_change(self):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "验证失效"
            init_office.create_docx(workspace, "验证失效")
            output = build_docx.build(workspace)
            report_path = output.with_suffix(".validation.json")
            report = json.loads(report_path.read_text())
            report.update({
                "sha256": "stale-hash",
                "static_render": "passed",
                "native_ui": "passed_representative_flow",
            })
            report_path.write_text(json.dumps(report), encoding="utf-8")
            refreshed = validate_office.validate(output)
            self.assertEqual(refreshed["static_render"], "not_run")
            self.assertEqual(refreshed["native_ui"], "not_run")

    def test_xlsx_validation_reports_missing_formula_sheets_and_cycles(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "broken.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "汇总"
            sheet["A1"] = "=缺失!A1"
            sheet["B1"] = "=C1"
            sheet["C1"] = "=B1"
            workbook.create_sheet("来源与口径")
            workbook.save(path)
            report = validate_office.validate(path)
            self.assertEqual(report["structure"], "failed")
            self.assertTrue(any("Missing formula sheet" in issue for issue in report["issues"]))
            self.assertTrue(report["circular_references"])

    def test_xlsx_validation_reports_formula_cells_outside_sheet_bounds(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "out-of-bounds.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "汇总"
            sheet["A1"] = "已知值"
            sheet["B1"] = "=D99"
            workbook.create_sheet("来源与口径")
            workbook.save(path)
            report = validate_office.validate(path)
            self.assertEqual(report["structure"], "failed")
            self.assertTrue(any("Missing formula cell" in issue for issue in report["issues"]))

    def test_xlsx_formula_references_keep_unqualified_cells_on_current_sheet(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "mixed-references.xlsx"
            workbook = Workbook()
            summary = workbook.active
            summary.title = "汇总"
            summary["A1"] = "本页"
            summary["B1"] = "=数据!A1+A1"
            data = workbook.create_sheet("数据")
            data["A1"] = 10
            workbook.create_sheet("来源与口径")
            workbook.save(path)
            report = validate_office.validate(path)
            refs = report["formulas"][0]["references"]
            self.assertEqual(refs, [("数据", "A", 1), (None, "A", 1)])
            self.assertEqual(report["structure"], "passed")

    def test_cli_name_and_artifact_detection_are_unified(self):
        common = load("office_common")
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp) / "工作区"
            init_office.create_docx(workspace)
            self.assertEqual(common.artifact_type(workspace), "docx")
            decision = json.loads((workspace / "decision-record.json").read_text())
            self.assertEqual(decision["artifact_type"], "docx")
            self.assertEqual(decision["applied_memory_event_ids"], [])
            (workspace / "artifact.json").write_text(json.dumps({"artifact_type": "xlsx"}), encoding="utf-8")
            self.assertEqual(common.artifact_type(workspace), "xlsx")

    def test_source_ingestion_rejects_macros_and_external_workbook_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            unsafe_docx = root / "unsafe.docx"
            with ZipFile(unsafe_docx, "w") as archive:
                archive.writestr("word/vbaProject.bin", b"macro")
            with self.assertRaises(ValueError):
                ingest_docx.ingest(unsafe_docx, root / "docx-source")
            unsafe_xlsx = root / "unsafe.xlsx"
            with ZipFile(unsafe_xlsx, "w") as archive:
                archive.writestr("xl/externalLinks/externalLink1.xml", b"external")
            with self.assertRaises(ValueError):
                ingest_xlsx.ingest(unsafe_xlsx, root / "xlsx-source")


if __name__ == "__main__":
    unittest.main()
