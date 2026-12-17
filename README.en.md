# Office-Agent

**From real product material to professional, editable PPTX / DOCX / XLSX — shipped as a standalone chatroom Web Studio, a standard MCP server, and a portable Agent Skill, all sharing one deterministic Office engine.**

[中文](README.md) · [v0.5.0 Release Notes (zh)](docs/RELEASE_NOTES_v0.5.0.md) · [v0.4.0](docs/RELEASE_NOTES_v0.4.0.md) · [v0.3.0](docs/RELEASE_NOTES_v0.3.0.md) · [MCP Server guide](docs/mcp-server-guide.md) · [Eval report](benchmarks/reports/latest-eval.md) · [Agent architecture guide (zh)](docs/agent-architecture-guide.md) · [Token / compaction / memory guide (zh)](docs/context-memory-token-engineering.md) · [Product goal](docs/product-goal.md) · [Compatibility](docs/compatibility.md) · [Benchmark protocol](docs/benchmark.md) · [Contributing](CONTRIBUTING.md)

Built for sales engineers, product owners and AI-agent engineers. It turns documents, product capabilities and evidence into editable, traceable **PPTX, DOCX and XLSX** files that pass automated QA. PPT focuses on customer decision narratives and native animation, DOCX on structured reports with sources, and XLSX on formula-driven operating-analysis workbooks. Every output keeps a regenerable source workspace and provenance records.

`0.2.0-rc.1` is the public release-candidate line of the portable skill package. A copied skill directory is not evidence that every client runs it successfully; independent human blind reviews, competitor-preference results and native slideshow playback remain separate acceptance evidence, recorded as they actually happen.

---

## Three ways to use it (one shared deterministic Office engine)

### Mode 1: Office-Agent Chatroom Studio (standalone full-stack Web app)

No third-party IDE or closed host required. Run a complete **React 19 + FastAPI + SSE** chatroom workbench locally. It is **DeepSeek-first** (V3 / R1), switches to any OpenAI-compatible endpoint (OpenAI / Qwen / Kimi / Ollama / LM Studio) with three env vars, and **falls back to a zero-key Demo mode when no API key is set** — the same real ReAct tool calls, artifact builds, QA, local RAG and LibreOffice rendering still run.

- **Transparent ReAct stream (16 tools · 16 SSE event types)**: a 5-phase plan checklist, DeepSeek-R1 reasoning, 16 structured tool calls with timings (including local Hybrid BM25 RAG `search_uploaded_docs`; surgical patch tools `patch_pptx_slide` / `patch_docx_section` / `patch_xlsx_workbook`; and the cross-format `inspect_current_artifact`), automatic context-compaction cards, `visual_review` reports, the `approval_required` HITL breakpoint, and build / render progress.
- **Resumable production Agent state machine (v0.4.0)**:
  - **HITL outline approval (interrupt & resume)** — turn on "review outline first" (`require_outline_approval`) and the agent pauses after writing the outline. The checkpoint is persisted in SQLite (`pending_checkpoints`); edit, add or delete outline items inline in the chat via `OutlineApprovalCard`, then resume.
  - **Artifact versioning, semantic diff and one-click rollback** — every QA-passing build snapshots an immutable IR to `.versions/v{N}/`. The Workbench "Versions" tab lists versions, shows structured semantic diffs and performs non-destructive rollback (a rollback is itself a new version).
  - **Background-decoupled `RunManager` with `Last-Event-ID` resumable SSE** — agent runs live in their own background `asyncio.Task` with a monotonically increasing `id: <seq>` event buffer. Refresh the browser or switch sessions mid-run and the stream replays and reattaches without interrupting the build.
- **Production hardening (v0.5.0)**:
  - **Model-output JSON guardrails + retry/backoff** — tool-call arguments and JSON replies from the model are validated and repaired defensively, and transient provider errors (`429` / `5xx`) are retried with backoff instead of failing the run.
  - **True run cancellation + TTL** — the Stop button calls `POST /api/runs/{run_id}/cancel`, so the backend really stops the DeepSeek stream and LibreOffice work (instead of only closing the browser connection) and emits a `run_cancelled` SSE event; finished run buffers are kept for a 30-minute TTL and then reclaimed.
  - **`@Slide N` / `@Sheet: name` target pinning** — one click on a slide or sheet preview pins a removable target chip in the composer; the request carries a `pinned_target` so the agent revises only that slide or sheet.
  - **BYO corporate `.pptx` / reference-image theme extraction** — an uploaded `.pptx` (theme colors / fonts) or reference image gets an "extract as template" action (`POST /api/templates/from-file`) that turns it into a reusable custom template.
- **Unified three-format agent loop (PPTX + Word charts/diagrams + multi-sheet Excel with formula self-repair)**:
  - **PPTX** — a declarative Slide DSL with 10 geometry-verified layouts, `_fit_text` font auto-fit, 100% native OOXML animation coverage and single-slide, zero-rewrite revisions.
  - **Word with built-in high-DPI charts and diagrams** — pure Pillow + CJK fonts at 1600×920 (no new external dependencies): 5 chart types (`bar` / `horizontal_bar` / `line` / `pie` / `donut`) and 3 diagram types (`flow` / `architecture` / `matrix`), inheriting the template palette, auto-numbered as figures and embedded in the `.docx`.
  - **Excel multi-sheet modeling, cross-sheet formulas, multi-chart dashboards and recalc QA** — Dashboard + Detail + Assumptions sheets, double-underline `totals_row`, financial three-color fonts, conditional formatting and non-overlapping chart anchors. Each build is recalculated headlessly by LibreOffice, scanned cell by cell for 8 formula-error classes (`#REF!`, `#DIV/0!`, …) plus DFS circular-reference detection, and any finding flows back into the ReAct loop for the agent to repair and recheck.
- **Local Hybrid BM25 RAG + optional multi-agent Visual Critic**:
  - **Local bilingual RAG (`search_uploaded_docs`)** — stdlib-only CJK+EN tokenization and per-workspace indexes; measured **100.0% Top-1** accuracy and **67.4% fewer tokens** than full-text injection, with `<source_evidence>` isolation against prompt injection.
  - **Optional Visual Critic (`visual_review`)** — with no key it runs a `<100 ms` Pillow pixel-heuristic audit (blank pages, odd resolutions, crowded edges). Set `VISION_ENABLED=true` with any multimodal VLM (Qwen-VL / Gemini / GPT-4o / Ollama VLM) to enable an independent visual critic whose `verdict="revise"` triggers automatic rework.
- **Token economy and automatic context compaction**: a three-layer message layout aligned to DeepSeek's KV prefix cache (live `prompt_cache_hit_tokens` telemetry), tool-observation folding inside the ReAct loop, dynamic template / symmetric 16-tool schema trimming, three watermarks (`65%` soft trim / `82%` automatic structured compaction; measured **56.4%** reduction at the 12-turn red line), a 6-slot working-memory anchor and Pinned Ground Truth on disk, all observable in the `MemoryDrawer`.
- **Live preview + source workbench + 14 built-in templates**: carousel previews of really rendered PPTX slides, DOCX pages and interactive XLSX sheets / formulas inside the chat; expand source files and the `.validation.json` QA report on the right; re-skin or save custom templates by conversation.
- **Drag-and-drop multi-format uploads + two-layer anti-drift memory**: `.docx` / `.xlsx` / `.xlsm` / `.pptx` / `.pdf` / `.md` / `.txt` / `.csv` / `.json` and reference images (palette extraction). SQLite short-term window / compaction audit / token telemetry, plus retractable, scope-isolated, conflict-aware event-sourced long-term preference memory.

**Start Chatroom Studio**

Option A — one-command Docker Compose (recommended; bundles LibreOffice, Poppler, Noto CJK fonts and Node 22):

```bash
git clone https://github.com/LemonZZH/Office-Agent.git
cd Office-Agent
# Optional: add your DeepSeek key. Skip this and Studio runs in zero-key Demo mode.
cp .env.example .env   # then set DEEPSEEK_API_KEY=...
docker compose up --build
# Open http://127.0.0.1:8787
```

`./memory` (SQLite, settings, custom templates) and `./decks` (workspaces and generated files) are mounted from the host, so state survives rebuilds. Inside the container the server binds `STUDIO_HOST=0.0.0.0` regardless of what your `.env` says; the container exposes a `/api/health` healthcheck.

Option B — run from source in 3 steps:

```bash
# 1. Install core and Studio backend dependencies (Node + Python)
npm ci
python3 -m pip install -r requirements.txt -r backend/requirements.txt

# 2. Build the frontend (or use `npm run studio:dev:frontend` while developing)
npm run studio:build

# 3. Optional: configure a DeepSeek API key (skip it for zero-key Demo mode)
cp .env.example .env
# Set DEEPSEEK_API_KEY=... in .env, or configure it later in the UI ("Model settings", bottom-left)

# Start Studio and open http://127.0.0.1:8787
npm run studio:start
```

> To learn how to turn an Office tool into a real Agent project — the three-format symmetric loop, SSE protocol, 16 tools, HITL approval, version rollback, resumable RunManager, local RAG and the Visual Critic — read the **[Agent architecture guide (docs/agent-architecture-guide.md, Chinese)](docs/agent-architecture-guide.md)**.
>
> For token saving, automatic compaction, stable multi-turn memory, HITL resume and stream replay (with interview-style answers and measured eval data), read the **[Context compaction, memory stability and token economy guide (docs/context-memory-token-engineering.md, Chinese)](docs/context-memory-token-engineering.md)**.

#### Studio visual gallery

| Live ReAct chat & workbench | 14 tri-format template library | Studio welcome page |
|---|---|---|
| ![Studio live ReAct chat and workbench](docs/previews/studio/studio-chat-live.jpg) | ![14 visual templates](docs/previews/studio/studio-templates.jpg) | ![Studio welcome page](docs/previews/studio/studio-welcome.jpg) |

| Word executive report (built-in high-DPI bar chart + KPI table) | Word layered architecture diagram with source notes | Excel multi-sheet dashboard (cross-sheet green formulas + two charts) |
|---|---|---|
| ![Word bar chart and KPI table](docs/previews/studio/docx-chart-page.jpg) | ![Word layered architecture diagram](docs/previews/studio/docx-arch-page.jpg) | ![Excel multi-sheet formulas and two-chart dashboard](docs/previews/studio/xlsx-dashboard-page.jpg) |

### Mode 2: Standard MCP Server (`office-agent-mcp`)

A standard **JSON-RPC 2.0 `stdio` MCP server** with zero external MCP-SDK dependency ([`backend/mcp_server.py`](backend/mcp_server.py), `protocolVersion: 2024-11-05`). It exposes **15 MCP Tools** (templates, memory, file ingestion, bilingual BM25 RAG, three-format generation and surgical patching, re-skinning, inspection, QA builds and template saving) and **3 read-only MCP Resources** (`office-agent://templates`, `office-agent://memory/profile`, `office-agent://workspaces`) directly to MCP clients such as **Claude Code, Cursor, Codex and Antigravity**:

```bash
# Print the JSON Schema of all 15 MCP tools
python3 -m backend.mcp_server --list-tools

# Start the standard MCP stdio server
npm run studio:mcp
```

Ready-to-paste client JSON / TOML configs and the 15-tool parameter cheat sheet are in the **[MCP Server guide (docs/mcp-server-guide.md)](docs/mcp-server-guide.md)**.

### Mode 3: Portable Agent Skill & CLI

The core skill is a standard `SKILL.md` plus standalone scripts. Install it into **Codex, Claude Code, Cursor, Gemini CLI, OpenCode, ZCode, TRAE, Qoder, CodeBuddy** and similar hosts, or use it purely as a command-line build tool (see [Install](#install-into-agent-clients) and [Use and verify](#use-and-verify) below).

---

## Public customer-solution cases

| Software | Industrial product | Professional service |
|---|---|---|
| [Grafana observability](examples/customer-solutions/grafana-observability/) | [Arduino Opta](examples/customer-solutions/arduino-opta/) | [AWS Well-Architected Review](examples/customer-solutions/aws-well-architected-review/) |

Each case contains a public official-source pack, a ten-slide editable deck, regenerable source, claim references, animation planning, speaker notes and two documented revision rounds. Illustrative customer contexts and original diagrams are labeled as such. No invented customer, ROI or performance result is used as evidence.

## What you get

- **Customer decision narrative**: connects customer problem, product value, evidence, conditions and next steps instead of copying a product feature catalogue.
- **Content-driven design**: six approachable palettes; one background per deck, re-checked at build time for color or asset drift; layouts for image/text ratio, process and comparison follow the content. Explicit user branding and references take priority.
- **Animation that explains**: grouped entrances, process progression and comparison reveals, with click points synchronized to speaker notes. Transitions and decorative motion never substitute for content choreography.
- **Files you can keep working on**: native editable text, shapes, diagrams and data charts; screenshots remain images; the source workspace is rebuildable. Source limits and assumptions are recorded explicitly.
- **Real quality checks**: build, animation reference and coverage, layout heuristics, rendering and visual review run separately; the validation report carries file hashes.

## Three Office artifact types

| Artifact | Declarative IR and core engine | Surgical patching and deterministic QA | Typical use |
|---|---|---|---|
| **PPTX** | `deck-spec.json`, `outline.md`, `theme.js`, `build.js`, `anim.json` | `patch_pptx_slide`; background-drift check, 100% native animation coverage, `qa_check.py` geometry-overflow check | Customer proposals, launches, reviews, roadshows |
| **DOCX** | `document.json`, `build_docx.py`, `make_chart.py` (1600×920 charts) | `patch_docx_section` (edit sections / tables; insert 5 chart types and 3 diagram types at a precise spot); automatic figure numbering and structural validation | Structured proposals, chart-rich analysis reports, technical docs, minutes |
| **XLSX** | `workbook.json`, `build_xlsx.py` (multi-sheet + cross-sheet formulas + multi-chart) | `patch_xlsx_workbook` (add/remove sheets, edit formulas, add charts); LibreOffice recalculation, 8-class formula-error scan, DFS circular-reference detection and automatic self-repair | Multi-sheet operating dashboards, financial models, budgets, sales forecasts |

The DOCX engine (`make_chart.py`) renders high-DPI charts and diagrams without new dependencies and inherits the template palette, producing editable heading hierarchy, cover metadata, table of contents, KPI grids, tables, data charts and architecture / flow diagrams. XLSX supports multi-sheet modeling, financial three-color fonts, double-underline totals, conditional formatting, cross-sheet formulas and cross-sheet charts; when LibreOffice is available it recalculates headlessly for real formula-error scanning and static rendering. With `inspect_current_artifact`, all three formats can cooperate within one session (for example "Excel operating sheet → chart-rich Word analysis report / executive PPT").

Legacy reporting, pitch, premium, animation and friendly-style templates stay in [examples](examples/). They are build and style samples and are not presented as independent human evaluations.

## Install into Agent clients

The host must be able to read skills, read/write local files and run commands. The core is a plain `SKILL.md` and is not tied to any host or model. Adapters cover Codex, Claude Code, Cursor, Gemini CLI, OpenCode, ZCode, TRAE, Qoder and CodeBuddy, with a generic skills-directory entry for other agents. Read the [compatibility table](docs/compatibility.md) for exact directories, differences and verification levels.

```bash
git clone https://github.com/LemonZZH/Office-Agent.git
cd Office-Agent
python3 tools/office_agent.py install --client codex --scope project --project /path/to/your/project --with-deps
```

Change `--client` for your host, or use `--client generic --skills-dir /path/to/skills`. Existing installations are protected by default. `--with-deps` installs a private Python environment and Node dependencies inside the skill and never touches global dependencies. Run `--help` when unsure.

System requirements: Python ≥ 3.10, Node ≥ 18, Bash, LibreOffice, Poppler and usable CJK fonts (Noto Sans CJK SC / Noto Sans recommended). Fonts are installed separately and are not redistributed with the skill or in PPTX files. (The Docker image already contains all of these.)

```bash
# macOS
brew install --cask libreoffice
brew install poppler fontconfig
# Ubuntu / Debian
sudo apt-get install libreoffice-impress poppler-utils fonts-noto-cjk fontconfig
```

Windows execution scope is described in the compatibility table; with WSL, install the dependencies inside the same environment. Successfully copying files is not treated as proof that the native Windows workflow is verified.

## Use and verify

After installing, ask your agent:

> Use office-agent to turn this product material into a proposal for the customer's technical lead. First clarify what the customer must decide, keep key sources and conditions, generate a 10-slide editable PPT, plan explanatory animation, then fully build, render and check it. Mark assumptions when customer context is missing and do not invent outcome data.

Continue in the same workspace, e.g. "change only the deployment conditions on slide 5 and keep everything else" or "switch the whole deck to this brand color while keeping content and explanation order".

The CLI also works standalone. Replace `<skill-root>` with the installed `office-agent` directory:

```bash
python3 <skill-root>/scripts/office_agent.py doctor --json
python3 <skill-root>/scripts/office_agent.py init /path/to/new-workspace --type pptx --scenario software
python3 <skill-root>/scripts/office_agent.py init /path/to/report-workspace --type docx
python3 <skill-root>/scripts/office_agent.py init /path/to/analysis-workspace --type xlsx
python3 <skill-root>/scripts/office_agent.py build /path/to/new-workspace --type auto --render
python3 <skill-root>/scripts/office_agent.py validate /path/to/report.docx --type auto
python3 <skill-root>/scripts/office_agent.py memory init /path/to/user-workspace
python3 <skill-root>/scripts/office_agent.py memory context /path/to/user-workspace --artifact-type pptx --scenario software --materialize
```

The three-slide initializer is a runnable demo, not a finished client proposal; agents must read the material and rewrite brief, outline, theme, build and anim. New workspaces load shared resources from `OFFICE_AGENT_SKILL_ROOT` and may live anywhere. Set `PPT_FONT_DIR` for extra fonts.

Each build emits a matching `.pptx`, `.docx` or `.xlsx` plus a same-named `.validation.json`; rendering adds PDF/PNG on demand. Structural checks, static rendering, converted playback and native application UI are distinct evidence layers. `validate` preserves earlier records only when the artifact SHA-256 is unchanged; after a change the affected layers return to `not_run`. Static previews do not play native animation and do not equal Word / Excel client compatibility.

Memory is stored by default in the user workspace's `memory/` directory and long-term writes need explicit authorization. `events.jsonl` keeps append-only preference, feedback, template and delivery events; `context` generates current recommendations by scope, provenance, confidence and time decay; `retract` withdraws an old preference while preserving history. Builds read a preference snapshot and never silently mutate long-term memory.

## Development and public evaluation

Verification honesty: the last full measured baseline (v0.4.0) was `npm test` **122 / 122 passing** (86 core Office and distribution regressions + 36 Studio / context governance / three-format / Hybrid BM25 RAG / Visual Critic / MCP / HITL / versioning / resumable RunManager / Eval tests), a frontend TypeScript and production build with **0 errors** (`npx tsc --noEmit && npm run build`), and the `npm run eval:studio` suite (deterministic `--provider demo` baseline using the real compiler, LibreOffice rendering, QA, RAG and Pillow visual audit) at **6 / 6 (100.0%) PASS** — RAG 67.4% token saving, 56.4% reduction at the 12-turn compaction red line, 100.0% Excel `#DIV/0!` self-repair; `--provider live` runs it against the real DeepSeek API. v0.5.0 adds regression tests for the new guardrails, cancellation, pinning and theme extraction; the exact current totals are recorded in the [v0.5.0 Release Notes](docs/RELEASE_NOTES_v0.5.0.md) and `npm test` output rather than asserted here. GitHub Actions CI covers the full regression suite, out-of-repo portable-skill install checks, the Studio frontend build and the Eval gate. 14 public PPT outputs, one DOCX report and one XLSX analysis template are built and validated; Word / WPS native open, pagination or sheet switching, formula recalculation and exit were checked representatively on two Office samples; a standalone package built all three artifact types outside the repository. The Docker image was built and smoke-tested on one host (linux/arm64 via Docker Desktop on macOS): the container reached `healthy`, `/api/health` reported the toolchain (Node, pptxgenjs, LibreOffice, Poppler) ready, and the SPA was served; it has not been benchmarked across other host platforms or CPU architectures. See the [validation record](docs/validation.md) · [Word / Excel native validation](docs/office-native-validation.md) · [WPS native playback check](docs/wps-native-playback.md).

```bash
npm ci
python3 -m pip install -r requirements.txt
npm test
npm run eval:studio
npm run verify:examples -- --render
npm run pack:skill
```

The skill ZIP contains only the core skill, runtime manifest and license — no client workspaces, user memory, caches, dependency directories or credentials. First-time dependency installation still needs package-registry access; model services and optional online assets follow the selected host configuration.

The [comparison protocol](docs/benchmark.md) records common inputs, budgets, models and interventions, anonymizes real artifacts and requires at least three independent human reviewers; the target is majority preference in at least two scenarios. Missing baselines or human scores stay pending, model judgments do not count as human evidence, and no win-rate claims are made without them.

[v0.5.0 Release Notes](docs/RELEASE_NOTES_v0.5.0.md) · [v0.4.0](docs/RELEASE_NOTES_v0.4.0.md) · [v0.3.0](docs/RELEASE_NOTES_v0.3.0.md) · [MCP Server guide](docs/mcp-server-guide.md) · [Eval report](benchmarks/reports/latest-eval.md) · [Validation](docs/validation.md) · [Agent architecture guide](docs/agent-architecture-guide.md) · [Token / compaction / memory guide](docs/context-memory-token-engineering.md) · [Engine architecture](docs/architecture.md) · [DOCX example](examples/office-report/) · [XLSX example](examples/office-analysis/) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## License

Project code is [MIT](LICENSE). Dependencies, fonts, source documents and external media retain their respective terms. Public examples are original summaries and diagrams; product names do not imply official partnership or endorsement. Private material belongs in Git-ignored workspaces and never enters public examples.
