"""Declarative Slide Spec -> Editable Office-Agent PPTX Workspace Compiler.

Instead of asking an LLM to emit brittle, raw ``pptxgenjs`` coordinates from
scratch, this compiler accepts a clean declarative ``DeckSpec`` JSON object and
writes a full, editable Office-Agent workspace:

  - ``artifact.json``        Workspace manifest
  - ``deck-spec.json``       Normalized declarative slide specification
  - ``brief.md``             Executive brief & source notes
  - ``outline.md``           Human-readable slide-by-slide outline
  - ``theme.js``             Palette & typography tokens (for ``deck_workspace.js``)
  - ``build.js``             Readable, modular PptxGenJS renderer
  - ``anim.json``            Matching OOXML animation choreography
  - ``decision-record.json`` Audit trail for QA & template provenance

Every layout uses explicit geometry on a 13.333 × 7.5" ``LAYOUT_WIDE`` canvas
and pre-computes font sizes against the exact CJK/ASCII line-height heuristic
used by ``qa_check.py``, preventing text overflow and overlapping boxes.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.templates.registry import (
    get_default_template,
    get_template,
    normalize_hex,
)

SUPPORTED_LAYOUTS: tuple[str, ...] = (
    "cover",
    "agenda",
    "kpi_grid",
    "two_column",
    "process",
    "cards",
    "chart_insight",
    "table_summary",
    "quote",
    "closing",
)

_LAYOUT_ALIASES: dict[str, str] = {
    "cover": "cover",
    "title": "cover",
    "hero": "cover",
    "agenda": "agenda",
    "toc": "agenda",
    "roadmap": "agenda",
    "overview": "agenda",
    "kpi_grid": "kpi_grid",
    "kpi": "kpi_grid",
    "metrics": "kpi_grid",
    "stats": "kpi_grid",
    "two_column": "two_column",
    "comparison": "two_column",
    "compare": "two_column",
    "split": "two_column",
    "before_after": "two_column",
    "process": "process",
    "timeline": "process",
    "steps": "process",
    "workflow": "process",
    "flow": "process",
    "cards": "cards",
    "feature_grid": "cards",
    "grid": "cards",
    "pillars": "cards",
    "bullets": "cards",
    "chart_insight": "chart_insight",
    "chart": "chart_insight",
    "data": "chart_insight",
    "analytics": "chart_insight",
    "table_summary": "table_summary",
    "table": "table_summary",
    "matrix": "table_summary",
    "quote": "quote",
    "statement": "quote",
    "thesis": "quote",
    "highlight": "quote",
    "closing": "closing",
    "cta": "closing",
    "next_steps": "closing",
    "summary": "closing",
    "end": "closing",
}

_PLACEHOLDER_PAT = re.compile(r"TODO|xxx|lorem|\[insert|占位|待补充", re.IGNORECASE)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean_text(value: Any, fallback: str = "") -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        return fallback
    if _PLACEHOLDER_PAT.search(text):
        text = _PLACEHOLDER_PAT.sub("核心信息", text)
    return text


def _char_w_pt(ch: str, pt: float) -> float:
    return pt * (1.0 if ord(ch) > 0x2E7F else 0.55)


def _estimate_height_in(text: str, box_w_in: float, pt: float) -> float:
    """Mirror ``qa_check.py``'s ``est_text_height_in`` for guaranteed fit."""
    usable_w = max(box_w_in - 0.12, 0.2)
    total_lines = 0.0
    for paragraph in (text or "").split("\n"):
        if not paragraph:
            total_lines += 1.0
            continue
        line_w = sum(_char_w_pt(ch, pt) for ch in paragraph) / 72.0
        total_lines += max(1.0, math.ceil(line_w / usable_w * 100) / 100)
    return total_lines * pt * 1.35 / 72.0


def _fit_text(
    text: str,
    box_w_in: float,
    box_h_in: float,
    preferred_pt: float,
    min_pt: float = 10.0,
) -> tuple[str, float]:
    """Scale font size down until text fits comfortably inside ``box_h_in``.

    Leaves a safety cushion below ``qa_check.py``'s 1.12x overflow threshold.
    """
    cleaned = _clean_text(text)
    if not cleaned:
        return "", preferred_pt
    target_h = box_h_in * 0.98
    pt = float(preferred_pt)
    while pt > min_pt and _estimate_height_in(cleaned, box_w_in, pt) > target_h:
        pt = round(pt - 1.0, 1)
    # If text is still extraordinarily long even at min_pt, trim cleanly.
    if _estimate_height_in(cleaned, box_w_in, pt) > box_h_in * 1.05:
        words_or_chars = cleaned
        lo, hi = 12, len(words_or_chars)
        best = words_or_chars[:lo]
        while lo <= hi:
            mid = (lo + hi) // 2
            candidate = words_or_chars[:mid].rstrip(" ，。；,.;") + "…"
            if _estimate_height_in(candidate, box_w_in, pt) <= target_h:
                best = candidate
                lo = mid + 1
            else:
                hi = mid - 1
        cleaned = best
    return cleaned, pt


def _is_dark_hex(hex_no_hash: str) -> bool:
    r, g, b = int(hex_no_hash[0:2], 16), int(hex_no_hash[2:4], 16), int(hex_no_hash[4:6], 16)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 130


def _mix_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    a = [int(hex_a[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b[i:i + 2], 16) for i in (0, 2, 4)]
    out = [max(0, min(255, round(x * (1 - weight_b) + y * weight_b))) for x, y in zip(a, b)]
    return "".join(f"{c:02X}" for c in out)


def _resolve_theme_tokens(template_id: str | None, palette_override: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build normalized theme tokens (6-char uppercase hex without ``#``)."""
    tpl = get_template(template_id) if template_id else None
    if tpl is None or tpl.get("artifact_type") != "pptx":
        tpl = get_default_template("pptx")

    pal = copy.deepcopy(tpl.get("palette", {}))
    if isinstance(palette_override, dict):
        pal.update({k: v for k, v in palette_override.items() if v is not None})

    bg = normalize_hex(pal.get("bg"), with_hash=False, fallback="FBF9F5")
    dark_canvas = _is_dark_hex(bg)
    surface = normalize_hex(
        pal.get("surface"),
        with_hash=False,
        fallback=_mix_hex(bg, "FFFFFF", 0.08) if dark_canvas else _mix_hex(bg, "000000", 0.04),
    )
    primary = normalize_hex(pal.get("primary"), with_hash=False, fallback="1E3A5F")
    accent = normalize_hex(pal.get("accent"), with_hash=False, fallback="C86D3B")
    text = normalize_hex(pal.get("text"), with_hash=False, fallback="F8FAFC" if dark_canvas else "1C2430")
    muted = normalize_hex(pal.get("muted"), with_hash=False, fallback="94A3B8" if dark_canvas else "5E6B7A")
    line = normalize_hex(pal.get("line"), with_hash=False, fallback="334155" if dark_canvas else "DFD9CE")

    raw_series = pal.get("series") or [primary, accent, _mix_hex(primary, "FFFFFF", 0.35)]
    series = [normalize_hex(str(c), with_hash=False, fallback=primary) for c in raw_series if c]
    if len(series) < 3:
        series.extend([accent, _mix_hex(primary, "FFFFFF", 0.35)])

    bg_style = str(pal.get("background_style") or "architectural").strip().lower()
    if bg_style not in {"solid", "architectural", "orbital", "silk"}:
        bg_style = "architectural"

    on_primary = "FFFFFF" if _is_dark_hex(primary) else "111827"
    dark_token = bg if dark_canvas else _mix_hex(primary, "000000", 0.35)

    tokens = {
        "PALETTE_ID": tpl["id"],
        "NAME": tpl.get("name", tpl["id"]),
        "BG": bg,
        "DARK": dark_token,
        "SURFACE": surface,
        "CARD": surface,
        "PRIMARY": primary,
        "ACCENT": accent,
        "TEXT": text,
        "MUTED": muted,
        "LINE": line,
        "ON_PRIMARY": on_primary,
        "SERIES": series[:6],
        "BACKGROUND_STYLE": bg_style,
        "IS_DARK": dark_canvas,
        "W": 13.333333,
        "H": 7.5,
        "M": 0.65,
        "FONT": str(pal.get("font") or "Noto Sans CJK SC"),
        "FONT_DISPLAY": str(pal.get("font_display") or pal.get("font") or "Noto Sans CJK SC"),
        "FONT_LATIN": "Noto Sans",
    }
    return tpl, tokens


# ---------------------------------------------------------------------------
# Slide Normalization & Layout Spec Preparation
# ---------------------------------------------------------------------------


def _normalize_slide(raw: dict[str, Any], index: int, deck_title: str, deck_subtitle: str) -> dict[str, Any]:
    """Normalize arbitrary LLM slide dictionaries into clean, typed layout specs."""
    raw_layout = str(raw.get("layout") or ("cover" if index == 1 else "cards")).strip().lower()
    layout = _LAYOUT_ALIASES.get(raw_layout, "cards")
    title = _clean_text(raw.get("title"), fallback=deck_title if index == 1 else f"核心章节 {index}")
    subtitle = _clean_text(raw.get("subtitle") or raw.get("lead"), fallback=deck_subtitle if index == 1 else "")
    eyebrow = _clean_text(raw.get("eyebrow") or raw.get("section") or raw.get("tag"), fallback="")
    footer = _clean_text(raw.get("footer") or raw.get("source"), fallback="")
    takeaway = _clean_text(raw.get("takeaway") or raw.get("highlight") or raw.get("callout"), fallback="")
    notes = _clean_text(
        raw.get("notes") or raw.get("speaker_notes"),
        fallback=f"第 {index} 页讲解要点：围绕「{title}」展开核心结论与支撑依据。",
    )

    slide: dict[str, Any] = {
        "index": index,
        "layout": layout,
        "eyebrow": eyebrow,
        "title": title,
        "subtitle": subtitle,
        "takeaway": takeaway,
        "footer": footer,
        "notes": notes,
    }

    if layout == "cover":
        meta_raw = raw.get("meta") or raw.get("metadata") or []
        if isinstance(meta_raw, str):
            meta = [meta_raw]
        elif isinstance(meta_raw, list):
            meta = [_clean_text(m) for m in meta_raw if _clean_text(m)]
        elif isinstance(meta_raw, dict):
            meta = [f"{k}: {v}" for k, v in meta_raw.items() if v]
        else:
            meta = []
        slide["meta"] = meta[:4]

    elif layout == "agenda":
        raw_items = raw.get("items") or raw.get("sections") or raw.get("points") or []
        items = []
        for idx, item in enumerate(raw_items[:6], 1):
            if isinstance(item, dict):
                items.append({
                    "num": _clean_text(item.get("num") or item.get("step"), fallback=f"{idx:02d}"),
                    "title": _clean_text(item.get("title") or item.get("name") or item.get("label"), fallback=f"议题 {idx}"),
                    "desc": _clean_text(item.get("desc") or item.get("summary") or item.get("detail"), fallback=""),
                })
            else:
                items.append({"num": f"{idx:02d}", "title": _clean_text(item, fallback=f"议题 {idx}"), "desc": ""})
        if not items:
            items = [
                {"num": "01", "title": "背景与关键问题", "desc": "明确决策背景、现状痛点与业务边界"},
                {"num": "02", "title": "总体方案与核心能力", "desc": "展示关键路径、指标证据与差异化优势"},
                {"num": "03", "title": "实施路线与验收计划", "desc": "分阶段里程碑、风险控制与下一步动作"},
            ]
        slide["items"] = items

    elif layout == "kpi_grid":
        raw_metrics = raw.get("metrics") or raw.get("kpis") or raw.get("items") or []
        metrics = []
        for item in raw_metrics[:4]:
            if isinstance(item, dict):
                metrics.append({
                    "value": _clean_text(item.get("value") or item.get("number") or item.get("metric"), fallback="--"),
                    "label": _clean_text(item.get("label") or item.get("title") or item.get("name"), fallback="核心指标"),
                    "delta": _clean_text(item.get("delta") or item.get("trend") or item.get("change"), fallback=""),
                    "detail": _clean_text(item.get("detail") or item.get("desc") or item.get("context"), fallback=""),
                })
        if not metrics:
            metrics = [
                {"value": "3x", "label": "交付效率提升", "delta": "环比提速", "detail": "自动化编排缩短初稿周期"},
                {"value": "100%", "label": "源码可编辑率", "delta": "零锁定", "detail": "支持团队持续协作改稿"},
                {"value": "0 项", "label": "版面质检异常", "delta": "自动校验", "detail": "内置越界、重叠与动效门禁"},
            ]
        slide["metrics"] = metrics

    elif layout == "two_column":
        cols = raw.get("columns") or []
        if not cols and (raw.get("left") or raw.get("right")):
            cols = [raw.get("left") or {}, raw.get("right") or {}]
        normalized_cols = []
        for idx, col in enumerate(cols[:2]):
            if isinstance(col, dict):
                pts = col.get("points") or col.get("bullets") or col.get("items") or []
                if isinstance(pts, str):
                    pts = [pts]
                normalized_cols.append({
                    "badge": _clean_text(col.get("badge") or col.get("tag"), fallback="方案对比" if idx == 0 else "目标状态"),
                    "title": _clean_text(col.get("title") or col.get("heading"), fallback=f"维度 {idx + 1}"),
                    "points": [_clean_text(p) for p in pts if _clean_text(p)][:5],
                })
            elif isinstance(col, list):
                normalized_cols.append({
                    "badge": f"视角 {idx + 1}",
                    "title": f"对比维度 {idx + 1}",
                    "points": [_clean_text(p) for p in col if _clean_text(p)][:5],
                })
        while len(normalized_cols) < 2:
            i = len(normalized_cols) + 1
            normalized_cols.append({
                "badge": "现状" if i == 1 else "优化方案",
                "title": "关键挑战" if i == 1 else "升级路径",
                "points": ["明确当前瓶颈与决策约束", "建立可验证的量化对比基线"],
            })
        slide["columns"] = normalized_cols

    elif layout == "process":
        raw_steps = raw.get("steps") or raw.get("stages") or raw.get("items") or raw.get("timeline") or []
        steps = []
        for idx, st in enumerate(raw_steps[:5], 1):
            if isinstance(st, dict):
                steps.append({
                    "step": _clean_text(st.get("step") or st.get("phase") or st.get("time"), fallback=f"0{idx}"),
                    "title": _clean_text(st.get("title") or st.get("name"), fallback=f"阶段 {idx}"),
                    "desc": _clean_text(st.get("desc") or st.get("detail") or st.get("summary"), fallback="明确阶段交付与验收标准"),
                })
            else:
                steps.append({"step": f"0{idx}", "title": _clean_text(st, fallback=f"阶段 {idx}"), "desc": ""})
        if len(steps) < 3:
            defaults = [
                {"step": "01", "title": "需求与资料解析", "desc": "汇聚已有文档、数据与业务目标"},
                {"step": "02", "title": "结构化方案构建", "desc": "统一视觉体系并生成可编辑源码"},
                {"step": "03", "title": "质检渲染与交付", "desc": "自动化校验版面并持续迭代改稿"},
            ]
            steps = (steps + defaults)[:3]
        slide["steps"] = steps

    elif layout == "cards":
        raw_cards = raw.get("cards") or raw.get("items") or raw.get("features") or raw.get("points") or []
        cards = []
        for idx, card in enumerate(raw_cards[:4], 1):
            if isinstance(card, dict):
                body = card.get("body") or card.get("desc") or card.get("summary") or card.get("detail")
                if not body and isinstance(card.get("points"), list):
                    body = "\n".join(f"• {_clean_text(p)}" for p in card["points"][:3] if _clean_text(p))
                cards.append({
                    "tag": _clean_text(card.get("tag") or card.get("badge"), fallback=f"0{idx}"),
                    "title": _clean_text(card.get("title") or card.get("name"), fallback=f"核心要点 {idx}"),
                    "body": _clean_text(body, fallback="结合真实业务数据与客户约束说明落地方式。"),
                })
            else:
                cards.append({
                    "tag": f"0{idx}",
                    "title": f"要点 {idx}",
                    "body": _clean_text(card, fallback="关键内容说明"),
                })
        if not cards:
            cards = [
                {"tag": "01", "title": "决策导向叙事", "body": "每页围绕单一结论组织论据，避免信息堆砌。"},
                {"tag": "02", "title": "统一视觉规范", "body": "全套幻灯片共享一致色彩、字体与留白节奏。"},
                {"tag": "03", "title": "可追溯与可编辑", "body": "保留完整工程源码，随时支持二次修改与换肤。"},
            ]
        slide["cards"] = cards

    elif layout == "chart_insight":
        chart_raw = raw.get("chart") if isinstance(raw.get("chart"), dict) else {}
        chart_type = str(chart_raw.get("type") or raw.get("chart_type") or "bar").strip().lower()
        if chart_type not in {"bar", "line", "pie", "doughnut"}:
            chart_type = "bar"
        labels = [str(x) for x in (chart_raw.get("labels") or raw.get("labels") or ["Q1", "Q2", "Q3", "Q4"])]
        series_raw = chart_raw.get("series") or raw.get("series")
        series: list[dict[str, Any]] = []
        if isinstance(series_raw, list) and series_raw:
            for s_idx, item in enumerate(series_raw[:4], 1):
                if isinstance(item, dict):
                    vals = [float(v) for v in (item.get("values") or item.get("data") or [])]
                    if vals:
                        series.append({
                            "name": _clean_text(item.get("name"), fallback=f"系列 {s_idx}"),
                            "values": vals,
                        })
        elif chart_raw.get("values") or raw.get("values"):
            vals = [float(v) for v in (chart_raw.get("values") or raw.get("values"))]
            series.append({"name": _clean_text(chart_raw.get("series_name") or "核心指标"), "values": vals})
        if not series:
            series = [{"name": "核心指标", "values": [24, 38, 52, 74]}]
        # Align lengths of labels and values.
        n_pts = min(len(labels), min(len(s["values"]) for s in series))
        if n_pts == 0:
            labels = ["Q1", "Q2", "Q3", "Q4"]
            series = [{"name": "核心指标", "values": [24, 38, 52, 74]}]
        else:
            labels = labels[:n_pts]
            for s in series:
                s["values"] = s["values"][:n_pts]

        insights_raw = raw.get("insights") or raw.get("points") or raw.get("items") or []
        insights = []
        for idx, ins in enumerate(insights_raw[:3], 1):
            if isinstance(ins, dict):
                insights.append({
                    "title": _clean_text(ins.get("title") or ins.get("label"), fallback=f"洞察 {idx}"),
                    "detail": _clean_text(ins.get("detail") or ins.get("desc") or ins.get("text"), fallback="结合数据走势提炼关键业务结论。"),
                })
            else:
                insights.append({"title": f"关键洞察 {idx}", "detail": _clean_text(ins)})
        if not insights:
            insights = [
                {"title": "持续增长趋势", "detail": "各阶段核心指标保持稳健上升，验证方案有效性。"},
                {"title": "结构优化贡献", "detail": "关键环节效率提升成为后期增长的主要驱动力。"},
            ]
        slide["chart"] = {
            "type": chart_type,
            "title": _clean_text(chart_raw.get("title"), fallback=""),
            "labels": labels,
            "series": series,
        }
        slide["insights"] = insights

    elif layout == "table_summary":
        headers = [_clean_text(h) for h in (raw.get("headers") or [])]
        raw_rows = raw.get("rows") or []
        rows: list[list[str]] = []
        if raw_rows and not headers and isinstance(raw_rows[0], list):
            headers = [_clean_text(h) for h in raw_rows[0]]
            raw_rows = raw_rows[1:]
        for row in raw_rows[:7]:
            if isinstance(row, list):
                rows.append([_clean_text(c) for c in row])
        if not headers:
            headers = ["评估维度", "当前方案", "升级方案", "预期收益"]
        if not rows:
            rows = [
                ["制作周期", "2–3 天人工排版", "分钟级自动成稿", "效率提升 5x"],
                ["视觉一致性", "依赖个人经验", "模板 Token 强约束", "零样式漂移"],
                ["二次修改", "手工逐页调整", "源码级一键换肤改稿", "维护成本降低"],
            ]
        col_count = max(len(headers), max((len(r) for r in rows), default=len(headers)))
        headers = (headers + [""] * col_count)[:col_count]
        rows = [(r + [""] * col_count)[:col_count] for r in rows]
        slide["headers"] = headers
        slide["rows"] = rows

    elif layout == "quote":
        slide["quote"] = _clean_text(raw.get("quote") or raw.get("statement") or title)
        slide["attribution"] = _clean_text(raw.get("attribution") or raw.get("author") or subtitle)

    elif layout == "closing":
        raw_actions = raw.get("actions") or raw.get("next_steps") or raw.get("items") or raw.get("points") or []
        actions = []
        for idx, act in enumerate(raw_actions[:3], 1):
            if isinstance(act, dict):
                actions.append({
                    "num": f"0{idx}",
                    "title": _clean_text(act.get("title") or act.get("action"), fallback=f"下一步 {idx}"),
                    "detail": _clean_text(act.get("detail") or act.get("desc") or act.get("owner"), fallback=""),
                })
            else:
                actions.append({"num": f"0{idx}", "title": _clean_text(act), "detail": ""})
        if not actions:
            actions = [
                {"num": "01", "title": "确认核心目标与范围", "detail": "对齐关键指标与优先落地场景"},
                {"num": "02", "title": "启动小范围试点验证", "detail": "2 周内完成真实业务数据跑通"},
                {"num": "03", "title": "复盘验收与全面推广", "detail": "基于量化结果沉淀标准模板"},
            ]
        slide["actions"] = actions
        slide["contact"] = _clean_text(raw.get("contact") or raw.get("footer"), fallback="")

    return slide


def _precompute_typography_and_anim(
    slides: list[dict[str, Any]],
    motion_style: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Attach safe fitted font sizes to every slide and build matching ``anim.json``."""
    W_USABLE = 12.03
    anim_slides: dict[str, list[dict[str, Any]]] = {}
    dur = 520 if motion_style == "narrative" else 360
    stagger = 140 if motion_style == "narrative" else 90

    enriched: list[dict[str, Any]] = []
    for slide in slides:
        s = copy.deepcopy(slide)
        idx = s["index"]
        layout = s["layout"]
        effects: list[dict[str, Any]] = []

        if layout == "cover":
            s["title"], s["_title_pt"] = _fit_text(s["title"], 10.6, 1.85, 42, 24)
            s["subtitle"], s["_sub_pt"] = _fit_text(s["subtitle"], 10.2, 1.0, 19, 13)
            effects.extend([
                {"target": f"s{idx}-title", "effect": "fade", "dur": dur + 120},
                {"target": f"s{idx}-subtitle", "effect": "fade", "dur": dur, "delay": 100},
            ])
            if s.get("meta"):
                effects.append({"target": f"s{idx}-meta", "effect": "fade", "dur": dur, "delay": 120})

        elif layout == "quote":
            s["quote"], s["_quote_pt"] = _fit_text(s["quote"], 10.0, 2.6, 30, 18)
            s["attribution"], s["_attr_pt"] = _fit_text(s["attribution"], 9.5, 0.55, 15, 11)
            effects.append({"target": f"s{idx}-quote", "effect": "fade", "dur": dur + 150})
            if s["attribution"]:
                effects.append({"target": f"s{idx}-attr", "effect": "fade", "dur": dur, "delay": 120})

        elif layout == "closing":
            s["title"], s["_title_pt"] = _fit_text(s["title"], 11.4, 1.25, 36, 22)
            s["subtitle"], s["_sub_pt"] = _fit_text(s["subtitle"], 10.8, 0.72, 16, 12)
            actions = s.get("actions", [])
            n = max(1, len(actions))
            card_w = (W_USABLE - 0.35 * (n - 1)) / n
            for j, act in enumerate(actions):
                act["title"], act["_title_pt"] = _fit_text(act["title"], card_w - 0.5, 0.65, 17, 12)
                act["detail"], act["_detail_pt"] = _fit_text(act["detail"], card_w - 0.5, 1.05, 13, 10)
                effects.append({"target": f"s{idx}-cta-{j}-title", "effect": "fade", "dur": dur, "delay": j * stagger})
                if act["detail"]:
                    effects.append({"target": f"s{idx}-cta-{j}-detail", "effect": "fade", "dur": dur, "trigger": "withPrev"})
            if not effects:
                effects.append({"target": f"s{idx}-title", "effect": "fade", "dur": dur})

        else:
            # Standard content header fit
            s["title"], s["_title_pt"] = _fit_text(s["title"], W_USABLE, 0.85, 28, 18)
            s["subtitle"], s["_sub_pt"] = _fit_text(s["subtitle"], W_USABLE, 0.48, 14, 11)
            if s.get("takeaway"):
                s["takeaway"], s["_takeaway_pt"] = _fit_text(s["takeaway"], W_USABLE - 0.6, 0.52, 13, 10)

            if layout == "agenda":
                items = s["items"]
                cols = 2 if len(items) > 3 else 1
                item_w = (W_USABLE - 0.45) / 2 - 1.1 if cols == 2 else W_USABLE - 1.2
                for j, item in enumerate(items):
                    item["title"], item["_title_pt"] = _fit_text(item["title"], item_w, 0.46, 17, 12)
                    item["desc"], item["_desc_pt"] = _fit_text(item["desc"], item_w, 0.68, 12.5, 10)
                    effects.append({"target": f"s{idx}-agenda-{j}-title", "effect": "fade", "dur": dur, "delay": min(j * stagger, 400)})
                    if item["desc"]:
                        effects.append({"target": f"s{idx}-agenda-{j}-desc", "effect": "fade", "dur": dur, "trigger": "withPrev"})

            elif layout == "kpi_grid":
                metrics = s["metrics"]
                n = max(1, len(metrics))
                card_w = (W_USABLE - 0.30 * (n - 1)) / n
                for j, m in enumerate(metrics):
                    m["value"], m["_val_pt"] = _fit_text(m["value"], card_w - 0.44, 0.95, 38 if n <= 3 else 32, 20)
                    m["label"], m["_lbl_pt"] = _fit_text(m["label"], card_w - 0.44, 0.55, 15, 11)
                    m["delta"], m["_delta_pt"] = _fit_text(m["delta"], card_w - 0.44, 0.38, 12, 10)
                    m["detail"], m["_detail_pt"] = _fit_text(m["detail"], card_w - 0.44, 1.15, 12.5, 10)
                    effects.append({
                        "target": f"s{idx}-kpi-{j}-val",
                        "effect": "zoomIn" if motion_style == "narrative" else "fade",
                        "dur": dur,
                        "delay": j * stagger,
                    })
                    effects.append({"target": f"s{idx}-kpi-{j}-lbl", "effect": "fade", "dur": dur, "trigger": "withPrev"})
                if s.get("takeaway"):
                    effects.append({"target": f"s{idx}-takeaway", "effect": "fade", "dur": dur})

            elif layout == "two_column":
                col_w = (W_USABLE - 0.42) / 2
                for j, col in enumerate(s["columns"]):
                    col["title"], col["_title_pt"] = _fit_text(col["title"], col_w - 0.6, 0.58, 19, 13)
                    body_text = "\n".join(f"• {p}" for p in col["points"])
                    col["_body_text"], col["_body_pt"] = _fit_text(body_text, col_w - 0.6, 3.05, 14, 10.5)
                    effects.append({"target": f"s{idx}-col-{j}-title", "effect": "fade", "dur": dur, "delay": j * stagger})
                    effects.append({"target": f"s{idx}-col-{j}-body", "effect": "fade", "dur": dur, "trigger": "withPrev"})
                if s.get("takeaway"):
                    effects.append({"target": f"s{idx}-takeaway", "effect": "fade", "dur": dur})

            elif layout == "process":
                steps = s["steps"]
                n = max(1, len(steps))
                step_w = (W_USABLE - 0.28 * (n - 1)) / n
                for j, st in enumerate(steps):
                    st["title"], st["_title_pt"] = _fit_text(st["title"], step_w - 0.36, 0.65, 16 if n <= 4 else 14, 11)
                    st["desc"], st["_desc_pt"] = _fit_text(st["desc"], step_w - 0.36, 2.2, 12.5 if n <= 4 else 11.5, 10)
                    effects.append({"target": f"s{idx}-step-{j}-title", "effect": "fade", "dur": dur, "delay": j * stagger})
                    if st["desc"]:
                        effects.append({"target": f"s{idx}-step-{j}-desc", "effect": "fade", "dur": dur, "trigger": "withPrev"})

            elif layout == "cards":
                cards = s["cards"]
                n = len(cards)
                is_grid_2x2 = (n == 4)
                card_w = (W_USABLE - 0.38) / 2 if is_grid_2x2 else (W_USABLE - 0.32 * (n - 1)) / max(1, n)
                body_h = 1.15 if is_grid_2x2 else 2.75
                for j, card in enumerate(cards):
                    card["title"], card["_title_pt"] = _fit_text(card["title"], card_w - 0.5, 0.52, 17, 12)
                    card["body"], card["_body_pt"] = _fit_text(card["body"], card_w - 0.5, body_h, 13.5, 10.5)
                    effects.append({"target": f"s{idx}-card-{j}-title", "effect": "fade", "dur": dur, "delay": j * stagger})
                    effects.append({"target": f"s{idx}-card-{j}-body", "effect": "fade", "dur": dur, "trigger": "withPrev"})

            elif layout == "chart_insight":
                for j, ins in enumerate(s["insights"]):
                    ins["title"], ins["_title_pt"] = _fit_text(ins["title"], 3.95, 0.45, 15, 11)
                    ins["detail"], ins["_detail_pt"] = _fit_text(ins["detail"], 3.95, 0.85, 12, 10)
                    effects.append({"target": f"s{idx}-insight-{j}-title", "effect": "fade", "dur": dur, "delay": j * stagger})
                    effects.append({"target": f"s{idx}-insight-{j}-detail", "effect": "fade", "dur": dur, "trigger": "withPrev"})
                if not effects:
                    effects.append({"target": f"s{idx}-heading", "effect": "fade", "dur": dur})

            elif layout == "table_summary":
                # Animate heading + takeaway so content_effects > 0 even without table animation
                effects.append({"target": f"s{idx}-heading", "effect": "fade", "dur": dur})
                if s.get("takeaway"):
                    effects.append({"target": f"s{idx}-takeaway", "effect": "fade", "dur": dur, "delay": 120})
                elif s.get("subtitle"):
                    effects.append({"target": f"s{idx}-subtitle", "effect": "fade", "dur": dur, "delay": 100})

        if not effects:
            effects.append({"target": f"s{idx}-heading", "effect": "fade", "dur": dur})
        anim_slides[str(idx)] = effects
        enriched.append(s)

    if motion_style == "static":
        anim_spec: dict[str, Any] = {
            "static_reason": "用户选择静态演示模式，保持完整静态版面交付",
        }
    else:
        anim_spec = {
            "transition": {"type": "fade", "speed": "med" if motion_style == "narrative" else "fast"},
            "slides": anim_slides,
        }
    return enriched, anim_spec


# ---------------------------------------------------------------------------
# Code Generators: theme.js, build.js, brief.md, outline.md
# ---------------------------------------------------------------------------


def _render_theme_js(tokens: dict[str, Any], template_name: str) -> str:
    return (
        f"// Office-Agent Studio Theme — {template_name} ({tokens['PALETTE_ID']})\n"
        f"// Edit colors or typography here, then re-run build_deck.py for instant re-skinning.\n"
        f"module.exports = {json.dumps(tokens, ensure_ascii=False, indent=2)};\n"
    )


_BUILD_JS_TEMPLATE = r'''/**
 * Office-Agent Studio — Declarative Slide Renderer
 *
 * Reads ./deck-spec.json + ./theme.js and compiles a 16:9 editable PPTX
 * using PptxGenJS with consistent layout rhythm, zero-overlap geometry,
 * native charts/tables, speaker notes, and stable objectNames for anim.json.
 */
const path = require("node:path");
const fs = require("node:fs");

const skill = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skill) {
  throw new Error("Build with build_deck.py or set OFFICE_AGENT_SKILL_ROOT.");
}

const PptxGenJS = require("pptxgenjs");
const deckWorkspace = require(path.join(skill, "scripts/deck_workspace.js"));
const spec = JSON.parse(fs.readFileSync(path.join(__dirname, "deck-spec.json"), "utf8"));

const { T, writeDeck, addBackground } = deckWorkspace(__dirname, "presentation.pptx");

const pres = new PptxGenJS();
pres.layout = "LAYOUT_WIDE";
pres.author = "Office-Agent Studio";
pres.title = spec.title || "演示文稿";
pres.theme = { headFontFace: T.FONT_DISPLAY || T.FONT, bodyFontFace: T.FONT, lang: "zh-CN" };

const W = T.W || 13.333333;
const H = T.H || 7.5;
const M = T.M || 0.65;
const USABLE_W = W - 2 * M;

function addText(slide, value, opts) {
  if (!value) return;
  slide.addText(String(value), {
    fontFace: T.FONT,
    color: T.TEXT,
    margin: 0,
    valign: "top",
    wrap: true,
    ...opts,
  });
}

function addCard(slide, x, y, w, h, opts = {}) {
  slide.addShape(pres.ShapeType.roundRect, {
    x,
    y,
    w,
    h,
    rectRadius: opts.rectRadius ?? 0.08,
    fill: { color: opts.fill || T.SURFACE },
    line: { color: opts.line || T.LINE, pt: opts.linePt ?? 0.75 },
    objectName: opts.objectName || "decor-card",
  });
}

function addAccentBar(slide, x, y, w, h, color, name = "decor-bar") {
  slide.addShape(pres.ShapeType.rect, {
    x,
    y,
    w,
    h,
    fill: { color: color || T.PRIMARY },
    line: { color: color || T.PRIMARY, pt: 0 },
    objectName: name,
  });
}

function addChrome(slide, s, total) {
  const idx = s.index;
  const eyebrow = s.eyebrow || `${spec.title || "OFFICE-AGENT"}  /  ${String(idx).padStart(2, "0")}`;
  addText(slide, eyebrow.toUpperCase(), {
    x: M,
    y: 0.36,
    w: USABLE_W - 1.2,
    h: 0.28,
    fontSize: 10.5,
    bold: true,
    color: T.PRIMARY,
    objectName: `s${idx}-eyebrow`,
  });
  addText(slide, s.title, {
    x: M,
    y: 0.68,
    w: USABLE_W,
    h: 0.85,
    fontFace: T.FONT_DISPLAY || T.FONT,
    fontSize: s._title_pt || 26,
    bold: true,
    color: T.TEXT,
    objectName: `s${idx}-heading`,
  });
  if (s.subtitle) {
    addText(slide, s.subtitle, {
      x: M,
      y: 1.56,
      w: USABLE_W,
      h: 0.46,
      fontSize: s._sub_pt || 13.5,
      color: T.MUTED,
      objectName: `s${idx}-subtitle`,
    });
  }
  addAccentBar(slide, M, s.subtitle ? 2.08 : 1.62, 0.72, 0.05, T.ACCENT, `decor-rule-${idx}`);
  const footerText = s.footer || spec.title || "Office-Agent Studio";
  addText(slide, footerText, {
    x: M,
    y: 7.04,
    w: USABLE_W - 1.2,
    h: 0.26,
    fontSize: 9.5,
    color: T.MUTED,
    objectName: `s${idx}-footer`,
  });
  addText(slide, `${idx} / ${total}`, {
    x: W - M - 1.0,
    y: 7.04,
    w: 1.0,
    h: 0.26,
    fontSize: 9.5,
    align: "right",
    color: T.MUTED,
    objectName: `s${idx}-pagenum`,
  });
}

function addTakeawayBanner(slide, s, y = 6.26) {
  if (!s.takeaway) return;
  const idx = s.index;
  addCard(slide, M, y, USABLE_W, 0.62, {
    fill: T.SURFACE,
    line: T.LINE,
    objectName: `decor-takeaway-${idx}`,
  });
  addAccentBar(slide, M, y, 0.09, 0.62, T.ACCENT, `decor-takeaway-bar-${idx}`);
  addText(slide, s.takeaway, {
    x: M + 0.28,
    y: y + 0.12,
    w: USABLE_W - 0.48,
    h: 0.44,
    fontSize: s._takeaway_pt || 12.5,
    bold: true,
    color: T.TEXT,
    valign: "middle",
    objectName: `s${idx}-takeaway`,
  });
}

function renderCover(slide, s) {
  const idx = s.index;
  addAccentBar(slide, M, 1.38, 1.05, 0.08, T.ACCENT, `decor-cover-bar-${idx}`);
  if (s.eyebrow) {
    addText(slide, s.eyebrow.toUpperCase(), {
      x: M,
      y: 1.66,
      w: 10.6,
      h: 0.34,
      fontSize: 12,
      bold: true,
      color: T.PRIMARY,
      objectName: `s${idx}-eyebrow`,
    });
  }
  addText(slide, s.title, {
    x: M,
    y: s.eyebrow ? 2.12 : 1.78,
    w: 10.6,
    h: 1.85,
    fontFace: T.FONT_DISPLAY || T.FONT,
    fontSize: s._title_pt || 40,
    bold: true,
    color: T.TEXT,
    objectName: `s${idx}-title`,
  });
  if (s.subtitle) {
    addText(slide, s.subtitle, {
      x: M,
      y: 4.16,
      w: 10.2,
      h: 1.0,
      fontSize: s._sub_pt || 18,
      color: T.MUTED,
      objectName: `s${idx}-subtitle`,
    });
  }
  if (Array.isArray(s.meta) && s.meta.length > 0) {
    addAccentBar(slide, M, 5.76, USABLE_W, 0.02, T.LINE, `decor-cover-line-${idx}`);
    addText(slide, s.meta.join("    ·    "), {
      x: M,
      y: 5.96,
      w: USABLE_W,
      h: 0.4,
      fontSize: 12,
      color: T.MUTED,
      objectName: `s${idx}-meta`,
    });
  }
}

function renderAgenda(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const items = s.items || [];
  const startY = s.subtitle ? 2.34 : 1.98;
  const twoCol = items.length > 3;
  const colW = twoCol ? (USABLE_W - 0.42) / 2 : USABLE_W;
  const rows = twoCol ? Math.ceil(items.length / 2) : items.length;
  const rowH = Math.min(1.42, (6.55 - startY - 0.22 * (rows - 1)) / Math.max(1, rows));

  items.forEach((item, j) => {
    const col = twoCol ? j % 2 : 0;
    const row = twoCol ? Math.floor(j / 2) : j;
    const x = M + col * (colW + 0.42);
    const y = startY + row * (rowH + 0.22);
    addCard(slide, x, y, colW, rowH, { objectName: `decor-agenda-${idx}-${j}` });
    addAccentBar(slide, x, y, 0.1, rowH, j % 2 === 0 ? T.PRIMARY : T.ACCENT, `decor-agenda-bar-${idx}-${j}`);
    addText(slide, item.num || String(j + 1).padStart(2, "0"), {
      x: x + 0.26,
      y: y + 0.22,
      w: 0.65,
      h: 0.45,
      fontSize: 20,
      bold: true,
      color: T.PRIMARY,
      objectName: `s${idx}-agenda-${j}-num`,
    });
    addText(slide, item.title, {
      x: x + 0.98,
      y: y + 0.18,
      w: colW - 1.2,
      h: 0.46,
      fontSize: item._title_pt || 16,
      bold: true,
      color: T.TEXT,
      objectName: `s${idx}-agenda-${j}-title`,
    });
    if (item.desc) {
      addText(slide, item.desc, {
        x: x + 0.98,
        y: y + 0.66,
        w: colW - 1.2,
        h: Math.max(0.45, rowH - 0.78),
        fontSize: item._desc_pt || 12,
        color: T.MUTED,
        objectName: `s${idx}-agenda-${j}-desc`,
      });
    }
  });
}

function renderKpiGrid(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const metrics = s.metrics || [];
  const n = Math.max(1, metrics.length);
  const gap = 0.30;
  const cardW = (USABLE_W - gap * (n - 1)) / n;
  const cardY = s.subtitle ? 2.38 : 2.02;
  const cardH = s.takeaway ? 3.62 : 4.25;

  metrics.forEach((m, j) => {
    const x = M + j * (cardW + gap);
    addCard(slide, x, cardY, cardW, cardH, { objectName: `decor-kpi-${idx}-${j}` });
    addAccentBar(slide, x, cardY, cardW, 0.08, j % 2 === 0 ? T.PRIMARY : T.ACCENT, `decor-kpi-bar-${idx}-${j}`);
    addText(slide, m.label, {
      x: x + 0.24,
      y: cardY + 0.28,
      w: cardW - 0.48,
      h: 0.55,
      fontSize: m._lbl_pt || 14.5,
      bold: true,
      color: T.MUTED,
      objectName: `s${idx}-kpi-${j}-lbl`,
    });
    addText(slide, m.value, {
      x: x + 0.24,
      y: cardY + 0.94,
      w: cardW - 0.48,
      h: 0.96,
      fontFace: T.FONT_DISPLAY || T.FONT,
      fontSize: m._val_pt || 34,
      bold: true,
      color: j % 2 === 0 ? T.PRIMARY : T.ACCENT,
      objectName: `s${idx}-kpi-${j}-val`,
    });
    if (m.delta) {
      addText(slide, m.delta, {
        x: x + 0.24,
        y: cardY + 1.98,
        w: cardW - 0.48,
        h: 0.36,
        fontSize: m._delta_pt || 12,
        bold: true,
        color: T.ACCENT,
        objectName: `s${idx}-kpi-${j}-delta`,
      });
    }
    if (m.detail) {
      addText(slide, m.detail, {
        x: x + 0.24,
        y: cardY + (m.delta ? 2.42 : 2.04),
        w: cardW - 0.48,
        h: Math.max(0.85, cardH - (m.delta ? 2.58 : 2.2)),
        fontSize: m._detail_pt || 12,
        color: T.TEXT,
        objectName: `s${idx}-kpi-${j}-detail`,
      });
    }
  });
  addTakeawayBanner(slide, s, 6.24);
}

function renderTwoColumn(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const cols = s.columns || [];
  const gap = 0.42;
  const colW = (USABLE_W - gap) / 2;
  const cardY = s.subtitle ? 2.34 : 1.98;
  const cardH = s.takeaway ? 3.70 : 4.45;

  cols.slice(0, 2).forEach((col, j) => {
    const x = M + j * (colW + gap);
    const barColor = j === 0 ? T.PRIMARY : T.ACCENT;
    addCard(slide, x, cardY, colW, cardH, { objectName: `decor-col-${idx}-${j}` });
    addAccentBar(slide, x, cardY, colW, 0.08, barColor, `decor-col-bar-${idx}-${j}`);
    if (col.badge) {
      addText(slide, col.badge, {
        x: x + 0.30,
        y: cardY + 0.22,
        w: colW - 0.60,
        h: 0.30,
        fontSize: 11,
        bold: true,
        color: barColor,
        objectName: `s${idx}-col-${j}-badge`,
      });
    }
    addText(slide, col.title, {
      x: x + 0.30,
      y: cardY + 0.54,
      w: colW - 0.60,
      h: 0.56,
      fontSize: col._title_pt || 18,
      bold: true,
      color: T.TEXT,
      objectName: `s${idx}-col-${j}-title`,
    });
    addAccentBar(slide, x + 0.30, cardY + 1.15, colW - 0.60, 0.02, T.LINE, `decor-col-div-${idx}-${j}`);
    const bodyText = col._body_text || (col.points || []).map((pt) => `• ${pt}`).join("\n");
    addText(slide, bodyText, {
      x: x + 0.30,
      y: cardY + 1.30,
      w: colW - 0.60,
      h: cardH - 1.48,
      fontSize: col._body_pt || 13.5,
      color: T.TEXT,
      lineSpacingMultiple: 1.25,
      objectName: `s${idx}-col-${j}-body`,
    });
  });
  addTakeawayBanner(slide, s, 6.26);
}

function renderProcess(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const steps = s.steps || [];
  const n = Math.max(1, steps.length);
  const gap = 0.28;
  const stepW = (USABLE_W - gap * (n - 1)) / n;
  const topY = s.subtitle ? 2.48 : 2.12;
  const cardH = s.takeaway ? 3.55 : 4.25;

  // Connecting horizontal progress line behind step markers
  addAccentBar(slide, M + 0.4, topY + 0.34, USABLE_W - 0.8, 0.03, T.LINE, `decor-proc-line-${idx}`);

  steps.forEach((st, j) => {
    const x = M + j * (stepW + gap);
    const accent = j === n - 1 ? T.ACCENT : T.PRIMARY;
    addCard(slide, x, topY + 0.72, stepW, cardH - 0.72, { objectName: `decor-step-${idx}-${j}` });
    addAccentBar(slide, x, topY + 0.72, stepW, 0.06, accent, `decor-step-bar-${idx}-${j}`);
    // Step pill badge
    slide.addShape(pres.ShapeType.roundRect, {
      x: x + 0.16,
      y: topY + 0.10,
      w: 0.92,
      h: 0.46,
      rectRadius: 0.22,
      fill: { color: accent },
      line: { color: accent, pt: 0 },
      objectName: `decor-step-pill-${idx}-${j}`,
    });
    addText(slide, st.step || `0${j + 1}`, {
      x: x + 0.16,
      y: topY + 0.14,
      w: 0.92,
      h: 0.38,
      fontSize: 12.5,
      bold: true,
      align: "center",
      valign: "middle",
      color: T.ON_PRIMARY || "FFFFFF",
      objectName: `s${idx}-step-${j}-num`,
    });
    addText(slide, st.title, {
      x: x + 0.20,
      y: topY + 0.96,
      w: stepW - 0.40,
      h: 0.66,
      fontSize: st._title_pt || 15.5,
      bold: true,
      color: T.TEXT,
      objectName: `s${idx}-step-${j}-title`,
    });
    if (st.desc) {
      addText(slide, st.desc, {
        x: x + 0.20,
        y: topY + 1.70,
        w: stepW - 0.40,
        h: Math.max(1.2, cardH - 1.92),
        fontSize: st._desc_pt || 12.5,
        color: T.MUTED,
        lineSpacingMultiple: 1.2,
        objectName: `s${idx}-step-${j}-desc`,
      });
    }
  });
  addTakeawayBanner(slide, s, 6.26);
}

function renderCards(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const cards = s.cards || [];
  const n = Math.max(1, cards.length);
  const is2x2 = n === 4;
  const startY = s.subtitle ? 2.34 : 1.98;
  const availH = (s.takeaway ? 6.08 : 6.72) - startY;

  if (is2x2) {
    const gapX = 0.38;
    const gapY = 0.28;
    const cardW = (USABLE_W - gapX) / 2;
    const cardH = (availH - gapY) / 2;
    cards.forEach((card, j) => {
      const col = j % 2;
      const row = Math.floor(j / 2);
      const x = M + col * (cardW + gapX);
      const y = startY + row * (cardH + gapY);
      const accent = j % 2 === 0 ? T.PRIMARY : T.ACCENT;
      addCard(slide, x, y, cardW, cardH, { objectName: `decor-card-${idx}-${j}` });
      addAccentBar(slide, x, y, 0.09, cardH, accent, `decor-card-bar-${idx}-${j}`);
      addText(slide, card.tag || `0${j + 1}`, {
        x: x + 0.28,
        y: y + 0.16,
        w: 0.9,
        h: 0.28,
        fontSize: 10.5,
        bold: true,
        color: accent,
        objectName: `s${idx}-card-${j}-tag`,
      });
      addText(slide, card.title, {
        x: x + 0.28,
        y: y + 0.44,
        w: cardW - 0.48,
        h: 0.48,
        fontSize: card._title_pt || 16.5,
        bold: true,
        color: T.TEXT,
        objectName: `s${idx}-card-${j}-title`,
      });
      addText(slide, card.body, {
        x: x + 0.28,
        y: y + 0.96,
        w: cardW - 0.48,
        h: Math.max(0.65, cardH - 1.12),
        fontSize: card._body_pt || 12.5,
        color: T.MUTED,
        objectName: `s${idx}-card-${j}-body`,
      });
    });
  } else {
    const gap = 0.32;
    const cardW = (USABLE_W - gap * (n - 1)) / n;
    cards.forEach((card, j) => {
      const x = M + j * (cardW + gap);
      const accent = j % 2 === 0 ? T.PRIMARY : T.ACCENT;
      addCard(slide, x, startY, cardW, availH, { objectName: `decor-card-${idx}-${j}` });
      addAccentBar(slide, x, startY, cardW, 0.08, accent, `decor-card-bar-${idx}-${j}`);
      addText(slide, card.tag || `0${j + 1}`, {
        x: x + 0.26,
        y: startY + 0.28,
        w: 1.2,
        h: 0.32,
        fontSize: 11.5,
        bold: true,
        color: accent,
        objectName: `s${idx}-card-${j}-tag`,
      });
      addText(slide, card.title, {
        x: x + 0.26,
        y: startY + 0.68,
        w: cardW - 0.52,
        h: 0.56,
        fontSize: card._title_pt || 17,
        bold: true,
        color: T.TEXT,
        objectName: `s${idx}-card-${j}-title`,
      });
      addText(slide, card.body, {
        x: x + 0.26,
        y: startY + 1.34,
        w: cardW - 0.52,
        h: Math.max(1.2, availH - 1.54),
        fontSize: card._body_pt || 13,
        color: T.TEXT,
        lineSpacingMultiple: 1.25,
        objectName: `s${idx}-card-${j}-body`,
      });
    });
  }
  addTakeawayBanner(slide, s, 6.26);
}

function renderChartInsight(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const startY = s.subtitle ? 2.34 : 1.98;
  const panelH = 4.46;
  const chartW = 7.35;
  const rightX = M + chartW + 0.38;
  const rightW = USABLE_W - chartW - 0.38;

  addCard(slide, M, startY, chartW, panelH, { objectName: `decor-chart-card-${idx}` });
  const chartSpec = s.chart || { type: "bar", labels: ["Q1", "Q2", "Q3", "Q4"], series: [{ name: "指标", values: [24, 38, 52, 74] }] };
  const typeMap = {
    bar: pres.ChartType.bar,
    line: pres.ChartType.line,
    pie: pres.ChartType.pie,
    doughnut: pres.ChartType.doughnut,
  };
  const chartType = typeMap[chartSpec.type] || pres.ChartType.bar;
  const chartData = (chartSpec.series || []).map((ser) => ({
    name: ser.name,
    labels: chartSpec.labels,
    values: ser.values,
  }));

  const chartOpts = {
    x: M + 0.22,
    y: startY + 0.20,
    w: chartW - 0.44,
    h: panelH - 0.36,
    chartColors: T.SERIES,
    showTitle: Boolean(chartSpec.title),
    title: chartSpec.title || "",
    titleColor: T.TEXT,
    titleFontFace: T.FONT,
    titleFontSize: 13,
    showLegend: chartData.length > 1 || chartSpec.type === "pie" || chartSpec.type === "doughnut",
    legendPos: "b",
    legendColor: T.MUTED,
    legendFontFace: T.FONT,
    legendFontSize: 10,
    showValue: true,
    dataLabelColor: T.TEXT,
    dataLabelFontFace: T.FONT,
    dataLabelFontSize: 10,
    catAxisLabelColor: T.MUTED,
    catAxisLabelFontFace: T.FONT,
    catAxisLabelFontSize: 10,
    valAxisLabelColor: T.MUTED,
    valAxisLabelFontFace: T.FONT,
    valAxisLabelFontSize: 10,
    valGridLine: { color: T.LINE, style: "dash", size: 0.5 },
    catGridLine: { style: "none" },
    chartArea: { fill: { transparency: 100 }, border: { pt: 0 } },
    plotArea: { fill: { transparency: 100 } },
    objectName: `s${idx}-chart`,
  };
  if (chartSpec.type === "bar") {
    chartOpts.barDir = "col";
    chartOpts.barGrouping = "clustered";
  } else if (chartSpec.type === "line") {
    chartOpts.lineSize = 2.5;
    chartOpts.lineSmooth = true;
  }
  slide.addChart(chartType, chartData, chartOpts);

  const insights = s.insights || [];
  const n = Math.max(1, insights.length);
  const gapY = 0.22;
  const cardH = (panelH - gapY * (n - 1)) / n;
  insights.forEach((ins, j) => {
    const y = startY + j * (cardH + gapY);
    addCard(slide, rightX, y, rightW, cardH, { objectName: `decor-ins-${idx}-${j}` });
    addAccentBar(slide, rightX, y, 0.08, cardH, j === 0 ? T.ACCENT : T.PRIMARY, `decor-ins-bar-${idx}-${j}`);
    addText(slide, ins.title, {
      x: rightX + 0.24,
      y: y + 0.16,
      w: rightW - 0.38,
      h: 0.42,
      fontSize: ins._title_pt || 14.5,
      bold: true,
      color: T.TEXT,
      objectName: `s${idx}-insight-${j}-title`,
    });
    addText(slide, ins.detail, {
      x: rightX + 0.24,
      y: y + 0.58,
      w: rightW - 0.38,
      h: Math.max(0.55, cardH - 0.72),
      fontSize: ins._detail_pt || 11.8,
      color: T.MUTED,
      objectName: `s${idx}-insight-${j}-detail`,
    });
  });
}

function renderTableSummary(slide, s, total) {
  addChrome(slide, s, total);
  const idx = s.index;
  const startY = s.subtitle ? 2.34 : 1.98;
  const headers = s.headers || [];
  const rows = s.rows || [];
  const colCount = Math.max(1, headers.length);
  const colW = Array.from({ length: colCount }, () => Number((USABLE_W / colCount).toFixed(3)));
  const maxTableH = s.takeaway ? 3.72 : 4.55;
  const totalRows = 1 + rows.length;
  const rowH = Math.min(0.62, Math.max(0.42, maxTableH / Math.max(1, totalRows)));

  const tableRows = [
    headers.map((h) => ({
      text: h,
      options: {
        bold: true,
        fontFace: T.FONT,
        fontSize: 12,
        color: T.ON_PRIMARY || "FFFFFF",
        fill: { color: T.PRIMARY },
        valign: "middle",
        margin: [6, 10, 6, 10],
      },
    })),
    ...rows.map((r, rIdx) =>
      r.map((cell, cIdx) => ({
        text: cell,
        options: {
          bold: cIdx === 0,
          fontFace: T.FONT,
          fontSize: 11.5,
          color: T.TEXT,
          fill: { color: rIdx % 2 === 0 ? T.BG : T.SURFACE },
          valign: "middle",
          margin: [6, 10, 6, 10],
        },
      }))
    ),
  ];

  slide.addTable(tableRows, {
    x: M,
    y: startY,
    w: USABLE_W,
    colW,
    rowH,
    border: { type: "solid", color: T.LINE, pt: 0.75 },
    objectName: `s${idx}-table`,
  });
  addTakeawayBanner(slide, s, 6.26);
}

function renderQuote(slide, s, total) {
  const idx = s.index;
  addText(slide, "“", {
    x: M,
    y: 1.02,
    w: 1.2,
    h: 1.12,
    fontFace: T.FONT_DISPLAY || T.FONT,
    fontSize: 54,
    bold: true,
    color: T.ACCENT,
    objectName: `decor-quote-mark-${idx}`,
  });
  addText(slide, s.quote || s.title, {
    x: M + 0.95,
    y: 2.22,
    w: 10.2,
    h: 2.7,
    fontFace: T.FONT_DISPLAY || T.FONT,
    fontSize: s._quote_pt || 28,
    bold: true,
    color: T.TEXT,
    lineSpacingMultiple: 1.32,
    objectName: `s${idx}-quote`,
  });
  addAccentBar(slide, M + 0.95, 5.10, 1.2, 0.06, T.PRIMARY, `decor-quote-bar-${idx}`);
  if (s.attribution) {
    addText(slide, s.attribution, {
      x: M + 0.95,
      y: 5.34,
      w: 9.8,
      h: 0.55,
      fontSize: s._attr_pt || 15,
      color: T.MUTED,
      objectName: `s${idx}-attr`,
    });
  }
  addText(slide, `${idx} / ${total}`, {
    x: W - M - 1.0,
    y: 7.04,
    w: 1.0,
    h: 0.26,
    fontSize: 9.5,
    align: "right",
    color: T.MUTED,
    objectName: `s${idx}-pagenum`,
  });
}

function renderClosing(slide, s, total) {
  const idx = s.index;
  addAccentBar(slide, M, 0.92, 0.95, 0.08, T.ACCENT, `decor-close-bar-${idx}`);
  addText(slide, s.title, {
    x: M,
    y: 1.22,
    w: 11.4,
    h: 1.25,
    fontFace: T.FONT_DISPLAY || T.FONT,
    fontSize: s._title_pt || 34,
    bold: true,
    color: T.TEXT,
    objectName: `s${idx}-title`,
  });
  if (s.subtitle) {
    addText(slide, s.subtitle, {
      x: M,
      y: 2.54,
      w: 10.8,
      h: 0.72,
      fontSize: s._sub_pt || 16,
      color: T.MUTED,
      objectName: `s${idx}-subtitle`,
    });
  }
  const actions = s.actions || [];
  const n = Math.max(1, actions.length);
  const gap = 0.35;
  const cardW = (USABLE_W - gap * (n - 1)) / n;
  const cardY = 3.60;
  const cardH = 2.48;

  actions.forEach((act, j) => {
    const x = M + j * (cardW + gap);
    addCard(slide, x, cardY, cardW, cardH, { objectName: `decor-cta-${idx}-${j}` });
    addAccentBar(slide, x, cardY, cardW, 0.07, j === 0 ? T.ACCENT : T.PRIMARY, `decor-cta-bar-${idx}-${j}`);
    addText(slide, act.num || `0${j + 1}`, {
      x: x + 0.25,
      y: cardY + 0.24,
      w: 0.8,
      h: 0.32,
      fontSize: 12,
      bold: true,
      color: T.ACCENT,
      objectName: `s${idx}-cta-${j}-num`,
    });
    addText(slide, act.title, {
      x: x + 0.25,
      y: cardY + 0.62,
      w: cardW - 0.5,
      h: 0.64,
      fontSize: act._title_pt || 16,
      bold: true,
      color: T.TEXT,
      objectName: `s${idx}-cta-${j}-title`,
    });
    if (act.detail) {
      addText(slide, act.detail, {
        x: x + 0.25,
        y: cardY + 1.32,
        w: cardW - 0.5,
        h: 1.0,
        fontSize: act._detail_pt || 12.5,
        color: T.MUTED,
        objectName: `s${idx}-cta-${j}-detail`,
      });
    }
  });

  if (s.contact) {
    addText(slide, s.contact, {
      x: M,
      y: 6.56,
      w: USABLE_W - 1.2,
      h: 0.35,
      fontSize: 11,
      color: T.MUTED,
      objectName: `s${idx}-contact`,
    });
  }
  addText(slide, `${idx} / ${total}`, {
    x: W - M - 1.0,
    y: 7.04,
    w: 1.0,
    h: 0.26,
    fontSize: 9.5,
    align: "right",
    color: T.MUTED,
    objectName: `s${idx}-pagenum`,
  });
}

const slides = spec.slides || [];
const totalSlides = slides.length;

slides.forEach((s) => {
  const slide = pres.addSlide();
  const role = s.layout === "cover" ? "cover" : (s.layout === "closing" ? "end" : "content");
  addBackground(slide, role);
  switch (s.layout) {
    case "cover":
      renderCover(slide, s);
      break;
    case "agenda":
      renderAgenda(slide, s, totalSlides);
      break;
    case "kpi_grid":
      renderKpiGrid(slide, s, totalSlides);
      break;
    case "two_column":
      renderTwoColumn(slide, s, totalSlides);
      break;
    case "process":
      renderProcess(slide, s, totalSlides);
      break;
    case "cards":
      renderCards(slide, s, totalSlides);
      break;
    case "chart_insight":
      renderChartInsight(slide, s, totalSlides);
      break;
    case "table_summary":
      renderTableSummary(slide, s, totalSlides);
      break;
    case "quote":
      renderQuote(slide, s, totalSlides);
      break;
    case "closing":
      renderClosing(slide, s, totalSlides);
      break;
    default:
      renderCards(slide, s, totalSlides);
  }
  if (s.notes) slide.addNotes(String(s.notes));
});

writeDeck(pres).catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
'''


def _render_outline_md(title: str, subtitle: str, template_name: str, slides: list[dict[str, Any]]) -> str:
    lines = [
        f"# {title}",
        "",
        f"> 模板：`{template_name}` · 共 {len(slides)} 页" + (f" · {subtitle}" if subtitle else ""),
        "",
    ]
    for s in slides:
        lines.append(f"## 第 {s['index']} 页 · {s['title']} (`{s['layout']}`)")
        if s.get("subtitle"):
            lines.append(f"- 导语：{s['subtitle']}")
        if s.get("takeaway"):
            lines.append(f"- 结论：{s['takeaway']}")
        if s.get("notes"):
            lines.append(f"- 讲稿：{s['notes']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _render_brief_md(spec: dict[str, Any], tpl: dict[str, Any]) -> str:
    title = spec.get("title", "演示文稿")
    subtitle = spec.get("subtitle", "")
    scenario = spec.get("scenario", tpl.get("scenario", "report"))
    sources = spec.get("sources") or []
    lines = [
        f"# {title}",
        "",
        f"- **副标题**: {subtitle or '无'}",
        f"- **业务场景**: {scenario}",
        f"- **视觉模板**: {tpl.get('name')} (`{tpl.get('id')}`)",
        f"- **动效模式**: {spec.get('motion_style', 'narrative')}",
        f"- **页数**: {len(spec.get('slides', []))}",
        "",
    ]
    if sources:
        lines.append("## 参考来源")
        for src in sources:
            if isinstance(src, dict):
                lines.append(f"- [{src.get('id', 'S')}] {src.get('label') or src.get('path', '')}")
            else:
                lines.append(f"- {src}")
        lines.append("")
    return "\n".join(lines)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compose_pptx_workspace(workspace_dir: str | Path, spec: dict[str, Any]) -> dict[str, Any]:
    """Compile a declarative ``DeckSpec`` into a build-ready PPTX workspace.

    Returns a summary dictionary containing workspace path, template metadata,
    slide count, and list of generated files.
    """
    if not isinstance(spec, dict):
        raise ValueError("Deck spec must be a JSON object")

    workspace = Path(workspace_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "sources").mkdir(exist_ok=True)

    title = _clean_text(spec.get("title"), fallback="业务方案演示")
    subtitle = _clean_text(spec.get("subtitle"), fallback="")
    template_id = spec.get("template_id") or spec.get("template")
    palette_override = spec.get("palette_override")
    motion_style = str(spec.get("motion_style") or "narrative").strip().lower()
    if motion_style not in {"narrative", "subtle", "static"}:
        motion_style = "narrative"

    tpl, tokens = _resolve_theme_tokens(template_id, palette_override)
    scenario = str(spec.get("scenario") or tpl.get("scenario") or "report").strip().lower()

    raw_slides = spec.get("slides") or []
    if not isinstance(raw_slides, list) or not raw_slides:
        raise ValueError("Deck spec must contain a non-empty 'slides' list")

    normalized_slides = [
        _normalize_slide(item if isinstance(item, dict) else {"title": str(item)}, i, title, subtitle)
        for i, item in enumerate(raw_slides, 1)
    ]
    enriched_slides, anim_spec = _precompute_typography_and_anim(normalized_slides, motion_style)

    normalized_spec = {
        "schema_version": 1,
        "title": title,
        "subtitle": subtitle,
        "scenario": scenario,
        "template_id": tpl["id"],
        "template_name": tpl.get("name", tpl["id"]),
        "motion_style": motion_style,
        "sources": spec.get("sources") or [],
        "slides": enriched_slides,
        "updated_at": _now_iso(),
    }

    # Note: Keep artifact.json's ``scenario`` unset when an explicit Studio template
    # palette is selected so deck_workspace.js preserves the chosen template palette
    # instead of overriding it with friendly-palettes.js. Store scenario under ``studio_scenario``.
    artifact_manifest = {
        "artifact_type": "pptx",
        "title": title,
        "template": tpl["id"],
        "studio_scenario": scenario,
        "motion_style": motion_style,
        "slide_count": len(enriched_slides),
        "updated_at": _now_iso(),
    }
    decision_record = {
        "schema_version": 1,
        "artifact_type": "pptx",
        "title": title,
        "template": tpl["id"],
        "scenario": None,
        "studio_scenario": scenario,
        "selected_palette": tpl["id"],
        "applied_memory_event_ids": list(spec.get("applied_memory_event_ids") or []),
        "candidate_rankings": [],
        "decisions": [
            {
                "kind": "template",
                "choice": tpl["id"],
                "reason": f"选用「{tpl.get('name')}」视觉体系（{tokens['BACKGROUND_STYLE']}）与 {motion_style} 动效节奏。",
            }
        ],
        "unresolved": [],
        "updated_at": _now_iso(),
    }

    files_to_write = {
        "artifact.json": json.dumps(artifact_manifest, ensure_ascii=False, indent=2) + "\n",
        "deck-spec.json": json.dumps(normalized_spec, ensure_ascii=False, indent=2) + "\n",
        "brief.md": _render_brief_md(normalized_spec, tpl),
        "outline.md": _render_outline_md(title, subtitle, tpl.get("name", tpl["id"]), enriched_slides),
        "theme.js": _render_theme_js(tokens, tpl.get("name", tpl["id"])),
        "build.js": _BUILD_JS_TEMPLATE,
        "anim.json": json.dumps(anim_spec, ensure_ascii=False, indent=2) + "\n",
        "decision-record.json": json.dumps(decision_record, ensure_ascii=False, indent=2) + "\n",
    }
    for rel_name, content in files_to_write.items():
        _atomic_write(workspace / rel_name, content)

    return {
        "workspace": str(workspace),
        "title": title,
        "template_id": tpl["id"],
        "template_name": tpl.get("name", tpl["id"]),
        "slide_count": len(enriched_slides),
        "motion_style": motion_style,
        "files": sorted(files_to_write.keys()),
    }


def patch_pptx_slide(
    workspace_dir: str | Path,
    slide_number: int,
    patch: dict[str, Any],
) -> dict[str, Any]:
    """Surgically update a single slide (1-indexed) in an existing PPTX workspace.

    Loads ``deck-spec.json``, updates ONLY slide ``slide_number`` (title, subtitle,
    layout, bullets, metrics, columns, steps, cards, chart, table, quote, notes,
    takeaway, actions, items, etc.), preserves all other slides and ``theme.js``
    identically, and re-runs ``compose_pptx_workspace`` so ``build.js``,
    ``anim.json``, and ``outline.md`` stay in sync and pass QA cleanly.
    """
    workspace = Path(workspace_dir).resolve()
    deck_spec_path = workspace / "deck-spec.json"
    if not deck_spec_path.is_file():
        raise ValueError(f"deck-spec.json not found in workspace: {workspace}")

    try:
        deck_spec = json.loads(deck_spec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Failed to read deck-spec.json: {exc}") from exc

    slides = deck_spec.get("slides")
    if not isinstance(slides, list) or not slides:
        raise ValueError("deck-spec.json contains no slides to patch")

    idx = int(slide_number)
    if idx < 1 or idx > len(slides):
        raise ValueError(f"slide_number {idx} out of range (1..{len(slides)})")
    if not isinstance(patch, dict) or not patch:
        raise ValueError("patch must be a non-empty object")

    # Preserve existing theme.js verbatim (keeps any custom palette overrides intact)
    theme_js_path = workspace / "theme.js"
    preserved_theme_js = theme_js_path.read_text(encoding="utf-8") if theme_js_path.is_file() else None

    updated_spec = copy.deepcopy(deck_spec)
    target = copy.deepcopy(updated_spec["slides"][idx - 1])

    # Strip internal precomputed typography keys from target slide before patching
    for k in [key for key in list(target.keys()) if key.startswith("_")]:
        target.pop(k, None)

    old_layout = str(target.get("layout") or "cards")
    requested_layout = patch.get("layout")
    new_layout = _LAYOUT_ALIASES.get(str(requested_layout).strip().lower(), old_layout) if requested_layout else old_layout

    if new_layout != old_layout:
        # Clear layout-specific fields from previous layout while preserving shared metadata
        common_keep = {"index", "eyebrow", "title", "subtitle", "takeaway", "footer", "notes"}
        target = {k: v for k, v in target.items() if k in common_keep}
        target["layout"] = new_layout

    # Normalize optional `table` wrapper into headers/rows
    patch_norm = copy.deepcopy(patch)
    if isinstance(patch_norm.get("table"), dict):
        tbl = patch_norm.pop("table")
        if "headers" in tbl and "headers" not in patch_norm:
            patch_norm["headers"] = tbl["headers"]
        if "rows" in tbl and "rows" not in patch_norm:
            patch_norm["rows"] = tbl["rows"]

    # Map ergonomic `bullets` list onto the slide's active layout structure
    bullets = patch_norm.pop("bullets", None)
    if isinstance(bullets, list) and bullets:
        cleaned_bullets = [_clean_text(b) for b in bullets if _clean_text(b)]
        if cleaned_bullets:
            if new_layout == "two_column" and "columns" not in patch_norm and "left" not in patch_norm and "right" not in patch_norm:
                mid = max(1, (len(cleaned_bullets) + 1) // 2)
                cols = target.get("columns") or [{"title": "核心要点", "points": []}, {"title": "补充说明", "points": []}]
                cols[0] = {**cols[0], "points": cleaned_bullets[:mid]}
                if len(cols) > 1 and cleaned_bullets[mid:]:
                    cols[1] = {**cols[1], "points": cleaned_bullets[mid:]}
                patch_norm["columns"] = cols
            elif new_layout == "cards" and "cards" not in patch_norm:
                patch_norm["cards"] = [
                    {"tag": f"0{i}", "title": b[:18], "body": b}
                    for i, b in enumerate(cleaned_bullets[:4], 1)
                ]
            elif new_layout == "agenda" and "items" not in patch_norm:
                patch_norm["items"] = [
                    {"num": f"0{i}", "title": b, "desc": ""}
                    for i, b in enumerate(cleaned_bullets[:6], 1)
                ]
            elif new_layout == "closing" and "actions" not in patch_norm:
                patch_norm["actions"] = [
                    {"title": b, "detail": ""}
                    for b in cleaned_bullets[:3]
                ]
            elif new_layout == "process" and "steps" not in patch_norm:
                patch_norm["steps"] = [
                    {"step": f"0{i}", "title": b[:16], "desc": b}
                    for i, b in enumerate(cleaned_bullets[:5], 1)
                ]
            else:
                patch_norm.setdefault("takeaway", "；".join(cleaned_bullets[:3]))

    # Apply direct patch fields
    allowed_fields = {
        "layout",
        "eyebrow",
        "title",
        "subtitle",
        "takeaway",
        "footer",
        "notes",
        "meta",
        "items",
        "metrics",
        "kpis",
        "columns",
        "left",
        "right",
        "steps",
        "cards",
        "chart",
        "insights",
        "headers",
        "rows",
        "quote",
        "attribution",
        "actions",
        "contact",
    }
    for key, val in patch_norm.items():
        if key not in allowed_fields or val is None:
            continue
        if key == "kpis":
            target["metrics"] = val
        elif key in ("left", "right"):
            cols = list(target.get("columns") or [{}, {}])
            while len(cols) < 2:
                cols.append({})
            pos = 0 if key == "left" else 1
            if isinstance(val, dict):
                cols[pos] = {**cols[pos], **val}
            else:
                cols[pos] = val
            target["columns"] = cols
        else:
            target[key] = val

    updated_spec["slides"][idx - 1] = target

    # Re-compile workspace via compose_pptx_workspace (preserves all untouched slides)
    result = compose_pptx_workspace(workspace, updated_spec)

    # Restore exact pre-patch theme.js so visual tokens are byte-identical
    if preserved_theme_js is not None:
        _atomic_write(theme_js_path, preserved_theme_js)

    refreshed_spec = json.loads(deck_spec_path.read_text(encoding="utf-8"))
    patched_slide = refreshed_spec["slides"][idx - 1]

    return {
        **result,
        "slide_number": idx,
        "updated_slide": {
            "index": idx,
            "layout": patched_slide.get("layout"),
            "title": patched_slide.get("title"),
            "subtitle": patched_slide.get("subtitle"),
        },
    }


def retheme_workspace(
    workspace_dir: str | Path,
    template_id_or_palette: str | dict[str, Any],
) -> dict[str, Any]:
    """Instant 1-click re-skinning for an existing PPTX/DOCX/XLSX workspace.

    Preserves all user content and updates only the visual theme tokens
    (``theme.js`` + metadata for PPTX; ``theme`` object in ``document.json`` or
    ``workbook.json`` for DOCX/XLSX).
    """
    workspace = Path(workspace_dir).resolve()
    if not workspace.is_dir():
        raise ValueError(f"Workspace not found: {workspace}")

    artifact_path = workspace / "artifact.json"
    manifest = json.loads(artifact_path.read_text(encoding="utf-8")) if artifact_path.is_file() else {}
    artifact_type = str(manifest.get("artifact_type") or "").strip().lower()
    if not artifact_type:
        if (workspace / "document.json").is_file():
            artifact_type = "docx"
        elif (workspace / "workbook.json").is_file():
            artifact_type = "xlsx"
        else:
            artifact_type = "pptx"

    template_id = template_id_or_palette if isinstance(template_id_or_palette, str) else None
    palette_override = template_id_or_palette if isinstance(template_id_or_palette, dict) else None

    if artifact_type == "pptx":
        tpl, tokens = _resolve_theme_tokens(template_id, palette_override)
        _atomic_write(workspace / "theme.js", _render_theme_js(tokens, tpl.get("name", tpl["id"])))
        manifest["template"] = tpl["id"]
        manifest["updated_at"] = _now_iso()
        _atomic_write(artifact_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        deck_spec_path = workspace / "deck-spec.json"
        if deck_spec_path.is_file():
            deck_spec = json.loads(deck_spec_path.read_text(encoding="utf-8"))
            deck_spec["template_id"] = tpl["id"]
            deck_spec["template_name"] = tpl.get("name", tpl["id"])
            deck_spec["updated_at"] = _now_iso()
            _atomic_write(deck_spec_path, json.dumps(deck_spec, ensure_ascii=False, indent=2) + "\n")
        return {
            "workspace": str(workspace),
            "artifact_type": "pptx",
            "template_id": tpl["id"],
            "template_name": tpl.get("name", tpl["id"]),
            "tokens": tokens,
        }

    if artifact_type == "docx":
        tpl = get_template(template_id) if template_id else get_default_template("docx")
        if tpl is None or tpl.get("artifact_type") != "docx":
            tpl = get_default_template("docx")
        theme = dict(tpl.get("theme", {}))
        if palette_override:
            theme.update(palette_override)
        doc_path = workspace / "document.json"
        doc = json.loads(doc_path.read_text(encoding="utf-8"))
        doc["theme"] = theme
        _atomic_write(doc_path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
        manifest["template"] = tpl["id"]
        manifest["updated_at"] = _now_iso()
        _atomic_write(artifact_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        return {
            "workspace": str(workspace),
            "artifact_type": "docx",
            "template_id": tpl["id"],
            "template_name": tpl.get("name", tpl["id"]),
            "theme": theme,
        }

    if artifact_type == "xlsx":
        tpl = get_template(template_id) if template_id else get_default_template("xlsx")
        if tpl is None or tpl.get("artifact_type") != "xlsx":
            tpl = get_default_template("xlsx")
        theme = dict(tpl.get("theme", {}))
        if palette_override:
            theme.update(palette_override)
        wb_path = workspace / "workbook.json"
        wb = json.loads(wb_path.read_text(encoding="utf-8"))
        wb["theme"] = theme
        _atomic_write(wb_path, json.dumps(wb, ensure_ascii=False, indent=2) + "\n")
        manifest["template"] = tpl["id"]
        manifest["updated_at"] = _now_iso()
        _atomic_write(artifact_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        return {
            "workspace": str(workspace),
            "artifact_type": "xlsx",
            "template_id": tpl["id"],
            "template_name": tpl.get("name", tpl["id"]),
            "theme": theme,
        }

    raise ValueError(f"Unsupported artifact_type: {artifact_type}")
