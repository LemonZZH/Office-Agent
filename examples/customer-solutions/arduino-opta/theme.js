const path = require("node:path");
const skillRoot = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skillRoot) throw new Error("Use the installed build_deck.py entry point");
const { selectPalette } = require(path.join(skillRoot, "themes/palette-catalog.js"));
module.exports = {
  ...selectPalette({ scenario: "technical" }),
  W: 13.333333, H: 7.5, M: 0.72,
  FONT: "Noto Sans CJK SC", FONT_DISPLAY: "Noto Sans CJK SC", FONT_LATIN: "Noto Sans",
  BACKGROUND_STYLE: "solid",
  // Applied from revisions/requests.json round_2.
  PRIMARY: "2C6C68",
  ACCENT: "8E6030",
  LINE: "D3E2DE",
  SURFACE: "E3EFEB",
  SERIES: ["2C6C68", "6A9791", "ABC7C1"],
};
