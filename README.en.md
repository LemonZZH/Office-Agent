# Office-Agent

**Turn real product material into professionally designed customer presentations.**

[中文](README.md) · [Product goal](docs/product-goal.md) · [Compatibility](docs/compatibility.md) · [Benchmark protocol](docs/benchmark.md) · [Contributing](CONTRIBUTING.md)

A portable Agent Skill for sales engineers and product owners. It connects decisions, capabilities, evidence, constraints and next steps, then produces editable PPTX, DOCX and XLSX artifacts with coherent design, source mapping and validation. PPT focuses on explainable presentations, DOCX on structured reports, and XLSX on formula-driven operating analysis.

`0.2.0-rc.1` is a release candidate. A copied skill directory is not evidence of successful execution in every client. Independent human preference results and native slideshow playback remain separate acceptance evidence.

## Public customer-solution cases

| Software | Industrial product | Professional service |
|---|---|---|
| [Grafana observability](examples/customer-solutions/grafana-observability/) | [Arduino Opta](examples/customer-solutions/arduino-opta/) | [AWS Well-Architected Review](examples/customer-solutions/aws-well-architected-review/) |

Each case contains a public official-source pack, a ten-slide editable deck, regenerable source, claim references, animation planning, notes and two documented revision rounds. Illustrative customer contexts and original diagrams are identified as such. No invented customer, ROI or performance result is used as evidence.

## What you get

- A customer decision narrative, rather than a copied product-document table of contents.
- Content-aware layout and six approachable palette options; one consistent background per deck is checked at build time, with explicit branding taking priority.
- Native animations that follow explanation order, with synchronized labels, units and containers and documented click points.
- Editable text, shapes, diagrams and data charts; source images remain images. The workspace supports continued natural-language revisions.
- Build, animation coverage, structural QA, rendering and visual review, with a hash-bound validation report.

DOCX workspaces use `document.json` for headings, tables, images, sources and revision history. XLSX workspaces use `workbook.json` for multiple sheets, formulas, charts, filters and frozen panes. LibreOffice is used for optional static rendering and spreadsheet recalculation.

Legacy reporting, pitch, premium and animation examples remain in [examples](examples/). They are build/design examples, not independent benchmark results.

## Install

The client needs local file access and command execution. One shared `SKILL.md` package is used across international and domestic clients. Adapters cover Codex, Claude Code, Cursor, Gemini CLI, OpenCode, ZCode, TRAE, Qoder and CodeBuddy; other clients can use a custom skills directory. Read the [compatibility evidence](docs/compatibility.md) before assuming client UI support.

```bash
git clone https://github.com/LemonZZH/Office-Agent.git
cd Office-Agent
python3 tools/office_agent.py install --client codex --scope project --project /path/to/project --with-deps
```

Change `--client` for your host, or use `--client generic --skills-dir /path/to/skills`. Existing installations are protected by default. `--with-deps` installs a private Python environment and Node dependencies inside the skill; it does not change global dependencies.

Requirements: Python 3.10+, Node 18+, Bash, LibreOffice, Poppler and usable CJK fonts. Noto Sans CJK SC / Noto Sans are the recommended portable defaults; fonts are installed separately and are not redistributed with the package.

```bash
# Ubuntu / Debian
sudo apt-get install libreoffice-impress poppler-utils fonts-noto-cjk fontconfig
# macOS
brew install --cask libreoffice
brew install poppler fontconfig
```

Windows execution depends on the client environment; use one consistent WSL environment for these tools where applicable. Native Windows/client UI verification is not inferred from file installation.

## Use

Ask your agent to use `office-agent` with the supplied material, audience and intended decision. Request an editable PPTX, structured DOCX report or formula-driven XLSX workbook, with source-qualified content and a full build/render/review. Continue with targeted revisions in the same workspace.

The installed skill also provides a CLI:

```bash
python3 <skill-root>/scripts/office_agent.py doctor --json
python3 <skill-root>/scripts/office_agent.py init /path/to/new-workspace --type pptx --scenario software
python3 <skill-root>/scripts/office_agent.py init /path/to/report-workspace --type docx
python3 <skill-root>/scripts/office_agent.py init /path/to/analysis-workspace --type xlsx
python3 <skill-root>/scripts/office_agent.py build /path/to/new-workspace --type auto --render
python3 <skill-root>/scripts/office_agent.py memory init /path/to/user-workspace
python3 <skill-root>/scripts/office_agent.py memory context /path/to/user-workspace --artifact-type pptx --scenario software --materialize
```

The three-slide initializer is a runnable demo, not a finished client proposal. Agents must plan from the actual input and update the source. Workspaces locate shared tools through `OFFICE_AGENT_SKILL_ROOT`, so they can live outside this repository. Set `PPT_FONT_DIR` for additional fonts.

Builds emit a matching PPTX, DOCX or XLSX and `.validation.json`; rendering optionally adds PDF/PNG. Structural QA, static rendering, formula recalculation, converted playback and native Office UI checks are distinct. `validate` preserves those records only when the artifact SHA-256 is unchanged. Untested layers remain `not_run`. Static previews do not play animations.

User memory stays in a workspace-local `memory/` directory and requires explicit authorization for long-term writes. Append-only `events.jsonl` records preferences, feedback, templates and deliveries. `context` ranks applicable choices by scope, provenance, confidence and time decay. `retract` removes a choice from future recommendations while preserving its history. Builds read a snapshot and do not silently mutate long-term memory.

## Development and evaluation

Local verification: 86 regression tests passed; all 14 public outputs / 134 slides passed the rebuild, motion, QA and background-consistency gates, and the archive installed, built and repackaged outside the checkout. See [validation](docs/validation.md) for scope and pending checks.

```bash
npm ci
python3 -m pip install -r requirements.txt
npm test
npm run verify:examples -- --render
npm run pack:skill
```

The skill archive excludes private decks, user memory, caches, dependencies and credentials. Installing dependencies needs package-registry access; model calls and optional asset retrieval depend on the chosen host configuration.

The [comparison protocol](docs/benchmark.md) records common inputs, budgets, models and interventions, anonymizes actual artifacts and requires at least three independent human reviewers. The target is a majority preference in at least two scenarios. Missing baselines or human reviews stay pending; model judgments do not count as human evidence.

[Validation](docs/validation.md) · [Architecture](docs/architecture.md) · [Security](SECURITY.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## License

Project code is [MIT](LICENSE). Dependencies, fonts, source documents and external media retain their respective terms. Original summaries and diagrams do not imply vendor affiliation or endorsement. Customer material stays in ignored private workspaces.
