const path = require("node:path");
const skillRoot = process.env.OFFICE_AGENT_SKILL_ROOT;
if (!skillRoot) throw new Error("Use the installed build_deck.py entry point");
const { selectPalette } = require(path.join(skillRoot, "themes/palette-catalog.js"));
module.exports = {
  ...selectPalette({ scenario: "software" }),
  W: 13.333333, H: 7.5, M: 0.72,
  FONT: "Noto Sans CJK SC", FONT_DISPLAY: "Noto Sans CJK SC", FONT_LATIN: "Noto Sans",
  BACKGROUND_STYLE: "solid",
  // Applied from revisions/requests.json round_2.
  PRIMARY: "355C70",
  ACCENT: "9C5A2B",
  LINE: "D5E1E8",
  SURFACE: "E8F0F4",
  SERIES: ["355C70", "6E8B9A", "A4B8C2"],
};
