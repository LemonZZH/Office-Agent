import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowUp,
  Brain,
  Check,
  ChevronDown,
  Clock,
  LayoutGrid,
  ListChecks,
  Loader2,
  Palette,
  Paperclip,
  ScanEye,
  SlidersHorizontal,
  Square,
  Target,
  UploadCloud,
  X,
} from 'lucide-react';
import type {
  ArtifactPayload,
  ArtifactType,
  ChatMessage,
  ContextStats,
  MemorySuggestion,
  OutlinePreview,
  PinnedTarget,
  SessionSummary,
  StudioTemplate,
  UploadedFile,
} from '../types/studio';
import { MarkdownContent } from '../lib/markdown';
import {
  ArtifactBadge,
  ArtifactIcon,
  extractTemplateColors,
  formatBytes,
  formatRelativeTime,
  getArtifactMeta,
} from './ArtifactBadge';
import { InlineArtifactCard } from './InlineArtifactCard';
import { MemorySuggestionCard } from './MemorySuggestionCard';
import { ProcessTimeline } from './ProcessTimeline';
import type { WorkbenchTab } from './WorkbenchPane';

function getTemplateQuickPrompt(tpl: StudioTemplate): string {
  if (tpl.artifact_type === 'pptx') {
    return `请使用「${tpl.name}」风格，制作一份 6–8 页专业演示文稿（${tpl.scenario || '商业汇报'}），包含清晰标题页、核心指标卡、对比结构、数据图表与行动路线图。`;
  }
  if (tpl.artifact_type === 'docx') {
    return `请使用「${tpl.name}」风格，撰写一份结构完整的专业 Word 文档（${tpl.scenario || '技术/业务方案'}），包含自动目录、关键指标表、内嵌可视化图表、架构图与风险对策。`;
  }
  return `请使用「${tpl.name}」风格，构建一份多 Sheet 联动的 Excel 工作簿（${tpl.scenario || '经营分析模型'}），包含总览看板、明细表（含 SUM/AVERAGE/同比动态公式）与对比图表。`;
}

/**
 * Miniature visual preview of a template — Keynote slide, A4 editorial doc, or spreadsheet grid.
 * Renders real palette geometry & typography proportions instead of generic text-only cards.
 */
const LaunchpadTemplateThumbnail: React.FC<{ template: StudioTemplate }> = ({ template }) => {
  const c = extractTemplateColors(template);

  if (template.artifact_type === 'pptx') {
    return (
      <div
        className="relative aspect-[16/10] w-full overflow-hidden rounded-lg p-4 shadow-[inset_0_0_0_1px_rgba(15,17,21,0.08)]"
        style={{ backgroundColor: c.bg, color: c.text }}
      >
        <div className="flex items-center justify-between">
          <span
            className="h-1 w-7 rounded-full"
            style={{ backgroundColor: c.accent }}
          />
          <span className="font-mono text-[9px] opacity-55">16:9</span>
        </div>
        <div
          className="mt-3 line-clamp-1 text-[13px] font-semibold tracking-[-0.02em]"
          style={{ color: c.text }}
        >
          {template.name}
        </div>
        <div
          className="mt-0.5 line-clamp-1 text-[10px] opacity-75"
          style={{ color: c.muted }}
        >
          {template.scenario || template.description || '演示文稿视觉模板'}
        </div>
        <div className="mt-4 grid grid-cols-3 gap-2">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="rounded-md p-2"
              style={{
                backgroundColor: c.surface,
                boxShadow: `inset 0 2px 0 0 ${i === 1 ? c.accent : c.primary}`,
              }}
            >
              <div
                className="h-1.5 w-7 rounded-xs opacity-85"
                style={{ backgroundColor: i === 1 ? c.accent : c.primary }}
              />
              <div
                className="mt-1.5 h-1 w-full rounded-xs opacity-25"
                style={{ backgroundColor: c.text }}
              />
              <div
                className="mt-1 h-1 w-2/3 rounded-xs opacity-15"
                style={{ backgroundColor: c.text }}
              />
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (template.artifact_type === 'docx') {
    return (
      <div className="relative aspect-[16/10] w-full overflow-hidden rounded-lg bg-[#ECECEF] p-3 shadow-[inset_0_0_0_1px_rgba(15,17,21,0.08)]">
        <div className="mx-auto flex h-full w-[76%] flex-col rounded bg-white p-3 shadow-[0_4px_14px_-4px_rgba(15,17,21,0.14)]">
          <div className="flex items-center justify-between border-b border-black/[0.08] pb-1.5">
            <div className="h-2 w-24 rounded-xs" style={{ backgroundColor: c.primary }} />
            <div className="h-1.5 w-6 rounded-xs" style={{ backgroundColor: c.accent }} />
          </div>
          <div className="mt-2.5 space-y-1.5">
            <div className="h-1 w-full rounded-[2px] bg-black/[0.12]" />
            <div className="h-1 w-5/6 rounded-[2px] bg-black/[0.09]" />
            <div className="h-1 w-3/4 rounded-[2px] bg-black/[0.09]" />
          </div>
          <div className="mt-auto grid grid-cols-3 gap-1.5 pt-2">
            <div className="h-4 rounded-xs opacity-90" style={{ backgroundColor: c.primary }} />
            <div className="h-4 rounded-xs opacity-65" style={{ backgroundColor: c.primary }} />
            <div className="h-4 rounded-xs opacity-80" style={{ backgroundColor: c.accent }} />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-lg bg-white p-3 shadow-[inset_0_0_0_1px_rgba(15,17,21,0.1)]">
      <div
        className="flex items-center justify-between rounded-t px-2.5 py-1.5 text-[10px] font-medium text-white"
        style={{ backgroundColor: c.primary }}
      >
        <span className="truncate">{template.name}</span>
        <span className="font-mono text-[9px] opacity-80">fx SUM</span>
      </div>
      <div className="mt-1 grid grid-cols-4 gap-px bg-black/[0.08]">
        {[0, 1, 2, 3, 4].map((row) =>
          [0, 1, 2, 3].map((col) => (
            <div
              key={`${row}-${col}`}
              className="h-4 px-1.5 py-1"
              style={{
                backgroundColor: row === 0 ? c.surface : '#FFFFFF',
              }}
            >
              <div
                className="h-1.5 rounded-full"
                style={{
                  width: col === 0 ? '72%' : '52%',
                  backgroundColor: col === 3 && row > 0 ? c.accent : '#9CA3AF',
                  opacity: col === 3 && row > 0 ? 0.85 : 0.45,
                }}
              />
            </div>
          )),
        )}
      </div>
    </div>
  );
};

interface ChatPanelProps {
  sessionTitle: string;
  messages: ChatMessage[];
  files: UploadedFile[];
  uploadingFiles: string[];
  templates: StudioTemplate[];
  recentSessions?: SessionSummary[];
  onSelectRecentSession?: (id: string) => void;
  artifactType: ArtifactType;
  selectedTemplate: StudioTemplate | null;
  useReasoner: boolean;
  enableVisualCritic: boolean;
  requireOutlineApproval: boolean;
  hasVlmConfigured?: boolean;
  isStreaming: boolean;
  contextStats?: ContextStats;
  workbenchOpen: boolean;
  hasArtifact: boolean;
  pinnedTarget?: PinnedTarget | null;
  onPinTarget: (target: PinnedTarget) => void;
  onClearPinnedTarget: () => void;
  onExtractTemplateFromFile: (file: UploadedFile) => Promise<void>;
  onArtifactTypeChange: (type: ArtifactType) => void;
  onClearTemplate: () => void;
  onSelectTemplateQuick: (tpl: StudioTemplate) => void;
  onOpenTemplates: () => void;
  onToggleReasoner: () => void;
  onToggleVisualCritic: () => void;
  onToggleOutlineApproval: () => void;
  onResumeApproval: (
    messageId: string,
    runId: string,
    approved: boolean,
    editedOutline?: OutlinePreview,
    feedback?: string,
  ) => void;
  onSendMessage: (
    text: string,
    overrides?: { artifactType?: ArtifactType; templateId?: string | null },
  ) => void;
  onStopStreaming: () => void;
  onUploadFiles: (fileList: FileList | File[]) => void;
  onOpenWorkbench: (artifact?: ArtifactPayload, tab?: WorkbenchTab) => void;
  onToggleWorkbench: () => void;
  onSaveAsTemplate: () => void;
  onAcceptMemory: (messageId: string, suggestion: MemorySuggestion) => Promise<void>;
  onDismissMemory: (messageId: string, suggestionId: string) => void;
  onOpenContextDrawer: () => void;
  onOpenMobileSidebar: () => void;
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  files,
  uploadingFiles,
  templates,
  recentSessions = [],
  onSelectRecentSession,
  artifactType,
  selectedTemplate,
  useReasoner,
  enableVisualCritic,
  requireOutlineApproval,
  hasVlmConfigured,
  isStreaming,
  pinnedTarget,
  onPinTarget,
  onClearPinnedTarget,
  onExtractTemplateFromFile,
  onArtifactTypeChange,
  onClearTemplate,
  onSelectTemplateQuick,
  onOpenTemplates,
  onToggleReasoner,
  onToggleVisualCritic,
  onToggleOutlineApproval,
  onResumeApproval,
  onSendMessage,
  onStopStreaming,
  onUploadFiles,
  onOpenWorkbench,
  onSaveAsTemplate,
  onAcceptMemory,
  onDismissMemory,
}) => {
  const [input, setInput] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [openMenu, setOpenMenu] = useState<'format' | 'options' | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const composerRef = useRef<HTMLDivElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const [extractState, setExtractState] = useState<Record<string, 'loading' | 'done'>>({});

  useEffect(() => {
    if (!openMenu) return;
    const onPointerDown = (e: MouseEvent) => {
      if (composerRef.current && !composerRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpenMenu(null);
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [openMenu]);

  const handleExtract = async (f: UploadedFile) => {
    if (extractState[f.id]) return;
    setExtractState((prev) => ({ ...prev, [f.id]: 'loading' }));
    try {
      await onExtractTemplateFromFile(f);
      setExtractState((prev) => ({ ...prev, [f.id]: 'done' }));
    } catch {
      setExtractState((prev) => {
        const next = { ...prev };
        delete next[f.id];
        return next;
      });
    }
  };

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: isStreaming ? 'auto' : 'smooth' });
  }, [messages, isStreaming]);

  useEffect(() => {
    if (pinnedTarget) textareaRef.current?.focus();
  }, [pinnedTarget]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 156)}px`;
  }, [input]);

  const handleSubmit = () => {
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    onSendMessage(trimmed);
    setInput('');
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      onUploadFiles(e.dataTransfer.files);
    }
  };

  const isLaunchpad = messages.length === 0;

  const launchpadTemplates = useMemo(() => {
    const list =
      artifactType === 'auto'
        ? templates
        : templates.filter((t) => t.artifact_type === artifactType);
    return list.slice(0, 9);
  }, [templates, artifactType]);

  // Shared Signature Composer (Cursor / Linear / Apple-grade: pure white surface, 3 clean left controls + 1 pinned send CTA)
  const renderComposer = (variant: 'launchpad' | 'copilot') => {
    const activeFormatMeta = getArtifactMeta(artifactType);
    const activeOptionNames = [
      useReasoner ? 'R1' : null,
      enableVisualCritic ? '审片' : null,
      requireOutlineApproval ? '先审' : null,
    ].filter((x): x is string => Boolean(x));
    const optionsButtonLabel =
      activeOptionNames.length === 0
        ? '选项'
        : activeOptionNames.length === 1
          ? activeOptionNames[0]
          : `选项 · ${activeOptionNames.length}`;
    const popoverDirClass =
      variant === 'launchpad'
        ? 'top-full mt-2 origin-top-left'
        : 'bottom-full mb-2 origin-bottom-left';
    const tplColors = selectedTemplate ? extractTemplateColors(selectedTemplate) : null;

    return (
      <div ref={composerRef} className="relative">
        {(files.length > 0 || uploadingFiles.length > 0) && (
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            {uploadingFiles.map((fname, idx) => (
              <div
                key={`up-${idx}`}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#EFF4FF] px-2.5 py-1 text-[11.5px] text-[#1D4ED8]"
              >
                <Loader2 className="h-3 w-3 animate-spin" />
                正在解析 {fname}...
              </div>
            ))}
            {files.map((f) => (
              <div
                key={f.id}
                title={f.summary}
                className="inline-flex max-w-[240px] items-center gap-1.5 rounded-full border border-black/[0.08] bg-white px-2.5 py-1 text-[11.5px] text-[#0F1115]"
              >
                <Paperclip className="h-3 w-3 shrink-0 text-[#525866]" />
                <span className="truncate font-medium">{f.filename}</span>
                <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#868C98]">
                  {formatBytes(f.size_bytes)}
                </span>
                {((f.palette_hint && f.palette_hint.length > 0) || f.pptx_theme_hint) && (
                  <button
                    type="button"
                    onClick={() => void handleExtract(f)}
                    disabled={Boolean(extractState[f.id])}
                    title="将该文件的配色与主题提取为可复用模板"
                    className={`ml-0.5 inline-flex shrink-0 items-center gap-1 rounded-full px-1.5 py-0.5 text-[10.5px] font-medium transition-colors ${
                      extractState[f.id] === 'done'
                        ? 'bg-[#ECFDF5] text-[#047857]'
                        : 'bg-black/[0.06] text-[#0F1115] hover:bg-black/[0.1] disabled:opacity-60'
                    }`}
                  >
                    {extractState[f.id] === 'loading' ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : extractState[f.id] === 'done' ? (
                      <Check className="h-3 w-3" />
                    ) : (
                      <Palette className="h-3 w-3" />
                    )}
                    {extractState[f.id] === 'done' ? '已提取' : '提取模板'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Continuous Pure-White Elevated Sheet (Zero Gray Footer Slab) */}
        <div
          className={`relative rounded-2xl bg-white transition-shadow duration-150 ${
            variant === 'launchpad'
              ? 'shadow-[0_2px_14px_-3px_rgba(15,17,21,0.08),0_0_0_1px_rgba(15,17,21,0.1)] focus-within:shadow-[0_8px_28px_-8px_rgba(15,17,21,0.14),0_0_0_1.5px_#0F1115]'
              : 'shadow-[0_2px_10px_-3px_rgba(15,17,21,0.06),0_0_0_1px_rgba(15,17,21,0.11)] focus-within:shadow-[0_6px_20px_-6px_rgba(15,17,21,0.12),0_0_0_1.5px_#0F1115]'
          }`}
        >
          {/* Zone 1: Active Context Chips (Only shown when @Target or Template is selected) */}
          {(pinnedTarget || selectedTemplate) && (
            <div className="flex flex-wrap items-center gap-1.5 px-3.5 pt-2.5 pb-0">
              {pinnedTarget && (
                <span className="inline-flex max-w-full items-center gap-1 rounded-full bg-[#EFF4FF] pl-2.5 pr-1 py-0.5 text-[11px] font-medium text-[#1D4ED8]">
                  <Target className="h-3 w-3 shrink-0" />
                  <span className="truncate font-mono">@{pinnedTarget.label}</span>
                  <button
                    type="button"
                    onClick={onClearPinnedTarget}
                    title="取消锚定"
                    aria-label="取消锚定目标"
                    className="rounded-full p-0.5 hover:bg-black/[0.08]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              )}
              {selectedTemplate && tplColors && (
                <span className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-[#F3F4F6] pl-2 pr-1 py-0.5 text-[11px] font-medium text-[#272B33]">
                  <button
                    type="button"
                    onClick={onOpenTemplates}
                    className="inline-flex min-w-0 items-center gap-1.5 hover:text-[#0F1115]"
                  >
                    <span className="flex shrink-0 items-center gap-0.5">
                      <span
                        className="h-2.5 w-2 rounded-[2px] ring-1 ring-black/15"
                        style={{ backgroundColor: tplColors.bg }}
                      />
                      <span
                        className="h-2.5 w-2 rounded-[2px] ring-1 ring-black/15"
                        style={{ backgroundColor: tplColors.primary }}
                      />
                    </span>
                    <span className="max-w-[160px] truncate">{selectedTemplate.name}</span>
                  </button>
                  <button
                    type="button"
                    onClick={onClearTemplate}
                    aria-label="清除模板"
                    className="rounded-full p-0.5 text-[#525866] hover:bg-black/[0.08] hover:text-[#0F1115]"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              )}
            </div>
          )}

          {/* Zone 2: Airy Breathing Textarea */}
          <div className={variant === 'launchpad' ? 'px-4 pt-3 pb-1.5' : 'px-3.5 pt-2.5 pb-1'}>
            <textarea
              ref={textareaRef}
              aria-label="输入文档制作或修改需求"
              enterKeyHint="send"
              rows={variant === 'launchpad' ? 2 : 1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                pinnedTarget
                  ? `针对 ${pinnedTarget.label} 输入修改要求...`
                  : variant === 'launchpad'
                    ? '输入主题、粘贴大纲或拖入资料，直接生成 PPT / Word / Excel...'
                    : '输入修改要求，或拖入参考资料...'
              }
              className={`max-h-36 min-h-[36px] w-full resize-none rounded bg-transparent text-[15px] leading-snug text-[#0F1115] placeholder:text-[#868C98] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#1D4ED8] sm:text-[13.5px] sm:leading-relaxed ${
                input ? 'overflow-y-auto' : 'overflow-y-hidden'
              }`}
            />
          </div>

          {/* Zone 3: Ultra-Clean Action Bar (3 Crisp Left Controls + 1 Right-Pinned Send CTA) */}
          <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5 pt-1">
            <div className="flex items-center gap-1">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.docx,.xlsx,.xlsm,.pptx,.md,.txt,.csv,.json,.png,.jpg,.jpeg,.webp"
                onChange={(e) => {
                  if (e.target.files && e.target.files.length > 0) {
                    onUploadFiles(e.target.files);
                    e.target.value = '';
                  }
                }}
                className="hidden"
              />

              {/* 1. Attach File */}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                title="上传参考资料（PDF / Word / Excel / PPT / Markdown / 图片）"
                aria-label="上传参考资料"
                className="press-tactile flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[#525866] hover:bg-black/[0.06] hover:text-[#0F1115]"
              >
                <Paperclip className="h-4 w-4" />
              </button>

              {/* 2. Format Dropdown Picker (Replaces 4 noisy inline buttons) */}
              <div className="relative">
                <button
                  type="button"
                  aria-haspopup="menu"
                  aria-expanded={openMenu === 'format'}
                  onClick={() => setOpenMenu((m) => (m === 'format' ? null : 'format'))}
                  className="press-tactile inline-flex h-8 items-center gap-1.5 rounded-full bg-[#F3F4F6] px-2.5 text-[12px] font-medium text-[#0F1115] hover:bg-[#E8EAEE]"
                >
                  <ArtifactIcon type={artifactType} className={`h-3.5 w-3.5 shrink-0 ${activeFormatMeta.text}`} />
                  <span>{artifactType === 'auto' ? '智能' : activeFormatMeta.short}</span>
                  <ChevronDown className="h-3 w-3 text-[#868C98]" />
                </button>

                {openMenu === 'format' && (
                  <div
                    role="menu"
                    aria-label="选择文档格式"
                    className={`absolute left-0 z-30 w-48 rounded-xl bg-white p-1.5 shadow-[0_12px_36px_-8px_rgba(15,17,21,0.22),0_0_0_1px_rgba(15,17,21,0.08)] animate-modal-in motion-reduce:animate-none ${popoverDirClass}`}
                  >
                    {(
                      [
                        { id: 'auto', label: '智能判断', desc: '按需求自动匹配格式' },
                        { id: 'pptx', label: 'PPTX 演示文稿', desc: '16:9 高清幻灯片与动效' },
                        { id: 'docx', label: 'DOCX 方案文档', desc: '含目录、表格与插图' },
                        { id: 'xlsx', label: 'XLSX 数据表格', desc: '多表联动公式与图表' },
                      ] as const
                    ).map((opt) => {
                      const active = artifactType === opt.id;
                      const m = getArtifactMeta(opt.id);
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          role="menuitemradio"
                          aria-checked={active}
                          onClick={() => {
                            onArtifactTypeChange(opt.id);
                            setOpenMenu(null);
                          }}
                          className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left transition-colors ${
                            active ? 'bg-[#F3F4F6] text-[#0F1115]' : 'text-[#373C47] hover:bg-[#F7F7F8]'
                          }`}
                        >
                          <div className="flex min-w-0 items-center gap-2">
                            <ArtifactIcon type={opt.id} className={`h-3.5 w-3.5 shrink-0 ${m.text}`} />
                            <div className="min-w-0">
                              <div className="truncate text-[12px] font-medium">{opt.label}</div>
                              <div className="truncate text-[10.5px] text-[#868C98]">{opt.desc}</div>
                            </div>
                          </div>
                          {active && <Check className="h-3.5 w-3.5 shrink-0 text-[#0F1115]" />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* 3. Generation Options Popover (Replaces 3 cryptic mystery icons with clear iOS switches) */}
              <div className="relative">
                <button
                  type="button"
                  aria-haspopup="menu"
                  aria-expanded={openMenu === 'options'}
                  onClick={() => setOpenMenu((m) => (m === 'options' ? null : 'options'))}
                  className={`press-tactile inline-flex h-8 items-center gap-1.5 rounded-full px-2.5 text-[12px] font-medium transition-colors ${
                    activeOptionNames.length > 0
                      ? 'bg-[#EFF4FF] text-[#1D4ED8] hover:bg-[#E1EBFF]'
                      : 'text-[#525866] hover:bg-black/[0.05] hover:text-[#0F1115]'
                  }`}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5 shrink-0" />
                  <span>{optionsButtonLabel}</span>
                </button>

                {openMenu === 'options' && (
                  <div
                    role="menu"
                    aria-label="生成选项设置"
                    className={`absolute left-1/2 z-30 w-[264px] -translate-x-1/2 rounded-xl bg-white p-1.5 shadow-[0_12px_36px_-8px_rgba(15,17,21,0.22),0_0_0_1px_rgba(15,17,21,0.08)] animate-modal-in motion-reduce:animate-none sm:left-0 sm:translate-x-0 ${popoverDirClass}`}
                  >
                    <div className="px-2.5 pt-1 pb-1.5 text-[11px] font-medium text-[#868C98]">
                      生成策略
                    </div>

                    <button
                      type="button"
                      role="menuitemcheckbox"
                      aria-checked={useReasoner}
                      onClick={onToggleReasoner}
                      className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-[#F7F7F8]"
                    >
                      <div className="flex min-w-0 items-start gap-2">
                        <Brain className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#C2410C]" />
                        <div className="min-w-0">
                          <div className="text-[12px] font-medium text-[#0F1115]">R1 深度规划</div>
                          <div className="text-[10.5px] text-[#868C98]">先推演叙事大纲与推理链</div>
                        </div>
                      </div>
                      <span
                        className={`relative inline-flex h-4.5 w-8 shrink-0 items-center rounded-full transition-colors ${
                          useReasoner ? 'bg-[#0F1115]' : 'bg-black/[0.15]'
                        }`}
                      >
                        <span
                          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow-2xs transition-transform ${
                            useReasoner ? 'translate-x-4' : 'translate-x-0.5'
                          }`}
                        />
                      </span>
                    </button>

                    <button
                      type="button"
                      role="menuitemcheckbox"
                      aria-checked={enableVisualCritic}
                      onClick={onToggleVisualCritic}
                      className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-[#F7F7F8]"
                    >
                      <div className="flex min-w-0 items-start gap-2">
                        <ScanEye className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#047857]" />
                        <div className="min-w-0">
                          <div className="text-[12px] font-medium text-[#0F1115]">视觉审片</div>
                          <div className="text-[10.5px] text-[#868C98]">
                            {hasVlmConfigured ? 'VLM 多模态自动巡检排版配色' : '本地启发式巡检排版与留白'}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`relative inline-flex h-4.5 w-8 shrink-0 items-center rounded-full transition-colors ${
                          enableVisualCritic ? 'bg-[#0F1115]' : 'bg-black/[0.15]'
                        }`}
                      >
                        <span
                          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow-2xs transition-transform ${
                            enableVisualCritic ? 'translate-x-4' : 'translate-x-0.5'
                          }`}
                        />
                      </span>
                    </button>

                    <button
                      type="button"
                      role="menuitemcheckbox"
                      aria-checked={requireOutlineApproval}
                      onClick={onToggleOutlineApproval}
                      className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-[#F7F7F8]"
                    >
                      <div className="flex min-w-0 items-start gap-2">
                        <ListChecks className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#B45309]" />
                        <div className="min-w-0">
                          <div className="text-[12px] font-medium text-[#0F1115]">大纲先审</div>
                          <div className="text-[10.5px] text-[#868C98]">编译前暂停确认或修改大纲</div>
                        </div>
                      </div>
                      <span
                        className={`relative inline-flex h-4.5 w-8 shrink-0 items-center rounded-full transition-colors ${
                          requireOutlineApproval ? 'bg-[#0F1115]' : 'bg-black/[0.15]'
                        }`}
                      >
                        <span
                          className={`inline-block h-3.5 w-3.5 rounded-full bg-white shadow-2xs transition-transform ${
                            requireOutlineApproval ? 'translate-x-4' : 'translate-x-0.5'
                          }`}
                        />
                      </span>
                    </button>

                    <div className="my-1 border-t border-black/[0.06]" />

                    <button
                      type="button"
                      onClick={() => {
                        setOpenMenu(null);
                        onOpenTemplates();
                      }}
                      className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-[12px] font-medium text-[#373C47] transition-colors hover:bg-[#F7F7F8] hover:text-[#0F1115]"
                    >
                      <span className="inline-flex items-center gap-2">
                        <LayoutGrid className="h-3.5 w-3.5 text-[#525866]" />
                        {selectedTemplate ? `更换模板 (${selectedTemplate.name})` : '选择设计模板'}
                      </span>
                    </button>
                  </div>
                )}
              </div>

              {/* Quick Template trigger on wider viewports when no template is selected */}
              {!selectedTemplate && (
                <button
                  type="button"
                  onClick={onOpenTemplates}
                  title="选择设计模板"
                  className="hidden h-8 items-center gap-1 rounded-full px-2.5 text-[12px] font-medium text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115] sm:inline-flex"
                >
                  <LayoutGrid className="h-3.5 w-3.5" />
                  <span>模板</span>
                </button>
              )}
            </div>

            {/* Right: Tactile Primary Send / Stop Button (Always Pinned Bottom-Right) */}
            {isStreaming ? (
              <button
                type="button"
                onClick={onStopStreaming}
                title="停止生成"
                aria-label="停止生成"
                className="press-tactile inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full bg-[#C2410C] px-3 text-[12px] font-medium text-white hover:bg-[#9A3412]"
              >
                <Square className="h-2.5 w-2.5 fill-current" />
                停止
              </button>
            ) : variant === 'launchpad' ? (
              <button
                type="button"
                disabled={!input.trim()}
                onClick={handleSubmit}
                title="开始生成 (Enter)"
                aria-label="发送消息"
                className="press-tactile inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-full bg-[#0F1115] px-3.5 text-[12px] font-medium text-white hover:bg-[#23262E] disabled:bg-[#ECECEF] disabled:text-[#A1A6B0]"
              >
                <span>开始生成</span>
                <ArrowUp className="h-3.5 w-3.5" />
              </button>
            ) : (
              <button
                type="button"
                disabled={!input.trim()}
                onClick={handleSubmit}
                title="发送 (Enter)"
                aria-label="发送消息"
                className="press-tactile flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0F1115] text-white hover:bg-[#23262E] disabled:bg-[#ECECEF] disabled:text-[#A1A6B0]"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <main
      onDragOver={(e) => {
        e.preventDefault();
        if (!isDragging) setIsDragging(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setIsDragging(false);
      }}
      onDrop={handleDrop}
      className="relative flex h-full min-w-0 flex-1 flex-col bg-white"
    >
      {/* Drag & Drop Overlay */}
      {isDragging && (
        <div
          onDragLeave={() => setIsDragging(false)}
          className="pointer-events-none absolute inset-4 z-40 flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#1D4ED8]/50 bg-[#EFF4FF]/92 backdrop-blur-xs"
        >
          <UploadCloud className="mb-2 h-8 w-8 text-[#1D4ED8]" />
          <p className="text-sm font-medium text-[#0F1115]">松手导入参考资料</p>
          <p className="mt-1 text-xs text-[#525866]">
            PDF、DOCX、XLSX、PPTX、Markdown、CSV 与参考配色图
          </p>
        </div>
      )}

      {isLaunchpad ? (
        /* ==============================================================
           MODE 1: PRO DOCUMENT STUDIO LAUNCHPAD (Keynote / Pitch / Figma)
           Zero ChatGPT empty prompt wrapper!
           ============================================================== */
        <div className="flex-1 overflow-y-auto">
          {/* Top Architectural Creation Band */}
          <section className="border-b border-black/[0.07] bg-[#F7F7F8] px-5 py-8 sm:px-10">
            <div className="mx-auto max-w-[1040px]">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h1 className="text-[22px] font-semibold tracking-[-0.025em] text-[#0F1115] sm:text-[24px]">
                    新建演示文稿、方案文档或数据模型
                  </h1>
                  <p className="mt-1 text-[13px] text-[#525866]">
                    输入需求或从下方挑选视觉版式直接起草，全程可编辑源码、逐页定稿与版本回滚。
                  </p>
                </div>
              </div>

              {renderComposer('launchpad')}
            </div>
          </section>

          {/* Main Gallery & Recent Projects Canvas */}
          <div className="mx-auto max-w-[1040px] space-y-9 px-5 py-7 sm:px-10">
            {/* Recent Created Documents Shelf (if user has projects) */}
            {recentSessions.length > 0 && onSelectRecentSession && (
              <section>
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-[12.5px] font-semibold tracking-[-0.01em] text-[#0F1115]">
                    最近编辑的文档
                  </h2>
                </div>
                <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                  {recentSessions.map((sess) => {
                    const bType =
                      sess.last_artifact?.artifact_type ||
                      (sess.artifact_type && sess.artifact_type !== 'auto'
                        ? sess.artifact_type
                        : 'pptx');
                    return (
                      <button
                        key={sess.id}
                        type="button"
                        onClick={() => onSelectRecentSession(sess.id)}
                        className="press-tactile group flex items-start gap-2.5 rounded-xl border border-black/[0.08] bg-white p-3 text-left transition-colors hover:border-black/[0.2] hover:bg-[#FAFAFB]"
                      >
                        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#F3F4F6] text-[#373C47]">
                          <ArtifactIcon type={bType} className="h-4 w-4" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-[13px] font-medium text-[#0F1115]">
                            {sess.title}
                          </div>
                          <div className="mt-1 flex items-center gap-1.5 text-[11px] text-[#868C98]">
                            <ArtifactBadge type={bType} size="xs" />
                            <span className="inline-flex items-center gap-0.5 tabular-nums">
                              <Clock className="h-2.5 w-2.5" />
                              {formatRelativeTime(sess.updated_at || sess.created_at)}
                            </span>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </section>
            )}

            {/* Live Visual Template Gallery (Apple Keynote / Pitch Chooser Style) */}
            <section>
              <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-3">
                  <h2 className="text-[12.5px] font-semibold tracking-[-0.01em] text-[#0F1115]">
                    从设计模板开始
                  </h2>
                  <div className="inline-flex items-center gap-1 text-[11.5px]">
                    {(
                      [
                        { id: 'auto', label: '全部' },
                        { id: 'pptx', label: 'PPTX' },
                        { id: 'docx', label: 'DOCX' },
                        { id: 'xlsx', label: 'XLSX' },
                      ] as const
                    ).map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => onArtifactTypeChange(tab.id)}
                        className={`rounded-md px-2 py-0.5 font-medium transition-colors ${
                          artifactType === tab.id
                            ? 'bg-black/[0.07] text-[#0F1115]'
                            : 'text-[#868C98] hover:text-[#0F1115]'
                        }`}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={onOpenTemplates}
                  className="text-[12px] font-medium text-[#525866] transition-colors hover:text-[#0F1115]"
                >
                  查看全部 {templates.length} 套模板
                </button>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {launchpadTemplates.map((tpl) => {
                  const isSelected = selectedTemplate?.id === tpl.id;
                  return (
                    <div
                      key={tpl.id}
                      className={`group flex flex-col overflow-hidden rounded-xl border bg-white p-2.5 transition-[border-color,box-shadow] duration-150 ${
                        isSelected
                          ? 'border-[#0F1115] shadow-[0_6px_20px_-8px_rgba(15,17,21,0.18)]'
                          : 'border-black/[0.08] hover:border-black/[0.2] hover:shadow-[0_6px_18px_-8px_rgba(15,17,21,0.12)]'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => onSelectTemplateQuick(tpl)}
                        aria-label={`选择模板 ${tpl.name}`}
                        className="block w-full text-left"
                      >
                        <LaunchpadTemplateThumbnail template={tpl} />
                      </button>

                      <div className="mt-2.5 flex items-center justify-between gap-2 px-1">
                        <div className="min-w-0">
                          <div className="truncate text-[13px] font-medium text-[#0F1115]">
                            {tpl.name}
                          </div>
                          <div className="mt-0.5 truncate text-[11px] text-[#868C98]">
                            {tpl.scenario || tpl.description}
                          </div>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <ArtifactBadge type={tpl.artifact_type} size="xs" />
                          <button
                            type="button"
                            disabled={isStreaming}
                            onClick={() =>
                              onSendMessage(getTemplateQuickPrompt(tpl), {
                                artifactType: tpl.artifact_type,
                                templateId: tpl.id,
                              })
                            }
                            className="press-tactile rounded-md bg-black/[0.055] px-2 py-1 text-[11px] font-medium text-[#0F1115] opacity-100 transition-opacity hover:bg-[#0F1115] hover:text-white focus-visible:opacity-100 sm:opacity-0 sm:group-hover:opacity-100 disabled:opacity-40"
                          >
                            示例起草
                          </button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </div>
      ) : (
        /* ==============================================================
           MODE 2: COMPACT LEFT COPILOT RAIL (Pairs with 65% Right Hero Stage)
           ============================================================== */
        <>
          <div className="flex-1 overflow-y-auto overscroll-contain px-4 py-4">
            <div className="space-y-6 pb-4">
              {messages.map((msg) => {
                if (msg.role === 'user') {
                  return (
                    <div key={msg.id} className="flex justify-end">
                      <div className="max-w-[90%] rounded-xl bg-[#F3F4F6] px-3.5 py-2.5 text-[#0F1115]">
                        {(msg.template_name ||
                          (msg.artifact_type && msg.artifact_type !== 'auto') ||
                          (msg.attached_files && msg.attached_files.length > 0)) && (
                          <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[10.5px] text-[#525866]">
                            {msg.artifact_type && msg.artifact_type !== 'auto' && (
                              <ArtifactBadge type={msg.artifact_type} size="xs" />
                            )}
                            {msg.template_name && (
                              <span className="rounded bg-black/[0.06] px-1.5 py-0.5">
                                {msg.template_name}
                              </span>
                            )}
                            {msg.attached_files?.map((f, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1 rounded bg-black/[0.06] px-1.5 py-0.5"
                              >
                                <Paperclip className="h-2.5 w-2.5" />
                                {f.filename}
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="text-[13.5px] leading-[1.6] whitespace-pre-wrap break-words">
                          {msg.content}
                        </div>
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={msg.id} className="min-w-0">
                    <ProcessTimeline
                      streaming={msg.streaming}
                      model={msg.model}
                      provider={msg.provider}
                      memoryApplied={msg.memory_applied}
                      contextCompacted={msg.context_compacted}
                      thinking={msg.thinking}
                      plan={msg.plan}
                      tools={msg.tools}
                      outline={msg.outline}
                      approvalRequired={msg.approval_required}
                      approvalStatus={msg.approval_status}
                      onResumeApproval={(runId, approved, editedOutline, feedback) =>
                        onResumeApproval(msg.id, runId, approved, editedOutline, feedback)
                      }
                      progress={msg.progress}
                      visualReview={msg.visual_review}
                      durationMs={msg.duration_ms}
                    />

                    {/* Compact Artifact Delivery Strip on Desktop (No duplicate giant preview!), full card on mobile */}
                    {msg.artifact && (
                      <InlineArtifactCard
                        artifact={msg.artifact}
                        compactOnDesktop
                        onOpenWorkbench={(tab) => onOpenWorkbench(msg.artifact!, tab)}
                        onSaveAsTemplate={onSaveAsTemplate}
                        onPinTarget={onPinTarget}
                        onQuickPrompt={(prompt) => onSendMessage(prompt)}
                        disabled={isStreaming}
                      />
                    )}

                    {msg.memory_suggestions?.map((sug) => (
                      <MemorySuggestionCard
                        key={sug.id}
                        suggestion={sug}
                        onAccept={(s) => onAcceptMemory(msg.id, s)}
                        onDismiss={(id) => onDismissMemory(msg.id, id)}
                      />
                    ))}

                    {msg.error && (
                      <div className="my-2.5 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-800">
                        <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" />
                        <div className="min-w-0">
                          <div className="font-medium">执行遇到异常</div>
                          <div className="mt-0.5 whitespace-pre-wrap break-words">
                            {msg.error}
                          </div>
                        </div>
                      </div>
                    )}

                    {msg.content ? (
                      <div className="text-[13.5px] leading-[1.68] text-[#1F2329]">
                        <MarkdownContent content={msg.content} />
                      </div>
                    ) : msg.streaming ? (
                      <div className="inline-flex items-center gap-2 py-1 text-[12px] text-[#868C98]">
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1D4ED8]" />
                        <span>正在整理交付说明...</span>
                      </div>
                    ) : null}
                  </div>
                );
              })}
              <div ref={bottomRef} />
            </div>
          </div>

          {/* Docked Compact Revision Composer */}
          <div className="shrink-0 border-t border-black/[0.07] bg-white px-3 pt-2.5 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
            {renderComposer('copilot')}
          </div>
        </>
      )}
    </main>
  );
};
