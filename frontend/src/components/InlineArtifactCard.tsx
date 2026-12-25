import React, { useState } from 'react';
import {
  AlertTriangle,
  BookmarkPlus,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileSpreadsheet,
  Maximize2,
  ShieldCheck,
  Target,
} from 'lucide-react';
import type { ArtifactPayload, PinnedTarget } from '../types/studio';
import { ArtifactBadge } from './ArtifactBadge';

interface InlineArtifactCardProps {
  artifact: ArtifactPayload;
  compactOnDesktop?: boolean;
  onOpenWorkbench: (tab?: 'preview' | 'source' | 'qa') => void;
  onSaveAsTemplate: () => void;
  onQuickPrompt: (prompt: string) => void;
  onPinTarget?: (target: PinnedTarget) => void;
  disabled?: boolean;
}

function getFollowupChips(type: ArtifactPayload['artifact_type']): string[] {
  if (type === 'pptx') {
    return ['换深色科技风', '精简文字留白', '加一页对比图表', '转 Word 报告'];
  }
  if (type === 'docx') {
    return ['提炼成 6 页 PPT', '补风险里程碑表', '精简为一页摘要', '生成预算 Excel'];
  }
  return ['加同比环比公式', '补可视化趋势图', '提炼成汇报 PPT', '导出解读 Word'];
}

export const InlineArtifactCard: React.FC<InlineArtifactCardProps> = ({
  artifact,
  compactOnDesktop = false,
  onOpenWorkbench,
  onSaveAsTemplate,
  onQuickPrompt,
  onPinTarget,
  disabled = false,
}) => {
  const [slideIdx, setSlideIdx] = useState(0);
  const [activeSheetIdx, setActiveSheetIdx] = useState(0);

  const previews = artifact.preview_urls ?? [];
  const safeSlideIdx = previews.length > 0 ? Math.min(slideIdx, previews.length - 1) : 0;

  const qaPassed =
    artifact.qa_status.toLowerCase().includes('pass') ||
    artifact.qa_status.toLowerCase() === 'ok' ||
    artifact.qa_status === 'verified';

  const sheets = artifact.sheets ?? [];
  const activeSheet = sheets[Math.min(activeSheetIdx, Math.max(0, sheets.length - 1))];
  const totalFormulas = sheets.reduce(
    (sum, s) => sum + (s.formula_count ?? s.formulas?.length ?? 0),
    0,
  );
  const followupChips = getFollowupChips(artifact.artifact_type);

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-black/[0.09] bg-[#FAFAFB]">
      {/* Compact Delivery Strip (Always Shown) */}
      <div className="flex items-center justify-between gap-2.5 bg-white px-3 py-2.5">
        <button
          type="button"
          onClick={() => onOpenWorkbench('preview')}
          className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
        >
          <ArtifactBadge type={artifact.artifact_type} size="sm" showIcon />
          <div className="min-w-0 flex-1">
            <div title={artifact.filename} className="truncate text-[12.5px] font-semibold text-[#0F1115]">
              {artifact.filename}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-[#525866]">
              <span className="tabular-nums">
                {artifact.artifact_type === 'xlsx'
                  ? `${sheets.length || artifact.page_count || 1} 工作表`
                  : `${artifact.page_count || previews.length || 1} 页`}
              </span>
              <span aria-hidden="true">·</span>
              {qaPassed ? (
                <span className="inline-flex items-center gap-0.5 font-medium text-[#047857]">
                  <ShieldCheck className="h-3 w-3" />
                  QA 通过
                </span>
              ) : (
                <span className="inline-flex items-center gap-0.5 font-medium text-[#C2410C]">
                  <AlertTriangle className="h-3 w-3" />
                  {artifact.qa_status}
                </span>
              )}
              {artifact.artifact_type === 'xlsx' && totalFormulas > 0 && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="font-mono text-[10.5px] tabular-nums">{totalFormulas} 公式</span>
                </>
              )}
            </div>
          </div>
        </button>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={() => onOpenWorkbench('preview')}
            title="在右侧画布查看"
            aria-label="在画布查看预览"
            className="rounded-md p-1.5 text-[#525866] transition-colors hover:bg-black/[0.06] hover:text-[#0F1115]"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onSaveAsTemplate}
            title="存为模板"
            aria-label="存为自定义模板"
            className="rounded-md p-1.5 text-[#525866] transition-colors hover:bg-black/[0.06] hover:text-[#0F1115]"
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
          </button>
          {artifact.download_url && (
            <a
              href={artifact.download_url}
              download={artifact.filename}
              title={`下载 ${artifact.artifact_type.toUpperCase()}`}
              className="press-tactile inline-flex items-center gap-1 rounded-md bg-[#0F1115] px-2.5 py-1 text-[11.5px] font-medium text-white hover:bg-[#23262E]"
            >
              <Download className="h-3 w-3" />
              下载
            </a>
          )}
        </div>
      </div>

      {/* Inline Preview Body — Hidden on Desktop when Right Hero Stage is already open (Zero Duplication!) */}
      <div className={compactOnDesktop ? 'border-t border-black/[0.06] p-3 lg:hidden' : 'border-t border-black/[0.06] p-3'}>
        {previews.length > 0 ? (
          <div className="relative overflow-hidden rounded-lg bg-[#ECECEF] p-2">
            <img
              src={previews[safeSlideIdx]}
              alt={`Preview ${safeSlideIdx + 1}`}
              className="mx-auto max-h-[240px] w-full rounded bg-white object-contain shadow-xs"
            />
            {previews.length > 1 && (
              <div className="mt-2 flex items-center justify-between text-[11px] text-[#525866]">
                <button
                  type="button"
                  onClick={() => setSlideIdx((i) => (i - 1 + previews.length) % previews.length)}
                  aria-label="上一页"
                  className="rounded bg-white px-2 py-0.5 text-[#0F1115]"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <span className="font-mono tabular-nums">
                  {safeSlideIdx + 1} / {previews.length}
                </span>
                <button
                  type="button"
                  onClick={() => setSlideIdx((i) => (i + 1) % previews.length)}
                  aria-label="下一页"
                  className="rounded bg-white px-2 py-0.5 text-[#0F1115]"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
            {artifact.artifact_type === 'pptx' && onPinTarget && (
              <button
                type="button"
                disabled={disabled}
                onClick={() =>
                  onPinTarget({
                    kind: 'slide',
                    index: safeSlideIdx + 1,
                    label: `Slide ${safeSlideIdx + 1}`,
                  })
                }
                className="mt-2 inline-flex w-full items-center justify-center gap-1 rounded-md bg-white py-1 text-[11px] font-medium text-[#1D4ED8]"
              >
                <Target className="h-3 w-3" />
                定向修改第 {safeSlideIdx + 1} 页
              </button>
            )}
          </div>
        ) : artifact.artifact_type === 'xlsx' && activeSheet ? (
          <div className="space-y-2">
            <div className="flex flex-wrap gap-1">
              {sheets.map((s, idx) => (
                <button
                  key={s.name + idx}
                  type="button"
                  onClick={() => setActiveSheetIdx(idx)}
                  className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] ${
                    idx === activeSheetIdx ? 'bg-[#0F1115] text-white' : 'bg-white text-[#525866]'
                  }`}
                >
                  <FileSpreadsheet className="h-3 w-3" />
                  {s.name}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => onOpenWorkbench('preview')}
              className="inline-flex items-center gap-1 text-[11.5px] font-medium text-[#1D4ED8]"
            >
              打开完整工作表
              <ExternalLink className="h-3 w-3" />
            </button>
          </div>
        ) : null}
      </div>

      {/* Quick Follow-Up Revision Strip */}
      <div className="flex flex-wrap items-center justify-between gap-1.5 border-t border-black/[0.06] px-3 py-2">
        <div className="flex flex-wrap items-center gap-1">
          {followupChips.map((chip) => (
            <button
              key={chip}
              type="button"
              disabled={disabled}
              onClick={() => onQuickPrompt(chip)}
              className="rounded-md bg-white px-2 py-0.5 text-[11px] font-medium text-[#373C47] shadow-[0_0_0_1px_rgba(15,17,21,0.08)] transition-colors hover:bg-[#0F1115] hover:text-white disabled:opacity-45"
            >
              {chip}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-[#525866]">
          <button
            type="button"
            onClick={() => onOpenWorkbench('source')}
            className="hover:text-[#0F1115]"
          >
            源码
          </button>
          <button
            type="button"
            onClick={() => onOpenWorkbench('qa')}
            className="hover:text-[#0F1115]"
          >
            质检
          </button>
        </div>
      </div>
    </div>
  );
};
