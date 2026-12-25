# Chart

Stack: React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + FastAPI SSE Backend
Platforms: web
Visits: on

## Top tasks
1. Chat-driven PPTX / DOCX / XLSX creation with live ReAct process timeline, HITL outline review, and inline rendered preview (`ChatPanel.tsx`, `ProcessTimeline.tsx`, `InlineArtifactCard.tsx`).
2. Multi-turn targeted editing (`@Slide N` / `@Sheet`), template reuse / BYO `.pptx` theme extraction, version diff & rollback, and context/memory inspection (`WorkbenchPane.tsx`, `TemplateModal.tsx`, `MemoryDrawer.tsx`, `SettingsModal.tsx`).

## Users and context
Sales engineers, product managers, and Agent engineering learners working at a desktop browser (with mobile sidebar fallback) who inspect both generated Office documents and the underlying Agent reasoning, source files, and QA gates.

## Brand
- Single Source of Truth: `/DESIGN.md` and `frontend/src/index.css` `@theme` tokens (Cool Stone & Oxblood / 冷岩与勃艮第暗红).
- Color: Cool-stone gallery canvas `#FCFCFB`, pure white surface `#FFFFFF`, chrome toolbar `#F3F3F1`, subtle pill `#ECECE9`, drafting stage `#E6E6E2`; charcoal ink `#171616` / `#575353` / `#878282`; Oxblood brand accent `#7C2D36` (hover `#63222A`, tint `#F6ECEE`); print-grade format tri-palette (PPTX Terracotta `#A84426`, DOCX Slate `#2C4A6E`, XLSX Pine `#265C47`).
- Type: Native OS CJK editorial stack (`-apple-system`, `SF Pro Text`, `PingFang SC`, `Hiragino Sans GB`, `Noto Sans SC`) + monospace (`JetBrains Mono`, `SF Mono`) for source code, tool traces, and token telemetry.
- Keep: 94/4/2 editorial color restraint, ink-first primary buttons hovering to Oxblood, Keynote/Figma split desktop studio layout, and transparent Agent execution inspector.
- Style: none

## Accepted
- template-punctuation (WorkbenchPane.tsx slide pagination `下一页` + `<ChevronRight>`): Directional chevron paired with `上一页` for slide deck navigation, not decorative link arrow; accepted 2026-12-17.

## Off limits
- `.agents/skills/office-agent/`: Portable skill engine & CLI distribution invariants (covered by 86 regression tests).
