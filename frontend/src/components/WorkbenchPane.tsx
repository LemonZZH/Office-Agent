import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BookmarkPlus,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  FileCode2,
  FileJson,
  FileSpreadsheet,
  FileText,
  GitCompare,
  History,
  Loader2,
  Maximize2,
  RefreshCw,
  RotateCcw,
  Target,
  X,
} from 'lucide-react';
import type {
  ArtifactPayload,
  ArtifactVersionDiff,
  ArtifactVersionSummary,
  PinnedTarget,
  WorkspaceOverview,
} from '../types/studio';
import { getVersionDiff, getWorkspaceFileContent } from '../lib/api';
import { ArtifactBadge, formatBytes } from './ArtifactBadge';

export type WorkbenchTab = 'preview' | 'source' | 'qa' | 'versions';

interface WorkbenchPaneProps {
  sessionId: string | null;
  artifact: ArtifactPayload | null;
  workspace: WorkspaceOverview | null;
  loadingWorkspace?: boolean;
  isStreaming?: boolean;
  versions: ArtifactVersionSummary[];
  loadingVersions?: boolean;
  activeTab: WorkbenchTab;
  onTabChange: (tab: WorkbenchTab) => void;
  onRefreshWorkspace: () => void;
  onRefreshVersions: () => void;
  onVersionRollback: (version: number) => Promise<void>;
  onSaveAsTemplate: () => void;
  onPinTarget?: (target: PinnedTarget) => void;
  onClose: () => void;
}

const PRIORITY_FILES = [
  'outline.md',
  'theme.js',
  'build.js',
  'anim.json',
  'document.json',
  'workbook.json',
  'brief.md',
  'decision-record.json',
];

function getFileIcon(name: string) {
  if (name.endsWith('.json')) return <FileJson className="h-3.5 w-3.5 text-[#C2410C]" />;
  if (name.endsWith('.js') || name.endsWith('.ts') || name.endsWith('.py')) {
    return <FileCode2 className="h-3.5 w-3.5 text-[#1D4ED8]" />;
  }
  return <FileText className="h-3.5 w-3.5 text-[#868C98]" />;
}

function formatVersionTime(iso?: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
}

export const WorkbenchPane: React.FC<WorkbenchPaneProps> = ({
  sessionId,
  artifact,
  workspace,
  loadingWorkspace,
  isStreaming = false,
  versions,
  loadingVersions,
  activeTab,
  onTabChange,
  onRefreshWorkspace,
  onRefreshVersions,
  onVersionRollback,
  onSaveAsTemplate,
  onPinTarget,
  onClose,
}) => {
  const effectiveArtifact = artifact ?? workspace?.artifact ?? null;
  const previews = effectiveArtifact?.preview_urls ?? [];
  const sheets = effectiveArtifact?.sheets ?? [];

  const [slideIdx, setSlideIdx] = useState(0);
  const [sheetIdx, setSheetIdx] = useState(0);
  const [zoomedImg, setZoomedImg] = useState<string | null>(null);

  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>('');
  const [loadingFile, setLoadingFile] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const [openDiffVersions, setOpenDiffVersions] = useState<Record<number, boolean>>({});
  const [diffByVersion, setDiffByVersion] = useState<Record<number, ArtifactVersionDiff>>({});
  const [loadingDiffVersion, setLoadingDiffVersion] = useState<Record<number, boolean>>({});
  const [diffErrorByVersion, setDiffErrorByVersion] = useState<Record<number, string>>({});
  const [rollingBackVersion, setRollingBackVersion] = useState<number | null>(null);

  useEffect(() => {
    setOpenDiffVersions({});
    setDiffByVersion({});
    setLoadingDiffVersion({});
    setDiffErrorByVersion({});
    setRollingBackVersion(null);
  }, [sessionId]);

  const onRefreshVersionsRef = React.useRef(onRefreshVersions);
  onRefreshVersionsRef.current = onRefreshVersions;

  useEffect(() => {
    if (activeTab === 'versions' && sessionId) {
      onRefreshVersionsRef.current();
    }
  }, [activeTab, sessionId]);

  const sortedVersionsDesc = React.useMemo(
    () => [...versions].sort((a, b) => b.version - a.version),
    [versions],
  );

  const hasExplicitCurrent = React.useMemo(
    () => versions.some((v) => v.is_current === true),
    [versions],
  );

  const latestVersionNumber = sortedVersionsDesc[0]?.version ?? 0;

  const handleToggleDiff = async (version: number, fromVersion: number) => {
    const isCurrentlyOpen = Boolean(openDiffVersions[version]);
    if (isCurrentlyOpen) {
      setOpenDiffVersions((prev) => ({ ...prev, [version]: false }));
      return;
    }

    setOpenDiffVersions((prev) => ({ ...prev, [version]: true }));
    if (diffByVersion[version] || !sessionId) return;

    setLoadingDiffVersion((prev) => ({ ...prev, [version]: true }));
    setDiffErrorByVersion((prev) => {
      const next = { ...prev };
      delete next[version];
      return next;
    });
    try {
      const diff = await getVersionDiff(sessionId, fromVersion, version);
      setDiffByVersion((prev) => ({ ...prev, [version]: diff }));
    } catch (err) {
      setDiffErrorByVersion((prev) => ({
        ...prev,
        [version]: err instanceof Error ? err.message : '加载版本差异失败',
      }));
    } finally {
      setLoadingDiffVersion((prev) => ({ ...prev, [version]: false }));
    }
  };

  const handleRollbackClick = async (version: number) => {
    if (rollingBackVersion !== null) return;
    setRollingBackVersion(version);
    try {
      await onVersionRollback(version);
      setOpenDiffVersions({});
      setDiffByVersion({});
    } finally {
      setRollingBackVersion(null);
    }
  };

  const sortedFiles = React.useMemo(() => {
    const files = workspace?.files ?? [];
    return [...files].sort((a, b) => {
      const ia = PRIORITY_FILES.indexOf(a.name);
      const ib = PRIORITY_FILES.indexOf(b.name);
      if (ia !== -1 && ib !== -1) return ia - ib;
      if (ia !== -1) return -1;
      if (ib !== -1) return 1;
      return a.path.localeCompare(b.path);
    });
  }, [workspace?.files]);

  useEffect(() => {
    setSlideIdx(0);
    setSheetIdx(0);
  }, [effectiveArtifact?.workspace_name, effectiveArtifact?.filename]);

  useEffect(() => {
    if (activeTab !== 'preview' || previews.length <= 1) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        document.activeElement?.tagName === 'TEXTAREA' ||
        document.activeElement?.tagName === 'INPUT'
      ) {
        return;
      }
      if (e.key === 'ArrowLeft') {
        setSlideIdx((i) => (i - 1 + previews.length) % previews.length);
      } else if (e.key === 'ArrowRight') {
        setSlideIdx((i) => (i + 1) % previews.length);
      } else if (e.key === 'Escape') {
        setZoomedImg(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [activeTab, previews.length]);

  useEffect(() => {
    if (activeTab !== 'source' || sortedFiles.length === 0) return;
    if (!selectedFile || !sortedFiles.some((f) => f.path === selectedFile)) {
      setSelectedFile(sortedFiles[0].path);
    }
  }, [activeTab, sortedFiles, selectedFile]);

  useEffect(() => {
    if (activeTab !== 'source' || !sessionId || !selectedFile) return;
    let cancelled = false;
    setLoadingFile(true);
    setFileError(null);
    getWorkspaceFileContent(sessionId, selectedFile)
      .then((res) => {
        if (!cancelled) setFileContent(res.content);
      })
      .catch((err) => {
        if (!cancelled) setFileError(err instanceof Error ? err.message : '读取源码失败');
      })
      .finally(() => {
        if (!cancelled) setLoadingFile(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeTab, sessionId, selectedFile]);

  const handleCopyCode = async () => {
    if (!fileContent) return;
    try {
      await navigator.clipboard.writeText(fileContent);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // ignore clipboard errors
    }
  };

  const validation = (workspace?.validation ?? effectiveArtifact?.validation ?? null) as Record<
    string,
    unknown
  > | null;
  const decisionRecord = (workspace?.decision_record ?? null) as Record<string, unknown> | null;
  const safeSlideIdx = previews.length > 0 ? Math.min(slideIdx, previews.length - 1) : 0;
  const activeSheet = sheets[Math.min(sheetIdx, Math.max(0, sheets.length - 1))];

  return (
    <section className="flex h-full w-full flex-col bg-[#ECECEF]">
      {/* Subtle Stage Action Sub-bar (Mobile Dedicated 2-Row Bar for Zero Crowding) */}
      <div className="shrink-0 border-b border-black/[0.08] bg-white">
        <div className="flex h-10 items-center justify-between gap-2 px-3.5 sm:px-4">
          <div className="flex min-w-0 items-center gap-2">
            {effectiveArtifact && <ArtifactBadge type={effectiveArtifact.artifact_type} size="xs" />}
            <span
              title={effectiveArtifact?.filename || workspace?.workspace_name || '文档画布'}
              className="truncate font-mono text-[11.5px] font-medium text-[#373C47]"
            >
              {effectiveArtifact?.filename || workspace?.workspace_name || '等待构建文档'}
            </span>
            {effectiveArtifact && (
              <span className="hidden text-[11px] text-[#047857] sm:inline">
                · {effectiveArtifact.qa_status}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {effectiveArtifact && (
              <button
                type="button"
                onClick={onSaveAsTemplate}
                title="将当前样式保存为自定义模板"
                aria-label="保存为自定义模板"
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11.5px] font-medium text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
              >
                <BookmarkPlus className="h-3.5 w-3.5" />
                <span className="hidden xl:inline">存为模板</span>
              </button>
            )}
            <button
              type="button"
              onClick={onRefreshWorkspace}
              title="刷新画布"
              aria-label="刷新工作区"
              className="rounded-md p-1.5 text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingWorkspace ? 'animate-spin' : ''}`} />
            </button>
            <button
              type="button"
              onClick={onClose}
              title="关闭画布"
              aria-label="关闭工作区面板"
              className="rounded-md p-1.5 text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115] lg:hidden"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Dedicated Full-Width Mobile Tab Row (<lg) */}
        <div className="grid grid-cols-4 gap-1 border-t border-black/[0.06] bg-[#F7F7F8] px-3 py-1.5 lg:hidden">
          {(
            [
              { id: 'preview', label: '预览' },
              { id: 'source', label: '源码' },
              { id: 'qa', label: '质检' },
              { id: 'versions', label: '版本' },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => onTabChange(t.id)}
              className={`rounded-md py-1 text-[12px] font-medium transition-colors ${
                activeTab === t.id
                  ? 'bg-white text-[#0F1115] shadow-[0_1px_2px_rgba(15,17,21,0.08)]'
                  : 'text-[#525866]'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* HERO STAGE CONTENT */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* PREVIEW TAB — Architectural Drafting Stage */}
        {activeTab === 'preview' && (
          <div className="drafting-stage flex min-h-full flex-col">
            {!effectiveArtifact ? (
              <div className="flex flex-1 flex-col items-center justify-center p-8 text-center">
                {isStreaming ? (
                  <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-[0_12px_36px_-12px_rgba(15,17,21,0.14)]">
                    <Loader2 className="mx-auto h-6 w-6 animate-spin text-[#1D4ED8]" />
                    <p className="mt-3 text-[13.5px] font-medium text-[#0F1115]">
                      正在编排与渲染文档画布...
                    </p>
                    <p className="mt-1 text-[12px] text-[#868C98]">
                      编译通过后，高清幻灯片、文档页或数据表将直接呈现在此画布上。
                    </p>
                  </div>
                ) : (
                  <div className="w-full max-w-md rounded-2xl border border-dashed border-black/[0.15] bg-white/80 p-8">
                    <p className="text-[13.5px] font-medium text-[#373C47]">等待文档生成</p>
                    <p className="mt-1 text-[12px] text-[#868C98]">
                      在左侧输入创作指令后，生成的 PPTX、Word 或 Excel 将直接在此高清预览。
                    </p>
                  </div>
                )}
              </div>
            ) : effectiveArtifact.artifact_type === 'pptx' ? (
              /* KEYNOTE-STYLE PRESENTATION CANVAS */
              <div className="flex flex-1 flex-col justify-between p-5 sm:p-7">
                {previews.length > 0 ? (
                  <>
                    {/* Centered Hero 16:9 Slide Canvas */}
                    <div className="mx-auto flex w-full max-w-[920px] flex-1 flex-col items-center justify-center">
                      <div className="group relative w-full">
                        <button
                          type="button"
                          onClick={() => setZoomedImg(previews[safeSlideIdx])}
                          aria-label={`放大查看第 ${safeSlideIdx + 1} 页幻灯片`}
                          className="block w-full cursor-zoom-in rounded-xl focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#1D4ED8]"
                        >
                          <img
                            src={previews[safeSlideIdx]}
                            alt={`Slide ${safeSlideIdx + 1}`}
                            className="aspect-[16/9] w-full rounded-xl bg-white object-contain shadow-[0_20px_50px_-15px_rgba(15,17,21,0.28),0_0_0_1px_rgba(15,17,21,0.08)]"
                          />
                        </button>
                        <button
                          type="button"
                          onClick={() => setZoomedImg(previews[safeSlideIdx])}
                          title="全屏查看"
                          aria-label="全屏放大查看"
                          className="absolute right-3.5 top-3.5 rounded-full bg-[#0F1115]/80 p-2 text-white opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
                        >
                          <Maximize2 className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      {/* Floating Keynote Navigation & Pin Toolbar */}
                      <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
                        <div className="inline-flex items-center gap-1 rounded-full bg-white px-1.5 py-1 shadow-[0_2px_10px_-2px_rgba(15,17,21,0.12),0_0_0_1px_rgba(15,17,21,0.07)]">
                          <button
                            type="button"
                            disabled={previews.length <= 1}
                            onClick={() =>
                              setSlideIdx((i) => (i - 1 + previews.length) % previews.length)
                            }
                            aria-label="上一页"
                            className="rounded-full p-1 text-[#0F1115] hover:bg-black/[0.06] disabled:opacity-30"
                          >
                            <ChevronLeft className="h-4 w-4" />
                          </button>
                          <span className="px-2.5 font-mono text-[12px] font-medium tabular-nums text-[#0F1115]">
                            {safeSlideIdx + 1} / {previews.length}
                          </span>
                          <button
                            type="button"
                            disabled={previews.length <= 1}
                            onClick={() => setSlideIdx((i) => (i + 1) % previews.length)}
                            aria-label="下一页"
                            className="rounded-full p-1 text-[#0F1115] hover:bg-black/[0.06] disabled:opacity-30"
                          >
                            <ChevronRight className="h-4 w-4" />
                          </button>
                        </div>

                        {onPinTarget && (
                          <button
                            type="button"
                            onClick={() =>
                              onPinTarget({
                                kind: 'slide',
                                index: safeSlideIdx + 1,
                                label: `Slide ${safeSlideIdx + 1}`,
                              })
                            }
                            title={`锚定 Slide ${safeSlideIdx + 1}，仅针对该页改稿`}
                            className="press-tactile inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-[12px] font-medium text-[#1D4ED8] shadow-[0_2px_10px_-2px_rgba(15,17,21,0.1),0_0_0_1px_rgba(29,78,216,0.2)] hover:bg-[#1D4ED8] hover:text-white"
                          >
                            <Target className="h-3.5 w-3.5" />
                            定向修改第 {safeSlideIdx + 1} 页
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Sleek Keynote Filmstrip Dock */}
                    <div className="mx-auto mt-6 flex w-full max-w-[920px] gap-2.5 overflow-x-auto pb-1">
                      {previews.map((url, idx) => (
                        <button
                          key={url + idx}
                          type="button"
                          onClick={() => setSlideIdx(idx)}
                          className={`relative w-32 shrink-0 overflow-hidden rounded-lg bg-white transition-[opacity,transform] ${
                            idx === safeSlideIdx
                              ? 'ring-2 ring-[#0F1115] ring-offset-2 ring-offset-[#ECECEF]'
                              : 'opacity-70 hover:opacity-100'
                          }`}
                        >
                          <img
                            src={url}
                            alt={`Slide ${idx + 1}`}
                            className="aspect-[16/9] w-full object-cover"
                          />
                          <span className="absolute bottom-1 right-1 rounded bg-[#0F1115]/80 px-1.5 py-0.5 font-mono text-[9.5px] tabular-nums text-white">
                            {String(idx + 1).padStart(2, '0')}
                          </span>
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="m-auto rounded-xl bg-white p-6 text-center text-[12px] text-[#525866]">
                    未检测到渲染图片（请检查环境自检中 LibreOffice / Poppler 状态）。
                  </div>
                )}
              </div>
            ) : effectiveArtifact.artifact_type === 'docx' ? (
              /* EDITORIAL A4 PAPER CANVAS */
              <div className="mx-auto w-full max-w-[760px] space-y-6 p-6">
                {previews.length > 0 ? (
                  previews.map((url, idx) => (
                    <div key={url + idx} className="space-y-1.5">
                      <div className="flex items-center justify-between px-1 text-[11px] text-[#525866]">
                        <span className="font-mono tabular-nums">第 {idx + 1} 页</span>
                        <button
                          type="button"
                          onClick={() => setZoomedImg(url)}
                          className="inline-flex items-center gap-1 hover:text-[#0F1115]"
                        >
                          <Maximize2 className="h-3 w-3" />
                          放大
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={() => setZoomedImg(url)}
                        aria-label={`放大查看文档第 ${idx + 1} 页`}
                        className="block w-full cursor-zoom-in rounded-lg focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#1D4ED8]"
                      >
                        <img
                          src={url}
                          alt={`Doc page ${idx + 1}`}
                          className="w-full rounded-lg bg-white shadow-[0_14px_40px_-14px_rgba(15,17,21,0.22),0_0_0_1px_rgba(15,17,21,0.08)]"
                        />
                      </button>
                    </div>
                  ))
                ) : (
                  <div className="rounded-xl bg-white p-6 text-center text-[12px] text-[#525866]">
                    DOCX 已生成，可切换到「源码」查看 `document.json` 或点击顶部导出。
                  </div>
                )}
              </div>
            ) : (
              /* SPREADSHEET WORKBOOK CANVAS */
              <div className="mx-auto w-full max-w-[960px] space-y-5 p-6">
                {sheets.length > 0 && (
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {sheets.map((s, idx) => (
                        <button
                          key={s.name + idx}
                          type="button"
                          onClick={() => setSheetIdx(idx)}
                          className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-[12px] font-medium transition-colors ${
                            idx === sheetIdx
                              ? 'bg-[#0F1115] text-white'
                              : 'bg-white text-[#373C47] shadow-[0_0_0_1px_rgba(15,17,21,0.08)] hover:bg-[#FAFAFB]'
                          }`}
                        >
                          <FileSpreadsheet className="h-3.5 w-3.5" />
                          {s.name}
                        </button>
                      ))}
                      {onPinTarget && activeSheet && (
                        <button
                          type="button"
                          onClick={() =>
                            onPinTarget({
                              kind: 'sheet',
                              name: activeSheet.name,
                              label: `Sheet: ${activeSheet.name}`,
                            })
                          }
                          className="press-tactile ml-auto inline-flex items-center gap-1.5 rounded-md bg-white px-3 py-1.5 text-[12px] font-medium text-[#1D4ED8] shadow-[0_0_0_1px_rgba(29,78,216,0.2)] hover:bg-[#1D4ED8] hover:text-white"
                        >
                          <Target className="h-3.5 w-3.5" />
                          定向修改此表
                        </button>
                      )}
                    </div>

                    {activeSheet && (
                      <>
                        <div className="overflow-x-auto rounded-xl bg-white shadow-[0_10px_30px_-12px_rgba(15,17,21,0.16),0_0_0_1px_rgba(15,17,21,0.08)]">
                          <table className="min-w-full border-collapse text-left text-[12px]">
                            {activeSheet.columns && activeSheet.columns.length > 0 && (
                              <thead className="bg-[#F7F7F8] text-[#0F1115]">
                                <tr>
                                  {activeSheet.columns.map((c, idx) => (
                                    <th
                                      key={idx}
                                      className="whitespace-nowrap border-b border-black/[0.08] px-3.5 py-2.5 font-semibold"
                                    >
                                      {c}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                            )}
                            <tbody className="divide-y divide-black/[0.06]">
                              {activeSheet.rows.map((r, rIdx) => (
                                <tr key={rIdx} className="hover:bg-[#FAFAFB]">
                                  {r.map((cell, cIdx) => {
                                    const txt = cell === null || cell === undefined ? '' : String(cell);
                                    return (
                                      <td
                                        key={cIdx}
                                        className={`whitespace-nowrap px-3.5 py-2 ${
                                          txt.startsWith('=')
                                            ? 'font-mono text-[11px] text-[#047857]'
                                            : typeof cell === 'number'
                                              ? 'font-mono text-right tabular-nums'
                                              : ''
                                        }`}
                                      >
                                        {txt}
                                      </td>
                                    );
                                  })}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>

                        {activeSheet.formulas && activeSheet.formulas.length > 0 && (
                          <div className="rounded-xl bg-white p-4 shadow-[0_0_0_1px_rgba(15,17,21,0.08)]">
                            <div className="mb-2.5 text-[12px] font-semibold text-[#0F1115]">
                              公式审计 ({activeSheet.formulas.length})
                            </div>
                            <div className="grid gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
                              {activeSheet.formulas.slice(0, 18).map((f, idx) => (
                                <div
                                  key={idx}
                                  className="flex items-center justify-between gap-2 rounded-md bg-[#F7F7F8] px-2.5 py-1.5 font-mono text-[11px]"
                                >
                                  <span className="font-semibold text-[#C2410C]">{f.cell}</span>
                                  <span className="truncate text-[#047857]">{f.formula}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                )}

                {previews.length > 0 && (
                  <div className="space-y-3">
                    <div className="text-[12px] font-medium text-[#525866]">打印排版渲染预览</div>
                    {previews.map((url, idx) => (
                      <button
                        key={url + idx}
                        type="button"
                        onClick={() => setZoomedImg(url)}
                        aria-label={`放大查看表格预览第 ${idx + 1} 页`}
                        className="block w-full cursor-zoom-in rounded-xl focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[#1D4ED8]"
                      >
                        <img
                          src={url}
                          alt={`Sheet preview ${idx + 1}`}
                          className="w-full rounded-xl bg-white shadow-[0_14px_36px_-14px_rgba(15,17,21,0.18),0_0_0_1px_rgba(15,17,21,0.08)]"
                        />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* SOURCE CODE IDE TAB */}
        {activeTab === 'source' && (
          <div className="flex h-full min-h-[420px] flex-col bg-[#111214]">
            {sortedFiles.length === 0 ? (
              <div className="p-8 text-center text-[12px] text-zinc-400">
                暂无源码文件，生成产物后即可查阅完整工程源码。
              </div>
            ) : (
              <div className="flex flex-1 flex-col overflow-hidden">
                <div className="flex gap-1 overflow-x-auto border-b border-white/[0.08] bg-[#18191C] px-3 py-2">
                  {sortedFiles.map((file) => {
                    const active = selectedFile === file.path;
                    return (
                      <button
                        key={file.path}
                        type="button"
                        onClick={() => setSelectedFile(file.path)}
                        className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1 text-[11.5px] transition-colors ${
                          active
                            ? 'bg-white/[0.12] font-medium text-white'
                            : 'text-zinc-400 hover:bg-white/[0.06] hover:text-zinc-200'
                        }`}
                      >
                        {getFileIcon(file.name)}
                        <span className="font-mono">{file.path}</span>
                        {typeof file.size_bytes === 'number' && (
                          <span className="font-mono text-[10px] tabular-nums opacity-60">
                            {formatBytes(file.size_bytes)}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>

                <div className="relative flex flex-1 flex-col overflow-hidden">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-2 text-[11px] text-zinc-400">
                    <span className="truncate font-mono">{selectedFile}</span>
                    <button
                      type="button"
                      onClick={handleCopyCode}
                      className="inline-flex shrink-0 items-center gap-1 rounded px-2 py-0.5 text-[11px] text-zinc-300 transition-colors hover:bg-white/10 hover:text-white"
                    >
                      {copied ? (
                        <>
                          <Check className="h-3 w-3 text-emerald-400" />
                          已复制
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" />
                          复制源码
                        </>
                      )}
                    </button>
                  </div>

                  {loadingFile ? (
                    <div className="p-6 font-mono text-xs text-zinc-400">加载源码中...</div>
                  ) : fileError ? (
                    <div className="p-6 text-xs text-red-300">{fileError}</div>
                  ) : (
                    <div className="flex-1 overflow-auto p-4 font-mono text-[12px] leading-relaxed text-zinc-100">
                      <table className="w-full border-collapse">
                        <tbody>
                          {fileContent.split('\n').map((line, idx) => (
                            <tr key={idx} className="hover:bg-white/[0.04]">
                              <td className="w-10 select-none pr-3 text-right align-top tabular-nums text-zinc-600">
                                {idx + 1}
                              </td>
                              <td className="whitespace-pre text-zinc-200">{line || ' '}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* QA & TRACEABILITY TAB */}
        {activeTab === 'qa' && (
          <div className="mx-auto max-w-[820px] space-y-4 p-6">
            <div className="rounded-xl bg-white p-5 shadow-[0_0_0_1px_rgba(15,17,21,0.08)]">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h3 className="text-[13.5px] font-semibold text-[#0F1115]">确定性 QA 校验报告</h3>
                {effectiveArtifact && (
                  <span
                    className={`inline-flex items-center gap-1 font-mono text-[11.5px] font-medium ${
                      effectiveArtifact.qa_status.toLowerCase().includes('pass') ||
                      effectiveArtifact.qa_status.toLowerCase() === 'ok'
                        ? 'text-[#047857]'
                        : 'text-[#C2410C]'
                    }`}
                  >
                    {effectiveArtifact.qa_status.toLowerCase().includes('pass') ||
                    effectiveArtifact.qa_status.toLowerCase() === 'ok' ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    )}
                    {effectiveArtifact.qa_status}
                  </span>
                )}
              </div>

              {validation ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 gap-x-6 gap-y-3 border-y border-black/[0.07] py-3.5 text-[12px] sm:grid-cols-3">
                    {Object.entries(validation)
                      .filter(
                        ([, v]) =>
                          typeof v === 'string' ||
                          typeof v === 'number' ||
                          typeof v === 'boolean',
                      )
                      .slice(0, 12)
                      .map(([k, v]) => (
                        <div key={k} className="min-w-0">
                          <div className="font-mono text-[10px] uppercase text-[#868C98]">{k}</div>
                          <div className="mt-0.5 truncate font-mono text-[12px] font-medium text-[#0F1115]">
                            {String(v)}
                          </div>
                        </div>
                      ))}
                  </div>

                  <details open>
                    <summary className="cursor-pointer text-[12px] font-medium text-[#525866]">
                      完整校验 JSON
                    </summary>
                    <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-[#F7F7F8] p-3 font-mono text-[11px] text-[#1F2329]">
                      {JSON.stringify(validation, null, 2)}
                    </pre>
                  </details>
                </div>
              ) : (
                <p className="text-[12px] text-[#868C98]">
                  产物编译质检完成后将展示 SHA-256、结构完整性、配色与公式审计详情。
                </p>
              )}
            </div>

            <div className="rounded-xl bg-white p-5 shadow-[0_0_0_1px_rgba(15,17,21,0.08)]">
              <h3 className="mb-2 text-[13.5px] font-semibold text-[#0F1115]">设计决策追溯</h3>
              {decisionRecord ? (
                <pre className="max-h-72 overflow-auto rounded-lg bg-[#F7F7F8] p-3 font-mono text-[11px] leading-relaxed text-[#1F2329]">
                  {JSON.stringify(decisionRecord, null, 2)}
                </pre>
              ) : (
                <p className="text-[12px] text-[#868C98]">
                  记录本次产物的模板选择、版式节奏与数据来源映射。
                </p>
              )}
            </div>
          </div>
        )}

        {/* VERSIONS, DIFF & ROLLBACK TAB */}
        {activeTab === 'versions' && (
          <div className="mx-auto max-w-[820px] space-y-3 p-6">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-[13.5px] font-semibold text-[#0F1115]">版本历史与回滚</h3>
              <button
                type="button"
                onClick={onRefreshVersions}
                disabled={loadingVersions}
                className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-[11.5px] font-medium text-[#373C47] shadow-[0_0_0_1px_rgba(15,17,21,0.08)] hover:bg-[#FAFAFB] disabled:opacity-50"
              >
                <RefreshCw className={`h-3 w-3 ${loadingVersions ? 'animate-spin' : ''}`} />
                刷新
              </button>
            </div>

            {loadingVersions && sortedVersionsDesc.length === 0 ? (
              <div className="flex items-center justify-center gap-2 py-12 text-[12px] text-[#868C98]">
                <Loader2 className="h-4 w-4 animate-spin text-[#1D4ED8]" />
                加载版本记录...
              </div>
            ) : sortedVersionsDesc.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-black/[0.12] bg-white px-6 py-14 text-center">
                <History className="mb-2.5 h-6 w-6 text-[#A1A6B0]" />
                <p className="text-[13px] font-medium text-[#373C47]">暂无历史快照</p>
                <p className="mt-1 max-w-[30ch] text-[12px] text-[#868C98]">
                  每次生成、局部改稿或换肤后自动记录版本，支持语义 Diff 与一键回滚。
                </p>
              </div>
            ) : (
              <div className="divide-y divide-black/[0.07] rounded-xl bg-white shadow-[0_0_0_1px_rgba(15,17,21,0.08)]">
                {sortedVersionsDesc.map((v, idx) => {
                  const isCurrent = hasExplicitCurrent
                    ? Boolean(v.is_current)
                    : v.version === latestVersionNumber;
                  const olderNeighbor = sortedVersionsDesc[idx + 1];
                  const prevVersion = olderNeighbor?.version ?? (v.version > 1 ? v.version - 1 : null);
                  const canDiff = prevVersion !== null && prevVersion < v.version;
                  const diffOpen = Boolean(openDiffVersions[v.version]);
                  const diffLoading = Boolean(loadingDiffVersion[v.version]);
                  const diffError = diffErrorByVersion[v.version];
                  const diffData = diffByVersion[v.version];
                  const isRollingBack = rollingBackVersion === v.version;

                  const qaLower = (v.qa_status ?? '').toLowerCase();
                  const qaOk = qaLower.includes('pass') || qaLower === 'ok' || qaLower === 'verified';

                  return (
                    <div key={v.version} className="p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                          <span
                            className={`rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold tabular-nums ${
                              isCurrent ? 'bg-[#0F1115] text-white' : 'bg-[#F3F4F6] text-[#373C47]'
                            }`}
                          >
                            v{v.version}
                          </span>
                          {isCurrent && (
                            <span className="text-[11px] font-medium text-[#047857]">当前</span>
                          )}
                          <ArtifactBadge type={v.artifact_type} size="xs" />
                          <span className="truncate text-[13px] font-medium text-[#0F1115]">
                            {v.title}
                          </span>
                        </div>

                        {v.qa_status && (
                          <span
                            className={`font-mono text-[10.5px] font-medium ${
                              qaOk ? 'text-[#047857]' : 'text-[#C2410C]'
                            }`}
                          >
                            {v.qa_status}
                          </span>
                        )}
                      </div>

                      {v.summary && (
                        <p className="mt-1.5 text-[12px] leading-relaxed text-[#525866]">
                          {v.summary}
                        </p>
                      )}

                      <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-[#868C98]">
                        {v.created_at && (
                          <span className="inline-flex items-center gap-1 font-mono tabular-nums">
                            <Clock className="h-3 w-3" />
                            {formatVersionTime(v.created_at)}
                          </span>
                        )}
                        {v.template_id && (
                          <span className="font-mono text-[10.5px]">{v.template_id}</span>
                        )}
                        {v.sha256 && (
                          <span title={`SHA-256: ${v.sha256}`} className="font-mono text-[10.5px]">
                            #{v.sha256.slice(0, 8)}
                          </span>
                        )}
                      </div>

                      {(canDiff || !isCurrent) && (
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          {canDiff && prevVersion !== null && (
                            <button
                              type="button"
                              onClick={() => void handleToggleDiff(v.version, prevVersion)}
                              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11.5px] font-medium transition-colors ${
                                diffOpen
                                  ? 'bg-[#0F1115] text-white'
                                  : 'bg-[#F3F4F6] text-[#373C47] hover:bg-[#E5E7EB] hover:text-[#0F1115]'
                              }`}
                            >
                              <GitCompare className="h-3 w-3" />
                              查看 Diff (v{prevVersion} → v{v.version})
                              {diffOpen ? (
                                <ChevronDown className="h-3 w-3" />
                              ) : (
                                <ChevronRight className="h-3 w-3" />
                              )}
                            </button>
                          )}

                          {!isCurrent && (
                            <button
                              type="button"
                              disabled={rollingBackVersion !== null}
                              onClick={() => void handleRollbackClick(v.version)}
                              className="press-tactile inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[11.5px] font-medium text-[#C2410C] transition-colors hover:bg-[#FFF3ED] disabled:opacity-50"
                            >
                              {isRollingBack ? (
                                <>
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                  回滚中...
                                </>
                              ) : (
                                <>
                                  <RotateCcw className="h-3 w-3" />
                                  回滚到此版本
                                </>
                              )}
                            </button>
                          )}
                        </div>
                      )}

                      {diffOpen && (
                        <div className="mt-3 rounded-lg bg-[#F7F7F8] p-3">
                          {diffLoading ? (
                            <div className="flex items-center gap-2 py-1 text-[12px] text-[#525866]">
                              <Loader2 className="h-3.5 w-3.5 animate-spin text-[#1D4ED8]" />
                              正在对比 v{prevVersion} → v{v.version}...
                            </div>
                          ) : diffError ? (
                            <div className="text-[12px] text-red-700">{diffError}</div>
                          ) : diffData ? (
                            <div className="space-y-2.5">
                              <div className="flex items-center justify-between text-[11.5px]">
                                <span className="font-medium text-[#0F1115]">
                                  变更摘要 (v{diffData.from_version} → v{diffData.to_version})
                                </span>
                                <span className="font-mono tabular-nums text-[#868C98]">
                                  {diffData.changes.length} 处
                                </span>
                              </div>

                              {diffData.changes.length > 0 ? (
                                <div className="space-y-1.5">
                                  {diffData.changes.map((chg, cIdx) => {
                                    const badgeStyle =
                                      chg.kind === 'added'
                                        ? 'text-[#047857]'
                                        : chg.kind === 'removed'
                                          ? 'text-red-700'
                                          : 'text-[#B45309]';
                                    const badgeText =
                                      chg.kind === 'added'
                                        ? '+ 新增'
                                        : chg.kind === 'removed'
                                          ? '- 删除'
                                          : '~ 修改';
                                    return (
                                      <div
                                        key={`${chg.target}-${cIdx}`}
                                        className="flex items-start gap-2 rounded-md bg-white px-2.5 py-1.5 text-[12px]"
                                      >
                                        <span className={`shrink-0 font-mono text-[10.5px] font-semibold ${badgeStyle}`}>
                                          {badgeText}
                                        </span>
                                        <div className="min-w-0 flex-1">
                                          {chg.target && (
                                            <span className="mr-1.5 font-mono text-[11px] font-medium text-[#0F1115]">
                                              {chg.target}
                                            </span>
                                          )}
                                          <span className="text-[#373C47]">{chg.detail}</span>
                                        </div>
                                      </div>
                                    );
                                  })}
                                </div>
                              ) : (
                                <div className="text-[12px] text-[#868C98]">未检出结构化差异。</div>
                              )}

                              {diffData.unified_diff && (
                                <details className="overflow-hidden rounded-md bg-[#111214]">
                                  <summary className="cursor-pointer select-none px-3 py-1.5 font-mono text-[11px] text-zinc-300 hover:bg-white/5">
                                    Unified JSON Diff ({diffData.unified_diff.split('\n').length} 行)
                                  </summary>
                                  <pre className="max-h-60 overflow-auto border-t border-white/10 p-2.5 font-mono text-[10.5px] leading-relaxed">
                                    {diffData.unified_diff.split('\n').map((line, lIdx) => {
                                      const lineClass =
                                        line.startsWith('+') && !line.startsWith('+++')
                                          ? 'bg-emerald-500/15 text-emerald-300'
                                          : line.startsWith('-') && !line.startsWith('---')
                                            ? 'bg-red-500/15 text-red-300'
                                            : line.startsWith('@@')
                                              ? 'text-amber-300'
                                              : 'text-zinc-300';
                                      return (
                                        <div key={lIdx} className={`px-1 ${lineClass}`}>
                                          {line || ' '}
                                        </div>
                                      );
                                    })}
                                  </pre>
                                </details>
                              )}
                            </div>
                          ) : null}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Lightbox Zoom Modal */}
      {zoomedImg && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="放大预览"
          className="fixed inset-0 z-50 flex items-center justify-center p-6"
        >
          <button
            type="button"
            aria-label="关闭放大预览"
            onClick={() => setZoomedImg(null)}
            className="fixed inset-0 bg-black/75 backdrop-blur-xs"
          />
          <div className="relative z-10 max-h-[92vh] max-w-[92vw] animate-modal-in motion-reduce:animate-none">
            <button
              type="button"
              aria-label="关闭放大预览"
              onClick={() => setZoomedImg(null)}
              className="absolute -top-3 -right-3 rounded-full bg-white p-1.5 text-[#0F1115] shadow-lg hover:bg-[#F3F4F6]"
            >
              <X className="h-4 w-4" />
            </button>
            <img
              src={zoomedImg}
              alt="Zoomed preview"
              className="max-h-[88vh] max-w-[90vw] rounded-xl bg-white shadow-2xl"
            />
          </div>
        </div>
      )}
    </section>
  );
};
