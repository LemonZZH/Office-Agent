"""Optional Multi-Agent Visual Critic & Deterministic Pillow Visual Auditor.

Design highlights:
1. **Zero-friction DeepSeek-only default**: Even without any Vision LLM API key,
   ``heuristic_visual_audit`` inspects every rendered page PNG locally with
   Pillow pixel statistics in < 100 ms (catching blank/empty pages, corrupted
   renders, resolution/aspect anomalies, and overcrowded outer margins).
2. **Opt-in Multi-Agent VLM Critic**: When the user configures any
   OpenAI-compatible Vision model (Qwen-VL, Gemini, GPT-4o, local LM Studio /
   Ollama VLM), ``vlm_visual_review`` sends token-smart downscaled JPEGs
   (``<= 960px`` max edge, cutting vision token cost by ~70%) to an independent
   Visual Critic agent and requests a structured JSON inspection report.
3. **Resilient fail-safe orchestration**: ``review_rendered_pages`` runs the
   fast heuristic sanity gate first, invokes the VLM critic when configured,
   merges high-signal findings, and gracefully falls back to the heuristic
   audit if the VLM endpoint is unreachable or returns malformed output.
"""

from __future__ import annotations

import base64
import io
import json
import math
from pathlib import Path
import re
from typing import Any, Sequence
from urllib.parse import unquote

import httpx
from PIL import Image, ImageStat

from backend.config import get_effective_vision_config


_PATCH_TOOL_BY_ARTIFACT: dict[str, str] = {
    "pptx": "patch_pptx_slide",
    "docx": "patch_docx_section",
    "xlsx": "patch_xlsx_workbook",
}

_VALID_SEVERITIES = {"high", "medium", "low"}
_VALID_CATEGORIES = {"layout", "contrast", "blank", "chart", "text"}
_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}

_RESAMPLE_LANCZOS = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
_RESAMPLE_BILINEAR = getattr(getattr(Image, "Resampling", Image), "BILINEAR")

VISUAL_CRITIC_SYSTEM_PROMPT = """你是一位严谨的演示文稿与商业文档「独立视觉审查官（Visual Critic）」。
你的职责是客观检查渲染后的页面预览图，重点核查以下 4 项视觉质量维度：
1. 文字溢出 / 裁切 / 重叠：标题、正文、卡片、表格、脚注或页码是否超出边界、被截断或互相遮挡。
2. 图表/图示可读性与配色对比度：文字与背景对比度是否清晰可读，图例/数据标签是否拥挤或重叠。
3. 留白平衡与信息密度：是否存在大片空白/疑似缺内容，或内容紧贴页面边缘导致拥挤失衡。
4. 视觉层次与整套一致性：主副标题层级、对齐方式、字体字号、配色体系在各页间是否统一专业。

判定准则：
- 仅在发现明确影响交付质量的视觉缺陷（存在 high 级问题，或多处明显 medium 问题，或综合评分 < 7.5）时输出 `"verdict": "revise"`；
- 整体版式清晰、无明显硬伤时应输出 `"verdict": "pass"`（可附少量 low 级微调建议，不要吹毛求疵导致无意义返工）。
- `page` 必须使用用户消息中标注的真实 1-based 页码。

请只输出严格合法的 JSON 对象（不要输出多余解释或 Markdown 以外的文字），格式如下：
{
  "verdict": "pass" | "revise",
  "score": 8.8,
  "summary": "一句话简洁总结整体视觉表现与核心问题",
  "issues": [
    {
      "page": 2,
      "severity": "high" | "medium" | "low",
      "category": "layout" | "contrast" | "blank" | "chart" | "text",
      "description": "具体指出该页哪里出现什么视觉问题",
      "suggested_action": "给出可直接执行的局部修改建议"
    }
  ]
}"""


def _patch_tool_name(artifact_type: str) -> str:
    return _PATCH_TOOL_BY_ARTIFACT.get((artifact_type or "").strip().lower(), "对应局部修改工具")


def _suggest_patch_action(artifact_type: str, page: int, detail: str) -> str:
    atype = (artifact_type or "").strip().lower()
    tool = _patch_tool_name(atype)
    unit = {"pptx": f"第 {page} 页幻灯片", "docx": f"第 {page} 页对应章节", "xlsx": f"第 {page} 页对应工作表"}.get(
        atype, f"第 {page} 页"
    )
    return f"调用 {tool} 调整{unit}：{detail}"


def _is_local_url(base_url: str) -> bool:
    low = (base_url or "").strip().lower()
    return any(host in low for host in ("localhost", "127.0.0.1", "192.168."))


def _has_usable_vlm(vision_cfg: dict[str, Any] | None) -> bool:
    if not isinstance(vision_cfg, dict):
        return False
    if "has_vlm" in vision_cfg:
        return bool(vision_cfg["has_vlm"])
    model = str(vision_cfg.get("model") or "").strip()
    api_key = str(vision_cfg.get("api_key") or "").strip()
    base_url = str(vision_cfg.get("base_url") or "").strip()
    return bool(model) and (bool(api_key) or _is_local_url(base_url))


def _resolve_vision_completions_url(base_url: str, model: str) -> str:
    """Resolve an OpenAI-compatible Vision chat-completions endpoint URL."""
    cleaned = (base_url or "").strip().rstrip("/")
    if not cleaned:
        low_model = (model or "").lower()
        if "qwen" in low_model:
            cleaned = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        elif "gemini" in low_model:
            cleaned = "https://generativelanguage.googleapis.com/v1beta/openai"
        else:
            cleaned = "https://api.openai.com/v1"
    if cleaned.endswith("/chat/completions"):
        return cleaned
    if cleaned.endswith("/v1") or cleaned.endswith("/openai"):
        return f"{cleaned}/chat/completions"
    return f"{cleaned}/v1/chat/completions"


def _resolve_preview_paths(
    workspace_dir: str | Path | None,
    preview_paths: Sequence[str | Path] | None,
) -> list[Path]:
    """Normalize filesystem paths or Studio `/api/workspaces/.../render/...` URLs."""
    if not preview_paths:
        return []
    ws = Path(workspace_dir) if workspace_dir else None
    resolved: list[Path] = []
    for raw in preview_paths:
        if isinstance(raw, Path):
            p = raw
            if not p.is_absolute() and ws is not None and not p.exists():
                p = ws / p
            resolved.append(p)
            continue
        text = str(raw or "").strip()
        if not text:
            continue
        if text.startswith("/api/workspaces/") and "/render/" in text:
            no_query = text.split("?", 1)[0]
            rel_encoded = no_query.split("/render/", 1)[1]
            rel_parts = [unquote(part) for part in rel_encoded.split("/") if part and part != ".."]
            if ws is not None and rel_parts:
                resolved.append(ws / "render" / Path(*rel_parts))
                continue
        p = Path(text)
        if not p.is_absolute() and ws is not None and not p.exists():
            p = ws / p
        resolved.append(p)
    return resolved


# ---------------------------------------------------------------------------
# 1. Token-Smart Image Encoding
# ---------------------------------------------------------------------------


def encode_preview_jpeg_b64(
    image_path: str | Path,
    max_edge: int = 960,
    quality: int = 76,
) -> str:
    """Downscale a rendered preview PNG to a compact in-memory JPEG base64 string.

    Cutting 2000px+ slide renders down to ``<= 960px`` JPEG saves ~70% VLM
    vision tokens while keeping typography, tables, and charts sharp enough
    for layout/contrast review.
    """
    path = Path(image_path)
    with Image.open(path) as img:
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            canvas = Image.new("RGB", rgba.size, (255, 255, 255))
            canvas.paste(rgba, mask=rgba.split()[-1])
            rgb = canvas
        elif img.mode != "RGB":
            rgb = img.convert("RGB")
        else:
            rgb = img.copy()

        w, h = rgb.size
        longest = max(w, h)
        if max_edge > 0 and longest > max_edge:
            scale = max_edge / float(longest)
            new_size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
            rgb = rgb.resize(new_size, _RESAMPLE_LANCZOS)

        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=max(30, min(95, int(quality))), optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")


# ---------------------------------------------------------------------------
# 2. Deterministic Local Visual Heuristic Auditor (Zero-API, <100ms)
# ---------------------------------------------------------------------------


def _skipped_review(summary: str = "当前无可供审查的渲染预览图，已跳过视觉审查。") -> dict[str, Any]:
    return {
        "status": "skipped",
        "verdict": "pass",
        "mode": "heuristic",
        "reviewer_model": "pillow-visual-heuristic",
        "score": 10.0,
        "pages_reviewed": 0,
        "summary": summary,
        "issues": [],
    }


def heuristic_visual_audit(
    preview_paths: Sequence[str | Path],
    artifact_type: str = "pptx",
) -> dict[str, Any]:
    """Run deterministic Pillow pixel checks on rendered page PNGs (<100ms).

    Detects:
      - Corrupted / missing / 0-byte images or resolution/aspect anomalies
      - Nearly blank or single-color empty pages (``category="blank"``, high)
      - Overcrowded outer 3% margin bleed (``category="layout"``, medium)
    """
    paths = [Path(p) for p in preview_paths if str(p or "").strip()]
    if not paths:
        return _skipped_review()

    atype = (artifact_type or "pptx").strip().lower()
    issues: list[dict[str, Any]] = []

    for idx, path in enumerate(paths):
        page = idx + 1
        if not path.is_file() or path.stat().st_size == 0:
            issues.append(
                {
                    "page": page,
                    "severity": "high",
                    "category": "layout",
                    "description": f"第 {page} 页渲染预览图缺失或为空文件（0 字节），无法正常显示。",
                    "suggested_action": _suggest_patch_action(atype, page, "检查页面内容是否合法并重新渲染"),
                }
            )
            continue

        try:
            with Image.open(path) as img:
                img.load()
                w, h = img.size
                if w < 200 or h < 200:
                    issues.append(
                        {
                            "page": page,
                            "severity": "high",
                            "category": "layout",
                            "description": f"第 {page} 页渲染分辨率异常偏低（{w}×{h}），疑似渲染失败或画布尺寸错误。",
                            "suggested_action": _suggest_patch_action(atype, page, "检查页面尺寸配置并重新构建渲染"),
                        }
                    )
                    continue

                aspect = w / float(h)
                if aspect > 4.0 or aspect < 0.25:
                    issues.append(
                        {
                            "page": page,
                            "severity": "medium",
                            "category": "layout",
                            "description": f"第 {page} 页宽高比异常（{w}×{h}，比例 {aspect:.2f}），可能存在渲染变形或严重裁切。",
                            "suggested_action": _suggest_patch_action(atype, page, "检查页面版式比例或表格列宽设置"),
                        }
                    )

                # Normalize onto white background for transparent PNGs, then downscale for fast stats.
                if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                    rgba = img.convert("RGBA")
                    rgb = Image.new("RGB", rgba.size, (255, 255, 255))
                    rgb.paste(rgba, mask=rgba.split()[-1])
                elif img.mode != "RGB":
                    rgb = img.convert("RGB")
                else:
                    rgb = img

                thumb_max = 320
                if max(w, h) > thumb_max:
                    scale = thumb_max / float(max(w, h))
                    thumb = rgb.resize(
                        (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                        _RESAMPLE_BILINEAR,
                    )
                else:
                    thumb = rgb

                gray = thumb.convert("L")
                rgb_stddev = max(ImageStat.Stat(thumb).stddev)
                gray_stddev = ImageStat.Stat(gray).stddev[0]

                hist = gray.histogram()
                total_pixels = sum(hist) or 1
                mode_idx = max(range(256), key=lambda i: hist[i])
                dom_ratio = sum(hist[max(0, mode_idx - 4) : min(256, mode_idx + 5)]) / float(total_pixels)

                # 1) Nearly blank / single-color empty page check
                if rgb_stddev < 2.5 or gray_stddev < 2.0 or dom_ratio > 0.993:
                    issues.append(
                        {
                            "page": page,
                            "severity": "high",
                            "category": "blank",
                            "description": (
                                f"第 {page} 页几乎为空白页（单一背景占比 {dom_ratio * 100:.1f}%，"
                                f"亮度标准差 {gray_stddev:.2f}），疑似内容缺失或文字与背景颜色过于接近。"
                            ),
                            "suggested_action": _suggest_patch_action(
                                atype, page, "补充该页正文/图表内容，或提高文字与背景的对比度"
                            ),
                        }
                    )
                    continue

                # 2) Outer 3% margin band clutter / ink bleed check
                tw, th = gray.size
                mx = max(2, int(round(tw * 0.03)))
                my = max(2, int(round(th * 0.03)))
                raw_bytes = gray.tobytes()

                border_vals: list[int] = []
                ink_hits = 0
                for y in range(th):
                    row_off = y * tw
                    if y < my or y >= th - my:
                        row_slice = raw_bytes[row_off : row_off + tw]
                        border_vals.extend(row_slice)
                        for v in row_slice:
                            if abs(v - mode_idx) > 45:
                                ink_hits += 1
                    else:
                        left_slice = raw_bytes[row_off : row_off + mx]
                        right_slice = raw_bytes[row_off + tw - mx : row_off + tw]
                        border_vals.extend(left_slice)
                        border_vals.extend(right_slice)
                        for v in left_slice:
                            if abs(v - mode_idx) > 45:
                                ink_hits += 1
                        for v in right_slice:
                            if abs(v - mode_idx) > 45:
                                ink_hits += 1

                if border_vals:
                    n_border = len(border_vals)
                    edge_ink_ratio = ink_hits / float(n_border)
                    mean_edge = sum(border_vals) / float(n_border)
                    edge_var = sum((v - mean_edge) ** 2 for v in border_vals) / float(n_border)
                    edge_stddev = math.sqrt(edge_var)

                    is_cover = page == 1 and atype in {"pptx", "docx"}
                    is_cluttered = (
                        (edge_ink_ratio > 0.55 and edge_stddev > 38.0)
                        if is_cover
                        else (
                            (edge_ink_ratio > 0.30 and edge_stddev > 22.0)
                            or (mode_idx >= 210 and edge_ink_ratio > 0.45)
                        )
                    )
                    if is_cluttered:
                        issues.append(
                            {
                                "page": page,
                                "severity": "medium",
                                "category": "layout",
                                "description": (
                                    f"第 {page} 页外缘 3% 安全留白区检测到较多内容/深色元素"
                                    f"（边缘占比 {edge_ink_ratio * 100:.1f}%），存在文字贴边或版面过满风险。"
                                ),
                                "suggested_action": _suggest_patch_action(
                                    atype, page, "精简文本或收紧边缘元素坐标，保留清晰页面留白"
                                ),
                            }
                        )
        except Exception as exc:
            issues.append(
                {
                    "page": page,
                    "severity": "high",
                    "category": "layout",
                    "description": f"第 {page} 页预览图解码失败（{type(exc).__name__}），文件可能已损坏。",
                    "suggested_action": _suggest_patch_action(atype, page, "重新生成并渲染该页面"),
                }
            )

    score = 9.5
    high_count = 0
    medium_count = 0
    for issue in issues:
        sev = issue["severity"]
        if sev == "high":
            score -= 2.5
            high_count += 1
        elif sev == "medium":
            score -= 1.0
            medium_count += 1
        else:
            score -= 0.3
    score = round(max(0.0, min(10.0, score)), 1)

    verdict = "revise" if (high_count > 0 or medium_count >= 2 or score < 7.0) else "pass"
    status = "revise" if verdict == "revise" else "passed"

    if verdict == "pass" and not issues:
        summary = f"本地视觉启发式巡检通过（共 {len(paths)} 页）：未发现空白页、分辨率异常或边缘溢出问题。"
    elif verdict == "pass":
        summary = f"本地视觉启发式巡检通过（共 {len(paths)} 页，检测到 {len(issues)} 处轻微边缘留白提示）。"
    else:
        summary = (
            f"本地视觉启发式巡检发现 {len(issues)} 处视觉异常"
            f"（含 {high_count} 处高优先级问题），建议针对对应页面微调修复。"
        )

    return {
        "status": status,
        "verdict": verdict,
        "mode": "heuristic",
        "reviewer_model": "pillow-visual-heuristic",
        "score": score,
        "pages_reviewed": len(paths),
        "summary": summary,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# 3. Optional VLM Critic Reviewer (OpenAI-compatible Vision Endpoint)
# ---------------------------------------------------------------------------


def _select_pages_for_vlm(
    paths: list[Path],
    max_pages: int = 6,
    priority_pages: Sequence[int] | None = None,
) -> list[tuple[int, Path]]:
    """Select up to ``max_pages`` pages while preserving 1-based page numbers."""
    total = len(paths)
    limit = max(1, int(max_pages))
    if total <= limit:
        return [(idx + 1, p) for idx, p in enumerate(paths)]

    chosen: set[int] = {1, total}
    if priority_pages:
        for pno in priority_pages:
            if 1 <= pno <= total and len(chosen) < limit:
                chosen.add(pno)

    if len(chosen) < limit:
        step = (total - 1) / float(max(1, limit - 1))
        for k in range(limit):
            candidate = int(round(1 + k * step))
            candidate = max(1, min(total, candidate))
            chosen.add(candidate)
            if len(chosen) >= limit:
                break

    # Fill any remaining slots sequentially if rounding collided.
    for pno in range(1, total + 1):
        if len(chosen) >= limit:
            break
        chosen.add(pno)

    return [(pno, paths[pno - 1]) for pno in sorted(chosen)[:limit]]


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Robustly extract a JSON object from raw VLM output (plain or fenced)."""
    text = (raw_text or "").strip()
    if not text:
        return None

    # 1) Direct parse
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # 2) Markdown fenced code block
    for match in re.finditer(r"```(?:json)?\s*([\s\S]*?)```", text, flags=re.IGNORECASE):
        block = match.group(1).strip()
        try:
            parsed = json.loads(block)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue

    # 3) Balanced outermost brace scan
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escaped = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : i + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict):
                            return parsed
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)

    return None


def _extract_message_text(response_json: dict[str, Any]) -> str:
    """Extract assistant text content from an OpenAI-compatible response."""
    choices = response_json.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text") or ""))
        return "\n".join(parts)
    return str(content or "")


def _normalize_vlm_review(
    parsed: dict[str, Any],
    *,
    model: str,
    pages_reviewed: int,
    artifact_type: str,
) -> dict[str, Any]:
    raw_verdict = str(parsed.get("verdict") or parsed.get("status") or "pass").strip().lower()
    verdict = "revise" if raw_verdict in {"revise", "fail", "failed", "reject", "needs_revision"} else "pass"

    raw_issues = parsed.get("issues")
    normalized_issues: list[dict[str, Any]] = []
    if isinstance(raw_issues, list):
        for item in raw_issues:
            if not isinstance(item, dict):
                continue
            try:
                page = max(1, int(item.get("page") or 1))
            except (TypeError, ValueError):
                page = 1
            severity = str(item.get("severity") or "medium").strip().lower()
            if severity not in _VALID_SEVERITIES:
                severity = "medium"
            category = str(item.get("category") or "layout").strip().lower()
            if category not in _VALID_CATEGORIES:
                category = "layout"
            description = str(item.get("description") or "").strip()
            if not description:
                continue
            suggested_action = str(item.get("suggested_action") or "").strip()
            if not suggested_action:
                suggested_action = _suggest_patch_action(artifact_type, page, "按视觉审查意见调整该页布局")
            normalized_issues.append(
                {
                    "page": page,
                    "severity": severity,
                    "category": category,
                    "description": description,
                    "suggested_action": suggested_action,
                }
            )

    normalized_issues.sort(key=lambda it: (_SEVERITY_RANK.get(it["severity"], 9), it["page"]))

    raw_score = parsed.get("score")
    try:
        score = float(raw_score)
    except (TypeError, ValueError):
        score = 6.5 if verdict == "revise" else 8.8
    score = round(max(0.0, min(10.0, score)), 1)

    has_high = any(it["severity"] == "high" for it in normalized_issues)
    if has_high or score < 7.0:
        verdict = "revise"

    summary = str(parsed.get("summary") or "").strip()
    if not summary:
        if verdict == "pass":
            summary = f"VLM 视觉审查官（{model}）审查 {pages_reviewed} 页后判定通过（评分 {score}/10）。"
        else:
            summary = (
                f"VLM 视觉审查官（{model}）发现 {len(normalized_issues)} 处视觉问题"
                f"（评分 {score}/10），建议局部微调修复。"
            )

    return {
        "status": "revise" if verdict == "revise" else "passed",
        "verdict": verdict,
        "mode": "vlm",
        "reviewer_model": model,
        "score": score,
        "pages_reviewed": pages_reviewed,
        "summary": summary,
        "issues": normalized_issues,
    }


def _fallback_with_note(
    preview_paths: Sequence[str | Path],
    artifact_type: str,
    model: str,
    reason: str,
) -> dict[str, Any]:
    fallback = heuristic_visual_audit(preview_paths, artifact_type)
    clean_reason = (reason or "unknown error").strip()
    if len(clean_reason) > 140:
        clean_reason = clean_reason[:140] + "…"
    fallback["summary"] = f"{fallback['summary']}（VLM {model or 'vision'} 未响应，已自动回退本地启发式：{clean_reason}）"
    fallback["fallback_reason"] = clean_reason
    return fallback


async def vlm_visual_review(
    preview_paths: Sequence[str | Path],
    *,
    artifact_type: str,
    title: str,
    vision_cfg: dict[str, Any],
    max_pages: int = 6,
    priority_pages: Sequence[int] | None = None,
    timeout: float = 45.0,
    client: httpx.AsyncClient | None = None,
    _max_edge: int = 960,
) -> dict[str, Any]:
    """Invoke an OpenAI-compatible Vision LLM to critique rendered page previews.

    Never raises on network/parse failures: falls back cleanly to
    ``heuristic_visual_audit`` with an explanatory note in ``summary``.
    """
    paths = [Path(p) for p in preview_paths if str(p or "").strip()]
    if not paths:
        return _skipped_review()

    model = str((vision_cfg or {}).get("model") or "").strip()
    base_url = str((vision_cfg or {}).get("base_url") or "").strip()
    api_key = str((vision_cfg or {}).get("api_key") or "").strip()

    if not _has_usable_vlm(vision_cfg):
        return _fallback_with_note(paths, artifact_type, model, "未配置可用的视觉模型或密钥")

    selected = _select_pages_for_vlm(paths, max_pages=max_pages, priority_pages=priority_pages)
    user_content: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                f"请审查以下 {artifact_type.upper()} 文档的渲染预览图。\n"
                f"文档标题：{title or '未命名文档'}\n"
                f"总页数：{len(paths)}，本次抽检页码：{[pno for pno, _ in selected]}。\n"
                f"请严格返回 JSON 格式的视觉审查结果。"
            ),
        }
    ]

    encoded_pages = 0
    for page_num, img_path in selected:
        if not img_path.is_file() or img_path.stat().st_size == 0:
            continue
        try:
            b64 = encode_preview_jpeg_b64(img_path, max_edge=_max_edge, quality=74 if _max_edge <= 512 else 76)
        except Exception:
            continue
        encoded_pages += 1
        user_content.append({"type": "text", "text": f"--- 第 {page_num} 页 ({img_path.name}) ---"})
        user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            }
        )

    if encoded_pages == 0:
        return _fallback_with_note(paths, artifact_type, model, "没有可编码的有效预览图")

    endpoint = _resolve_vision_completions_url(base_url, model)
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload: dict[str, Any] = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": 1400,
        "messages": [
            {"role": "system", "content": VISUAL_CRITIC_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    }

    try:
        if client is not None:
            response = await client.post(endpoint, headers=headers, json=payload, timeout=timeout)
        else:
            async with httpx.AsyncClient(timeout=timeout) as owned_client:
                response = await owned_client.post(endpoint, headers=headers, json=payload)

        if response.status_code >= 400:
            err_body = (response.text or "").strip().replace("\n", " ")[:180]
            low_err = err_body.lower()
            if (
                response.status_code == 400
                and (max_pages > 1 or _max_edge > 512)
                and any(tok in low_err for tok in ("context", "exceed", "too many tokens", "token"))
            ):
                return await vlm_visual_review(
                    paths,
                    artifact_type=artifact_type,
                    title=title,
                    vision_cfg=vision_cfg,
                    max_pages=1,
                    priority_pages=priority_pages,
                    timeout=timeout,
                    client=client,
                    _max_edge=512,
                )
            return _fallback_with_note(
                paths,
                artifact_type,
                model,
                f"HTTP {response.status_code}: {err_body[:120] or '请求失败'}",
            )

        data = response.json()
        raw_text = _extract_message_text(data)
        parsed = _extract_json_object(raw_text)
        if parsed is None:
            return _fallback_with_note(paths, artifact_type, model, "视觉模型未返回可解析的 JSON 结果")

        return _normalize_vlm_review(
            parsed,
            model=model,
            pages_reviewed=encoded_pages,
            artifact_type=artifact_type,
        )
    except Exception as exc:
        return _fallback_with_note(paths, artifact_type, model, f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# 4. Unified Visual Critic Entrypoint & Agent Repair Feedback Formatter
# ---------------------------------------------------------------------------


def _merge_heuristic_and_vlm(
    heuristic: dict[str, Any],
    vlm_review: dict[str, Any],
    total_pages: int,
) -> dict[str, Any]:
    """Merge deterministic high-signal heuristic defects into a VLM review."""
    merged = dict(vlm_review)
    issues = list(vlm_review.get("issues") or [])
    seen = {(int(it.get("page", 0)), str(it.get("category", ""))) for it in issues}

    added_high = False
    for h_issue in heuristic.get("issues") or []:
        if h_issue.get("severity") != "high":
            continue
        key = (int(h_issue.get("page", 0)), str(h_issue.get("category", "")))
        if key not in seen:
            issues.append(h_issue)
            seen.add(key)
            added_high = True

    issues.sort(key=lambda it: (_SEVERITY_RANK.get(str(it.get("severity", "low")), 9), int(it.get("page", 1))))
    merged["issues"] = issues
    merged["pages_reviewed"] = max(int(vlm_review.get("pages_reviewed") or 0), total_pages)

    if added_high:
        merged["verdict"] = "revise"
        merged["status"] = "revise"
        merged["score"] = round(min(float(merged.get("score", 7.0)), float(heuristic.get("score", 7.0))), 1)
        merged["summary"] = f"{merged['summary']}（同时叠加本地像素校验发现的高优先级空白/渲染异常）"

    return merged


async def review_rendered_pages(
    workspace_dir: str | Path | None,
    preview_paths: Sequence[str | Path],
    *,
    artifact_type: str,
    title: str,
    vision_cfg: dict[str, Any] | None = None,
    max_pages: int = 6,
) -> dict[str, Any]:
    """Unified Multi-Agent Visual Critic entrypoint.

    Always runs ``heuristic_visual_audit`` first as a deterministic sanity gate.
    If ``vision_cfg`` (or the active runtime vision config) has a usable VLM
    configured (``has_vlm=True``), also runs ``vlm_visual_review`` and merges
    high-signal findings.
    """
    resolved = _resolve_preview_paths(workspace_dir, preview_paths)
    if not resolved:
        return _skipped_review()

    heuristic = heuristic_visual_audit(resolved, artifact_type)
    effective_cfg = vision_cfg if vision_cfg is not None else get_effective_vision_config()

    if not _has_usable_vlm(effective_cfg):
        return heuristic

    flagged_pages = [int(it["page"]) for it in heuristic.get("issues") or [] if isinstance(it, dict) and it.get("page")]
    vlm_review = await vlm_visual_review(
        resolved,
        artifact_type=artifact_type,
        title=title,
        vision_cfg=effective_cfg,
        max_pages=max_pages,
        priority_pages=flagged_pages,
    )

    if vlm_review.get("mode") != "vlm":
        return vlm_review

    return _merge_heuristic_and_vlm(heuristic, vlm_review, total_pages=len(resolved))


def format_visual_feedback_for_agent(review: dict[str, Any], artifact_type: str) -> str:
    """Format a concise self-repair instruction for the main Agent when ``verdict == 'revise'``."""
    if not isinstance(review, dict) or review.get("verdict") != "revise":
        return ""

    patch_tool = _patch_tool_name(artifact_type)
    mode_label = "多模态 VLM 视觉审查官" if review.get("mode") == "vlm" else "本地视觉启发式审查"
    reviewer_model = review.get("reviewer_model") or "visual-critic"
    score = review.get("score", 0.0)
    summary = str(review.get("summary") or "检测到影响交付质量的视觉排版问题。").strip()
    issues = review.get("issues") or []

    lines: list[str] = [
        f"【视觉审查官反馈 · 建议局部修复】（{mode_label} `{reviewer_model}` · 评分 {score}/10）",
        f"总评：{summary}",
    ]

    if issues:
        lines.append("重点问题清单：")
        for idx, issue in enumerate(issues[:6], start=1):
            if not isinstance(issue, dict):
                continue
            page = issue.get("page", "?")
            sev = issue.get("severity", "medium")
            cat = issue.get("category", "layout")
            desc = str(issue.get("description") or "").strip()
            action = str(issue.get("suggested_action") or "").strip()
            entry = f"{idx}. 第 {page} 页 [{sev}/{cat}]：{desc}"
            if action:
                entry += f" → 建议：{action}"
            lines.append(entry)

    lines.append(
        f"请优先调用 `{patch_tool}` 针对上述具体页面/区块进行局部微调，修复后再次调用 `build_and_render_artifact` 重新渲染验证。"
    )
    return "\n".join(lines)
