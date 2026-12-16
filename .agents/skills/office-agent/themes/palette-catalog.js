// Content-based defaults. Explicit brand colors still belong in the deck's theme.js.
const friendly = require("./friendly-palettes.js");
const palettes = {
  ...friendly,
  sky: { ...friendly.sage, NAME: "暖白与雾蓝", BG: "F4F8FC", TEXT: "2E3D48",
    MUTED: "63717E", PRIMARY: "426880", ACCENT: "965D3C", LINE: "D8E2EC",
    SURFACE: "E6EEF5", SERIES: ["426880", "6F8DA2", "A3BACB"] },
  lavender: { ...friendly.sage, NAME: "暖白与雾紫", BG: "F8F5FB", TEXT: "40374A",
    MUTED: "71677B", PRIMARY: "75618D", ACCENT: "477168", LINE: "E3DBE9",
    SURFACE: "EEE8F3", SERIES: ["75618D", "9986AE", "BCADCA"] },
  graphite: { ...friendly.sage, NAME: "清瓷白与石墨灰", BG: "F7F8F9", TEXT: "30383F",
    MUTED: "68727C", PRIMARY: "535F6B", ACCENT: "5C755F", LINE: "DDE2E5",
    SURFACE: "EBEFF1", SERIES: ["535F6B", "80909C", "B1BDC5"] },
};
const scenarioPalettes = {
  governance: "sage",  // Enterprise management, compliance, public services.
  service: "apricot",  // Customer experience, consumer services, lifestyle.
  software: "teal",    // Software products, digital operations, workflow.
  technical: "sky",    // Engineering, architecture, manufacturing, research.
  education: "lavender", // Learning, training, knowledge and creative topics.
  report: "graphite",  // Finance, operations, comparisons and dense data.
};
const PALETTE_PREFERENCE_VERSION = 1;

function finiteScore(value) {
  const score = Number(value);
  return Number.isFinite(score) ? score : 0;
}

function scorePreferenceEntries(value, paletteId) {
  if (Array.isArray(value)) {
    return value.reduce((total, entry, index) => {
      if (typeof entry === "string") {
        return total + (entry === paletteId ? Math.max(0, value.length - index) * 0.5 : 0);
      }
      if (!entry || entry.id !== paletteId) return total;
      const score = Math.abs(finiteScore(entry.score));
      return total + ((entry.polarity === "negative" || entry.polarity === "avoid") ? -score : score);
    }, 0);
  }
  if (value && typeof value === "object") return finiteScore(value[paletteId]);
  return 0;
}

function memoryPalettePreferences(preferences) {
  if (!Array.isArray(preferences.preferences)) return [];
  return preferences.preferences
    .filter((entry) => entry && ["palette", "palette_id", "paletteId"].includes(entry.key))
    .map((entry) => ({
      id: entry.value,
      polarity: entry.decision === "avoid" ? "negative" : "positive",
      score: entry.score,
    }));
}

function preferenceScore(preferences, scenario, paletteId) {
  if (!preferences || typeof preferences !== "object") return 0;
  const paletteScores = preferences.palette_preferences || preferences.palette_scores || memoryPalettePreferences(preferences);
  const scenarioScores = preferences.scenario_preferences || preferences.scenario_palette_scores || {};
  const scenarioMap = scenarioScores && typeof scenarioScores[scenario] !== "undefined"
    ? scenarioScores[scenario] : [];
  const recent = Array.isArray(preferences.recent_palette_ids)
    ? preferences.recent_palette_ids : [];
  const recentIndex = recent.indexOf(paletteId);
  const recency = recentIndex < 0 ? 0 : Math.max(0, 0.25 - recentIndex * 0.05);
  const avoid = new Set([
    ...(Array.isArray(preferences.avoid_palette_ids) ? preferences.avoid_palette_ids : []),
    ...(Array.isArray(preferences.disliked_palette_ids) ? preferences.disliked_palette_ids : []),
  ]);
  if (avoid.has(paletteId)) return -1000;
  return scorePreferenceEntries(paletteScores, paletteId) + scorePreferenceEntries(scenarioMap, paletteId) + recency;
}

function rankPalettes({ scenario, preferences } = {}) {
  if (!Object.hasOwn(scenarioPalettes, scenario)) {
    throw new Error(`Choose a content scenario: ${Object.keys(scenarioPalettes).join(", ")}`);
  }
  const defaultId = scenarioPalettes[scenario];
  return Object.keys(palettes)
    .map((id, index) => ({
      id,
      score: preferenceScore(preferences, scenario, id) + (id === defaultId ? 0.1 : 0),
      default: id === defaultId,
      rank: index,
    }))
    .sort((a, b) => b.score - a.score || Number(b.default) - Number(a.default) || a.rank - b.rank)
    .map(({ id, score, default: isDefault }) => ({ id, score: Number(score.toFixed(4)), default: isDefault }));
}

function selectPalette({ scenario, paletteId, preferences } = {}) {
  if (paletteId === undefined && !Object.hasOwn(scenarioPalettes, scenario)) {
    throw new Error(`Choose a content scenario: ${Object.keys(scenarioPalettes).join(", ")}`);
  }
  const ranking = scenario === undefined ? [] : rankPalettes({ scenario, preferences });
  const id = paletteId === undefined ? ranking[0].id : paletteId;
  if (!Object.hasOwn(palettes, id)) throw new Error(`Unknown palette: ${id}`);
  const selected = palettes[id];
  // Return fresh arrays too: a chart customization must not alter later selections.
  const explicit = paletteId !== undefined;
  return {
    ...selected,
    SERIES: [...selected.SERIES],
    PALETTE_ID: id,
    PALETTE_SELECTION: {
      version: PALETTE_PREFERENCE_VERSION,
      source: explicit ? "explicit" : (preferences ? "preferences" : "scenario_default"),
      scenario: scenario || null,
      requested: paletteId || null,
      ranking,
    },
  };
}
module.exports = { palettes, scenarioPalettes, selectPalette, rankPalettes, PALETTE_PREFERENCE_VERSION };
