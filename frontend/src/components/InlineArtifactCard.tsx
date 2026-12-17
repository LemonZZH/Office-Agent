import React, { useState } from 'react';
import {
  BookmarkPlus,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Maximize2,
  ShieldCheck,
  Sparkles,
  Table2,
  Target,
  AlertTriangle,
} from 'lucide-react';
import type { ArtifactPayload, PinnedTarget } from '../types/studio';
import { ArtifactBadge } from './ArtifactBadge';

interface InlineArtifactCardProps {
  artifact: ArtifactPayload;
  onOpenWorkbench: (tab?: 'preview' | 'source' | 'qa') => void;
  onSaveAsTemplate: () => void;
  onQuickPrompt: (prompt: string) => void;
  onPinTarget?: (target: PinnedTarget) => void;
  disabled?: boolean;
}

function getFollowupChips(type: ArtifactPayload['artifact_type']): string[] {
  if (type === 'pptx') {
    return ['换深色科技风', '精简文案留白', '补充一页数据对比', '导出配套 Word 报告'];
  }
  if (type === 'docx') {
    return ['提炼成 6 页汇报 PPT', '补充风险与实施里程碑表', '精简为高管一页摘要', '生成配套预算 Excel'];
  }
  return ['增加同比环比公式列', '补充可视化趋势图', '提炼成经营汇报 PPT', '导出财务解读 Word'];
}

export const InlineArtifactCard: React.FC<InlineArtifactCardProps> = ({
  artifact,
  onOpenWorkbench,
  onSaveAsTemplate,
  onQuickPrompt,
  onPinTarget,
  disabled = false,
}) => {
  const [slideIdx, setSlideIdx] = useState(0);
  const [activeSheetIdx, setActiveSheetIdx] = useState(0);
  const [xlsxViewMode, setXlsxViewMode] = useState<'table' | 'render'>(
    artifact.sheets && artifact.sheets.length > 0 ? 'table' : 'render',
  );

  const previews = artifact.preview_urls ?? [];
  const safeSlideIdx = previews.length > 0 ? Math.min(slideIdx, previews.length - 1) : 0;

  const qaPassed =
    artifact.qa_status.toLowerCase().includes('pass') ||
    artifact.qa_status.toLowerCase() === 'ok' ||
    artifact.qa_status === 'verified';

  const animInfo = (artifact.validation as Record<string, unknown> | null)?.animations as
    | Record<string, unknown>
    | undefined;
  const hasAnimations =
    artifact.artifact_type === 'pptx' &&
    Boolean(animInfo?.verified || animInfo?.ok || animInfo?.slide_count);

  const sheets = artifact.sheets ?? [];
  const activeSheet = sheets[Math.min(activeSheetIdx, Math.max(0, sheets.length - 1))];
  const totalFormulas = sheets.reduce(
    (sum, s) => sum + (s.formula_count ?? s.formulas?.length ?? 0),
    0,
  );

  const followupChips = getFollowupChips(artifact.artifact_type);

  return (
    <div className="my-3 overflow-hidden rounded-2xl border border-[#DFDDD6] bg-white shadow-[0_2px_10px_rgba(24,24,27,0.04)] animate-studio-in">
      {/* Artifact Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E7E5E0] bg-[#FAF9F6] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <ArtifactBadge type={artifact.artifact_type} size="sm" showIcon />
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-[#18181B]">
              {artifact.filename}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-[#6B7280]">
              <span>
                {artifact.artifact_type === 'pptx'
                  ? `${artifact.page_count || previews.length} 页幻灯片`
                  : artifact.artifact_type === 'docx'
                    ? `${artifact.page_count || previews.length || 1} 页文档`
                    : `${sheets.length || artifact.page_count || 1} 个工作表`}
              </span>
              {qaPassed ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#EBF3F1] px-2 py-0.5 font-medium text-[#255E57]">
                  <ShieldCheck className="h-3 w-3" />
                  QA Passed
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 font-medium text-amber-700">
                  <AlertTriangle className="h-3 w-3" />
                  {artifact.qa_status}
                </span>
              )}
              {hasAnimations && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#FBF1EB] px-2 py-0.5 font-medium text-[#B25429]">
                  <CheckCircle2 className="h-3 w-3" />
                  Animations Verified
                </span>
              )}
              {artifact.artifact_type === 'xlsx' && totalFormulas > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#EBF3F1] px-2 py-0.5 font-mono text-[10.5px] font-medium text-[#255E57]">
                  fx {totalFormulas} 条公式
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Primary Actions */}
        <div className="flex flex-wrap items-center gap-1.5">
          {artifact.download_url && (
            <a
              href={artifact.download_url}
              download={artifact.filename}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#255E57] px-3 py-1.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-[#1D4B45]"
            >
              <Download className="h-3.5 w-3.5" />
              下载 {artifact.artifact_type.toUpperCase()}
            </a>
          )}
          <button
            type="button"
            onClick={() => onOpenWorkbench('preview')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#18181B] transition-colors hover:bg-[#F4F2EC]"
          >
            <Maximize2 className="h-3.5 w-3.5 text-[#255E57]" />
            展开右侧预览
          </button>
          <button
            type="button"
            onClick={onSaveAsTemplate}
            className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#52525B] transition-colors hover:border-[#C26B3F]/40 hover:bg-[#FBF1EB]/60 hover:text-[#B25429]"
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
            存为模板
          </button>
        </div>
      </div>

      {/* Body Preview Area */}
      <div className="p-4">
        {/* PPTX Slide Carousel */}
        {artifact.artifact_type === 'pptx' && (
          <div>
            {previews.length > 0 ? (
              <>
                <div className="group relative overflow-hidden rounded-xl border border-[#E7E5E0] bg-[#18181B]/5">
                  <img
                    src={previews[safeSlideIdx]}
                    alt={`Slide ${safeSlideIdx + 1}`}
                    className="aspect-[16/9] w-full bg-white object-contain"
                  />
                  {/* Navigation Controls */}
                  {previews.length > 1 && (
                    <>
                      <button
                        type="button"
                        onClick={() =>
                          setSlideIdx((i) => (i - 1 + previews.length) % previews.length)
                        }
                        aria-label="上一页"
                        className="absolute left-3 top-1/2 -translate-y-1/2 rounded-full bg-white/92 p-1.5 text-[#18181B] shadow-md ring-1 ring-black/10 transition hover:bg-white"
                      >
                        <ChevronLeft className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setSlideIdx((i) => (i + 1) % previews.length)}
                        aria-label="下一页"
                        className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full bg-white/92 p-1.5 text-[#18181B] shadow-md ring-1 ring-black/10 transition hover:bg-white"
                      >
                        <ChevronRight className="h-4 w-4" />
                      </button>
                    </>
                  )}
                  <div className="absolute bottom-3 right-3 rounded-full bg-[#18181B]/80 px-2.5 py-0.5 font-mono text-[11px] font-medium text-white backdrop-blur-xs">
                    {safeSlideIdx + 1} / {previews.length}
                  </div>
                  {onPinTarget && (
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
                      title={`锚定 Slide ${safeSlideIdx + 1}，仅针对该页改稿`}
                      className="absolute left-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/92 px-2.5 py-1 text-[11px] font-semibold text-[#255E57] shadow-md ring-1 ring-black/10 transition hover:bg-[#255E57] hover:text-white disabled:opacity-50"
                    >
                      <Target className="h-3 w-3" />
                      定向修改此页
                    </button>
                  )}
                </div>

                {/* Thumbnail Strip */}
                {previews.length > 1 && (
                  <div className="mt-2.5 flex gap-2 overflow-x-auto pb-1">
                    {previews.map((url, idx) => (
                      <button
                        key={url + idx}
                        type="button"
                        onClick={() => setSlideIdx(idx)}
                        className={`relative shrink-0 overflow-hidden rounded-lg border-2 transition-all ${
                          idx === safeSlideIdx
                            ? 'border-[#255E57] ring-2 ring-[#255E57]/20'
                            : 'border-[#E7E5E0] opacity-75 hover:opacity-100'
                        }`}
                      >
                        <img
                          src={url}
                          alt={`Thumb ${idx + 1}`}
                          className="h-12 w-21 bg-white object-cover"
                        />
                        <span className="absolute bottom-0.5 right-1 rounded bg-black/65 px-1 font-mono text-[9px] text-white">
                          {idx + 1}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#E7E5E0] bg-[#FAF9F6] py-8 text-center">
                <p className="text-xs font-medium text-[#52525B]">
                  PPTX 已编译通过，点击上方下载或查看右侧源码与 QA 报告
                </p>
              </div>
            )}
          </div>
        )}

        {/* DOCX Preview */}
        {artifact.artifact_type === 'docx' && (
          <div className="space-y-3">
            {artifact.doc_summary && (
              <div className="flex flex-wrap items-center gap-2 text-xs text-[#52525B]">
                {artifact.doc_summary.headings && artifact.doc_summary.headings.length > 0 && (
                  <span className="inline-flex items-center gap-1 rounded-md bg-[#FAF9F6] px-2 py-1 ring-1 ring-[#E7E5E0]">
                    <FileText className="h-3.5 w-3.5 text-[#2B5B84]" />
                    {artifact.doc_summary.headings.length} 个章节标题
                  </span>
                )}
                {typeof artifact.doc_summary.table_count === 'number' && (
                  <span className="rounded-md bg-[#FAF9F6] px-2 py-1 ring-1 ring-[#E7E5E0]">
                    {artifact.doc_summary.table_count} 张结构化表格
                  </span>
                )}
                {artifact.doc_summary.has_toc && (
                  <span className="rounded-md bg-[#EBF3F1] px-2 py-1 text-[#255E57]">
                    含自动目录 TOC
                  </span>
                )}
              </div>
            )}

            {previews.length > 0 ? (
              <div>
                <div className="relative overflow-hidden rounded-xl border border-[#E7E5E0] bg-[#F4F2EC] p-3">
                  <img
                    src={previews[safeSlideIdx]}
                    alt={`Page ${safeSlideIdx + 1}`}
                    className="mx-auto max-h-[380px] rounded-md bg-white shadow-sm ring-1 ring-black/5"
                  />
                  {previews.length > 1 && (
                    <div className="mt-2.5 flex items-center justify-center gap-3">
                      <button
                        type="button"
                        onClick={() =>
                          setSlideIdx((i) => (i - 1 + previews.length) % previews.length)
                        }
                        className="rounded-md border border-[#E7E5E0] bg-white px-2.5 py-1 text-xs text-[#18181B] hover:bg-[#FAF9F6]"
                      >
                        上一页
                      </button>
                      <span className="font-mono text-xs text-[#52525B]">
                        第 {safeSlideIdx + 1} / {previews.length} 页
                      </span>
                      <button
                        type="button"
                        onClick={() => setSlideIdx((i) => (i + 1) % previews.length)}
                        className="rounded-md border border-[#E7E5E0] bg-white px-2.5 py-1 text-xs text-[#18181B] hover:bg-[#FAF9F6]"
                      >
                        下一页
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] p-4 text-xs text-[#52525B]">
                DOCX 文档已生成完毕，点击「展开右侧预览」可查阅完整 `document.json` 结构与 QA 校验。
              </div>
            )}
          </div>
        )}

        {/* XLSX Interactive Sheet Tabs + Preview Toggle */}
        {artifact.artifact_type === 'xlsx' && (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1">
                {sheets.map((sheet, idx) => (
                  <button
                    key={sheet.name + idx}
                    type="button"
                    onClick={() => {
                      setActiveSheetIdx(idx);
                      setXlsxViewMode('table');
                    }}
                    className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                      xlsxViewMode === 'table' && idx === activeSheetIdx
                        ? 'bg-[#255E57] text-white'
                        : 'bg-[#FAF9F6] text-[#52525B] ring-1 ring-[#E7E5E0] hover:bg-[#F4F2EC]'
                    }`}
                  >
                    <FileSpreadsheet className="h-3 w-3" />
                    {sheet.name}
                    {(sheet.formula_count ?? sheet.formulas?.length ?? 0) > 0 && (
                      <span className="ml-0.5 rounded bg-black/15 px-1 font-mono text-[9.5px]">
                        fx:{sheet.formula_count ?? sheet.formulas?.length}
                      </span>
                    )}
                  </button>
                ))}
                {onPinTarget && activeSheet && (
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() =>
                      onPinTarget({
                        kind: 'sheet',
                        name: activeSheet.name,
                        label: `Sheet: ${activeSheet.name}`,
                      })
                    }
                    title={`锚定 Sheet: ${activeSheet.name}，仅针对该表改稿`}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-[#255E57] ring-1 ring-[#255E57]/30 transition hover:bg-[#255E57] hover:text-white disabled:opacity-50"
                  >
                    <Target className="h-3 w-3" />
                    定向修改此表
                  </button>
                )}
              </div>

              {previews.length > 0 && (
                <div className="inline-flex rounded-lg border border-[#E7E5E0] bg-[#FAF9F6] p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setXlsxViewMode('table')}
                    className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-medium ${
                      xlsxViewMode === 'table' ? 'bg-white text-[#18181B] shadow-2xs' : 'text-[#6B7280]'
                    }`}
                  >
                    <Table2 className="h-3 w-3" />
                    数据表
                  </button>
                  <button
                    type="button"
                    onClick={() => setXlsxViewMode('render')}
                    className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-medium ${
                      xlsxViewMode === 'render' ? 'bg-white text-[#18181B] shadow-2xs' : 'text-[#6B7280]'
                    }`}
                  >
                    <ImageIcon className="h-3 w-3" />
                    渲染图
                  </button>
                </div>
              )}
            </div>

            {xlsxViewMode === 'table' && activeSheet ? (
              <div className="overflow-x-auto rounded-xl border border-[#E7E5E0]">
                <table className="min-w-full border-collapse text-left text-xs">
                  {activeSheet.columns && activeSheet.columns.length > 0 && (
                    <thead className="bg-[#255E57] text-white">
                      <tr>
                        {activeSheet.columns.map((col, idx) => (
                          <th
                            key={idx}
                            className="whitespace-nowrap border-r border-white/15 px-3 py-2 font-medium last:border-r-0"
                          >
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                  )}
                  <tbody className="divide-y divide-[#E7E5E0] bg-white">
                    {activeSheet.rows.slice(0, 10).map((row, rIdx) => (
                      <tr
                        key={rIdx}
                        className={rIdx === 0 && !activeSheet.columns?.length ? 'bg-[#F4F2EC] font-semibold' : 'even:bg-[#FAF9F6]/70'}
                      >
                        {row.map((cell, cIdx) => {
                          const strVal = cell === null || cell === undefined ? '' : String(cell);
                          const isFormula = strVal.startsWith('=');
                          return (
                            <td
                              key={cIdx}
                              className={`whitespace-nowrap border-r border-[#E7E5E0]/60 px-3 py-1.5 last:border-r-0 ${
                                isFormula
                                  ? 'font-mono text-[11px] text-[#255E57]'
                                  : typeof cell === 'number'
                                    ? 'font-mono text-right text-[#18181B]'
                                    : 'text-[#27272A]'
                              }`}
                            >
                              {strVal}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {(activeSheet.row_count ?? activeSheet.rows.length) > 10 && (
                  <div className="flex items-center justify-between border-t border-[#E7E5E0] bg-[#FAF9F6] px-3 py-1.5 text-[11px] text-[#6B7280]">
                    <span>
                      当前展示前 10 行（共 {activeSheet.row_count ?? activeSheet.rows.length} 行）
                    </span>
                    <button
                      type="button"
                      onClick={() => onOpenWorkbench('preview')}
                      className="inline-flex items-center gap-1 font-medium text-[#255E57] hover:underline"
                    >
                      查看完整表格与公式
                      <ExternalLink className="h-3 w-3" />
                    </button>
                  </div>
                )}
              </div>
            ) : previews.length > 0 ? (
              <div className="overflow-hidden rounded-xl border border-[#E7E5E0] bg-[#F4F2EC] p-2">
                <img
                  src={previews[safeSlideIdx]}
                  alt="Excel preview"
                  className="mx-auto max-h-[360px] rounded bg-white shadow-xs"
                />
              </div>
            ) : (
              <div className="rounded-xl border border-[#E7E5E0] bg-[#FAF9F6] p-4 text-xs text-[#52525B]">
                Excel 工作簿已生成并通过公式校验，点击下载或展开右侧面板查看源码。
              </div>
            )}
          </div>
        )}

        {/* Quick Source & QA Jump Links + Revision Chips */}
        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-[#E7E5E0]/80 pt-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#6B7280]">
              <Sparkles className="h-3 w-3 text-[#C26B3F]" />
              继续改稿:
            </span>
            {followupChips.map((chip) => (
              <button
                key={chip}
                type="button"
                disabled={disabled}
                onClick={() => onQuickPrompt(chip)}
                className="rounded-full border border-[#E7E5E0] bg-[#FAF9F6] px-2.5 py-1 text-[11.5px] font-medium text-[#3F3F46] transition-colors hover:border-[#255E57]/40 hover:bg-[#EBF3F1] hover:text-[#255E57] disabled:opacity-45"
              >
                {chip}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 text-[11px]">
            <button
              type="button"
              onClick={() => onOpenWorkbench('source')}
              className="font-medium text-[#6B7280] hover:text-[#255E57]"
            >
              查看源码 →
            </button>
            <button
              type="button"
              onClick={() => onOpenWorkbench('qa')}
              className="font-medium text-[#6B7280] hover:text-[#255E57]"
            >
              QA 报告 →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
