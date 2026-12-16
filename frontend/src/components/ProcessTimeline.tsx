import React, { useState } from 'react';
import {
  AlertTriangle,
  Archive,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Cpu,
  FileCode2,
  Layers,
  Loader2,
  ScanEye,
  Sparkles,
  Wrench,
  XCircle,
} from 'lucide-react';
import type {
  ArtifactProgress,
  ContextCompactedEvent,
  OutlinePreview,
  PlanStep,
  StructuredAnchor,
  ToolCallTrace,
  VisualReviewEvent,
} from '../types/studio';
import { ArtifactBadge } from './ArtifactBadge';

const TOOL_LABELS: Record<string, string> = {
  read_memory_context: '读取长期偏好记忆',
  list_templates: '检索内置与自定义模板',
  read_uploaded_file: '解析上传参考资料',
  search_uploaded_docs: 'RAG 检索参考文档切片',
  write_outline: '规划结构化内容大纲',
  inspect_current_artifact: '检查当前文档结构',
  generate_pptx_project: '生成 PPTX 工程源码',
  patch_pptx_slide: '单页精准修改 PPTX',
  generate_docx_project: '生成 DOCX 文档工程',
  patch_docx_section: '局部修改 Word 章节/插图',
  generate_xlsx_project: '生成 XLSX 表格模型',
  patch_xlsx_workbook: '增量修改 Excel 表/公式/图表',
  retheme_current_artifact: '切换主题与视觉模板',
  build_and_render_artifact: '编译、质检与高清渲染',
  save_current_as_template: '保存当前样式为模板',
  propose_memory_preference: '提炼长期风格偏好',
};

function hasAnchorContent(anchor?: StructuredAnchor | null): boolean {
  if (!anchor) return false;
  return Boolean(
    anchor.goal_and_audience ||
      anchor.artifact_state ||
      (anchor.locked_constraints && anchor.locked_constraints.length > 0) ||
      (anchor.verified_facts && anchor.verified_facts.length > 0) ||
      (anchor.pending_decisions && anchor.pending_decisions.length > 0) ||
      (anchor.rejected_directions && anchor.rejected_directions.length > 0),
  );
}

const STAGE_STEPS = [
  { key: 'composing', label: '编排源码' },
  { key: 'building', label: '构建文件' },
  { key: 'animating', label: '动画注入' },
  { key: 'qa', label: '确定性 QA' },
  { key: 'rendering', label: '高清渲染' },
];

interface ProcessTimelineProps {
  streaming?: boolean;
  model?: string;
  provider?: string;
  memoryApplied?: string[];
  contextCompacted?: ContextCompactedEvent | null;
  thinking?: string;
  plan?: PlanStep[];
  tools?: ToolCallTrace[];
  outline?: OutlinePreview | null;
  progress?: ArtifactProgress | null;
  visualReview?: VisualReviewEvent | null;
  durationMs?: number;
}

export const ProcessTimeline: React.FC<ProcessTimelineProps> = ({
  streaming,
  model,
  provider,
  memoryApplied,
  contextCompacted,
  thinking,
  plan,
  tools,
  outline,
  progress,
  visualReview,
  durationMs,
}) => {
  const hasAny =
    Boolean(contextCompacted) ||
    Boolean(thinking) ||
    (plan && plan.length > 0) ||
    (tools && tools.length > 0) ||
    Boolean(outline) ||
    Boolean(progress) ||
    Boolean(visualReview) ||
    (memoryApplied && memoryApplied.length > 0);

  const [expanded, setExpanded] = useState(true);
  const [compactionOpen, setCompactionOpen] = useState(false);
  const [thinkingOpen, setThinkingOpen] = useState(false);
  const [expandedToolIds, setExpandedToolIds] = useState<Record<string, boolean>>({});
  const [outlineOpen, setOutlineOpen] = useState(true);
  const [visualReviewOpen, setVisualReviewOpen] = useState(false);

  if (!hasAny && !streaming) return null;

  const toggleTool = (id: string) => {
    setExpandedToolIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const completedSteps = (plan ?? []).filter(
    (s) => s.status === 'done' || s.status === 'completed',
  ).length;
  const totalTools = tools?.length ?? 0;

  return (
    <div className="mb-3 overflow-hidden rounded-xl border border-[#E7E5E0] bg-white shadow-[0_1px_2px_rgba(24,24,27,0.03)] animate-studio-in">
      {/* Header Bar */}
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-3 bg-[#FAF9F6]/80 px-3.5 py-2.5 text-left transition-colors hover:bg-[#F4F2EC]/70"
      >
        <div className="flex min-w-0 items-center gap-2">
          {streaming ? (
            <span className="relative flex h-2.5 w-2.5 shrink-0">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#255E57]/60" />
              <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-[#255E57]" />
            </span>
          ) : (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#255E57]" />
          )}
          <span className="truncate text-xs font-semibold text-[#18181B]">
            {streaming ? 'Agent 执行工作流中...' : 'Agent 执行过程与工具追踪'}
          </span>
          {plan && plan.length > 0 && (
            <span className="rounded-full bg-[#EBF3F1] px-2 py-0.5 font-mono text-[10px] font-medium text-[#255E57]">
              {completedSteps}/{plan.length} 步骤
            </span>
          )}
          {totalTools > 0 && (
            <span className="hidden rounded-full bg-[#F4F2EC] px-2 py-0.5 font-mono text-[10px] text-[#52525B] sm:inline-flex">
              {totalTools} 次工具调用
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2 text-[11px] text-[#6B7280]">
          {model && (
            <span className="hidden items-center gap-1 rounded border border-[#E7E5E0] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#52525B] md:inline-flex">
              <Cpu className="h-2.5 w-2.5 text-[#255E57]" />
              {provider === 'demo' ? 'demo' : model}
            </span>
          )}
          {durationMs ? (
            <span className="font-mono text-[10px] text-[#6B7280]">
              {(durationMs / 1000).toFixed(1)}s
            </span>
          ) : null}
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 text-[#6B7280]" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-[#6B7280]" />
          )}
        </div>
      </button>

      {expanded && (
        <div className="space-y-3 border-t border-[#E7E5E0] p-3.5">
          {/* Inline Context Compaction Notice */}
          {contextCompacted && (
            <div className="overflow-hidden rounded-xl border border-[#E7C2AE]/80 bg-[#FBF1EB]/55">
              <button
                type="button"
                onClick={() => setCompactionOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors hover:bg-[#FBF1EB]/90"
              >
                <div className="flex min-w-0 flex-wrap items-center gap-1.5 text-[11.5px]">
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#C26B3F] px-2 py-0.5 text-[10px] font-semibold text-white">
                    <Archive className="h-2.5 w-2.5" />
                    {contextCompacted.trigger === 'manual' ? '手动压缩' : '自动上下文压缩'}
                  </span>
                  <span className="font-medium text-[#3F3F46]">
                    归档{' '}
                    <span className="font-mono font-semibold text-[#18181B]">
                      {contextCompacted.compacted_count}
                    </span>{' '}
                    条旧消息 · 释放{' '}
                    <span className="font-mono font-semibold text-[#255E57]">
                      {contextCompacted.tokens_saved.toLocaleString()}
                    </span>{' '}
                    tokens
                  </span>
                  {contextCompacted.tokens_before > 0 && (
                    <span className="hidden rounded bg-white/80 px-1.5 py-0.5 font-mono text-[10px] text-[#6B7280] ring-1 ring-[#E7C2AE]/60 sm:inline">
                      {contextCompacted.tokens_before.toLocaleString()} →{' '}
                      {contextCompacted.tokens_after.toLocaleString()}
                    </span>
                  )}
                </div>

                <span className="inline-flex shrink-0 items-center gap-1 text-[10.5px] font-medium text-[#B25429]">
                  {hasAnchorContent(contextCompacted.anchor) ? '6 槽锚点' : '详情'}
                  {compactionOpen ? (
                    <ChevronDown className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5" />
                  )}
                </span>
              </button>

              {compactionOpen && (
                <div className="space-y-2.5 border-t border-[#E7C2AE]/60 bg-white/95 p-3 text-xs">
                  {hasAnchorContent(contextCompacted.anchor) ? (
                    <>
                      <div className="grid gap-2 sm:grid-cols-2">
                        {contextCompacted.anchor?.goal_and_audience && (
                          <div className="rounded-lg border border-[#E7E5E0] bg-[#FAF9F6] p-2.5">
                            <div className="text-[10px] font-semibold uppercase tracking-wide text-[#6B7280]">
                              目标受众
                            </div>
                            <p className="mt-1 leading-relaxed text-[#27272A]">
                              {contextCompacted.anchor.goal_and_audience}
                            </p>
                          </div>
                        )}
                        {contextCompacted.anchor?.artifact_state && (
                          <div className="rounded-lg border border-[#E7E5E0] bg-[#FAF9F6] p-2.5">
                            <div className="text-[10px] font-semibold uppercase tracking-wide text-[#6B7280]">
                              产物状态
                            </div>
                            <p className="mt-1 leading-relaxed text-[#27272A]">
                              {contextCompacted.anchor.artifact_state}
                            </p>
                          </div>
                        )}
                      </div>

                      {contextCompacted.anchor?.locked_constraints &&
                        contextCompacted.anchor.locked_constraints.length > 0 && (
                          <div>
                            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[#255E57]">
                              锁定约束
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {contextCompacted.anchor.locked_constraints.map((item, idx) => (
                                <span
                                  key={idx}
                                  className="rounded-md bg-[#EBF3F1] px-2 py-0.5 text-[11px] font-medium text-[#1F4E48] ring-1 ring-[#C7DDD8]"
                                >
                                  {item}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}

                      {contextCompacted.anchor?.verified_facts &&
                        contextCompacted.anchor.verified_facts.length > 0 && (
                          <div>
                            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[#6B7280]">
                              已核验事实
                            </div>
                            <ul className="space-y-0.5 text-[11.5px] text-[#3F3F46]">
                              {contextCompacted.anchor.verified_facts.map((fact, idx) => (
                                <li key={idx} className="leading-relaxed">
                                  · {fact}
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                      {contextCompacted.anchor?.pending_decisions &&
                        contextCompacted.anchor.pending_decisions.length > 0 && (
                          <div>
                            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[#B45309]">
                              待决项
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {contextCompacted.anchor.pending_decisions.map((item, idx) => (
                                <span
                                  key={idx}
                                  className="rounded-md bg-[#FEF7EC] px-2 py-0.5 text-[11px] text-[#92400E] ring-1 ring-[#F3D5A5]"
                                >
                                  {item}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}

                      {contextCompacted.anchor?.rejected_directions &&
                        contextCompacted.anchor.rejected_directions.length > 0 && (
                          <div>
                            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[#B25429]">
                              已否决方向
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {contextCompacted.anchor.rejected_directions.map((item, idx) => (
                                <span
                                  key={idx}
                                  className="rounded-md bg-[#FBF1EB] px-2 py-0.5 text-[11px] font-medium text-[#B25429] ring-1 ring-[#E7C2AE]"
                                >
                                  {item}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                    </>
                  ) : (
                    <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-[#52525B]">
                      <span>保留近期 {contextCompacted.kept_count} 条原文消息</span>
                      <span>
                        压缩前 {contextCompacted.tokens_before.toLocaleString()} tok → 压缩后{' '}
                        {contextCompacted.tokens_after.toLocaleString()} tok
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Memory Applied Chips */}
          {memoryApplied && memoryApplied.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-[#E7E5E0]/80 bg-[#FAF9F6] px-2.5 py-1.5">
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#255E57]">
                <Sparkles className="h-3 w-3" />
                已应用长期记忆:
              </span>
              {memoryApplied.map((m, idx) => (
                <span
                  key={idx}
                  className="rounded-md bg-white px-1.5 py-0.5 text-[11px] text-[#3F3F46] ring-1 ring-[#E7E5E0]"
                >
                  {m}
                </span>
              ))}
            </div>
          )}

          {/* Plan Steps Checklist */}
          {plan && plan.length > 0 && (
            <div className="grid gap-1.5 sm:grid-cols-2">
              {plan.map((step) => {
                const isDone = step.status === 'done' || step.status === 'completed';
                const isRunning = step.status === 'in_progress' || step.status === 'running';
                const isErr = step.status === 'error' || step.status === 'failed';
                return (
                  <div
                    key={step.id}
                    className={`flex items-start gap-2 rounded-lg border px-2.5 py-1.5 text-xs transition-colors ${
                      isRunning
                        ? 'border-[#255E57]/40 bg-[#EBF3F1]/55 text-[#18181B]'
                        : isDone
                          ? 'border-[#E7E5E0]/80 bg-[#FAF9F6]/60 text-[#3F3F46]'
                          : isErr
                            ? 'border-red-200 bg-red-50/60 text-red-800'
                            : 'border-transparent bg-[#FAF9F6]/40 text-[#6B7280]'
                    }`}
                  >
                    <span className="mt-0.5 shrink-0">
                      {isDone ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#255E57]" />
                      ) : isRunning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#255E57]" />
                      ) : isErr ? (
                        <XCircle className="h-3.5 w-3.5 text-red-500" />
                      ) : (
                        <Circle className="h-3.5 w-3.5 text-[#D4D4D8]" />
                      )}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className={`font-medium ${isDone ? 'text-[#27272A]' : ''}`}>
                        {step.title}
                      </div>
                      {step.detail && (
                        <div className="truncate text-[11px] text-[#6B7280]">{step.detail}</div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Collapsible Reasoning / Thinking */}
          {thinking && (
            <div className="overflow-hidden rounded-lg border border-[#E7E5E0] bg-[#FAF9F6]">
              <button
                type="button"
                onClick={() => setThinkingOpen((v) => !v)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-xs font-medium text-[#52525B] hover:bg-[#F4F2EC]/80"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Brain className="h-3.5 w-3.5 text-[#C26B3F]" />
                  <span>思考过程 (Reasoning Trace)</span>
                  {streaming && !thinkingOpen && (
                    <span className="inline-block h-1.5 w-1.5 rounded-full bg-[#C26B3F] animate-pulse-dot" />
                  )}
                </span>
                <span className="inline-flex items-center gap-1 font-mono text-[10px] text-[#6B7280]">
                  {thinking.length} 字
                  {thinkingOpen || streaming ? (
                    <ChevronDown className="h-3 w-3" />
                  ) : (
                    <ChevronRight className="h-3 w-3" />
                  )}
                </span>
              </button>
              {(thinkingOpen || (streaming && thinking.length < 1800)) && (
                <div className="max-h-48 overflow-y-auto border-t border-[#E7E5E0] bg-white/70 px-3 py-2 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-[#52525B]">
                  {thinking}
                </div>
              )}
            </div>
          )}

          {/* Tool Calls List */}
          {tools && tools.length > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
                <Wrench className="h-3 w-3" />
                <span>ReAct 工具调用追踪</span>
              </div>
              <div className="space-y-1.5">
                {tools.map((tool) => {
                  const isOpen = Boolean(expandedToolIds[tool.tool_call_id]);
                  const friendlyLabel = tool.label || TOOL_LABELS[tool.name] || tool.name;
                  return (
                    <div
                      key={tool.tool_call_id}
                      className="overflow-hidden rounded-lg border border-[#E7E5E0] bg-[#FAF9F6]/50"
                    >
                      <button
                        type="button"
                        onClick={() => toggleTool(tool.tool_call_id)}
                        className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs transition-colors hover:bg-[#F4F2EC]/70"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          {tool.status === 'running' ? (
                            <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#255E57]" />
                          ) : tool.status === 'error' || tool.ok === false ? (
                            <XCircle className="h-3.5 w-3.5 shrink-0 text-red-500" />
                          ) : (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#255E57]" />
                          )}
                          <span className="font-medium text-[#18181B]">{friendlyLabel}</span>
                          <code className="hidden rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#6B7280] ring-1 ring-[#E7E5E0] sm:inline">
                            {tool.name}
                          </code>
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          {tool.summary && (
                            <span className="hidden max-w-[210px] truncate text-[11px] text-[#6B7280] md:inline">
                              {tool.summary}
                            </span>
                          )}
                          {typeof tool.duration_ms === 'number' && (
                            <span className="font-mono text-[10px] text-[#6B7280]">
                              {tool.duration_ms >= 1000
                                ? `${(tool.duration_ms / 1000).toFixed(1)}s`
                                : `${tool.duration_ms}ms`}
                            </span>
                          )}
                          {isOpen ? (
                            <ChevronDown className="h-3.5 w-3.5 text-[#6B7280]" />
                          ) : (
                            <ChevronRight className="h-3.5 w-3.5 text-[#6B7280]" />
                          )}
                        </div>
                      </button>

                      {isOpen && (
                        <div className="space-y-2 border-t border-[#E7E5E0] bg-white p-3 text-xs">
                          {tool.summary && (
                            <div className="rounded-md bg-[#EBF3F1]/60 px-2.5 py-1.5 text-[12px] text-[#1F4E48]">
                              {tool.summary}
                            </div>
                          )}
                          {tool.arguments && (
                            <div>
                              <div className="mb-1 font-mono text-[10px] uppercase text-[#6B7280]">
                                Arguments
                              </div>
                              <pre className="max-h-40 overflow-auto rounded-md bg-[#FAF9F6] p-2 font-mono text-[11px] text-[#27272A] ring-1 ring-[#E7E5E0]">
                                {typeof tool.arguments === 'string'
                                  ? tool.arguments
                                  : JSON.stringify(tool.arguments, null, 2)}
                              </pre>
                            </div>
                          )}
                          {tool.output !== undefined && tool.output !== null && (
                            <div>
                              <div className="mb-1 font-mono text-[10px] uppercase text-[#6B7280]">
                                Result Output
                              </div>
                              <pre className="max-h-44 overflow-auto rounded-md bg-[#FAF9F6] p-2 font-mono text-[11px] text-[#27272A] ring-1 ring-[#E7E5E0]">
                                {typeof tool.output === 'string'
                                  ? tool.output
                                  : JSON.stringify(tool.output, null, 2)}
                              </pre>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Live Outline Preview Blueprint */}
          {outline && outline.items && outline.items.length > 0 && (
            <div className="overflow-hidden rounded-xl border border-[#E7E5E0] bg-[#FAF9F6]/70">
              <button
                type="button"
                onClick={() => setOutlineOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors hover:bg-[#F4F2EC]/70"
              >
                <div className="flex min-w-0 items-center gap-2">
                  <Layers className="h-3.5 w-3.5 shrink-0 text-[#255E57]" />
                  <span className="truncate text-xs font-semibold text-[#18181B]">
                    结构大纲 · {outline.title}
                  </span>
                  <ArtifactBadge type={outline.artifact_type} />
                  {outline.template_name && (
                    <span className="hidden rounded bg-white px-1.5 py-0.5 text-[10px] text-[#52525B] ring-1 ring-[#E7E5E0] sm:inline">
                      {outline.template_name}
                    </span>
                  )}
                </div>
                <span className="flex shrink-0 items-center gap-1 font-mono text-[10px] text-[#6B7280]">
                  {outline.items.length} 项
                  {outlineOpen ? (
                    <ChevronDown className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5" />
                  )}
                </span>
              </button>

              {outlineOpen && (
                <div className="grid gap-2 border-t border-[#E7E5E0] bg-white p-3 sm:grid-cols-2">
                  {outline.items.map((item) => (
                    <div
                      key={`${item.index}-${item.title}`}
                      className="rounded-lg border border-[#E7E5E0]/90 bg-[#FAF9F6]/60 p-2.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-[#255E57] font-mono text-[10px] font-semibold text-white">
                            {String(item.index).padStart(2, '0')}
                          </span>
                          <span className="truncate text-xs font-semibold text-[#18181B]">
                            {item.title}
                          </span>
                        </div>
                        {item.layout && (
                          <span className="shrink-0 rounded bg-white px-1.5 py-0.5 font-mono text-[9.5px] text-[#6B7280] ring-1 ring-[#E7E5E0]">
                            {item.layout}
                          </span>
                        )}
                      </div>
                      {item.summary && (
                        <p className="mt-1.5 line-clamp-2 text-[11.5px] leading-relaxed text-[#52525B]">
                          {item.summary}
                        </p>
                      )}
                      {item.points && item.points.length > 0 && (
                        <ul className="mt-1.5 space-y-0.5 text-[11px] text-[#6B7280]">
                          {item.points.slice(0, 3).map((pt, pIdx) => (
                            <li key={pIdx} className="truncate">
                              · {pt}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Build / Render Progress Bar */}
          {progress && (streaming || progress.percent < 100) && (
            <div className="rounded-lg border border-[#255E57]/20 bg-[#EBF3F1]/45 p-3">
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1.5 font-medium text-[#1F4E48]">
                  <FileCode2 className="h-3.5 w-3.5" />
                  {progress.label}
                </span>
                <span className="font-mono text-[11px] font-semibold text-[#255E57]">
                  {Math.min(100, Math.max(0, Math.round(progress.percent)))}%
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#D7E6E3]">
                <div
                  className="h-full rounded-full bg-[#255E57] transition-all duration-300"
                  style={{ width: `${Math.min(100, Math.max(4, progress.percent))}%` }}
                />
              </div>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[10px]">
                {STAGE_STEPS.map((st, idx) => {
                  const stageOrder = STAGE_STEPS.findIndex((s) => s.key === progress.stage);
                  const active = st.key === progress.stage;
                  const passed = stageOrder > idx || progress.percent >= 100;
                  return (
                    <span
                      key={st.key}
                      className={`font-medium ${
                        active
                          ? 'text-[#255E57]'
                          : passed
                            ? 'text-[#3F6A5C]'
                            : 'text-[#9CA3AF]'
                      }`}
                    >
                      {passed ? '✓ ' : active ? '● ' : '○ '}
                      {st.label}
                    </span>
                  );
                })}
              </div>
            </div>
          )}

          {/* Visual Critic Inline Review Card */}
          {visualReview && (() => {
            const isRevise = visualReview.verdict === 'revise' || visualReview.status === 'revise';
            const isSkipped = visualReview.status === 'skipped';
            const issueCount = visualReview.issues?.length ?? 0;
            return (
              <div
                className={`overflow-hidden rounded-xl border ${
                  isSkipped
                    ? 'border-[#E7E5E0] bg-[#FAF9F6]/70'
                    : isRevise
                      ? 'border-[#E7C2AE]/85 bg-[#FBF1EB]/55'
                      : 'border-[#C7DDD8]/90 bg-[#EBF3F1]/45'
                }`}
              >
                <button
                  type="button"
                  onClick={() => setVisualReviewOpen((v) => !v)}
                  className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors ${
                    isSkipped
                      ? 'hover:bg-[#F4F2EC]/80'
                      : isRevise
                        ? 'hover:bg-[#FBF1EB]/90'
                        : 'hover:bg-[#EBF3F1]/80'
                  }`}
                >
                  <div className="flex min-w-0 flex-wrap items-center gap-1.5 text-[11.5px]">
                    <span className="inline-flex shrink-0 items-center gap-1 font-semibold text-[#18181B]">
                      <ScanEye
                        className={`h-3.5 w-3.5 ${
                          isSkipped
                            ? 'text-[#6B7280]'
                            : isRevise
                              ? 'text-[#C26B3F]'
                              : 'text-[#255E57]'
                        }`}
                      />
                      视觉审查官
                      <span className="hidden font-mono text-[10px] font-medium text-[#6B7280] sm:inline">
                        Visual Critic
                      </span>
                    </span>

                    <span
                      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        isSkipped
                          ? 'bg-[#E7E5E0] text-[#52525B]'
                          : isRevise
                            ? 'bg-[#C26B3F] text-white'
                            : 'bg-[#255E57] text-white'
                      }`}
                    >
                      {isSkipped ? '已跳过' : isRevise ? '建议返工微调' : '视觉通过'}
                    </span>

                    {!isSkipped && (
                      <span
                        className={`rounded-md bg-white/90 px-1.5 py-0.5 font-mono text-[10.5px] font-semibold ring-1 ${
                          isRevise
                            ? 'text-[#B25429] ring-[#E7C2AE]'
                            : 'text-[#1F4E48] ring-[#C7DDD8]'
                        }`}
                      >
                        {Number(visualReview.score).toFixed(1)} / 10
                      </span>
                    )}

                    <span className="rounded-md bg-white/80 px-1.5 py-0.5 text-[10px] font-medium text-[#52525B] ring-1 ring-[#E7E5E0]">
                      {visualReview.mode === 'vlm' ? 'VLM 多模态' : '本地启发式'}
                    </span>

                    {visualReview.pages_reviewed > 0 && (
                      <span className="font-mono text-[10.5px] text-[#6B7280]">
                        审阅 {visualReview.pages_reviewed} 页
                      </span>
                    )}
                  </div>

                  <span
                    className={`inline-flex shrink-0 items-center gap-1 text-[10.5px] font-medium ${
                      isRevise ? 'text-[#B25429]' : 'text-[#255E57]'
                    }`}
                  >
                    {issueCount > 0 ? `${issueCount} 项发现` : '详情'}
                    {visualReviewOpen ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                  </span>
                </button>

                {visualReview.summary && (
                  <div
                    className={`border-t px-3 py-1.5 text-[11.5px] leading-relaxed text-[#3F3F46] ${
                      isSkipped
                        ? 'border-[#E7E5E0]/70 bg-white/70'
                        : isRevise
                          ? 'border-[#E7C2AE]/50 bg-white/75'
                          : 'border-[#C7DDD8]/55 bg-white/75'
                    }`}
                  >
                    {visualReview.summary}
                  </div>
                )}

                {visualReviewOpen && (
                  <div
                    className={`space-y-2 border-t bg-white/95 p-3 text-xs ${
                      isSkipped
                        ? 'border-[#E7E5E0]/70'
                        : isRevise
                          ? 'border-[#E7C2AE]/60'
                          : 'border-[#C7DDD8]/60'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#6B7280]">
                      <span>
                        审片引擎:{' '}
                        <code className="rounded bg-[#FAF9F6] px-1.5 py-0.5 font-mono text-[10.5px] text-[#3F3F46] ring-1 ring-[#E7E5E0]">
                          {visualReview.reviewer_model}
                        </code>
                      </span>
                      <span className="font-mono text-[10.5px]">
                        共检出 {issueCount} 项视觉问题
                      </span>
                    </div>

                    {issueCount > 0 ? (
                      <div className="space-y-1.5">
                        {visualReview.issues.map((issue, idx) => {
                          const sevClass =
                            issue.severity === 'high'
                              ? 'bg-[#FBF1EB] text-[#B25429] ring-[#E7C2AE]'
                              : issue.severity === 'medium'
                                ? 'bg-[#FEF7EC] text-[#92400E] ring-[#F3D5A5]'
                                : 'bg-[#F4F2EC] text-[#52525B] ring-[#E7E5E0]';
                          const sevLabel =
                            issue.severity === 'high'
                              ? 'high'
                              : issue.severity === 'medium'
                                ? 'medium'
                                : 'low';
                          return (
                            <div
                              key={`${issue.page}-${issue.category}-${idx}`}
                              className="rounded-lg border border-[#E7E5E0] bg-[#FAF9F6]/70 px-2.5 py-2"
                            >
                              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                <AlertTriangle
                                  className={`h-3 w-3 shrink-0 ${
                                    issue.severity === 'high'
                                      ? 'text-[#C26B3F]'
                                      : issue.severity === 'medium'
                                        ? 'text-[#D97706]'
                                        : 'text-[#6B7280]'
                                  }`}
                                />
                                <span className="font-mono font-semibold text-[#18181B]">
                                  第 {issue.page} 页
                                </span>
                                <span className="text-[#9CA3AF]">·</span>
                                <span
                                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase ring-1 ${sevClass}`}
                                >
                                  {sevLabel}
                                </span>
                                {issue.category && (
                                  <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#6B7280] ring-1 ring-[#E7E5E0]">
                                    {issue.category}
                                  </span>
                                )}
                              </div>
                              <p className="mt-1 text-[11.5px] leading-relaxed text-[#27272A]">
                                {issue.description}
                              </p>
                              {issue.suggested_action && (
                                <p className="mt-1 text-[11px] leading-relaxed text-[#255E57]">
                                  建议修复：{issue.suggested_action}
                                </p>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="rounded-lg border border-[#C7DDD8]/70 bg-[#EBF3F1]/40 px-2.5 py-2 text-[11.5px] text-[#1F4E48]">
                        未检出明显空白页、边缘溢出或视觉排版缺陷。
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })()}
        </div>
      )}
    </div>
  );
};
