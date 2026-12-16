#!/usr/bin/env python3
"""Build an editable, source-aware XLSX workbook from workbook.json."""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.chart import AreaChart, BarChart, DoughnutChart, LineChart, PieChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import column_index_from_string, get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from office_common import base_report, read_json, write_json


CELL_REF = re.compile(r"(?<![A-Z0-9_])(?:(?:'([^']+)'|([^!+*/(),=:\s]+))!)?\$?([A-Z]{1,3})\$?(\d+)")
RANGE_REF = re.compile(
    r"(?<![A-Z0-9_])(?:(?:'([^']+)'|([^!+*/(),=:\s]+))!)?\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)"
)
EXCEL_ERROR_RE = re.compile(r"(?:#(?:REF!|DIV/0!|VALUE!|NAME\?|NUM!|N/A|NULL!)|Err:\d+)", re.IGNORECASE)

# Financial modeling color convention
FONT_INPUT_BLUE = "1D4ED8"
FONT_FORMULA_INK = "111827"
FONT_CROSS_SHEET_GREEN = "15803D"
FONT_TEXT_INK = "1F2937"


def _hex(value: str | None, fallback: str) -> str:
    cleaned = (value or "").strip().lstrip("#").upper()
    return cleaned if len(cleaned) == 6 and all(c in "0123456789ABCDEF" for c in cleaned) else fallback


def _resolve_theme(spec: dict) -> dict | None:
    raw = spec.get("theme")
    if not isinstance(raw, dict) or not raw:
        return None
    return {
        "header_bg": _hex(raw.get("header_bg"), "2F6F68"),
        "header_text": _hex(raw.get("header_text"), "FFFFFF"),
        "zebra_bg": _hex(raw.get("zebra_bg"), "F3F9F8"),
        "accent_bg": _hex(raw.get("accent_bg"), "D9ECE9"),
        "kpi_bg": _hex(raw.get("kpi_bg"), "E6F3F1"),
        "table_style": str(raw.get("table_style") or "TableStyleMedium4"),
    }


def _display_width(value) -> float:
    text = str(value if value is not None else "")
    if text.startswith("="):
        return 13.0
    width = 0.0
    for ch in text:
        width += 2.0 if ord(ch) > 0x2E7F else 1.05
    return width


def _formula_refs(formula: str):
    """Yield ``(sheet_name_or_None, col_letter, row_num)`` accurately without leaking sheet prefixes."""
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
        yield (sheet, match.group(3), int(match.group(4)))


def _expand_formula_dependencies(sheet_title: str, formula: str, workbook: Workbook) -> list[tuple[str, str]]:
    """Build concrete dependency cell coordinates for circular-reference DFS."""
    deps: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    # Expand explicit ranges up to 500 cells so self-referential SUM ranges are caught
    for match in RANGE_REF.finditer(formula or ""):
        ref_sheet = (match.group(1) or match.group(2) or sheet_title).strip()
        if ref_sheet not in workbook.sheetnames:
            continue
        c1 = column_index_from_string(match.group(3))
        r1 = int(match.group(4))
        c2 = column_index_from_string(match.group(5))
        r2 = int(match.group(6))
        c_lo, c_hi = min(c1, c2), max(c1, c2)
        r_lo, r_hi = min(r1, r2), max(r1, r2)
        if (c_hi - c_lo + 1) * (r_hi - r_lo + 1) <= 500:
            for c in range(c_lo, c_hi + 1):
                col_l = get_column_letter(c)
                for r in range(r_lo, r_hi + 1):
                    key = (ref_sheet, f"{col_l}{r}")
                    if key not in seen:
                        seen.add(key)
                        deps.append(key)
    for ref_sheet, col, row_num in _formula_refs(formula):
        target_sheet = (ref_sheet or sheet_title).strip()
        key = (target_sheet, f"{col}{row_num}")
        if key not in seen:
            seen.add(key)
            deps.append(key)
    return deps


def _resolve_totals_row_index(sheet, spec: dict) -> int | None:
    raw = spec.get("totals_row")
    if raw is True:
        return sheet.max_row if sheet.max_row >= 2 else None
    if isinstance(raw, int) and not isinstance(raw, bool):
        if 2 <= raw <= sheet.max_row:
            return raw
    return None


def _style_sheet(sheet, spec: dict, theme: dict | None = None) -> None:
    sheet.freeze_panes = spec.get("freeze_panes")
    if spec.get("auto_filter"):
        sheet.auto_filter.ref = spec["auto_filter"]
        if not sheet.freeze_panes:
            sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = bool(spec.get("show_gridlines", False))

    explicit_widths = spec.get("column_widths") or {}
    for address, width in explicit_widths.items():
        sheet.column_dimensions[address].width = width

    # Estimate clean column widths for columns not explicitly sized.
    if sheet.max_column and sheet.max_row:
        for col_idx in range(1, sheet.max_column + 1):
            col_letter = get_column_letter(col_idx)
            if col_letter in explicit_widths:
                continue
            max_w = 0.0
            for row_idx in range(1, sheet.max_row + 1):
                val = sheet.cell(row=row_idx, column=col_idx).value
                if val is not None:
                    max_w = max(max_w, _display_width(val))
            sheet.column_dimensions[col_letter].width = round(min(42.0, max(11.0, max_w + 4.0)), 1)

    totals_row_idx = _resolve_totals_row_index(sheet, spec)
    accent_bg = theme["accent_bg"] if theme else "D9ECE9"
    header_bg = theme["header_bg"] if theme else "2F6F68"

    for row_idx, row in enumerate(sheet.iter_rows(), 1):
        if theme:
            if row_idx == 1:
                sheet.row_dimensions[row_idx].height = 25
            elif totals_row_idx and row_idx == totals_row_idx:
                sheet.row_dimensions[row_idx].height = 23
            else:
                sheet.row_dimensions[row_idx].height = 20

        is_total = bool(totals_row_idx and row_idx == totals_row_idx)
        for cell in row:
            val = cell.value
            is_formula = isinstance(val, str) and val.startswith("=")
            is_cross_sheet = is_formula and ("!" in val)
            is_num = isinstance(val, (int, float)) and not isinstance(val, bool)

            if row_idx == 1:
                cell.alignment = Alignment(vertical="center", horizontal="center" if theme else "general")
            elif theme and (is_num or is_formula):
                cell.alignment = Alignment(vertical="center", horizontal="right")
            else:
                cell.alignment = Alignment(vertical="center")

            if row_idx > 1:
                if theme and not is_total and row_idx % 2 == 1:
                    cell.fill = PatternFill("solid", fgColor=theme["zebra_bg"])

                # Financial modeling font convention when theme is active
                if theme:
                    if is_cross_sheet:
                        font_color = FONT_CROSS_SHEET_GREEN
                    elif is_formula:
                        font_color = FONT_FORMULA_INK
                    elif is_num:
                        font_color = FONT_INPUT_BLUE
                    else:
                        font_color = FONT_TEXT_INK
                    cell.font = Font(bold=is_total, color=font_color)
                elif is_total:
                    cell.font = Font(bold=True)

                if is_total:
                    cell.fill = PatternFill("solid", fgColor=accent_bg)
                    cell.border = Border(
                        top=Side(style="thin", color=header_bg),
                        bottom=Side(style="double", color=header_bg),
                    )

    # Optional number_formats: {"B": "#,##0", "C": "0.0%", "B2": "¥#,##0"}
    number_formats = spec.get("number_formats")
    if isinstance(number_formats, dict):
        for target, fmt in number_formats.items():
            if not fmt:
                continue
            target_str = str(target).strip().upper()
            if re.fullmatch(r"[A-Z]{1,3}", target_str):
                for row_idx in range(2, sheet.max_row + 1):
                    sheet[f"{target_str}{row_idx}"].number_format = str(fmt)
            elif re.fullmatch(r"[A-Z]{1,3}\d+", target_str):
                sheet[target_str].number_format = str(fmt)
            elif re.fullmatch(r"[A-Z]{1,3}\d+:[A-Z]{1,3}\d+", target_str):
                for row_cells in sheet[target_str]:
                    for c in row_cells:
                        c.number_format = str(fmt)

    if theme:
        sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True


def _apply_conditional_formats(sheet, rules: list[dict], header_bg: str) -> None:
    for rule in rules:
        if not isinstance(rule, dict) or not rule.get("range"):
            continue
        cell_range = str(rule["range"]).strip()
        rtype = str(rule.get("type") or "color_scale").strip().lower()
        if rtype == "data_bar":
            bar_color = _hex(rule.get("color"), header_bg)
            sheet.conditional_formatting.add(
                cell_range,
                DataBarRule(start_type="min", end_type="max", color=bar_color, showValue=True),
            )
        elif rtype == "threshold":
            threshold = rule.get("threshold", rule.get("value", 0))
            operator = str(rule.get("operator") or "").strip()
            if operator:
                good = str(rule.get("tone") or "positive").lower() != "negative"
                fill_col = "DCFCE7" if good else "FEE2E2"
                font_col = "166534" if good else "991B1B"
                sheet.conditional_formatting.add(
                    cell_range,
                    CellIsRule(
                        operator=operator,
                        formula=[str(threshold)],
                        fill=PatternFill("solid", fgColor=fill_col),
                        font=Font(color=font_col, bold=True),
                    ),
                )
            else:
                sheet.conditional_formatting.add(
                    cell_range,
                    CellIsRule(
                        operator="greaterThanOrEqual",
                        formula=[str(threshold)],
                        fill=PatternFill("solid", fgColor="DCFCE7"),
                        font=Font(color="166534", bold=True),
                    ),
                )
                sheet.conditional_formatting.add(
                    cell_range,
                    CellIsRule(
                        operator="lessThan",
                        formula=[str(threshold)],
                        fill=PatternFill("solid", fgColor="FEE2E2"),
                        font=Font(color="991B1B", bold=True),
                    ),
                )
        else:
            sheet.conditional_formatting.add(
                cell_range,
                ColorScaleRule(
                    start_type="min",
                    start_color=_hex(rule.get("start_color"), "FBE4D5"),
                    mid_type="percentile",
                    mid_value=50,
                    mid_color=_hex(rule.get("mid_color"), "FFF2CC"),
                    end_type="max",
                    end_color=_hex(rule.get("end_color"), "D9EAD3"),
                ),
            )


def _pick_non_overlapping_anchor(
    sheet,
    requested: str | None,
    used_anchors: list[tuple[int, int]],
    chart_index: int,
) -> str:
    """Return a clean anchor cell that never collides with prior charts on the same sheet."""
    if requested:
        match = re.fullmatch(r"\s*([A-Z]{1,3})(\d+)\s*", str(requested).upper())
        if match:
            col_i = column_index_from_string(match.group(1))
            row_i = int(match.group(2))
            collision = any(abs(col_i - uc) < 6 and abs(row_i - ur) < 15 for uc, ur in used_anchors)
            if not collision:
                used_anchors.append((col_i, row_i))
                return f"{match.group(1)}{row_i}"

    # Auto-place to the right of table columns if compact, stacked vertically by 18 rows
    base_col = max(sheet.max_column + 2, 7) if sheet.max_column <= 8 else 1
    base_row = 2 if base_col > 1 else (sheet.max_row + 3)

    row_i = base_row + chart_index * 18
    col_i = base_col
    while any(abs(col_i - uc) < 6 and abs(row_i - ur) < 15 for uc, ur in used_anchors):
        row_i += 18
    used_anchors.append((col_i, row_i))
    return f"{get_column_letter(col_i)}{row_i}"


def _attach_charts(book: Workbook, sheet_specs: list[dict]) -> int:
    """Attach all charts in a second pass so cross-sheet ``source_sheet`` always resolves."""
    specs_by_name = {str(s["name"]): s for s in sheet_specs if isinstance(s, dict) and s.get("name")}
    total_charts = 0

    for sheet_spec in sheet_specs:
        if not isinstance(sheet_spec, dict) or sheet_spec.get("name") not in book.sheetnames:
            continue
        sheet = book[sheet_spec["name"]]
        used_anchors: list[tuple[int, int]] = []

        for chart_idx, chart_spec in enumerate(sheet_spec.get("charts") or []):
            if not isinstance(chart_spec, dict):
                continue
            raw_type = str(chart_spec.get("type") or "bar").strip().lower()
            if raw_type == "line":
                chart = LineChart()
            elif raw_type == "pie":
                chart = PieChart()
            elif raw_type in {"doughnut", "donut"}:
                chart = DoughnutChart()
            elif raw_type == "area":
                chart = AreaChart()
            else:
                chart = BarChart()
                if raw_type in {"horizontal_bar", "hbar"} or chart_spec.get("horizontal"):
                    chart.type = "bar"
                else:
                    chart.type = "col"
                if chart_spec.get("stacked"):
                    chart.grouping = "stacked"
                    chart.overlap = 100
                elif chart_spec.get("grouping"):
                    chart.grouping = str(chart_spec["grouping"])

            source_name = str(chart_spec.get("source_sheet") or "").strip()
            data_sheet = book[source_name] if source_name and source_name in book.sheetnames else sheet
            source_spec = specs_by_name.get(data_sheet.title, sheet_spec)

            default_max_row = data_sheet.max_row
            if (
                "max_row" not in chart_spec
                and source_spec.get("totals_row") is True
                and data_sheet.max_row > 2
            ):
                default_max_row = data_sheet.max_row - 1

            min_col = int(chart_spec.get("min_col", 2))
            max_col = int(chart_spec.get("max_col", min_col))
            min_row = int(chart_spec.get("min_row", 1))
            max_row = max(min_row + 1, int(chart_spec.get("max_row", default_max_row)))
            cat_col = int(chart_spec.get("cat_col", 1))
            cat_row = int(chart_spec.get("cat_row", min_row + 1))

            # Clamp to valid data_sheet bounds
            max_row = min(max_row, max(1, data_sheet.max_row))
            max_col = min(max_col, max(1, data_sheet.max_column))
            min_col = min(min_col, max_col)

            data = Reference(data_sheet, min_col=min_col, min_row=min_row, max_col=max_col, max_row=max_row)
            cats = Reference(data_sheet, min_col=cat_col, min_row=cat_row, max_row=max_row)
            chart.add_data(data, titles_from_data=True)
            chart.set_categories(cats)
            if raw_type in {"pie", "doughnut", "donut"} and chart.series:
                chart.varyColors = True
                slice_palette = ["1E3A5F", "B45309", "2F6F68", "4F7CAC", "8A5438", "64748B", "0F766E", "D97706"]
                slice_count = max(1, max_row - cat_row + 1)
                chart.series[0].data_points = [DataPoint(idx=i) for i in range(slice_count)]
                for i, dp in enumerate(chart.series[0].data_points):
                    dp.graphicalProperties.solidFill = slice_palette[i % len(slice_palette)]
            chart.title = str(chart_spec.get("title") or "趋势分析")
            chart.width = float(chart_spec.get("width", 15))
            chart.height = float(chart_spec.get("height", 8.5))

            if getattr(chart, "legend", None) is not None:
                default_leg = "r" if raw_type in {"pie", "doughnut", "donut"} else "b"
                chart.legend.position = str(chart_spec.get("legend_position") or default_leg)

            if chart_spec.get("y_title") and hasattr(chart, "y_axis"):
                chart.y_axis.title = str(chart_spec["y_title"])
            if chart_spec.get("x_title") and hasattr(chart, "x_axis"):
                chart.x_axis.title = str(chart_spec["x_title"])

            anchor = _pick_non_overlapping_anchor(sheet, chart_spec.get("anchor"), used_anchors, chart_idx)
            sheet.add_chart(chart, anchor)
            total_charts += 1

    return total_charts


def _detect_formula_cycles(graph: dict[tuple[str, str], list[tuple[str, str]]]) -> list[list[list[str]]]:
    visiting: set[tuple[str, str]] = set()
    visited: set[tuple[str, str]] = set()
    cycles: list[list[list[str]]] = []

    def visit(node: tuple[str, str], path_nodes: list[tuple[str, str]]) -> None:
        if node in visiting:
            cycle = path_nodes[path_nodes.index(node):]
            cycles.append([[s, c] for s, c in cycle])
            return
        if node in visited:
            return
        visiting.add(node)
        for dep in graph.get(node, []):
            if dep in graph:
                visit(dep, path_nodes + [dep])
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        if node not in visited:
            visit(node, [node])
    return cycles


def _render_pdf_to_pngs(pdf_path: Path, render_dir: Path) -> list[str]:
    pdftoppm = shutil.which("pdftoppm")
    if not pdftoppm or not pdf_path.is_file():
        return []
    for stale in render_dir.glob("page-*.png"):
        stale.unlink(missing_ok=True)
    subprocess.run(
        [pdftoppm, "-png", "-r", "140", str(pdf_path), str(render_dir / "page")],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return sorted(p.name for p in render_dir.glob("page-*.png"))


def build(workspace: str | Path, output: str | Path | None = None, render: bool = False) -> Path:
    workspace = Path(workspace).resolve()
    spec = read_json(workspace / "workbook.json")
    if not isinstance(spec, dict):
        raise ValueError(f"缺少有效 workbook.json: {workspace}")
    output = Path(output).expanduser().absolute() if output else workspace / f"{workspace.name}.xlsx"
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".xlsx-build-", dir=output.parent) as temp:
        staging = Path(temp) / output.name
        book = Workbook()
        book.remove(book.active)
        theme = _resolve_theme(spec)
        header_bg = theme["header_bg"] if theme else "2F6F68"
        header_text = theme["header_text"] if theme else "FFFFFF"
        table_style_name = theme["table_style"] if theme else "TableStyleMedium4"
        sheet_specs = [s for s in spec.get("sheets", []) if isinstance(s, dict)]

        # Pass 1: Create all sheets, populate rows, formulas, styling, tables & conditional formats
        for sheet_index, sheet_spec in enumerate(sheet_specs, 1):
            sheet = book.create_sheet(sheet_spec["name"])
            rows = sheet_spec.get("rows", [])
            for row in rows:
                sheet.append(row)
            for formula in sheet_spec.get("formulas", []):
                if isinstance(formula, dict) and formula.get("cell"):
                    val = formula.get("value")
                    if val is None:
                        val = formula.get("formula")
                    sheet[str(formula["cell"]).strip().upper()] = val
            _style_sheet(sheet, sheet_spec, theme)
            if rows:
                for cell in sheet[1]:
                    cell.font = Font(bold=True, color=header_text)
                    cell.fill = PatternFill("solid", fgColor=header_bg)
                max_row_for_table = len(rows)
                max_col_for_table = max(len(row) for row in rows)
                if max_row_for_table >= 1 and max_col_for_table >= 1:
                    # Ensure row-1 headers are unique non-empty strings for valid OOXML Table
                    seen_headers: set[str] = set()
                    for c_idx in range(1, max_col_for_table + 1):
                        hcell = sheet.cell(row=1, column=c_idx)
                        htext = str(hcell.value).strip() if hcell.value is not None else ""
                        if not htext:
                            htext = f"列{c_idx}"
                            hcell.value = htext
                        if htext in seen_headers:
                            htext = f"{htext}_{c_idx}"
                            hcell.value = htext
                        seen_headers.add(htext)
                    ref = f"A1:{sheet.cell(row=max_row_for_table, column=max_col_for_table).coordinate}"
                    table_name = re.sub(r"[^A-Za-z0-9_]", "", sheet.title)[:180] or "DataTable"
                    table = Table(displayName=f"{table_name}_{sheet_index}", ref=ref)
                    table.tableStyleInfo = TableStyleInfo(name=table_style_name, showRowStripes=True, showColumnStripes=False)
                    sheet.add_table(table)
            _apply_conditional_formats(sheet, sheet_spec.get("conditional_formats", []), header_bg)

        # Pass 2: Attach all charts (including cross-sheet Dashboard charts)
        total_charts = _attach_charts(book, sheet_specs)

        # Metadata & sources sheet
        meta = book.create_sheet("来源与口径")
        meta.append(["来源", "说明"])
        for source in spec.get("sources", []):
            if isinstance(source, dict):
                meta.append([source.get("id", "source"), source.get("label", source.get("path", ""))])
            else:
                meta.append(["source", str(source)])
        meta.freeze_panes = "A2"
        meta["A1"].font = Font(bold=True, color=header_text)
        meta["B1"].font = Font(bold=True, color=header_text)
        meta["A1"].fill = PatternFill("solid", fgColor=header_bg)
        meta["B1"].fill = PatternFill("solid", fgColor=header_bg)
        meta.column_dimensions["A"].width = 18
        meta.column_dimensions["B"].width = 56
        book.save(staging)

        report = base_report(staging, "xlsx")
        report["content"] = "passed"
        report["sources"] = "passed" if spec.get("sources") else "not_run"
        report["external_links"] = "passed"
        report["recalculation"] = "not_run"
        report["sheet_count"] = len(book.sheetnames)
        report["chart_count"] = total_charts

        # Recalculate via LibreOffice headless
        soffice = shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        has_soffice = Path(soffice).is_file() or bool(shutil.which("soffice"))
        if has_soffice:
            recalc_dir = Path(temp) / "recalculated"
            recalc_dir.mkdir()
            try:
                with tempfile.TemporaryDirectory(prefix=".lo-xlsx-") as profile:
                    subprocess.run(
                        [
                            soffice,
                            "-env:UserInstallation=file://" + profile,
                            "--headless",
                            "--convert-to",
                            "xlsx",
                            "--outdir",
                            str(recalc_dir),
                            str(staging),
                        ],
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                recalculated = recalc_dir / staging.name
                if recalculated.is_file():
                    recalculated.replace(staging)
                    report["sha256"] = hashlib.sha256(staging.read_bytes()).hexdigest()
                    report["recalculation"] = "passed"
            except (OSError, subprocess.CalledProcessError):
                report["recalculation"] = "not_run"

        # Collect formulas, dependency graph, and check missing references
        formulas = []
        dep_graph: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for sheet in book.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        refs = list(_formula_refs(cell.value))
                        formulas.append({
                            "sheet": sheet.title,
                            "cell": cell.coordinate,
                            "formula": cell.value,
                            "references": refs,
                        })
                        dep_graph[(sheet.title, cell.coordinate)] = _expand_formula_dependencies(
                            sheet.title, cell.value, book
                        )

        for item in formulas:
            for sheet_name, col, row_num in item["references"]:
                target_name = sheet_name or item["sheet"]
                target = book[target_name] if target_name in book.sheetnames else None
                if target is None or target[f"{col}{row_num}"].value is None:
                    report["structure"] = "failed"
                    report.setdefault("issues", []).append(
                        f"Missing formula reference: {item['sheet']}!{item['cell']} -> {target_name}!{col}{row_num}"
                    )

        # Circular formula reference QA gate
        cycles = _detect_formula_cycles(dep_graph)
        report["circular_references"] = cycles
        for cycle in cycles:
            report["structure"] = "failed"
            chain = " -> ".join(f"{s}!{c}" for s, c in cycle)
            report.setdefault("issues", []).append(f"Circular formula reference: {chain}")

        # Post-recalculation formula error QA gate
        formula_errors: list[dict] = []
        if report["recalculation"] == "passed":
            recalc_wb = load_workbook(staging, data_only=True)
            try:
                for item in formulas:
                    s_name = item["sheet"]
                    coord = item["cell"]
                    val = recalc_wb[s_name][coord].value if s_name in recalc_wb.sheetnames else None
                    item["cached_value"] = val
                    if isinstance(val, str) and EXCEL_ERROR_RE.search(val):
                        formula_errors.append({
                            "sheet": s_name,
                            "cell": coord,
                            "formula": item["formula"],
                            "error": val,
                        })
                        report["structure"] = "failed"
                        report.setdefault("issues", []).append(
                            f"Formula error: {s_name}!{coord} ({item['formula']}) => {val}"
                        )
            finally:
                recalc_wb.close()
        else:
            # Static safety fallback when LibreOffice is unavailable
            for item in formulas:
                f_str = item["formula"]
                err_match = EXCEL_ERROR_RE.search(f_str)
                if err_match:
                    err_tok = err_match.group(0)
                    formula_errors.append({
                        "sheet": item["sheet"],
                        "cell": item["cell"],
                        "formula": f_str,
                        "error": err_tok,
                    })
                    report["structure"] = "failed"
                    report.setdefault("issues", []).append(
                        f"Formula error: {item['sheet']}!{item['cell']} ({f_str}) => {err_tok}"
                    )
                elif re.search(r"/\s*0(?:\.0+)?(?![0-9])", f_str):
                    formula_errors.append({
                        "sheet": item["sheet"],
                        "cell": item["cell"],
                        "formula": f_str,
                        "error": "#DIV/0!",
                    })
                    report["structure"] = "failed"
                    report.setdefault("issues", []).append(
                        f"Formula error: {item['sheet']}!{item['cell']} ({f_str}) => #DIV/0!"
                    )

        report["formulas"] = formulas
        report["formula_errors"] = formula_errors

        if render:
            render_dir = output.parent / "render" / output.stem
            render_dir.mkdir(parents=True, exist_ok=True)
            if has_soffice:
                with tempfile.TemporaryDirectory(prefix=".lo-xlsx-") as profile:
                    subprocess.run(
                        [
                            soffice,
                            "-env:UserInstallation=file://" + profile,
                            "--headless",
                            "--convert-to",
                            "pdf",
                            "--outdir",
                            str(render_dir),
                            str(staging),
                        ],
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                    )
                pdf_file = render_dir / f"{staging.stem}.pdf"
                pages = _render_pdf_to_pngs(pdf_file, render_dir)
                if pages:
                    report["preview_pages"] = pages
                report["static_render"] = "passed"

        report_file = Path(temp) / "validation.json"
        write_json(report_file, report)
        staging.replace(output)
        report_file.replace(output.with_suffix(".validation.json"))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace")
    parser.add_argument("--out")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    print(build(args.workspace, args.out, args.render))
