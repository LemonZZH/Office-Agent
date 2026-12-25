import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Cpu,
  FileText,
  History,
  Layers,
  Loader2,
  Minimize2,
  Pin,
  Plus,
  RotateCcw,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import type {
  ContextStats,
  MemoryOverview,
  StructuredAnchor,
  UploadedFile,
} from '../types/studio';
import { ArtifactBadge, formatBytes, formatRelativeTime } from './ArtifactBadge';

function formatUnknownValue(val: unknown): string {
  if (typeof val === 'string') return val;
  if (typeof val === 'number' || typeof val === 'boolean') return String(val);
  if (Array.isArray(val)) return val.map((v) => formatUnknownValue(v)).join(' / ');
  if (val && typeof val === 'object') {
    try {
      return JSON.stringify(val);
    } catch {
      return String(val);
    }
  }
  return '';
}

function hasStructuredAnchor(anchor?: StructuredAnchor | null): boolean {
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

export type MemoryDrawerTab = 'preferences' | 'context' | 'deliveries';

interface MemoryDrawerProps {
  open: boolean;
  activeTab: MemoryDrawerTab;
  onTabChange: (tab: MemoryDrawerTab) => void;
  onClose: () => void;
  memory: MemoryOverview | null;
  loadingMemory: boolean;
  sessionId: string | null;
  contextStats?: ContextStats;
  sessionFiles: UploadedFile[];
  compactedSummary?: string | null;
  onAddPreference: (payload: {
    key: string;
    value: string;
    polarity: 'prefer' | 'avoid';
    artifact_type?: string;
    scenario?: string;
    note?: string;
  }) => Promise<void>;
  onRetractEvent: (eventId: string) => Promise<void>;
  onCompactContext: () => Promise<void>;
}

export const MemoryDrawer: React.FC<MemoryDrawerProps> = ({
  open,
  activeTab,
  onTabChange,
  onClose,
  memory,
  loadingMemory,
  sessionId,
  contextStats,
  sessionFiles,
  compactedSummary,
  onAddPreference,
  onRetractEvent,
  onCompactContext,
}) => {
  const [showAddForm, setShowAddForm] = useState(false);
  const [showProfileMd, setShowProfileMd] = useState(false);
  const [prefKey, setPrefKey] = useState('visual_style');
  const [prefValue, setPrefValue] = useState('');
  const [prefPolarity, setPrefPolarity] = useState<'prefer' | 'avoid'>('prefer');
  const [prefArtifactType, setPrefArtifactType] = useState<string>('');
  const [prefNote, setPrefNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [retractingId, setRetractingId] = useState<string | null>(null);
  const [compacting, setCompacting] = useState(false);
  const [showRawSummary, setShowRawSummary] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const preferences = memory?.preferences ?? [];
  const deliveries = memory?.deliveries ?? [];
  const ambiguousPreferences = contextStats?.ambiguous_preferences ?? [];
  const ambiguousKeySet = new Set(ambiguousPreferences.map((a) => a.key));

  const estTokens = contextStats?.estimated_tokens ?? 0;
  const maxTokens = contextStats?.max_tokens ?? contextStats?.max_context_tokens ?? 16000;
  const usageRatio =
    typeof contextStats?.usage_ratio === 'number'
      ? contextStats.usage_ratio
      : estTokens / Math.max(1, maxTokens);
  const usagePct = Math.min(100, Math.max(0, Math.round(usageRatio * 100)));

  const softTrimThreshold = contextStats?.soft_trim_threshold ?? 0.65;
  const autoCompactThreshold = contextStats?.auto_compact_threshold ?? 0.82;
  const softTrimPct = Math.min(95, Math.max(10, Math.round(softTrimThreshold * 100)));
  const autoCompactPct = Math.min(98, Math.max(softTrimPct + 5, Math.round(autoCompactThreshold * 100)));

  const watermarkZone: 'green' | 'yellow' | 'red' =
    contextStats?.watermark_zone ??
    (usageRatio >= autoCompactThreshold
      ? 'red'
      : usageRatio >= softTrimThreshold
        ? 'yellow'
        : 'green');

  const zoneMeta =
    watermarkZone === 'red'
      ? {
          label: '红区 · 已自动压缩',
          pillClass: 'bg-danger-soft text-danger ring-1 ring-danger/25',
          barClass: 'bg-danger',
        }
      : watermarkZone === 'yellow'
        ? {
            label: '黄区 · 软裁剪省流',
            pillClass: 'bg-warning-soft text-warning ring-1 ring-warning/25',
            barClass: 'bg-warning',
          }
        : {
            label: '绿区 · 全量窗口',
            pillClass: 'bg-success-soft text-success ring-1 ring-success/25',
            barClass: 'bg-success',
          };

  const tokenEconomy = contextStats?.token_economy ?? null;
  const pinnedCard = contextStats?.pinned_workspace_card ?? null;
  const structuredAnchor = contextStats?.anchor ?? null;
  const compactionHistory = contextStats?.compaction_history ?? [];
  const rawSummaryText = compactedSummary || contextStats?.compacted_summary || null;

  const budgetSegments = tokenEconomy?.budget_breakdown
    ? [
        {
          key: 'system_static',
          label: '静态指令(缓存)',
          tokens: tokenEconomy.budget_breakdown.system_static ?? 0,
          color: 'var(--color-accent)',
        },
        {
          key: 'workspace_memory',
          label: '工作区真源+记忆',
          tokens: tokenEconomy.budget_breakdown.workspace_memory ?? 0,
          color: 'var(--color-docx)',
        },
        {
          key: 'compacted_anchor',
          label: '压缩锚点',
          tokens: tokenEconomy.budget_breakdown.compacted_anchor ?? 0,
          color: 'var(--color-pptx)',
        },
        {
          key: 'recent_turns',
          label: '近期对话',
          tokens: tokenEconomy.budget_breakdown.recent_turns ?? 0,
          color: 'var(--color-xlsx)',
        },
      ]
    : [];
  const budgetTotal = budgetSegments.reduce((sum, seg) => sum + Math.max(0, seg.tokens), 0);

  const totalSavedTokens =
    (tokenEconomy?.tokens_saved_by_compaction ?? 0) + (tokenEconomy?.tokens_saved_by_pruning ?? 0);
  const totalConsumedTokens =
    (tokenEconomy?.prompt_tokens_total ?? 0) + (tokenEconomy?.completion_tokens_total ?? 0);
  const cacheHitRatePct =
    typeof tokenEconomy?.cache_hit_rate === 'number'
      ? Math.min(100, Math.max(0, Math.round(tokenEconomy.cache_hit_rate * 100)))
      : null;

  const handleAddSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prefKey.trim() || !prefValue.trim()) return;
    setSubmitting(true);
    try {
      await onAddPreference({
        key: prefKey.trim(),
        value: prefValue.trim(),
        polarity: prefPolarity,
        artifact_type: prefArtifactType || undefined,
        note: prefNote.trim() || undefined,
      });
      setPrefValue('');
      setPrefNote('');
      setShowAddForm(false);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetract = async (eventId: string) => {
    setRetractingId(eventId);
    try {
      await onRetractEvent(eventId);
    } finally {
      setRetractingId(null);
    }
  };

  const handleCompact = async () => {
    if (!sessionId || compacting) return;
    setCompacting(true);
    try {
      await onCompactContext();
    } finally {
      setCompacting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="记忆与上下文管理"
      className="fixed inset-0 z-50 flex justify-end"
    >
      <button
        type="button"
        aria-label="关闭记忆与上下文抽屉"
        onClick={onClose}
        className="fixed inset-0 bg-black/40 backdrop-blur-xs"
      />
      <div
        className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-hairline bg-canvas shadow-[var(--shadow-modal)] animate-drawer-in motion-reduce:animate-none"
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-hairline bg-surface px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-[14.5px] font-semibold tracking-[-0.015em] text-ink">记忆与上下文</h2>
            <p className="mt-0.5 text-[11.5px] text-ink-secondary">
              审计长期偏好与当前会话 Token 窗口
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭记忆与上下文"
            className="rounded-md p-1.5 text-ink-secondary transition-colors hover:bg-black/[0.05] hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="flex border-b border-hairline bg-surface px-4">
          {(
            [
              { id: 'preferences', label: `长期偏好 (${preferences.length})`, icon: SlidersHorizontal },
              { id: 'context', label: '会话上下文', icon: Layers },
              { id: 'deliveries', label: `历史交付 (${deliveries.length})`, icon: History },
            ] as const
          ).map((t) => {
            const Icon = t.icon;
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => onTabChange(t.id)}
                className={`relative inline-flex items-center gap-1.5 px-3 py-2.5 text-xs font-medium transition-colors ${
                  active ? 'text-ink' : 'text-ink-muted hover:text-ink'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
                {active && (
                  <span className="absolute right-2 bottom-0 left-2 h-[2px] bg-accent" />
                )}
              </button>
            );
          })}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4">
          {/* TAB 1: LONG-TERM PREFERENCES */}
          {activeTab === 'preferences' && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <button
                  type="button"
                  onClick={() => setShowAddForm((v) => !v)}
                  className="press-tactile inline-flex items-center gap-1.5 rounded-xl bg-ink px-3 py-1.5 text-xs font-semibold text-ink-inverse hover:bg-accent"
                >
                  <Plus className="h-3.5 w-3.5" />
                  新增偏好
                </button>
                {memory?.profile_md && (
                  <button
                    type="button"
                    onClick={() => setShowProfileMd((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-lg border border-hairline-strong bg-surface px-2.5 py-1 text-[11px] font-medium text-ink-secondary hover:bg-chrome"
                  >
                    <FileText className="h-3 w-3" />
                    {showProfileMd ? '返回卡片视图' : '查看 profile.md'}
                  </button>
                )}
              </div>

              {showAddForm && (
                <form
                  onSubmit={handleAddSubmit}
                  className="space-y-3 rounded-xl border border-accent-border bg-surface p-3.5 shadow-xs"
                >
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-ink-secondary">
                        偏好维度 Key
                      </label>
                      <select
                        value={prefKey}
                        onChange={(e) => setPrefKey(e.target.value)}
                        className="w-full rounded-lg border border-hairline-strong bg-canvas px-2.5 py-1.5 text-xs text-ink"
                      >
                        <option value="visual_style">视觉风格 (visual_style)</option>
                        <option value="color_palette">配色倾向 (color_palette)</option>
                        <option value="density">信息密度 (density)</option>
                        <option value="tone">表达语气 (tone)</option>
                        <option value="chart_style">图表风格 (chart_style)</option>
                        <option value="layout">版式习惯 (layout)</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-ink-secondary">
                        极性 Polarity
                      </label>
                      <div className="grid grid-cols-2 gap-1 rounded-lg border border-hairline bg-chrome p-0.5 text-xs">
                        <button
                          type="button"
                          onClick={() => setPrefPolarity('prefer')}
                          className={`rounded-md py-1 font-medium ${
                            prefPolarity === 'prefer'
                              ? 'bg-ink text-ink-inverse'
                              : 'text-ink-muted'
                          }`}
                        >
                          偏好
                        </button>
                        <button
                          type="button"
                          onClick={() => setPrefPolarity('avoid')}
                          className={`rounded-md py-1 font-medium ${
                            prefPolarity === 'avoid'
                              ? 'bg-danger text-ink-inverse'
                              : 'text-ink-muted'
                          }`}
                        >
                          避免
                        </button>
                      </div>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="memory-pref-value" className="mb-1 block text-[11px] font-semibold text-ink-secondary">
                      具体内容 Value
                    </label>
                    <input
                      id="memory-pref-value"
                      aria-label="具体偏好内容"
                      type="text"
                      required
                      value={prefValue}
                      onChange={(e) => setPrefValue(e.target.value)}
                      placeholder="例如：极简留白冷岩色调，每页不超过3个核心观点"
                      className="w-full rounded-lg border border-hairline-strong bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-accent focus-visible:outline-2 focus-visible:outline-accent"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label htmlFor="memory-pref-artifact" className="mb-1 block text-[11px] font-semibold text-ink-secondary">
                        适用产物（可选）
                      </label>
                      <select
                        id="memory-pref-artifact"
                        value={prefArtifactType}
                        onChange={(e) => setPrefArtifactType(e.target.value)}
                        className="w-full rounded-lg border border-hairline-strong bg-canvas px-2.5 py-1.5 text-xs text-ink"
                      >
                        <option value="">全局通用</option>
                        <option value="pptx">仅 PPTX</option>
                        <option value="docx">仅 DOCX</option>
                        <option value="xlsx">仅 XLSX</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="memory-pref-note" className="mb-1 block text-[11px] font-semibold text-ink-secondary">
                        备注说明（可选）
                      </label>
                      <input
                        id="memory-pref-note"
                        aria-label="偏好备注说明"
                        type="text"
                        value={prefNote}
                        onChange={(e) => setPrefNote(e.target.value)}
                        placeholder="高管汇报场景优先"
                        className="w-full rounded-lg border border-hairline-strong bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-accent focus-visible:outline-2 focus-visible:outline-accent"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowAddForm(false)}
                      className="rounded-lg border border-hairline-strong px-3 py-1 text-xs text-ink-secondary hover:bg-chrome"
                    >
                      取消
                    </button>
                    <button
                      type="submit"
                      disabled={submitting}
                      className="press-tactile inline-flex items-center gap-1 rounded-lg bg-ink px-3 py-1 text-xs font-semibold text-ink-inverse hover:bg-accent"
                    >
                      {submitting && <Loader2 className="h-3 w-3 animate-spin" />}
                      写入长期记忆
                    </button>
                  </div>
                </form>
              )}

              {/* Ambiguous Preference Conflict Alert */}
              {ambiguousPreferences.length > 0 && (
                <div className="rounded-xl border border-warning/30 bg-warning-soft p-3.5">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold text-warning">
                        检测到 {ambiguousPreferences.length} 项冲突偏好
                      </div>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-ink-secondary">
                        以下维度存在相近或冲突的长期偏好，建议在下方撤回不需要的一条，避免多轮输出风格摇摆。
                      </p>
                      <div className="mt-2 space-y-1">
                        {ambiguousPreferences.map((item, idx) => (
                          <div
                            key={`${item.key}-${idx}`}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-surface/90 px-2.5 py-1.5 text-[11px] ring-1 ring-warning/25"
                          >
                            <div className="flex min-w-0 items-center gap-1.5">
                              <code className="rounded bg-warning-soft px-1.5 py-0.5 font-mono text-[10px] font-semibold text-warning">
                                {item.key}
                              </code>
                              <span className="truncate text-ink-secondary">
                                {formatUnknownValue(item.value) || '存在相反记录'}
                              </span>
                            </div>
                            {typeof item.score === 'number' && (
                              <span className="shrink-0 font-mono text-[10px] text-warning">
                                权重 {item.score.toFixed(2)}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {showProfileMd && memory?.profile_md ? (
                <pre className="overflow-x-auto rounded-xl border border-hairline bg-surface p-4 font-mono text-[11.5px] leading-relaxed whitespace-pre-wrap text-ink">
                  {memory.profile_md}
                </pre>
              ) : loadingMemory ? (
                <div className="flex items-center justify-center py-12 text-xs text-ink-muted">
                  <Loader2 className="mr-2 h-4 w-4 animate-spin text-accent" />
                  读取长期记忆中...
                </div>
              ) : preferences.length === 0 ? (
                <div className="rounded-xl border border-dashed border-hairline-strong bg-surface px-4 py-10 text-center text-xs text-ink-muted">
                  当前还没有长期偏好记录。
                  <br />
                  <span className="text-[11px]">
                    可以在上方手动添加，或在对话中确认 Agent 提出的偏好建议。
                  </span>
                </div>
              ) : (
                <div className="space-y-2">
                  {preferences.map((pref) => {
                    const isAvoid = pref.polarity === 'avoid';
                    const score = pref.score ?? pref.confidence;
                    const isAmbiguous = ambiguousKeySet.has(pref.key);
                    return (
                      <div
                        key={pref.event_id}
                        className={`rounded-xl border bg-surface p-3.5 shadow-2xs ${
                          isAmbiguous ? 'border-warning/40 ring-1 ring-warning-soft' : 'border-hairline'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                  isAvoid
                                    ? 'bg-danger-soft text-danger ring-1 ring-danger/20'
                                    : 'bg-success-soft text-success ring-1 ring-success/20'
                                }`}
                              >
                                {isAvoid ? '避免' : '偏好'}
                              </span>
                              <code className="rounded bg-chrome px-1.5 py-0.5 font-mono text-[10.5px] text-ink-secondary ring-1 ring-hairline">
                                {pref.key}
                              </code>
                              {pref.artifact_type && (
                                <ArtifactBadge type={pref.artifact_type} size="xs" />
                              )}
                              {isAmbiguous && (
                                <span className="inline-flex items-center gap-0.5 rounded bg-warning-soft px-1.5 py-0.5 text-[10px] font-medium text-warning ring-1 ring-warning/25">
                                  <AlertTriangle className="h-2.5 w-2.5" />
                                  存在冲突
                                </span>
                              )}
                            </div>
                            <div className="mt-1.5 text-[13px] font-medium text-ink">
                              {pref.value}
                            </div>
                            {pref.note && (
                              <p className="mt-0.5 text-[11px] text-ink-muted">{pref.note}</p>
                            )}
                          </div>

                          <button
                            type="button"
                            disabled={retractingId === pref.event_id}
                            onClick={() => handleRetract(pref.event_id)}
                            title="从事件日志撤回该偏好"
                            className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-hairline bg-chrome px-2 py-1 text-[11px] font-medium text-ink-secondary transition hover:border-danger/30 hover:bg-danger-soft hover:text-danger disabled:opacity-45"
                          >
                            {retractingId === pref.event_id ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <RotateCcw className="h-3 w-3" />
                            )}
                            撤回
                          </button>
                        </div>

                        <div className="mt-2.5 flex flex-wrap items-center gap-3 border-t border-hairline pt-2 text-[10.5px] text-ink-muted">
                          {typeof score === 'number' && (
                            <span className="font-mono">权重 {score.toFixed(2)}</span>
                          )}
                          {pref.scope && <span>作用域: {pref.scope}</span>}
                          {pref.source && <span>来源: {pref.source}</span>}
                          {pref.created_at && <span>{formatRelativeTime(pref.created_at)}</span>}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: CURRENT SESSION CONTEXT */}
          {activeTab === 'context' && (
            <div className="space-y-4">
              {!sessionId ? (
                <div className="rounded-xl border border-dashed border-hairline-strong bg-surface p-8 text-center text-xs text-ink-muted">
                  请先选择一个会话查看其上下文统计。
                </div>
              ) : (
                <>
                  {/* 1. 3-Zone Watermark Meter */}
                  <div className="rounded-xl border border-hairline bg-surface p-4">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-xs font-semibold text-ink">
                            会话上下文水位
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${zoneMeta.pillClass}`}
                          >
                            {zoneMeta.label}
                          </span>
                        </div>
                        <div className="mt-1 text-[11px] text-ink-muted">
                          共 {contextStats?.message_count ?? 0} 条消息 · 约{' '}
                          <span className="font-mono font-medium text-ink-secondary">
                            {estTokens.toLocaleString()}
                          </span>{' '}
                          / {maxTokens.toLocaleString()} tokens
                        </div>
                      </div>
                      <button
                        type="button"
                        disabled={compacting || (contextStats?.message_count ?? 0) < 2}
                        onClick={handleCompact}
                        className="press-tactile inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-ink px-3 py-1.5 text-xs font-semibold text-ink-inverse hover:bg-accent disabled:opacity-45"
                      >
                        {compacting ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Minimize2 className="h-3.5 w-3.5" />
                        )}
                        压缩上下文
                      </button>
                    </div>

                    <div className="mt-3.5">
                      <div className="mb-1.5 flex items-center justify-between font-mono text-[10.5px] text-ink-muted">
                        <span>Token 预算进度</span>
                        <span className="font-semibold text-ink">{usagePct}%</span>
                      </div>

                      {/* Bar with 65% & 82% threshold markers */}
                      <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-subtle">
                        <div
                          className={`h-full w-full origin-left rounded-full transition-transform duration-300 motion-reduce:transition-none ${zoneMeta.barClass}`}
                          style={{ transform: `scaleX(${usagePct === 0 ? 0 : Math.max(0.04, usagePct / 100)})` }}
                        />
                        <div
                          title={`软裁剪阈值 (${softTrimPct}%)`}
                          className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-warning/70"
                          style={{ left: `${softTrimPct}%` }}
                        />
                        <div
                          title={`自动结构化压缩阈值 (${autoCompactPct}%)`}
                          className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-danger/85"
                          style={{ left: `${autoCompactPct}%` }}
                        />
                      </div>

                      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[10.5px] text-ink-muted">
                        <span className="font-medium text-success">
                          0–{softTrimPct}% 全量
                        </span>
                        <span className="font-medium text-warning">
                          {softTrimPct}% 软裁剪
                        </span>
                        <span className="font-medium text-danger">
                          {autoCompactPct}% 自动结构化压缩
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* 2. Token Economy & DeepSeek Cache Panel */}
                  {tokenEconomy && (
                    <div className="rounded-xl border border-hairline bg-surface p-4">
                      <div className="mb-3 flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                          <Cpu className="h-3.5 w-3.5 text-accent" />
                          Token 经济性与 DeepSeek Prefix Cache
                        </div>
                        {typeof tokenEconomy.cache_hit_tokens_total === 'number' &&
                          tokenEconomy.cache_hit_tokens_total > 0 && (
                            <span className="rounded-full bg-success-soft px-2 py-0.5 font-mono text-[10px] font-medium text-success">
                              {tokenEconomy.cache_hit_tokens_total.toLocaleString()} hit
                            </span>
                          )}
                      </div>

                      {/* 3-Metric Grid */}
                      <div className="grid grid-cols-3 gap-2">
                        <div className="rounded-lg border border-hairline bg-chrome p-2.5">
                          <div className="text-[10px] font-medium text-ink-muted">
                            Prefix Cache 命中率
                          </div>
                          <div className="mt-1 font-mono text-base font-bold text-success">
                            {cacheHitRatePct !== null ? `${cacheHitRatePct}%` : '—'}
                          </div>
                        </div>

                        <div className="rounded-lg border border-hairline bg-chrome p-2.5">
                          <div className="text-[10px] font-medium text-ink-muted">
                            累计节省 Token
                          </div>
                          <div className="mt-1 font-mono text-base font-bold text-accent">
                            {totalSavedTokens.toLocaleString()}
                          </div>
                          {(tokenEconomy.tokens_saved_by_compaction ||
                            tokenEconomy.tokens_saved_by_pruning) ? (
                            <div className="mt-0.5 truncate font-mono text-[9.5px] text-ink-muted">
                              压{(tokenEconomy.tokens_saved_by_compaction ?? 0).toLocaleString()} · 剪
                              {(tokenEconomy.tokens_saved_by_pruning ?? 0).toLocaleString()}
                            </div>
                          ) : null}
                        </div>

                        <div className="rounded-lg border border-hairline bg-chrome p-2.5">
                          <div className="text-[10px] font-medium text-ink-muted">
                            总消耗 Token
                          </div>
                          <div className="mt-1 font-mono text-base font-bold text-ink">
                            {totalConsumedTokens.toLocaleString()}
                          </div>
                          {totalConsumedTokens > 0 && (
                            <div className="mt-0.5 truncate font-mono text-[9.5px] text-ink-muted">
                              入{(tokenEconomy.prompt_tokens_total ?? 0).toLocaleString()} · 出
                              {(tokenEconomy.completion_tokens_total ?? 0).toLocaleString()}
                            </div>
                          )}
                        </div>
                      </div>

                      {/* 4-Segment Stacked Budget Bar */}
                      {budgetTotal > 0 && (
                        <div className="mt-3 border-t border-hairline pt-3">
                          <div className="mb-1.5 flex items-center justify-between text-[10.5px] text-ink-muted">
                            <span className="font-medium text-ink-secondary">Prompt 分层预算构成</span>
                            <span className="font-mono">{budgetTotal.toLocaleString()} tok</span>
                          </div>
                          <div className="flex h-2 w-full overflow-hidden rounded-full bg-subtle">
                            {budgetSegments.map((seg) => {
                              const pct = (Math.max(0, seg.tokens) / budgetTotal) * 100;
                              if (pct <= 0) return null;
                              return (
                                <div
                                  key={seg.key}
                                  title={`${seg.label}: ${seg.tokens.toLocaleString()} tokens (${Math.round(pct)}%)`}
                                  style={{ width: `${pct}%`, backgroundColor: seg.color }}
                                  className="h-full transition-opacity duration-300 motion-reduce:transition-none"
                                />
                              );
                            })}
                          </div>
                          <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[10.5px]">
                            {budgetSegments.map((seg) => (
                              <div
                                key={seg.key}
                                className="flex items-center justify-between gap-1.5 text-ink-secondary"
                              >
                                <span className="inline-flex min-w-0 items-center gap-1.5 truncate">
                                  <span
                                    className="h-2 w-2 shrink-0 rounded-xs"
                                    style={{ backgroundColor: seg.color }}
                                  />
                                  <span className="truncate">{seg.label}</span>
                                </span>
                                <span className="shrink-0 font-mono text-[10px] text-ink-muted">
                                  {seg.tokens.toLocaleString()}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {/* 3. Pinned Workspace Ground-Truth Card */}
                  {pinnedCard && (
                    <div className="rounded-xl border border-accent-border bg-surface p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <Pin className="h-3.5 w-3.5 shrink-0 text-accent" />
                          <span className="text-xs font-semibold text-ink">
                            磁盘工作区真源 (Pinned Ground Truth)
                          </span>
                        </div>
                        {pinnedCard.artifact_type && (
                          <ArtifactBadge type={pinnedCard.artifact_type} size="xs" />
                        )}
                      </div>

                      <div className="mt-2 rounded-lg border border-hairline bg-chrome p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="truncate text-[13px] font-semibold text-ink">
                            {pinnedCard.title || '当前工作区产物'}
                          </div>
                          {pinnedCard.qa_status && (
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                                pinnedCard.qa_status === 'passed'
                                  ? 'bg-success-soft text-success'
                                  : 'bg-warning-soft text-warning'
                              }`}
                            >
                              {pinnedCard.qa_status === 'passed' && (
                                <CheckCircle2 className="h-2.5 w-2.5" />
                              )}
                              QA: {pinnedCard.qa_status}
                            </span>
                          )}
                        </div>

                        <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[10.5px] text-ink-muted">
                          {pinnedCard.template_id && (
                            <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-ink-secondary ring-1 ring-hairline">
                              {pinnedCard.template_id}
                            </span>
                          )}
                          {typeof pinnedCard.item_count === 'number' && (
                            <span className="font-mono">共 {pinnedCard.item_count} 项结构</span>
                          )}
                        </div>

                        {pinnedCard.items_preview && pinnedCard.items_preview.length > 0 && (
                          <div className="mt-2.5 space-y-1 border-t border-hairline pt-2">
                            {pinnedCard.items_preview.slice(0, 8).map((item, idx) => (
                              <div
                                key={idx}
                                className="flex items-center gap-2 text-[11px] text-ink-secondary"
                              >
                                <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded bg-accent-soft font-mono text-[9.5px] font-semibold text-accent">
                                  {idx + 1}
                                </span>
                                <span className="truncate">{item}</span>
                              </div>
                            ))}
                            {pinnedCard.items_preview.length > 8 && (
                              <div className="pl-6 text-[10.5px] text-ink-muted">
                                另有 {pinnedCard.items_preview.length - 8} 项...
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                      <p className="mt-2 text-[10.5px] leading-relaxed text-ink-muted">
                        每轮均从磁盘实时读取产物状态注入 Layer 2，即便多轮压缩也不会发生内容漂移。
                      </p>
                    </div>
                  )}

                  {/* 4. 6-Slot Structured Anchor Viewer & Compaction Log */}
                  <div className="rounded-xl border border-hairline bg-surface p-4">
                    <div className="mb-2.5 flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                        <Archive className="h-3.5 w-3.5 text-accent" />
                        {hasStructuredAnchor(structuredAnchor)
                          ? '6 槽结构化工作记忆锚点'
                          : '历史对话压缩摘要'}
                      </div>
                      {hasStructuredAnchor(structuredAnchor) && rawSummaryText && (
                        <button
                          type="button"
                          onClick={() => setShowRawSummary((v) => !v)}
                          className="inline-flex items-center gap-0.5 text-[10.5px] font-medium text-ink-muted hover:text-accent"
                        >
                          {showRawSummary ? '隐藏文本摘要' : '查看文本摘要'}
                          {showRawSummary ? (
                            <ChevronDown className="h-3 w-3" />
                          ) : (
                            <ChevronRight className="h-3 w-3" />
                          )}
                        </button>
                      )}
                    </div>

                    {hasStructuredAnchor(structuredAnchor) && structuredAnchor ? (
                      <div className="space-y-2.5 text-xs">
                        {structuredAnchor.goal_and_audience && (
                          <div className="rounded-lg border border-hairline bg-chrome p-2.5">
                            <div className="text-[11px] font-semibold text-ink-muted">
                              目标受众
                            </div>
                            <p className="mt-1 leading-relaxed text-ink">
                              {structuredAnchor.goal_and_audience}
                            </p>
                          </div>
                        )}

                        {structuredAnchor.artifact_state && (
                          <div className="rounded-lg border border-hairline bg-chrome p-2.5">
                            <div className="text-[11px] font-semibold text-ink-muted">
                              产物状态
                            </div>
                            <p className="mt-1 leading-relaxed text-ink">
                              {structuredAnchor.artifact_state}
                            </p>
                          </div>
                        )}

                        {structuredAnchor.locked_constraints &&
                          structuredAnchor.locked_constraints.length > 0 && (
                            <div>
                              <div className="mb-1 text-[11px] font-semibold text-success">
                                锁定约束
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                {structuredAnchor.locked_constraints.map((c, idx) => (
                                  <span
                                    key={idx}
                                    className="rounded-md bg-success-soft px-2 py-0.5 text-[11px] font-medium text-success ring-1 ring-success/20"
                                  >
                                    {c}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                        {structuredAnchor.verified_facts &&
                          structuredAnchor.verified_facts.length > 0 && (
                            <div>
                              <div className="mb-1 text-[11px] font-semibold text-ink-muted">
                                已核验事实
                              </div>
                              <ul className="space-y-0.5 text-[11.5px] text-ink-secondary">
                                {structuredAnchor.verified_facts.map((fact, idx) => (
                                  <li key={idx} className="leading-relaxed">
                                    · {fact}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}

                        {structuredAnchor.pending_decisions &&
                          structuredAnchor.pending_decisions.length > 0 && (
                            <div>
                              <div className="mb-1 text-[11px] font-semibold text-warning">
                                待决项
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                {structuredAnchor.pending_decisions.map((item, idx) => (
                                  <span
                                    key={idx}
                                    className="rounded-md bg-warning-soft px-2 py-0.5 text-[11px] text-warning ring-1 ring-warning/25"
                                  >
                                    {item}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                        {structuredAnchor.rejected_directions &&
                          structuredAnchor.rejected_directions.length > 0 && (
                            <div>
                              <div className="mb-1 text-[11px] font-semibold text-danger">
                                已否决方向
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                {structuredAnchor.rejected_directions.map((rej, idx) => (
                                  <span
                                    key={idx}
                                    className="rounded-md bg-danger-soft px-2 py-0.5 text-[11px] font-medium text-danger ring-1 ring-danger/20"
                                  >
                                    {rej}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                        {showRawSummary && rawSummaryText && (
                          <div className="rounded-lg bg-chrome p-2.5 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-ink-secondary ring-1 ring-hairline">
                            {rawSummaryText}
                          </div>
                        )}
                      </div>
                    ) : rawSummaryText ? (
                      <div className="rounded-lg bg-chrome p-3 text-xs leading-relaxed whitespace-pre-wrap text-ink-secondary ring-1 ring-hairline">
                        {rawSummaryText}
                      </div>
                    ) : (
                      <p className="text-xs leading-relaxed text-ink-muted">
                        当前会话尚未触发压缩。当窗口达到 {autoCompactPct}% 水位时会自动提炼 6 槽结构化锚点，也可随时点击上方「压缩上下文」手动触发。
                      </p>
                    )}

                    {/* Recent Compaction Audit Log */}
                    {compactionHistory.length > 0 && (
                      <div className="mt-3.5 border-t border-hairline pt-3">
                        <div className="mb-2 text-[11px] font-semibold text-ink-muted">
                          最近压缩审计日志 ({compactionHistory.length})
                        </div>
                        <div className="space-y-1.5">
                          {compactionHistory.slice(0, 6).map((entry, idx) => (
                            <div
                              key={entry.id ?? idx}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-hairline bg-chrome px-2.5 py-1.5 text-[11px]"
                            >
                              <div className="flex items-center gap-1.5">
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[9.5px] font-semibold ${
                                    entry.trigger === 'auto'
                                      ? 'bg-accent-soft text-accent'
                                      : 'bg-success-soft text-success'
                                  }`}
                                >
                                  {entry.trigger === 'auto' ? '自动' : '手动'}
                                </span>
                                <span className="text-ink-secondary">
                                  归档 {entry.compacted_count} 条
                                </span>
                                <span className="font-mono text-[10.5px] font-semibold text-success">
                                  -{entry.tokens_saved.toLocaleString()} tok
                                </span>
                              </div>
                              <div className="flex items-center gap-2 font-mono text-[10px] text-ink-muted">
                                <span>
                                  {entry.tokens_before.toLocaleString()}→
                                  {entry.tokens_after.toLocaleString()}
                                </span>
                                {entry.created_at && (
                                  <span>{formatRelativeTime(entry.created_at)}</span>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  {/* Active Uploaded Sources */}
                  <div className="rounded-xl border border-hairline bg-surface p-4">
                    <div className="mb-2.5 text-xs font-semibold text-ink">
                      已载入参考资料 ({sessionFiles.length})
                    </div>
                    {sessionFiles.length === 0 ? (
                      <p className="text-xs text-ink-muted">
                        当前会话暂未上传文件。支持 PDF、DOCX、XLSX、PPTX、Markdown、CSV 与参考配色图。
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {sessionFiles.map((f) => (
                          <div
                            key={f.id}
                            className="rounded-lg border border-hairline bg-chrome px-3 py-2 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="truncate font-medium text-ink">
                                {f.filename}
                              </span>
                              <span className="shrink-0 font-mono text-[10.5px] text-ink-muted">
                                {formatBytes(f.size_bytes)}
                              </span>
                            </div>
                            <p className="mt-0.5 line-clamp-2 text-[11px] text-ink-muted">
                              {f.summary}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              )}
            </div>
          )}

          {/* TAB 3: PAST DELIVERIES */}
          {activeTab === 'deliveries' && (
            <div className="space-y-2">
              {deliveries.length === 0 ? (
                <div className="rounded-xl border border-dashed border-hairline-strong bg-surface px-4 py-10 text-center text-xs text-ink-muted">
                  暂无历史交付索引记录 (`delivery-index.json`)。
                </div>
              ) : (
                deliveries.map((d, idx) => (
                  <div
                    key={d.id || d.event_id || idx}
                    className="rounded-xl border border-hairline bg-surface p-3.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="truncate text-xs font-semibold text-ink">
                          {d.title || d.filename || d.workspace_name || '未命名产物'}
                        </div>
                        {d.workspace_name && (
                          <div className="mt-0.5 font-mono text-[10.5px] text-ink-muted">
                            {d.workspace_name}
                          </div>
                        )}
                      </div>
                      {d.artifact_type && <ArtifactBadge type={d.artifact_type} size="xs" />}
                    </div>
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-[10.5px] text-ink-muted">
                      {d.scenario && <span>场景: {d.scenario}</span>}
                      {d.template_id && (
                        <span className="rounded bg-chrome px-1.5 py-0.5 font-mono ring-1 ring-hairline">
                          {d.template_id}
                        </span>
                      )}
                      {(d.created_at || d.timestamp) && (
                        <span>{formatRelativeTime(d.created_at || d.timestamp)}</span>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
