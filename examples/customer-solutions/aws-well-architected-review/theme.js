const path = require("node:path");
const skillRoot = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skillRoot) throw new Error("Use the installed build_deck.py entry point");
const { selectPalette } = require(path.join(skillRoot, "themes/palette-catalog.js"));
module.exports = {
  ...selectPalette({ scenario: "service" }),
  W: 13.333333, H: 7.5, M: 0.72,
  FONT: "Noto Sans CJK SC", FONT_DISPLAY: "Noto Sans CJK SC", FONT_LATIN: "Noto Sans",
  BACKGROUND_STYLE: "solid",
  // Applied from revisions/requests.json round_2.
  PRIMARY: "6F536D",
  ACCENT: "446C5C",
  LINE: "E3D9E1",
  SURFACE: "F0E7ED",
  SERIES: ["6F536D", "9A8298", "C3B2C1"],
};
