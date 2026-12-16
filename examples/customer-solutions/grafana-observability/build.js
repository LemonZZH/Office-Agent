const OUTPUT_NAME = "Grafana-客户观测方案.pptx";
const CATEGORY = "企业软件 / 可观测方案";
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
function node(s, name, title, detail, x, y, w, h, accent = false, plain = false) {
  tx(s, [{ text: title + "\n", options: { bold: true, fontSize: 22, color: accent ? T.ACCENT : T.PRIMARY } },
    { text: detail, options: { fontSize: 17, color: T.TEXT } }], x, y, w, h, 18, name,
    { margin: plain ? 0 : 12, ...(plain ? {} : { fill: { color: T.SURFACE } }), valign: "mid", lineSpacingMultiple: 1.12 });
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
  const s = page(1, true);
  tx(s, "Grafana", M, 1.25, 6.3, 0.62, 27, "brand", { fontFace: T.FONT_LATIN, color: T.PRIMARY, bold: true });
  tx(s, "把分散信号放进\n同一段运维对话", M, 2.2, 6.6, 2.1, 43, "cover-title", { bold: true, color: T.PRIMARY, lineSpacingMultiple: 1.1 });
  tx(s, "连接现有数据，组织查询、视图与响应", M, 4.95, 6.4, 0.9, 22, "cover-promise", { color: T.TEXT });
  node(s, "cover-signals", "指标 · 日志 · 追踪", "来自不同的存储与服务", M + 7.3, 2.1, 4.5, 1.35);
  line(s, "cover-link", M + 9.55, 3.6, 0, 0.65, true);
  node(s, "cover-grafana", "Grafana", "查询与可视化的共同入口", M + 7.3, 4.45, 4.5, 1.4, true);
}
function architecture() {
  const s = page(2);
  const labels = [["Prometheus", "指标"], ["Loki", "日志"], ["SQL / 其他后端", "业务与运行数据"]];
  labels.forEach((r,i) => node(s, `backend-${i}`, r[0], r[1], M, 2.15 + i * 1.35, 3.35, 1.05));
  node(s, "query-core", "Grafana", "使用数据源查询\n保留后端各自的存储职责", M + 4.25, 3.0, 3.5, 1.8);
  node(s, "ops-team", "运维团队", "共享视图与问题上下文", M + 8.65, 3.0, 3.25, 1.8);
  labels.forEach((r,i) => line(s, `backend-link-${i}`, M + 3.5, 2.68 + i * 1.35, 0.55, 0, false));
  line(s, "backend-bus", M + 4.05, 2.68, 0, 2.7);
  line(s, "query-link", M + 4.05, 3.9, 0.2, 0, true);
  line(s, "team-link", M + 7.9, 3.88, 0.55, 0, true);
  tx(s, "结构示意：连接与查询不等于把所有数据迁入Grafana", M, 6.1, CW, 0.4, 17, "architecture-limit", { color: T.MUTED });
}
function pipeline() {
  const s = page(3);
  const steps = [["连接", "按数据源配置\n地址与凭据"], ["查询", "使用相应的\n查询编辑器"], ["转换", "整理返回的\n数据结构"], ["面板", "呈现与问题\n相关的信息"]];
  steps.forEach((r,i) => {
    const x = M + i * 3.08;
    tx(s, `0${i+1}`, x, 2.35, 2.6, 0.5, 23, "step-index-"+i, { color: T.ACCENT, fontFace: T.FONT_LATIN });
    node(s, "query-step-"+i, r[0], r[1], x, 3.05, 2.6, 1.85, false, true);
    if (i<3) line(s, "query-link-"+i, x + 2.72, 3.98, 0.25, 0, true);
  });
  tx(s, "同一个业务问题，需要对应的数据口径、时间范围与维度", M, 5.7, CW, 0.55, 22, "query-takeaway", { color: T.PRIMARY });
}
function dashboard() {
  const s = page(4);
  tx(s, "服务视图的信息结构示意", M, 2.1, CW, 0.45, 18, "view-caption", { color: T.MUTED });
  const panels = [["服务状态", "现在需要关注什么？\n状态与关键指标"], ["错误分布", "异常集中在哪里？\n按服务或错误类别"], ["变更记录", "最近发生过什么？\n版本与事件上下文"]];
  panels.forEach((r,i)=>node(s,"view-panel-"+i,r[0],r[1],M+i*4.08,2.92,3.72,2.1));
  tx(s, "视图之后仍要明确：由谁继续核查，依据是什么", M, 5.55, CW, 0.66, 23, "view-action", { color: T.ACCENT, bold: true });
}
function explore() {
  const s = page(5);
  node(s, "fixed-view", "固定看板", "反复查看共同的问题\n保留稳定口径与布局", M, 2.2, 5.25, 1.75, false, true);
  node(s, "ad-hoc-view", "Explore", "直接查询并继续分析\n不必先制作仪表盘", M + 6.65, 2.2, 5.25, 1.75, true, true);
  const stages = ["形成追问", "调整查询", "检查返回结果"];
  stages.forEach((t,i)=>{
    tx(s,t,M+i*4.08,4.86,3.6,0.65,23,"explore-step-"+i,{color:T.PRIMARY,bold:true});
    if(i<2) line(s,"explore-link-"+i,M+i*4.08+3.65,5.18,0.3,0,true);
  });
  tx(s, "例如：相同时间段里，哪些日志值得继续核查", M, 5.98, CW, 0.45, 18, "explore-example", {color:T.MUTED});
}
function alerting() {
  const s = page(6);
  node(s, "alert-rule", "规则", "查询与表达式\n匹配业务条件", M, 2.45, 3.15, 1.75);
  node(s, "alert-notify", "通知", "设定发送目的地\n与通知策略", M+4.35, 2.45, 3.15, 1.75);
  node(s, "alert-owner", "响应责任", "责任人确认\n按处置流程跟进", M+8.7, 2.45, 3.15, 1.75, true);
  line(s,"alert-link-0",M+3.35,3.32,0.75,0,true);
  line(s,"alert-link-1",M+7.7,3.32,0.75,0,true);
  tx(s,"验收要看到通知送达与响应记录，而不是只看到一条规则",M,5.2,CW,0.8,23,"alert-evidence",{color:T.PRIMARY,bold:true});
}
function deployment() {
  const s = page(7);
  tx(s,"自主管理",M,2.14,5.15,0.6,29,"self-title",{color:T.PRIMARY,bold:true});
  tx(s,"控制实例与运行环境\n安排升级、备份与容量\n另行规划数据后端资源",M,3.05,5.15,1.85,21,"self-detail",{lineSpacingMultiple:1.4});
  tx(s,"Grafana Cloud",M+6.65,2.14,5.15,0.6,29,"cloud-title",{color:T.PRIMARY,bold:true,fontFace:T.FONT_LATIN});
  tx(s,"托管Grafana平台\n核对网络、功能与费用\n明确客户侧采集与权限",M+6.65,3.05,5.15,1.85,21,"cloud-detail",{lineSpacingMultiple:1.4});
  line(s,"decor-responsibility-divider",M+5.95,2.2,0,2.85,false,T.LINE);
  tx(s,"共同工作：数据所有权、接入凭据、告警责任与验收口径",M,5.6,CW,0.62,22,"shared-work",{color:T.ACCENT,bold:true});
}
function permissions() {
  const s = page(8);
  const roles = [["Viewer","查看仪表盘"],["Editor","编辑仪表盘"],["Admin","管理组织资源"]];
  roles.forEach((r,i)=>node(s,"role-"+i,r[0],r[1],M+i*4.08,2.25,3.72,1.45));
  tx(s,story.local_detail,M,4.6,CW,1.35,23,"permission-boundary",{color:T.ACCENT,bold:true,lineSpacingMultiple:1.18});
}
function pilot() {
  const s = page(9);
  table(s,"pilot-table",[["验收问题","应保留的证据","未通过时"],["查询结果是否可信","与后端对账的结果","修订查询与口径"],["告警是否可用","测试通知与送达记录","修订规则与通知"],["责任是否明确","值班人和处置记录","确认接手与升级路径"]],M,2.2,[3.3,4.45,CW-7.75],0.66);
  tx(s,"告警送达：用可追溯的测试事件验证",M,5.37,CW,0.43,21,"pilot-delivery",{color:T.PRIMARY});
  tx(s,"值班责任：把接手、处置与复核落实到角色",M,5.97,CW,0.43,21,"pilot-owner",{color:T.ACCENT});
}
function closing() {
  const s=page(10);
  tx(s,"一个服务\n一套共同验收口径",M,2.1,CW,1.65,43,"closing-title",{color:T.PRIMARY,bold:true,lineSpacingMultiple:1.12});
  tx(s,"服务边界",M,4.7,3.6,0.5,24,"closing-scope",{bold:true});
  tx(s,"数据所有者",M+4.08,4.7,3.6,0.5,24,"closing-data",{bold:true});
  tx(s,"验收责任人",M+8.16,4.7,3.6,0.5,24,"closing-owner",{bold:true});
  tx(s,"共同确定试点范围，再安排具体接入与验证",M,5.62,CW,0.55,22,"closing-next",{color:T.MUTED});
}
[cover,architecture,pipeline,dashboard,explore,alerting,deployment,permissions,pilot,closing].forEach(fn=>fn());
writeDeck(p).catch(error=>{console.error(error);process.exitCode=1;});
