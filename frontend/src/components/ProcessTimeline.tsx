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
      <div className="flex items-center justify-between gap-2 py-1.5 text-[12px] text-success">
        <span className="inline-flex items-center gap-1.5 font-medium">
          <CheckCircle2 className="h-3.5 w-3.5" />
          大纲已确认，已继续编译生成
        </span>
        <span className="font-mono text-[11px] tabular-nums text-ink-secondary">
          {rows.length || approval.outline.items.length} 项
        </span>
      </div>
    );
  }

  if (status === 'cancelled') {
    return (
      <div className="flex items-center gap-1.5 py-1.5 text-[12px] text-ink-muted">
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
    <div className="my-2 overflow-hidden rounded-2xl border border-warning/30 bg-surface shadow-[var(--shadow-composer)]">
      {/* Calm Editorial Worksheet Header (No Gradient) */}
      <div className="border-b border-hairline bg-warning-soft/70 px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <PauseCircle className="h-4 w-4 shrink-0 text-warning" />
            <span className="text-[13px] font-semibold text-ink">
              等待大纲确认（HITL 断点暂停）
            </span>
            <ArtifactBadge type={approval.artifact_type || approval.outline.artifact_type} />
          </div>
          <span className="font-mono text-[11px] tabular-nums text-ink-secondary">
            {rows.length} 项可编辑
          </span>
        </div>
        <p className="mt-1 text-[12px] leading-relaxed text-ink-secondary">
          {approval.message ||
            '可直接修改标题、摘要或增删页面，确认后继续编译与高清渲染。'}
        </p>
      </div>

      {/* Editable Worksheet Body */}
      <div className="space-y-3 p-4">
        <div className="flex items-center gap-2.5">
          <label htmlFor={`approval-title-${approval.run_id}`} className="shrink-0 text-[12px] font-medium text-ink-secondary">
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
            className="min-w-0 flex-1 rounded-lg border border-hairline-strong bg-canvas px-3 py-1.5 text-[13px] font-medium text-ink transition-colors focus:border-accent focus:bg-surface focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-60"
          />
        </div>

        {/* Hairline-separated editable rows */}
        <div className="divide-y divide-hairline rounded-xl border border-hairline bg-canvas">
          {rows.map((row, idx) => (
            <div key={row._uid} className="p-2.5 transition-colors focus-within:bg-surface">
              <div className="flex items-center gap-2">
                <span className="w-5 shrink-0 font-mono text-[11px] font-medium tabular-nums text-ink-muted">
                  {String(idx + 1).padStart(2, '0')}
                </span>
                <input
                  type="text"
                  aria-label={`第 ${idx + 1} 项标题`}
                  value={row.title}
                  disabled={isSubmitting}
                  onChange={(e) => handleUpdateRow(row._uid, { title: e.target.value })}
                  placeholder={`第 ${idx + 1} 页/节标题...`}
                  className="min-w-0 flex-1 rounded bg-transparent px-1.5 py-0.5 text-[13px] font-medium text-ink focus:bg-black/[0.03] focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-60"
                />
                {row.layout && (
                  <span className="hidden shrink-0 font-mono text-[10.5px] text-ink-muted sm:inline">
                    {row.layout}
                  </span>
                )}
                <button
                  type="button"
                  disabled={isSubmitting || rows.length <= 1}
                  onClick={() => handleDeleteRow(row._uid)}
                  title={rows.length <= 1 ? '至少保留 1 项' : '删除此条目'}
                  aria-label={`删除第 ${idx + 1} 项`}
                  className="shrink-0 rounded p-1 text-ink-muted transition-colors hover:bg-danger-soft hover:text-danger disabled:opacity-30"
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
                  className="w-full resize-none rounded bg-transparent px-1.5 py-0.5 text-[12px] leading-relaxed text-ink-secondary focus:bg-black/[0.03] focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-60"
                />
              </div>
            </div>
          ))}
        </div>

        <button
          type="button"
          disabled={isSubmitting}
          onClick={handleAddRow}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-hairline-strong py-1.5 text-[12px] font-medium text-ink-secondary transition-colors hover:border-ink/40 hover:text-ink disabled:opacity-50"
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
          className="w-full rounded-lg border border-hairline-strong bg-canvas px-3 py-1.5 text-[12.5px] text-ink placeholder:text-ink-muted focus:border-accent focus:bg-surface focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-60"
        />

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => onResume(approval.run_id, false, undefined, feedback.trim() || undefined)}
            className="inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-[12.5px] font-medium text-ink-secondary transition-colors hover:bg-black/[0.05] hover:text-ink disabled:opacity-50"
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
            className="press-tactile inline-flex items-center gap-1.5 rounded-lg bg-ink px-3.5 py-1.5 text-[12.5px] font-medium text-ink-inverse hover:bg-accent disabled:opacity-60"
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
        className="group inline-flex max-w-full items-center gap-2 rounded-lg py-1 pr-2 text-left text-[12px] text-ink-secondary transition-colors hover:text-ink"
      >
        {isAwaitingApproval ? (
          <PauseCircle className="h-3.5 w-3.5 shrink-0 text-warning" />
        ) : streaming ? (
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-accent motion-reduce:animate-none" />
        ) : (
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-success" />
        )}

        <span className="truncate font-medium text-ink">
          {isAwaitingApproval
            ? '等待大纲确认'
            : streaming
              ? '执行中'
              : '执行记录'}
        </span>

        {plan && plan.length > 0 && (
          <span className="shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
            {completedSteps}/{plan.length} 步骤
          </span>
        )}
        {totalTools > 0 && (
          <span className="hidden shrink-0 font-mono text-[11px] tabular-nums text-ink-muted sm:inline">
            · {totalTools} 次调用
          </span>
        )}
        {visualReview && visualReview.status !== 'skipped' && (
          <span className="hidden shrink-0 font-mono text-[11px] tabular-nums text-success sm:inline">
            · 审片 {Number(visualReview.score).toFixed(1)}/10
          </span>
        )}
        {durationMs ? (
          <span className="shrink-0 font-mono text-[11px] tabular-nums text-ink-muted">
            · {(durationMs / 1000).toFixed(1)}s
          </span>
        ) : null}
        {model && (
          <span className="hidden truncate font-mono text-[10.5px] text-ink-muted md:inline">
            ({provider === 'demo' ? 'demo' : model})
          </span>
        )}
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 shrink-0 text-ink-muted" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-ink-muted" />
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
        <div className="mt-1.5 ml-[6px] space-y-2.5 border-l border-hairline-strong pl-4 text-[12px]">
          {/* Context Compaction Notice */}
          {contextCompacted && (
            <div>
              <button
                type="button"
                onClick={() => setCompactionOpen((v) => !v)}
                className="flex w-full items-center justify-between gap-2 py-0.5 text-left text-ink-secondary hover:text-ink"
              >
                <span className="inline-flex min-w-0 items-center gap-1.5">
                  <Archive className="h-3.5 w-3.5 shrink-0 text-warning" />
                  <span className="font-medium text-ink">
                    {contextCompacted.trigger === 'manual' ? '手动压缩' : '自动上下文压缩'}
                  </span>
                  <span className="truncate text-ink-secondary">
                    归档 {contextCompacted.compacted_count} 条 · 省{' '}
                    <span className="font-mono tabular-nums text-success">
                      {contextCompacted.tokens_saved.toLocaleString()}
                    </span>{' '}
                    tok
                  </span>
                </span>
                <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-ink-muted">
                  {hasAnchorContent(contextCompacted.anchor) ? '6 槽锚点' : '详情'}
                  {compactionOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                </span>
              </button>

              {compactionOpen && (
                <div className="mt-1.5 space-y-2 rounded-xl bg-chrome p-3 text-[11.5px] text-ink-secondary">
                  {hasAnchorContent(contextCompacted.anchor) ? (
                    <>
                      {contextCompacted.anchor?.goal_and_audience && (
                        <div>
                          <span className="font-medium text-ink">目标受众：</span>
                          {contextCompacted.anchor.goal_and_audience}
                        </div>
                      )}
                      {contextCompacted.anchor?.artifact_state && (
                        <div>
                          <span className="font-medium text-ink">产物状态：</span>
                          {contextCompacted.anchor.artifact_state}
                        </div>
                      )}
                      {contextCompacted.anchor?.locked_constraints &&
                        contextCompacted.anchor.locked_constraints.length > 0 && (
                          <div>
                            <span className="font-medium text-success">锁定约束：</span>
                            {contextCompacted.anchor.locked_constraints.join(' · ')}
                          </div>
                        )}
                      {contextCompacted.anchor?.verified_facts &&
                        contextCompacted.anchor.verified_facts.length > 0 && (
                          <div>
                            <span className="font-medium text-ink">已核验事实：</span>
                            {contextCompacted.anchor.verified_facts.join('；')}
                          </div>
                        )}
                      {contextCompacted.anchor?.pending_decisions &&
                        contextCompacted.anchor.pending_decisions.length > 0 && (
                          <div>
                            <span className="font-medium text-warning">待决项：</span>
                            {contextCompacted.anchor.pending_decisions.join(' · ')}
                          </div>
                        )}
                      {contextCompacted.anchor?.rejected_directions &&
                        contextCompacted.anchor.rejected_directions.length > 0 && (
                          <div>
                            <span className="font-medium text-danger">已否决方向：</span>
                            {contextCompacted.anchor.rejected_directions.join(' · ')}
                          </div>
                        )}
                    </>
                  ) : (
                    <div className="font-mono text-[11px] tabular-nums text-ink-secondary">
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
            <div className="text-[11.5px] leading-relaxed text-ink-secondary">
              <span className="font-medium text-ink">已应用记忆：</span>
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
                        ? 'font-medium text-ink'
                        : isDone
                          ? 'text-ink-secondary'
                          : isErr
                            ? 'text-danger'
                            : 'text-ink-muted'
                    }`}
                  >
                    <span className="mt-0.5 shrink-0">
                      {isDone ? (
                        <Check className="h-3.5 w-3.5 text-success" />
                      ) : isRunning ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" />
                      ) : isErr ? (
                        <XCircle className="h-3.5 w-3.5 text-danger" />
                      ) : (
                        <Circle className="h-3 w-3 text-black/20" />
                      )}
                    </span>
                    <span className="min-w-0 flex-1">{step.title}</span>
                    {step.detail && (
                      <span className="hidden max-w-[200px] truncate text-[11px] text-ink-muted sm:inline">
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
                className="flex w-full items-center justify-between gap-2 py-0.5 text-left text-ink-secondary hover:text-ink"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Brain className="h-3.5 w-3.5 text-accent" />
                  <span className="font-medium">思考过程</span>
                  {streaming && !thinkingOpen && (
                    <span className="text-[11px] text-accent">推演中…</span>
                  )}
                </span>
                <span className="inline-flex items-center gap-1 font-mono text-[11px] tabular-nums text-ink-muted">
                  {thinking.length} 字
                  {thinkingOpen || streaming ? (
                    <ChevronDown className="h-3 w-3" />
                  ) : (
                    <ChevronRight className="h-3 w-3" />
                  )}
                </span>
              </button>
              {(thinkingOpen || (streaming && thinking.length < 1800)) && (
                <div className="mt-1.5 max-h-44 overflow-y-auto rounded-lg bg-chrome px-3 py-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-ink-secondary">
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
                          <Loader2 className="h-3 w-3 shrink-0 animate-spin text-accent" />
                        ) : tool.status === 'error' || tool.ok === false ? (
                          <XCircle className="h-3 w-3 shrink-0 text-danger" />
                        ) : (
                          <Check className="h-3 w-3 shrink-0 text-success" />
                        )}
                        <span className="truncate font-medium text-ink">{friendlyLabel}</span>
                        <span className="hidden truncate font-mono text-[10.5px] text-ink-muted sm:inline">
                          {tool.name}
                        </span>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        {tool.summary && (
                          <span className="hidden max-w-[200px] truncate text-[11px] text-ink-muted md:inline">
                            {tool.summary}
                          </span>
                        )}
                        {typeof tool.duration_ms === 'number' && (
                          <span className="font-mono text-[10.5px] tabular-nums text-ink-muted">
                            {tool.duration_ms >= 1000
                              ? `${(tool.duration_ms / 1000).toFixed(1)}s`
                              : `${tool.duration_ms}ms`}
                          </span>
                        )}
                        {isOpen ? (
                          <ChevronDown className="h-3 w-3 text-ink-muted" />
                        ) : (
                          <ChevronRight className="h-3 w-3 text-ink-muted" />
                        )}
                      </div>
                    </button>

                    {isOpen && (
                      <div className="mt-1 mb-1.5 ml-4 space-y-2 rounded-lg bg-chrome p-2.5 text-[11.5px]">
                        {tool.summary && (
                          <div className="text-success">{tool.summary}</div>
                        )}
                        {tool.arguments && (
                          <pre className="max-h-36 overflow-auto rounded bg-surface p-2 font-mono text-[10.5px] text-ink">
                            {typeof tool.arguments === 'string'
                              ? tool.arguments
                              : JSON.stringify(tool.arguments, null, 2)}
                          </pre>
                        )}
                        {tool.output !== undefined && tool.output !== null && (
                          <pre className="max-h-40 overflow-auto rounded bg-surface p-2 font-mono text-[10.5px] text-ink">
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
                    <span className="truncate font-medium text-ink">
                      大纲 · {outline.title}
                    </span>
                    <ArtifactBadge type={outline.artifact_type} />
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[11px] tabular-nums text-ink-muted">
                    {outline.items.length} 项
                    {outlineOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                  </span>
                </button>

                {outlineOpen && (
                  <ol className="mt-1 ml-1.5 divide-y divide-hairline rounded-xl bg-chrome/80 px-3 py-1">
                    {outline.items.map((item) => (
                      <li key={`${item.index}-${item.title}`} className="py-2">
                        <div className="flex items-baseline justify-between gap-2">
                          <div className="flex min-w-0 items-baseline gap-2">
                            <span className="font-mono text-[10.5px] tabular-nums text-ink-muted">
                              {String(item.index).padStart(2, '0')}
                            </span>
                            <span className="truncate font-medium text-ink">{item.title}</span>
                          </div>
                          {item.layout && (
                            <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                              {item.layout}
                            </span>
                          )}
                        </div>
                        {item.summary && (
                          <p className="mt-0.5 pl-6 text-[11.5px] leading-relaxed text-ink-secondary">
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
                <span className="font-medium text-accent">{progress.label}</span>
                <span className="font-mono tabular-nums text-accent">
                  {Math.min(100, Math.max(0, Math.round(progress.percent)))}%
                </span>
              </div>
              <div className="h-1 w-full overflow-hidden rounded-full bg-black/[0.08]">
                <div
                  className="h-full w-full origin-left rounded-full bg-accent transition-transform duration-300 motion-reduce:transition-none"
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
                          ? 'font-medium text-accent'
                          : passed
                            ? 'text-ink-secondary'
                            : 'text-ink-muted/70'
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
                          ? 'text-ink-muted'
                          : isRevise
                            ? 'text-warning'
                            : 'text-success'
                      }`}
                    />
                    <span className="font-medium text-ink">
                      视觉审查 · {isSkipped ? '已跳过' : isRevise ? '建议微调' : '通过'}
                    </span>
                    {!isSkipped && (
                      <span className="font-mono text-[11px] font-medium tabular-nums text-success">
                        {Number(visualReview.score).toFixed(1)}/10
                      </span>
                    )}
                    <span className="text-[11px] text-ink-muted">
                      {visualReview.mode === 'vlm' ? `VLM · ${visualReview.reviewer_model}` : '本地启发式'}
                    </span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 text-[11px] text-ink-muted">
                    {issueCount > 0 ? `${issueCount} 项` : '详情'}
                    {visualReviewOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                  </span>
                </button>

                {visualReviewOpen && (
                  <div className="mt-1 ml-1.5 space-y-2 rounded-xl bg-chrome p-3 text-[11.5px] text-ink-secondary">
                    {visualReview.summary && <p className="leading-relaxed">{visualReview.summary}</p>}
                    {issueCount > 0 ? (
                      <div className="space-y-1.5">
                        {visualReview.issues.map((issue, idx) => (
                          <div key={`${issue.page}-${issue.category}-${idx}`} className="rounded-lg bg-surface p-2">
                            <div className="flex items-center gap-1.5 font-mono text-[11px] font-medium text-ink">
                              <AlertTriangle className="h-3 w-3 text-warning" />
                              第 {issue.page} 页 · {issue.severity} {issue.category ? `· ${issue.category}` : ''}
                            </div>
                            <p className="mt-0.5 text-ink-secondary">{issue.description}</p>
                            {issue.suggested_action && (
                              <p className="mt-0.5 text-success">建议：{issue.suggested_action}</p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="text-success">未检出空白页、边缘溢出或视觉排版缺陷。</div>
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
