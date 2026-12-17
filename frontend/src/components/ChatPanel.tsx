import React, { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowUp,
  Brain,
  Check,
  FileSpreadsheet,
  FileText,
  Layers,
  LayoutGrid,
  ListChecks,
  Loader2,
  Menu,
  PanelRight,
  Paperclip,
  Presentation,
  ScanEye,
  Sparkles,
  Square,
  Target,
  UploadCloud,
  Wand2,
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
  StudioTemplate,
  UploadedFile,
} from '../types/studio';
import { MarkdownContent } from '../lib/markdown';
import { ArtifactBadge, extractTemplateColors, formatBytes } from './ArtifactBadge';
import { InlineArtifactCard } from './InlineArtifactCard';
import { MemorySuggestionCard } from './MemorySuggestionCard';
import { ProcessTimeline } from './ProcessTimeline';
import type { WorkbenchTab } from './WorkbenchPane';

interface StarterCard {
  title: string;
  subtitle: string;
  artifactType: ArtifactType;
  templateId?: string;
  prompt: string;
  tag: string;
}

const STARTER_CARDS: StarterCard[] = [
  {
    title: '产品方案路演 PPT',
    subtitle: '8 页暖象牙商务提案，含市场数据图表与路线图',
    artifactType: 'pptx',
    templateId: 'pptx-executive-ivory',
    tag: '商业路演',
    prompt:
      '请制作一份面向企业级客户的「智能协同办公平台 2026 产品方案」路演 PPT（6-8页），采用暖象牙商务风格，包含行业痛点、核心架构、对比表格、ROI 柱状图与三阶段落地路线图。',
  },
  {
    title: '深色科技发布会 PPT',
    subtitle: '高对比深邃发布会视觉，适合新品 Launch Keynote',
    artifactType: 'pptx',
    templateId: 'pptx-midnight-keynote',
    tag: '发布会 Keynote',
    prompt:
      '请创作一场「AI Native 开发引擎 v3.0 新品发布会」深色科技感 PPT（6-8页），包含核心宣言、三大性能突破 KPI 卡片、架构对比、实测性能折线图与开发者生态路线图。',
  },
  {
    title: '架构评审方案 Word',
    subtitle: '含目录、核心指标表、高亮 Callout 与风险对策',
    artifactType: 'docx',
    templateId: 'docx-tech-spec',
    tag: '技术方案',
    prompt:
      '请撰写一份「多租户实时数据中台技术架构评审方案」Word 文档，包含项目背景、总体分层架构、SLA 核心指标表、关键技术选型对比、安全合规 Callout 提示与 12 周实施里程碑。',
  },
  {
    title: '季度经营分析 Excel',
    subtitle: '多 Sheet 动态公式模型 + 汇总图表 + KPI 看板',
    artifactType: 'xlsx',
    templateId: 'xlsx-ops-kpi',
    tag: '经营建模',
    prompt:
      '请构建一份「2026 Q1–Q4 区域业务经营分析与预算预测」Excel 工作簿，包含总览 KPI 看板、分大区季度收入成本明细（使用 SUM/AVERAGE/同比公式）以及增长趋势可视化图表。',
  },
];

interface ChatPanelProps {
  sessionTitle: string;
  messages: ChatMessage[];
  files: UploadedFile[];
  uploadingFiles: string[];
  templates: StudioTemplate[];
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
  sessionTitle,
  messages,
  files,
  uploadingFiles,
  templates,
  artifactType,
  selectedTemplate,
  useReasoner,
  enableVisualCritic,
  requireOutlineApproval,
  hasVlmConfigured,
  isStreaming,
  contextStats,
  workbenchOpen,
  hasArtifact,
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
  onToggleWorkbench,
  onSaveAsTemplate,
  onAcceptMemory,
  onDismissMemory,
  onOpenContextDrawer,
  onOpenMobileSidebar,
}) => {
  const [input, setInput] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const [extractState, setExtractState] = useState<Record<string, 'loading' | 'done'>>({});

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

  // Auto-scroll when messages update
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: isStreaming ? 'auto' : 'smooth' });
  }, [messages, isStreaming]);

  // Focus composer when a target gets pinned
  useEffect(() => {
    if (pinnedTarget) textareaRef.current?.focus();
  }, [pinnedTarget]);

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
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

  const featuredTemplates = templates.slice(0, 6);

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
      className="relative flex h-full min-w-0 flex-1 flex-col bg-[#FAF9F6]"
    >
      {/* Drag & Drop Overlay */}
      {isDragging && (
        <div
          onDragLeave={() => setIsDragging(false)}
          className="pointer-events-none absolute inset-3 z-40 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#255E57] bg-[#EBF3F1]/90 backdrop-blur-xs"
        >
          <UploadCloud className="mb-2 h-10 w-10 text-[#255E57]" />
          <p className="text-sm font-semibold text-[#18181B]">松手上传参考资料到当前对话</p>
          <p className="mt-1 text-xs text-[#52525B]">
            支持 PDF · DOCX · XLSX · PPTX · Markdown · CSV · 参考配色图片
          </p>
        </div>
      )}

      {/* Top Studio Header Bar */}
      <header className="flex h-13 shrink-0 items-center justify-between gap-3 border-b border-[#E7E5E0] bg-[#FAF9F6]/92 px-4 backdrop-blur-xs">
        <div className="flex min-w-0 items-center gap-2.5">
          <button
            type="button"
            onClick={onOpenMobileSidebar}
            className="rounded-lg p-1.5 text-[#52525B] hover:bg-[#EAE7DF] lg:hidden"
            aria-label="打开导航栏"
          >
            <Menu className="h-4.5 w-4.5" />
          </button>
          <h1 className="truncate text-sm font-semibold text-[#18181B]">
            {sessionTitle || '新建对话'}
          </h1>
          {files.length > 0 && (
            <button
              type="button"
              onClick={onOpenContextDrawer}
              className="hidden items-center gap-1 rounded-full border border-[#E7E5E0] bg-white px-2 py-0.5 text-[11px] font-medium text-[#52525B] hover:border-[#255E57]/40 sm:inline-flex"
            >
              <Paperclip className="h-3 w-3 text-[#255E57]" />
              {files.length} 份资料
            </button>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {contextStats && contextStats.message_count > 0 && (
            <button
              type="button"
              onClick={onOpenContextDrawer}
              title={
                contextStats.watermark_zone === 'red'
                  ? '红区 · 已自动压缩（点击查看上下文与 Token 经济性）'
                  : contextStats.watermark_zone === 'yellow'
                    ? '黄区 · 软裁剪省流（点击查看上下文与 Token 经济性）'
                    : '绿区 · 全量窗口（点击查看上下文与 Token 经济性）'
              }
              className="hidden items-center gap-1.5 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1 font-mono text-[11px] text-[#52525B] transition hover:border-[#255E57]/40 hover:text-[#255E57] md:inline-flex"
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  contextStats.watermark_zone === 'red'
                    ? 'bg-[#C26B3F]'
                    : contextStats.watermark_zone === 'yellow'
                      ? 'bg-[#D97706]'
                      : 'bg-[#255E57]'
                }`}
              />
              <Layers className="h-3 w-3" />
              ~{contextStats.estimated_tokens.toLocaleString()} tok
            </button>
          )}
          <button
            type="button"
            onClick={onToggleWorkbench}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              workbenchOpen
                ? 'border-[#255E57]/40 bg-[#EBF3F1] text-[#255E57]'
                : 'border-[#E7E5E0] bg-white text-[#3F3F46] hover:bg-[#F4F2EC]'
            }`}
          >
            <PanelRight className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">工作区</span>
            {hasArtifact && (
              <span className="h-1.5 w-1.5 rounded-full bg-[#255E57]" />
            )}
          </button>
        </div>
      </header>

      {/* Main Message Scroll Area */}
      <div className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
        <div className="mx-auto max-w-3xl">
          {messages.length === 0 ? (
            /* Editorial Studio Welcome State */
            <div className="py-4 sm:py-8 animate-studio-in">
              <div className="mb-8 text-center">
                <div className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-[#E7E5E0] bg-white px-3 py-1 text-[11.5px] font-medium text-[#255E57] shadow-2xs">
                  <Sparkles className="h-3.5 w-3.5 text-[#C26B3F]" />
                  Live ReAct Agent · 源码透明 · 确定性 QA 质检
                </div>
                <h2 className="text-2xl font-bold tracking-tight text-[#18181B] sm:text-[28px]">
                  把资料与想法，现场做成可交付的 Office 文档
                </h2>
                <p className="mx-auto mt-2.5 max-w-xl text-[13.5px] leading-relaxed text-[#6B7280]">
                  在对话中实时观看 Agent 检索长期记忆、拆解大纲、编写{' '}
                  <code className="rounded bg-[#EAE7DF]/70 px-1 py-0.5 font-mono text-[12px] text-[#255E57]">
                    PPTX / DOCX / XLSX
                  </code>{' '}
                  源码并通过 LibreOffice 高清渲染交付。
                </p>
              </div>

              {/* 4 Rich Starter Prompt Cards */}
              <div className="grid gap-3 sm:grid-cols-2">
                {STARTER_CARDS.map((card) => (
                  <button
                    key={card.title}
                    type="button"
                    disabled={isStreaming}
                    onClick={() =>
                      onSendMessage(card.prompt, {
                        artifactType: card.artifactType,
                        templateId: card.templateId ?? null,
                      })
                    }
                    className="group flex flex-col rounded-2xl border border-[#E7E5E0] bg-white p-4 text-left shadow-[0_1px_2px_rgba(24,24,27,0.03)] transition-all hover:-translate-y-0.5 hover:border-[#255E57]/45 hover:shadow-md disabled:opacity-50"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <ArtifactBadge type={card.artifactType} size="sm" showIcon />
                      <span className="rounded-full bg-[#FAF9F6] px-2 py-0.5 text-[10.5px] font-medium text-[#6B7280] ring-1 ring-[#E7E5E0]">
                        {card.tag}
                      </span>
                    </div>
                    <div className="mt-2.5 text-sm font-semibold text-[#18181B] group-hover:text-[#255E57]">
                      {card.title}
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[#6B7280]">
                      {card.subtitle}
                    </p>
                  </button>
                ))}
              </div>

              {/* Quick Template Picker Strip */}
              {featuredTemplates.length > 0 && (
                <div className="mt-7">
                  <div className="mb-2.5 flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#3F3F46]">
                      精选设计模板 · 点击直接套用
                    </span>
                    <button
                      type="button"
                      onClick={onOpenTemplates}
                      className="inline-flex items-center gap-1 text-xs font-medium text-[#255E57] hover:underline"
                    >
                      <LayoutGrid className="h-3.5 w-3.5" />
                      浏览全部 {templates.length} 套模板
                    </button>
                  </div>

                  <div className="flex gap-2.5 overflow-x-auto pb-2">
                    {featuredTemplates.map((tpl) => {
                      const c = extractTemplateColors(tpl);
                      const active = selectedTemplate?.id === tpl.id;
                      return (
                        <button
                          key={tpl.id}
                          type="button"
                          onClick={() => onSelectTemplateQuick(tpl)}
                          className={`flex w-44 shrink-0 items-center gap-2.5 rounded-xl border bg-white p-2.5 text-left transition ${
                            active
                              ? 'border-[#255E57] ring-2 ring-[#255E57]/20'
                              : 'border-[#E7E5E0] hover:border-[#255E57]/40'
                          }`}
                        >
                          <div
                            className="flex h-10 w-10 shrink-0 flex-col justify-between rounded-lg border border-black/10 p-1.5"
                            style={{ backgroundColor: c.bg }}
                          >
                            <div
                              className="h-1 w-4 rounded-full"
                              style={{ backgroundColor: c.accent }}
                            />
                            <div className="flex gap-1">
                              <span
                                className="h-2 w-2 rounded-full"
                                style={{ backgroundColor: c.primary }}
                              />
                              <span
                                className="h-2 w-2 rounded-full"
                                style={{ backgroundColor: c.accent }}
                              />
                            </div>
                          </div>
                          <div className="min-w-0">
                            <div className="truncate text-xs font-semibold text-[#18181B]">
                              {tpl.name}
                            </div>
                            <div className="mt-0.5 flex items-center gap-1">
                              <ArtifactBadge type={tpl.artifact_type} size="xs" />
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          ) : (
            /* Live Message Stream */
            <div className="space-y-6 pb-4">
              {messages.map((msg) => {
                if (msg.role === 'user') {
                  return (
                    <div key={msg.id} className="flex justify-end animate-studio-in">
                      <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-[#255E57]/20 bg-[#255E57] px-4 py-3 text-white shadow-xs">
                        {(msg.template_name ||
                          (msg.artifact_type && msg.artifact_type !== 'auto') ||
                          (msg.attached_files && msg.attached_files.length > 0)) && (
                          <div className="mb-2 flex flex-wrap items-center gap-1.5">
                            {msg.artifact_type && msg.artifact_type !== 'auto' && (
                              <span className="rounded bg-white/15 px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase">
                                {msg.artifact_type}
                              </span>
                            )}
                            {msg.template_name && (
                              <span className="rounded bg-white/15 px-2 py-0.5 text-[10.5px]">
                                模板: {msg.template_name}
                              </span>
                            )}
                            {msg.attached_files?.map((f, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1 rounded bg-white/15 px-2 py-0.5 text-[10.5px]"
                              >
                                <Paperclip className="h-2.5 w-2.5" />
                                {f.filename}
                              </span>
                            ))}
                          </div>
                        )}
                        <div className="text-[14px] leading-relaxed whitespace-pre-wrap">
                          {msg.content}
                        </div>
                      </div>
                    </div>
                  );
                }

                // Assistant Message
                return (
                  <div key={msg.id} className="flex items-start gap-3 animate-studio-in">
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-xl bg-[#255E57] text-white shadow-2xs">
                      <Sparkles className="h-3.5 w-3.5" />
                    </div>
                    <div className="min-w-0 flex-1">
                      {/* Embedded Live Agent Process Timeline */}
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

                      {/* Inline Rendered Artifact Card */}
                      {msg.artifact && (
                        <InlineArtifactCard
                          artifact={msg.artifact}
                          onOpenWorkbench={(tab) => onOpenWorkbench(msg.artifact!, tab)}
                          onSaveAsTemplate={onSaveAsTemplate}
                          onPinTarget={onPinTarget}
                          onQuickPrompt={(prompt) => onSendMessage(prompt)}
                          disabled={isStreaming}
                        />
                      )}

                      {/* Inline Memory Suggestions */}
                      {msg.memory_suggestions?.map((sug) => (
                        <MemorySuggestionCard
                          key={sug.id}
                          suggestion={sug}
                          onAccept={(s) => onAcceptMemory(msg.id, s)}
                          onDismiss={(id) => onDismissMemory(msg.id, id)}
                        />
                      ))}

                      {/* Error Banner */}
                      {msg.error && (
                        <div className="my-2 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
                          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                          <div>
                            <div className="font-semibold">执行遇到异常</div>
                            <div className="mt-0.5 whitespace-pre-wrap">{msg.error}</div>
                          </div>
                        </div>
                      )}

                      {/* Assistant Streamed Markdown Text */}
                      {msg.content ? (
                        <div className="rounded-2xl border border-[#E7E5E0]/80 bg-white px-4 py-3 shadow-[0_1px_2px_rgba(24,24,27,0.02)]">
                          <MarkdownContent content={msg.content} />
                        </div>
                      ) : msg.streaming ? (
                        <div className="inline-flex items-center gap-2 rounded-xl border border-[#E7E5E0] bg-white px-3 py-2 text-xs text-[#6B7280]">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-[#255E57]" />
                          <span>正在生成并整理交付说明...</span>
                        </div>
                      ) : null}
                    </div>
                  </div>
                );
              })}
              <div ref={bottomRef} />
            </div>
          )}
        </div>
      </div>

      {/* Rich Composer Footer */}
      <div className="shrink-0 border-t border-[#E7E5E0] bg-[#FAF9F6] px-4 pb-4 pt-3 sm:px-6">
        <div className="mx-auto max-w-3xl">
          {/* Attached Files Bar */}
          {(files.length > 0 || uploadingFiles.length > 0) && (
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              {uploadingFiles.map((fname, idx) => (
                <div
                  key={`up-${idx}`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#255E57]/30 bg-[#EBF3F1] px-2.5 py-1 text-[11.5px] text-[#255E57]"
                >
                  <Loader2 className="h-3 w-3 animate-spin" />
                  正在解析 {fname}...
                </div>
              ))}
              {files.map((f) => (
                <div
                  key={f.id}
                  title={f.summary}
                  className="inline-flex max-w-[260px] items-center gap-1.5 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1 text-[11.5px] text-[#27272A] shadow-2xs"
                >
                  <Paperclip className="h-3 w-3 shrink-0 text-[#255E57]" />
                  <span className="truncate font-medium">{f.filename}</span>
                  <span className="shrink-0 font-mono text-[10px] text-[#6B7280]">
                    {formatBytes(f.size_bytes)}
                  </span>
                  {((f.palette_hint && f.palette_hint.length > 0) || f.pptx_theme_hint) && (
                    <button
                      type="button"
                      onClick={() => void handleExtract(f)}
                      disabled={Boolean(extractState[f.id])}
                      title="将该文件的配色与主题提取为可复用模板"
                      className={`ml-0.5 inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] font-medium transition ${
                        extractState[f.id] === 'done'
                          ? 'bg-[#EBF3F1] text-[#255E57]'
                          : 'bg-[#255E57]/10 text-[#255E57] hover:bg-[#255E57]/20 disabled:opacity-60'
                      }`}
                    >
                      {extractState[f.id] === 'loading' ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : extractState[f.id] === 'done' ? (
                        <Check className="h-3 w-3" />
                      ) : (
                        <Wand2 className="h-3 w-3" />
                      )}
                      {extractState[f.id] === 'done' ? '已提取' : '提取为模板'}
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Composer Card */}
          <div className="overflow-hidden rounded-2xl border border-[#DFDDD6] bg-white shadow-[0_2px_12px_rgba(24,24,27,0.05)] transition-colors focus-within:border-[#255E57]">
            {pinnedTarget && (
              <div className="flex items-center gap-2 border-b border-[#255E57]/15 bg-[#EBF3F1]/70 px-3 py-1.5">
                <span className="inline-flex items-center gap-1 rounded-md bg-[#255E57] px-2 py-0.5 text-[11.5px] font-semibold text-white">
                  <Target className="h-3 w-3" />@{pinnedTarget.label}
                  <button
                    type="button"
                    onClick={onClearPinnedTarget}
                    title="取消锚定"
                    className="ml-0.5 rounded p-0.5 text-white/80 transition hover:bg-white/20 hover:text-white"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
                <span className="truncate text-[11px] text-[#255E57]">仅针对该目标修改，其余内容保持不变</span>
              </div>
            )}
            {/* Top Controls Row */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E7E5E0]/80 bg-[#FAF9F6]/70 px-3 py-2">
              {/* Artifact Mode Segmented Control */}
              <div className="inline-flex items-center rounded-lg border border-[#E7E5E0] bg-white p-0.5 text-[11px]">
                {(
                  [
                    { id: 'auto', label: '智能', icon: Sparkles },
                    { id: 'pptx', label: 'PPTX', icon: Presentation },
                    { id: 'docx', label: 'DOCX', icon: FileText },
                    { id: 'xlsx', label: 'XLSX', icon: FileSpreadsheet },
                  ] as const
                ).map((m) => {
                  const Icon = m.icon;
                  const active = artifactType === m.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => onArtifactTypeChange(m.id)}
                      className={`inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium transition ${
                        active
                          ? 'bg-[#255E57] text-white shadow-2xs'
                          : 'text-[#52525B] hover:text-[#18181B]'
                      }`}
                    >
                      <Icon className="h-3 w-3" />
                      {m.label}
                    </button>
                  );
                })}
              </div>

              {/* Right Controls: Template Pill & R1 Reasoner Toggle */}
              <div className="flex flex-wrap items-center gap-1.5">
                {selectedTemplate ? (
                  <div className="inline-flex items-center gap-1 rounded-lg border border-[#255E57]/35 bg-[#EBF3F1] pl-2 pr-1 py-1 text-[11px] font-medium text-[#255E57]">
                    <button
                      type="button"
                      onClick={onOpenTemplates}
                      className="inline-flex items-center gap-1 hover:underline"
                    >
                      <LayoutGrid className="h-3 w-3" />
                      <span className="max-w-[130px] truncate">{selectedTemplate.name}</span>
                    </button>
                    <button
                      type="button"
                      onClick={onClearTemplate}
                      aria-label="清除模板"
                      className="rounded p-0.5 hover:bg-[#255E57]/15"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={onOpenTemplates}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1 text-[11px] font-medium text-[#52525B] transition hover:border-[#255E57]/40 hover:text-[#255E57]"
                  >
                    <LayoutGrid className="h-3 w-3" />
                    选择模板
                  </button>
                )}

                <button
                  type="button"
                  onClick={onToggleReasoner}
                  title="启用 DeepSeek-R1 深度规划与推理过程流式展示"
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                    useReasoner
                      ? 'border-[#C26B3F]/45 bg-[#FBF1EB] text-[#B25429]'
                      : 'border-[#E7E5E0] bg-white text-[#52525B] hover:border-[#C26B3F]/40 hover:text-[#B25429]'
                  }`}
                >
                  <Brain className="h-3 w-3" />
                  R1 深度规划
                </button>

                <button
                  type="button"
                  onClick={onToggleVisualCritic}
                  title={
                    hasVlmConfigured
                      ? '渲染后启用多模态视觉审查官（VLM）自动巡检排版与配色并触发自修复'
                      : '渲染后启用本地视觉审片（启发式巡检空白页/边缘溢出；可在设置中配置 VLM 升级）'
                  }
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                    enableVisualCritic
                      ? 'border-[#255E57]/45 bg-[#EBF3F1] text-[#1F4E48]'
                      : 'border-[#E7E5E0] bg-white text-[#52525B] hover:border-[#255E57]/40 hover:text-[#255E57]'
                  }`}
                >
                  <ScanEye className="h-3 w-3" />
                  视觉审片
                </button>

                <button
                  type="button"
                  onClick={onToggleOutlineApproval}
                  title="开启后，生成大纲会先暂停等待你审核修改，再编译最终文档"
                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                    requireOutlineApproval
                      ? 'border-[#D97706]/45 bg-[#FEF7EC] text-[#92400E]'
                      : 'border-[#E7E5E0] bg-white text-[#52525B] hover:border-[#D97706]/40 hover:text-[#92400E]'
                  }`}
                >
                  <ListChecks className="h-3 w-3" />
                  大纲先审
                </button>
              </div>
            </div>

            {/* Textarea + Action Buttons */}
            <div className="flex items-end gap-2 p-2.5">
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

              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                title="上传参考资料（PDF / Word / Excel / PPT / Markdown / 图片）"
                className="mb-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] text-[#52525B] transition hover:border-[#255E57]/40 hover:bg-[#EBF3F1] hover:text-[#255E57]"
              >
                <Paperclip className="h-4 w-4" />
              </button>

              <textarea
                ref={textareaRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={
                  pinnedTarget
                    ? `针对当前锚定的 ${pinnedTarget.label} 输入修改要求...`
                    : '描述你想做的 PPT、Word 或 Excel，或者拖入参考资料让我基于内容改稿... (Enter 发送，Shift+Enter 换行)'
                }
                className="max-h-42 min-h-[36px] flex-1 resize-none bg-transparent py-1.5 text-[14px] leading-relaxed text-[#18181B] placeholder:text-[#9CA3AF] outline-none"
              />

              {isStreaming ? (
                <button
                  type="button"
                  onClick={onStopStreaming}
                  title="停止生成"
                  className="mb-0.5 flex h-9 shrink-0 items-center gap-1.5 rounded-xl bg-[#C26B3F] px-3.5 text-xs font-semibold text-white shadow-xs transition hover:bg-[#A6562E]"
                >
                  <Square className="h-3 w-3 fill-current" />
                  停止
                </button>
              ) : (
                <button
                  type="button"
                  disabled={!input.trim()}
                  onClick={handleSubmit}
                  title="发送消息"
                  className="mb-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#255E57] text-white shadow-xs transition hover:bg-[#1D4B45] disabled:bg-[#D4D4D8] disabled:text-white"
                >
                  <ArrowUp className="h-4.5 w-4.5" />
                </button>
              )}
            </div>
          </div>

          <div className="mt-1.5 flex items-center justify-between px-1 text-[10.5px] text-[#9CA3AF]">
            <span>拖拽 PDF / DOCX / XLSX / PPTX / 图片到对话区可直接解析为创作依据</span>
            <span className="hidden font-mono sm:inline">Office-Agent Studio</span>
          </div>
        </div>
      </div>
    </main>
  );
};
