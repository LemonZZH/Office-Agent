#!/usr/bin/env python3
"""Create a portable source workspace; the starter is a demo, not a finished client deck."""
import argparse
import json
from pathlib import Path
import tempfile
import os


BUILD = '''const path = require("node:path");
const skill = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skill) throw new Error("Build with office_agent.py build so the installed skill can be located.");
const PptxGenJS = require("pptxgenjs");
const {T, writeDeck, addBackground} = require(path.join(skill, "scripts/deck_workspace.js"))(__dirname, "presentation.pptx");
const p = new PptxGenJS(); p.layout = "LAYOUT_WIDE";
p.author = "Office-Agent"; p.title = TITLE;
p.theme = {headFontFace:T.FONT, bodyFontFace:T.FONT, lang:"zh-CN"};
const width = T.W - 2*T.M;
function text(s,value,x,y,w,h,size,name,color=T.TEXT) {
  s.addText(value,{x,y,w,h,fontFace:T.FONT,fontSize:size,color,margin:0,objectName:name,breakLine:false});
}
function page(title) {
  const s=p.addSlide(); addBackground(s);
  text(s,"OFFICE-AGENT / 演示工作区",T.M,.4,width,.25,11,"eyebrow",T.PRIMARY);
  text(s,title,T.M,1.1,width,1.2,36,"title");
  text(s,"示例内容 · 正式方案须依据客户资料重新规划",T.M,7.02,width,.25,10,"footer",T.MUTED);
  s.addNotes("这是安装后可重建的三页演示，非真实客户结论。正式制作先读客户材料，规划证据、布局与讲解节奏，再同步源码和动画。");
  return s;
}
let s=page(TITLE);
text(s,"从客户问题出发，用产品证据支撑方案",T.M,3.2,width,1,25,"cover-message",T.PRIMARY);
s=page("把客户问题连接到可验证的下一步");
[["问题","明确决策者、现状与约束"],["证据","保留来源、口径与适用条件"],["试点","约定范围、验证方式与下一步"]].forEach((row,i)=>{
  const x=T.M+i*4.05;
  text(s,row[0],x,3.0,3.6,.7,29,`step-${i}`,T.PRIMARY);
  text(s,row[1],x,4.1,3.6,1.25,21,`detail-${i}`);
});
s=page("先确认范围，再验证价值");
text(s,"演示内容不代表任何客户或产品承诺",T.M,3.4,width,1,24,"caption",T.MUTED);
writeDeck(p).catch(error=>{console.error(error); process.exitCode=1;});
'''


def create(destination, title="客户方案演示", scenario="software"):
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Workspace already exists; nothing overwritten: {destination}")
    scenarios = {"governance", "service", "software", "technical", "education", "report"}
    if scenario not in scenarios:
        raise ValueError(f"Unknown content scenario: {scenario}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    theme = '''const path = require("node:path");
const skill = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skill) throw new Error("Use the installed Office-Agent build command.");
const {selectPalette} = require(path.join(skill,"themes/palette-catalog.js"));
module.exports = {...selectPalette({scenario:SCENARIO}), SCENARIO:SCENARIO, W:13.333333, H:7.5, M:.7,
  FONT:"Noto Sans CJK SC", FONT_DISPLAY:"Noto Sans CJK SC", FONT_LATIN:"Noto Sans"};
'''.replace("SCENARIO", json.dumps(scenario))
    effects = []
    for i in range(3):
        effects += [{"target": f"step-{i}", "effect": "fade", "dur": 600},
                    {"target": f"detail-{i}", "effect": "fade", "dur": 600, "trigger": "withPrev"}]
    spec = {"transition": {"type": "fade", "speed": "slow"},
            "static_slides": {"3": "完整停留于收束结论"},
            "slides": {"1": [{"target": "title", "effect": "fade", "dur": 700},
                              {"target": "cover-message", "effect": "fade", "dur": 600}], "2": effects}}
    artifact = {"artifact_type": "pptx", "title": title, "template": "builtin-presentation-v1", "scenario": scenario}
    decision = {"schema_version": 1, "artifact_type": "pptx", "title": title, "scenario": scenario,
                "template": "builtin-presentation-v1", "selected_palette": None,
                "applied_memory_event_ids": [], "candidate_rankings": [], "decisions": [], "unresolved": []}
    files = {"artifact.json": json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
             "decision-record.json": json.dumps(decision, ensure_ascii=False, indent=2) + "\n",
             "build.js": BUILD.replace("TITLE", json.dumps(title, ensure_ascii=False)), "theme.js": theme,
             "anim.json": json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
             "brief.md": f"# {title}\n\n这是可重建演示工作区，不是完成的客户方案。\n\n正式制作先记录客户受众、问题、期望决策、已知材料、来源限制与假设；按内容选择场景和视觉主张。\n",
             "outline.md": "# 三页演示大纲\n\n1. 价值主张：标题与定位先后淡入。\n2. 问题、证据、试点：按组自动揭示。\n3. 收束：完整静态停留。\n\n仅为初始化演示，不包含产品事实或客户数据。正式任务请重写本大纲，并同步 build.js 与 anim.json。\n",
             "sources/.gitkeep": ""}
    with tempfile.TemporaryDirectory(prefix=".office-init-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "workspace"
        staging.mkdir()
        for name, value in files.items():
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value, encoding="utf-8")
        os.rename(staging, destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("--type", default="pptx", choices=["pptx"], help="Artifact type; kept explicit for the unified CLI.")
    parser.add_argument("--title", default="客户方案演示")
    parser.add_argument("--scenario", default="software", choices=["governance", "service", "software", "technical", "education", "report"])
    args = parser.parse_args()
    print(create(args.workspace, args.title, args.scenario))
