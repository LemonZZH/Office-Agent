"""LLM Provider abstraction: DeepSeek-first OpenAI-compatible HTTP SSE + Zero-Key Demo Mode.

Design highlights for learners:
1. **Zero SDK lock-in**: `OpenAICompatibleProvider` talks directly to `/v1/chat/completions`
   over `httpx.AsyncClient` SSE streaming, making every protocol detail (DeepSeek-R1
   `reasoning_content`, incremental `tool_calls` assembly, finish reasons) easy to inspect.
2. **DeepSeek-first, universal compatibility**: Works out-of-the-box with DeepSeek V3
   (`deepseek-chat`) & R1 (`deepseek-reasoner`), and switches cleanly to OpenAI, Qwen
   (DashScope), Moonshot (Kimi), Ollama, or LM Studio by changing `base_url` + `model`.
3. **Full-Pipeline Demo Mode (`DemoRuleProvider`)**: Even without any API key, users
   experience the complete ReAct tool-calling loop, real PPTX/DOCX/XLSX generation,
   LibreOffice rendering, QA gate, theme switching, and memory suggestion cards.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import random
import re
import time
from typing import Any, AsyncIterator, Literal
import uuid

import httpx

from backend.memory.context_engine import estimate_tokens


ChunkType = Literal["thinking", "content", "tool_calls", "done"]


@dataclass
class StreamChunk:
    """Typed streaming unit yielded by every LLM provider."""

    type: ChunkType
    delta: str = ""
    tool_calls: list[dict[str, Any]] | None = None
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)


class BaseLLMProvider:
    """Minimal async interface implemented by all chat providers."""

    provider_name: str = "base"
    default_model: str = ""
    reasoner_model: str = ""

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
    ) -> AsyncIterator[StreamChunk]:
        raise NotImplementedError
        yield  # pragma: no cover

    async def test_connection(self, model: str | None = None) -> dict[str, Any]:
        raise NotImplementedError


RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_SECONDS = 30.0


def _normalize_completions_url(base_url: str) -> str:
    """Resolve a provider base URL to its `/chat/completions` endpoint."""
    cleaned = (base_url or "https://api.deepseek.com").strip().rstrip("/")
    if cleaned.endswith("/chat/completions"):
        return cleaned
    if cleaned.endswith("/v1"):
        return f"{cleaned}/chat/completions"
    return f"{cleaned}/v1/chat/completions"


def _is_reasoner_model(model: str) -> bool:
    low = (model or "").lower()
    return "reasoner" in low or low.endswith("-r1") or "/r1" in low


def _sanitize_messages_for_api(
    messages: list[dict[str, Any]],
    *,
    is_reasoner: bool = False,
) -> list[dict[str, Any]]:
    """Ensure message dicts conform to OpenAI/DeepSeek chat-completions schema."""
    cleaned: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        entry: dict[str, Any] = {"role": role}
        if role == "tool":
            entry["tool_call_id"] = msg.get("tool_call_id", "")
            entry["content"] = msg.get("content", "")
        elif role == "assistant":
            entry["content"] = msg.get("content") if msg.get("content") is not None else ""
            if msg.get("tool_calls"):
                entry["tool_calls"] = msg["tool_calls"]
            # DeepSeek-R1 expects reasoning_content omitted on old assistant turns or kept cleanly
            if is_reasoner and msg.get("reasoning_content"):
                entry["reasoning_content"] = msg["reasoning_content"]
        else:
            entry["content"] = msg.get("content", "")
        cleaned.append(entry)
    return cleaned


def _normalize_usage(raw_usage: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize DeepSeek & OpenAI usage objects including KV prefix cache metrics."""
    if not isinstance(raw_usage, dict) or not raw_usage:
        return {}
    out = dict(raw_usage)
    prompt_tokens = int(raw_usage.get("prompt_tokens") or 0)
    completion_tokens = int(raw_usage.get("completion_tokens") or 0)
    total_tokens = int(raw_usage.get("total_tokens") or (prompt_tokens + completion_tokens))

    # DeepSeek returns top-level `prompt_cache_hit_tokens` / `prompt_cache_miss_tokens`;
    # OpenAI returns `prompt_tokens_details.cached_tokens`.
    details = raw_usage.get("prompt_tokens_details")
    cached_from_details = int(details.get("cached_tokens") or 0) if isinstance(details, dict) else 0
    if raw_usage.get("prompt_cache_hit_tokens") is not None:
        cache_hit = int(raw_usage.get("prompt_cache_hit_tokens") or 0)
    else:
        cache_hit = cached_from_details

    if raw_usage.get("prompt_cache_miss_tokens") is not None:
        cache_miss = int(raw_usage.get("prompt_cache_miss_tokens") or 0)
    else:
        cache_miss = max(0, prompt_tokens - cache_hit)

    out["prompt_tokens"] = prompt_tokens
    out["completion_tokens"] = completion_tokens
    out["total_tokens"] = total_tokens
    out["prompt_cache_hit_tokens"] = max(0, cache_hit)
    out["prompt_cache_miss_tokens"] = max(0, cache_miss)
    return out


class OpenAICompatibleProvider(BaseLLMProvider):
    """Direct HTTPX SSE streaming client for DeepSeek and OpenAI-compatible APIs."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        default_model: str = "deepseek-chat",
        reasoner_model: str = "deepseek-reasoner",
        provider_name: str = "deepseek",
        timeout_seconds: float = 120.0,
        max_retries: int = 3,
        retry_base_delay: float = 0.5,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "https://api.deepseek.com").strip()
        self.default_model = (default_model or "deepseek-chat").strip()
        self.reasoner_model = (reasoner_model or "deepseek-reasoner").strip()
        self.provider_name = provider_name
        self.timeout_seconds = timeout_seconds
        # Transient-failure retry policy (HTTP 429/5xx, timeouts, connect errors).
        self.max_retries = max(0, int(max_retries))
        self.retry_base_delay = max(0.0, float(retry_base_delay))
        self._transport = transport

    def _retry_delay(self, attempt: int, retry_after: str | None = None) -> float:
        """Honor a numeric ``Retry-After`` header, else jittered exponential backoff."""
        if retry_after:
            try:
                return min(max(0.0, float(retry_after.strip())), MAX_RETRY_AFTER_SECONDS)
            except ValueError:
                pass
        return self.retry_base_delay * (2 ** attempt) * random.uniform(0.85, 1.15)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }
        # Local servers (Ollama / LM Studio) may work with a placeholder or empty key.
        token = self.api_key or "local-studio"
        headers["Authorization"] = f"Bearer {token}"
        return headers

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
        _include_usage: bool = True,
    ) -> AsyncIterator[StreamChunk]:
        active_model = (model or self.default_model).strip()
        is_reasoner = _is_reasoner_model(active_model)
        url = _normalize_completions_url(self.base_url)

        payload: dict[str, Any] = {
            "model": active_model,
            "messages": _sanitize_messages_for_api(messages, is_reasoner=is_reasoner),
            "stream": True,
        }
        if _include_usage:
            payload["stream_options"] = {"include_usage": True}
        # DeepSeek-R1 ignores / rejects temperature on some endpoints; omit for reasoner models.
        if not is_reasoner:
            payload["temperature"] = temperature
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        # Accumulate streamed tool call deltas keyed by tool call index
        tool_call_acc: dict[int, dict[str, Any]] = {}
        finish_reason: str | None = None
        usage: dict[str, Any] = {}

        timeout = httpx.Timeout(self.timeout_seconds, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
            # Establish the HTTP response with bounded retries for transient failures.
            # Retrying is only safe here: no stream chunk has been yielded yet.
            attempt = 0
            while True:
                stream_cm = client.stream("POST", url, headers=self._headers(), json=payload)
                try:
                    resp = await stream_cm.__aenter__()
                except (httpx.TimeoutException, httpx.ConnectError):
                    if attempt >= self.max_retries:
                        raise
                    await asyncio.sleep(self._retry_delay(attempt))
                    attempt += 1
                    continue
                if resp.status_code in RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    delay = self._retry_delay(attempt, resp.headers.get("Retry-After"))
                    await resp.aread()
                    await stream_cm.__aexit__(None, None, None)
                    await asyncio.sleep(delay)
                    attempt += 1
                    continue
                break

            try:
                if resp.status_code >= 400:
                    raw = (await resp.aread()).decode("utf-8", errors="replace")[:600]
                    # Safe fallback if a third-party compatible endpoint rejects `stream_options`
                    if _include_usage and resp.status_code in (400, 422) and (
                        "stream_options" in raw.lower()
                        or "include_usage" in raw.lower()
                        or (resp.status_code == 400 and not (is_reasoner and tools))
                    ):
                        async for chunk in self.stream_chat(
                            messages,
                            tools=tools,
                            model=active_model,
                            temperature=temperature,
                            _include_usage=False,
                        ):
                            yield chunk
                        return
                    # Graceful fallback if a reasoner model rejects `tools` parameter
                    if is_reasoner and tools and resp.status_code in (400, 422) and self.default_model != active_model:
                        async for chunk in self.stream_chat(
                            messages,
                            tools=tools,
                            model=self.default_model,
                            temperature=temperature,
                            _include_usage=_include_usage,
                        ):
                            yield chunk
                        return
                    raise RuntimeError(f"LLM API 请求失败 ({resp.status_code}): {raw}")

                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    stripped = line.strip()
                    if not stripped.startswith("data:"):
                        continue
                    data_str = stripped[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        event = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(event.get("usage"), dict):
                        usage = _normalize_usage(event["usage"])

                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    if choice.get("finish_reason"):
                        finish_reason = choice["finish_reason"]

                    delta = choice.get("delta") or {}
                    # 1. DeepSeek-R1 reasoning_content (or reasoning)
                    reasoning_delta = delta.get("reasoning_content") or delta.get("reasoning")
                    if reasoning_delta:
                        yield StreamChunk(type="thinking", delta=str(reasoning_delta))

                    # 2. Normal assistant text content
                    content_delta = delta.get("content")
                    if content_delta:
                        yield StreamChunk(type="content", delta=str(content_delta))

                    # 3. Incremental OpenAI/DeepSeek tool_calls assembly
                    tc_deltas = delta.get("tool_calls") or []
                    for tc in tc_deltas:
                        idx = int(tc.get("index", 0))
                        slot = tool_call_acc.setdefault(
                            idx,
                            {
                                "id": f"call_{uuid.uuid4().hex[:12]}",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            },
                        )
                        if tc.get("id"):
                            slot["id"] = tc["id"]
                        if tc.get("type"):
                            slot["type"] = tc["type"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += fn["arguments"]

            finally:
                await stream_cm.__aexit__(None, None, None)

        if tool_call_acc:
            finalized = [tool_call_acc[i] for i in sorted(tool_call_acc)]
            yield StreamChunk(type="tool_calls", tool_calls=finalized, finish_reason=finish_reason)

        yield StreamChunk(type="done", finish_reason=finish_reason or "stop", usage=usage)

    async def test_connection(self, model: str | None = None) -> dict[str, Any]:
        target_model = (model or self.default_model).strip()
        url = _normalize_completions_url(self.base_url)
        started = time.perf_counter()
        payload: dict[str, Any] = {
            "model": target_model,
            "messages": [{"role": "user", "content": "Reply with OK only."}],
            "max_tokens": 16,
            "stream": False,
        }
        if not _is_reasoner_model(target_model):
            payload["temperature"] = 0
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=10.0)) as client:
                resp = await client.post(url, headers=self._headers(), json=payload)
                latency_ms = int((time.perf_counter() - started) * 1000)
                if resp.status_code >= 400:
                    detail = resp.text[:300]
                    return {
                        "ok": False,
                        "provider": self.provider_name,
                        "model": target_model,
                        "latency_ms": latency_ms,
                        "message": f"HTTP {resp.status_code}: {detail}",
                    }
                data = resp.json()
                reply = ""
                choices = data.get("choices") or []
                if choices:
                    msg = choices[0].get("message") or {}
                    reply = (msg.get("content") or msg.get("reasoning_content") or "").strip()[:80]
                return {
                    "ok": True,
                    "provider": self.provider_name,
                    "model": data.get("model") or target_model,
                    "latency_ms": latency_ms,
                    "message": f"连接成功（响应：{reply or 'OK'}）",
                }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            detail = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            return {
                "ok": False,
                "provider": self.provider_name,
                "model": target_model,
                "latency_ms": latency_ms,
                "message": f"连接失败：{detail}",
            }


# ---------------------------------------------------------------------------
# Full-Pipeline Zero-Key Demo Mode Provider
# ---------------------------------------------------------------------------


def _extract_turn_state(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Parse 3-layer system prompts, latest user message, and current-turn tool results."""
    system_parts = [
        str(m.get("content") or "")
        for m in messages
        if m.get("role") == "system" and m.get("content")
    ]
    system_text = "\n\n".join(system_parts)

    last_user_idx = -1
    user_text = ""
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].get("role") == "user":
            last_user_idx = i
            user_text = str(messages[i].get("content") or "")
            break

    # Collect tools executed since last_user_idx
    called_tools: list[str] = []
    tool_outputs: dict[str, list[dict[str, Any]]] = {}
    id_to_name: dict[str, str] = {}
    for msg in messages[last_user_idx + 1 :]:
        if msg.get("role") == "assistant" and msg.get("tool_calls"):
            for tc in msg["tool_calls"]:
                fn_name = (tc.get("function") or {}).get("name", "")
                if fn_name:
                    called_tools.append(fn_name)
                    id_to_name[tc.get("id", "")] = fn_name
        elif msg.get("role") == "tool":
            name = id_to_name.get(msg.get("tool_call_id", ""), "")
            raw = msg.get("content") or "{}"
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {"raw": raw}
            if name:
                tool_outputs.setdefault(name, []).append(parsed)

    # Extract UI hints embedded by prompts.py
    artifact_hint = "auto"
    m_type = re.search(r"已选定产物类型：`(\w+)`", system_text)
    if m_type:
        artifact_hint = m_type.group(1).lower()

    template_hint = ""
    m_tpl = re.search(r"已选定模板 ID：`([^`]+)`", system_text)
    if m_tpl:
        template_hint = m_tpl.group(1).strip()

    existing_artifact = ""
    m_existing = re.search(r"已有产物类型：`([^`]+)`", system_text)
    if m_existing and m_existing.group(1) != "尚未生成":
        existing_artifact = m_existing.group(1).strip().lower()

    uploaded_files: list[str] = []
    m_uploads = re.search(
        r"## 当前会话已上传参考资料\n(.*?)(?:\n## |\Z)",
        system_text,
        flags=re.S,
    )
    if m_uploads:
        uploaded_files = re.findall(r"^- `([^`]+)` \(", m_uploads.group(1), flags=re.M)

    # Contextual Target Pinning block injected by engine.py (Layer 3)
    pinned_target: dict[str, Any] | None = None
    m_pin = re.search(r"^锚定参数 JSON：(\{.*\})\s*$", system_text, flags=re.M)
    if m_pin:
        try:
            parsed_pin = json.loads(m_pin.group(1))
            if isinstance(parsed_pin, dict) and parsed_pin.get("kind") in {"slide", "section", "sheet"}:
                pinned_target = parsed_pin
        except json.JSONDecodeError:
            pinned_target = None

    # Also detect earlier user topic across turns (for follow-up commands like "换深色" or "导出配套Word")
    first_substantive_user = user_text
    for msg in messages:
        if msg.get("role") == "user":
            txt = str(msg.get("content") or "").strip()
            if len(txt) >= 6:
                first_substantive_user = txt
                break

    return {
        "system_text": system_text,
        "user_text": user_text.strip(),
        "first_topic_text": first_substantive_user,
        "artifact_hint": artifact_hint,
        "template_hint": template_hint,
        "existing_artifact": existing_artifact,
        "uploaded_files": uploaded_files,
        "called_tools": called_tools,
        "tool_outputs": tool_outputs,
        "pinned_target": pinned_target,
    }


def _detect_artifact_type(user_text: str, artifact_hint: str, existing_artifact: str) -> str:
    low = user_text.lower()
    # Explicit format conversion requests always win
    if any(k in low for k in ("word", "docx", "配套文档", "转成文档", "做成文档", "分析报告", "会议纪要", "架构评审方案", "年度报告", "商业方案文档")):
        return "docx"
    if any(k in low for k in ("excel", "xlsx", "工作簿", "电子表格", "经营分析", "kpi看板", "损益表", "预算表", "销售漏斗")):
        return "xlsx"
    if any(k in low for k in ("ppt", "pptx", "幻灯片", "演示文稿", "转成演示", "发布会", "路演")):
        return "pptx"
    if artifact_hint in ("pptx", "docx", "xlsx"):
        return artifact_hint
    if existing_artifact in ("pptx", "docx", "xlsx"):
        return existing_artifact
    return "pptx"


_CN_NUM_MAP: dict[str, int] = {
    "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}


def _detect_single_slide_patch(user_text: str, existing_artifact: str) -> dict[str, Any] | None:
    """Detect surgical single-slide edit requests (e.g. '修改第2页...', '精简第3页')."""
    if existing_artifact != "pptx":
        return None
    low = user_text.lower()
    if any(k in low for k in ("word", "docx", "excel", "xlsx", "整套", "全部重写", "重新生成")):
        return None
    m = re.search(
        r"(?:修改|调整|优化|精简|更新|重写|改一下|编辑|润色|把)?\s*第\s*(\d+|[一二两三四五六七八九十])\s*页",
        user_text,
    )
    if not m:
        return None
    raw_num = m.group(1)
    slide_number = int(raw_num) if raw_num.isdigit() else _CN_NUM_MAP.get(raw_num, 0)
    if slide_number < 1:
        return None

    patch: dict[str, Any] = {}
    # Extract explicit title change like "标题改成xxx" / "标题为xxx" / "改为xxx"
    m_title = re.search(
        r"(?:标题(?:改成|改为|更新为|换成|设为|定为|为)|改成|改为)\s*[「“\"']?([^」”\"'，,。！？!\n]{2,42})[」”\"']?",
        user_text,
    )
    if m_title:
        patch["title"] = m_title.group(1).strip()

    if any(k in low for k in ("精简", "少字", "简洁", "压缩")):
        patch.setdefault("subtitle", "精简聚焦核心结论，强化留白与高管可读性")
        patch["takeaway"] = "核心结论：聚焦 3 项关键证据，剔除冗余说明以提升现场汇报清晰度。"
    elif "数据" in user_text or "指标" in user_text:
        patch.setdefault("subtitle", "强化量化指标与业务收益对比")
        patch["takeaway"] = "数据洞察：关键量化指标已同步更新，确保汇报口径一致可追溯。"
    elif not patch:
        cleaned_req = re.sub(r"^.*?第\s*(?:\d+|[一二两三四五六七八九十])\s*页[的，,：:\s]*", "", user_text).strip("。！？! ")
        if cleaned_req and len(cleaned_req) >= 3:
            patch["subtitle"] = cleaned_req[:48]
            patch["takeaway"] = f"本页修订要点：{cleaned_req[:64]}"
        else:
            patch["takeaway"] = "已完成本页结构与文案优化，保持整体视觉风格统一。"

    return {"slide_number": slide_number, "patch": patch}


def _detect_docx_patch(user_text: str, existing_artifact: str) -> dict[str, Any] | None:
    """Detect surgical Word follow-up edits ('加一个图', '加架构图', '修改第X节', '更新表格')."""
    if existing_artifact != "docx":
        return None
    low = user_text.lower()
    if any(k in low for k in ("ppt", "pptx", "excel", "xlsx", "整篇重写", "全部重写", "重新生成")):
        return None

    # 1. Add diagram (architecture / flow / matrix)
    if any(k in low for k in ("架构图", "流程图", "矩阵图", "示意图", "加个架构", "加架构", "加流程", "补充架构")):
        if "矩阵" in user_text:
            diagram_spec: dict[str, Any] = {
                "diagram_type": "matrix",
                "title": "优先级与业务价值评估矩阵",
                "x_label": "实施复杂度（低 → 高）",
                "y_label": "业务价值（低 → 高）",
                "quadrants": [
                    {"title": "速赢项目（高价值·低复杂度）", "items": ["核心模板标准化", "自动质检门禁"]},
                    {"title": "战略核心（高价值·高复杂度）", "items": ["三格式跨文档联动", "长期记忆引擎"]},
                    {"title": "常规优化（低价值·低复杂度）", "items": ["封面元信息排版", "页眉页脚规范"]},
                    {"title": "谨慎投入（低价值·高复杂度）", "items": ["定制静态样式", "人工手工微调"]},
                ],
                "caption": "优先级与业务价值四象限评估矩阵（按对话要求新增）",
            }
        elif "流程" in user_text:
            diagram_spec = {
                "diagram_type": "flow",
                "title": "端到端协同交付流程图",
                "nodes": [
                    {"tag": "STEP 1", "title": "资料解析", "detail": "导入多源资料与约束"},
                    {"tag": "STEP 2", "title": "大纲规划", "detail": "确认章节与图表位"},
                    {"tag": "STEP 3", "title": "源码编译", "detail": "生成图表与排版文件"},
                    {"tag": "STEP 4", "title": "质检验收", "detail": "渲染核验并交付"},
                ],
                "caption": "端到端协同交付流程图（按对话要求新增）",
            }
        else:
            diagram_spec = {
                "diagram_type": "architecture",
                "title": "系统分层技术架构图",
                "layers": [
                    {"name": "交互体验层", "components": ["Chatroom Studio", "大纲预览卡", "源码与质检工作台"]},
                    {"name": "智能编排层", "components": ["ReAct 引擎", "三层缓存 Prompt", "局部 Patch 调度"]},
                    {"name": "文档引擎层", "components": ["PPTX 生成器", "DOCX 图表引擎", "XLSX 公式重算"]},
                    {"name": "状态治理层", "components": ["SQLite 会话存储", "JSONL 长期记忆", "QA 质检门禁"]},
                ],
                "caption": "系统四层技术架构示意图（按对话要求新增）",
            }
        return {
            "action": "add_diagram",
            "diagram": diagram_spec,
            "revision_note": f"按对话指令新增示意图：{diagram_spec['title']}",
        }

    # 2. Add data chart (bar / horizontal_bar / line / pie / donut)
    if any(k in low for k in ("加一个图", "加个图", "加图表", "柱状图", "折线图", "饼图", "环形图", "趋势图", "补充图", "增加图")):
        chart_type = "bar"
        if "折线" in user_text or "趋势" in user_text:
            chart_type = "line"
        elif "环形" in user_text or "donut" in low:
            chart_type = "donut"
        elif "饼图" in user_text or "占比" in user_text:
            chart_type = "pie"
        elif "横向" in user_text or "条形" in user_text:
            chart_type = "horizontal_bar"
        chart_spec: dict[str, Any] = {
            "chart_type": chart_type,
            "title": "各季度自动化交付效率与覆盖率趋势" if chart_type in ("bar", "line", "horizontal_bar") else "核心交付场景占比分布",
            "categories": ["Q1 试点", "Q2 推广", "Q3 深化", "Q4 全面"] if chart_type not in ("pie", "donut") else ["PPTX 汇报", "DOCX 方案", "XLSX 看板", "跨格式联动"],
            "series": (
                [
                    {"name": "效率提升指数", "values": [140, 210, 285, 340]},
                    {"name": "一次通过率(%)", "values": [92, 95, 97, 99]},
                ]
                if chart_type not in ("pie", "donut")
                else [{"name": "占比", "values": [42, 31, 19, 8]}]
            ),
            "unit": "%" if chart_type in ("pie", "donut") else "指数",
            "caption": f"新增数据图表（{chart_type}）— 按对话指令局部插入",
        }
        return {
            "action": "add_chart",
            "chart": chart_spec,
            "revision_note": f"按对话指令新增数据图表：{chart_spec['title']}",
        }

    # 3. Surgical section update ('修改第X节', '更新第X节')
    m_sec = re.search(
        r"(?:修改|调整|优化|更新|重写|改一下|补充)\s*第\s*(\d+|[一二两三四五六七八九十])\s*[节章部分]",
        user_text,
    )
    if m_sec:
        raw_num = m_sec.group(1)
        sec_idx = int(raw_num) if raw_num.isdigit() else _CN_NUM_MAP.get(raw_num, 1)
        cleaned = re.sub(r"^.*?第\s*(?:\d+|[一二两三四五六七八九十])\s*[节章部分][的，,：:\s]*", "", user_text).strip("。！？! ")
        summary_text = cleaned if len(cleaned) >= 4 else "已根据最新业务要求更新本节核心论述与落地细则，强化量化指标与可执行性。"
        return {
            "action": "replace_section",
            "section_index": max(1, sec_idx),
            "blocks": [
                {"kind": "paragraph", "text": summary_text},
                {
                    "kind": "callout",
                    "title": f"第 {sec_idx} 节修订说明",
                    "text": f"本节已执行局部精准修订：{summary_text[:120]}（其余章节与图表保持完整不变）。",
                },
            ],
            "revision_note": f"局部修订第 {sec_idx} 节正文内容",
        }

    # 4. Update table
    if any(k in low for k in ("修改表格", "更新表格", "改表格", "补充表格")):
        return {
            "action": "update_table",
            "table_index": 0,
            "rows": [
                ["阶段", "周期", "核心交付物", "量化验收指标"],
                ["Phase 1：试点上线", "第 1–2 周", "核心模板库 + 标杆文档", "初稿耗时下降 68%"],
                ["Phase 2：图表联动", "第 3–4 周", "Word 图表 + Excel 多表模型", "QA 一次通过率 ≥ 98%"],
                ["Phase 3：全面推广", "第 5–6 周", "跨格式协作 + 长期记忆沉淀", "团队综合人效 3.4×"],
            ],
            "revision_note": "按对话指令局部更新核心表格数据",
        }

    return None


def _detect_xlsx_patch(user_text: str, existing_artifact: str) -> dict[str, Any] | None:
    """Detect surgical Excel follow-up edits ('加一个sheet', '加折线图', '更新公式', '修复公式')."""
    if existing_artifact != "xlsx":
        return None
    low = user_text.lower()
    if any(k in low for k in ("ppt", "pptx", "word", "docx", "全部重写", "重新生成")):
        return None

    # 1. Add a new sheet (handles '加一个sheet', '加一个敏感性分析 sheet', '新增工作表', etc.)
    if any(k in low for k in ("加一个sheet", "加个sheet", "加sheet", "新增sheet", "新增工作表", "加工作表", "加一张表", "加个表", "增加工作表")) or re.search(
        r"(?:加|增加|新增|补充)\s*(?:一个|个|一张|张)?\s*[^\n，,。！？!]{0,16}\s*(?:sheet|工作表)",
        low,
    ):
        m_name = re.search(
            r"(?:叫|名为|命名为|标题为)\s*[「“\"']?([^」”\"'，,。！？!\s]{2,16})[」”\"']?",
            user_text,
        ) or re.search(
            r"(?:加|增加|新增|补充)\s*(?:一个|个|一张|张)?\s*[「“\"']?([^」”\"'，,。！？!\s的]{2,16})[」”\"']?\s*的?\s*(?:sheet|工作表)",
            user_text,
            flags=re.I,
        )
        sheet_name = m_name.group(1).strip() if m_name else "敏感性分析"
        return {
            "action": "add_sheet",
            "sheet_name": sheet_name,
            "sheet": {
                "name": sheet_name,
                "freeze_panes": "A2",
                "show_gridlines": True,
                "rows": [
                    ["情景假设", "营收弹性系数", "预测半年营收(万元)", "预测毛利(万元)", "较基线变化"],
                    ["保守情景 (-10%)", 0.90, None, None, None],
                    ["基准情景 (100%)", 1.00, None, None, None],
                    ["乐观情景 (+15%)", 1.15, None, None, None],
                ],
                "formulas": [
                    {"cell": "C2", "value": "=SUM('月度明细'!B2:B7)*B2"},
                    {"cell": "C3", "value": "=SUM('月度明细'!B2:B7)*B3"},
                    {"cell": "C4", "value": "=SUM('月度明细'!B2:B7)*B4"},
                    {"cell": "D2", "value": "=C2*'预算假设'!B3"},
                    {"cell": "D3", "value": "=C3*'预算假设'!B3"},
                    {"cell": "D4", "value": "=C4*'预算假设'!B3"},
                    {"cell": "E2", "value": "=IFERROR((C2-C3)/C3,0)"},
                    {"cell": "E3", "value": "=IFERROR((C3-C3)/C3,0)"},
                    {"cell": "E4", "value": "=IFERROR((C4-C3)/C3,0)"},
                ],
                "number_formats": {"B": "0.0%", "C": "#,##0", "D": "#,##0", "E": "0.0%"},
                "conditional_formats": [{"range": "C2:C4", "type": "data_bar"}],
            },
        }

    # 2. Add chart
    if any(k in low for k in ("折线图", "柱状图", "饼图", "环形图", "面积图", "加图表", "加一个图", "加个图")):
        ctype = "line"
        if "柱状" in user_text:
            ctype = "bar"
        elif "环形" in user_text:
            ctype = "doughnut"
        elif "饼图" in user_text:
            ctype = "pie"
        elif "面积" in user_text:
            ctype = "area"
        return {
            "action": "add_chart",
            "sheet_name": "经营总览",
            "chart": {
                "type": ctype,
                "title": "月度目标达成率走势（新增图表）" if ctype == "line" else "月度营收与毛利表现（新增图表）",
                "source_sheet": "月度明细",
                "min_col": 7 if ctype == "line" else 2,
                "max_col": 7 if ctype == "line" else 4,
                "min_row": 1,
                "max_row": 7,
                "cat_col": 1,
                "cat_row": 2,
            },
        }

    # 3. Update / upsert formulas
    if any(k in low for k in ("更新公式", "修改公式", "修复公式", "改公式", "补充公式")):
        return {
            "action": "upsert_formulas",
            "sheet_name": "经营总览",
            "formulas": [
                {"cell": "C2", "value": "=SUM('月度明细'!B2:B7)"},
                {"cell": "D2", "value": "=IFERROR(C2/B2,0)"},
                {"cell": "C3", "value": "=AVERAGE('月度明细'!B2:B7)"},
                {"cell": "D3", "value": "=IFERROR(C3/B3,0)"},
            ],
        }

    return None


def _pinned_patch_request(
    pinned: dict[str, Any] | None,
    user_text: str,
    existing_artifact: str,
) -> tuple[str, dict[str, Any]] | None:
    """Route a UI-pinned ``@Slide N`` / ``@Section`` / ``@Sheet`` target straight to its patch tool."""
    if not pinned:
        return None
    kind = pinned.get("kind")
    expected = {"slide": "pptx", "section": "docx", "sheet": "xlsx"}.get(str(kind))
    if expected is None or existing_artifact != expected:
        return None

    clean = re.sub(r"@\s*(?:Slide|Section|Sheet)\s*[:：]?\s*\S*", "", user_text, flags=re.I).strip() or user_text.strip()
    index = pinned.get("index") if isinstance(pinned.get("index"), int) else None
    name = str(pinned.get("name") or "").strip()

    if kind == "slide" and index and index >= 1:
        req = _detect_single_slide_patch(f"修改第{index}页 {clean}", "pptx")
        if req is None:
            req = {"slide_number": index, "patch": {"takeaway": f"本页修订要点：{clean[:64]}"}}
        req["slide_number"] = index
        return "slide", req

    if kind == "section":
        req = _detect_docx_patch(clean, "docx")
        if req is not None and req.get("action") in {"add_chart", "add_diagram"}:
            pass
        else:
            summary_text = clean if len(clean) >= 4 else "已根据最新业务要求更新本节核心论述与落地细则，强化量化指标与可执行性。"
            req = {
                "action": "replace_section",
                "blocks": [
                    {"kind": "paragraph", "text": summary_text},
                    {
                        "kind": "callout",
                        "title": "本节修订说明",
                        "text": f"本节已执行定向精准修订：{summary_text[:120]}（其余章节与图表保持完整不变）。",
                    },
                ],
                "revision_note": f"定向修订{pinned.get('label') or '目标章节'}",
            }
        if index:
            req["section_index"] = index
        if name:
            req["target"] = name
        if "section_index" not in req and "target" not in req:
            return None
        return "section", req

    if kind == "sheet" and name:
        req = _detect_xlsx_patch(clean, "xlsx")
        if req is not None and req.get("action") in {"add_chart", "upsert_formulas"}:
            req["sheet_name"] = name
        elif req is not None and req.get("action") == "add_sheet":
            pass  # user explicitly asked for a brand-new sheet while a sheet is pinned
        else:
            row_count = pinned.get("row_count") if isinstance(pinned.get("row_count"), int) else 1
            req = {
                "action": "update_cells",
                "sheet_name": name,
                "cells": [{"cell": f"A{row_count + 2}", "value": f"修订备注：{clean[:48]}"}],
            }
        return "sheet", req

    return None


def _is_retheme_request(user_text: str, existing_artifact: str) -> bool:
    if not existing_artifact:
        return False
    low = user_text.lower()
    # If user asks to convert format or add/change content, it's not a pure retheme
    if any(k in low for k in ("word", "docx", "excel", "xlsx", "ppt", "pptx", "补充一页", "增加一页", "重写", "精简文案")):
        return False
    if _detect_single_slide_patch(user_text, existing_artifact) is not None:
        return False
    if _detect_docx_patch(user_text, existing_artifact) is not None:
        return False
    if _detect_xlsx_patch(user_text, existing_artifact) is not None:
        return False
    return any(
        k in low
        for k in (
            "换深色", "深色", "暗黑", "科技风", "换浅色", "浅色", "换主题", "换配色",
            "换风格", "黑曜石", "鼠尾草", "北欧", "暖象牙", "杂志", "retheme", "换模板",
        )
    )


def _pick_template_id(
    artifact_type: str,
    user_text: str,
    template_hint: str,
    available_templates: list[dict[str, Any]] | None = None,
) -> str:
    low = user_text.lower()
    if template_hint:
        # Only honor template_hint if it matches the chosen artifact_type
        if template_hint.startswith(f"{artifact_type}-") or any(
            t.get("id") == template_hint and t.get("artifact_type") == artifact_type
            for t in (available_templates or [])
        ):
            return template_hint

    if artifact_type == "pptx":
        if any(k in low for k in ("路演", "融资", "黑曜石", "pitch", "投资")):
            return "pptx-obsidian-pitch"
        if any(k in low for k in ("深色", "暗黑", "发布会", "科技", "ai", "智能体", "keynote")):
            return "pptx-midnight-keynote"
        if any(k in low for k in ("架构", "技术", "研发", "北欧", "系统")):
            return "pptx-nordic-tech"
        if any(k in low for k in ("治理", "客户方案", "鼠尾草", "企业服务", "交付")):
            return "pptx-sage-solution"
        if any(k in low for k in ("品牌", "营销", "创意", "杂志", "暖杏", "设计")):
            return "pptx-editorial-rose"
        return "pptx-executive-ivory"

    if artifact_type == "docx":
        if any(k in low for k in ("架构", "技术", "评审", "接口", "spec", "系统")):
            return "docx-tech-spec"
        if any(k in low for k in ("会议", "纪要", "周会", "复盘会", "待办")):
            return "docx-meeting-minutes"
        if any(k in low for k in ("年度", "年终", "总结报告", "复盘")):
            return "docx-annual-report"
        return "docx-executive-proposal"

    # xlsx
    if any(k in low for k in ("损益", "财务", "现金流", "p&l", "营收")):
        return "xlsx-financial-pl"
    if any(k in low for k in ("预算", "成本", "项目", "费用")):
        return "xlsx-project-budget"
    if any(k in low for k in ("销售", "漏斗", "管道", "pipeline", "客户")):
        return "xlsx-sales-pipeline"
    return "xlsx-ops-kpi"


def _derive_topic_title(user_text: str, first_topic_text: str, artifact_type: str) -> str:
    """Create a clean, concise Chinese title derived from the user's request."""
    source = user_text
    # If the current message is a short follow-up, anchor on the initial topic
    if len(user_text) < 18 and first_topic_text and first_topic_text != user_text:
        source = first_topic_text
    cleaned = re.sub(
        r"^(?:(?:请帮我|帮我|请为我|给我|制作一份|生成一份|做一份|写一份|做一个|生成|制作|设计|导出配套)\s*)+",
        "",
        source.strip(),
    )
    cleaned = re.sub(r"[。！？!?].*$", "", cleaned).strip()
    cleaned = re.sub(r"(的?\s*(pptx?|docx?|xlsx?|word|excel|幻灯片|演示文稿|工作簿))$", "", cleaned, flags=re.I).strip()
    if len(cleaned) > 26:
        cleaned = cleaned[:26].rstrip("，,、 ")
    if not cleaned:
        defaults = {
            "pptx": "AI 驱动的数字化产品方案汇报",
            "docx": "系统架构评审与实施方案说明书",
            "xlsx": "季度业务经营 KPI 分析看板",
        }
        return defaults.get(artifact_type, "办公文档成果汇报")
    return cleaned


def _extract_source_snippets(tool_outputs: dict[str, list[dict[str, Any]]]) -> list[dict[str, str]]:
    """Pull real uploaded file summaries read via `read_uploaded_file` or `search_uploaded_docs`."""
    snippets: list[dict[str, str]] = []
    seen_files: set[str] = set()
    for item in tool_outputs.get("search_uploaded_docs", []):
        if item.get("ok") and isinstance(item.get("hits"), list):
            for hit in item["hits"][:3]:
                if not isinstance(hit, dict):
                    continue
                fname = str(hit.get("filename") or "").strip()
                txt = str(hit.get("text") or "").strip()
                citation = str(hit.get("citation") or "").strip()
                if not fname or not txt:
                    continue
                seen_files.add(fname)
                snippets.append(
                    {
                        "id": f"rag-{len(snippets) + 1}",
                        "filename": fname,
                        "label": citation or f"RAG 检索资料：{fname}",
                        "excerpt": txt[:280],
                    }
                )
    for item in tool_outputs.get("read_uploaded_file", []):
        if item.get("ok") and item.get("filename"):
            fname = str(item["filename"])
            if fname in seen_files:
                continue
            preview = str(item.get("preview_text") or item.get("summary") or "").strip()
            snippets.append(
                {
                    "id": f"src-{len(snippets) + 1}",
                    "filename": fname,
                    "label": f"用户上传资料：{fname}",
                    "excerpt": preview[:280],
                }
            )
    return snippets


def _build_demo_pptx_spec(
    title: str,
    template_id: str,
    user_text: str,
    source_snippets: list[dict[str, str]],
) -> dict[str, Any]:
    """Generate a rich, high-aesthetic 6-slide PPTX spec tailored to the user's topic."""
    concise = "精简" in user_text
    add_comparison = any(k in user_text for k in ("对比", "补充一页", "增加一页", "竞品"))
    low = (title + " " + user_text).lower()

    is_launch = any(k in low for k in ("发布会", "新品", "产品", "ai", "agent", "智能体", "路演"))
    is_tech = any(k in low for k in ("架构", "技术", "系统", "工程", "平台"))

    source_note = (
        f"基于上传资料《{source_snippets[0]['filename']}》与业务测算整理"
        if source_snippets
        else "Office-Agent Studio · 决策驱动演示提案"
    )

    scenario = "launch_keynote" if is_launch else ("technical_architecture" if is_tech else "executive_proposal")
    motion_style = "narrative" if "midnight" in template_id or "obsidian" in template_id else "subtle"

    slides: list[dict[str, Any]] = [
        {
            "layout": "cover",
            "eyebrow": "EXECUTIVE BRIEFING · 2026" if not is_launch else "PRODUCT KEYNOTE · 2026",
            "title": title,
            "subtitle": source_note,
            "meta": "Office-Agent Studio 自动编排 · 可编辑源码工作区",
        },
        {
            "layout": "metrics",
            "eyebrow": "01 / 核心价值与目标指标",
            "title": f"围绕「{title[:16]}」建立可量化的业务与效率突破",
            "subtitle": "以关键北极星指标定义阶段性交付标准，确保投入产出透明可追踪",
            "metrics": [
                {"value": "3.4×", "label": "核心交付效率提升", "delta": "端到端周期缩短 70%"},
                {"value": "98.6%", "label": "结构与口径一次通过率", "delta": "内置自动化质检闭环"},
                {"value": "42%", "label": "综合运营与人力成本下降", "delta": "标准化模板持续复用"},
                {"value": "6 周", "label": "试点上线至全量推广周期", "delta": "分阶段里程碑验收"},
            ],
            "takeaway": (
                f"资料摘录：{source_snippets[0]['excerpt'][:90]}"
                if source_snippets and source_snippets[0]["excerpt"]
                else "结论：优先在高频核心场景完成闭环验证，再以模块化能力向全团队推广。"
            ),
        },
        {
            "layout": "two_column",
            "eyebrow": "02 / 现状痛点与方案破局",
            "title": "从碎片化手工协同升级为标准化智能交付体系",
            "left": {
                "title": "当前核心挑战",
                "badge": "PAIN POINTS",
                "points": [
                    "信息分散在多份文档与表格，汇总核对耗时",
                    "输出风格依赖个人经验，缺少统一审美与规范",
                    "多轮修改难以追溯决策依据与数据口径",
                ]
                if concise
                else [
                    "多源资料分散在 PDF/Word/Excel 中，人工摘录与对齐耗时耗力",
                    "不同团队交付物视觉风格割裂，缺乏可复用的高审美模板资产",
                    "反复改稿过程不透明，关键假设与历史偏好难以长期沉淀复用",
                    "缺少自动化质检防线，排版溢出、公式断链等问题靠肉眼排查",
                ],
            },
            "right": {
                "title": "升级后的目标方案",
                "badge": "SOLUTION",
                "points": [
                    "多格式资料一键解析，事实与数据自动可追溯",
                    "模板库 + 长期偏好记忆，风格统一且秒级切换",
                    "源码级编辑 + 自动 QA 渲染，确保每次稳态交付",
                ]
                if concise
                else [
                    "统一解析上传资料并注入受控上下文，确保核心结论有据可查",
                    "内置 14 套专业设计模板并支持自定义保存，一键换肤不丢内容",
                    "显式 ReAct 规划与大纲预览，随时针对单页或风格对话微调",
                    "构建、原生动效、质检与 LibreOffice 渲染四重门禁保障质量",
                ],
            },
        },
        {
            "layout": "chart_insight",
            "eyebrow": "03 / 量化趋势与投入产出测算",
            "title": "季度推进节奏下，效率收益在第 2 季度进入指数释放期",
            "chart": {
                "type": "bar",
                "title": "季度覆盖率与效率指数对比（示例测算）",
                "labels": ["Q1 试点", "Q2 推广", "Q3 深化", "Q4 全面"],
                "series": [
                    {"name": "自动化交付占比(%)", "values": [28, 56, 79, 92]},
                    {"name": "综合效率指数", "values": [35, 64, 85, 98]},
                ],
            },
            "insights": [
                {"title": "Q1 快速立项验证", "detail": "聚焦 2 个标杆场景打通模板与资料接入，验证 3× 提效"},
                {"title": "Q2 资产沉淀复用", "detail": "团队自定义模板与记忆偏好生效，返工率下降超过 50%"},
                {"title": "Q3-Q4 规模化收益", "detail": "跨 PPT/Word/Excel 协同生成，形成组织级知识复利"},
            ],
        },
        {
            "layout": "process",
            "eyebrow": "04 / 四阶段实施路线图",
            "title": "以 4 个清晰里程碑控制风险，确保 6 周内交付可见成果",
            "steps": [
                {"step": "01", "title": "需求与资料盘点", "detail": "梳理核心场景、历史模板与口径规范（第 1 周）"},
                {"step": "02", "title": "原型与模板定制", "detail": "沉淀品牌配色模板并完成首轮端到端联调（第 2-3 周）"},
                {"step": "03", "title": "试点运行与质检", "detail": "真实业务材料压测，完善 QA 与记忆规则（第 4-5 周）"},
                {"step": "04", "title": "全员推广与复盘", "detail": "沉淀最佳实践与指标看板，持续迭代升级（第 6 周）"},
            ],
        },
    ]

    if add_comparison:
        slides.append(
            {
                "layout": "table_summary",
                "eyebrow": "05 / 方案多维对比评估",
                "title": "与传统手工制作及黑盒生成工具的核心能力对比",
                "headers": ["评估维度", "传统手工制作", "黑盒 AI 工具", "本方案（受控源码 Studio）"],
                "rows": [
                    ["初稿交付耗时", "4–8 小时", "3–5 分钟", "1–2 分钟（含实时大纲预览）"],
                    ["二次可编辑性", "高（纯人工）", "低（难以精准改稿）", "极高（原生 Office + 源码可调）"],
                    ["品牌模板一致性", "依赖设计师把关", "随机漂移", "100% 锁定色板与版式规则"],
                    ["数据与质量校验", "人工肉眼检查", "无质检门禁", "自动 QA + 动效 + 公式断链检查"],
                ],
                "takeaway": "对比结论：同时兼顾 AI 的生成速度与企业交付所需的确定性、可编辑性与品牌一致性。",
            }
        )
    else:
        slides.append(
            {
                "layout": "cards",
                "eyebrow": "05 / 关键能力矩阵与保障机制",
                "title": "三大核心底座支撑高质量、可持续演进的交付体验",
                "cards": [
                    {
                        "title": "统一视觉设计系统",
                        "tag": "DESIGN",
                        "body": "内置多套高审美色板与版式引擎，支持一键换肤与团队专属模板沉淀。",
                    },
                    {
                        "title": "透明 ReAct 协作",
                        "tag": "AGENT",
                        "body": "规划、思考、工具调用与大纲实时可见，支持多轮自然语言精准修订。",
                    },
                    {
                        "title": "确定性质量门禁",
                        "tag": "QUALITY",
                        "body": "强制执行结构校验、原生动效覆盖、风格一致性检查与可视化渲染预览。",
                    },
                ],
            }
        )

    slides.append(
        {
            "layout": "closing",
            "eyebrow": "NEXT STEPS · 行动建议",
            "title": "立即启动首批标杆场景试点",
            "subtitle": "建议本周确认试点范围与品牌模板，下周产出首套业务交付成果",
            "actions": [
                "确认 1–2 个高频汇报/文档场景作为试点切入点",
                "导入现有品牌色板与历史资料，建立团队专属模板库",
                "开启长期记忆偏好沉淀，持续提升后续交付契合度",
            ],
        }
    )

    return {
        "title": title,
        "subtitle": source_note,
        "template_id": template_id,
        "scenario": scenario,
        "motion_style": motion_style,
        "slides": slides,
    }


def _build_demo_docx_spec(
    title: str,
    template_id: str,
    user_text: str,
    source_snippets: list[dict[str, str]],
) -> dict[str, Any]:
    """Generate a rich, structured DOCX spec with cover_meta, charts, diagrams, callouts, kv_grid, tables, bullets."""
    low = (title + " " + user_text).lower()
    is_tech = "tech" in template_id or any(k in low for k in ("架构", "技术", "评审", "系统"))
    is_meeting = "meeting" in template_id or any(k in low for k in ("会议", "纪要"))

    sources = [
        {"id": s["id"], "label": s["label"], "path": s["filename"]} for s in source_snippets
    ] or [
        {"id": "internal-brief", "label": "本次对话需求说明书与内部测算口径（示例）", "path": "brief.md"}
    ]

    cover_meta = [
        {"label": "文档版本", "value": "V1.0 评审版"},
        {"label": "视觉模板", "value": template_id},
        {"label": "目标受众", "value": "架构委员会 / 研发团队" if is_tech else ("核心参会成员" if is_meeting else "管理层 / 业务决策人")},
        {"label": "编制方式", "value": "Office-Agent Studio（图文一体）"},
    ]

    if is_meeting:
        blocks: list[dict[str, Any]] = [
            {
                "kind": "kv_grid",
                "items": [
                    ["文档类型", "结构化会议纪要"],
                    ["会议主题", title],
                    ["决策状态", "已对齐核心里程碑"],
                    ["生成方式", "Office-Agent Studio"],
                ],
            },
            {
                "kind": "callout",
                "title": "核心决议摘要",
                "text": "1）确认本阶段优先推进高价值核心模块；2）明确各团队交付接口与验收时间点；3）建立每周五固定复盘与风险同步机制。",
            },
            {"kind": "heading", "level": 1, "text": "一、讨论议题与关键共识"},
            {
                "kind": "bullets",
                "items": [
                    "目标口径统一：以可量化的业务交付周期与质量通过率作为第一阶段核心验收指标。",
                    "协同机制升级：所有方案文档与数据报表统一纳入版本化模板体系，减少返工。",
                    "风险前置识别：针对跨部门数据依赖项，提前一周完成接口与口径锁定。",
                ],
            },
            {
                "kind": "diagram",
                "diagram_type": "flow",
                "title": "会后行动项协同推进流程",
                "nodes": [
                    {"tag": "W1", "title": "大纲与模板锁定", "detail": "确认文档与报表规范"},
                    {"tag": "W2", "title": "核心接口联调", "detail": "完成数据口径与质检接入"},
                    {"tag": "W3", "title": "标杆试点验收", "detail": "复核交付质量与提效基线"},
                    {"tag": "W4", "title": "周会复盘推广", "detail": "沉淀经验并向全团队推广"},
                ],
                "caption": "会后四阶段里程碑协同推进流程图",
            },
            {"kind": "heading", "level": 1, "text": "二、行动项与责任人清单"},
            {
                "kind": "table",
                "rows": [
                    ["编号", "行动项", "负责角色", "截止时间", "验收标准"],
                    ["A-01", "输出详细方案大纲与模板规范", "产品负责人", "本周五", "评审通过并入库"],
                    ["A-02", "完成核心接口联调与自动化质检", "研发负责人", "下周三", "回归测试 100% 通过"],
                    ["A-03", "整理业务指标基线与对比看板", "数据分析师", "下周五", "口径确认无误"],
                ],
            },
            {
                "kind": "chart",
                "chart_type": "horizontal_bar",
                "title": "各核心工作流当前就绪度评估",
                "categories": ["需求口径对齐", "模板规范入库", "接口联调测试", "试点上线准备"],
                "series": [{"name": "当前完成度(%)", "values": [95, 82, 68, 54]}],
                "unit": "%",
                "caption": "各工作流当前就绪度进展对比（示例评估）",
            },
            {"kind": "heading", "level": 1, "text": "三、待跟进风险与下次议程"},
            {
                "kind": "quote",
                "text": "会议结论落地原则：每项决议必须绑定唯一责任人、明确截止日期与可量化验收标准。",
            },
            {
                "kind": "paragraph",
                "text": "下一次同步会重点检查试点上线数据、跨团队资源瓶颈及第二阶段推广计划。",
            },
        ]
    elif is_tech:
        blocks = [
            {
                "kind": "kv_grid",
                "items": [
                    ["文档类型", "技术架构评审方案"],
                    ["方案标题", title],
                    ["评审阶段", "RFC / 架构冻结前评审"],
                    ["质量门禁", "结构 + 图表 + 来源校验"],
                ],
            },
            {
                "kind": "callout",
                "title": "架构决策摘要（ADR Summary）",
                "text": "采用「前后端分层 + 受控源码工作区 + 确定性质量门禁」架构：LLM 负责规划与结构化工具调用，底层三格式编译、图表绘制与公式重算保持 100% 确定性，兼顾智能灵活性与工程可维护性。",
            },
            {"kind": "heading", "level": 1, "text": "1. 背景与设计目标"},
            {
                "kind": "paragraph",
                "text": f"本文档围绕「{title}」阐述整体系统架构、模块边界、关键数据流、量化性能基准以及灰度上线策略，供架构评审委员会与研发团队决策参考。",
            },
            {
                "kind": "bullets",
                "items": [
                    "高透明可观测：全链路事件流式输出，支持过程追溯、源码查看与故障复现。",
                    "三格式对称能力：PPTX / DOCX / XLSX 均具备受控源码编排、局部 Patch 与自动 QA 闭环。",
                    "安全与隔离：上传文件执行路径清洗与提示词注入隔离，交付产物通过原子替换发布。",
                ],
            },
            {"kind": "heading", "level": 1, "text": "2. 系统分层架构与模块职责"},
            {
                "kind": "diagram",
                "diagram_type": "architecture",
                "title": "Office-Agent Studio 四层系统架构图",
                "layers": [
                    {"name": "接入与交互层", "components": ["React Studio 工作台", "FastAPI REST/SSE 网关", "文件解析隔离区"]},
                    {"name": "智能体编排层", "components": ["ReAct 异步循环", "三层 KV 缓存 Prompt", "15 工具动态路由"]},
                    {"name": "三格式引擎层", "components": ["PPTX 动效编排", "DOCX 高清图表渲染", "XLSX 公式重算 QA"]},
                    {"name": "状态与记忆层", "components": ["SQLite 会话与锚点", "JSONL 长期偏好记忆", "磁盘工作区真源"]},
                ],
                "caption": "系统四层分层架构与核心组件职责示意",
            },
            {
                "kind": "table",
                "rows": [
                    ["层级", "核心模块", "主要职责", "关键技术选型"],
                    ["接入层", "REST + SSE Gateway", "会话管理、流式推送、文件上传与安全静态服务", "FastAPI + Uvicorn"],
                    ["智能体层", "ReAct Orchestrator", "上下文装配、工具调度、局部 Patch 与 QA 自修复", "DeepSeek V3/R1 + HTTPX"],
                    ["引擎层", "Document Builders", "PPTX/DOCX/XLSX 编译、图表渲染与公式重算校验", "Node/PptxGenJS + Python + LibreOffice"],
                    ["状态层", "Memory & Session Store", "三档水位上下文压缩 + 长期偏好事件溯源", "SQLite + JSONL Profile"],
                ],
            },
            {"kind": "heading", "level": 1, "text": "3. 量化效能基准与趋势预测"},
            {
                "kind": "chart",
                "chart_type": "bar",
                "title": "各季度自动化交付效率与 QA 通过率对比",
                "categories": ["Q1 试点", "Q2 推广", "Q3 深化", "Q4 全面"],
                "series": [
                    {"name": "自动化覆盖率(%)", "values": [32, 60, 82, 94]},
                    {"name": "QA 一次通过率(%)", "values": [91, 95, 98, 99]},
                ],
                "unit": "%",
                "caption": "四阶段推进下自动化覆盖率与 QA 一次通过率提升趋势（示例基准）",
            },
            {"kind": "heading", "level": 1, "text": "4. 风险评估与回滚预案"},
            {
                "kind": "quote",
                "text": "核心原则：一切外部渲染与模型调用必须具备超时控制与降级路径，任何单步失败不得破坏已有可用版本。",
            },
            {
                "kind": "bullets",
                "items": [
                    "模型超时或限流：支持无缝切换备用模型或本地演示引擎，保留已有会话状态。",
                    "构建/QA 失败：保留旧版产物不覆盖，将结构化报错（含公式单元格定位）回传 Agent 自动修复。",
                    "上下文膨胀：达到红区水位自动触发 6 槽位结构化锚点压缩，确保多轮修订不漂移。",
                ],
            },
        ]
    else:
        blocks = [
            {
                "kind": "kv_grid",
                "items": [
                    ["文档类型", "高管级商业方案说明书"],
                    ["项目主题", title],
                    ["适用受众", "管理层 / 业务决策人"],
                    ["版本状态", "V1.0 评审稿"],
                ],
            },
            {
                "kind": "callout",
                "title": "执行摘要（Executive Summary）",
                "text": f"本方案围绕「{title}」提出分阶段落地路径，预计通过标准化流程与三格式智能化协同工具，在 6 周内实现核心交付提效 3.4 倍、返工率下降 50% 以上。",
            },
            {"kind": "heading", "level": 1, "text": "一、项目背景与核心痛点"},
            {
                "kind": "paragraph",
                "text": (
                    f"结合已上传参考资料《{source_snippets[0]['filename']}》的核心内容，当前业务在文档沉淀、跨部门协同与高质量对外输出方面存在明显效率瓶颈。"
                    if source_snippets
                    else f"在推进「{title}」的过程中，团队面临资料分散、风格难统一、多轮修订耗时高等共性痛点，亟需建立系统化智能交付体系。"
                ),
            },
            {"kind": "heading", "level": 1, "text": "二、总体方案架构与核心举措"},
            {
                "kind": "diagram",
                "diagram_type": "flow",
                "title": "方案落地四阶段协同闭环",
                "nodes": [
                    {"tag": "01", "title": "资产盘点", "detail": "梳理高频模板与口径"},
                    {"tag": "02", "title": "智能编排", "detail": "大纲先行与三格式生成"},
                    {"tag": "03", "title": "局部微调", "detail": "对话式增图与精准修订"},
                    {"tag": "04", "title": "复利沉淀", "detail": "自动质检与长期记忆复用"},
                ],
                "caption": "端到端智能交付落地闭环流程图",
            },
            {
                "kind": "bullets",
                "items": [
                    "建立统一模板与视觉资产库，沉淀组织级高审美标准。",
                    "引入透明可控的智能体协作流，先定大纲再生成，随时对话式微调单页/单节/单表。",
                    "落地自动化质量校验与版本追溯机制，确保对外交付零低级失误。",
                ],
            },
            {"kind": "heading", "level": 1, "text": "三、里程碑与投入产出测算"},
            {
                "kind": "chart",
                "chart_type": "line",
                "title": "季度交付提效与综合成本下降趋势（示例测算）",
                "categories": ["Q1 试点", "Q2 推广", "Q3 深化", "Q4 全面"],
                "series": [
                    {"name": "综合人效指数", "values": [140, 220, 290, 340]},
                    {"name": "自动化覆盖率(%)", "values": [35, 62, 81, 93]},
                ],
                "unit": "指数/%",
                "caption": "分阶段推进下团队综合人效指数与自动化覆盖率变化曲线",
            },
            {
                "kind": "table",
                "rows": [
                    ["阶段", "时间周期", "关键交付物", "预期量化收益"],
                    ["阶段一：试点验证", "第 1–2 周", "核心模板 + 首套标杆交付", "单份耗时下降 65%"],
                    ["阶段二：能力拓展", "第 3–4 周", "跨 PPT/Word/Excel 联动", "团队复用率达到 70%+"],
                    ["阶段三：全面推广", "第 5–6 周", "长期记忆沉淀 + 经营复盘", "综合人效提升 3.4×"],
                ],
            },
            {"kind": "heading", "level": 1, "text": "四、决策建议与下一步"},
            {
                "kind": "quote",
                "text": "建议立即批准试点立项，由业务与技术联合小组在两周内交付首批可验收成果。",
            },
        ]

    if source_snippets and source_snippets[0]["excerpt"]:
        blocks.insert(
            2,
            {
                "kind": "callout",
                "title": f"参考资料摘录（{source_snippets[0]['filename']}）",
                "text": source_snippets[0]["excerpt"][:240],
            },
        )

    return {
        "title": title,
        "subtitle": f"Office-Agent Studio 编制 · 模板 {template_id}",
        "template_id": template_id,
        "cover_meta": cover_meta,
        "toc": True,
        "blocks": blocks,
        "sources": sources,
        "revisions": [{"date": "2026-12-17", "change": "初始版本生成（含数据图表与结构示意图）并通过自动化结构校验"}],
    }


def _build_demo_xlsx_spec(
    title: str,
    template_id: str,
    user_text: str,
    source_snippets: list[dict[str, str]],
) -> dict[str, Any]:
    """Generate a rich 3-sheet XLSX model (经营总览 Dashboard + 月度明细 + 预算假设) with cross-sheet formulas & charts."""
    sources = [
        {"id": s["id"], "label": s["label"], "path": s["filename"]} for s in source_snippets
    ] or [
        {"id": "studio-model", "label": "半年度经营分析多表联动模型（公式自动计算，可直接替换底表数据）", "path": "workbook.json"}
    ]

    monthly_formulas: list[dict[str, str]] = []
    for r in range(2, 8):
        monthly_formulas.extend(
            [
                {"cell": f"D{r}", "value": f"=B{r}-C{r}"},
                {"cell": f"E{r}", "value": f"=IFERROR(D{r}/B{r},0)"},
                {"cell": f"F{r}", "value": "='预算假设'!$B$2"},
                {"cell": f"G{r}", "value": f"=IFERROR(B{r}/F{r},0)"},
            ]
        )
    monthly_formulas.extend(
        [
            {"cell": "B8", "value": "=SUM(B2:B7)"},
            {"cell": "C8", "value": "=SUM(C2:C7)"},
            {"cell": "D8", "value": "=SUM(D2:D7)"},
            {"cell": "E8", "value": "=IFERROR(D8/B8,0)"},
            {"cell": "F8", "value": "=SUM(F2:F7)"},
            {"cell": "G8", "value": "=IFERROR(B8/F8,0)"},
        ]
    )

    return {
        "title": title,
        "template_id": template_id,
        "sheets": [
            {
                "name": "经营总览",
                "freeze_panes": "A2",
                "auto_filter": "A1:E6",
                "show_gridlines": True,
                "rows": [
                    ["核心经营指标", "预算基准", "半年度实际", "达成/偏差率", "状态评估"],
                    ["半年度累计营收(万元)", None, None, None, "超额完成"],
                    ["月均营收规模(万元)", None, None, None, "稳步攀升"],
                    ["半年度累计毛利(万元)", None, None, None, "盈利强劲"],
                    ["综合毛利率", None, None, None, "高于基准"],
                    ["月均目标达成率", 1.0, None, None, "全季达标"],
                ],
                "formulas": [
                    {"cell": "B2", "value": "='预算假设'!B4"},
                    {"cell": "C2", "value": "=SUM('月度明细'!B2:B7)"},
                    {"cell": "D2", "value": "=IFERROR(C2/B2,0)"},
                    {"cell": "B3", "value": "='预算假设'!B2"},
                    {"cell": "C3", "value": "=AVERAGE('月度明细'!B2:B7)"},
                    {"cell": "D3", "value": "=IFERROR(C3/B3,0)"},
                    {"cell": "B4", "value": "='预算假设'!B4*'预算假设'!B3"},
                    {"cell": "C4", "value": "=SUM('月度明细'!D2:D7)"},
                    {"cell": "D4", "value": "=IFERROR(C4/B4,0)"},
                    {"cell": "B5", "value": "='预算假设'!B3"},
                    {"cell": "C5", "value": "=IFERROR(C4/C2,0)"},
                    {"cell": "D5", "value": "=IFERROR(C5/B5,0)"},
                    {"cell": "C6", "value": "=AVERAGE('月度明细'!G2:G7)"},
                    {"cell": "D6", "value": "=IFERROR(C6/B6,0)"},
                ],
                "number_formats": {
                    "B2": "#,##0",
                    "C2": "#,##0",
                    "B3": "#,##0",
                    "C3": "#,##0",
                    "B4": "#,##0",
                    "C4": "#,##0",
                    "B5": "0.0%",
                    "C5": "0.0%",
                    "B6": "0.0%",
                    "C6": "0.0%",
                    "D": "0.0%",
                },
                "conditional_formats": [{"range": "D2:D6", "type": "data_bar"}],
                "charts": [
                    {
                        "type": "bar",
                        "title": "月度营收、直接成本与毛利趋势（万元）",
                        "source_sheet": "月度明细",
                        "min_col": 2,
                        "max_col": 4,
                        "min_row": 1,
                        "max_row": 7,
                        "cat_col": 1,
                        "cat_row": 2,
                        "anchor": "G2",
                    },
                    {
                        "type": "pie",
                        "title": "各月营收贡献占比",
                        "source_sheet": "月度明细",
                        "min_col": 2,
                        "max_col": 2,
                        "min_row": 1,
                        "max_row": 7,
                        "cat_col": 1,
                        "cat_row": 2,
                        "anchor": "G19",
                    },
                ],
            },
            {
                "name": "月度明细",
                "freeze_panes": "A2",
                "auto_filter": "A1:G8",
                "show_gridlines": True,
                "totals_row": True,
                "rows": [
                    ["月份", "实际营收(万元)", "直接成本(万元)", "毛利(万元)", "毛利率", "月度目标(万元)", "目标达成率"],
                    ["1月", 380, 165, None, None, None, None],
                    ["2月", 420, 178, None, None, None, None],
                    ["3月", 465, 192, None, None, None, None],
                    ["4月", 490, 198, None, None, None, None],
                    ["5月", 535, 212, None, None, None, None],
                    ["6月", 590, 228, None, None, None, None],
                    ["合计/均值", None, None, None, None, None, None],
                ],
                "formulas": monthly_formulas,
                "number_formats": {
                    "B": "#,##0",
                    "C": "#,##0",
                    "D": "#,##0",
                    "E": "0.0%",
                    "F": "#,##0",
                    "G": "0.0%",
                },
                "conditional_formats": [
                    {"range": "B2:B7", "type": "data_bar"},
                    {"range": "G2:G7", "type": "color_scale"},
                ],
            },
            {
                "name": "预算假设",
                "freeze_panes": "A2",
                "auto_filter": "A1:D6",
                "show_gridlines": True,
                "rows": [
                    ["假设参数", "设定值", "单位", "业务口径说明"],
                    ["月度营收基线目标", 450, "万元/月", "半年度平均月度经营基线目标"],
                    ["目标毛利率基准", 0.58, "%", "核心订阅与 AI 增值服务综合毛利率"],
                    ["半年度总营收目标", None, "万元", "按 6 个月基线目标自动汇总计算"],
                    ["研发与算力费用率上限", 0.18, "%", "占当期营收比例管控红线"],
                    ["交付一次通过率目标", 0.96, "%", "自动化质检门禁达标基准"],
                ],
                "formulas": [
                    {"cell": "B4", "value": "=B2*6"},
                ],
                "number_formats": {
                    "B2": "#,##0",
                    "B3": "0.0%",
                    "B4": "#,##0",
                    "B5": "0.0%",
                    "B6": "0.0%",
                },
            },
        ],
        "sources": sources,
    }


def _detect_preference_suggestion(user_text: str, template_id: str) -> dict[str, Any] | None:
    """Detect if the user expressed an explicit reusable preference worth proposing."""
    low = user_text.lower()
    if any(k in low for k in ("深色", "暗黑", "科技风", "黑曜石")):
        return {
            "key": "visual_style",
            "value": "dark_keynote",
            "label": "偏好深色科技感演示风格（Midnight / Obsidian）",
            "reason": "你在本轮要求了深色/科技风配色，记住后后续新建 PPT 将优先推荐深色高对比主题。",
            "polarity": "prefer",
            "artifact_type": "pptx",
        }
    if any(k in low for k in ("精简", "少字", "留白")):
        return {
            "key": "copy_density",
            "value": "concise_high_whitespace",
            "label": "偏好精简高留白文案（每页不超过 3 条核心要点）",
            "reason": "你希望控制文字密度与留白，记住后后续文稿默认采用高管精简口径。",
            "polarity": "prefer",
            "artifact_type": "pptx",
        }
    if any(k in low for k in ("浅色", "暖象牙", "商务")):
        return {
            "key": "visual_style",
            "value": "editorial_light_ivory",
            "label": "偏好暖象牙浅色商务汇报风格",
            "reason": "适合高管评审与打印阅读，记住后将作为默认汇报主题。",
            "polarity": "prefer",
            "artifact_type": "pptx",
        }
    if "docx" in template_id and any(k in low for k in ("架构", "技术")):
        return {
            "key": "doc_structure",
            "value": "adr_and_risk_matrix",
            "label": "技术方案文档默认附带 ADR 摘要与风险矩阵表",
            "reason": "帮助评审团队快速抓住关键技术决策与回滚预案。",
            "polarity": "prefer",
            "artifact_type": "docx",
        }
    return None


class DemoRuleProvider(BaseLLMProvider):
    """Deterministic zero-API-key provider that runs the REAL end-to-end ReAct tool pipeline."""

    provider_name = "demo"
    default_model = "studio-demo-agent"
    reasoner_model = "studio-demo-reasoner"

    async def _stream_text(self, chunk_type: ChunkType, text: str, step: int = 16) -> AsyncIterator[StreamChunk]:
        for i in range(0, len(text), step):
            yield StreamChunk(type=chunk_type, delta=text[i : i + step])
            await asyncio.sleep(0.012)

    def _estimate_demo_usage(
        self,
        messages: list[dict[str, Any]],
        emitted_text: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Emit realistic estimated usage & prefix-cache hit metrics in Demo mode."""
        prompt_parts: list[str] = []
        for m in messages:
            prompt_parts.append(str(m.get("content") or ""))
            if m.get("tool_calls"):
                prompt_parts.append(json.dumps(m["tool_calls"], ensure_ascii=False))
        prompt_tokens = max(1, estimate_tokens("\n".join(prompt_parts)))

        # Layer 1 (frozen static prompt) is always prefix-cached; on subsequent ReAct
        # iterations or multi-turn chats, stable Layer 2 + prior turns also hit KV cache.
        layer1_tokens = estimate_tokens(str(messages[0].get("content") or "")) if messages else 0
        has_tool_history = any(m.get("role") == "tool" for m in messages)
        prior_user_turns = sum(1 for m in messages if m.get("role") == "user")
        if has_tool_history:
            # Intra-turn ReAct iteration: Layer 1 + Layer 2 + earlier messages hit cache
            prefix_tokens = estimate_tokens(
                "\n".join(str(m.get("content") or "") for m in messages[:-1])
            )
            cache_hit = min(prompt_tokens, max(layer1_tokens, int(prefix_tokens * 0.88)))
        elif prior_user_turns > 1:
            layer2_tokens = estimate_tokens(str(messages[1].get("content") or "")) if len(messages) > 1 else 0
            cache_hit = min(prompt_tokens, layer1_tokens + int(layer2_tokens * 0.75))
        else:
            cache_hit = min(prompt_tokens, layer1_tokens)

        comp_str = emitted_text or ""
        if tool_calls:
            comp_str += json.dumps(tool_calls, ensure_ascii=False)
        completion_tokens = max(8, estimate_tokens(comp_str))
        return _normalize_usage(
            {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "prompt_cache_hit_tokens": cache_hit,
                "prompt_cache_miss_tokens": max(0, prompt_tokens - cache_hit),
            }
        )

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
    ) -> AsyncIterator[StreamChunk]:
        # If called without tools (e.g. Phase-1 R1 planning call), stream a concise plan.
        if not tools:
            user_prompt = str(messages[-1].get("content") or "") if messages else ""
            thought = (
                "正在分析目标受众、核心叙事主线与视觉风格匹配度："
                "先梳理结论先行结构，再结合模板色板与原生图表/表格构建高可读性版面，"
                "最后通过自动化质检与渲染验证输出品质。"
            )
            async for c in self._stream_text("thinking", thought, step=18):
                yield c
            plan_text = (
                "1. 受众与目标：面向业务/技术决策者，采用结论先行（Action Title）结构。\n"
                "2. 内容骨架：封面定调 → 核心指标 → 痛点与方案对比 → 数据图表洞察 → 实施路线图 → 行动建议。\n"
                "3. 视觉策略：锁定单一高审美模板色板，确保留白充足、版式不连续重复，并执行全自动 QA 门禁。"
            )
            if "word" in user_prompt.lower() or "docx" in user_prompt.lower():
                plan_text = (
                    "1. 文档定位：结构化专业 Word 文档，包含元信息表、执行摘要高亮框、核心章节表格与来源追溯。\n"
                    "2. 排版策略：启用主题色阶、自动目录字段与页眉页脚，通过 LibreOffice 渲染核验。"
                )
            elif "excel" in user_prompt.lower() or "xlsx" in user_prompt.lower():
                plan_text = (
                    "1. 模型结构：多工作表联动（总览表 + KPI 达成表 + 来源与口径表）。\n"
                    "2. 公式策略：全部汇总、跨表引用与比率均使用原生 Excel 公式并配置原生图表与条件格式。"
                )
            async for c in self._stream_text("content", plan_text, step=20):
                yield c
            yield StreamChunk(
                type="done",
                finish_reason="stop",
                usage=self._estimate_demo_usage(messages, emitted_text=thought + plan_text),
            )
            return

        state = _extract_turn_state(messages)
        user_text = state["user_text"]
        called = state["called_tools"]
        tool_outputs = state["tool_outputs"]
        artifact_type = _detect_artifact_type(user_text, state["artifact_hint"], state["existing_artifact"])
        slide_patch_req = _detect_single_slide_patch(user_text, state["existing_artifact"])
        docx_patch_req = _detect_docx_patch(user_text, state["existing_artifact"])
        xlsx_patch_req = _detect_xlsx_patch(user_text, state["existing_artifact"])
        pinned_req = _pinned_patch_request(state["pinned_target"], user_text, state["existing_artifact"])
        if pinned_req is not None:
            # Contextual Target Pinning: UI-anchored target overrides free-text detection
            slide_patch_req = docx_patch_req = xlsx_patch_req = None
            if pinned_req[0] == "slide":
                slide_patch_req = pinned_req[1]
            elif pinned_req[0] == "section":
                docx_patch_req = pinned_req[1]
            else:
                xlsx_patch_req = pinned_req[1]
        any_surgical_patch = bool(slide_patch_req or docx_patch_req or xlsx_patch_req)
        is_cross_format = bool(state["existing_artifact"]) and artifact_type != state["existing_artifact"]
        is_retheme = _is_retheme_request(user_text, state["existing_artifact"]) and pinned_req is None

        available_templates: list[dict[str, Any]] = []
        for out in tool_outputs.get("list_templates", []):
            if isinstance(out.get("templates"), list):
                available_templates = out["templates"]

        template_id = _pick_template_id(artifact_type, user_text, state["template_hint"], available_templates)
        title = _derive_topic_title(user_text, state["first_topic_text"], artifact_type)

        # ---- Phase 1: Read memory, templates, uploaded files (and inspect existing artifact on cross-format conversion) ----
        if "read_memory_context" not in called and "list_templates" not in called and not any_surgical_patch:
            thought = (
                f"收到需求「{user_text[:40]}」。判定目标格式为 {artifact_type.upper()}。"
                + (
                    f"检测到跨格式转换（{state['existing_artifact'].upper()} → {artifact_type.upper()}），先检查当前文档结构清单，"
                    if is_cross_format
                    else "先"
                )
                + "读取用户的长期偏好记忆和可用模板目录"
                + (
                    f"，并通过本地 Hybrid BM25 RAG 检索已上传的 {len(state['uploaded_files'])} 份参考资料关键切片。"
                    if state["uploaded_files"]
                    else "。"
                )
            )
            async for c in self._stream_text("thinking", thought):
                yield c

            calls: list[dict[str, Any]] = []
            if is_cross_format:
                calls.append(
                    {
                        "id": f"call_{uuid.uuid4().hex[:10]}",
                        "type": "function",
                        "function": {
                            "name": "inspect_current_artifact",
                            "arguments": "{}",
                        },
                    }
                )
            calls.extend(
                [
                    {
                        "id": f"call_{uuid.uuid4().hex[:10]}",
                        "type": "function",
                        "function": {
                            "name": "read_memory_context",
                            "arguments": json.dumps({"artifact_type": artifact_type}, ensure_ascii=False),
                        },
                    },
                    {
                        "id": f"call_{uuid.uuid4().hex[:10]}",
                        "type": "function",
                        "function": {
                            "name": "list_templates",
                            "arguments": json.dumps({"artifact_type": artifact_type}, ensure_ascii=False),
                        },
                    },
                ]
            )
            if state["uploaded_files"] and "search_uploaded_docs" not in called:
                query_text = (user_text or title or "核心指标 方案").strip()[:80]
                calls.append(
                    {
                        "id": f"call_{uuid.uuid4().hex[:10]}",
                        "type": "function",
                        "function": {
                            "name": "search_uploaded_docs",
                            "arguments": json.dumps({"query": query_text, "top_k": 4}, ensure_ascii=False),
                        },
                    }
                )
                # For uploaded reference images, also read palette hints via read_uploaded_file
                for fname in state["uploaded_files"][:2]:
                    if fname.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")):
                        calls.append(
                            {
                                "id": f"call_{uuid.uuid4().hex[:10]}",
                                "type": "function",
                                "function": {
                                    "name": "read_uploaded_file",
                                    "arguments": json.dumps({"filename": fname}, ensure_ascii=False),
                                },
                            }
                        )
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 2S: Surgical single-slide PPTX patch ----
        if slide_patch_req and "patch_pptx_slide" not in called:
            snum = slide_patch_req["slide_number"]
            thought = f"识别到单页精准修订需求（第 {snum} 页），直接调用 `patch_pptx_slide` 执行外科手术式局部更新，其余页与 `theme.js` 保持零改动。"
            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "patch_pptx_slide",
                        "arguments": json.dumps(
                            {
                                "slide_number": snum,
                                "patch": slide_patch_req["patch"],
                            },
                            ensure_ascii=False,
                        ),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 2D: Surgical DOCX patch (add chart/diagram, update table/section) ----
        if docx_patch_req and "patch_docx_section" not in called:
            act = docx_patch_req.get("action", "append_block")
            thought = f"识别到 Word 文档增量修改需求（`{act}`），调用 `patch_docx_section` 局部更新 `document.json`，完整保留其余章节与主题配置。"
            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "patch_docx_section",
                        "arguments": json.dumps(docx_patch_req, ensure_ascii=False),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 2X: Surgical XLSX patch (add sheet/chart, upsert formulas) ----
        if xlsx_patch_req and "patch_xlsx_workbook" not in called:
            act = xlsx_patch_req.get("action", "upsert_formulas")
            thought = f"识别到 Excel 工作簿增量修改需求（`{act}`），调用 `patch_xlsx_workbook` 局部更新 `workbook.json`，保留已有工作表与联动公式不变。"
            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "patch_xlsx_workbook",
                        "arguments": json.dumps(xlsx_patch_req, ensure_ascii=False),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 2A: Pure retheme path ----
        if is_retheme and "retheme_current_artifact" not in called:
            thought = f"识别到样式切换需求，无需重写正文内容，直接为当前工作区切换至模板 `{template_id}` 并重新构建渲染。"
            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "retheme_current_artifact",
                        "arguments": json.dumps({"template_id": template_id}, ensure_ascii=False),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 2B: Write structured outline ----
        if not is_retheme and not any_surgical_patch and "write_outline" not in called:
            source_snippets = _extract_source_snippets(tool_outputs)
            tpl_name = next((t.get("name") for t in available_templates if t.get("id") == template_id), template_id)
            thought = (
                f"已选定模板「{tpl_name}」(`{template_id}`)。"
                f"现在规划「{title}」的结构化大纲并同步展示给用户。"
            )
            async for c in self._stream_text("thinking", thought):
                yield c

            if artifact_type == "pptx":
                spec = _build_demo_pptx_spec(title, template_id, user_text, source_snippets)
                items = [
                    {
                        "index": idx,
                        "title": s.get("title", f"第 {idx} 页"),
                        "summary": s.get("subtitle") or s.get("kicker") or "",
                        "layout": s.get("layout", "cards"),
                    }
                    for idx, s in enumerate(spec["slides"], 1)
                ]
            elif artifact_type == "docx":
                spec = _build_demo_docx_spec(title, template_id, user_text, source_snippets)
                headings = [b for b in spec["blocks"] if b.get("kind") == "heading"]
                items = [
                    {
                        "index": idx,
                        "title": h.get("text", f"章节 {idx}"),
                        "summary": "结构化正文 + 图表/示意图/表格支撑",
                        "layout": f"H{h.get('level', 1)}",
                    }
                    for idx, h in enumerate(headings, 1)
                ]
            else:
                spec = _build_demo_xlsx_spec(title, template_id, user_text, source_snippets)
                items = [
                    {
                        "index": idx,
                        "title": sh.get("name", f"Sheet {idx}"),
                        "summary": f"{len(sh.get('rows', []))} 行数据 · {len(sh.get('formulas', []))} 个原生公式 · {len(sh.get('charts', []))} 个图表",
                        "layout": "sheet",
                    }
                    for idx, sh in enumerate(spec["sheets"], 1)
                ]

            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "write_outline",
                        "arguments": json.dumps(
                            {
                                "title": title,
                                "artifact_type": artifact_type,
                                "template_id": template_id,
                                "items": items,
                            },
                            ensure_ascii=False,
                        ),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 3: Generate source project files ----
        gen_tools = {
            "generate_pptx_project",
            "generate_docx_project",
            "generate_xlsx_project",
            "retheme_current_artifact",
            "patch_pptx_slide",
            "patch_docx_section",
            "patch_xlsx_workbook",
        }
        if not any(t in called for t in gen_tools):
            source_snippets = _extract_source_snippets(tool_outputs)
            if artifact_type == "pptx":
                spec = _build_demo_pptx_spec(title, template_id, user_text, source_snippets)
                tool_name = "generate_pptx_project"
                thought = (
                    f"正在编排 {len(spec['slides'])} 页 PPTX 源码（`theme.js`、`build.js`、`anim.json`），"
                    "组合使用封面、指标卡、双栏对比、原生柱状图、流程图与收尾行动页，保证版式节奏富有变化。"
                )
            elif artifact_type == "docx":
                spec = _build_demo_docx_spec(title, template_id, user_text, source_snippets)
                tool_name = "generate_docx_project"
                thought = "正在生成带品牌主题色板、高分辨率数据图表、架构/流程示意图、执行摘要 Callout 与自动目录字段的 `document.json`。"
            else:
                spec = _build_demo_xlsx_spec(title, template_id, user_text, source_snippets)
                tool_name = "generate_xlsx_project"
                thought = "正在生成 3 表联动（经营总览 + 月度明细 + 预算假设）、跨表原生公式、条件格式与双看板图表的 `workbook.json` 模型。"

            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": tool_name,
                        "arguments": json.dumps(spec, ensure_ascii=False),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 4: Build, QA check, and LibreOffice render ----
        if "build_and_render_artifact" not in called:
            thought = "源码已落盘，立即执行编译、图表渲染/公式重算、QA 门禁与 LibreOffice 可视化渲染。"
            async for c in self._stream_text("thinking", thought):
                yield c
            calls = [
                {
                    "id": f"call_{uuid.uuid4().hex[:10]}",
                    "type": "function",
                    "function": {
                        "name": "build_and_render_artifact",
                        "arguments": json.dumps({"render": True}, ensure_ascii=False),
                    },
                }
            ]
            yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
            yield StreamChunk(
                type="done",
                finish_reason="tool_calls",
                usage=self._estimate_demo_usage(messages, emitted_text=thought, tool_calls=calls),
            )
            return

        # ---- Phase 5: Optional memory preference suggestion ----
        if "propose_memory_preference" not in called:
            suggestion = _detect_preference_suggestion(user_text, template_id)
            if suggestion:
                calls = [
                    {
                        "id": f"call_{uuid.uuid4().hex[:10]}",
                        "type": "function",
                        "function": {
                            "name": "propose_memory_preference",
                            "arguments": json.dumps(suggestion, ensure_ascii=False),
                        },
                    }
                ]
                yield StreamChunk(type="tool_calls", tool_calls=calls, finish_reason="tool_calls")
                yield StreamChunk(
                    type="done",
                    finish_reason="tool_calls",
                    usage=self._estimate_demo_usage(messages, emitted_text="", tool_calls=calls),
                )
                return

        # ---- Phase 6: Final concise delivery response ----
        build_results = tool_outputs.get("build_and_render_artifact") or []
        last_build = build_results[-1] if build_results else {}
        filename = last_build.get("filename") or f"artifact.{artifact_type}"
        page_count = last_build.get("page_count") or 0
        qa_status = last_build.get("qa_status") or "passed"
        ok = last_build.get("ok", True)

        if not ok:
            reply = (
                f"本次构建遇到异常：{last_build.get('error', '未知错误')}。\n\n"
                "你可以在右侧工作台的「源码」或「质检」面板查看详细日志，或告诉我调整方向后重试。"
            )
        else:
            unit = {"pptx": "页幻灯片", "docx": "页文档预览", "xlsx": "个工作表"}.get(artifact_type, "页")
            if slide_patch_req:
                action_verb = f"已完成第 {slide_patch_req['slide_number']} 页精准局部修订并重新编译渲染（其余页面与配色保持不变）"
            elif docx_patch_req:
                action_verb = f"已完成 Word 局部增量修改（`{docx_patch_req.get('action')}`）并重新编译渲染（其余章节与样式保持不变）"
            elif xlsx_patch_req:
                action_verb = f"已完成 Excel 局部增量修改（`{xlsx_patch_req.get('action')}`）并完成全表公式重算与渲染"
            elif is_retheme:
                action_verb = "已完成样式切换并重新编译渲染"
            else:
                action_verb = "已生成并完成自动化质检与渲染"

            if artifact_type == "docx":
                follow_up_tips = (
                    "- **「加一个柱状图」** / **「加一张架构图」** — 局部插入高清图表与示意图\n"
                    "- **「修改第2节…」** / **「更新表格」** — 精准修订单节内容零重写\n"
                    "- **「转成 PPT 汇报」** / **「生成配套 Excel 模型」** — 跨格式联动交付"
                )
            elif artifact_type == "xlsx":
                follow_up_tips = (
                    "- **「加一个敏感性分析 sheet」** — 增量新增跨表联动工作表\n"
                    "- **「加一张折线图」** / **「更新公式」** — 局部增图与公式修订\n"
                    "- **「基于数据做 Word 分析报告」** / **「转成 PPT 汇报」** — 跨格式联动交付"
                )
            else:
                follow_up_tips = (
                    "- **「换深色科技风」** 或 **「换成鼠尾草绿风格」** — 一键换肤保留全部内容\n"
                    "- **「修改第2页标题为…」** / **「精简第3页」** — 单页精准微调零重写\n"
                    "- **「导出配套 Word 报告」** / **「生成季度 KPI Excel」** — 跨格式联动交付"
                )

            reply = (
                f"### 交付完成：`{filename}`\n\n"
                f"你的 **{title}**（{artifact_type.upper()}）{action_verb}：\n\n"
                f"- **设计模板**：`{template_id}`（可在右侧工作台查看完整源码或一键保存为自定义模板）\n"
                f"- **产物规模**：共 **{page_count}** {unit}\n"
                f"- **质量门禁**：`{qa_status}`（含结构校验"
                + ("、原生 OOXML 动效覆盖与风格一致性检查" if artifact_type == "pptx" else "")
                + ("、高清内嵌图表/示意图渲染、自动目录字段与来源追溯" if artifact_type == "docx" else "")
                + ("、多表跨表公式重算零报错校验与原生图表验证" if artifact_type == "xlsx" else "")
                + "）\n\n"
                "你可以直接在上方卡片翻页预览或下载文件，也可以继续告诉我：\n"
                + follow_up_tips
            )

        async for c in self._stream_text("content", reply, step=22):
            yield c
        yield StreamChunk(
            type="done",
            finish_reason="stop",
            usage=self._estimate_demo_usage(messages, emitted_text=reply),
        )

    async def test_connection(self, model: str | None = None) -> dict[str, Any]:
        return {
            "ok": True,
            "provider": "demo",
            "model": self.default_model,
            "latency_ms": 1,
            "message": "本地演示模式已就绪（无需 API Key，支持完整工具调用与真实文档渲染；配置 DeepSeek API Key 可解锁自由创作能力）",
        }


def create_provider(model_config: dict[str, Any], api_key: str | None = None) -> BaseLLMProvider:
    """Instantiate the active LLM provider from `backend.config` runtime settings."""
    mode = str(model_config.get("provider") or model_config.get("mode") or "auto").lower()
    base_url = str(model_config.get("base_url") or "https://api.deepseek.com").strip()
    model = str(model_config.get("model") or "deepseek-chat").strip()
    reasoner_model = str(model_config.get("reasoner_model") or "deepseek-reasoner").strip()
    key = (api_key or "").strip()

    is_local_endpoint = any(host in base_url.lower() for host in ("localhost", "127.0.0.1", "0.0.0.0", "192.168."))

    if mode == "demo":
        return DemoRuleProvider()
    if mode == "auto" and not key and not is_local_endpoint:
        return DemoRuleProvider()
    if mode in ("deepseek", "openai_compat", "openai", "custom", "auto"):
        if not key and not is_local_endpoint:
            return DemoRuleProvider()
        return OpenAICompatibleProvider(
            api_key=key,
            base_url=base_url,
            default_model=model,
            reasoner_model=reasoner_model,
            provider_name="deepseek" if "deepseek" in base_url.lower() else "openai_compat",
        )
    return DemoRuleProvider()
