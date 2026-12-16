const OUTPUT_NAME = "Arduino-Opta-工业控制方案.pptx";
const CATEGORY = "工业产品 / 控制方案";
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
  tx(s,"Arduino Opta",M,1.18,7,0.7,29,"brand",{fontFace:T.FONT_LATIN,color:T.PRIMARY,bold:true});
  tx(s,"把小型控制任务\n接到可验证的现场",M,2.25,6.6,2.0,43,"cover-title",{color:T.PRIMARY,bold:true,lineSpacingMultiple:1.1});
  tx(s,"I/O、连接方式与工程边界，一起进入选型",M,5.02,6.6,0.9,22,"cover-scope");
  tx(s,"传感与开关信号",M+7.4,1.98,4.35,0.5,20,"cover-input",{align:"center",color:T.MUTED});
  node(s,"cover-device","Opta / Micro PLC","8路输入\n4路常开继电器输出",M+7.4,2.9,4.35,2.0);
  line(s,"cover-input-link",M+9.56,2.5,0,0.25,true);
  line(s,"cover-output-link",M+9.56,5.04,0,0.25,true);
  tx(s,"执行侧与上层监控",M+7.4,5.48,4.35,0.5,20,"cover-output",{align:"center",color:T.MUTED});
}
function control() {
  const s=page(2);
  const parts=[["现场输入","开关、传感信号与输入条件"],["本地逻辑","按任务处理状态与控制关系"],["继电器输出","按实际回路核定负载与保护"]];
  parts.forEach((r,i)=>{
    node(s,"control-level-"+i,r[0],r[1],M+3.28,2.03+i*1.37,6.6,1.0,i===2);
    if(i<2)line(s,"control-link-"+i,M+6.58,3.14+i*1.37,0,0.17,true);
  });
  tx(s,"控制链路",M,3.2,2.6,1.2,30,"control-label",{color:T.PRIMARY,bold:true});
  tx(s,"原生关系示意\n不是实际接线图",M+10.15,3.15,1.8,1.5,17,"control-note",{color:T.MUTED});
}
function io() {
  const s=page(3);
  headline(s,"input-count","8","路模拟 / 数字输入",M,2.0,5.25,86);
  headline(s,"output-count","4","路常开继电器输出",M+6.5,2.0,5.25,86,T.ACCENT);
  table(s,"point-table",[["输入点表需说明","输出点表需说明"],["信号类型、量程、来源设备","负载类别、额定条件、保护设计"],["通道映射与异常状态","执行对象与失效响应"]],M,4.65,[CW/2,CW/2],0.53);
}
function variants() {
  const s=page(4);
  tx(s,"共同接口：Ethernet 与 USB-C",M,2.13,CW,0.5,24,"common-ports",{color:T.PRIMARY,bold:true});
  table(s,"variant-table",[["型号","Ethernet / USB-C","RS-485","无线"],["Opta Lite","有","无","无"],["Opta RS485","有","有","无"],["Opta WiFi","有","有","Wi-Fi / BLE"]],M,3.05,[2.7,3.25,2.2,CW-8.15],0.64);
  tx(s,"选择问题：现场总线、网络准入和上层系统需要哪一种连接？",M,6.0,CW,0.5,20,"variant-question",{color:T.ACCENT});
}
function languages() {
  const s=page(5);
  tx(s,"Arduino sketch",M,2.2,5.3,0.64,28,"sketch-title",{fontFace:T.FONT_LATIN,color:T.PRIMARY,bold:true});
  tx(s,"沿用Arduino代码与库\n组织应用逻辑与接口",M,3.2,5.2,1.25,23,"sketch-detail",{lineSpacingMultiple:1.25});
  tx(s,"PLC IDE",M+6.65,2.2,5.2,0.64,28,"plc-title",{fontFace:T.FONT_LATIN,color:T.PRIMARY,bold:true});
  tx(s,"LD  /  SFC  /  FBD\nST  /  IL",M+6.65,3.15,5.2,1.35,26,"plc-languages",{fontFace:T.FONT_LATIN,lineSpacingMultiple:1.3});
  line(s,"decor-language-divider",M+5.9,2.3,0,2.25,false,T.LINE);
  tx(s,"共同工作：I/O映射、设备许可激活与程序验证",M,5.45,CW,0.78,23,"development-check",{color:T.ACCENT,bold:true});
}
function networking() {
  const s=page(6);
  tx(s,"本地控制回路",M,2.1,5.2,0.5,25,"local-heading",{bold:true,color:T.PRIMARY});
  node(s,"local-io","输入与执行侧","保留现场逻辑与失效处理",M,3.08,5.2,1.5);
  tx(s,"连接选择按型号核对",M+6.65,2.1,5.2,0.5,25,"network-heading",{bold:true,color:T.PRIMARY});
  node(s,"network-options","Ethernet / RS-485","Wi-Fi / BLE取决于型号",M+6.65,3.08,5.2,1.5);
  line(s,"network-link",M+5.4,3.83,1.0,0,true);
  tx(s,"上层监控、数据记录与维护访问按网络要求设计",M,5.4,CW,0.8,24,"network-purpose",{color:T.ACCENT,bold:true});
}
function ratings() {
  const s=page(7);
  const values=[["12–24","VDC供电"],["−20至50","°C工作温度"],["IP20","设备防护等级"]];
  values.forEach((v,i)=>headline(s,"rating-"+i,v[0],v[1],M+i*4.08,2.3,3.7,53));
  tx(s,"安装核查",M,5.14,2.8,0.5,23,"install-title",{bold:true,color:T.ACCENT});
  tx(s,"供电条件  /  柜内环境  /  散热与防护设计",M+3.05,5.14,8.8,0.5,21,"install-checks");
  tx(s,"设备额定条件不能替代整柜或整线的工程验证",M,6.0,CW,0.44,18,"rating-limit",{color:T.MUTED});
}
function readiness() {
  const s=page(8);
  const gates=[["负载类别","核对实际执行对象与额定条件"],["短路保护","把保护器件纳入回路设计"],["失效响应","确认异常、停电和断网时的行为"],["现场验收","按项目要求留下测试与签认记录"]];
  gates.forEach((r,i)=>{
    const y=2.03+i*0.77;
    tx(s,"0"+(i+1),M,y,0.7,0.45,22,"gate-index-"+i,{color:T.ACCENT,fontFace:T.FONT_LATIN});
    tx(s,r[0],M+1.03,y,2.45,0.45,22,"gate-name-"+i,{color:T.PRIMARY,bold:true});
    tx(s,r[1],M+3.75,y,8.12,0.45,19,"gate-detail-"+i);
  });
  tx(s,story.local_detail,M,5.56,CW,0.88,20.5,"protection-boundary",{color:T.ACCENT,bold:true,lineSpacingMultiple:1.12});
}
function verification() {
  const s=page(9);
  const steps=[["台架","核对点表与程序\n形成输入输出测试记录"],["单机","测试异常与恢复\n确认负载和保护设计"],["现场","核对系统交互与准入\n依据现场标准决定范围"]];
  steps.forEach((r,i)=>{
    const x=M+i*4.08,y=2.05+i*0.5;
    tx(s,"0"+(i+1),x,y,3.5,0.5,24,"verify-index-"+i,{color:T.ACCENT,fontFace:T.FONT_LATIN});
    node(s,"verify-stage-"+i,r[0],r[1],x,y+0.75,3.65,1.9);
    if(i<2)line(s,"verify-link-"+i,x+3.77,y+1.68,0.24,0,true);
  });
  tx(s,"未通过时回到问题清单，修正后再进入下一阶段",M,6.13,CW,0.4,19,"verify-return",{color:T.MUTED});
}
function closing() {
  const s=page(10);
  tx(s,"真实点表\n决定下一步选型",M,2.1,CW,1.7,44,"closing-title",{color:T.PRIMARY,bold:true,lineSpacingMultiple:1.12});
  const fields=["信号与负载清单","网络与型号要求","异常与验收标准"];
  fields.forEach((v,i)=>tx(s,v,M+i*4.08,4.82,3.7,0.8,23,"closing-field-"+i,{bold:true}));
  tx(s,"共同确认边界，再约定验证范围",M,5.96,CW,0.45,22,"closing-next",{color:T.ACCENT});
}
[cover,control,io,variants,languages,networking,ratings,readiness,verification,closing].forEach(fn=>fn());
writeDeck(p).catch(error=>{console.error(error);process.exitCode=1;});
