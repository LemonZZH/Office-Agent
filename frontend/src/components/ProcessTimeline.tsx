import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  Brain,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Loader2,
  PauseCircle,
  Play,
  Plus,
  ScanEye,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import type {
  ApprovalRequiredEvent,
  ArtifactProgress,
  ContextCompactedEvent,
  OutlineItem,
  OutlinePreview,
  PlanStep,
  StructuredAnchor,
  ToolCallTrace,
  VisualReviewEvent,
} from '../types/studio';
import { ArtifactBadge } from './ArtifactBadge';

const TOOL_LABELS: Record<string, string> = {
  read_memory_context: '读取长期偏好记忆',
  list_templates: '检索设计模板',
  read_uploaded_file: '解析参考资料',
  search_uploaded_docs: '检索参考文档切片',
  write_outline: '规划内容大纲',
  inspect_current_artifact: '检查当前文档结构',
  generate_pptx_project: '编写 PPTX 工程源码',
  patch_pptx_slide: '局部修改 PPTX 单页',
  generate_docx_project: '编写 DOCX 文档工程',
  patch_docx_section: '局部修改 Word 章节',
  generate_xlsx_project: '编写 XLSX 表格模型',
  patch_xlsx_workbook: '增量修改 Excel 公式与图表',
  retheme_current_artifact: '切换视觉模板',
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
  { key: 'building', label: '编译' },
  { key: 'animating', label: '动效' },
  { key: 'qa', label: 'QA' },
  { key: 'rendering', label: '渲染' },
];

interface EditableOutlineRow extends OutlineItem {
  _uid: string;
}

function toEditableRows(items: OutlineItem[]): EditableOutlineRow[] {
  return items.map((item, idx) => ({
    ...item,
    index: idx + 1,
    summary: item.summary ?? '',
    _uid: `${idx}-${item.title}-${Math.random().toString(36).slice(2, 7)}`,
  }));
}

interface OutlineApprovalCardProps {
  approval: ApprovalRequiredEvent;
  status: 'pending' | 'submitting' | 'approved' | 'cancelled';
  onResume: (
    runId: string,
    approved: boolean,
    editedOutline?: OutlinePreview,
    feedback?: string,
  ) => void;
}

const OutlineApprovalCard: React.FC<OutlineApprovalCardProps> = ({
  approval,
  status,
  onResume,
}) => {
  const [title, setTitle] = useState(approval.outline.title || '内容大纲');
  const [rows, setRows] = useState<EditableOutlineRow[]>(() =>
    toEditableRows(approval.outline.items ?? []),
  );
  const [feedback, setFeedback] = useState('');

  useEffect(() => {
    setTitle(approval.outline.title || '内容大纲');
    setRows(toEditableRows(approval.outline.items ?? []));
    setFeedback('');
  }, [approval.run_id, approval.checkpoint_id]);

  if (status === 'approved') {
    return (
      <div className="flex items-center justify-between gap-2 py-1.5 text-[12px] text-[#1F5C52]">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <CheckCircle2 className="h-3.5 w-3.5" />
          大纲已确认，已继续编译生成
        </span>
        <span className="font-mono text-[11px] tabular-nums text-[#66635E]">
          {rows.length || approval.outline.items.length} 项
        </span>
      </div>
    );
  }

  if (status === 'cancelled') {
    return (
      <div className="flex items-center gap-1.5 py-1.5 text-[12px] text-[#848079]">
        <XCircle className="h-3.5 w-3.5" />
        <span>已取消本次大纲确认，任务已中止。</span>
      </div>
    );
  }

  const isSubmitting = status === 'submitting';

  const handleUpdateRow = (uid: string, patch: Partial<Pick<EditableOutlineRow, 'title' | 'summary'>>) => {
    setRows((prev) => prev.map((r) => (r._uid === uid ? { ...r, ...patch } : r)));
  };

  const handleDeleteRow = (uid: string) => {
    setRows((prev) =>
      prev.length <= 1
        ? prev
        : prev
            .filter((r) => r._uid !== uid)
            .map((r, idx) => ({ ...r, index: idx + 1 })),
    );
  };

  const handleAddRow = () => {
    setRows((prev) => [
      ...prev,
      {
        _uid: `new-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        index: prev.length + 1,
        title: '',
        summary: '',
      },
    ]);
  };

  const buildEditedOutline = (): OutlinePreview => {
    const cleanedItems: OutlineItem[] = rows.map((r, idx) => ({
      index: idx + 1,
      title: r.title.trim() || `第 ${idx + 1} 节`,
      summary: r.summary?.trim() ?? '',
      ...(r.layout ? { layout: r.layout } : {}),
      ...(r.points && r.points.length > 0 ? { points: r.points } : {}),
    }));
    return {
      title: title.trim() || approval.outline.title || '内容大纲',
      artifact_type: approval.outline.artifact_type || approval.artifact_type,
      template_name: approval.outline.template_name,
      items: cleanedItems,
    };
  };

  return (
    <div className="my-2 overflow-hidden rounded-2xl bg-white shadow-[0_2px_12px_-3px_rgba(20,19,17,0.08),0_0_0_1px_rgba(184,90,44,0.28)]">
      {/* Calm Editorial Worksheet Header (No Gradient) */}
      <div className="border-b border-black/[0.07] bg-[#FBF8F4] px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <PauseCircle className="h-4 w-4 shrink-0 text-[#B85A2C]" />
            <span className="text-[13px] font-semibold text-[#141413]">
              等待大纲确认（HITL 断点暂停）
            </span>
            <ArtifactBadge type={approval.artifact_type || approval.outline.artifact_type} />
          </div>
          <span className="font-mono text-[11px] tabular-nums text-[#66635E]">
            {rows.length} 项可编辑
          </span>
        </div>
        <p className="mt-1 text-[12px] leading-relaxed text-[#66635E]">
          {approval.message ||
            '可直接修改标题、摘要或增删页面，确认后继续编译与高清渲染。'}
        </p>
      </div>

      {/* Editable Worksheet Body */}
      <div className="space-y-3 p-4">
        <div className="flex items-center gap-2.5">
          <label htmlFor={`approval-title-${approval.run_id}`} className="shrink-0 text-[12px] font-medium text-[#5C5954]">
            总标题
          </label>
          <input
            id={`approval-title-${approval.run_id}`}
            aria-label="文档总标题"
            type="text"
            value={title}
            disabled={isSubmitting}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="输入文档或演示文稿总标题..."
            className="min-w-0 flex-1 rounded-lg border border-black/[0.1] bg-[#FCFBFA] px-3 py-1.5 text-[13px] font-medium text-[#141413] transition-colors focus:border-[#141413] focus:bg-white focus-visible:outline-2 focus-visible:outline-[#1F5C52] disabled:opacity-60"
          />
        </div>

        {/* Hairline-separated editable rows */}
        <div className="divide-y divide-black/[0.07] rounded-xl border border-black/[0.08] bg-[#FCFBFA]">
          {rows.map((row, idx) => (
            <div key={row._uid} className="p-2.5 transition-colors focus-within:bg-white">
              <div className="flex items-center gap-2">
                <span className="w-5 shrink-0 font-mono text-[11px] font-medium tabular-nums text-[#848079]">
                  {String(idx + 1).padStart(2, '0')}
                </span>
                <input
                  type="text"
                  aria-label={`第 ${idx + 1} 项标题`}
                  value={row.title}
                  disabled={isSubmitting}
                  onChange={(e) => handleUpdateRow(row._uid, { title: e.target.value })}
                  placeholder={`第 ${idx + 1} 页/节标题...`}
                  className="min-w-0 flex-1 rounded bg-transparent px-1.5 py-0.5 text-[13px] font-medium text-[#141413] focus:bg-black/[0.03] focus-visible:outline-2 focus-visible:outline-[#1F5C52] disabled:opacity-60"
                />
                {row.layout && (
                  <span className="hidden shrink-0 font-mono text-[10.5px] text-[#848079] sm:inline">
                    {row.layout}
                  </span>
                )}
                <button
                  type="button"
                  disabled={isSubmitting || rows.length <= 1}
                  onClick={() => handleDeleteRow(row._uid)}
                  title={rows.length <= 1 ? '至少保留 1 项' : '删除此条目'}
                  aria-label={`删除第 ${idx + 1} 项`}
                  className="shrink-0 rounded p-1 text-[#848079] transition-colors hover:bg-red-50 hover:text-red-600 disabled:opacity-30"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="mt-1 pl-7">
                <textarea
                  rows={2}
                  aria-label={`第 ${idx + 1} 项内容摘要`}
                  value={row.summary ?? ''}
                  disabled={isSubmitting}
                  onChange={(e) => handleUpdateRow(row._uid, { summary: e.target.value })}
                  placeholder="核心内容摘要、关键数据或排版要点..."
                  className="w-full resize-none rounded bg-transparent px-1.5 py-0.5 text-[12px] leading-relaxed text-[#5C5954] focus:bg-black/[0.03] focus-visible:outline-2 focus-visible:outline-[#1F5C52] disabled:opacity-60"
                />
              </div>
            </div>
          ))}
        </div>

        <button
          type="button"
          disabled={isSubmitting}
          onClick={handleAddRow}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-black/[0.15] py-1.5 text-[12px] font-medium text-[#5C5954] transition-colors hover:border-black/30 hover:text-[#141413] disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          新增一页 / 一节
        </button>

        <input
          type="text"
          aria-label="补充修改备注"
          value={feedback}
          disabled={isSubmitting}
          onChange={(e) => setFeedback(e.target.value)}
          placeholder="补充修改备注（可选），例如：第 3 页增加竞品对比数据..."
          className="w-full rounded-lg border border-black/[0.09] bg-[#FCFBFA] px-3 py-1.5 text-[12.5px] text-[#141413] placeholder:text-[#9A958D] focus:border-[#141413] focus:bg-white focus-visible:outline-2 focus-visible:outline-[#1F5C52] disabled:opacity-60"
        />

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => onResume(approval.run_id, false, undefined, feedback.trim() || undefined)}
            className="inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-medium text-[#5C5954] transition-colors hover:bg-black/[0.05] hover:text-[#141413] disabled:opacity-50"
          >
            <X className="h-3.5 w-3.5" />
            取消
          </button>
          <button
            type="button"
            disabled={isSubmitting || rows.length === 0}
            onClick={() =>
              onResume(approval.run_id, true, buildEditedOutline(), feedback.trim() || undefined)
            }
            className="press-tactile inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3.5 py-1.5 text-[12.5px] font-medium text-white hover:bg-[#2B2A28] disabled:opacity-60"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                正在提交...
              </>
            ) : (
              <>
                <Play className="h-3 w-3 fill-current" />
                确认大纲并继续生成
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
};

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
  approvalRequired?: ApprovalRequiredEvent | null;
  approvalStatus?: 'pending' | 'submitting' | 'approved' | 'cancelled';
  onResumeApproval?: (
    runId: string,
    approved: boolean,
    editedOutline?: OutlinePreview,
    feedback?: string,
  ) => void;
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
  approvalRequired,
  approvalStatus,
  onResumeApproval,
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
    Boolean(approvalRequired) ||
    Boolean(progress) ||
    Boolean(visualReview) ||
    (memoryApplied && memoryApplied.length > 0);

  const effectiveApprovalStatus = approvalStatus ?? (approvalRequired ? 'pending' : undefined);
  const isAwaitingApproval = Boolean(approvalRequired && effectiveApprovalStatus === 'pending');

  // Quiet by default once finished; expanded while streaming or awaiting HITL approval
  const [expanded, setExpanded] = useState(Boolean(streaming || isAwaitingApproval));
  const [compactionOpen, setCompactionOpen] = useState(false);
  const [thinkingOpen, setThinkingOpen] = useState(false);
  const [expandedToolIds, setExpandedToolIds] = useState<Record<string, boolean>>({});
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [visualReviewOpen, setVisualReviewOpen] = useState(false);

  useEffect(() => {
    if (streaming || isAwaitingApproval) {
      setExpanded(true);
    }
  }, [streaming, isAwaitingApproval]);

  if (!hasAny && !streaming) return null;

  const toggleTool = (id: string) => {
    setExpandedToolIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const completedSteps = (plan ?? []).filter(
    (s) => s.status === 'done' || s.status === 'completed',
  ).length;
  const totalTools = tools?.length ?? 0;

  return (
    <div className="mb-4">
      {/* Quiet Single-Line Trace Trigger — Zero Outer Card Box */}
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="group inline-flex max-w-full items-center gap-2 rounded-lg py-1 pr-2 text-left text-[12px] text-[#66635E] transition-colors hover:text-[#141413]"
      >
        {isAwaitingApproval ? (
          <PauseCircle className="h-3.5 w-3.5 shrink-0 text-[#B85A2C]" />
        ) : streaming ? (
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-[#1F5C52] motion-reduce:animate-none" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#1F5C52]" />
        )}

        <span className="truncate font-medium text-[#272624]">
          {isAwaitingApproval
            ? '等待大纲确认'
            : streaming
              ? '执行中'
              : '执行记录'}
        </span>

        {plan && plan.length > 0 && (
          <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#848079]">
            {completedSteps}/{plan.length} 步骤
          </span>
        )}
        {totalTools > 0 && (
          <span className="hidden shrink-0 font-mono text-[11px] tabular-nums text-[#848079] sm:inline">
            · {totalTools} 次调用
          </span>
        )}
        {visualReview && visualReview.status !== 'skipped' && (
          <span className="hidden shrink-0 font-mono text-[11px] tabular-nums text-[#1F5C52] sm:inline">
            · 审片 {Number(visualReview.score).toFixed(1)}/10
          </span>
        )}
        {durationMs ? (
          <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#848079]">
            · {(durationMs / 1000).toFixed(1)}s
          </span>
        ) : null}
        {model && (
          <span className="hidden truncate font-mono text-[10.5px] text-[#9A958D] md:inline">
            ({provider === 'demo' ? 'demo' : model})
          </span>
        )}
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-[#848079]" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-[#848079]" />
        )}
      </button>

      {/* HITL Outline Approval stays visible even if trace is collapsed */}
      {approvalRequired && effectiveApprovalStatus && onResumeApproval && (
        <OutlineApprovalCard
          approval={approvalRequired}
          status={effectiveApprovalStatus}
          onResume={onResumeApproval}
        />
      )}

      {/* Flat Hairline Vertical Rail (Zero Nested Boxes) */}
      {expanded && (
        <div className="mt-1.5 ml-[6px] space-y-2.5 border-l border-black/[0.1] pl-4 text-[12px]">
          {/* Context Compaction Notice */}
          {contextCompacted && (
            <div>
              <button
                type="button"
                onClick={() => setCompactionOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 py-0.5 text-left text-[#5C5954] hover:text-[#141413]"
              >
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Archive className="h-3.5 w-3.5 shrink-0 text-[#B85A2C]" />
                  <span className="font-medium text-[#141413]">
                    {contextCompacted.trigger === 'manual' ? '手动压缩' : '自动上下文压缩'}
                  </span>
                  <span className="truncate text-[#66635E]">
                    归档 {contextCompacted.compacted_count} 条 · 省{' '}
                    <span className="font-mono tabular-nums text-[#1F5C52]">
                      {contextCompacted.tokens_saved.toLocaleString()}
                    </span>{' '}
                    tok
                  </span>
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-[#848079]">
                  {hasAnchorContent(contextCompacted.anchor) ? '6 槽锚点' : '详情'}
                  {compactionOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                </span>
              </button>

              {compactionOpen && (
                <div className="mt-1.5 space-y-2 rounded-xl bg-[#F5F4F0] p-3 text-[11.5px] text-[#44423E]">
                  {hasAnchorContent(contextCompacted.anchor) ? (
                    <>
                      {contextCompacted.anchor?.goal_and_audience && (
                        <div>
                          <span className="font-medium text-[#141413]">目标受众：</span>
                          {contextCompacted.anchor.goal_and_audience}
                        </div>
                      )}
                      {contextCompacted.anchor?.artifact_state && (
                        <div>
                          <span className="font-medium text-[#141413]">产物状态：</span>
                          {contextCompacted.anchor.artifact_state}
                        </div>
                      )}
                      {contextCompacted.anchor?.locked_constraints &&
                        contextCompacted.anchor.locked_constraints.length > 0 && (
                          <div>
                            <span className="font-medium text-[#1F5C52]">锁定约束：</span>
                            {contextCompacted.anchor.locked_constraints.join(' · ')}
                          </div>
                        )}
                      {contextCompacted.anchor?.verified_facts &&
                        contextCompacted.anchor.verified_facts.length > 0 && (
                          <div>
                            <span className="font-medium text-[#141413]">已核验事实：</span>
                            {contextCompacted.anchor.verified_facts.join('；')}
                          </div>
                        )}
                      {contextCompacted.anchor?.pending_decisions &&
                        contextCompacted.anchor.pending_decisions.length > 0 && (
                          <div>
                            <span className="font-medium text-[#92540A]">待决项：</span>
                            {contextCompacted.anchor.pending_decisions.join(' · ')}
                          </div>
                        )}
                      {contextCompacted.anchor?.rejected_directions &&
                        contextCompacted.anchor.rejected_directions.length > 0 && (
                          <div>
                            <span className="font-medium text-[#B85A2C]">已否决方向：</span>
                            {contextCompacted.anchor.rejected_directions.join(' · ')}
                          </div>
                        )}
                    </>
                  ) : (
                    <div className="font-mono text-[11px] tabular-nums text-[#5C5954]">
                      保留近期 {contextCompacted.kept_count} 条原文 ·{' '}
                      {contextCompacted.tokens_before.toLocaleString()} →{' '}
                      {contextCompacted.tokens_after.toLocaleString()} tok
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Memory Applied — Single Quiet Line */}
          {memoryApplied && memoryApplied.length > 0 && (
            <div className="text-[11.5px] leading-relaxed text-[#66635E]">
              <span className="font-medium text-[#44423E]">已应用记忆：</span>
              <span>{memoryApplied.join(' · ')}</span>
            </div>
          )}

          {/* Plan Steps — Flat Inline Checklist */}
          {plan && plan.length > 0 && (
            <div className="space-y-1">
              {plan.map((step) => {
                const isDone = step.status === 'done' || step.status === 'completed';
                const isRunning = step.status === 'in_progress' || step.status === 'running';
                const isErr = step.status === 'error' || step.status === 'failed';
                return (
                  <div
                    key={step.id}
                    className={`flex items-start gap-2 text-[12px] ${
                      isRunning
                        ? 'font-medium text-[#141413]'
                        : isDone
                          ? 'text-[#5C5954]'
                          : isErr
                            ? 'text-red-700'
                            : 'text-[#9A958D]'
                    }`}
                  >
                    <span className="mt-0.5 shrink-0">
                      {isDone ? (
                        <Check className="h-3.5 w-3.5 text-[#1F5C52]" />
                      ) : isRunning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1F5C52]" />
                      ) : isErr ? (
                        <XCircle className="h-3.5 w-3.5 text-red-500" />
                      ) : (
                        <Circle className="h-3 w-3 text-black/20" />
                      )}
                    </span>
                    <span className="min-w-0 flex-1">{step.title}</span>
                    {step.detail && (
                      <span className="hidden max-w-[200px] truncate text-[11px] text-[#848079] sm:inline">
                        {step.detail}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Collapsible Reasoning Trace */}
          {thinking && (
            <div>
              <button
                type="button"
                onClick={() => setThinkingOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 py-0.5 text-left text-[#5C5954] hover:text-[#141413]"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Brain className="h-3.5 w-3.5 text-[#B85A2C]" />
                  <span className="font-medium">思考过程</span>
                  {streaming && !thinkingOpen && (
                    <span className="text-[11px] text-[#B85A2C]">推演中…</span>
                  )}
                </span>
                <span className="inline-flex items-center gap-1 font-mono text-[11px] tabular-nums text-[#848079]">
                  {thinking.length} 字
                  {thinkingOpen || streaming ? (
                    <ChevronDown className="h-3 w-3" />
                  ) : (
                    <ChevronRight className="h-3 w-3" />
                  )}
                </span>
              </button>
              {(thinkingOpen || (streaming && thinking.length < 1800)) && (
                <div className="mt-1.5 max-h-44 overflow-y-auto rounded-lg bg-[#F5F4F0] px-3 py-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-[#5C5954]">
                  {thinking}
                </div>
              )}
            </div>
          )}

          {/* Flat Single-Line Tool Calls Log */}
          {tools && tools.length > 0 && (
            <div className="space-y-0.5">
              {tools.map((tool) => {
                const isOpen = Boolean(expandedToolIds[tool.tool_call_id]);
                const friendlyLabel = tool.label || TOOL_LABELS[tool.name] || tool.name;
                return (
                  <div key={tool.tool_call_id}>
                    <button
                      type="button"
                      onClick={() => toggleTool(tool.tool_call_id)}
                      className="flex w-full items-center justify-between gap-2 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-black/[0.035]"
                    >
                      <div className="flex min-w-0 items-center gap-2">
                        {tool.status === 'running' ? (
                          <Loader2 className="h-3 w-3 shrink-0 animate-spin text-[#1F5C52]" />
                        ) : tool.status === 'error' || tool.ok === false ? (
                          <XCircle className="h-3 w-3 shrink-0 text-red-500" />
                        ) : (
                          <Check className="h-3 w-3 shrink-0 text-[#1F5C52]" />
                        )}
                        <span className="truncate font-medium text-[#272624]">{friendlyLabel}</span>
                        <span className="hidden truncate font-mono text-[10.5px] text-[#9A958D] sm:inline">
                          {tool.name}
                        </span>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        {tool.summary && (
                          <span className="hidden max-w-[200px] truncate text-[11px] text-[#848079] md:inline">
                            {tool.summary}
                          </span>
                        )}
                        {typeof tool.duration_ms === 'number' && (
                          <span className="font-mono text-[10.5px] tabular-nums text-[#848079]">
                            {tool.duration_ms >= 1000
                              ? `${(tool.duration_ms / 1000).toFixed(1)}s`
                              : `${tool.duration_ms}ms`}
                          </span>
                        )}
                        {isOpen ? (
                          <ChevronDown className="h-3 w-3 text-[#848079]" />
                        ) : (
                          <ChevronRight className="h-3 w-3 text-[#848079]" />
                        )}
                      </div>
                    </button>

                    {isOpen && (
                      <div className="mt-1 mb-1.5 ml-4 space-y-2 rounded-lg bg-[#F5F4F0] p-2.5 text-[11.5px]">
                        {tool.summary && (
                          <div className="text-[#1F5C52]">{tool.summary}</div>
                        )}
                        {tool.arguments && (
                          <pre className="max-h-36 overflow-auto rounded bg-white p-2 font-mono text-[10.5px] text-[#272624]">
                            {typeof tool.arguments === 'string'
                              ? tool.arguments
                              : JSON.stringify(tool.arguments, null, 2)}
                          </pre>
                        )}
                        {tool.output !== undefined && tool.output !== null && (
                          <pre className="max-h-40 overflow-auto rounded bg-white p-2 font-mono text-[10.5px] text-[#272624]">
                            {typeof tool.output === 'string'
                              ? tool.output
                              : JSON.stringify(tool.output, null, 2)}
                          </pre>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {/* Compact Collapsible Outline Summary */}
          {outline &&
            outline.items &&
            outline.items.length > 0 &&
            !(
              approvalRequired &&
              (effectiveApprovalStatus === 'pending' || effectiveApprovalStatus === 'submitting')
            ) && (
              <div>
                <button
                  type="button"
                  onClick={() => setOutlineOpen((v) => !v)}
                  className="flex w-full items-center justify-between gap-2 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-black/[0.035]"
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="truncate font-medium text-[#272624]">
                      大纲 · {outline.title}
                    </span>
                    <ArtifactBadge type={outline.artifact_type} />
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[11px] tabular-nums text-[#848079]">
                    {outline.items.length} 项
                    {outlineOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                  </span>
                </button>

                {outlineOpen && (
                  <ol className="mt-1 ml-1.5 divide-y divide-black/[0.06] rounded-xl bg-[#F5F4F0]/80 px-3 py-1">
                    {outline.items.map((item) => (
                      <li key={`${item.index}-${item.title}`} className="py-2">
                        <div className="flex items-baseline justify-between gap-2">
                          <div className="flex min-w-0 items-baseline gap-2">
                            <span className="font-mono text-[10.5px] tabular-nums text-[#848079]">
                              {String(item.index).padStart(2, '0')}
                            </span>
                            <span className="truncate font-medium text-[#141413]">{item.title}</span>
                          </div>
                          {item.layout && (
                            <span className="shrink-0 font-mono text-[10px] text-[#848079]">
                              {item.layout}
                            </span>
                          )}
                        </div>
                        {item.summary && (
                          <p className="mt-0.5 pl-6 text-[11.5px] leading-relaxed text-[#66635E]">
                            {item.summary}
                          </p>
                        )}
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            )}

          {/* Live Build Progress Line */}
          {progress && (streaming || progress.percent < 100) && (
            <div className="py-1">
              <div className="mb-1 flex items-center justify-between text-[11.5px]">
                <span className="font-medium text-[#1F5C52]">{progress.label}</span>
                <span className="font-mono tabular-nums text-[#1F5C52]">
                  {Math.min(100, Math.max(0, Math.round(progress.percent)))}%
                </span>
              </div>
              <div className="h-1 w-full overflow-hidden rounded-full bg-black/[0.08]">
                <div
                  className="h-full w-full origin-left rounded-full bg-[#1F5C52] transition-transform duration-300 motion-reduce:transition-none"
                  style={{ transform: `scaleX(${Math.min(1, Math.max(0.04, progress.percent / 100))})` }}
                />
              </div>
              <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[10.5px]">
                {STAGE_STEPS.map((st, idx) => {
                  const stageOrder = STAGE_STEPS.findIndex((s) => s.key === progress.stage);
                  const active = st.key === progress.stage;
                  const passed = stageOrder > idx || progress.percent >= 100;
                  return (
                    <span
                      key={st.key}
                      className={
                        active
                          ? 'font-medium text-[#1F5C52]'
                          : passed
                            ? 'text-[#5C5954]'
                            : 'text-[#A8A39B]'
                      }
                    >
                      {st.label}
                    </span>
                  );
                })}
              </div>
            </div>
          )}

          {/* Visual Critic Compact Inline Summary */}
          {visualReview && (() => {
            const isRevise = visualReview.verdict === 'revise' || visualReview.status === 'revise';
            const isSkipped = visualReview.status === 'skipped';
            const issueCount = visualReview.issues?.length ?? 0;
            return (
              <div>
                <button
                  type="button"
                  onClick={() => setVisualReviewOpen((v) => !v)}
                  className="flex w-full items-center justify-between gap-2 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-black/[0.035]"
                >
                  <span className="flex min-w-0 flex-wrap items-center gap-2">
                    <ScanEye
                      className={`h-3.5 w-3.5 shrink-0 ${
                        isSkipped
                          ? 'text-[#848079]'
                          : isRevise
                            ? 'text-[#B85A2C]'
                            : 'text-[#1F5C52]'
                      }`}
                    />
                    <span className="font-medium text-[#272624]">
                      视觉审查 · {isSkipped ? '已跳过' : isRevise ? '建议微调' : '通过'}
                    </span>
                    {!isSkipped && (
                      <span className="font-mono text-[11px] font-medium tabular-nums text-[#1F5C52]">
                        {Number(visualReview.score).toFixed(1)}/10
                      </span>
                    )}
                    <span className="text-[11px] text-[#848079]">
                      {visualReview.mode === 'vlm' ? `VLM · ${visualReview.reviewer_model}` : '本地启发式'}
                    </span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-[#848079]">
                    {issueCount > 0 ? `${issueCount} 项` : '详情'}
                    {visualReviewOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                  </span>
                </button>

                {visualReviewOpen && (
                  <div className="mt-1 ml-1.5 space-y-2 rounded-xl bg-[#F5F4F0] p-3 text-[11.5px] text-[#44423E]">
                    {visualReview.summary && <p className="leading-relaxed">{visualReview.summary}</p>}
                    {issueCount > 0 ? (
                      <div className="space-y-1.5">
                        {visualReview.issues.map((issue, idx) => (
                          <div key={`${issue.page}-${issue.category}-${idx}`} className="rounded-lg bg-white p-2">
                            <div className="flex items-center gap-1.5 font-mono text-[11px] font-medium text-[#141413]">
                              <AlertTriangle className="h-3 w-3 text-[#B85A2C]" />
                              第 {issue.page} 页 · {issue.severity} {issue.category ? `· ${issue.category}` : ''}
                            </div>
                            <p className="mt-0.5 text-[#44423E]">{issue.description}</p>
                            {issue.suggested_action && (
                              <p className="mt-0.5 text-[#1F5C52]">建议：{issue.suggested_action}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="text-[#1F5C52]">未检出空白页、边缘溢出或视觉排版缺陷。</div>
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
