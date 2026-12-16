// Original palettes for approachable product decks. Each deck keeps one BG.
const common = {
  BACKGROUND_STYLE: "solid", WHITE: "FFFFFF", SHADOW: "293B35",
  RED: "AD4D47", AMBER: "8B650E", GREEN: "3D7157",
};
module.exports = {
  sage: { ...common, NAME: "暖米白与鼠尾草绿", BG: "F7F6F1", TEXT: "293B35",
    MUTED: "667068", PRIMARY: "3F6A5C", ACCENT: "965D3C", LINE: "D9DED4",
    SURFACE: "EAF0E8", SERIES: ["3F6A5C", "648875", "96AD9A"] },
  apricot: { ...common, NAME: "奶油白与杏橙", BG: "FCF7F0", TEXT: "47382F",
    MUTED: "7C6B5F", PRIMARY: "8A5438", ACCENT: "476B60", LINE: "E7DACE",
    SURFACE: "F5E8DB", SERIES: ["8A5438", "AD7C58", "CDA888"] },
  teal: { ...common, NAME: "珍珠白与柔和青绿", BG: "F3F8F5", TEXT: "2B4140",
    MUTED: "607571", PRIMARY: "2E7068", ACCENT: "965D3C", LINE: "D8E4DE",
    SURFACE: "E3F0E9", SERIES: ["2E7068", "65978C", "A3C5B9"] },
};
