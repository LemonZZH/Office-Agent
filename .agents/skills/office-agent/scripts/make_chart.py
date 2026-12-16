#!/usr/bin/env python3
"""Pure-Pillow high-DPI data chart and architecture/flow diagram renderer.

Zero external dependencies beyond Pillow + Python stdlib. Designed for
embedding publication-grade CJK charts and diagrams into Word (DOCX) artifacts
matching the active template color palette.
"""
from __future__ import annotations

import math
import os
import re
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Color & Theme Utilities
# ---------------------------------------------------------------------------

DEFAULT_THEME: dict[str, Any] = {
    "primary": "1E3A5F",
    "accent": "B45309",
    "text": "1F2937",
    "muted": "6B7280",
    "callout_bg": "F3F7F6",
    "table_stripe_bg": "F4F7FA",
}

_FONT_CACHE: str | None = None
_FONT_CHECKED: bool = False


def _clean_hex(value: str | None, fallback: str) -> str:
    cleaned = str(value or "").strip().lstrip("#").upper()
    if len(cleaned) == 3 and all(c in "0123456789ABCDEF" for c in cleaned):
        cleaned = "".join(c * 2 for c in cleaned)
    return cleaned if len(cleaned) == 6 and all(c in "0123456789ABCDEF" for c in cleaned) else fallback


def _hex_to_rgb(value: str, fallback: str = "1E3A5F") -> tuple[int, int, int]:
    h = _clean_hex(value, fallback)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(c1[0] * (1.0 - t) + c2[0] * t)),
        int(round(c1[1] * (1.0 - t) + c2[1] * t)),
        int(round(c1[2] * (1.0 - t) + c2[2] * t)),
    )


def _rgba(c: tuple[int, int, int], alpha: int) -> tuple[int, int, int, int]:
    return (c[0], c[1], c[2], max(0, min(255, alpha)))


def _is_dark(c: tuple[int, int, int]) -> bool:
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) < 145


def resolve_palette(theme: dict[str, Any] | None = None) -> dict[str, Any]:
    raw = theme if isinstance(theme, dict) else {}
    primary = _hex_to_rgb(raw.get("primary"), DEFAULT_THEME["primary"])
    accent = _hex_to_rgb(raw.get("accent"), DEFAULT_THEME["accent"])
    text = _hex_to_rgb(raw.get("text"), DEFAULT_THEME["text"])
    muted = _hex_to_rgb(raw.get("muted"), DEFAULT_THEME["muted"])
    callout_bg = _hex_to_rgb(raw.get("callout_bg"), DEFAULT_THEME["callout_bg"])
    stripe_bg = _hex_to_rgb(raw.get("table_stripe_bg"), DEFAULT_THEME["table_stripe_bg"])
    white = (255, 255, 255)

    # Derive harmonious multi-series colors
    raw_series = raw.get("series")
    if isinstance(raw_series, list) and len(raw_series) >= 2:
        series = [_hex_to_rgb(str(c), DEFAULT_THEME["primary"]) for c in raw_series if c]
    else:
        series = []

    derived = [
        primary,
        accent,
        _mix(primary, (15, 118, 110), 0.55),  # harmonious teal-slate
        _mix(primary, white, 0.38),
        _mix(accent, white, 0.36),
        (100, 116, 139),  # neutral slate
        _mix(primary, accent, 0.5),
        _mix((15, 118, 110), white, 0.35),
    ]
    for color in derived:
        if len(series) >= 8:
            break
        if color not in series:
            series.append(color)

    return {
        "bg": white,
        "surface": stripe_bg,
        "callout_bg": callout_bg,
        "primary": primary,
        "primary_soft": _mix(primary, white, 0.88),
        "primary_mid": _mix(primary, white, 0.65),
        "accent": accent,
        "accent_soft": _mix(accent, white, 0.88),
        "text": text,
        "muted": muted,
        "grid": (226, 232, 240),
        "border": (216, 224, 234),
        "series": series,
    }


# ---------------------------------------------------------------------------
# CJK Font Discovery & Text Wrapping
# ---------------------------------------------------------------------------


def find_cjk_font() -> str | None:
    """Locate a reliable CJK font using office_agent.cjk_font() + OS fallbacks."""
    global _FONT_CACHE, _FONT_CHECKED
    if _FONT_CHECKED:
        return _FONT_CACHE
    _FONT_CHECKED = True

    # 1. Preferred explicit fallbacks (fast & crisp sans-serif CJK)
    candidates = [
        # macOS
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        # Linux
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansSC-Regular.otf",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        # Windows
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]
    # Check PPT_FONT_DIR first if explicitly configured
    if os.environ.get("PPT_FONT_DIR"):
        try:
            scripts_dir = str(Path(__file__).resolve().parent)
            if scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
            import office_agent  # type: ignore

            found = office_agent.cjk_font()
            if found and Path(found).is_file():
                _FONT_CACHE = found
                return _FONT_CACHE
        except Exception:
            pass

    for path_str in candidates:
        if Path(path_str).is_file():
            try:
                ImageFont.truetype(path_str, 24)
                _FONT_CACHE = path_str
                return _FONT_CACHE
            except OSError:
                continue

    # 2. Fallback to office_agent.cjk_font() scan
    try:
        scripts_dir = str(Path(__file__).resolve().parent)
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import office_agent  # type: ignore

        found = office_agent.cjk_font()
        if found and Path(found).is_file():
            try:
                ImageFont.truetype(found, 24)
                _FONT_CACHE = found
                return _FONT_CACHE
            except OSError:
                pass
    except Exception:
        pass

    _FONT_CACHE = None
    return None


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = find_cjk_font()
    if not font_path:
        return ImageFont.load_default()
    if bold and font_path.lower().endswith(".ttc"):
        # Many CJK TTCs (Hiragino Sans GB, PingFang, msyh) store Semibold/Bold at index 1 or 2
        for idx in (1, 2):
            try:
                return ImageFont.truetype(font_path, size, index=idx)
            except OSError:
                continue
    try:
        return ImageFont.truetype(font_path, size)
    except OSError:
        return ImageFont.load_default()


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: Any) -> tuple[int, int]:
    if not text:
        return (0, 0)
    bbox = draw.textbbox((0, 0), text, font=font)
    return (max(0, bbox[2] - bbox[0]), max(0, bbox[3] - bbox[1]))


def _draw_text_bold(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: Any,
    fill: tuple[int, int, int],
    *,
    bold_stroke: bool = False,
) -> None:
    if bold_stroke:
        draw.text(xy, text, font=font, fill=fill, stroke_width=1, stroke_fill=fill)
    else:
        draw.text(xy, text, font=font, fill=fill)


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: Any,
    max_width: int,
    max_lines: int | None = None,
) -> list[str]:
    """Wrap CJK + Latin text cleanly so no line ever exceeds ``max_width``."""
    raw = str(text or "").strip()
    if not raw or max_width <= 20:
        return [raw] if raw else []

    lines: list[str] = []
    for paragraph in raw.splitlines():
        para = paragraph.strip()
        if not para:
            continue
        # Tokenize into Latin words/numbers or individual CJK/punctuation chars
        tokens = re.findall(r"[A-Za-z0-9._%+-]+|\s+|.", para)
        current = ""
        for tok in tokens:
            if tok.isspace():
                if current and not current.endswith(" "):
                    test = current + " "
                    if _text_size(draw, test, font)[0] <= max_width:
                        current = test
                continue
            test = current + tok
            if _text_size(draw, test, font)[0] <= max_width:
                current = test
            else:
                if current.strip():
                    lines.append(current.strip())
                    current = ""
                # Handle single oversized token by splitting char-by-char
                if _text_size(draw, tok, font)[0] > max_width:
                    chunk = ""
                    for ch in tok:
                        if _text_size(draw, chunk + ch, font)[0] <= max_width:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current = chunk
                else:
                    current = tok
        if current.strip():
            lines.append(current.strip())

    if max_lines and len(lines) > max_lines:
        kept = lines[:max_lines]
        last = kept[-1]
        while last and _text_size(draw, last + "…", font)[0] > max_width:
            last = last[:-1]
        kept[-1] = (last.rstrip(" ，。、;；:：") + "…") if last else "…"
        return kept
    return lines


def _truncate_line(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> str:
    s = str(text or "").strip()
    if not s or _text_size(draw, s, font)[0] <= max_width:
        return s
    while s and _text_size(draw, s + "…", font)[0] > max_width:
        s = s[:-1]
    return (s.rstrip(" ，。、") + "…") if s else "…"


# ---------------------------------------------------------------------------
# Numeric & Canvas Helpers
# ---------------------------------------------------------------------------


def _to_float(val: Any) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    cleaned = re.sub(r"[,¥$€£%\s]", "", str(val or ""))
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _fmt_num(value: float, unit: str = "") -> str:
    if abs(value - round(value)) < 1e-6:
        s = f"{int(round(value)):,}"
    elif abs(value) >= 100:
        s = f"{value:,.1f}"
    else:
        s = f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{s}{unit}" if unit and len(unit) <= 2 else s


def _nice_axis(min_val: float, max_val: float, ticks: int = 5) -> tuple[float, float, float]:
    lo = min(0.0, min_val)
    hi = max(0.0, max_val)
    if hi == lo:
        hi = lo + 10.0
    span = hi - lo
    raw_step = span / max(1, ticks)
    mag = 10.0 ** math.floor(math.log10(abs(raw_step)))
    norm = raw_step / mag
    if norm <= 1.0:
        nice_step = 1.0 * mag
    elif norm <= 2.0:
        nice_step = 2.0 * mag
    elif norm <= 2.5:
        nice_step = 2.5 * mag
    elif norm <= 5.0:
        nice_step = 5.0 * mag
    else:
        nice_step = 10.0 * mag
    axis_min = math.floor(lo / nice_step) * nice_step
    axis_max = math.ceil(hi / nice_step) * nice_step
    if axis_max <= max_val * 1.04 and max_val > 0:
        axis_max += nice_step
    return axis_min, axis_max, nice_step


def _create_canvas(
    width: int,
    height: int,
    palette: dict[str, Any],
    title: str,
    subtitle: str = "",
    unit: str = "",
) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    """Create a crisp white publication card with top accent bar, title & subtitle."""
    img = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(img)

    # Outer subtle rounded frame
    draw.rounded_rectangle(
        [10, 10, width - 11, height - 11],
        radius=20,
        fill=palette["bg"],
        outline=palette["border"],
        width=2,
    )
    # Top accent bar inside frame
    draw.rounded_rectangle(
        [12, 12, width - 13, 24],
        radius=6,
        fill=palette["primary"],
    )

    pad_x = 64
    y = 48

    # Optional unit pill on top right
    unit_reserve = 0
    if unit:
        f_unit = _load_font(20)
        unit_label = f"单位：{unit}"
        uw, uh = _text_size(draw, unit_label, f_unit)
        pill_w = uw + 30
        pill_h = uh + 16
        px1 = width - pad_x - pill_w
        py1 = y + 4
        draw.rounded_rectangle(
            [px1, py1, px1 + pill_w, py1 + pill_h],
            radius=pill_h // 2,
            fill=palette["primary_soft"],
            outline=palette["border"],
            width=1,
        )
        draw.text((px1 + 15, py1 + 7), unit_label, font=f_unit, fill=palette["primary"])
        unit_reserve = pill_w + 24

    # Title
    f_title = _load_font(36, bold=True)
    title_max_w = width - pad_x * 2 - unit_reserve
    title_str = _truncate_line(draw, title or "数据可视化", f_title, title_max_w)
    _draw_text_bold(draw, (pad_x, y), title_str, f_title, palette["text"], bold_stroke=True)
    _, th = _text_size(draw, title_str, f_title)
    y += th + 10

    # Subtitle
    if subtitle:
        f_sub = _load_font(21)
        sub_str = _truncate_line(draw, subtitle, f_sub, width - pad_x * 2)
        draw.text((pad_x, y), sub_str, font=f_sub, fill=palette["muted"])
        _, sh = _text_size(draw, sub_str, f_sub)
        y += sh + 12

    # Divider hairline
    draw.line([(pad_x, y + 4), (width - pad_x, y + 4)], fill=palette["grid"], width=2)
    return img, draw, y + 22


def _draw_legend(
    draw: ImageDraw.ImageDraw,
    series_names: list[str],
    colors: list[tuple[int, int, int]],
    x_start: int,
    y_top: int,
    max_x: int,
    palette: dict[str, Any],
) -> int:
    """Draw horizontal legend items; returns bottom y coordinate."""
    if not series_names:
        return y_top
    f_leg = _load_font(21)
    x = x_start
    y = y_top
    row_h = 34
    for idx, name in enumerate(series_names):
        col = colors[idx % len(colors)]
        label = _truncate_line(draw, name, f_leg, 260)
        tw, th = _text_size(draw, label, f_leg)
        item_w = 24 + 10 + tw + 34
        if x + item_w > max_x and x > x_start:
            x = x_start
            y += row_h
        draw.rounded_rectangle([x, y + 5, x + 22, y + 21], radius=5, fill=col)
        draw.text((x + 32, y + 1), label, font=f_leg, fill=palette["text"])
        x += item_w
    return y + row_h + 6


# ---------------------------------------------------------------------------
# Chart Normalization & Renderers
# ---------------------------------------------------------------------------


def _normalize_chart_spec(spec: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(spec.get("chart_type") or spec.get("type") or "bar").strip().lower()
    type_map = {
        "bar": "bar",
        "column": "bar",
        "vertical_bar": "bar",
        "horizontal_bar": "horizontal_bar",
        "hbar": "horizontal_bar",
        "bar_horizontal": "horizontal_bar",
        "line": "line",
        "area": "line",
        "trend": "line",
        "pie": "pie",
        "donut": "donut",
        "doughnut": "donut",
    }
    chart_type = type_map.get(raw_type, "bar")
    categories = [str(c) for c in (spec.get("categories") or spec.get("labels") or [])]

    raw_series = spec.get("series")
    series: list[dict[str, Any]] = []
    if isinstance(raw_series, list) and raw_series:
        for idx, item in enumerate(raw_series, 1):
            if isinstance(item, dict):
                vals = [_to_float(v) for v in (item.get("values") or item.get("data") or [])]
                if vals:
                    series.append({
                        "name": str(item.get("name") or f"系列 {idx}"),
                        "values": vals,
                    })
    elif spec.get("values"):
        vals = [_to_float(v) for v in spec["values"]]
        if vals:
            series.append({
                "name": str(spec.get("series_name") or spec.get("title") or "数值"),
                "values": vals,
            })

    if not categories and series:
        categories = [f"项 {i}" for i in range(1, len(series[0]["values"]) + 1)]

    if categories and series:
        n = min(len(categories), min(len(s["values"]) for s in series))
        categories = categories[:n]
        for s in series:
            s["values"] = s["values"][:n]

    return {
        "chart_type": chart_type,
        "title": str(spec.get("title") or "数据分析图表").strip(),
        "subtitle": str(spec.get("subtitle") or "").strip(),
        "unit": str(spec.get("unit") or "").strip(),
        "categories": categories,
        "series": series,
    }


def _render_bar_chart(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    data: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    categories = data["categories"]
    series = data["series"]
    colors = palette["series"]

    y_cur = top_y
    if len(series) > 1 or (len(series) == 1 and series[0]["name"]):
        y_cur = _draw_legend(draw, [s["name"] for s in series], colors, 64, y_cur, W - 64, palette)

    plot_left = 128
    plot_right = W - 72
    plot_top = y_cur + 18
    plot_bottom = H - 122

    all_vals = [v for s in series for v in s["values"]]
    axis_min, axis_max, step = _nice_axis(min(all_vals), max(all_vals), ticks=5)
    span = max(1e-9, axis_max - axis_min)

    def val_to_y(v: float) -> float:
        return plot_bottom - ((v - axis_min) / span) * (plot_bottom - plot_top)

    f_axis = _load_font(20)
    f_val = _load_font(19, bold=True)
    f_cat = _load_font(21)

    # Horizontal gridlines & Y ticks
    tick_val = axis_min
    guard = 0
    while tick_val <= axis_max + step * 0.01 and guard < 20:
        yy = int(round(val_to_y(tick_val)))
        is_zero = abs(tick_val) < 1e-6
        line_col = palette["muted"] if is_zero else palette["grid"]
        draw.line([(plot_left, yy), (plot_right, yy)], fill=line_col, width=2 if is_zero else 1)
        label = _fmt_num(tick_val)
        lw, lh = _text_size(draw, label, f_axis)
        draw.text((plot_left - lw - 14, yy - lh // 2 - 2), label, font=f_axis, fill=palette["muted"])
        tick_val += step
        guard += 1

    n_cats = len(categories)
    n_ser = len(series)
    group_w = (plot_right - plot_left) / max(1, n_cats)
    usable_group_w = group_w * 0.68
    bar_gap = 8 if n_ser > 1 else 0
    bar_w = max(14.0, min(96.0, (usable_group_w - bar_gap * (n_ser - 1)) / max(1, n_ser)))
    total_bars_w = bar_w * n_ser + bar_gap * (n_ser - 1)
    zero_y = val_to_y(0.0)

    for c_idx, cat in enumerate(categories):
        gx_center = plot_left + group_w * (c_idx + 0.5)
        start_x = gx_center - total_bars_w / 2.0

        for s_idx, ser in enumerate(series):
            val = ser["values"][c_idx]
            bx1 = start_x + s_idx * (bar_w + bar_gap)
            bx2 = bx1 + bar_w
            vy = val_to_y(val)
            by1 = min(vy, zero_y)
            by2 = max(vy, zero_y)
            if by2 - by1 < 2:
                by1 = by2 - 2
            col = colors[s_idx % len(colors)]
            radius = min(10, int(bar_w / 3), max(2, int((by2 - by1) / 3)))
            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=radius, fill=col)

            # Value label
            v_str = _fmt_num(val)
            vw, vh = _text_size(draw, v_str, f_val)
            if vw <= bar_w + 36 or n_ser == 1:
                tx = bx1 + (bar_w - vw) / 2.0
                ty = by1 - vh - 8 if val >= 0 else by2 + 6
                ty = max(plot_top - 26, min(plot_bottom - 20, ty))
                draw.text((tx, ty), v_str, font=f_val, fill=palette["text"])

        # Category label wrapped cleanly under group
        cat_lines = _wrap_text(draw, cat, f_cat, max(60, int(group_w - 14)), max_lines=2)
        cy = plot_bottom + 14
        for line in cat_lines:
            lw, lh = _text_size(draw, line, f_cat)
            draw.text((gx_center - lw / 2.0, cy), line, font=f_cat, fill=palette["text"])
            cy += lh + 4


def _render_horizontal_bar_chart(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    data: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    categories = data["categories"]
    series = data["series"]
    colors = palette["series"]

    y_cur = top_y
    if len(series) > 1:
        y_cur = _draw_legend(draw, [s["name"] for s in series], colors, 64, y_cur, W - 64, palette)

    f_cat = _load_font(22, bold=True)
    f_axis = _load_font(19)
    f_val = _load_font(20, bold=True)

    # Compute left label column dynamically
    max_lbl_w = max((_text_size(draw, c, f_cat)[0] for c in categories), default=120)
    label_col_w = min(360, max(160, max_lbl_w + 26))
    plot_left = 64 + label_col_w
    plot_right = W - 135
    plot_top = y_cur + 14
    plot_bottom = H - 84

    all_vals = [v for s in series for v in s["values"]]
    axis_min, axis_max, step = _nice_axis(min(all_vals), max(all_vals), ticks=5)
    span = max(1e-9, axis_max - axis_min)

    def val_to_x(v: float) -> float:
        return plot_left + ((v - axis_min) / span) * (plot_right - plot_left)

    # Vertical gridlines
    tick_val = axis_min
    guard = 0
    while tick_val <= axis_max + step * 0.01 and guard < 20:
        xx = int(round(val_to_x(tick_val)))
        is_zero = abs(tick_val) < 1e-6
        draw.line([(xx, plot_top), (xx, plot_bottom)], fill=palette["muted"] if is_zero else palette["grid"], width=2 if is_zero else 1)
        t_str = _fmt_num(tick_val)
        tw, _ = _text_size(draw, t_str, f_axis)
        draw.text((xx - tw / 2.0, plot_bottom + 12), t_str, font=f_axis, fill=palette["muted"])
        tick_val += step
        guard += 1

    n_cats = len(categories)
    n_ser = len(series)
    row_h = (plot_bottom - plot_top) / max(1, n_cats)
    usable_h = row_h * 0.66
    bar_gap = 6 if n_ser > 1 else 0
    bar_h = max(14.0, min(54.0, (usable_h - bar_gap * (n_ser - 1)) / max(1, n_ser)))
    total_bars_h = bar_h * n_ser + bar_gap * (n_ser - 1)
    zero_x = val_to_x(0.0)

    for c_idx, cat in enumerate(categories):
        row_center = plot_top + row_h * (c_idx + 0.5)
        start_y = row_center - total_bars_h / 2.0

        # Category label right-aligned to plot_left - 18
        cat_lines = _wrap_text(draw, cat, f_cat, label_col_w - 22, max_lines=2)
        total_lh = sum(_text_size(draw, ln, f_cat)[1] for ln in cat_lines) + 4 * max(0, len(cat_lines) - 1)
        ly = row_center - total_lh / 2.0
        for ln in cat_lines:
            lw, lh = _text_size(draw, ln, f_cat)
            draw.text((plot_left - lw - 18, ly), ln, font=f_cat, fill=palette["text"])
            ly += lh + 4

        for s_idx, ser in enumerate(series):
            val = ser["values"][c_idx]
            by1 = start_y + s_idx * (bar_h + bar_gap)
            by2 = by1 + bar_h
            vx = val_to_x(val)
            bx1 = min(vx, zero_x)
            bx2 = max(vx, zero_x)
            if bx2 - bx1 < 2:
                bx2 = bx1 + 2
            col = colors[s_idx % len(colors)] if n_ser > 1 else colors[0 if c_idx == 0 else (1 if c_idx == 1 else 0)]
            if n_ser == 1 and c_idx > 0:
                col = _mix(colors[0], (255, 255, 255), min(0.45, c_idx * 0.08))
            radius = min(10, int(bar_h / 3))
            draw.rounded_rectangle([bx1, by1, bx2, by2], radius=radius, fill=col)

            v_str = _fmt_num(val)
            _, vh = _text_size(draw, v_str, f_val)
            draw.text((bx2 + 12, by1 + (bar_h - vh) / 2.0 - 1), v_str, font=f_val, fill=palette["text"])


def _render_line_chart(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    data: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    categories = data["categories"]
    series = data["series"]
    colors = palette["series"]

    y_cur = top_y
    y_cur = _draw_legend(draw, [s["name"] for s in series], colors, 64, y_cur, W - 64, palette)

    plot_left = 128
    plot_right = W - 82
    plot_top = y_cur + 24
    plot_bottom = H - 122

    all_vals = [v for s in series for v in s["values"]]
    axis_min, axis_max, step = _nice_axis(min(all_vals), max(all_vals), ticks=5)
    span = max(1e-9, axis_max - axis_min)

    def val_to_y(v: float) -> float:
        return plot_bottom - ((v - axis_min) / span) * (plot_bottom - plot_top)

    f_axis = _load_font(20)
    f_val = _load_font(19, bold=True)
    f_cat = _load_font(21)

    # Gridlines
    tick_val = axis_min
    guard = 0
    while tick_val <= axis_max + step * 0.01 and guard < 20:
        yy = int(round(val_to_y(tick_val)))
        is_zero = abs(tick_val) < 1e-6
        draw.line([(plot_left, yy), (plot_right, yy)], fill=palette["muted"] if is_zero else palette["grid"], width=2 if is_zero else 1)
        label = _fmt_num(tick_val)
        lw, lh = _text_size(draw, label, f_axis)
        draw.text((plot_left - lw - 14, yy - lh // 2 - 2), label, font=f_axis, fill=palette["muted"])
        tick_val += step
        guard += 1

    n_cats = len(categories)
    if n_cats == 1:
        xs = [(plot_left + plot_right) / 2.0]
    else:
        pad_edge = 36
        usable_w = (plot_right - plot_left) - 2 * pad_edge
        xs = [plot_left + pad_edge + usable_w * (i / (n_cats - 1)) for i in range(n_cats)]

    # Subtle shaded fill under primary series using RGBA overlay
    if series and len(xs) >= 2:
        primary_pts = [(xs[i], val_to_y(series[0]["values"][i])) for i in range(n_cats)]
        poly = primary_pts + [(xs[-1], plot_bottom), (xs[0], plot_bottom)]
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        odraw.polygon(poly, fill=_rgba(colors[0], 34))
        blended = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        img.paste(blended)
        draw = ImageDraw.Draw(img)

    # Polylines + markers + labels
    for s_idx, ser in enumerate(series):
        col = colors[s_idx % len(colors)]
        pts = [(xs[i], val_to_y(ser["values"][i])) for i in range(n_cats)]
        if len(pts) >= 2:
            draw.line(pts, fill=col, width=5, joint="curve")
        for i, (px, py) in enumerate(pts):
            r = 8
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255), outline=col, width=4)
            # Value labels (place above for first series, alternate below for second if close)
            if len(series) <= 3:
                v_str = _fmt_num(ser["values"][i])
                vw, vh = _text_size(draw, v_str, f_val)
                offset_y = -vh - 14 if s_idx % 2 == 0 else 14
                ty = max(plot_top - 22, min(plot_bottom - vh - 6, py + offset_y))
                draw.text((px - vw / 2.0, ty), v_str, font=f_val, fill=col)

    # X-axis category labels
    slot_w = (plot_right - plot_left) / max(1, n_cats)
    for i, cat in enumerate(categories):
        cat_lines = _wrap_text(draw, cat, f_cat, max(64, int(slot_w - 8)), max_lines=2)
        cy = plot_bottom + 16
        for ln in cat_lines:
            lw, lh = _text_size(draw, ln, f_cat)
            draw.text((xs[i] - lw / 2.0, cy), ln, font=f_cat, fill=palette["text"])
            cy += lh + 4


def _render_pie_or_donut_chart(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    data: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
    *,
    is_donut: bool = True,
) -> None:
    W, H = img.size
    categories = data["categories"]
    values = [max(0.0, v) for v in data["series"][0]["values"]]
    total = sum(values)
    colors = palette["series"]

    # Draw pie/donut at 2x supersampled resolution for razor-sharp anti-aliasing
    area_h = H - top_y - 54
    diameter = min(580, area_h - 30)
    cx = 410
    cy = top_y + area_h // 2

    scale = 2
    s_size = (diameter + 40) * scale
    pie_layer = Image.new("RGBA", (s_size, s_size), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pie_layer)
    pad = 20 * scale
    bbox = [pad, pad, s_size - pad, s_size - pad]

    if total <= 0:
        pdraw.ellipse(bbox, fill=_rgba(palette["grid"], 255))
    else:
        angle = -90.0
        for idx, val in enumerate(values):
            sweep = (val / total) * 360.0
            if sweep <= 0.1:
                continue
            col = colors[idx % len(colors)]
            pdraw.pieslice(bbox, start=angle, end=angle + sweep, fill=_rgba(col, 255), outline=(255, 255, 255, 255), width=4 * scale)
            angle += sweep

    if is_donut:
        inner_r = int((diameter * 0.56) / 2.0 * scale)
        sc = s_size // 2
        pdraw.ellipse([sc - inner_r, sc - inner_r, sc + inner_r, sc + inner_r], fill=(255, 255, 255, 255))

    downsampled = pie_layer.resize((diameter + 40, diameter + 40), Image.Resampling.LANCZOS)
    img.paste(downsampled, (cx - (diameter + 40) // 2, cy - (diameter + 40) // 2), downsampled)

    # Center total label for donut
    if is_donut and total > 0:
        f_tot = _load_font(42, bold=True)
        f_lbl = _load_font(21)
        tot_str = _fmt_num(total)
        lbl_str = data["series"][0]["name"] if len(data["series"][0]["name"]) <= 10 else "总计"
        tw, th = _text_size(draw, tot_str, f_tot)
        lw, lh = _text_size(draw, lbl_str, f_lbl)
        _draw_text_bold(draw, (cx - tw / 2.0, cy - th - 2), tot_str, f_tot, palette["primary"], bold_stroke=True)
        draw.text((cx - lw / 2.0, cy + 10), lbl_str, font=f_lbl, fill=palette["muted"])

    # Right-hand crisp legend panel
    leg_x = 760
    leg_right = W - 76
    leg_w = leg_right - leg_x
    n_items = len(categories)
    row_h = min(74, max(46, (area_h - 20) // max(1, n_items)))
    start_y = cy - (row_h * n_items) // 2

    f_name = _load_font(23, bold=True)
    f_val = _load_font(22)

    for idx, (cat, val) in enumerate(zip(categories, values)):
        col = colors[idx % len(colors)]
        ry = start_y + idx * row_h
        # Soft alternating row background
        if idx % 2 == 0:
            draw.rounded_rectangle(
                [leg_x - 14, ry + 4, leg_right, ry + row_h - 6],
                radius=10,
                fill=palette["surface"],
            )
        # Color pill
        draw.rounded_rectangle([leg_x + 4, ry + row_h // 2 - 12, leg_x + 28, ry + row_h // 2 + 12], radius=6, fill=col)

        pct = (val / total * 100.0) if total > 0 else 0.0
        val_text = f"{_fmt_num(val)}  ({pct:.1f}%)"
        vw, vh = _text_size(draw, val_text, f_val)
        draw.text((leg_right - vw - 14, ry + (row_h - vh) // 2 - 2), val_text, font=f_val, fill=palette["text"])

        name_max_w = leg_w - vw - 70
        cat_str = _truncate_line(draw, cat, f_name, max(80, name_max_w))
        _, nh = _text_size(draw, cat_str, f_name)
        draw.text((leg_x + 42, ry + (row_h - nh) // 2 - 2), cat_str, font=f_name, fill=palette["text"])


def render_chart(
    spec: dict[str, Any],
    out_path: str | Path,
    theme: dict[str, Any] | None = None,
) -> Path:
    """Render a crisp 1600×920 high-DPI data chart PNG matching the Word theme."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    palette = resolve_palette(theme)
    data = _normalize_chart_spec(spec)

    img, draw, top_y = _create_canvas(
        1600,
        920,
        palette,
        title=data["title"],
        subtitle=data["subtitle"],
        unit=data["unit"],
    )

    if not data["categories"] or not data["series"]:
        f_empty = _load_font(28)
        msg = "暂无可绘制的数据系列"
        mw, mh = _text_size(draw, msg, f_empty)
        draw.text(((1600 - mw) // 2, (920 - mh) // 2), msg, font=f_empty, fill=palette["muted"])
    elif data["chart_type"] == "bar":
        _render_bar_chart(img, draw, data, palette, top_y)
    elif data["chart_type"] == "horizontal_bar":
        _render_horizontal_bar_chart(img, draw, data, palette, top_y)
    elif data["chart_type"] == "line":
        _render_line_chart(img, draw, data, palette, top_y)
    elif data["chart_type"] == "pie":
        _render_pie_or_donut_chart(img, draw, data, palette, top_y, is_donut=False)
    else:  # donut
        _render_pie_or_donut_chart(img, draw, data, palette, top_y, is_donut=True)

    img.save(out, format="PNG", optimize=True)
    return out


# ---------------------------------------------------------------------------
# Diagram Renderers: flow, architecture, matrix
# ---------------------------------------------------------------------------


def _draw_chevron_arrow(
    draw: ImageDraw.ImageDraw,
    x1: float,
    x2: float,
    cy: float,
    color: tuple[int, int, int],
) -> None:
    mid_x = (x1 + x2) / 2.0
    draw.line([(x1 + 4, cy), (x2 - 8, cy)], fill=color, width=4)
    head = [(x2 - 2, cy), (x2 - 14, cy - 9), (x2 - 14, cy + 9)]
    draw.polygon(head, fill=color)


def _render_flow_diagram(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    spec: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    raw_nodes = spec.get("nodes") or spec.get("steps") or spec.get("items") or []
    nodes: list[dict[str, str]] = []
    for idx, item in enumerate(raw_nodes[:6], 1):
        if isinstance(item, dict):
            nodes.append({
                "title": str(item.get("title") or item.get("name") or f"阶段 {idx}").strip(),
                "detail": str(item.get("detail") or item.get("desc") or item.get("description") or "").strip(),
                "tag": str(item.get("tag") or item.get("badge") or "").strip(),
            })
        else:
            nodes.append({"title": str(item).strip() or f"阶段 {idx}", "detail": "", "tag": ""})

    if not nodes:
        nodes = [
            {"title": "需求输入", "detail": "收集资料与核心目标", "tag": "Step 1"},
            {"title": "结构编排", "detail": "生成逻辑框架与图表", "tag": "Step 2"},
            {"title": "质检交付", "detail": "自动化校验并输出成稿", "tag": "Step 3"},
        ]

    pad_x = 64
    n = len(nodes)
    # 1 row for <= 5 nodes, or compact 6-node horizontal row; 6 fits well in 1600px!
    arrow_gap = 42 if n <= 4 else 32
    usable_w = W - 2 * pad_x
    card_w = (usable_w - arrow_gap * (n - 1)) / n
    card_h = min(440, H - top_y - 96)
    card_y1 = top_y + (H - top_y - 54 - card_h) // 2
    card_y2 = card_y1 + card_h

    f_num = _load_font(26, bold=True)
    f_title = _load_font(26 if n <= 4 else 22, bold=True)
    f_tag = _load_font(17, bold=True)
    f_body = _load_font(21 if n <= 4 else 18)

    colors = palette["series"]

    for idx, node in enumerate(nodes):
        x1 = pad_x + idx * (card_w + arrow_gap)
        x2 = x1 + card_w
        accent_col = palette["primary"] if idx % 2 == 0 else palette["accent"]
        if n >= 5:
            accent_col = colors[idx % min(4, len(colors))]
        soft_fill = _mix(accent_col, (255, 255, 255), 0.92)

        # Subtle card drop shadow
        draw.rounded_rectangle([x1 + 4, card_y1 + 6, x2 + 4, card_y2 + 6], radius=18, fill=(236, 240, 245))
        # Main card body
        draw.rounded_rectangle(
            [x1, card_y1, x2, card_y2],
            radius=18,
            fill=(255, 255, 255),
            outline=palette["border"],
            width=2,
        )
        # Top colored header band
        band_h = 92
        draw.rounded_rectangle(
            [x1 + 2, card_y1 + 2, x2 - 2, card_y1 + band_h],
            radius=16,
            fill=soft_fill,
        )
        draw.rectangle([x1 + 2, card_y1 + band_h - 14, x2 - 2, card_y1 + band_h], fill=soft_fill)
        draw.line([(x1 + 2, card_y1 + band_h), (x2 - 2, card_y1 + band_h)], fill=palette["grid"], width=2)

        # Number badge circle
        badge_r = 26
        bcx = x1 + 24 + badge_r
        bcy = card_y1 + band_h // 2
        draw.ellipse([bcx - badge_r, bcy - badge_r, bcx + badge_r, bcy + badge_r], fill=accent_col)
        num_str = f"{idx + 1:02d}"
        nw, nh = _text_size(draw, num_str, f_num)
        draw.text((bcx - nw / 2.0, bcy - nh / 2.0 - 2), num_str, font=f_num, fill=(255, 255, 255))

        # Optional tag pill top-right inside band
        if node["tag"]:
            tag_max_w = max(50, int(card_w - 110))
            tag_str = _truncate_line(draw, node["tag"], f_tag, tag_max_w)
            tw, th = _text_size(draw, tag_str, f_tag)
            px2 = x2 - 18
            px1 = px2 - tw - 20
            py1 = bcy - (th + 12) // 2
            draw.rounded_rectangle([px1, py1, px2, py1 + th + 12], radius=12, fill=(255, 255, 255), outline=accent_col, width=2)
            draw.text((px1 + 10, py1 + 5), tag_str, font=f_tag, fill=accent_col)

        # Node title
        inner_pad = 22
        inner_w = int(card_w - inner_pad * 2)
        ty = card_y1 + band_h + 24
        title_lines = _wrap_text(draw, node["title"], f_title, inner_w, max_lines=3)
        for ln in title_lines:
            _draw_text_bold(draw, (x1 + inner_pad, ty), ln, f_title, palette["text"], bold_stroke=True)
            _, lh = _text_size(draw, ln, f_title)
            ty += lh + 8

        # Small accent divider
        draw.rounded_rectangle([x1 + inner_pad, ty + 4, x1 + inner_pad + 44, ty + 9], radius=2, fill=accent_col)
        ty += 24

        # Node detail description (cleanly bounded within card height)
        if node["detail"]:
            avail_h = int(card_y2 - ty - 22)
            line_h = _text_size(draw, "中", f_body)[1] + 10
            max_body_lines = max(2, avail_h // max(20, line_h))
            body_lines = _wrap_text(draw, node["detail"], f_body, inner_w, max_lines=max_body_lines)
            for ln in body_lines:
                if ty + line_h > card_y2 - 14:
                    break
                draw.text((x1 + inner_pad, ty), ln, font=f_body, fill=palette["muted"])
                ty += line_h

        # Connector arrow to next card
        if idx < n - 1:
            _draw_chevron_arrow(draw, x2 + 4, x2 + arrow_gap - 4, (card_y1 + card_y2) / 2.0, palette["primary"])


def _render_architecture_diagram(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    spec: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    raw_layers = spec.get("layers") or []
    if not raw_layers and spec.get("nodes"):
        # Gracefully map nodes -> layers
        for node in spec["nodes"]:
            if isinstance(node, dict):
                comps = node.get("components") or (
                    [c.strip() for c in str(node.get("detail") or "").split("、") if c.strip()]
                    if node.get("detail") else []
                )
                raw_layers.append({
                    "name": node.get("name") or node.get("title") or "架构层",
                    "components": comps or [node.get("tag") or "核心模块"],
                    "note": node.get("note") or node.get("tag") or "",
                })

    layers: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_layers[:5], 1):
        if isinstance(item, dict):
            comps = [str(c).strip() for c in (item.get("components") or item.get("items") or []) if str(c).strip()]
            layers.append({
                "name": str(item.get("name") or item.get("title") or f"第 {idx} 层").strip(),
                "components": comps or ["核心服务"],
                "note": str(item.get("note") or item.get("detail") or "").strip(),
            })

    if not layers:
        layers = [
            {"name": "接入与交互层", "components": ["Web 工作台", "OpenAPI 网关", "SSO 鉴权"], "note": "统一入口"},
            {"name": "智能编排层", "components": ["任务规划引擎", "模板路由", "质量门禁"], "note": "核心大脑"},
            {"name": "存储与基础设施", "components": ["对象存储", "关系数据库", "审计日志"], "note": "底座支撑"},
        ]

    pad_x = 64
    n = len(layers)
    gap_y = 26 if n <= 4 else 20
    avail_h = H - top_y - 54
    layer_h = (avail_h - gap_y * (n - 1)) / n

    left_w = 310
    right_x1 = pad_x + left_w + 18
    right_x2 = W - pad_x
    colors = palette["series"]

    f_layer = _load_font(24 if n <= 4 else 21, bold=True)
    f_note = _load_font(17)
    f_pill = _load_font(21 if n <= 4 else 19, bold=True)

    for idx, layer in enumerate(layers):
        y1 = top_y + idx * (layer_h + gap_y)
        y2 = y1 + layer_h
        col = colors[idx % min(4, len(colors))]
        soft_bg = _mix(col, (255, 255, 255), 0.91)
        pill_border = _mix(col, (255, 255, 255), 0.55)

        # Left accent layer badge
        draw.rounded_rectangle([pad_x, y1, pad_x + left_w, y2], radius=16, fill=col)
        name_lines = _wrap_text(draw, layer["name"], f_layer, left_w - 36, max_lines=2)
        note_lines = _wrap_text(draw, layer["note"], f_note, left_w - 36, max_lines=2) if layer["note"] else []

        block_h = sum(_text_size(draw, ln, f_layer)[1] + 4 for ln in name_lines)
        if note_lines:
            block_h += 6 + sum(_text_size(draw, ln, f_note)[1] + 2 for ln in note_lines)
        ty = y1 + (layer_h - block_h) / 2.0
        fg_main = (255, 255, 255) if _is_dark(col) else palette["text"]
        fg_sub = _mix(fg_main, col, 0.25)

        for ln in name_lines:
            _draw_text_bold(draw, (pad_x + 22, ty), ln, f_layer, fg_main, bold_stroke=False)
            ty += _text_size(draw, ln, f_layer)[1] + 4
        if note_lines:
            ty += 6
            for ln in note_lines:
                draw.text((pad_x + 22, ty), ln, font=f_note, fill=fg_sub)
                ty += _text_size(draw, ln, f_note)[1] + 2

        # Right rounded container
        draw.rounded_rectangle(
            [right_x1, y1, right_x2, y2],
            radius=16,
            fill=soft_bg,
            outline=pill_border,
            width=2,
        )

        # Lay out component pills evenly in 1 or 2 rows inside right container
        comps = layer["components"][:8]
        inner_x1 = right_x1 + 22
        inner_x2 = right_x2 - 22
        inner_w = inner_x2 - inner_x1
        inner_h = layer_h - 28

        rows_of_pills = [comps] if len(comps) <= 4 else [comps[: (len(comps) + 1) // 2], comps[(len(comps) + 1) // 2 :]]
        n_prows = len(rows_of_pills)
        prow_gap = 12
        pill_h = min(68, (inner_h - prow_gap * (n_prows - 1)) / n_prows)
        total_ph = pill_h * n_prows + prow_gap * (n_prows - 1)
        py_start = y1 + (layer_h - total_ph) / 2.0

        for r_i, row_items in enumerate(rows_of_pills):
            m = len(row_items)
            pgap = 16
            pill_w = (inner_w - pgap * (m - 1)) / max(1, m)
            py1 = py_start + r_i * (pill_h + prow_gap)
            py2 = py1 + pill_h
            for c_i, comp in enumerate(row_items):
                px1 = inner_x1 + c_i * (pill_w + pgap)
                px2 = px1 + pill_w
                draw.rounded_rectangle(
                    [px1, py1, px2, py2],
                    radius=12,
                    fill=(255, 255, 255),
                    outline=pill_border,
                    width=2,
                )
                # Left small color accent dot inside pill
                dot_y = (py1 + py2) / 2.0
                draw.ellipse([px1 + 14, dot_y - 5, px1 + 24, dot_y + 5], fill=col)
                label = _truncate_line(draw, comp, f_pill, max(40, int(pill_w - 44)))
                lw, lh = _text_size(draw, label, f_pill)
                tx = px1 + 32 + max(0.0, (pill_w - 44 - lw) / 2.0)
                draw.text((tx, dot_y - lh / 2.0 - 2), label, font=f_pill, fill=palette["text"])

        # Subtle vertical connector indicator between layers
        if idx < n - 1:
            mid_x = (right_x1 + right_x2) / 2.0
            cy1 = y2 + 4
            cy2 = y2 + gap_y - 4
            draw.line([(mid_x, cy1), (mid_x, cy2)], fill=palette["muted"], width=3)
            draw.polygon([(mid_x, cy2 + 1), (mid_x - 7, cy2 - 8), (mid_x + 7, cy2 - 8)], fill=palette["muted"])


def _render_matrix_diagram(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    spec: dict[str, Any],
    palette: dict[str, Any],
    top_y: int,
) -> None:
    W, H = img.size
    x_label = str(spec.get("x_label") or "实施复杂度 / 投入周期 →").strip()
    y_label = str(spec.get("y_label") or "业务价值 / 战略影响").strip()
    raw_quads = spec.get("quadrants") or []
    quads: list[dict[str, Any]] = []
    for idx in range(4):
        if idx < len(raw_quads) and isinstance(raw_quads[idx], dict):
            q = raw_quads[idx]
            items = [str(x).strip() for x in (q.get("items") or q.get("points") or []) if str(x).strip()]
            quads.append({
                "title": str(q.get("title") or q.get("name") or f"象限 {idx + 1}").strip(),
                "items": items,
            })
        else:
            quads.append({"title": f"象限 {idx + 1}", "items": ["核心策略待补充"]})

    # Layout 2x2 grid with crisp left Y-axis and bottom X-axis
    axis_x = 128
    axis_bottom = H - 84
    grid_left = axis_x + 28
    grid_right = W - 76
    grid_top = top_y + 18
    grid_bottom = axis_bottom - 24

    # Draw Y axis arrow (bottom -> top)
    draw.line([(axis_x, axis_bottom), (axis_x, grid_top - 4)], fill=palette["primary"], width=4)
    draw.polygon([(axis_x, grid_top - 12), (axis_x - 9, grid_top + 4), (axis_x + 9, grid_top + 4)], fill=palette["primary"])

    # Draw X axis arrow (left -> right)
    draw.line([(axis_x, axis_bottom), (grid_right + 8, axis_bottom)], fill=palette["primary"], width=4)
    draw.polygon([(grid_right + 16, axis_bottom), (grid_right, axis_bottom - 9), (grid_right, axis_bottom + 9)], fill=palette["primary"])

    # Axis labels
    f_axis = _load_font(21, bold=True)
    xw, xh = _text_size(draw, x_label, f_axis)
    draw.text(((grid_left + grid_right - xw) / 2.0, axis_bottom + 14), x_label, font=f_axis, fill=palette["primary"])

    # Vertical Y label (stacked chars cleanly on left margin)
    y_chars = list(y_label[:12])
    ch_h = 26
    y_start = (grid_top + grid_bottom) / 2.0 - (len(y_chars) * ch_h) / 2.0
    for i, ch in enumerate(y_chars):
        cw, _ = _text_size(draw, ch, f_axis)
        draw.text((axis_x - 44 - cw / 2.0, y_start + i * ch_h), ch, font=f_axis, fill=palette["primary"])

    # 4 quadrant cards
    gap = 24
    qw = (grid_right - grid_left - gap) / 2.0
    qh = (grid_bottom - grid_top - gap) / 2.0

    quad_accents = [
        palette["primary"],
        palette["accent"],
        _mix(palette["primary"], (15, 118, 110), 0.6),
        (100, 116, 139),
    ]

    f_qtitle = _load_font(25, bold=True)
    f_item = _load_font(20)

    positions = [
        (0, 0),  # top-left
        (1, 0),  # top-right
        (0, 1),  # bottom-left
        (1, 1),  # bottom-right
    ]

    for idx, (col_i, row_i) in enumerate(positions):
        q = quads[idx]
        qx1 = grid_left + col_i * (qw + gap)
        qy1 = grid_top + row_i * (qh + gap)
        qx2 = qx1 + qw
        qy2 = qy1 + qh
        acc = quad_accents[idx]
        tint = _mix(acc, (255, 255, 255), 0.91)

        draw.rounded_rectangle([qx1, qy1, qx2, qy2], radius=16, fill=tint, outline=_mix(acc, (255, 255, 255), 0.6), width=2)
        # Top accent stripe
        draw.rounded_rectangle([qx1 + 16, qy1 + 14, qx1 + 78, qy1 + 21], radius=3, fill=acc)

        inner_x = qx1 + 24
        inner_w = int(qw - 48)
        ty = qy1 + 34
        qtitle = _truncate_line(draw, q["title"], f_qtitle, inner_w)
        _draw_text_bold(draw, (inner_x, ty), qtitle, f_qtitle, palette["text"], bold_stroke=True)
        _, th = _text_size(draw, qtitle, f_qtitle)
        ty += th + 16

        line_h = _text_size(draw, "中", f_item)[1] + 10
        for item_text in q["items"][:5]:
            if ty + line_h > qy2 - 16:
                break
            wrapped = _wrap_text(draw, f"• {item_text}", f_item, inner_w, max_lines=2)
            for ln in wrapped:
                if ty + line_h > qy2 - 14:
                    break
                draw.text((inner_x, ty), ln, font=f_item, fill=palette["text"])
                ty += line_h
            ty += 4


def render_diagram(
    spec: dict[str, Any],
    out_path: str | Path,
    theme: dict[str, Any] | None = None,
) -> Path:
    """Render a crisp 1600×920 high-DPI architecture/flow/matrix diagram PNG."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    palette = resolve_palette(theme)

    raw_type = str(spec.get("diagram_type") or spec.get("type") or "flow").strip().lower()
    type_map = {
        "flow": "flow",
        "process": "flow",
        "steps": "flow",
        "timeline": "flow",
        "architecture": "architecture",
        "arch": "architecture",
        "layers": "architecture",
        "system": "architecture",
        "matrix": "matrix",
        "quadrant": "matrix",
        "2x2": "matrix",
    }
    dtype = type_map.get(raw_type, "flow")
    title = str(spec.get("title") or "结构示意图").strip()
    subtitle = str(spec.get("subtitle") or "").strip()

    img, draw, top_y = _create_canvas(1600, 920, palette, title=title, subtitle=subtitle)

    if dtype == "architecture":
        _render_architecture_diagram(img, draw, spec, palette, top_y)
    elif dtype == "matrix":
        _render_matrix_diagram(img, draw, spec, palette, top_y)
    else:
        _render_flow_diagram(img, draw, spec, palette, top_y)

    img.save(out, format="PNG", optimize=True)
    return out
