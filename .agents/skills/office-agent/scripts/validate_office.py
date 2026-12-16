#!/usr/bin/env python3
"""Validate generated DOCX/XLSX structure and emit a common report."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile

from docx import Document
from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string
from pptx import Presentation

from office_common import base_report, write_json


CELL_REF = re.compile(r"(?<![A-Z0-9_])(?:(?:'([^']+)'|([^!+*/(),=]+))!)?\$?([A-Z]{1,3})\$?(\d+)")
CHART_REF = re.compile(r"(?:(?:'([^']+)'|([^!]+))!)?\$?([A-Z]{1,3})\$?(\d+)(?::\$?([A-Z]{1,3})\$?(\d+))?")
FORMULA_ERROR = re.compile(r"#(?:REF!|DIV/0!|VALUE!|NAME\?|NUM!|N/A|NULL!)")


def _formula_refs(formula: str):
    range_sheet = None
    for match in CELL_REF.finditer(formula or ""):
        sheet = match.group(1) or match.group(2)
        if sheet:
            sheet = sheet.strip()
            range_sheet = sheet
        elif formula[:match.start()].rstrip().endswith(":"):
            sheet = range_sheet
        else:
            range_sheet = None
        yield sheet, match.group(3), int(match.group(4))


def _chart_formula_refs(chart):
    for series in getattr(chart, "series", []):
        for attr in ("val", "cat", "xVal", "yVal"):
            source = getattr(series, attr, None)
            for ref_name in ("numRef", "strRef"):
                reference = getattr(source, ref_name, None) if source else None
                formula = getattr(reference, "f", None) if reference else None
                if formula:
                    yield formula


def _range_exists(workbook, formula: str) -> bool:
    match = CHART_REF.search(formula or "")
    if not match:
        return False
    sheet_name = (match.group(1) or match.group(2) or "").strip()
    sheet = workbook[sheet_name] if sheet_name in workbook.sheetnames else None
    if sheet is None:
        return False
    start_col, start_row = match.group(3), int(match.group(4))
    end_col = match.group(5) or start_col
    end_row = int(match.group(6) or start_row)
    return (start_row <= sheet.max_row and end_row <= sheet.max_row and start_row <= end_row
            and column_index_from_string(start_col) <= column_index_from_string(end_col)
            and column_index_from_string(end_col) <= sheet.max_column)


def _preserve_prior_layers(path: Path, report: dict) -> None:
    sidecar = path.with_suffix(".validation.json")
    if not sidecar.is_file():
        return
    try:
        prior = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if prior.get("sha256") != report.get("sha256"):
        return
    for key in ("static_render", "native_ui", "native_ui_details", "converted_playback", "native_playback", "recalculation"):
        if key in prior:
            report[key] = prior[key]


def validate(path: str | Path, kind: str = "auto") -> dict:
    path = Path(path).resolve()
    if kind == "auto": kind = {".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx"}.get(path.suffix.lower(), "")
    if kind not in {"pptx", "docx", "xlsx"}: raise ValueError("validate_office supports pptx, docx and xlsx")
    report = base_report(path, kind)
    _preserve_prior_layers(path, report)
    report["content"] = "passed"; report["external_links"] = "passed"
    issues = []
    if kind == "pptx":
        presentation = Presentation(path)
        report["slides"] = len(presentation.slides)
        sidecar = path.with_suffix(".validation.json")
        if sidecar.is_file():
            prior = json.loads(sidecar.read_text(encoding="utf-8"))
            report.update({key: prior[key] for key in ("motion", "style_consistency", "static_render", "converted_playback", "native_playback") if key in prior})
        report["content"] = "not_run"
        report["sources"] = "not_run"
        report["external_links"] = "not_run"
    elif kind == "docx":
        document = Document(path)
        headings = [p.style.name for p in document.paragraphs if p.text.strip() and p.style.name.startswith("Heading")]
        if not any(p.text.strip() for p in document.paragraphs): issues.append("DOCX contains no readable paragraphs")
        report["headings"] = len(headings); report["tables"] = len(document.tables); report["images"] = len(document.inline_shapes)
        with ZipFile(path) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", errors="ignore")
            unsafe = [name for name in archive.namelist() if name == "word/vbaProject.bin" or name.startswith("word/embeddings/")]
        if unsafe:
            report["external_links"] = "failed"; issues.extend([f"Unsafe embedded object: {name}" for name in unsafe])
        report["toc_field"] = "TOC" in xml
        report["placeholders"] = [text for text in (p.text for p in document.paragraphs) if text and any(token in text for token in ("TODO", "待补充", "占位"))]
        report["heading_levels"] = [int(style.rsplit(" ", 1)[-1]) for style in headings if style.rsplit(" ", 1)[-1].isdigit()]
        if any(next_level - level > 1 for level, next_level in zip(report["heading_levels"], report["heading_levels"][1:])):
            issues.append("DOCX heading levels skip a level")
        if report["placeholders"]:
            issues.append("DOCX contains placeholders")
        report["sources"] = "passed" if any("来源" in p.text for p in document.paragraphs) else "not_run"
    else:
        workbook = load_workbook(path, data_only=False, keep_links=False)
        cached = load_workbook(path, data_only=True, keep_links=False)
        with ZipFile(path) as archive:
            unsafe = [name for name in archive.namelist() if name.startswith("xl/externalLinks/") or name.startswith("xl/embeddings/") or name.endswith("vbaProject.bin")]
        if unsafe:
            report["external_links"] = "failed"; issues.extend([f"Unsafe workbook object: {name}" for name in unsafe])
        report["sheets"] = workbook.sheetnames; report["formulas"] = []
        graph = {}
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        refs = list(_formula_refs(cell.value))
                        item = {"sheet": sheet.title, "cell": cell.coordinate, "formula": cell.value, "references": refs, "cached_value": cached[sheet.title][cell.coordinate].value}
                        report["formulas"].append(item)
                        graph[(sheet.title, cell.coordinate)] = []
                        if FORMULA_ERROR.search(cell.value):
                            issues.append(f"Formula error token: {sheet.title}!{cell.coordinate}")
                        for ref_sheet, column, row_number in refs:
                            target_sheet_name = ref_sheet or sheet.title
                            target = workbook[target_sheet_name] if target_sheet_name in workbook.sheetnames else None
                            if target is None:
                                issues.append(f"Missing formula sheet: {sheet.title}!{cell.coordinate} -> {target_sheet_name}")
                                continue
                            if (row_number > target.max_row
                                    or column_index_from_string(column) > target.max_column):
                                issues.append(f"Missing formula cell: {sheet.title}!{cell.coordinate} -> {target_sheet_name}!{column}{row_number}")
                                continue
                            graph[(sheet.title, cell.coordinate)].append((target_sheet_name, column + str(row_number)))
            if sheet.auto_filter.ref and not sheet.freeze_panes: issues.append(f"{sheet.title}: filter exists without frozen header")
        visiting, visited, cycles = set(), set(), []
        def visit(node, path_nodes):
            if node in visiting:
                cycles.append(path_nodes[path_nodes.index(node):] + [node])
                return
            if node in visited:
                return
            visiting.add(node)
            for dependency in graph.get(node, []):
                visit(dependency, path_nodes + [dependency])
            visiting.remove(node)
            visited.add(node)
        for node in graph:
            visit(node, [node])
        report["circular_references"] = cycles
        if cycles:
            issues.append("Circular formula reference detected")
        report["charts"] = []
        for sheet in workbook.worksheets:
            for chart in sheet._charts:
                references = list(_chart_formula_refs(chart))
                chart_result = {"sheet": sheet.title, "type": type(chart).__name__, "references": references, "status": "passed"}
                if any(not _range_exists(workbook, reference) for reference in references):
                    chart_result["status"] = "failed"
                    issues.append(f"Missing chart range on {sheet.title}")
                report["charts"].append(chart_result)
        report["sources"] = "passed" if "来源与口径" in workbook.sheetnames else "not_run"
        report["recalculation"] = "passed" if all(item["cached_value"] is not None for item in report["formulas"]) else "not_run"
    if issues:
        report["structure"] = "failed"; report["issues"] = issues
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("artifact"); parser.add_argument("--type", default="auto"); parser.add_argument("--out")
    args = parser.parse_args(); result = validate(args.artifact, args.type); out = Path(args.out) if args.out else Path(args.artifact).with_suffix(".validation.json"); write_json(out, result); print(json.dumps(result, ensure_ascii=False, indent=2))
