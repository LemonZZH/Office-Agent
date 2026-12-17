"""Structured-output guardrails for LLM tool calls.

LLMs occasionally emit slightly broken tool-call arguments: markdown fences,
smart quotes, trailing commas, truncated JSON, wrong types or missing required
fields. Instead of crashing (or silently executing a tool with ``{"raw": ...}``)
this module repairs what is safely repairable and otherwise produces a concise,
actionable tool-result error so the model can self-correct on the next ReAct
iteration.

Public API:

- :func:`repair_json_string`
- :func:`parse_tool_arguments`
- :func:`validate_tool_arguments`
- :func:`format_guardrail_error`
"""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*\n?(.*?)\n?\s*```\s*$", re.S)
_OPEN_FENCE_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*\n?")
_SMART_OPEN = "\u201c\u201e\u201f"  # “ „ ‟
_SMART_CLOSE = "\u201d"  # ”
_SMART_ALL = _SMART_OPEN + _SMART_CLOSE
_CLOSERS = {"{": "}", "[": "]"}

_MAX_ERRORS = 12
_MAX_ITEMS_CHECKED = 50


# ---------------------------------------------------------------------------
# JSON repair
# ---------------------------------------------------------------------------


def _strip_fences(text: str) -> str:
    stripped = text.strip()
    match = _FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    if stripped.startswith("```"):  # unterminated fence (truncated output)
        return _OPEN_FENCE_RE.sub("", stripped, count=1).strip()
    return stripped


def repair_json_string(raw: str) -> str:
    """Best-effort repair of near-JSON emitted by an LLM.

    Handles markdown fences, leading prose before the first ``{``/``[``, smart
    quotes used as structural string delimiters, raw newlines inside strings,
    trailing commas, and truncated output (unclosed strings / brackets).
    Smart quotes *inside* an ASCII-quoted string are preserved as content.
    """
    text = _strip_fences(str(raw or ""))
    if not text:
        return text

    first = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if first > 0:
        text = text[first:]

    out: list[str] = []
    stack: list[str] = []
    in_string = False
    string_smart = False  # string was opened by a smart quote
    escaped = False

    for ch in text:
        if in_string:
            if escaped:
                out.append(ch)
                escaped = False
            elif ch == "\\":
                out.append(ch)
                escaped = True
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\r":
                out.append("\\r")
            elif ch == "\t":
                out.append("\\t")
            elif ch == '"' and not string_smart:
                out.append(ch)
                in_string = False
            elif string_smart and ch in _SMART_ALL:
                out.append('"')
                in_string = False
                string_smart = False
            else:
                out.append(ch)
            continue

        if ch == '"':
            out.append(ch)
            in_string = True
            string_smart = False
        elif ch in _SMART_ALL:
            out.append('"')
            in_string = True
            string_smart = True
        elif ch in _CLOSERS:
            stack.append(_CLOSERS[ch])
            out.append(ch)
        elif ch in "}]":
            # drop trailing comma (and whitespace) before a closer
            while out and out[-1] in " \t\r\n":
                out.pop()
            if out and out[-1] == ",":
                out.pop()
            if stack and stack[-1] == ch:
                stack.pop()
            out.append(ch)
        else:
            out.append(ch)

    if in_string:
        if escaped and out:
            out.pop()  # dangling backslash
        out.append('"')

    # Normalise a dangling tail left by truncation, then close open brackets.
    while out and out[-1] in " \t\r\n":
        out.pop()
    if out and out[-1] == ",":
        out.pop()
    elif out and out[-1] == ":":
        out.append("null")
    out.extend(reversed(stack))
    return "".join(out)


def parse_tool_arguments(raw_args: Any) -> tuple[dict[str, Any], str | None]:
    """Parse LLM tool-call arguments into a dict.

    Returns ``(parsed, None)`` on success or ``({}, error_message)`` on failure.
    Tools without arguments (``None`` / ``""`` / ``"{}"``) yield ``({}, None)``.
    """
    if isinstance(raw_args, dict):
        return raw_args, None
    if raw_args is None:
        return {}, None
    if isinstance(raw_args, (bytes, bytearray)):
        raw_args = bytes(raw_args).decode("utf-8", errors="replace")
    if not isinstance(raw_args, str):
        return {}, f"工具参数必须是 JSON 对象，实际为 {type(raw_args).__name__}"
    if not raw_args.strip():
        return {}, None

    first_error: str | None = None
    for candidate in (raw_args, None):
        try:
            text = raw_args if candidate is not None else repair_json_string(raw_args)
            parsed = json.loads(text)
        except (json.JSONDecodeError, ValueError) as exc:
            if first_error is None:
                first_error = f"{exc.msg if isinstance(exc, json.JSONDecodeError) else exc}"
                if isinstance(exc, json.JSONDecodeError):
                    first_error += f" (位置 {exc.pos})"
            continue
        if isinstance(parsed, dict):
            return parsed, None
        return {}, f"工具参数必须是 JSON 对象，实际为 {type(parsed).__name__}"

    return {}, f"工具参数不是合法 JSON 且无法自动修复：{first_error}"


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

_TYPE_CHECKS: dict[str, Any] = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}

_TYPE_LABELS = {
    "string": "字符串",
    "integer": "整数",
    "number": "数字",
    "boolean": "布尔值",
    "array": "数组",
    "object": "对象",
}

# Lists that must be non-empty for the tool to make sense: tool -> field names.
_NON_EMPTY_FIELDS: dict[str, tuple[str, ...]] = {
    "generate_pptx_project": ("slides",),
    "generate_xlsx_project": ("sheets",),
    "generate_docx_project": ("blocks",),
    "write_outline": ("items",),
}


def _actual_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _check_value(path: str, value: Any, spec: dict[str, Any], errors: list[str], depth: int) -> None:
    if not isinstance(spec, dict) or len(errors) >= _MAX_ERRORS:
        return
    # Union types are intentionally not enforced (oneOf / anyOf / type lists).
    if "oneOf" in spec or "anyOf" in spec:
        return
    expected = spec.get("type")
    if isinstance(expected, str) and expected in _TYPE_CHECKS:
        if not _TYPE_CHECKS[expected](value):
            errors.append(
                f"`{path}` 应为{_TYPE_LABELS[expected]}（{expected}），实际为 {_actual_type(value)}"
            )
            return
    enum = spec.get("enum")
    if isinstance(enum, list) and enum and value not in enum:
        allowed = ", ".join(json.dumps(e, ensure_ascii=False) for e in enum)
        errors.append(f"`{path}` 取值 {json.dumps(value, ensure_ascii=False)[:60]} 不在允许范围内：{allowed}")
        return
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = spec.get("minimum")
        maximum = spec.get("maximum")
        if isinstance(minimum, (int, float)) and value < minimum:
            errors.append(f"`{path}` 必须 >= {minimum}，实际为 {value}")
        if isinstance(maximum, (int, float)) and value > maximum:
            errors.append(f"`{path}` 必须 <= {maximum}，实际为 {value}")

    if depth <= 0:
        return
    if isinstance(value, dict) and isinstance(spec.get("properties"), dict):
        _check_object(path, value, spec, errors, depth - 1)
    elif isinstance(value, list) and isinstance(spec.get("items"), dict):
        item_spec = spec["items"]
        for idx, item in enumerate(value[:_MAX_ITEMS_CHECKED]):
            _check_value(f"{path}[{idx}]", item, item_spec, errors, depth - 1)


def _check_object(path: str, obj: dict[str, Any], spec: dict[str, Any], errors: list[str], depth: int) -> None:
    prefix = f"{path}." if path else ""
    for key in spec.get("required") or []:
        if key not in obj or obj[key] is None:
            errors.append(f"缺少必填字段 `{prefix}{key}`")
    props = spec.get("properties") or {}
    for key, sub_spec in props.items():
        if key in obj and obj[key] is not None:
            _check_value(f"{prefix}{key}", obj[key], sub_spec, errors, depth)


def validate_tool_arguments(
    tool_name: str,
    args: dict[str, Any],
    schema: dict[str, Any],
) -> list[str]:
    """Validate parsed tool arguments against a JSON-schema ``parameters`` object.

    Checks required fields, top-level and one-level-nested ``type``, ``enum``,
    ``minimum`` / ``maximum`` and tool-specific non-empty list requirements.
    Returns a list of human-readable violations (empty list == valid).
    """
    errors: list[str] = []
    if not isinstance(args, dict):
        return ["工具参数必须是 JSON 对象"]
    schema = schema if isinstance(schema, dict) else {}

    _check_object("", args, schema, errors, depth=2)

    for field in _NON_EMPTY_FIELDS.get(tool_name, ()):
        value = args.get(field)
        if isinstance(value, list) and not value:
            errors.append(f"`{field}` 不能为空数组，至少需要 1 项")

    if tool_name == "patch_pptx_slide":
        slide_number = args.get("slide_number")
        if isinstance(slide_number, int) and not isinstance(slide_number, bool) and slide_number < 1:
            if not any("`slide_number`" in e for e in errors):
                errors.append("`slide_number` 必须 >= 1（页码从 1 开始）")
        patch = args.get("patch")
        if isinstance(patch, dict) and not patch:
            errors.append("`patch` 不能为空对象，请提供至少一个要修改的字段")

    # de-duplicate while preserving order, then cap
    seen: set[str] = set()
    unique = [e for e in errors if not (e in seen or seen.add(e))]
    return unique[:_MAX_ERRORS]


def format_guardrail_error(tool_name: str, errors: list[str]) -> str:
    """Return a compact JSON tool-result telling the LLM exactly what to fix."""
    payload = {
        "ok": False,
        "error": "invalid_tool_arguments",
        "tool": tool_name,
        "violations": list(errors)[:_MAX_ERRORS],
        "instruction": (
            f"工具 `{tool_name}` 未执行：参数未通过结构校验。"
            "请只修正上述字段，并在下一步重新调用同一工具（必须输出合法 JSON、不要使用 markdown 代码块或中文引号）。"
        ),
    }
    return json.dumps(payload, ensure_ascii=False)
