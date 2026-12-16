#!/usr/bin/env python3
"""qa_check.py — 文本、图片/图表边界、媒体有效性与动画引用/时序结构检查。

用法: python3 qa_check.py deck.pptx [more.pptx ...]
退出码: 0 = 通过, 1 = 存在问题（启发式，视觉验收仍以 visual-judge 为准）
"""
import io
import math
import posixpath
import re
import sys
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn

EMU_PER_IN = 914400
PLACEHOLDER_PAT = re.compile(r"TODO|xxx|lorem|\[insert|占位|待补充", re.IGNORECASE)


def iter_shapes(shapes, transform=(1, 1, 0, 0)):
    sx, sy, tx, ty = transform
    for s in shapes:
        if s.shape_type == 6:  # GROUP
            xfrm = s._element.grpSpPr.xfrm
            gx = xfrm.ext.cx / xfrm.chExt.cx if xfrm.chExt.cx else 1
            gy = xfrm.ext.cy / xfrm.chExt.cy if xfrm.chExt.cy else 1
            yield from iter_shapes(s.shapes, (sx * gx, sy * gy,
                tx + sx * (xfrm.off.x - xfrm.chOff.x * gx),
                ty + sy * (xfrm.off.y - xfrm.chOff.y * gy)))
        else:
            # Some producers leave graphicFrame.ext stale while the table grid grows.
            # Check both envelopes because renderers can follow either representation.
            width, height = s.width, s.height
            if s.has_table:
                width = max(width, sum(column.width for column in s.table.columns))
                height = max(height, sum(row.height for row in s.table.rows))
            yield s, ((tx + sx * s.left) / EMU_PER_IN, (ty + sy * s.top) / EMU_PER_IN,
                      abs(sx * width) / EMU_PER_IN, abs(sy * height) / EMU_PER_IN), abs(sy)


def check_package(path):
    issues = []
    expected = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "gif": "GIF",
                "bmp": "BMP", "tif": "TIFF", "tiff": "TIFF"}
    with ZipFile(path) as archive:
        names = set(archive.namelist())
        for name in names:
            if name.startswith("ppt/media/"):
                ext = name.rsplit(".", 1)[-1].lower()
                data = archive.read(name)
                try:
                    if ext in expected:
                        with Image.open(io.BytesIO(data)) as image:
                            if image.format != expected[ext]:
                                raise ValueError(f"扩展名 {ext} 与实际格式 {image.format} 不符")
                            image.verify()
                    elif ext == "svg" and ET.fromstring(data).tag != "{http://www.w3.org/2000/svg}svg":
                        raise ValueError("SVG 根元素无效")
                except Exception as exc:
                    issues.append(f"  媒体无效: {name} ({exc})")
            if name.endswith(".rels"):
                base = posixpath.dirname(posixpath.dirname(name))
                for rel in ET.fromstring(archive.read(name)):
                    if rel.get("TargetMode") == "External":
                        continue
                    target = rel.get("Target", "")
                    resolved = posixpath.normpath(posixpath.join(base, target)).lstrip("/")
                    if resolved not in names:
                        issues.append(f"  关系目标缺失: {name} -> {target}")
    return issues


def check_timing(slide, page):
    issues = []
    shapes = {s.shape_id: s for s, _bounds, _scale in iter_shapes(slide.shapes)}
    # Group targets are valid too; include their IDs from the complete XML tree.
    shape_ids = set(slide._element.xpath(".//p:cNvPr/@id"))
    nodes = slide._element.xpath("./p:timing//p:cTn")
    ids = [node.get("id") for node in nodes]
    if any(value is None for value in ids) or len(ids) != len(set(ids)):
        issues.append(f"  p{page} 动画时间节点 ID 缺失或重复")
    for node in nodes:
        for key in ("dur", "repeatCount"):
            value = node.get(key)
            if value is not None and value != "indefinite" and not value.isdigit():
                issues.append(f"  p{page} 动画 {key} 无效: {value}")
        if node.get("presetClass") == "exit" and any(
                effect.get("transition") == "in" for effect in node.iter(qn("p:animEffect"))):
            issues.append(f"  p{page} 退场动画包含进场行为")
    for cond in slide._element.xpath("./p:timing//p:cond[@delay]"):
        value = cond.get("delay")
        if value != "indefinite" and not value.isdigit():
            issues.append(f"  p{page} 动画 delay 无效: {value}")
    for target in slide._element.xpath("./p:timing//p:spTgt"):
        sid = target.get("spid")
        if sid not in shape_ids:
            issues.append(f"  p{page} 动画引用不存在的形状: {sid}")
        for paragraph in target.findall(f"{qn('p:txEl')}/{qn('p:pRg')}"):
            shape = shapes.get(int(sid)) if sid and sid.isdigit() else None
            count = len(shape.text_frame.paragraphs) if shape is not None and shape.has_text_frame else 0
            try:
                valid = 0 <= int(paragraph.get("st")) <= int(paragraph.get("end")) < count
            except (ValueError, TypeError):
                valid = False
            if not valid:
                issues.append(f"  p{page} 动画段落范围无效: {sid}")
    for text in slide._element.xpath("./p:timing//p:txEl"):
        if text.getparent().tag != qn("p:spTgt"):
            issues.append(f"  p{page} 动画文本目标缺少 spTgt")
    return issues


def run_font_pt(shape, default=18.0):
    sizes = [r.font.size.pt for p in shape.text_frame.paragraphs for r in p.runs
             if r.font.size is not None]
    return max(sizes) if sizes else default


def char_w(ch, pt):
    # CJK 全角按 1em，拉丁/数字按 0.55em 估宽
    return pt * (1.0 if ord(ch) > 0x2E7F else 0.55)


def est_text_height_in(shape, box_w_in):
    total_lines = 0.0
    max_pt = 0.0
    for p in shape.text_frame.paragraphs:
        text = "".join(r.text for r in p.runs) or ""
        pt = max((r.font.size.pt for r in p.runs if r.font.size), default=18.0)
        max_pt = max(max_pt, pt)
        if not text:
            total_lines += 1
            continue
        # Mixed-size values and units share a baseline, not one oversized font.
        line_w = sum(sum(char_w(c, r.font.size.pt if r.font.size else pt) for c in r.text)
                     for r in p.runs) / 72.0
        total_lines += max(1.0, math.ceil(line_w / max(box_w_in, 0.1) * 100) / 100)
    return total_lines * (max_pt or 18.0) * 1.35 / 72.0


def check(path):
    try:
        issues = check_package(path)
        prs = Presentation(path)
    except Exception as exc:
        return [f"  无法读取 PPTX: {exc}"]
    sw, sh = prs.slide_width / EMU_PER_IN, prs.slide_height / EMU_PER_IN
    for idx, slide in enumerate(prs.slides, 1):
        issues.extend(check_timing(slide, idx))
        boxes = []
        for s, (l, t, w, h), scale in iter_shapes(slide.shapes):
            text = s.text_frame.text.strip() if s.has_text_frame else ""
            label = text.replace("\n", " ")[:24] or s.name
            decorative = not text and s.name.lower().startswith(("decor-", "amb-orb-", "glow"))
            if not decorative and (l < -0.05 or t < -0.05 or l + w > sw + 0.05 or t + h > sh + 0.05):
                issues.append(f"  p{idx} 越界: '{label}' at ({l:.2f},{t:.2f}) {w:.2f}x{h:.2f}")
            if s.has_table:
                for row in s.table.rows:
                    for cell in row.cells:
                        if PLACEHOLDER_PAT.search(cell.text):
                            issues.append(f"  p{idx} 表格占位符: '{cell.text[:24]}'")
            if not text:
                continue
            est_h = est_text_height_in(s, max(w / max(scale, 0.001) - 0.1, 0.1)) * scale
            if est_h > h * 1.12:
                issues.append(f"  p{idx} 溢出?: '{label}' 框高{h:.2f}\" 估需{est_h:.2f}\" "
                              f"(字号{run_font_pt(s):.0f}pt) → 缩字号/裁文案/扩框")
            if PLACEHOLDER_PAT.search(s.text_frame.text):
                issues.append(f"  p{idx} 占位符: '{label}'")
            boxes.append((l, t, w, h, label))
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                l1, t1, w1, h1, n1 = boxes[i]
                l2, t2, w2, h2, n2 = boxes[j]
                ox = min(l1 + w1, l2 + w2) - max(l1, l2)
                oy = min(t1 + h1, t2 + h2) - max(t1, t2)
                if ox > 0.05 and oy > 0.05:
                    area = ox * oy
                    smaller = min(w1 * h1, w2 * h2)
                    if smaller > 0 and area / smaller > 0.25:
                        issues.append(f"  p{idx} 重叠: '{n1}' × '{n2}' "
                                      f"({area / smaller:.0%} of smaller)")
    return issues


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    bad = False
    for path in sys.argv[1:]:
        issues = check(path)
        print(f"{'✗' if issues else '✓'} {path}" + (f" — {len(issues)} 个问题" if issues else " — 通过"))
        for it in issues:
            print(it)
        bad = bad or bool(issues)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
