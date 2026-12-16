const OUTPUT_NAME = "AWS-Well-Architected-Review-服务方案.pptx";
const CATEGORY = "专业服务 / 架构评审";
const path = require("node:path");
const pptxgen = require("pptxgenjs");
const skillRoot = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skillRoot) throw new Error("Build with the installed skill scripts/build_deck.py so OFFICE_AGENT_SKILL_ROOT is set");
const { T, writeDeck, addBackground } = require(path.join(skillRoot, "scripts/deck_workspace.js"))(__dirname, OUTPUT_NAME);
const story = require("./content.json");
const material = require("./source.json");
const claims = Object.fromEntries(material.claims.map(c => [c.id, c]));
const sourceMap = Object.fromEntries(material.sources.map(s => [s.id, s]));
const p = new pptxgen();
p.layout = "LAYOUT_WIDE";
p.author = "Office-Agent";
p.subject = "Official public source based customer solution";
p.title = story.title;
p.lang = "zh-CN";
p.theme = { headFontFace: T.FONT, bodyFontFace: T.FONT, lang: "zh-CN" };
const { W, H, M } = T, CW = W - M * 2;
function tx(s, text, x, y, w, h, size = 20, name = "", opts = {}) {
  s.addText(text, { x, y, w, h, fontFace: T.FONT, fontSize: size, color: T.TEXT,
    margin: 0, valign: "mid", paraSpaceAfterPt: 0, breakLine: false, lang: "zh-CN",
    ...(name ? { objectName: name } : {}), ...opts });
}
function line(s, name, x, y, w, h = 0, arrow = false, color = T.PRIMARY) {
  s.addShape(p.ShapeType.line, { objectName: name, x, y, w, h,
    line: { color, width: arrow ? 1.3 : 0.7, ...(arrow ? { endArrowType: "triangle" } : {}) } });
}
function node(s, name, title, detail, x, y, w, h, accent = false) {
  tx(s, [{ text: title + "\n", options: { bold: true, fontSize: 22, color: accent ? T.ACCENT : T.PRIMARY } },
    { text: detail, options: { fontSize: 17, color: T.TEXT } }], x, y, w, h, 18, name,
    { margin: 12, fill: { color: T.SURFACE }, valign: "mid", lineSpacingMultiple: 1.12 });
}
function headline(s, name, value, label, x, y, w, size = 72, color = T.PRIMARY) {
  tx(s, [{ text: value + "\n", options: { fontFace: T.FONT_LATIN, fontSize: size, color } },
    { text: label, options: { fontSize: 20, color: T.TEXT } }], x, y, w, 2.0, 20, name, { valign: "top" });
}
function table(s, name, rows, x, y, widths, rowH = 0.68) {
  const styled = rows.map((row, r) => row.map(text => ({ text, options: { bold: r === 0, color: r === 0 ? T.PRIMARY : T.TEXT, fill: r === 0 ? T.SURFACE : T.BG } })));
  s.addTable(styled, { objectName: name, x, y, w: widths.reduce((a,b)=>a+b,0), colW: widths,
    rowH, margin: [0.12,0.16,0.12,0.16], fontFace: T.FONT, fontSize: 17.5,
    border: { type: "solid", color: T.LINE, pt: 0.65 }, color: T.TEXT, valign: "mid",
    autoPage: false, paraSpaceAfterPt: 0 });
}
function page(number, cover = false) {
  const s = p.addSlide(), info = story.pages[number - 1];
  addBackground(s, cover ? "cover" : number === 10 ? "end" : "content");
  tx(s, CATEGORY, M, 0.35, CW, 0.35, 11.5, "eyebrow", { color: T.MUTED });
  if (!cover) tx(s, info.title, M, 1.0, CW, 0.78, 31.5, "title", { bold: true, color: T.PRIMARY });
  tx(s, `${info.limit}  ·  ${info.claims.join(" / ")}`, M, H - 0.68, CW - 0.75, 0.42, 10.5, "caption", { color: T.MUTED, valign: "top" });
  tx(s, String(number).padStart(2,"0"), W - M - 0.55, H - 0.57, 0.55, 0.27, 11, "page-number", { color: T.MUTED, fontFace: T.FONT_LATIN, align: "right" });
  const evidence = info.claims.map(id => { const c = claims[id]; return `${id}: ${c.statement}\n口径：${c.limitations}\n` + c.source_ids.map(sid => `${sid} ${sourceMap[sid].title}: ${sourceMap[sid].url} (${sourceMap[sid].locator})`).join("\n"); }).join("\n\n");
  s.addNotes(`本页：${info.purpose}\n讲解：${info.visual}\n停顿：${info.motion}\n图示为本方案原创原生对象，非产品截图、真实客户数据或实际接线/认证图。\n${evidence}`);
  return s;
}

function cover() {
  const s=page(1,true);
  tx(s,"AWS Well-Architected Review",M,1.12,CW,0.65,28,"brand",{fontFace:T.FONT_LATIN,color:T.PRIMARY,bold:true});
  tx(s,"让架构评审形成\n可以执行的改进清单",M,2.3,7.2,2.0,42,"cover-title",{color:T.PRIMARY,bold:true,lineSpacingMultiple:1.1});
  tx(s,"基于框架的独立服务方案示例",M,5.05,6.7,0.6,22,"cover-scope",{color:T.MUTED});
  const documents=[["事实与证据","工作负载范围"],["问题与影响","有依据的改进领域"],["行动与责任","优先级与复查点"]];
  documents.forEach((r,i)=>node(s,"cover-deliverable-"+i,r[0],r[1],M+7.7+i*0.1,2.05+i*1.3,3.8,1.05,i===2));
}
function workload() {
  const s=page(2);
  node(s,"workload-core","一个工作负载","用业务价值与组件边界定义评审对象",M+2.35,3.15,7.2,1.6);
  const inputs=[["业务目标",M,2.08],["评审负责人",M+6.65,2.08],["运行环境",M,5.35],["相关区域",M+6.65,5.35]];
  inputs.forEach((r,i)=>tx(s,r[0],r[1],r[2],5.2,0.55,24,"workload-input-"+i,{color:T.ACCENT,bold:true,align:"center"}));
}
function pillars() {
  const s=page(3);
  const items=[["卓越运营","怎样运行并持续改进？"],["安全","谁可以访问哪些资源？"],["可靠性","怎样恢复关键业务？"],["性能效率","资源是否匹配工作负载？"],["成本优化","费用如何关联业务价值？"],["可持续性","资源使用怎样更合理？"]];
  items.forEach((r,i)=>{
    const x=M+(i%3)*4.08,y=2.18+Math.floor(i/3)*1.87;
    tx(s,r[0],x,y,3.65,0.55,25,"pillar-name-"+i,{color:T.PRIMARY,bold:true});
    tx(s,r[1],x,y+0.76,3.65,0.85,19,"pillar-question-"+i,{color:T.TEXT});
  });
}
function journey() {
  const s=page(4);
  const phases=[["范围","工作负载与参与人"],["证据","资料和待核实问题"],["对话","对照框架讨论"],["行动","确认改进与负责人"]];
  phases.forEach((r,i)=>{
    const x=M+i*3.08;
    tx(s,String(i+1).padStart(2,"0"),x,2.24,2.55,0.45,22,"journey-index-"+i,{fontFace:T.FONT_LATIN,color:T.ACCENT});
    node(s,"journey-step-"+i,r[0],r[1],x,3.01,2.6,1.7);
    if(i<3)line(s,"journey-link-"+i,x+2.72,3.85,0.25,0,true);
  });
  tx(s,"架构变化与整改完成后，更新评审与复查依据",M,5.6,CW,0.68,24,"journey-recheck",{color:T.ACCENT,bold:true});
}
function evidence() {
  const s=page(5);
  table(s,"evidence-table",[["证据领域","可讨论的资料示例"],["架构与业务边界","组件关系、环境与主要依赖"],["运行与恢复","运行手册、事件记录、恢复验证"],["成本与资源","使用范围、费用归属与容量假设"]],M,2.17,[3.5,CW-3.5],0.68);
  tx(s,"先约定脱敏、访问范围与资料保留期限",M,5.62,CW,0.72,23,"evidence-agreement",{color:T.ACCENT,bold:true});
}
function risks() {
  const s=page(6);
  table(s,"risk-table",[["待核查主题","需要的证据","状态","责任人"],["权限范围","访问策略与授权记录","待确认","待分配"],["恢复能力","恢复目标与演练记录","待确认","待分配"],["成本归属","标签、资源与费用口径","待确认","待分配"]],M,2.16,[3.2,4.0,2.1,CW-9.3],0.67);
  tx(s,"先确认事实与业务影响，再由客户决定改进优先级",M,5.66,CW,0.68,23,"risk-priority",{color:T.PRIMARY,bold:true});
}
function deliverables() {
  const s=page(7);
  const blocks=[["评审摘要","范围、参与人\n事实与待核实内容"],["改进清单","问题、证据、影响\n建议与依赖"],["责任与复查","行动Owner\n复查条件与记录"]];
  blocks.forEach((r,i)=>{
    node(s,"deliverable-"+i,r[0],r[1],M+i*4.08,2.42,3.65,2.3,i===2);
    if(i<2)line(s,"deliverable-link-"+i,M+i*4.08+3.77,3.57,0.24,0,true);
  });
  tx(s,"建议交付清单，具体范围在服务协议中确认",M,5.66,CW,0.55,21,"deliverable-scope",{color:T.MUTED});
}
function scope() {
  const s=page(8);
  const rows=[["WA Tool","记录问题与改进计划"],["评审咨询","组织证据、访谈与架构讨论"],["整改实施","按变更流程执行并验证改进"]];
  rows.forEach((r,i)=>{
    const y=2.11+i*0.9;
    tx(s,r[0],M,y,3.7,0.55,24,"scope-name-"+i,{color:T.PRIMARY,bold:true});
    tx(s,r[1],M+4.3,y,7.5,0.55,21,"scope-detail-"+i);
  });
  tx(s,story.local_detail,M,5.38,CW,1.0,23,"cost-boundary",{color:T.ACCENT,bold:true,lineSpacingMultiple:1.12});
}
function responsibilities() {
  const s=page(9);
  table(s,"responsibility-table",[["合作事项","客户团队","评审方"],["范围与业务目标","确认与决策","协助澄清"],["事实与证据","提供并核实","整理和追问"],["问题与改进建议","讨论业务影响","提出分析建议"],["整改与复查","决定优先级并执行","按约定支持复核"]],M,2.1,[3.35,4.1,CW-7.45],0.61);
  tx(s,"客户保留业务优先级与变更决策权",M,5.86,CW,0.58,23,"business-decision",{color:T.ACCENT,bold:true});
}
function closing() {
  const s=page(10);
  tx(s,"评审可以启动的条件",M,2.08,CW,0.8,41,"closing-title",{color:T.PRIMARY,bold:true});
  const inputs=[["工作负载","确认业务与技术边界"],["负责人","安排参与人和决策人"],["证据范围","约定资料与访问授权"]];
  inputs.forEach((r,i)=>{
    tx(s,r[0],M+i*4.08,3.72,3.65,0.6,28,"closing-input-"+i,{color:T.PRIMARY,bold:true});
    tx(s,r[1],M+i*4.08,4.65,3.65,1.0,21,"closing-detail-"+i);
  });
  tx(s,"共同确认范围，再安排工作方式与报价",M,6.0,CW,0.45,21,"closing-next",{color:T.ACCENT});
}
[cover,workload,pillars,journey,evidence,risks,deliverables,scope,responsibilities,closing].forEach(fn=>fn());
writeDeck(p).catch(error=>{console.error(error);process.exitCode=1;});
