"""Curated built-in template catalog + user custom template persistence.

Every template exposes a unified metadata shape so the frontend Template Gallery,
the LLM system prompt, and the artifact builders (PPTX/DOCX/XLSX) speak the
same language:

- ``id``: stable slug (e.g. ``pptx-executive-ivory`` or ``custom-xxxx``)
- ``artifact_type``: ``"pptx" | "docx" | "xlsx"``
- ``name`` / ``subtitle`` / ``description``
- ``scenario``: business scenario tag
- ``tags``: searchable labels
- ``builtin``: ``True`` for curated templates, ``False`` for user-saved templates
- ``palette``: unified swatch dict (``bg, surface, primary, accent, text, muted, line, ...``)
- ``theme``: format-specific styling tokens consumed by ``build_docx.py`` / ``build_xlsx.py``
- ``layout_highlights`` / ``blueprint``: structural guidance for both LLM & UI preview
"""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import CUSTOM_TEMPLATES_DIR


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_hex(color: str | None, *, with_hash: bool = True, fallback: str = "#1E3A5F") -> str:
    """Normalize a 6-character RGB hex color with or without leading ``#``."""
    raw = (color or "").strip().lstrip("#").upper()
    if len(raw) == 3 and all(ch in "0123456789ABCDEF" for ch in raw):
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or not all(ch in "0123456789ABCDEF" for ch in raw):
        raw = fallback.lstrip("#").upper()
    return f"#{raw}" if with_hash else raw


def _is_dark_hex(hex_color: str) -> bool:
    clean = normalize_hex(hex_color, with_hash=False)
    r, g, b = int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 130


def _slugify(name: str, prefix: str = "custom") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (name or "").lower()).strip("-")
    suffix = uuid.uuid4().hex[:6]
    if cleaned:
        return f"{prefix}-{cleaned[:28]}-{suffix}"
    return f"{prefix}-{suffix}"


# ---------------------------------------------------------------------------
# 14 Curated High-Aesthetic Built-in Templates (6 PPTX + 4 DOCX + 4 XLSX)
# ---------------------------------------------------------------------------

BUILTIN_TEMPLATES: list[dict[str, Any]] = [
    # ======================= PPTX (6 templates) =======================
    {
        "id": "pptx-executive-ivory",
        "artifact_type": "pptx",
        "name": "暖象牙商务汇报",
        "subtitle": "Editorial Light · 高管决策与战略汇报",
        "description": "克制的暖象牙纸感底色搭配深海藏青与赤陶强调色，大面积留白与清晰排版层级，适合高管汇报、季度复盘与商业提案。",
        "scenario": "report",
        "builtin": True,
        "is_dark": False,
        "tags": ["高管汇报", "浅色纸感", "战略", "商业提案"],
        "layout_highlights": ["封面决策主张", "KPI 指标卡", "双栏对比", "原生图表洞察", "结论与行动项"],
        "palette": {
            "bg": "#FBF9F5",
            "surface": "#F3EFE7",
            "primary": "#1E3A5F",
            "accent": "#C86D3B",
            "text": "#1C2430",
            "muted": "#5E6B7A",
            "line": "#DFD9CE",
            "series": ["#1E3A5F", "#4B6F99", "#C86D3B", "#8DA7C4"],
            "background_style": "architectural",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Architectural hairline contour with warm editorial margins",
        },
    },
    {
        "id": "pptx-midnight-keynote",
        "artifact_type": "pptx",
        "name": "深邃科技发布会",
        "subtitle": "Dark Keynote · 产品发布与技术大会",
        "description": "深邃午夜蓝画布配合清冽天蓝主色与琥珀焦点，轨道光弧勾勒科技质感，适合新产品发布、AI 能力演示与大会主题演讲。",
        "scenario": "software",
        "builtin": True,
        "is_dark": True,
        "tags": ["深色科技", "产品发布", "AI演示", "Keynote"],
        "layout_highlights": ["高张力深色封面", "大字号核心指标", "能力矩阵卡片", "阶段演进路径", "高亮金句页"],
        "palette": {
            "bg": "#0F172A",
            "surface": "#1E293B",
            "primary": "#38BDF8",
            "accent": "#F59E0B",
            "text": "#F8FAFC",
            "muted": "#94A3B8",
            "line": "#334155",
            "series": ["#38BDF8", "#818CF8", "#F59E0B", "#2DD4BF"],
            "background_style": "orbital",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Orbital light arcs on deep midnight slate canvas",
        },
    },
    {
        "id": "pptx-sage-solution",
        "artifact_type": "pptx",
        "name": "鼠尾草绿客户方案",
        "subtitle": "Enterprise Governance · 售前咨询与客户落地",
        "description": "温润米白纯色画布与鼠尾草绿、暖赭石点缀，沉稳可信赖、信息密度均衡，适合售前方案、政企治理与项目实施规划。",
        "scenario": "governance",
        "builtin": True,
        "is_dark": False,
        "tags": ["客户方案", "售前", "政企治理", "清爽纯底"],
        "layout_highlights": ["痛点与方案双栏", "实施路线图", "原生表格对照", "风险与保障卡片", "试点验收计划"],
        "palette": {
            "bg": "#F7F6F1",
            "surface": "#ECECE4",
            "primary": "#3F6A5C",
            "accent": "#965D3C",
            "text": "#23302B",
            "muted": "#5E6D66",
            "line": "#D7DBD3",
            "series": ["#3F6A5C", "#6B9285", "#965D3C", "#A4BCB3"],
            "background_style": "solid",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Clean solid editorial canvas with quiet sage accents",
        },
    },
    {
        "id": "pptx-obsidian-pitch",
        "artifact_type": "pptx",
        "name": "黑曜石路演融资",
        "subtitle": "High-Contrast Pitch · 投融资路演与商业计划书",
        "description": "黑曜石深灰底色点亮流金主色与青碧副色，兼具高级感与财务数据穿透力，适合融资 BP、年度战略发布与高端峰会。",
        "scenario": "report",
        "builtin": True,
        "is_dark": True,
        "tags": ["融资路演", "BP", "暗黑鎏金", "高对比"],
        "layout_highlights": ["强冲击金句开篇", "商业模式四宫格", "增长曲线图表", "竞品优势表格", "融资里程碑"],
        "palette": {
            "bg": "#121418",
            "surface": "#1C2026",
            "primary": "#E2B76A",
            "accent": "#5EEAD4",
            "text": "#F5F5F4",
            "muted": "#A1A1AA",
            "line": "#2D323B",
            "series": ["#E2B76A", "#5EEAD4", "#94A3B8", "#C084FC"],
            "background_style": "orbital",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Precision obsidian frame with muted champagne gold rim",
        },
    },
    {
        "id": "pptx-nordic-tech",
        "artifact_type": "pptx",
        "name": "北欧雾蓝技术架构",
        "subtitle": "Technical Architecture · 系统架构与工程评审",
        "description": "清透雾蓝浅底搭配工程钢蓝与珊瑚橙高亮，逻辑严谨、阅读零疲劳，适合系统架构评审、研发复盘与数据平台方案。",
        "scenario": "technical",
        "builtin": True,
        "is_dark": False,
        "tags": ["技术架构", "工程评审", "雾蓝浅色", "数据平台"],
        "layout_highlights": ["架构分层卡片", "链路流程步骤", "性能指标看板", "技术选型对照表", "演进路线"],
        "palette": {
            "bg": "#F4F8FC",
            "surface": "#E6EFF7",
            "primary": "#2B5B84",
            "accent": "#D97757",
            "text": "#1E2D3B",
            "muted": "#5A6D7E",
            "line": "#CFDCE8",
            "series": ["#2B5B84", "#5582A8", "#D97757", "#8EB1CC"],
            "background_style": "architectural",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Nordic blueprint lines with structured engineering grid",
        },
    },
    {
        "id": "pptx-editorial-rose",
        "artifact_type": "pptx",
        "name": "杂志暖杏品牌提案",
        "subtitle": "Brand & Creative · 品牌营销与内容增长",
        "description": "柔和暖杏色丝绸折面底纹搭配焦糖棕与松石绿撞色，富有杂志画报呼吸感，适合品牌策划、营销增长与消费者体验报告。",
        "scenario": "service",
        "builtin": True,
        "is_dark": False,
        "tags": ["品牌提案", "营销增长", "杂志美学", "温暖柔和"],
        "layout_highlights": ["画报式观点封面", "用户旅程步骤", "内容策略卡片", "转化数据洞察", "品牌金句收束"],
        "palette": {
            "bg": "#FCF7F0",
            "surface": "#F4EADF",
            "primary": "#8A5438",
            "accent": "#2F6F68",
            "text": "#2D241E",
            "muted": "#756459",
            "line": "#E5D8C9",
            "series": ["#8A5438", "#2F6F68", "#C88A65", "#6BA39C"],
            "background_style": "silk",
            "font": "Noto Sans CJK SC",
            "font_display": "Noto Sans CJK SC",
            "motif": "Warm editorial silk folds with terracotta and teal contrast",
        },
    },

    # ======================= DOCX (4 templates) =======================
    {
        "id": "docx-executive-proposal",
        "artifact_type": "docx",
        "name": "高管级商业方案",
        "subtitle": "Executive Proposal · 商务提案与立项方案",
        "description": "深海蓝标题体系配暖琥珀重点提示框，内置自动目录、核心 KPI 摘要栏、高清配色数据图表（柱状/折线/环形图）、业务流程/架构示意图与斑马纹对比表，开箱即用可交付客户。",
        "scenario": "governance",
        "builtin": True,
        "is_dark": False,
        "tags": ["商业方案", "立项书", "客户提案", "图表与流程图", "可交付Word"],
        "layout_highlights": ["自动更新目录", "核心摘要 KPI 栏", "高清配色数据图表", "业务流程/架构示意图", "重点 Callout 提示框", "配色斑马纹表格"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F4F7FA",
            "primary": "#1E3A5F",
            "accent": "#B45309",
            "text": "#1F2937",
            "muted": "#6B7280",
            "line": "#D8E1EB",
        },
        "theme": {
            "primary": "1E3A5F",
            "accent": "B45309",
            "text": "1F2937",
            "muted": "6B7280",
            "table_header_bg": "1E3A5F",
            "table_header_text": "FFFFFF",
            "table_stripe_bg": "F4F7FA",
            "callout_bg": "FEF7EC",
            "callout_border": "B45309",
            "font": "Noto Sans CJK SC",
        },
        "blueprint": [
            {"section": "执行摘要", "purpose": "1 页内交代决策结论、投入产出与关键假设"},
            {"section": "业务现状与痛点诊断", "purpose": "基于客户材料量化当前瓶颈"},
            {"section": "总体方案与核心能力", "purpose": "架构说明 + 关键价值对比表"},
            {"section": "实施路线与里程碑", "purpose": "分阶段交付物、时间周期与验收标准"},
            {"section": "风险评估与投入预算", "purpose": "风险对策表与资源需求"},
        ],
    },
    {
        "id": "docx-tech-spec",
        "artifact_type": "docx",
        "name": "技术架构设计文档",
        "subtitle": "Technical RFC / Architecture Design",
        "description": "工程钢蓝与青绿双色层级，专为系统设计评审（RFC/TDD）定制，内置分层系统架构图、核心链路流程图、压测性能数据图表与接口契约表格。",
        "scenario": "technical",
        "builtin": True,
        "is_dark": False,
        "tags": ["技术文档", "架构设计", "RFC", "架构图", "工程评审"],
        "layout_highlights": ["文档元信息网格", "分层系统架构示意图", "核心链路流程图", "性能压测数据图表", "架构决策 Callout", "接口与数据表"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F0F6FA",
            "primary": "#2B5B84",
            "accent": "#0F766E",
            "text": "#1E293B",
            "muted": "#64748B",
            "line": "#D5E2EE",
        },
        "theme": {
            "primary": "2B5B84",
            "accent": "0F766E",
            "text": "1E293B",
            "muted": "64748B",
            "table_header_bg": "2B5B84",
            "table_header_text": "FFFFFF",
            "table_stripe_bg": "F0F6FA",
            "callout_bg": "EDF7F6",
            "callout_border": "0F766E",
            "font": "Noto Sans CJK SC",
        },
        "blueprint": [
            {"section": "背景与设计目标", "purpose": "明确业务诉求、边界及非目标"},
            {"section": "总体架构与核心链路", "purpose": "模块职责划分与核心数据流"},
            {"section": "接口契约与数据模型", "purpose": "关键表结构、API 与错误码规范"},
            {"section": "高可用、安全与性能评估", "purpose": "容量预估、降级与权限隔离"},
            {"section": "测试与灰度发布计划", "purpose": "验证指标与回滚预案"},
        ],
    },
    {
        "id": "docx-meeting-minutes",
        "artifact_type": "docx",
        "name": "结构化会议纪要",
        "subtitle": "Structured Meeting Minutes & Action Tracker",
        "description": "清爽鼠尾草绿配色，聚焦会议结论、优先级矩阵图、推进流程图与可追踪 Action Items 负责人表格，避免流水账，适合周会、评审会与客户对齐。",
        "scenario": "governance",
        "builtin": True,
        "is_dark": False,
        "tags": ["会议纪要", "行动项", "客户对齐", "优先级矩阵", "复盘"],
        "layout_highlights": ["会议基础信息表", "核心决议高亮框", "优先级象限/流程图", "数据进度图表", "责任人/截止日表格"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F2F7F5",
            "primary": "#2F6F68",
            "accent": "#6B7280",
            "text": "#1F2937",
            "muted": "#6B7280",
            "line": "#D4E3DF",
        },
        "theme": {
            "primary": "2F6F68",
            "accent": "6B7280",
            "text": "1F2937",
            "muted": "6B7280",
            "table_header_bg": "2F6F68",
            "table_header_text": "FFFFFF",
            "table_stripe_bg": "F2F7F5",
            "callout_bg": "EEF6F4",
            "callout_border": "2F6F68",
            "font": "Noto Sans CJK SC",
        },
        "blueprint": [
            {"section": "会议基本信息", "purpose": "时间、参会人、主持人与会议目标"},
            {"section": "核心决议摘要", "purpose": "已达成共识的关键决策"},
            {"section": "分议题讨论要点", "purpose": "各议题观点、数据依据与结论"},
            {"section": "行动项与责任人", "purpose": "任务、负责人、截止日期与交付物"},
            {"section": "待确认事项与风险", "purpose": "遗留问题与下一次同步时间"},
        ],
    },
    {
        "id": "docx-annual-report",
        "artifact_type": "docx",
        "name": "年度复盘与总结报告",
        "subtitle": "Annual Review & Strategic Report",
        "description": "典雅勃艮第酒红与暖金点缀，具备年报级叙事、年度趋势折线/柱状图、战略象限矩阵图与指标呈现气场，适合年度述职、经营复盘与部门战略规划书。",
        "scenario": "report",
        "builtin": True,
        "is_dark": False,
        "tags": ["年度报告", "复盘总结", "述职", "数据图表", "经营报告"],
        "layout_highlights": ["年度关键指标网格", "趋势对比数据图表", "战略矩阵/路线示意图", "季度表现对照表", "高光成就摘录"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#FAF5F6",
            "primary": "#6B2D3C",
            "accent": "#A16207",
            "text": "#231F20",
            "muted": "#6B6264",
            "line": "#E5D5D9",
        },
        "theme": {
            "primary": "6B2D3C",
            "accent": "A16207",
            "text": "231F20",
            "muted": "6B6264",
            "table_header_bg": "6B2D3C",
            "table_header_text": "FFFFFF",
            "table_stripe_bg": "FAF5F6",
            "callout_bg": "FDF8EC",
            "callout_border": "A16207",
            "font": "Noto Sans CJK SC",
        },
        "blueprint": [
            {"section": "年度总览与核心指标", "purpose": "全年目标达成率与关键里程碑"},
            {"section": "重点业务与项目成果", "purpose": "核心突破、数据增长与标杆案例"},
            {"section": "问题复盘与经验教训", "purpose": "未达预期项的根因剖析"},
            {"section": "下年度战略目标与路径", "purpose": "核心战役、资源配比与节奏"},
        ],
    },

    # ======================= XLSX (4 templates) =======================
    {
        "id": "xlsx-financial-pl",
        "artifact_type": "xlsx",
        "name": "财务损益与现金流模型",
        "subtitle": "Financial P&L & Cashflow Model",
        "description": "经典投行藏青配色，支持三表联动（损益总览 + 月度明细 + 财务假设）、跨表 SUM/AVERAGE/IFERROR 公式、财务字体色标、双线合计行、条件数据条与多组原生趋势图表。",
        "scenario": "report",
        "builtin": True,
        "is_dark": False,
        "tags": ["财务模型", "损益表", "现金流", "多表看板", "跨表公式"],
        "layout_highlights": ["跨表联动利润总览", "月度收支明细与合计行", "假设参数表", "跨表公式与重算 QA", "多组收入/利润对比图"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F1F5F9",
            "primary": "#1E3A5F",
            "accent": "#C86D3B",
            "text": "#0F172A",
            "muted": "#64748B",
            "line": "#CBD5E1",
        },
        "theme": {
            "header_bg": "1E3A5F",
            "header_text": "FFFFFF",
            "accent_bg": "DCE6F1",
            "zebra_bg": "F5F8FC",
            "kpi_bg": "EBF1F6",
            "table_style": "TableStyleMedium2",
        },
        "blueprint": [
            {"sheet": "损益汇总", "purpose": "汇总年度收入、成本、毛利、净利与利润率公式"},
            {"sheet": "月度明细", "purpose": "按月拆分各产品线收入、变动成本与固定费用"},
            {"sheet": "来源与口径", "purpose": "记录财务口径、税率假设与数据来源"},
        ],
    },
    {
        "id": "xlsx-ops-kpi",
        "artifact_type": "xlsx",
        "name": "业务经营 KPI 看板",
        "subtitle": "Operations & Growth KPI Dashboard",
        "description": "现代松石青绿风格，内置多表经营看板（总览 Dashboard + 分月明细 + 目标假设）、跨表达成率公式、条件色阶/数据条热力与跨表柱状+饼图组合。",
        "scenario": "software",
        "builtin": True,
        "is_dark": False,
        "tags": ["经营看板", "KPI", "增长指标", "跨表图表", "条件格式"],
        "layout_highlights": ["多表 KPI 总览看板", "跨表达成率动态公式", "合计行与数值格式", "色阶/数据条条件高亮", "跨表柱状与饼图组合"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F0F7F6",
            "primary": "#2F6F68",
            "accent": "#D97757",
            "text": "#1E293B",
            "muted": "#64748B",
            "line": "#CBE0DD",
        },
        "theme": {
            "header_bg": "2F6F68",
            "header_text": "FFFFFF",
            "accent_bg": "D9ECE9",
            "zebra_bg": "F3F9F8",
            "kpi_bg": "E6F3F1",
            "table_style": "TableStyleMedium4",
        },
        "blueprint": [
            {"sheet": "核心KPI总览", "purpose": "当期目标、实际达成、环比与达成率公式"},
            {"sheet": "分月趋势明细", "purpose": "月度核心运营指标与折线/柱状图"},
            {"sheet": "来源与口径", "purpose": "指标计算口径与数据同步时间"},
        ],
    },
    {
        "id": "xlsx-project-budget",
        "artifact_type": "xlsx",
        "name": "项目预算与成本管控",
        "subtitle": "Project Budget & Cost Control",
        "description": "沉稳石板灰绿体系，多表联动对比总预算、已发生、偏差率与剩余额度，内置合计行、红绿阈值预警条件格式与成本占比饼图+柱状图组合。",
        "scenario": "governance",
        "builtin": True,
        "is_dark": False,
        "tags": ["项目预算", "成本管控", "PMO", "多表联动", "偏差分析"],
        "layout_highlights": ["预算执行多表总览", "分项成本明细与合计行", "跨表超支预警公式", "阈值条件高亮", "成本占比饼图与对比图"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#F1F5F9",
            "primary": "#334155",
            "accent": "#0F766E",
            "text": "#0F172A",
            "muted": "#64748B",
            "line": "#CBD5E1",
        },
        "theme": {
            "header_bg": "334155",
            "header_text": "FFFFFF",
            "accent_bg": "E2E8F0",
            "zebra_bg": "F8FAFC",
            "kpi_bg": "ECF1F6",
            "table_style": "TableStyleMedium1",
        },
        "blueprint": [
            {"sheet": "预算执行总览", "purpose": "汇总总预算、已发生、剩余与执行率公式"},
            {"sheet": "分项成本明细", "purpose": "按人力/云资源/采购/差旅拆解预算与实际"},
            {"sheet": "来源与口径", "purpose": "记录单价基准与立项审批来源"},
        ],
    },
    {
        "id": "xlsx-sales-pipeline",
        "artifact_type": "xlsx",
        "name": "销售漏斗与季度预测",
        "subtitle": "Sales Pipeline & Quarterly Forecast",
        "description": "暖铜商务风格，内置多表漏斗看板（预测总览 + 商机台账 + 阶段权重假设）、跨表加权金额公式、数据条条件格式与跨表柱状+环形图组合。",
        "scenario": "service",
        "builtin": True,
        "is_dark": False,
        "tags": ["销售漏斗", "商机预测", "CRM", "多表看板", "业绩复盘"],
        "layout_highlights": ["季度预测多表看板", "重点商机明细与合计行", "跨表加权金额公式", "数据条条件格式", "阶段分布柱状/环形图"],
        "palette": {
            "bg": "#FFFFFF",
            "surface": "#FAF5F0",
            "primary": "#8A5438",
            "accent": "#2F6F68",
            "text": "#2D241E",
            "muted": "#756459",
            "line": "#E5D8C9",
        },
        "theme": {
            "header_bg": "8A5438",
            "header_text": "FFFFFF",
            "accent_bg": "F2E3D8",
            "zebra_bg": "FBF7F3",
            "kpi_bg": "F6ECE4",
            "table_style": "TableStyleMedium3",
        },
        "blueprint": [
            {"sheet": "季度预测汇总", "purpose": "各阶段商机数、合同总额与加权预测额"},
            {"sheet": "重点商机台账", "purpose": "客户、负责人、阶段、预计金额与赢单概率"},
            {"sheet": "来源与口径", "purpose": "商机阶段定义与赢单率标准"},
        ],
    },
]

_BUILTIN_BY_ID: dict[str, dict[str, Any]] = {item["id"]: item for item in BUILTIN_TEMPLATES}


# ---------------------------------------------------------------------------
# Custom Template Persistence
# ---------------------------------------------------------------------------


def _load_custom_templates() -> list[dict[str, Any]]:
    if not CUSTOM_TEMPLATES_DIR.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for path in sorted(CUSTOM_TEMPLATES_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                data["builtin"] = False
                items.append(data)
        except (OSError, json.JSONDecodeError):
            continue
    items.sort(key=lambda t: t.get("created_at", ""), reverse=True)
    return items


def list_templates(
    artifact_type: str | None = None,
    *,
    include_custom: bool = True,
) -> list[dict[str, Any]]:
    """Return built-in templates and optionally user-saved custom templates."""
    result: list[dict[str, Any]] = [copy.deepcopy(item) for item in BUILTIN_TEMPLATES]
    if include_custom:
        result.extend(_load_custom_templates())
    if artifact_type:
        wanted = artifact_type.strip().lower()
        result = [item for item in result if item.get("artifact_type") == wanted]
    return result


def get_template(template_id: str | None) -> dict[str, Any] | None:
    """Look up a template by ID across built-in and custom catalogs."""
    if not template_id:
        return None
    tid = template_id.strip()
    if tid in _BUILTIN_BY_ID:
        return copy.deepcopy(_BUILTIN_BY_ID[tid])
    candidate = CUSTOM_TEMPLATES_DIR / f"{tid}.json"
    if candidate.is_file():
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data["builtin"] = False
                return data
        except (OSError, json.JSONDecodeError):
            pass
    for item in _load_custom_templates():
        if item.get("id") == tid:
            return item
    return None


def get_default_template(artifact_type: str) -> dict[str, Any]:
    """Return the default built-in template for a given artifact type."""
    defaults = {
        "pptx": "pptx-executive-ivory",
        "docx": "docx-executive-proposal",
        "xlsx": "xlsx-ops-kpi",
    }
    wanted = defaults.get((artifact_type or "pptx").strip().lower(), "pptx-executive-ivory")
    return copy.deepcopy(_BUILTIN_BY_ID[wanted])


def create_custom_template(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and save a custom template JSON under ``CUSTOM_TEMPLATES_DIR``."""
    if not isinstance(data, dict):
        raise ValueError("Template payload must be an object")
    artifact_type = str(data.get("artifact_type") or "pptx").strip().lower()
    if artifact_type not in {"pptx", "docx", "xlsx"}:
        raise ValueError(f"Unsupported artifact_type: {artifact_type!r}")
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Template name is required")

    requested_id = str(data.get("id") or "").strip()
    if requested_id:
        if requested_id in _BUILTIN_BY_ID:
            raise ValueError(f"Cannot overwrite built-in template: {requested_id}")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{1,63}", requested_id):
            raise ValueError("Template id must match [a-zA-Z0-9][a-zA-Z0-9_-]{1,63}")
        template_id = requested_id
    else:
        template_id = _slugify(name, prefix=f"custom-{artifact_type}")

    base = get_default_template(artifact_type)
    palette = dict(base.get("palette", {}))
    if isinstance(data.get("palette"), dict):
        for k, v in data["palette"].items():
            if k in {"bg", "surface", "primary", "accent", "text", "muted", "line"} and isinstance(v, str):
                palette[k] = normalize_hex(v, with_hash=True, fallback=palette.get(k, "#1E3A5F"))
            elif k == "series" and isinstance(v, list):
                palette["series"] = [normalize_hex(str(c), with_hash=True) for c in v if c]
            else:
                palette[k] = v

    record: dict[str, Any] = {
        "id": template_id,
        "artifact_type": artifact_type,
        "name": name,
        "subtitle": str(data.get("subtitle") or f"自定义 {artifact_type.upper()} 模板").strip(),
        "description": str(data.get("description") or "由用户保存的可复用定制模板。").strip(),
        "scenario": str(data.get("scenario") or base.get("scenario", "report")).strip(),
        "builtin": False,
        "is_dark": _is_dark_hex(palette.get("bg", "#FFFFFF")),
        "tags": [str(t).strip() for t in (data.get("tags") or ["自定义"]) if str(t).strip()],
        "layout_highlights": list(data.get("layout_highlights") or base.get("layout_highlights", [])),
        "palette": palette,
        "created_at": _now_iso(),
    }
    if artifact_type in {"docx", "xlsx"}:
        theme = dict(base.get("theme", {}))
        if isinstance(data.get("theme"), dict):
            theme.update(data["theme"])
        record["theme"] = theme
    if data.get("blueprint"):
        record["blueprint"] = data["blueprint"]
    if data.get("skeleton"):
        record["skeleton"] = data["skeleton"]
    if data.get("source_workspace"):
        record["source_workspace"] = str(data["source_workspace"])
    if data.get("source_file"):
        record["source_file"] = str(data["source_file"])

    CUSTOM_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    target = CUSTOM_TEMPLATES_DIR / f"{template_id}.json"
    tmp = target.with_name(f".{template_id}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return record


def create_template_from_theme_hint(
    name: str,
    theme_hint: dict[str, Any],
    *,
    description: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Create a reusable custom PPTX template from an extracted theme / palette hint.

    ``theme_hint`` is the ``pptx_theme_hint`` (corporate ``.pptx`` theme) or an
    image ``palette_hint`` carrying ``bg/surface/text/muted/primary/accent`` and
    optional ``series`` / ``font`` / ``font_display`` / ``line``.
    """
    if not isinstance(theme_hint, dict) or not theme_hint:
        raise ValueError("theme_hint must be a non-empty object")
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Template name is required")

    palette: dict[str, Any] = {}
    for key in ("bg", "surface", "primary", "accent", "text", "muted", "line"):
        val = theme_hint.get(key)
        if isinstance(val, str) and val.strip():
            palette[key] = normalize_hex(val, with_hash=True)
    if not any(k in palette for k in ("bg", "primary", "text")):
        raise ValueError("theme_hint has no usable colors")
    series = theme_hint.get("series")
    if isinstance(series, list):
        palette["series"] = [normalize_hex(str(c), with_hash=True) for c in series if c][:8]
    for key in ("font", "font_display"):
        val = theme_hint.get(key)
        if isinstance(val, str) and val.strip():
            palette[key] = val.strip()[:80]

    source_file = str(theme_hint.get("source_file") or "").strip()
    return create_custom_template(
        {
            "artifact_type": "pptx",
            "name": clean_name,
            "subtitle": "自定义 PPTX 模板 · 企业主题提取",
            "description": (description or "").strip()
            or (f"从 {source_file} 提取的企业主题（配色与字体），可复用于新演示文稿。" if source_file else "从上传文件提取的主题配色，可复用于新演示文稿。"),
            "tags": tags if tags is not None else ["自定义", "企业模板", "PPTX"],
            "palette": palette,
            "source_file": source_file or None,
        }
    )


def _load_theme_js(theme_path: Path) -> dict[str, Any]:
    """Load a CommonJS ``theme.js`` via node, falling back to regex parsing."""
    try:
        raw = subprocess.check_output(
            ["node", "-e", "console.log(JSON.stringify(require(process.argv[1])))", str(theme_path.resolve())],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        parsed = json.loads(raw.decode("utf-8"))
        if isinstance(parsed, dict):
            return parsed
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    # Fallback lightweight regex extraction for simple module.exports objects.
    text = theme_path.read_text(encoding="utf-8", errors="ignore")
    extracted: dict[str, Any] = {}
    for key in ("BG", "SURFACE", "CARD", "PRIMARY", "ACCENT", "TEXT", "MUTED", "LINE", "BACKGROUND_STYLE", "FONT", "FONT_DISPLAY"):
        match = re.search(rf'["\']?{key}["\']?\s*:\s*["\']([^"\']+)["\']', text)
        if match:
            extracted[key] = match.group(1)
    return extracted


def save_template_from_workspace(
    workspace_dir: str | Path,
    name: str,
    description: str = "",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Extract palette/theme and reusable structural skeleton from an existing workspace."""
    workspace = Path(workspace_dir).resolve()
    if not workspace.is_dir():
        raise ValueError(f"Workspace directory not found: {workspace}")

    artifact_meta: dict[str, Any] = {}
    artifact_path = workspace / "artifact.json"
    if artifact_path.is_file():
        artifact_meta = json.loads(artifact_path.read_text(encoding="utf-8"))

    # Detect artifact type from artifact.json or workspace files.
    artifact_type = str(artifact_meta.get("artifact_type") or "").strip().lower()
    if artifact_type not in {"pptx", "docx", "xlsx"}:
        if (workspace / "document.json").is_file():
            artifact_type = "docx"
        elif (workspace / "workbook.json").is_file():
            artifact_type = "xlsx"
        else:
            artifact_type = "pptx"

    scenario = str(artifact_meta.get("studio_scenario") or artifact_meta.get("scenario") or "report")
    payload: dict[str, Any] = {
        "artifact_type": artifact_type,
        "name": name.strip() or artifact_meta.get("title") or workspace.name,
        "description": description.strip() or f"从工作区 {workspace.name} 提取的可复用模板。",
        "scenario": scenario,
        "tags": tags if tags is not None else ["自定义", artifact_type.upper()],
        "source_workspace": workspace.name,
    }

    if artifact_type == "pptx":
        palette: dict[str, Any] = {}
        if (workspace / "theme.js").is_file():
            t = _load_theme_js(workspace / "theme.js")
            key_map = {
                "BG": "bg",
                "SURFACE": "surface",
                "CARD": "surface",
                "PRIMARY": "primary",
                "ACCENT": "accent",
                "TEXT": "text",
                "MUTED": "muted",
                "LINE": "line",
                "BACKGROUND_STYLE": "background_style",
                "FONT": "font",
                "FONT_DISPLAY": "font_display",
            }
            for src_key, dst_key in key_map.items():
                if src_key in t and t[src_key]:
                    palette[dst_key] = t[src_key]
            if isinstance(t.get("SERIES"), list):
                palette["series"] = t["SERIES"]
        deck_spec_path = workspace / "deck-spec.json"
        if deck_spec_path.is_file():
            deck_spec = json.loads(deck_spec_path.read_text(encoding="utf-8"))
            slides = deck_spec.get("slides", [])
            layouts = [s.get("layout", "cards") for s in slides if isinstance(s, dict)]
            payload["layout_highlights"] = list(dict.fromkeys(layouts))[:6]
            payload["skeleton"] = {
                "motion_style": deck_spec.get("motion_style", "narrative"),
                "slides": [
                    {"layout": s.get("layout", "cards"), "role": s.get("eyebrow", ""), "title_hint": s.get("title", "")}
                    for s in slides if isinstance(s, dict)
                ],
            }
        payload["palette"] = palette

    elif artifact_type == "docx":
        doc_path = workspace / "document.json"
        if doc_path.is_file():
            doc = json.loads(doc_path.read_text(encoding="utf-8"))
            theme = doc.get("theme") if isinstance(doc.get("theme"), dict) else {}
            if theme:
                payload["theme"] = theme
                payload["palette"] = {
                    "bg": "#FFFFFF",
                    "surface": normalize_hex(theme.get("table_stripe_bg"), fallback="#F4F7FA"),
                    "primary": normalize_hex(theme.get("primary"), fallback="#1E3A5F"),
                    "accent": normalize_hex(theme.get("accent"), fallback="#B45309"),
                    "text": normalize_hex(theme.get("text"), fallback="#1F2937"),
                    "muted": normalize_hex(theme.get("muted"), fallback="#6B7280"),
                    "line": "#D8E1EB",
                }
            blocks = [b for b in doc.get("blocks", []) if isinstance(b, dict)]
            headings = [
                b.get("text", "") for b in blocks
                if b.get("kind") == "heading" and int(b.get("level", 1)) == 1
            ]
            chart_types = [b.get("chart_type", "bar") for b in blocks if b.get("kind") == "chart"]
            diagram_types = [b.get("diagram_type", "flow") for b in blocks if b.get("kind") == "diagram"]
            if headings or chart_types or diagram_types:
                bp = [{"section": h, "purpose": "参考已有章节结构"} for h in headings[:8]]
                if chart_types or diagram_types:
                    bp.append({
                        "visuals": {
                            "charts": chart_types,
                            "diagrams": diagram_types,
                        }
                    })
                payload["blueprint"] = bp
                highlights = list(headings[:4])
                if chart_types:
                    highlights.append(f"含 {len(chart_types)} 张数据图表")
                if diagram_types:
                    highlights.append(f"含 {len(diagram_types)} 张架构/流程图")
                payload["layout_highlights"] = highlights[:6]

    elif artifact_type == "xlsx":
        wb_path = workspace / "workbook.json"
        if wb_path.is_file():
            wb = json.loads(wb_path.read_text(encoding="utf-8"))
            theme = wb.get("theme") if isinstance(wb.get("theme"), dict) else {}
            if theme:
                payload["theme"] = theme
                payload["palette"] = {
                    "bg": "#FFFFFF",
                    "surface": normalize_hex(theme.get("zebra_bg"), fallback="#F3F9F8"),
                    "primary": normalize_hex(theme.get("header_bg"), fallback="#2F6F68"),
                    "accent": normalize_hex(theme.get("accent_bg"), fallback="#D9ECE9"),
                    "text": "#1E293B",
                    "muted": "#64748B",
                    "line": "#CBD5E1",
                }
            sheets = wb.get("sheets", [])
            if sheets:
                payload["blueprint"] = [
                    {
                        "sheet": s.get("name", f"Sheet{i}"),
                        "columns": s.get("rows", [[]])[0] if s.get("rows") else [],
                        "formula_count": len(s.get("formulas") or []),
                        "chart_types": [c.get("type", "bar") for c in (s.get("charts") or []) if isinstance(c, dict)],
                        "totals_row": bool(s.get("totals_row")),
                    }
                    for i, s in enumerate(sheets, 1) if isinstance(s, dict)
                ]
                payload["layout_highlights"] = [s.get("name", "") for s in sheets[:5] if isinstance(s, dict)]

    return create_custom_template(payload)


def delete_custom_template(template_id: str) -> bool:
    """Delete a user-created custom template; refuses to delete built-in templates."""
    tid = (template_id or "").strip()
    if tid in _BUILTIN_BY_ID:
        raise ValueError(f"内置模板不可删除: {tid}")
    target = CUSTOM_TEMPLATES_DIR / f"{tid}.json"
    if not target.is_file():
        return False
    target.unlink()
    return True
