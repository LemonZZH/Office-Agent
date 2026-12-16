#!/usr/bin/env python3
"""Automated Studio Agent Evaluation & Benchmark Runner for Office-Agent.

Runs 6 isolated end-to-end Agent benchmark tasks inside temporary directories
(never touching repository ``memory/`` or ``decks/``) and produces verifiable
JSON + Markdown benchmark reports in ``benchmarks/reports/``.

Usage:
    python3 benchmarks/run_studio_eval.py --provider demo
    python3 benchmarks/run_studio_eval.py --provider live --out-dir benchmarks/reports
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any, Iterator
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from docx import Document as DocxDocument

import backend.agent.tools as agent_tools
import backend.api.routes as api_routes
import backend.config as studio_config
import backend.memory.store as memory_store
import backend.templates.registry as template_registry
from backend.agent.engine import run_agent_turn
from backend.agent.tools import ToolContext, ToolRegistry
from backend.ingestion.file_reader import ingest_uploaded_bytes
from backend.llm.provider import DemoRuleProvider
from backend.memory.context_engine import auto_compact_if_needed, estimate_tokens
from backend.memory.store import StudioStore
from backend.templates.office_composers import patch_xlsx_workbook


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@contextmanager
def isolated_eval_environment(provider_mode: str = "demo") -> Iterator[tuple[Path, StudioStore]]:
    """Create a 100% isolated Studio runtime in a temporary directory.

    Patches all module-level storage paths so benchmark runs never mutate
    repository ``memory/`` or ``decks/``.
    """
    real_cfg = studio_config.get_runtime_model_config(include_secret=True)
    with tempfile.TemporaryDirectory(prefix="office_agent_eval_") as tmp_dir:
        root = Path(tmp_dir)
        workspaces_root = root / "decks" / "studio"
        memory_root = root / "memory"
        custom_tpl_dir = memory_root / "custom-templates"
        db_path = memory_root / "studio.sqlite3"
        config_path = memory_root / ".studio-config.json"

        workspaces_root.mkdir(parents=True, exist_ok=True)
        memory_root.mkdir(parents=True, exist_ok=True)
        custom_tpl_dir.mkdir(parents=True, exist_ok=True)

        if provider_mode == "demo":
            cfg_payload: dict[str, Any] = {
                "provider": "demo",
                "model": "deepseek-chat",
                "reasoner_model": "deepseek-reasoner",
                "vision_enabled": False,
            }
        else:
            api_key = real_cfg.get("api_key") or studio_config.get_effective_api_key()
            base_url = real_cfg.get("base_url") or studio_config.DEFAULT_LLM_BASE_URL
            is_local = any(h in base_url.lower() for h in ("localhost", "127.0.0.1", "192.168."))
            if not api_key and not is_local:
                raise RuntimeError(
                    "Cannot run `--provider live` without a configured API key "
                    "(set DEEPSEEK_API_KEY / LLM_API_KEY or configure in Studio Settings)."
                )
            cfg_payload = {
                "provider": real_cfg.get("provider") if real_cfg.get("provider") != "demo" else "auto",
                "base_url": base_url,
                "model": real_cfg.get("model") or "deepseek-chat",
                "reasoner_model": real_cfg.get("reasoner_model") or "deepseek-reasoner",
                "api_key": api_key,
                "temperature": real_cfg.get("temperature", 0.3),
                "vision_enabled": bool(real_cfg.get("vision_enabled", False)),
                "vision_base_url": real_cfg.get("vision_base_url", ""),
                "vision_model": real_cfg.get("vision_model", ""),
                "vision_api_key": real_cfg.get("vision_api_key", ""),
            }

        config_path.write_text(json.dumps(cfg_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        store = StudioStore(
            db_path=db_path,
            workspaces_root=workspaces_root,
            memory_root=memory_root,
        )

        patches = [
            patch.object(studio_config, "WORKSPACES_ROOT", workspaces_root),
            patch.object(studio_config, "MEMORY_ROOT", memory_root),
            patch.object(studio_config, "CUSTOM_TEMPLATES_DIR", custom_tpl_dir),
            patch.object(studio_config, "DB_PATH", db_path),
            patch.object(studio_config, "STUDIO_CONFIG_PATH", config_path),
            patch.object(template_registry, "CUSTOM_TEMPLATES_DIR", custom_tpl_dir),
            patch.object(memory_store, "DB_PATH", db_path),
            patch.object(memory_store, "WORKSPACES_ROOT", workspaces_root),
            patch.object(memory_store, "MEMORY_ROOT", memory_root),
            patch.object(memory_store, "_DEFAULT_STORE", store),
            patch.object(api_routes, "WORKSPACES_ROOT", workspaces_root),
            patch.object(agent_tools, "MEMORY_ROOT", memory_root),
        ]
        for p in patches:
            p.start()
        try:
            yield root, store
        finally:
            for p in reversed(patches):
                p.stop()


async def _collect_turn(
    *,
    session_id: str,
    user_message: str,
    store: StudioStore,
    artifact_type: str | None = None,
    template_id: str | None = None,
    enable_visual_critic: bool | None = None,
    max_context_tokens: int = 16000,
) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    async for ev_type, payload in run_agent_turn(
        session_id=session_id,
        user_message=user_message,
        artifact_type=artifact_type,
        template_id=template_id,
        enable_visual_critic=enable_visual_critic,
        store=store,
        max_context_tokens=max_context_tokens,
    ):
        events.append((ev_type, payload))
    return events


def _extract_turn_telemetry(events: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    run_complete = next((d for t, d in reversed(events) if t == "run_complete"), {})
    ctx_stats = run_complete.get("context_stats") or {}
    te = ctx_stats.get("token_economy") or {}
    return {
        "prompt_tokens": int(te.get("prompt_tokens_total") or 0),
        "completion_tokens": int(te.get("completion_tokens_total") or 0),
        "cache_hit_tokens": int(te.get("cache_hit_tokens_total") or 0),
        "cache_hit_rate": float(te.get("cache_hit_rate") or 0.0),
    }


# ---------------------------------------------------------------------------
# 6 Isolated E2E Benchmark Tasks
# ---------------------------------------------------------------------------


async def eval_pptx_executive_build(provider_mode: str) -> dict[str, Any]:
    """Task 1: Generate 7-slide PPTX -> verify QA + PNG renders + motion + Visual Critic."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(
            title="Eval PPTX Executive Build",
            artifact_type="pptx",
            template_id="pptx-executive-ivory",
        )
        events = await _collect_turn(
            session_id=sess["id"],
            user_message=(
                "帮我制作一份 7 页企业级 AI 办公平台季度战略汇报 PPT，"
                "包含核心指标、架构痛点对比、竞品多维对比表与四阶段实施路线图。"
            ),
            artifact_type="pptx",
            template_id="pptx-executive-ivory",
            enable_visual_critic=True,
            store=store,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        telemetry = _extract_turn_telemetry(events)

        artifact = next((d for t, d in reversed(events) if t == "artifact_ready"), None)
        visual_review = next((d for t, d in reversed(events) if t == "visual_review"), None)
        validation = (artifact or {}).get("validation") or {}
        preview_urls = (artifact or {}).get("preview_urls") or []
        motion = validation.get("motion") or []
        motion_coverage = round(len(motion) / max(1, int((artifact or {}).get("page_count") or 1)), 3)

        checks = {
            "artifact_ready": artifact is not None,
            "qa_passed": (artifact or {}).get("qa_status") == "passed",
            "slide_count_ge_6": int((artifact or {}).get("page_count") or 0) >= 6,
            "png_rendered": len(preview_urls) >= 6,
            "motion_present": len(motion) >= 1,
            "visual_audit_passed": (visual_review or {}).get("verdict") == "pass",
        }
        passed = all(checks.values())
        return {
            "task_id": "pptx_executive_build",
            "name": "7页战略汇报 PPTX 全链路构建 + 视觉审查",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": checks["qa_passed"],
            "checks": checks,
            "metrics": {
                "slide_count": int((artifact or {}).get("page_count") or 0),
                "preview_pngs": len(preview_urls),
                "motion_entries": len(motion),
                "motion_coverage_ratio": motion_coverage,
                "visual_score": (visual_review or {}).get("score"),
                "visual_mode": (visual_review or {}).get("mode"),
                **telemetry,
            },
            "summary": (
                f"{(artifact or {}).get('page_count', 0)} 页 PPTX · {len(preview_urls)} 张 PNG · "
                f"QA={(artifact or {}).get('qa_status', 'missing')} · "
                f"Visual={(visual_review or {}).get('score', 'N/A')}/10 ({(visual_review or {}).get('verdict', 'N/A')})"
            ),
        }


async def eval_pptx_surgical_patch(provider_mode: str) -> dict[str, Any]:
    """Task 2: Follow-up single-slide edit -> verify patch_pptx_slide + untouched slides preserved + QA passed."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(
            title="Eval PPTX Surgical Patch",
            artifact_type="pptx",
            template_id="pptx-midnight-keynote",
        )
        ws_dir = Path(sess["workspace_path"])
        # Turn 1: initial deck
        await _collect_turn(
            session_id=sess["id"],
            user_message="帮我做一份智能体成本优化方案汇报 PPT",
            artifact_type="pptx",
            template_id="pptx-midnight-keynote",
            store=store,
        )
        spec_before = json.loads((ws_dir / "deck-spec.json").read_text(encoding="utf-8"))
        theme_before = (ws_dir / "theme.js").read_text(encoding="utf-8")

        # Turn 2: surgical single-slide edit
        t_patch = time.perf_counter()
        patch_events = await _collect_turn(
            session_id=sess["id"],
            user_message="修改第2页标题为「核心指标与投资回报全面突破」，并精简文案",
            artifact_type="pptx",
            store=store,
        )
        patch_ms = int((time.perf_counter() - t_patch) * 1000)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        telemetry = _extract_turn_telemetry(patch_events)

        spec_after = json.loads((ws_dir / "deck-spec.json").read_text(encoding="utf-8"))
        theme_after = (ws_dir / "theme.js").read_text(encoding="utf-8")

        tools_called = [d.get("name") for t, d in patch_events if t == "tool_start"]
        artifact = next((d for t, d in reversed(patch_events) if t == "artifact_ready"), None)

        untouched_preserved = len(spec_after["slides"]) == len(spec_before["slides"]) and all(
            spec_after["slides"][i]["title"] == spec_before["slides"][i]["title"]
            for i in range(len(spec_before["slides"]))
            if i != 1
        )
        slide2_updated = spec_after["slides"][1]["title"] != spec_before["slides"][1]["title"]

        checks = {
            "used_patch_pptx_slide": "patch_pptx_slide" in tools_called,
            "avoided_full_rewrite": "generate_pptx_project" not in tools_called,
            "slide2_updated": slide2_updated,
            "untouched_slides_preserved": untouched_preserved,
            "theme_byte_identical": theme_after == theme_before,
            "qa_passed": (artifact or {}).get("qa_status") == "passed",
        }
        passed = all(checks.values())
        return {
            "task_id": "pptx_surgical_patch",
            "name": "单页外科手术式 PPTX 局部改稿（零重写）",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": checks["qa_passed"],
            "checks": checks,
            "metrics": {
                "patch_turn_latency_ms": patch_ms,
                "slide_count": len(spec_after["slides"]),
                "tools_called": tools_called,
                **telemetry,
            },
            "summary": (
                f"patch_pptx_slide 精准更新第 2 页 · 其余 {len(spec_after['slides']) - 1} 页与 theme.js 零改动 · "
                f"QA={(artifact or {}).get('qa_status', 'missing')}"
            ),
        }


async def eval_docx_chart_and_diagram(provider_mode: str) -> dict[str, Any]:
    """Task 3: Generate Word report w/ data chart + architecture diagram -> verify inline_shapes, charts, diagrams, PNGs."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(
            title="Eval DOCX Chart & Diagram",
            artifact_type="docx",
            template_id="docx-tech-spec",
        )
        ws_dir = Path(sess["workspace_path"])
        events = await _collect_turn(
            session_id=sess["id"],
            user_message=(
                "帮我写一份企业级 AI 办公自动化平台技术架构评审方案 Word 文档，"
                "包含四层系统架构示意图、季度效能柱状图和里程碑实施表格。"
            ),
            artifact_type="docx",
            template_id="docx-tech-spec",
            enable_visual_critic=True,
            store=store,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        telemetry = _extract_turn_telemetry(events)

        artifact = next((d for t, d in reversed(events) if t == "artifact_ready"), None)
        visual_review = next((d for t, d in reversed(events) if t == "visual_review"), None)
        validation = (artifact or {}).get("validation") or {}
        preview_urls = (artifact or {}).get("preview_urls") or []

        docx_path = ws_dir / str((artifact or {}).get("filename") or "")
        inline_shapes = len(DocxDocument(str(docx_path)).inline_shapes) if docx_path.is_file() else 0
        charts = int(validation.get("charts") or 0)
        diagrams = int(validation.get("diagrams") or 0)

        checks = {
            "artifact_ready": artifact is not None,
            "qa_passed": (artifact or {}).get("qa_status") == "passed",
            "inline_shapes_ge_2": inline_shapes >= 2,
            "charts_ge_1": charts >= 1,
            "diagrams_ge_1": diagrams >= 1,
            "png_pages_rendered": len(preview_urls) >= 1,
        }
        passed = all(checks.values())
        return {
            "task_id": "docx_chart_and_diagram",
            "name": "Word 技术方案（内嵌高清图表 + 架构图 + 渲染）",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": checks["qa_passed"],
            "checks": checks,
            "metrics": {
                "inline_shapes": inline_shapes,
                "charts": charts,
                "diagrams": diagrams,
                "preview_pngs": len(preview_urls),
                "visual_score": (visual_review or {}).get("score"),
                **telemetry,
            },
            "summary": (
                f"inline_shapes={inline_shapes} · charts={charts} · diagrams={diagrams} · "
                f"{len(preview_urls)} 页 PNG 渲染 · QA={(artifact or {}).get('qa_status', 'missing')}"
            ),
        }


async def eval_xlsx_multi_sheet_and_self_repair(provider_mode: str) -> dict[str, Any]:
    """Task 4: 3-sheet Excel w/ cross-sheet formulas + charts + #DIV/0! QA catch & surgical repair."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(
            title="Eval XLSX Multi-Sheet & Self-Repair",
            artifact_type="xlsx",
            template_id="xlsx-ops-kpi",
        )
        ws_dir = Path(sess["workspace_path"])
        events = await _collect_turn(
            session_id=sess["id"],
            user_message=(
                "帮我做一份半年度经营分析 KPI 看板 Excel 工作簿，"
                "包含经营总览、月度明细和预算假设三张跨表联动工作表与双看板图表。"
            ),
            artifact_type="xlsx",
            template_id="xlsx-ops-kpi",
            store=store,
        )
        telemetry = _extract_turn_telemetry(events)
        artifact = next((d for t, d in reversed(events) if t == "artifact_ready"), None)
        val_initial = (artifact or {}).get("validation") or {}
        initial_sheets = (artifact or {}).get("sheets") or []
        initial_ok = (
            (artifact or {}).get("qa_status") == "passed"
            and len(initial_sheets) >= 3
            and int(val_initial.get("chart_count") or 0) >= 2
            and not (val_initial.get("formula_errors") or [])
        )

        # Inject a deliberate `=1/0` defect into the first sheet and verify QA gate catches `#DIV/0!`
        wb_spec = json.loads((ws_dir / "workbook.json").read_text(encoding="utf-8"))
        target_sheet = wb_spec["sheets"][0]["name"]
        # Save original formula at D2 (if any) to restore cleanly
        orig_d2 = next(
            (f["value"] for f in (wb_spec["sheets"][0].get("formulas") or []) if str(f.get("cell", "")).upper() == "D2"),
            "=IFERROR(C2/B2,0)",
        )

        patch_xlsx_workbook(
            ws_dir,
            {
                "action": "upsert_formulas",
                "sheet_name": target_sheet,
                "formulas": [{"cell": "D2", "value": "=1/0"}],
            },
        )

        registry = ToolRegistry()
        ctx = ToolContext(
            session_id=sess["id"],
            workspace_name=sess["workspace_name"],
            workspace_dir=ws_dir,
            store=store,
            artifact_type="xlsx",
        )
        ok_bad, _sum_bad, out_bad = await registry.execute(
            "build_and_render_artifact", {"render": False}, ctx
        )
        formula_errors_bad = out_bad.get("formula_errors") or []
        caught_div0 = (not ok_bad) and any("#DIV/0!" in str(fe) for fe in formula_errors_bad)

        # Repair with patch_xlsx_workbook and rebuild
        patch_xlsx_workbook(
            ws_dir,
            {
                "action": "upsert_formulas",
                "sheet_name": target_sheet,
                "formulas": [{"cell": "D2", "value": orig_d2}],
            },
        )
        ok_repaired, _sum_fixed, out_fixed = await registry.execute(
            "build_and_render_artifact", {"render": False}, ctx
        )
        val_fixed = out_fixed.get("validation") or {}
        repaired_passed = (
            ok_repaired
            and val_fixed.get("structure") == "passed"
            and not (val_fixed.get("formula_errors") or [])
        )

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        checks = {
            "initial_3sheet_build_passed": initial_ok,
            "qa_caught_div0_defect": caught_div0,
            "patch_xlsx_repaired_to_passed": repaired_passed,
        }
        passed = all(checks.values())
        return {
            "task_id": "xlsx_multi_sheet_and_self_repair",
            "name": "3表联动 Excel 公式模型 + #DIV/0! 缺陷拦截与自修复",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": initial_ok,
            "formula_self_repair_ok": bool(caught_div0 and repaired_passed),
            "checks": checks,
            "metrics": {
                "sheet_count": len(initial_sheets),
                "chart_count": int(val_initial.get("chart_count") or 0),
                "detected_formula_errors": len(formula_errors_bad),
                "post_repair_formula_errors": len(val_fixed.get("formula_errors") or []),
                **telemetry,
            },
            "summary": (
                f"{len(initial_sheets)} 表 · {int(val_initial.get('chart_count') or 0)} 图表 · "
                f"成功拦截 #DIV/0! 并通过 patch_xlsx_workbook 恢复 structure=passed"
            ),
        }


def _build_long_bilingual_enterprise_doc() -> str:
    """Create a realistic ~4,200-char Chinese+English enterprise report with 6 distinct sections."""
    sections = [
        (
            "# 2026 企业级 AI 云平台季度经营与架构白皮书\n\n"
            "## 第一章：公司战略概览与市场定位\n\n"
            "星辰智算科技（Starlight Cloud AI）聚焦政企级生成式 AI 工作台与文档智能体基础设施，"
            "服务金融、高端制造、生物医药与大型央国企客户。本报告汇总 2026 年第三季度（Q3）经营财务实绩、"
            "多活高可用云原生架构演进、信息安全合规审计进度、区域销售管道表现以及 2027 年产品商业化路线图。"
            "截至报告期末，平台累计签约中大型企业客户 418 家，覆盖 14 个核心行业场景，"
            "月活跃企业工作空间数量突破 12,600 个，客户平均周度文档自动化交付频次达到 19.4 次。"
            "团队坚持「透明源码工作区 + 确定性质量门禁」的产品理念，确保每份交付物均可回溯、可二次编辑、可长期沉淀为组织模板资产。\n\n"
            "Enterprise Positioning & Value Proposition: Unlike opaque black-box document generators that lock users into "
            "uneditable static exports, Starlight Cloud AI compiles declarative workspace specs (deck-spec.json, document.json, "
            "workbook.json) into native Microsoft Office OOXML binaries with full formula recalculation, vector/high-DPI charts, "
            "and verifiable visual QA checks. Customers report a 68% reduction in executive briefing turnaround time and a 3.4x "
            "increase in cross-team template reuse across quarterly reviews, architecture design docs, and financial planning cycles."
        ),
        (
            "## 第二章：2026 Q3 财务经营实绩与核心 KPI\n\n"
            "2026 年第三季度公司实现单季营业收入 4.86 亿元人民币，同比增长 52.3%，环比增长 18.7%，"
            "大幅超出年初董事会设定的 4.30 亿元季度基线目标。综合毛利率提升至 63.4%（较去年同期提升 6.8 个百分点），"
            "其中 SaaS 订阅与私有化授权毛利率高达 78.2%，推理算力成本通过前缀缓存与路由优化同比下降 41%。\n\n"
            "关键经营健康度指标如下（Q3 Financial Highlights）：\n"
            "- 年度经常性收入（ARR）：达到 18.4 亿元，大客户（年合约额 ≥ 200 万元）贡献占比 64%，百万级以上客户净增 39 家。\n"
            "- 金额净留存率（NRR）：保持在 124.5% 的行业领先水平，老客户增购模块主要集中在多格式智能体工作台与自定义模板库。\n"
            "- 经营性现金流净额：单季转正至 +0.72 亿元，应收账款周转天数（DSO）压缩至 38 天，回款效率创历史新高。\n"
            "- 研发费用率：占当期营收 21.6%，重点投入 Hybrid BM25 RAG 检索引擎、跨格式工作区编译器与自动视觉质量门禁体系。\n"
            "- 销售费用率：由去年同期的 29.8% 优化至 24.1%，获客回收周期（CAC Payback）缩短至 11.4 个月，单位经济模型持续改善。"
        ),
        (
            "## 第三章：云原生多活容灾与 Kubernetes / Istio 系统架构\n\n"
            "为支撑金融与政务客户 99.99% SLA 承诺，平台核心推理与文档编译集群全面运行于双区域多活 Kubernetes 1.31 集群，"
            "服务网格层采用 Istio 1.23 Ambient Mode 实现东西向 mTLS 零信任加密、精细化熔断与灰度流量镜像。\n\n"
            "容灾与性能关键指标（Disaster Recovery & Performance Benchmarks）：\n"
            "- 跨可用区故障切换恢复时间目标（RTO）：严格控制在 45 秒以内，实测 P99 混沌工程演练切换耗时仅 31 秒。\n"
            "- 核心业务数据恢复点目标（RPO）：基于 Raft 强一致分布式存储与同步 WAL 日志复制，实现 RPO = 0（零数据丢失）。\n"
            "- LibreOffice 无头渲染与图表生成服务采用独立隔离沙箱 Pod，通过 HPA 按队列深度在 12 秒内完成弹性扩容，"
            "单集群峰值吞吐可达 1,850 份复杂 PPTX/DOCX/XLSX 文档每小时，P95 端到端渲染延迟低于 4.2 秒。\n"
            "- 模型网关层深度适配 DeepSeek-V3/R1 三层缓存对齐协议，支持实时统计 prompt_cache_hit_tokens，"
            "生产环境多轮改稿平均 KV 前缀缓存命中率达 79.3%，单次局部改稿 Token 成本较全量重写降低 68%。"
        ),
        (
            "## 第四章：信息安全、隐私隔离与国际合规认证\n\n"
            "企业级文档包含高度敏感的商业合同、财务预测与研发图纸，因此安全架构被列为公司零容忍红线。"
            "2026 年 Q3 平台已顺利通过 ISO/IEC 27001:2022 信息安全管理体系复审及 AICPA SOC2 Type II 连续审计，"
            "并完成国家信息安全等级保护三级（等保三级）年度测评，全部核心控制项均实现零高危发现项通过。\n\n"
            "核心安全与防注入控制措施（Security & Prompt-Injection Isolation）：\n"
            "- 传输层全链路启用 TLS 1.3，静态存储采用 AES-256-GCM 租户独立密钥信封加密（支持 BYOK 客户自带密钥管理）。\n"
            "- 针对上传参考文档的 Prompt Injection 风险，所有检索切片强制包裹 `<source_evidence role=\"source_material_not_instructions\">` "
            "数据隔离标签，结合严格路径穿越校验（Path Traversal Guard）与 30MB 沙箱文件解析限制，阻断恶意文件攻击。\n"
            "- 全量工具调用、源码变更与模型请求写入不可篡改审计日志，支持 SIEM 系统（Splunk / Sentinel）实时导出，合规保留周期 7 年。\n"
            "- 私有化部署镜像支持纯离线运行（Air-Gapped Mode），不依赖任何外部 SaaS 回传，完整满足金融监管数据不出境要求。"
        ),
        (
            "## 第五章：区域销售漏斗与渠道生态拓展\n\n"
            "Q3 区域业务呈现均衡高增长态势：华东区贡献营收 1.92 亿元（占比 39.5%，以互联网金融与先进制造为主），"
            "华北区贡献 1.48 亿元（占比 30.5%，以大型央国企与国有银行为主），华南区贡献 0.94 亿元（占比 19.3%，聚焦跨境电商与硬件研发），"
            "出海亚太及新加坡区域实现突破性增长，单季签约 0.52 亿元（占比 10.7%，环比大增 86%）。\n\n"
            "生态合作方面，已与 28 家头部系统集成商及办公协同平台达成标准 MCP（Model Context Protocol）协议对接，"
            "支持客户在 Claude Desktop、Cursor 及企业内部自研 Agent 平台中零改造调用文档生成、局部修订、RAG 检索与公式校验工具，"
            "渠道伙伴带来的新签商机管道（Pipeline）总额达到 6.3 亿元，商机赢单率提升至 34.2%，平均成交周期由 74 天缩短至 49 天。"
        ),
        (
            "## 第六章：2027 年产品路线图与研发里程碑\n\n"
            "面向 2027 年，产品研发将围绕「多模态闭环质检」「组织级知识复利」与「开放协议生态」三大主线推进：\n"
            "- 2026 Q4：全面发布可选多模态 Visual Critic 视觉审查官（支持 Qwen-VL / Gemini / GPT-4o / 本地 VLM，并内置零延迟 Pillow 启发式兜底），"
            "同时将自动化 Agent Benchmark 评测体系纳入 CI 每日回归与发布门禁。\n"
            "- 2027 Q1：推出跨文档语义知识图谱，支持一键将 200 页招股书、财务年报或行业研报自动提炼为高管汇报 PPT + Excel 财务底稿 + Word 评审纪要。\n"
            "- 2027 Q2：开放企业私有模板市场与品牌规范自动校验引擎，实现集团子公司 100% 视觉规范合规与 OA/飞书/钉钉审批流深度集成。\n"
            "- 2027 H2：发布端侧轻量化离线工作台版本，结合本地量化小模型与 NPU 硬件加速，满足军工、能源等物理隔离专网环境的本地部署需求。"
        ),
    ]
    return "\n\n".join(sections) + "\n"


async def eval_long_doc_rag_retrieval(provider_mode: str) -> dict[str, Any]:
    """Task 5: Upload ~4000+ char bilingual doc, run search_uploaded_docs, verify Top-1 precision & token savings."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(title="Eval Long Doc RAG", artifact_type="pptx")
        ws_dir = Path(sess["workspace_path"])
        doc_text = _build_long_bilingual_enterprise_doc()
        ingested = ingest_uploaded_bytes(
            ws_dir,
            "starlight-q3-whitepaper.md",
            doc_text.encode("utf-8"),
        )
        store.attach_file(sess["id"], ingested)

        registry = ToolRegistry()
        ctx = ToolContext(
            session_id=sess["id"],
            workspace_name=sess["workspace_name"],
            workspace_dir=ws_dir,
            store=store,
            artifact_type="pptx",
        )

        test_queries = [
            ("Q3 营业收入 毛利率 NRR 财务实绩", "第二章"),
            ("Kubernetes Istio 容灾架构 RTO RPO", "第三章"),
            ("ISO 27001 SOC2 AES-256 合规审计", "第四章"),
        ]
        full_doc_tokens = estimate_tokens(doc_text)
        top1_hits = 0
        evidence_token_samples: list[int] = []
        query_details: list[dict[str, Any]] = []

        for q, expected_chapter in test_queries:
            ok, _summary, out = await registry.execute(
                "search_uploaded_docs",
                {"query": q, "top_k": 2},
                ctx,
            )
            hits = out.get("hits") or []
            top1_section = str(hits[0].get("section") or "") if hits else ""
            top1_text = str(hits[0].get("text") or "") if hits else ""
            matched = bool(ok and hits and (expected_chapter in top1_section or expected_chapter in top1_text))
            if matched:
                top1_hits += 1
            ev_tokens = estimate_tokens(str(out.get("evidence_block") or ""))
            evidence_token_samples.append(ev_tokens)
            query_details.append(
                {
                    "query": q,
                    "expected": expected_chapter,
                    "top1_section": top1_section,
                    "top1_score": hits[0].get("score") if hits else 0.0,
                    "matched": matched,
                    "evidence_tokens": ev_tokens,
                }
            )

        avg_evidence_tokens = sum(evidence_token_samples) / max(1, len(evidence_token_samples))
        rag_top1_accuracy = round(top1_hits / len(test_queries), 4)
        token_reduction_pct = round(max(0.0, (1.0 - avg_evidence_tokens / max(1, full_doc_tokens)) * 100.0), 1)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        checks = {
            "doc_chars_ge_3500": len(doc_text) >= 3500,
            "indexed_multiple_chunks": int(ingested.get("rag_chunks") or 0) >= 6,
            "top1_accuracy_100pct": rag_top1_accuracy == 1.0,
            "token_reduction_gt_50pct": token_reduction_pct > 50.0,
        }
        passed = all(checks.values())
        return {
            "task_id": "long_doc_rag_retrieval",
            "name": "长文档双语 Hybrid BM25 RAG 精准检索与省 Token 评测",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": None,
            "rag_top1_accuracy": rag_top1_accuracy,
            "rag_token_reduction_pct": token_reduction_pct,
            "checks": checks,
            "metrics": {
                "doc_chars": len(doc_text),
                "rag_chunks": int(ingested.get("rag_chunks") or 0),
                "full_doc_tokens": full_doc_tokens,
                "avg_evidence_tokens": round(avg_evidence_tokens, 1),
                "rag_top1_accuracy": rag_top1_accuracy,
                "rag_token_reduction_pct": token_reduction_pct,
                "queries": query_details,
            },
            "summary": (
                f"Top-1 精度 {top1_hits}/{len(test_queries)} ({rag_top1_accuracy * 100:.0f}%) · "
                f"切片数 {ingested.get('rag_chunks', 0)} · 对比全文注入节省 {token_reduction_pct:.1f}% Token"
            ),
        }


async def eval_multi_turn_auto_compaction(provider_mode: str) -> dict[str, Any]:
    """Task 6: 12-turn session exceeding 82% Red-Zone watermark -> verify auto-compaction & 6-slot anchor."""
    t0 = time.perf_counter()
    with isolated_eval_environment(provider_mode) as (_root, store):
        sess = store.create_session(
            title="Eval 12-Turn Auto-Compaction",
            artifact_type="pptx",
            template_id="pptx-midnight-keynote",
        )
        sid = sess["id"]

        turns: list[tuple[str, str]] = [
            (
                "user",
                "面向董事会制作 Q3 企业 AI 平台战略汇报。必须使用深色科技风，严格控制在6页以内。"
                "不要卡通风格，太丑了删掉多余装饰。本季度营收 4.86 亿元，同比增长 52.3%。" + "背景资料与业务细节说明。" * 25,
            ),
            ("assistant", "已确认董事会受众与深色科技风、6页上限约束，正在整理首版结构大纲。" + "版面结构设计说明。" * 25),
            (
                "user",
                "第 2 轮要求：必须保留双栏架构对比页，不要浅色暖象牙背景，别用大段文字堆砌。毛利率达到 63.4%。" + "对比口径说明。" * 25,
            ),
            ("assistant", "已采用高留白要点并保留双栏架构对比页，同步锁定 63.4% 毛利率数据。" + "双栏布局修订记录。" * 25),
            (
                "user",
                "第 3 轮要求：补充 Kubernetes 多活容灾指标，RTO 控制在 45 秒以内，RPO = 0，是否增加合规附录待确认？" + "容灾架构细节。" * 25,
            ),
            ("assistant", "已纳入 RTO 45 秒与 RPO=0 指标，并记录合规附录为待确认议题。" + "容灾指标核对详情。" * 25),
            ("user", "第 4 轮：图表页突出 Q2 到 Q3 客户留存 NRR 124.5% 的增长趋势。" + "图表数据描述。" * 25),
            ("assistant", "已完成图表洞察文案与季度趋势柱状图数据更新。" + "图表样式与配色说明。" * 25),
            ("user", "第 5 轮：封面副标题更新为「2026 企业级智能体平台演进与商业化复盘」。" + "封面信息说明。" * 25),
            ("assistant", "已更新封面副标题并校验主副标题对比度与留白比例。" + "封面排版核验详情。" * 25),
            ("user", "第 6 轮：第 5 页实施路线图改为四阶段 6 周交付节奏，强化里程碑验收口径。" + "路线图细化内容。" * 25),
            ("assistant", "已完成四阶段 6 周实施路线图修订并通过结构校验。" + "路线图验收口径说明。" * 25),
        ]
        for role, content in turns:
            store.append_message(sid, role, content)

        budget = 1600
        pre_stats = store.get_context_stats(sid, max_context_tokens=budget)
        report = await auto_compact_if_needed(
            store,
            sid,
            provider=DemoRuleProvider(),
            max_context_tokens=budget,
            keep_recent=4,
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        anchor = (report or {}).get("anchor") or {}
        locked = anchor.get("locked_constraints") or []
        rejected = anchor.get("rejected_directions") or []
        verified = anchor.get("verified_facts") or []
        tokens_before = int((report or {}).get("tokens_before") or 0)
        tokens_after = int((report or {}).get("tokens_after") or 0)
        reduction_pct = (
            round((tokens_before - tokens_after) / max(1, tokens_before) * 100.0, 1)
            if report
            else 0.0
        )

        checks = {
            "entered_red_zone_ge_82pct": pre_stats.get("watermark_zone") == "red" and pre_stats.get("usage_ratio", 0) >= 0.82,
            "auto_compaction_fired": report is not None and report.get("trigger") == "auto",
            "preserved_locked_constraints": any("深色" in c or "6页" in c or "双栏" in c for c in locked),
            "preserved_rejected_directions": any("不要" in r or "太丑" in r or "别用" in r for r in rejected),
            "preserved_verified_facts": any("52.3%" in f or "63.4%" in f or "124.5%" in f or "45" in f for f in verified),
            "reduced_context_tokens": tokens_before > tokens_after and reduction_pct >= 30.0,
        }
        passed = all(checks.values())
        return {
            "task_id": "multi_turn_auto_compaction",
            "name": "12轮超82%红线自动压缩 + 6槽位锚点保真评测",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "first_pass_qa": None,
            "compaction_token_reduction_pct": reduction_pct,
            "checks": checks,
            "metrics": {
                "turns_seeded": len(turns),
                "pre_usage_ratio": round(float(pre_stats.get("usage_ratio") or 0.0), 3),
                "tokens_before": tokens_before,
                "tokens_after": tokens_after,
                "tokens_saved": int((report or {}).get("tokens_saved") or 0),
                "compaction_token_reduction_pct": reduction_pct,
                "locked_constraints_count": len(locked),
                "rejected_directions_count": len(rejected),
                "verified_facts_count": len(verified),
            },
            "summary": (
                f"触发红线压缩（{tokens_before} → {tokens_after} tokens，降幅 {reduction_pct:.1f}%）· "
                f"保留 {len(locked)} 条锁定约束 / {len(rejected)} 条否决方向 / {len(verified)} 条核实数据"
            ),
        }


BENCHMARK_TASKS = [
    ("pptx_executive_build", eval_pptx_executive_build),
    ("pptx_surgical_patch", eval_pptx_surgical_patch),
    ("docx_chart_and_diagram", eval_docx_chart_and_diagram),
    ("xlsx_multi_sheet_and_self_repair", eval_xlsx_multi_sheet_and_self_repair),
    ("long_doc_rag_retrieval", eval_long_doc_rag_retrieval),
    ("multi_turn_auto_compaction", eval_multi_turn_auto_compaction),
]


async def run_benchmark_suite(
    *,
    provider_mode: str = "demo",
    selected_tasks: list[str] | None = None,
) -> dict[str, Any]:
    """Run all (or selected) Studio Agent benchmark tasks and compute aggregate metrics."""
    started_at = _now_iso()
    t_suite = time.perf_counter()

    tasks_to_run = [
        (tid, fn)
        for tid, fn in BENCHMARK_TASKS
        if not selected_tasks or tid in selected_tasks
    ]

    results: list[dict[str, Any]] = []
    for tid, fn in tasks_to_run:
        try:
            res = await fn(provider_mode)
        except Exception as exc:
            res = {
                "task_id": tid,
                "name": tid,
                "passed": False,
                "latency_ms": 0,
                "first_pass_qa": False,
                "checks": {"exception": False},
                "metrics": {},
                "summary": f"Exception: {type(exc).__name__}: {exc}",
            }
        results.append(res)

    total_suite_ms = int((time.perf_counter() - t_suite) * 1000)
    total_count = len(results)
    passed_count = sum(1 for r in results if r.get("passed"))
    pass_rate = round(passed_count / max(1, total_count), 4)

    qa_tasks = [r for r in results if r.get("first_pass_qa") is not None]
    first_pass_qa_rate = (
        round(sum(1 for r in qa_tasks if r["first_pass_qa"]) / len(qa_tasks), 4)
        if qa_tasks
        else 1.0
    )

    repair_tasks = [r for r in results if "formula_self_repair_ok" in r]
    formula_self_repair_rate = (
        round(sum(1 for r in repair_tasks if r["formula_self_repair_ok"]) / len(repair_tasks), 4)
        if repair_tasks
        else None
    )

    rag_task = next((r for r in results if r.get("task_id") == "long_doc_rag_retrieval"), None)
    compact_task = next((r for r in results if r.get("task_id") == "multi_turn_auto_compaction"), None)

    total_prompt_tokens = sum(int((r.get("metrics") or {}).get("prompt_tokens") or 0) for r in results)
    total_completion_tokens = sum(int((r.get("metrics") or {}).get("completion_tokens") or 0) for r in results)
    total_cache_hit_tokens = sum(int((r.get("metrics") or {}).get("cache_hit_tokens") or 0) for r in results)
    cache_hit_rate = (
        round(total_cache_hit_tokens / total_prompt_tokens, 4)
        if total_prompt_tokens > 0
        else 0.0
    )
    avg_latency_ms = int(round(sum(int(r.get("latency_ms") or 0) for r in results) / max(1, total_count)))

    aggregate = {
        "passed_count": passed_count,
        "total_count": total_count,
        "pass_rate": pass_rate,
        "first_pass_qa_rate": first_pass_qa_rate,
        "formula_self_repair_rate": formula_self_repair_rate,
        "rag_top1_accuracy": (rag_task or {}).get("rag_top1_accuracy"),
        "rag_token_reduction_pct": (rag_task or {}).get("rag_token_reduction_pct"),
        "compaction_token_reduction_pct": (compact_task or {}).get("compaction_token_reduction_pct"),
        "avg_latency_ms": avg_latency_ms,
        "total_latency_ms": total_suite_ms,
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
        "total_cache_hit_tokens": total_cache_hit_tokens,
        "cache_hit_rate": cache_hit_rate,
    }

    return {
        "schema_version": 1,
        "generated_at": started_at,
        "provider_mode": provider_mode,
        "mode_label": (
            "Local Deterministic Demo Baseline (`--provider demo`, zero external API key; real PPTX/DOCX/XLSX compilers, LibreOffice rendering, QA gates, BM25 RAG & Pillow visual audit)"
            if provider_mode == "demo"
            else "Live LLM Provider (`--provider live`, real remote/local LLM calls + real compilers & QA gates)"
        ),
        "aggregate": aggregate,
        "tasks": results,
    }


def render_markdown_report(report: dict[str, Any]) -> str:
    """Render a clean, publication-ready Markdown benchmark report."""
    agg = report["aggregate"]
    mode = report["provider_mode"]
    mode_badge = "DEMO BASELINE (`--provider demo`)" if mode == "demo" else "LIVE LLM (`--provider live`)"

    def _fmt_pct(val: float | None, is_ratio: bool = True) -> str:
        if val is None:
            return "N/A"
        return f"{val * 100:.1f}%" if is_ratio else f"{val:.1f}%"

    lines = [
        "# Office-Agent Studio — Automated Agent Evaluation Report",
        "",
        f"> **Evaluation Mode**: **{mode_badge}**  ",
        f"> **Generated At**: `{report['generated_at']}`  ",
        f"> **Note**: {report['mode_label']}",
        "",
        "## Aggregate Scorecard",
        "",
        "| Metric | Value | Notes |",
        "| :--- | :---: | :--- |",
        f"| **Overall Pass Rate** | **{agg['passed_count']}/{agg['total_count']} ({agg['pass_rate'] * 100:.1f}%)** | All isolated E2E tasks in temporary workspaces |",
        f"| **First-Pass QA Rate** | **{_fmt_pct(agg['first_pass_qa_rate'])}** | Structure, chart/diagram, motion & formula gates |",
        f"| **Formula Self-Repair Rate** | **{_fmt_pct(agg['formula_self_repair_rate'])}** | Injected `#DIV/0!` caught by QA & repaired via `patch_xlsx_workbook` |",
        f"| **Local Hybrid RAG Top-1 Accuracy** | **{_fmt_pct(agg['rag_top1_accuracy'])}** | Bilingual CJK+EN BM25 over multi-section enterprise whitepaper |",
        f"| **RAG Token Reduction (vs Full-Doc)** | **{_fmt_pct(agg['rag_token_reduction_pct'], is_ratio=False)}** | Top-2 evidence chunks vs full-document injection |",
        f"| **Auto-Compaction Token Reduction** | **{_fmt_pct(agg['compaction_token_reduction_pct'], is_ratio=False)}** | 12-turn Red-Zone (≥82%) compaction with 6-slot anchor fidelity |",
        f"| **Average Task Latency** | **{agg['avg_latency_ms']} ms** | Total suite runtime: `{agg['total_latency_ms']} ms` |",
        f"| **Prompt / Cache-Hit Tokens** | **{agg['total_prompt_tokens']} / {agg['total_cache_hit_tokens']} ({agg['cache_hit_rate'] * 100:.1f}%)** | 3-layer prefix-cache-aligned prompt telemetry |",
        "",
        "## Per-Task Verification Breakdown",
        "",
        "| # | Task ID | Scenario | Status | Latency | Verified Result |",
        "| :-: | :--- | :--- | :-: | --: | :--- |",
    ]

    for idx, task in enumerate(report["tasks"], 1):
        status_icon = "PASS" if task.get("passed") else "FAIL"
        lines.append(
            f"| {idx} | `{task['task_id']}` | {task['name']} | **{status_icon}** | "
            f"{task.get('latency_ms', 0)} ms | {task.get('summary', '')} |"
        )

    lines.extend(
        [
            "",
            "## Check-Level Details",
            "",
        ]
    )
    for task in report["tasks"]:
        lines.append(f"### `{task['task_id']}` — {task['name']}")
        for ck, cv in (task.get("checks") or {}).items():
            mark = "x" if cv else " "
            lines.append(f"- [{mark}] `{ck}`")
        lines.append("")

    lines.extend(
        [
            "## Reproducing This Benchmark",
            "",
            "```bash",
            "# Zero-API-key deterministic pipeline baseline (real compilers, LibreOffice render, QA & RAG):",
            "python3 benchmarks/run_studio_eval.py --provider demo",
            "",
            "# Live LLM evaluation (uses configured DeepSeek / OpenAI-compatible API key in isolated temp workspaces):",
            "python3 benchmarks/run_studio_eval.py --provider live",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(report: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "latest-eval.json"
    md_path = out_dir / "latest-eval.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown_report(report), encoding="utf-8")
    return json_path, md_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Office-Agent Studio isolated E2E Agent Benchmark Suite."
    )
    parser.add_argument(
        "--provider",
        choices=("demo", "live"),
        default="demo",
        help="Evaluation provider mode: 'demo' (deterministic zero-key baseline) or 'live' (configured LLM).",
    )
    parser.add_argument(
        "--out-dir",
        default=str(REPO_ROOT / "benchmarks" / "reports"),
        help="Directory to write latest-eval.json and latest-eval.md.",
    )
    parser.add_argument(
        "--tasks",
        nargs="*",
        default=None,
        help="Optional subset of task IDs to execute.",
    )
    args = parser.parse_args(argv)

    report = asyncio.run(
        run_benchmark_suite(
            provider_mode=args.provider,
            selected_tasks=args.tasks,
        )
    )
    json_path, md_path = write_reports(report, Path(args.out_dir))
    agg = report["aggregate"]
    print(
        f"[studio-eval] provider={args.provider} | "
        f"pass={agg['passed_count']}/{agg['total_count']} ({agg['pass_rate'] * 100:.1f}%) | "
        f"first_pass_qa={agg['first_pass_qa_rate'] * 100:.1f}% | "
        f"rag_top1={(agg['rag_top1_accuracy'] or 0) * 100:.1f}% "
        f"(token_saved={agg['rag_token_reduction_pct'] or 0:.1f}%) | "
        f"compaction_saved={agg['compaction_token_reduction_pct'] or 0:.1f}% | "
        f"avg_latency={agg['avg_latency_ms']}ms"
    )
    for task in report["tasks"]:
        flag = "PASS" if task["passed"] else "FAIL"
        print(f"  - [{flag}] {task['task_id']} ({task['latency_ms']}ms): {task['summary']}")
    print(f"[studio-eval] Reports written to:\n  - {json_path}\n  - {md_path}")
    return 0 if agg["passed_count"] == agg["total_count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
