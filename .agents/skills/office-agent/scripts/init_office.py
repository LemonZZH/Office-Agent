"""Create small portable DOCX/XLSX starter workspaces."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path


def _write(destination: Path, files: dict[str, str]) -> Path:
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Workspace already exists; nothing overwritten: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".office-init-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "workspace"; staging.mkdir()
        for name, value in files.items():
            path = staging / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(value, encoding="utf-8")
        os.rename(staging, destination)
    return destination


def create_docx(destination: str | Path, title: str = "结构化业务方案") -> Path:
    spec = {"artifact_type": "docx", "title": title, "template": "builtin-report-v1"}
    decision = {"schema_version": 1, "artifact_type": "docx", "title": title,
                "template": "builtin-report-v1", "selected_palette": None,
                "applied_memory_event_ids": [], "candidate_rankings": [], "decisions": [], "unresolved": []}
    document = {"title": title, "subtitle": "可编辑报告工作区示例", "toc": True,
                "blocks": [{"kind": "heading", "level": 1, "text": "执行摘要"},
                           {"kind": "paragraph", "text": "正式任务请用真实来源替换本示例，并保留来源锚点与假设。"},
                           {"kind": "heading", "level": 1, "text": "关键内容"},
                           {"kind": "table", "rows": [["项目", "说明"], ["范围", "待按来源确认"], ["下一步", "约定验证方式"]]}],
                "sources": [], "revisions": [{"date": "初始", "change": "创建工作区"}]}
    return _write(Path(destination).absolute(), {"artifact.json": json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
        "decision-record.json": json.dumps(decision, ensure_ascii=False, indent=2) + "\n",
        "document.json": json.dumps(document, ensure_ascii=False, indent=2) + "\n",
             "brief.md": f"# {title}\n\n记录受众、决策目标、来源和假设。\n", "sources/.gitkeep": ""})


def create_xlsx(destination: str | Path, title: str = "经营分析模板") -> Path:
    spec = {"artifact_type": "xlsx", "title": title, "template": "builtin-operations-v1"}
    decision = {"schema_version": 1, "artifact_type": "xlsx", "title": title,
                "template": "builtin-operations-v1", "selected_palette": None,
                "applied_memory_event_ids": [], "candidate_rankings": [], "decisions": [], "unresolved": []}
    workbook = {"title": title, "sheets": [{"name": "数据", "rows": [["月份", "收入", "成本"], ["1月", 0, 0], ["2月", 0, 0]], "freeze_panes": "A2", "auto_filter": "A1:C3", "charts": [{"type": "bar", "title": "收入趋势", "min_col": 2, "max_col": 2, "max_row": 3, "anchor": "E2"}]}, {"name": "汇总", "rows": [["指标", "结果"], ["收入合计", None]], "formulas": [{"cell": "B2", "value": "=SUM(数据!B2:B3)"}], "freeze_panes": "A2"}], "sources": []}
    return _write(Path(destination).absolute(), {"artifact.json": json.dumps(spec, ensure_ascii=False, indent=2) + "\n", "decision-record.json": json.dumps(decision, ensure_ascii=False, indent=2) + "\n", "workbook.json": json.dumps(workbook, ensure_ascii=False, indent=2) + "\n", "brief.md": f"# {title}\n\n记录数据口径、公式假设和来源。\n", "sources/.gitkeep": ""})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("workspace"); parser.add_argument("--type", choices=["docx", "xlsx"], required=True); parser.add_argument("--title", default=None)
    args = parser.parse_args(); print(create_docx(args.workspace, args.title or "结构化业务方案") if args.type == "docx" else create_xlsx(args.workspace, args.title or "经营分析模板"))
