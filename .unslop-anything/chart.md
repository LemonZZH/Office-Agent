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
- Color: Warm paper studio canvas `#FAF9F6`, crisp ink `#18181B`, studio deep teal `#255E57` (primary action & verified status), warm terracotta `#C26B3F` (secondary accent / warnings / HITL pause), hairline border `#E7E5E0` (`frontend/src/index.css`).
- Type: Native CJK editorial stack (`PingFang SC`, `Hiragino Sans GB`, `Noto Sans SC`, system-ui) + monospace (`JetBrains Mono`, `SF Mono`) for source code, tool traces, and token telemetry.
- Keep: Warm editorial paper canvas, studio teal/terracotta semantic pairing, and transparent Agent execution inspector.
- Style: none

## Accepted
- template-punctuation (WorkbenchPane.tsx slide pagination `下一页` + `<ChevronRight>`): Directional chevron paired with `上一页` for slide deck navigation, not decorative link arrow; accepted 2026-12-17.

## Off limits
- `.agents/skills/office-agent/`: Portable skill engine & CLI distribution invariants (covered by 86 regression tests).
