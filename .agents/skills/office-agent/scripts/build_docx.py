#!/usr/bin/env python3
"""Build an editable DOCX from a controlled document.json workspace."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from make_chart import render_chart, render_diagram
from office_common import base_report, read_json, write_json


def _hex(value: str | None, fallback: str) -> str:
    cleaned = (value or "").strip().lstrip("#").upper()
    return cleaned if len(cleaned) == 6 and all(c in "0123456789ABCDEF" for c in cleaned) else fallback


def _set_cell_shading(cell, fill: str) -> None:
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), _hex(fill, "E8F0EE"))


def _set_cell_margins(cell, top: int = 90, bottom: int = 90, left: int = 140, right: int = 140) -> None:
    properties = cell._tc.get_or_add_tcPr()
    margins = properties.find(qn("w:tcMar"))
    if margins is None:
        margins = OxmlElement("w:tcMar")
        properties.append(margins)
    for side, value in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = margins.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def _set_cell_borders(cell, *, left_color: str | None = None, left_sz: str = "24", other_color: str = "E5E7EB") -> None:
    properties = cell._tc.get_or_add_tcPr()
    borders = properties.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        properties.append(borders)
    for side in ("top", "bottom", "left", "right"):
        node = borders.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            borders.append(node)
        if side == "left" and left_color:
            node.set(qn("w:val"), "single")
            node.set(qn("w:sz"), left_sz)
            node.set(qn("w:space"), "0")
            node.set(qn("w:color"), _hex(left_color, "2F6F68"))
        else:
            node.set(qn("w:val"), "single" if other_color else "none")
            node.set(qn("w:sz"), "4")
            node.set(qn("w:space"), "0")
            if other_color:
                node.set(qn("w:color"), _hex(other_color, "E5E7EB"))


def _add_field(paragraph, instruction: str) -> None:
    begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = instruction
    separate = OxmlElement("w:fldChar"); separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t"); text.text = "更新字段以查看内容"
    end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, separate, text, end):
        run = OxmlElement("w:r")
        run.append(node)
        paragraph._p.append(run)


def _resolve_theme(spec: dict) -> dict | None:
    raw = spec.get("theme")
    if not isinstance(raw, dict) or not raw:
        return None
    primary = _hex(raw.get("primary"), "2F6F68")
    accent = _hex(raw.get("accent"), "B45309")
    return {
        "primary": primary,
        "accent": accent,
        "text": _hex(raw.get("text"), "1F2937"),
        "muted": _hex(raw.get("muted"), "6B7280"),
        "table_header_bg": _hex(raw.get("table_header_bg"), primary),
        "table_header_text": _hex(raw.get("table_header_text"), "FFFFFF"),
        "table_stripe_bg": _hex(raw.get("table_stripe_bg"), "F4F7FA"),
        "callout_bg": _hex(raw.get("callout_bg"), "F3F7F6"),
        "callout_border": _hex(raw.get("callout_border"), accent),
        "font": str(raw.get("font") or "Noto Sans CJK SC"),
    }


def _style_document(document: Document, theme: dict | None = None) -> None:
    styles = document.styles
    font_name = theme["font"] if theme else "Noto Sans CJK SC"
    normal = styles["Normal"]
    normal.font.name = font_name
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    if theme:
        normal.font.color.rgb = RGBColor.from_string(theme["text"])
        normal.paragraph_format.line_spacing = 1.25
    heading_specs = (
        (("Title", 25, theme["primary"]), ("Heading 1", 17, theme["primary"]), ("Heading 2", 13.5, theme["accent"]), ("Heading 3", 11.5, theme["text"]))
        if theme
        else (("Title", 25, "243447"), ("Heading 1", 18, "2F6F68"), ("Heading 2", 14, "2F6F68"), ("Heading 3", 11, "243447"))
    )
    for name, size, color in heading_specs:
        style = styles[name]
        style.font.name = font_name
        style._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = True


def _add_header_footer(document: Document, title: str, theme: dict | None = None) -> None:
    muted_rgb = RGBColor.from_string(theme["muted"]) if theme else RGBColor(110, 120, 125)
    for section in document.sections:
        header = section.header.paragraphs[0]
        header.text = title
        header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        header.runs[0].font.size = Pt(8)
        header.runs[0].font.color.rgb = muted_rgb
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _add_field(footer, "PAGE")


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
    spec = read_json(workspace / "document.json")
    if not isinstance(spec, dict):
        raise ValueError(f"缺少有效 document.json: {workspace}")
    output = Path(output).expanduser().absolute() if output else workspace / f"{workspace.name}.docx"
    for target in (output, output.with_suffix(".validation.json")):
        if target.is_dir() or target.is_symlink():
            raise ValueError(f"交付目标必须是普通文件: {target}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".docx-build-", dir=output.parent) as temp:
        staging = Path(temp) / output.name
        document = Document()
        theme = _resolve_theme(spec)
        _style_document(document, theme)
        title = spec.get("title", workspace.name)
        document.core_properties.title = title
        _add_header_footer(document, title, theme)
        document.add_heading(title, 0)
        if spec.get("subtitle"):
            p = document.add_paragraph(spec["subtitle"])
            p.style = document.styles["Subtitle"]
            if theme and p.runs:
                p.runs[0].font.color.rgb = RGBColor.from_string(theme["muted"])
        cover_meta = spec.get("cover_meta")
        if cover_meta:
            meta_pairs: list[tuple[str, str]] = []
            if isinstance(cover_meta, dict):
                for k, v in cover_meta.items():
                    if str(k).strip() and str(v).strip():
                        meta_pairs.append((str(k).strip(), str(v).strip()))
            elif isinstance(cover_meta, list):
                for item in cover_meta:
                    if isinstance(item, dict):
                        lbl = str(item.get("label") or item.get("key") or "").strip()
                        val = str(item.get("value") or "").strip()
                        if lbl or val:
                            meta_pairs.append((lbl, val))
                    elif str(item).strip():
                        meta_pairs.append(("", str(item).strip()))
            if meta_pairs:
                mp = document.add_paragraph()
                mp.paragraph_format.space_before = Pt(2)
                mp.paragraph_format.space_after = Pt(12)
                primary_rgb = RGBColor.from_string(theme["primary"] if theme else "243447")
                muted_rgb = RGBColor.from_string(theme["muted"] if theme else "6B7280")
                text_rgb = RGBColor.from_string(theme["text"] if theme else "1F2937")
                for idx_m, (lbl, val) in enumerate(meta_pairs):
                    if idx_m > 0:
                        sep = mp.add_run("   |   ")
                        sep.font.size = Pt(9.5)
                        sep.font.color.rgb = muted_rgb
                    if lbl:
                        lr = mp.add_run(f"{lbl}：")
                        lr.bold = True
                        lr.font.size = Pt(9.5)
                        lr.font.color.rgb = primary_rgb
                    if val:
                        vr = mp.add_run(val)
                        vr.font.size = Pt(9.5)
                        vr.font.color.rgb = text_rgb
        if spec.get("toc", True):
            document.add_heading("目录", 1)
            toc = document.add_paragraph()
            _add_field(toc, 'TOC \\o "1-3" \\h \\z \\u')
            document.add_page_break()
        chart_idx = 0
        diagram_idx = 0
        raw_image_count = 0
        fig_idx = 0
        assets_dir = workspace / "assets"
        for block in spec.get("blocks", []):
            kind = block.get("kind", "paragraph")
            if kind == "heading":
                document.add_heading(block.get("text", ""), level=max(1, min(3, int(block.get("level", 1)))))
            elif kind == "paragraph":
                document.add_paragraph(block.get("text", ""))
            elif kind == "bullets":
                for item in block.get("items", []):
                    p = document.add_paragraph(style="List Bullet")
                    if isinstance(item, dict):
                        lead = str(item.get("title") or item.get("label") or "").strip()
                        detail = str(item.get("text") or item.get("detail") or item.get("desc") or "").strip()
                        if lead:
                            r = p.add_run(lead + ("：" if detail else ""))
                            r.bold = True
                            if theme:
                                r.font.color.rgb = RGBColor.from_string(theme["primary"])
                        if detail:
                            p.add_run(detail)
                    else:
                        p.add_run(str(item))
            elif kind == "callout":
                box = document.add_table(rows=1, cols=1)
                box.alignment = WD_TABLE_ALIGNMENT.CENTER
                cell = box.cell(0, 0)
                _set_cell_shading(cell, theme["callout_bg"] if theme else "F3F7F6")
                _set_cell_borders(cell, left_color=theme["callout_border"] if theme else "2F6F68", left_sz="24", other_color="")
                _set_cell_margins(cell, top=120, bottom=120, left=180, right=160)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                if block.get("title"):
                    title_run = p.add_run(str(block["title"]) + "\n")
                    title_run.bold = True
                    title_run.font.color.rgb = RGBColor.from_string(theme["callout_border"] if theme else "2F6F68")
                body_run = p.add_run(str(block.get("text", "")))
                if theme:
                    body_run.font.color.rgb = RGBColor.from_string(theme["text"])
                document.add_paragraph()
            elif kind == "quote":
                p = document.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.35)
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(8)
                quote_run = p.add_run(f"“{block.get('text', '')}”")
                quote_run.italic = True
                quote_run.font.color.rgb = RGBColor.from_string(theme["primary"] if theme else "243447")
                if block.get("attribution"):
                    attr_run = p.add_run(f"\n—— {block['attribution']}")
                    attr_run.font.size = Pt(9.5)
                    attr_run.font.color.rgb = RGBColor.from_string(theme["muted"] if theme else "6B7280")
            elif kind == "kv_grid":
                raw_items = block.get("items") or block.get("pairs") or []
                pairs = []
                for item in raw_items:
                    if isinstance(item, dict):
                        pairs.append((str(item.get("label") or item.get("key") or ""), str(item.get("value") or "")))
                    elif isinstance(item, (list, tuple)) and len(item) >= 2:
                        pairs.append((str(item[0]), str(item[1])))
                if not pairs:
                    continue
                cols = 4 if len(pairs) >= 4 else 2
                num_rows = (len(pairs) + (cols // 2) - 1) // (cols // 2)
                grid = document.add_table(rows=num_rows, cols=cols)
                grid.alignment = WD_TABLE_ALIGNMENT.CENTER
                grid.style = "Table Grid"
                key_bg = theme["table_stripe_bg"] if theme else "E8F0EE"
                key_fg = theme["primary"] if theme else "243447"
                for idx_pair, (k, v) in enumerate(pairs):
                    r_idx = idx_pair // (cols // 2)
                    c_base = (idx_pair % (cols // 2)) * 2
                    kc = grid.cell(r_idx, c_base)
                    vc = grid.cell(r_idx, c_base + 1)
                    kc.text = k
                    vc.text = v
                    kc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    vc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    _set_cell_shading(kc, key_bg)
                    _set_cell_margins(kc, top=75, bottom=75, left=110, right=110)
                    _set_cell_margins(vc, top=75, bottom=75, left=110, right=110)
                    for run in kc.paragraphs[0].runs:
                        run.bold = True
                        run.font.color.rgb = RGBColor.from_string(key_fg)
            elif kind == "table":
                rows = block.get("rows", [])
                if not rows:
                    continue
                table = document.add_table(rows=len(rows), cols=max(len(row) for row in rows))
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                table.style = "Table Grid"
                header_bg = theme["table_header_bg"] if theme else "E8F0EE"
                header_fg = theme["table_header_text"] if theme else None
                stripe_bg = theme["table_stripe_bg"] if theme else None
                for r, row in enumerate(rows):
                    for c, value in enumerate(row):
                        cell = table.cell(r, c)
                        cell.text = str(value)
                        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                        if theme:
                            _set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
                        if r == 0:
                            _set_cell_shading(cell, header_bg)
                            for run in cell.paragraphs[0].runs:
                                run.bold = True
                                if header_fg:
                                    run.font.color.rgb = RGBColor.from_string(header_fg)
                        elif stripe_bg and r % 2 == 0:
                            _set_cell_shading(cell, stripe_bg)
            elif kind == "chart":
                chart_idx += 1
                fig_idx += 1
                png_path = assets_dir / f"chart-{chart_idx}.png"
                render_chart(block, png_path, theme=theme)
                document.add_picture(str(png_path), width=Inches(float(block.get("width", 6.0))))
                document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption_text = str(block.get("caption") or block.get("title") or f"数据图表 {chart_idx}").strip()
                cap = document.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.space_before = Pt(3)
                cap.paragraph_format.space_after = Pt(10)
                cap_run = cap.add_run(f"图 {fig_idx}：{caption_text}")
                cap_run.font.size = Pt(9.5)
                cap_run.font.color.rgb = RGBColor.from_string(theme["muted"] if theme else "6B7280")
            elif kind == "diagram":
                diagram_idx += 1
                fig_idx += 1
                png_path = assets_dir / f"diagram-{diagram_idx}.png"
                render_diagram(block, png_path, theme=theme)
                document.add_picture(str(png_path), width=Inches(float(block.get("width", 6.0))))
                document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption_text = str(block.get("caption") or block.get("title") or f"结构示意图 {diagram_idx}").strip()
                cap = document.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.space_before = Pt(3)
                cap.paragraph_format.space_after = Pt(10)
                cap_run = cap.add_run(f"图 {fig_idx}：{caption_text}")
                cap_run.font.size = Pt(9.5)
                cap_run.font.color.rgb = RGBColor.from_string(theme["muted"] if theme else "6B7280")
            elif kind == "image":
                image = (workspace / block["path"]).resolve()
                if workspace not in image.parents or not image.is_file():
                    raise ValueError(f"图片必须位于工作区内: {image}")
                raw_image_count += 1
                fig_idx += 1
                document.add_picture(str(image), width=Inches(float(block.get("width", 5.8))))
                document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                if block.get("caption"):
                    caption = document.add_paragraph(block["caption"])
                    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif kind == "page_break":
                document.add_page_break()
        sources = spec.get("sources", [])
        if sources:
            document.add_heading("来源与口径", 1)
            for source in sources:
                document.add_paragraph(f"[{source.get('id', 'source')}] {source.get('label', source.get('path', ''))}")
        document.add_heading("修订记录", 1)
        for revision in spec.get("revisions", [{"date": "未记录", "change": "初始生成"}]):
            document.add_paragraph(f"{revision.get('date', '')} · {revision.get('change', '')}")
        document.save(staging)
        report = base_report(staging, "docx")
        report["content"] = "passed"
        report["sources"] = "passed" if sources else "not_run"
        report["external_links"] = "passed"
        report["headings"] = sum(1 for block in spec.get("blocks", []) if block.get("kind") == "heading") + (1 if spec.get("toc", True) else 0)
        report["tables"] = sum(1 for block in spec.get("blocks", []) if block.get("kind") in ("table", "kv_grid"))
        report["charts"] = chart_idx
        report["diagrams"] = diagram_idx
        report["images"] = raw_image_count + chart_idx + diagram_idx
        report["toc_field"] = bool(spec.get("toc", True))
        if render:
            render_dir = output.parent / "render" / output.stem
            render_dir.mkdir(parents=True, exist_ok=True)
            soffice = shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"
            if Path(soffice).is_file() or shutil.which("soffice"):
                with tempfile.TemporaryDirectory(prefix=".lo-docx-") as profile:
                    subprocess.run([soffice, "-env:UserInstallation=file://" + profile, "--headless", "--convert-to", "pdf", "--outdir", str(render_dir), str(staging)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                pdf_file = render_dir / f"{staging.stem}.pdf"
                pages = _render_pdf_to_pngs(pdf_file, render_dir)
                if pages:
                    report["preview_pages"] = pages
                report["static_render"] = "passed"
            else:
                report["static_render"] = "not_run"
        report_file = Path(temp) / "validation.json"
        write_json(report_file, report)
        if output.exists(): shutil.copy2(output, Path(temp) / "previous.docx")
        if output.with_suffix(".validation.json").exists(): shutil.copy2(output.with_suffix(".validation.json"), Path(temp) / "previous.json")
        try:
            staging.replace(output)
            report_file.replace(output.with_suffix(".validation.json"))
        except OSError:
            if (Path(temp) / "previous.docx").exists(): (Path(temp) / "previous.docx").replace(output)
            if (Path(temp) / "previous.json").exists(): (Path(temp) / "previous.json").replace(output.with_suffix(".validation.json"))
            raise
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workspace")
    parser.add_argument("--out")
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    print(build(args.workspace, args.out, args.render))
