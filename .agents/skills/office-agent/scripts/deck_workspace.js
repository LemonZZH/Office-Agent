// Shared paths, generated backgrounds and valid SVG previews for local builds.
const path = require("node:path");
const { execFileSync } = require("node:child_process");

module.exports = function deckWorkspace(directory, defaultName) {
  const caller = process.cwd();
  const theme = path.resolve(caller, process.env.THEME || path.join(directory, "theme.js"));
  const output = path.resolve(caller, process.env.OUT || path.join(directory, defaultName));
  const assets = path.join(directory, "assets");
  const python = process.env.PYTHON || "python3";
  const fs = require("node:fs");
  const run = (script, args) => execFileSync(python, [path.join(__dirname, script), ...args], { stdio: "inherit" });
  let T = require(theme);
  let manifest = {};
  const manifestPath = path.join(directory, "artifact.json");
  if (fs.existsSync(manifestPath)) manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const memoryRaw = process.env.OFFICE_AGENT_MEMORY_CONTEXT;
  if (memoryRaw) {
    const memoryContext = JSON.parse(memoryRaw);
    const scenario = T.SCENARIO || manifest.scenario || process.env.OFFICE_AGENT_SCENARIO;
    if (scenario) {
      const {selectPalette} = require(path.join(__dirname, "..", "themes/palette-catalog.js"));
      T = {...T, ...selectPalette({scenario, preferences: memoryContext}), SCENARIO: scenario};
    }
  }
  if (process.env.OFFICE_AGENT_DECISION_OUTPUT) {
    const selection = T.PALETTE_SELECTION || {source: "theme", scenario: T.SCENARIO || manifest.scenario || null,
      requested: T.PALETTE_ID || null, ranking: []};
    fs.writeFileSync(process.env.OFFICE_AGENT_DECISION_OUTPUT, JSON.stringify({
      scenario: T.SCENARIO || manifest.scenario || null,
      palette_id: T.PALETTE_ID || null,
      selection,
    }, null, 2) + "\n");
  }
  // Theme overrides are resolved against the caller; media paths belong to the deck.
  process.chdir(directory);
  // Product evidence can use a native flat canvas without an abstract background.
  if (T.BACKGROUND_STYLE !== "solid") run("make_bg.py", [theme, "--out", assets]);
  return {
    T,
    addBackground(slide, role = "content") {
      if (!["cover", "content", "end"].includes(role)) throw new Error(`Unknown background role: ${role}`);
      const rgb = T.BG.match(/.{2}/g).map(value => parseInt(value, 16));
      const light = rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722 > 150;
      // Page roles change composition, never the deck's canvas or background art.
      const variant = light ? "light" : "dark";
      slide.background = { color: T.BG };
      if (T.BACKGROUND_STYLE === "solid") return;
      slide.addImage({ objectName: "decor-bg", path: path.join(assets, `bg-${variant}.svg`),
        x: 0, y: 0, w: T.W, h: T.H });
    },
    addEvidenceImage(slide, { path: imagePath, pixels, crop, x, y, w, ...options }) {
      const [width, height] = pixels;
      const [left, top, cropWidth, cropHeight] = crop || [0, 0, width, height];
      if (![width, height, left, top, cropWidth, cropHeight, x, y, w].every(Number.isFinite) ||
          Math.min(width, height, cropWidth, cropHeight, w) <= 0 || left < 0 || top < 0 ||
          left + cropWidth > width || top + cropHeight > height) throw new Error("Invalid evidence image crop");
      const scale = w / cropWidth;
      const h = cropHeight * scale;
      // PptxGenJS 4 uses the original image dimensions plus a crop viewport.
      // Keep the original bytes in the package and derive height, never stretch.
      slide.addImage({ ...options, path: imagePath, x, y, w: width * scale, h: height * scale,
        sizing: { type: "crop", x: left * scale, y: top * scale, w, h } });
      return { w, h };
    },
    makeMotion: () => run("make_motion.py", [theme, "--out", path.join(assets, "motion-bg.gif")]),
    async writeDeck(presentation) {
      // Write and validate a sibling file before replacing an existing deliverable.
      const staging = path.join(path.dirname(output), `.${path.basename(output)}.${process.pid}.tmp.pptx`);
      const fs = require("node:fs");
      fs.mkdirSync(path.dirname(output), { recursive: true });
      try {
        await presentation.writeFile({ fileName: staging });
        run("fix_svg_fallbacks.py", [staging, "--assets", assets]);
        fs.renameSync(staging, output);
        console.log("written:", output);
      } finally {
        fs.rmSync(staging, { force: true });
      }
    },
  };
};
