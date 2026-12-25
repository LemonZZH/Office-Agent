# Unslop Treatment Visit — Office-Agent Chatroom Studio (`frontend/src`)

- **Date**: 2026-12-17
- **Command**: `treat frontend/src` (`--platform web`)
- **Case**: Light (editorial warm-paper studio palette already well-defined; 107 detector hits concentrated in accessibility labels/clickable-divs, scattered `Sparkles`/`Wand2` icons, `uppercase tracking-wider` eyebrows, decorative pulse/status dots, `transition-all`/`animate-layout`, and missing `prefers-reduced-motion`).

## Summary of Findings Fixed (107 -> 0)

| Category | Rule | Before | After | Concrete Fix |
|---|---|---:|---:|---|
| Accessibility (`noticeable`) | `placeholder-label` | 19 | 0 | Added `htmlFor`/`id` and `aria-label` across `ChatPanel`, `MemoryDrawer`, `ProcessTimeline`, `SettingsModal`, `TemplateModal`. |
| Accessibility (`noticeable`) | `clickable-div` | 13 | 0 | Replaced 5 modal/drawer/lightbox backdrop `<div onClick>` + nested `stopPropagation` wrappers with `<div role="dialog" aria-modal="true">` + sibling `<button type="button" aria-label="关闭...">`; wrapped 3 clickable preview `<img>` elements in `WorkbenchPane` with accessible `<button>` elements. |
| Accessibility (`noticeable`) | `focus-removed` | 1 | 0 | Restored visible `focus-visible:outline-2 focus-visible:outline-[#255E57]` on composer `<textarea>` and modal inputs. |
| Copy (`noticeable`) | `oops-error` | 1 | 0 | Rewrote generic fallback error in `App.tsx` to actionable `'文档生成中断，请检查模型设置或网络连接后重试'`. |
| Looks generated (`minor`) | `sparkle-icon` | 18 | 0 | Replaced all `Sparkles`/`Wand2` icons with concrete domain icons (`SlidersHorizontal`, `Terminal`, `Pencil`, `BookmarkPlus`, `Palette`, `Brain`). |
| Looks generated (`minor`) | `tracked-caps-label` | 16 | 0 | Removed `uppercase tracking-wider`/`tracking-wide` on 16 micro eyebrow labels across `MemoryDrawer`, `ProcessTimeline`, `Sidebar`, `markdown.tsx`. |
| Looks generated (`minor`) | `status-dot` & `decorative-pulse` | 15 | 0 | Removed `animate-ping`/`animate-pulse-dot` decorative loops; replaced status dots with `PauseCircle`/`Loader2` icons, explicit text labels (`有产物`/`推演中`), and rectangular color swatches (`rounded-xs`) for template palettes. |
| Motion (`minor`) | `reduced-motion` | 9 | 0 | Added `@media (prefers-reduced-motion: reduce)` in `index.css` and `motion-reduce:animate-none` / `motion-reduce:transition-none` on animated elements. |
| Motion (`minor`) | `transition-all`, `animate-layout`, `hover-scale`, `glow-shadow` | 8 | 0 | Scoped transitions to explicit properties (`transition-colors`, `transition-transform` with `scaleX` on progress bars, `transition-opacity`), removed `hover:-translate-y-0.5` and terracotta glow shadow. |
| Looks generated (`minor`) | `template-punctuation` | 6 | 0 (1 waived) | Removed middle-dot chains and glued arrows (`查看源码 →`, `QA 报告 →`); accepted 1 directional pager chevron (`下一页` + `<ChevronRight>` in `WorkbenchPane.tsx`) in `.unslop-anything/chart.md`. |
| Typography (`minor`) | `default-font` | 1 | 0 | Replaced Inter-first stack with native CJK editorial stack (`PingFang SC`, `Hiragino Sans GB`, `Noto Sans SC`, system-ui). |

## Rewritten Copy
- `frontend/src/App.tsx`: `'生成过程中发生错误'` -> `'文档生成中断，请检查模型设置或网络连接后重试'`
- `frontend/src/components/ChatPanel.tsx`: `'支持 PDF · DOCX · XLSX · PPTX · Markdown · CSV · 参考配色图片'` -> `'支持 PDF、DOCX、XLSX、PPTX、Markdown、CSV 与参考配色图片'`; `'Live ReAct Agent · 源码透明 · 确定性 QA 质检'` -> `'Live ReAct Agent / 源码透明 / 确定性 QA 质检'`
- `frontend/src/components/InlineArtifactCard.tsx`: `'查看源码 →'` -> `'查看源码'`; `'QA 报告 →'` -> `'QA 报告'`
- `frontend/src/components/Sidebar.tsx`: `'PPT · Word · Excel 创作室'` -> `'PPT / Word / Excel 创作室'`
- `frontend/src/components/WorkbenchPane.tsx`: `'Slide X / Y · 支持键盘 ← / →'` -> `'Slide X / Y（键盘方向键切换）'`

## Wiring Check (`unslop-anything record --check`)
- **200 / 205 handlers preserved** (16/16 files intact).
- **5 intentionally removed handlers (accounted for)**: `onClick={(e) => e.stopPropagation()}` in `App.tsx`, `MemoryDrawer.tsx`, `SettingsModal.tsx`, `TemplateModal.tsx`, `WorkbenchPane.tsx` — removed because dialog content is now a sibling of the `<button>` backdrop rather than nested inside a clickable `<div>`, eliminating the need for event bubbling hacks.

## Verification & Not Checked
- `unslop-anything detect frontend/src --platform web --json`: **0 findings (exit code 0)**.
- `cd frontend && npx tsc --noEmit && npm run build`: **0 TypeScript errors**, built cleanly (`802ms`).
- **Not checked in this pass**: live runtime browser profiling, dark-mode theme variant (Studio intentionally ships a single warm-paper light theme per `chart.md`), and 200% browser zoom visual capture.
