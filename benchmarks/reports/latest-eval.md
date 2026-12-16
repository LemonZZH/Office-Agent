# Office-Agent Studio — Automated Agent Evaluation Report

> **Evaluation Mode**: **DEMO BASELINE (`--provider demo`)**  
> **Generated At**: `2026-12-16T18:10:38Z`  
> **Note**: Local Deterministic Demo Baseline (`--provider demo`, zero external API key; real PPTX/DOCX/XLSX compilers, LibreOffice rendering, QA gates, BM25 RAG & Pillow visual audit)

## Aggregate Scorecard

| Metric | Value | Notes |
| :--- | :---: | :--- |
| **Overall Pass Rate** | **6/6 (100.0%)** | All isolated E2E tasks in temporary workspaces |
| **First-Pass QA Rate** | **100.0%** | Structure, chart/diagram, motion & formula gates |
| **Formula Self-Repair Rate** | **100.0%** | Injected `#DIV/0!` caught by QA & repaired via `patch_xlsx_workbook` |
| **Local Hybrid RAG Top-1 Accuracy** | **100.0%** | Bilingual CJK+EN BM25 over multi-section enterprise whitepaper |
| **RAG Token Reduction (vs Full-Doc)** | **67.4%** | Top-2 evidence chunks vs full-document injection |
| **Auto-Compaction Token Reduction** | **56.4%** | 12-turn Red-Zone (≥82%) compaction with 6-slot anchor fidelity |
| **Average Task Latency** | **13937 ms** | Total suite runtime: `83639 ms` |
| **Prompt / Cache-Hit Tokens** | **72783 / 39587 (54.4%)** | 3-layer prefix-cache-aligned prompt telemetry |

## Per-Task Verification Breakdown

| # | Task ID | Scenario | Status | Latency | Verified Result |
| :-: | :--- | :--- | :-: | --: | :--- |
| 1 | `pptx_executive_build` | 7页战略汇报 PPTX 全链路构建 + 视觉审查 | **PASS** | 23515 ms | 7 页 PPTX · 7 张 PNG · QA=passed · Visual=9.5/10 (pass) |
| 2 | `pptx_surgical_patch` | 单页外科手术式 PPTX 局部改稿（零重写） | **PASS** | 49632 ms | patch_pptx_slide 精准更新第 2 页 · 其余 6 页与 theme.js 零改动 · QA=passed |
| 3 | `docx_chart_and_diagram` | Word 技术方案（内嵌高清图表 + 架构图 + 渲染） | **PASS** | 3084 ms | inline_shapes=2 · charts=1 · diagrams=1 · 4 页 PNG 渲染 · QA=passed |
| 4 | `xlsx_multi_sheet_and_self_repair` | 3表联动 Excel 公式模型 + #DIV/0! 缺陷拦截与自修复 | **PASS** | 7323 ms | 4 表 · 2 图表 · 成功拦截 #DIV/0! 并通过 patch_xlsx_workbook 恢复 structure=passed |
| 5 | `long_doc_rag_retrieval` | 长文档双语 Hybrid BM25 RAG 精准检索与省 Token 评测 | **PASS** | 18 ms | Top-1 精度 3/3 (100%) · 切片数 11 · 对比全文注入节省 67.4% Token |
| 6 | `multi_turn_auto_compaction` | 12轮超82%红线自动压缩 + 6槽位锚点保真评测 | **PASS** | 48 ms | 触发红线压缩（2260 → 986 tokens，降幅 56.4%）· 保留 6 条锁定约束 / 2 条否决方向 / 4 条核实数据 |

## Check-Level Details

### `pptx_executive_build` — 7页战略汇报 PPTX 全链路构建 + 视觉审查
- [x] `artifact_ready`
- [x] `qa_passed`
- [x] `slide_count_ge_6`
- [x] `png_rendered`
- [x] `motion_present`
- [x] `visual_audit_passed`

### `pptx_surgical_patch` — 单页外科手术式 PPTX 局部改稿（零重写）
- [x] `used_patch_pptx_slide`
- [x] `avoided_full_rewrite`
- [x] `slide2_updated`
- [x] `untouched_slides_preserved`
- [x] `theme_byte_identical`
- [x] `qa_passed`

### `docx_chart_and_diagram` — Word 技术方案（内嵌高清图表 + 架构图 + 渲染）
- [x] `artifact_ready`
- [x] `qa_passed`
- [x] `inline_shapes_ge_2`
- [x] `charts_ge_1`
- [x] `diagrams_ge_1`
- [x] `png_pages_rendered`

### `xlsx_multi_sheet_and_self_repair` — 3表联动 Excel 公式模型 + #DIV/0! 缺陷拦截与自修复
- [x] `initial_3sheet_build_passed`
- [x] `qa_caught_div0_defect`
- [x] `patch_xlsx_repaired_to_passed`

### `long_doc_rag_retrieval` — 长文档双语 Hybrid BM25 RAG 精准检索与省 Token 评测
- [x] `doc_chars_ge_3500`
- [x] `indexed_multiple_chunks`
- [x] `top1_accuracy_100pct`
- [x] `token_reduction_gt_50pct`

### `multi_turn_auto_compaction` — 12轮超82%红线自动压缩 + 6槽位锚点保真评测
- [x] `entered_red_zone_ge_82pct`
- [x] `auto_compaction_fired`
- [x] `preserved_locked_constraints`
- [x] `preserved_rejected_directions`
- [x] `preserved_verified_facts`
- [x] `reduced_context_tokens`

## Reproducing This Benchmark

```bash
# Zero-API-key deterministic pipeline baseline (real compilers, LibreOffice render, QA & RAG):
python3 benchmarks/run_studio_eval.py --provider demo

# Live LLM evaluation (uses configured DeepSeek / OpenAI-compatible API key in isolated temp workspaces):
python3 benchmarks/run_studio_eval.py --provider live
```
