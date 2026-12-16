const PptxGenJS = require("pptxgenjs");
const { T, writeDeck, addBackground } = require("../../.agents/skills/office-agent/scripts/deck_workspace.js")(__dirname, "亲和型产品介绍-暖米绿模板.pptx");
const p = new PptxGenJS(); p.layout = "LAYOUT_WIDE";
p.author = "Office-Agent"; p.title = "亲和型产品介绍模板";
p.theme = { headFontFace: T.FONT, bodyFontFace: T.FONT, lang: "zh-CN" };
const M = T.M, CW = T.W - 2 * M;
function text(s, value, x, y, w, h, size = 20, options = {}) {
  s.addText(value, { x, y, w, h, fontFace: T.FONT, fontSize: size, color: T.TEXT,
    margin: 0, valign: "mid", ...options });
}
function line(s, x, y, w, color = T.LINE, arrow = false, name = "decor-rule") {
  s.addShape(p.ShapeType.line, { objectName: name, x, y, w, h: 0, line: { color, width: .8,
    ...(arrow ? { endArrowType: "triangle" } : {}) } });
}
function panel(s, x, y, w, h, white = false, name = "decor-panel") {
  s.addShape(p.ShapeType.roundRect, { objectName: name, x, y, w, h, radius: .15,
    rectRadius: .15, fill: { color: white ? T.WHITE : T.SURFACE }, line: { color: T.LINE, width: .5 } });
}
function slide(title, section) {
  const s = p.addSlide(); addBackground(s);
  text(s, "WORKSPACE  /  " + section, M, .37, CW, .22, 11, { objectName: "eyebrow", color: T.PRIMARY, charSpacing: 1.4 });
  if (title) text(s, title, M, .91, CW, .66, 32, { objectName: "title", bold: true });
  text(s, "公开模板 · 界面与数据均为演示", M, 7.1, 8, .22, 10, { objectName: "footer", color: T.MUTED });
  text(s, String(p._slides.length).padStart(2, "0"), 11.9, 7.08, .7, .25, 11,
    { objectName: "page-number", align: "right", color: T.MUTED, fontFace: T.FONT_LATIN });
  s.addNotes("公开产品介绍模板。所有内容、数值和原生工作台结构均为虚构演示，不包含任何客户私有材料。替换内容后重新核对事实与布局。");
  return s;
}
function workbench(s, x, y, w) {
  panel(s, x, y, w, 3.35, true, "product-workbench");
  text(s, "协同工作台", x + .25, y + .18, w - .5, .36, 19, { bold: true });
  text(s, "待处理事项", x + .25, y + .78, w - .5, .3, 13, { color: T.MUTED });
  ["采购申请", "费用报销", "合同归档"].forEach((item, i) => {
    const ry = y + 1.32 + i * .58;
    text(s, item, x + .25, ry, w * .56, .3, 15);
    text(s, ["需补材料", "待复核", "已完成"][i], x + w - 1.35, ry, 1.1, .3, 13,
      { color: i === 0 ? T.ACCENT : T.PRIMARY, align: "right" });
    if (i < 2) line(s, x + .25, ry + .44, w - .5);
  });
}
// 1 · Value-led cover, one clear product area.
{
  const s = slide(null, "产品介绍");
  text(s, "让协作更清楚\n让工作更从容", M, 1.68, 5.8, 1.92, 43, { objectName: "cover-title", bold: true, color: T.PRIMARY, lineSpacingMultiple: 1.15 });
  text(s, "协同工作台", M, 4.1, 5.4, .5, 23, { objectName: "cover-name", bold: true });
  text(s, "把事项、依据与进展放在一起", M, 4.84, 5.5, .75, 20, { objectName: "cover-caption", color: T.MUTED });
  panel(s, 6.72, 1.66, 5.9, 4.91);
  workbench(s, 7.02, 2.12, 5.3);
  text(s, "一个入口 · 连续协作", 7.02, 5.8, 5.3, .4, 17, { objectName: "product-caption", color: T.PRIMARY });
}
// 2 · Ownership expressed by relationships, not decoration.
{
  const s = slide("事项有归属，进展看得见", "产品定位");
  [["01", "经办", "提交材料与业务事项"], ["02", "协同", "归集信息、提醒补充"], ["03", "负责人", "复核后推进工作"]].forEach((row, i) => {
    const x = M + i * 4.07;
    text(s, row[0], x, 2.13, 1.3, .8, 43, { objectName: `role-number-${i}`, fontFace: T.FONT_LATIN, color: T.PRIMARY, bold: true });
    text(s, row[1], x, 3.42, 3.45, .5, 27, { objectName: `role-label-${i}`, bold: true });
    text(s, row[2], x, 4.25, 3.45, .85, 20, { objectName: `role-detail-${i}`, color: T.MUTED });
    if (i < 2) line(s, x + 2.5, 2.58, 1.15, T.PRIMARY, true, `role-link-${i}`);
  });
  text(s, "从提出事项，到明确下一步", M, 6.1, CW, .5, 24, { objectName: "role-summary", color: T.PRIMARY });
}
// 3 · Demonstration metrics, conditions remain visible.
{
  const s = slide("把时间留给更重要的判断", "关键价值");
  text(s, "32.4", M, 1.95, 5, 2.05, 108, { objectName: "value-number", fontFace: T.FONT_LATIN, color: T.PRIMARY, bold: true });
  text(s, "秒 / 单次演示流程", M, 4.1, 5.5, .5, 24, { objectName: "value-unit" });
  text(s, "仅为模板数值，实际使用请替换为有来源的结果", M, 5.7, 5.3, .84, 15, { objectName: "caption", color: T.MUTED });
  panel(s, 7.2, 2.08, 5.4, 3.95, false, "value-panel");
  text(s, "信息整理", 7.63, 2.56, 4.5, .5, 26, { bold: true });
  text(s, "字段集中呈现\n异常单独标注\n依据随时可查", 7.63, 3.53, 4.5, 1.65, 21,
    { color: T.MUTED, lineSpacingMultiple: 1.45 });
}
// 4 · An editable comparison, with no fake screenshot evidence.
{
  const s = slide("把差异讲清楚，再推进下一步", "比较与证据");
  const rows = [["金额", "260,000", "250,000", "差额 10,000"],
    ["税率", "6%", "3%", "待核对"], ["前置材料", "应当提供", "尚未列明", "需补材料"]];
  panel(s, M, 2.0, CW, 3.85);
  ["核验项", "申报示例", "附件示例", "差异摘要"].forEach((v, i) => text(s, v, M + .3 + i * 3, 2.28, 2.6, .4, 15, { objectName: "caption", color: T.MUTED }));
  rows.forEach((row, r) => row.forEach((v, c) => text(s, v, M + .3 + c * 3, 3.12 + r * .79, 2.6, .48,
    c === 0 ? 20 : 19, { objectName: `compare-${r}-${c}`, bold: c === 3, color: c === 3 ? T.ACCENT : T.TEXT, fontFace: c === 1 || c === 2 ? T.FONT_LATIN : T.FONT })));
  text(s, "原生摘要承担阅读，原始材料承担证明", M, 6.2, CW, .5, 23, { objectName: "compare-summary", color: T.PRIMARY });
}
// 5 · One connected process, fixed background.
{
  const s = slide("五个步骤，把事项接起来", "工作流程");
  ["接收", "整理", "核对", "复核", "归档"].forEach((v, i) => {
    const x = M + i * 2.44;
    s.addShape(p.ShapeType.ellipse, { objectName: `flow-node-${i}`, x, y: 2.25, w: .72, h: .72,
      fill: { color: T.SURFACE }, line: { color: T.LINE, width: .5 } });
    text(s, String(i + 1), x, 2.25, .72, .72, 22, { objectName: `flow-number-${i}`, color: T.PRIMARY, align: "center", fontFace: T.FONT_LATIN, bold: true });
    if (i < 4) line(s, x + .98, 2.61, 1.18, T.PRIMARY, true, `flow-link-${i}`);
    text(s, v, x, 3.52, 2.12, .5, 29, { objectName: `flow-label-${i}`, bold: true });
    text(s, ["统一入口", "集中材料", "标注差异", "人工作出判断", "保留结果与依据"][i], x, 4.35, 2.12, .94, 19, { objectName: `flow-detail-${i}`, color: T.MUTED });
  });
  text(s, "让每一步都有清楚的输入与输出", M, 6.13, CW, .5, 24, { objectName: "flow-summary", color: T.PRIMARY });
}
// 6 · A restrained ending that keeps the same canvas.
{
  const s = slide(null, "结束");
  text(s, "更清楚的协作\n更从容的工作", M, 2.06, CW, 2.2, 49, { color: T.PRIMARY, bold: true, lineSpacingMultiple: 1.2 });
  text(s, "从一个具体业务场景开始", M, 5.3, CW, .55, 24, { color: T.MUTED });
}
writeDeck(p).catch(error => { console.error(error); process.exitCode = 1; });
