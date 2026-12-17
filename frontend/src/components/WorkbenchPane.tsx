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
  Code2,
  Copy,
  Download,
  Eye,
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
  ShieldCheck,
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
  if (name.endsWith('.json')) return <FileJson className="h-3.5 w-3.5 text-[#C26B3F]" />;
  if (name.endsWith('.js') || name.endsWith('.ts') || name.endsWith('.py')) {
    return <FileCode2 className="h-3.5 w-3.5 text-[#255E57]" />;
  }
  return <FileText className="h-3.5 w-3.5 text-[#6B7280]" />;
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

  // Source viewer state
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>('');
  const [loadingFile, setLoadingFile] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Versions diff & rollback state
  const [openDiffVersions, setOpenDiffVersions] = useState<Record<number, boolean>>({});
  const [diffByVersion, setDiffByVersion] = useState<Record<number, ArtifactVersionDiff>>({});
  const [loadingDiffVersion, setLoadingDiffVersion] = useState<Record<number, boolean>>({});
  const [diffErrorByVersion, setDiffErrorByVersion] = useState<Record<number, string>>({});
  const [rollingBackVersion, setRollingBackVersion] = useState<number | null>(null);

  // Clear cached diffs when switching sessions
  useEffect(() => {
    setOpenDiffVersions({});
    setDiffByVersion({});
    setLoadingDiffVersion({});
    setDiffErrorByVersion({});
    setRollingBackVersion(null);
  }, [sessionId]);

  const onRefreshVersionsRef = React.useRef(onRefreshVersions);
  onRefreshVersionsRef.current = onRefreshVersions;

  // Refresh versions when entering the Versions tab or switching sessions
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

  // Reset slide index when artifact changes
  useEffect(() => {
    setSlideIdx(0);
    setSheetIdx(0);
  }, [effectiveArtifact?.workspace_name, effectiveArtifact?.filename]);

  // Keyboard arrow navigation in Preview tab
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

  // Auto-select first source file when entering Source tab
  useEffect(() => {
    if (activeTab !== 'source' || sortedFiles.length === 0) return;
    if (!selectedFile || !sortedFiles.some((f) => f.path === selectedFile)) {
      setSelectedFile(sortedFiles[0].path);
    }
  }, [activeTab, sortedFiles, selectedFile]);

  // Fetch file content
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
    <section className="flex h-full flex-col border-l border-[#E7E5E0] bg-white">
      {/* Top Header */}
      <div className="flex items-center justify-between gap-2 border-b border-[#E7E5E0] bg-[#FAF9F6] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          {effectiveArtifact && (
            <ArtifactBadge type={effectiveArtifact.artifact_type} size="sm" showIcon />
          )}
          <div className="min-w-0">
            <h2 className="truncate text-sm font-semibold text-[#18181B]">
              {effectiveArtifact?.filename || workspace?.workspace_name || '工作区检查器'}
            </h2>
            <p className="truncate font-mono text-[10.5px] text-[#6B7280]">
              {workspace?.workspace_name || effectiveArtifact?.workspace_name || '等待产物生成'}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          {effectiveArtifact?.download_url && (
            <a
              href={effectiveArtifact.download_url}
              download={effectiveArtifact.filename}
              title="下载交付文件"
              className="inline-flex items-center gap-1 rounded-lg bg-[#255E57] px-2.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#1D4B45]"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">下载</span>
            </a>
          )}
          {effectiveArtifact && (
            <button
              type="button"
              onClick={onSaveAsTemplate}
              title="将当前样式保存为自定义模板"
              className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#3F3F46] transition-colors hover:border-[#C26B3F]/40 hover:bg-[#FBF1EB]/60 hover:text-[#B25429]"
            >
              <BookmarkPlus className="h-3.5 w-3.5" />
              <span className="hidden xl:inline">保存为模板</span>
            </button>
          )}
          <button
            type="button"
            onClick={onRefreshWorkspace}
            title="刷新工作区"
            className="rounded-lg p-1.5 text-[#6B7280] transition-colors hover:bg-[#EAE7DF] hover:text-[#18181B]"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingWorkspace ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={onClose}
            title="关闭右侧面板"
            className="rounded-lg p-1.5 text-[#6B7280] transition-colors hover:bg-[#EAE7DF] hover:text-[#18181B]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Mode Tabs */}
      <div className="flex items-center gap-1 overflow-x-auto border-b border-[#E7E5E0] bg-white px-4 pt-2">
        {(
          [
            { id: 'preview', label: '预览 Preview', icon: Eye },
            { id: 'source', label: `源码 Source (${sortedFiles.length})`, icon: Code2 },
            { id: 'qa', label: '质检 QA & 追踪', icon: ShieldCheck },
            {
              id: 'versions',
              label:
                versions.length > 0 ? `版本 Versions (${versions.length})` : '版本 Versions',
              icon: History,
            },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onTabChange(tab.id)}
              className={`relative inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap px-3 pb-2.5 pt-1 text-xs font-medium transition-colors ${
                active ? 'text-[#255E57]' : 'text-[#6B7280] hover:text-[#18181B]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
              {active && (
                <span className="absolute right-0 bottom-0 left-0 h-0.5 rounded-t bg-[#255E57]" />
              )}
            </button>
          );
        })}
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto bg-[#FAF9F6]/60">
        {/* PREVIEW TAB */}
        {activeTab === 'preview' && (
          <div className="p-4">
            {!effectiveArtifact ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#DFDDD6] bg-white px-6 py-16 text-center">
                <Eye className="mb-3 h-8 w-8 text-[#D4D4D8]" />
                <p className="text-sm font-medium text-[#3F3F46]">暂无可预览产物</p>
                <p className="mt-1 text-xs text-[#6B7280]">
                  在左侧对话生成 PPTX、DOCX 或 XLSX 后，这里将实时展示高清渲染与结构预览。
                </p>
              </div>
            ) : effectiveArtifact.artifact_type === 'pptx' ? (
              <div className="space-y-3">
                {previews.length > 0 ? (
                  <>
                    <div className="group relative overflow-hidden rounded-xl border border-[#E7E5E0] bg-white shadow-xs">
                      <img
                        src={previews[safeSlideIdx]}
                        alt={`Slide ${safeSlideIdx + 1}`}
                        onClick={() => setZoomedImg(previews[safeSlideIdx])}
                        className="aspect-[16/9] w-full cursor-zoom-in object-contain"
                      />
                      <button
                        type="button"
                        onClick={() => setZoomedImg(previews[safeSlideIdx])}
                        title="全屏放大查看"
                        className="absolute right-3 top-3 rounded-lg bg-[#18181B]/75 p-1.5 text-white opacity-0 transition group-hover:opacity-100"
                      >
                        <Maximize2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="flex items-center justify-between">
                      <button
                        type="button"
                        disabled={previews.length <= 1}
                        onClick={() =>
                          setSlideIdx((i) => (i - 1 + previews.length) % previews.length)
                        }
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#18181B] hover:bg-[#F4F2EC] disabled:opacity-40"
                      >
                        <ChevronLeft className="h-3.5 w-3.5" />
                        上一页
                      </button>
                      <span className="font-mono text-xs text-[#52525B]">
                        Slide {safeSlideIdx + 1} / {previews.length} · 支持键盘 ← / →
                      </span>
                      <button
                        type="button"
                        disabled={previews.length <= 1}
                        onClick={() => setSlideIdx((i) => (i + 1) % previews.length)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#18181B] hover:bg-[#F4F2EC] disabled:opacity-40"
                      >
                        下一页
                        <ChevronRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    {onPinTarget && (
                      <div className="flex justify-center">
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
                          className="inline-flex items-center gap-1.5 rounded-lg border border-[#255E57]/30 bg-[#EBF3F1] px-3 py-1.5 text-xs font-semibold text-[#255E57] transition hover:bg-[#255E57] hover:text-white"
                        >
                          <Target className="h-3.5 w-3.5" />
                          定向修改此页
                        </button>
                      </div>
                    )}

                    {/* Thumbnail Grid */}
                    <div className="grid grid-cols-3 gap-2 pt-1">
                      {previews.map((url, idx) => (
                        <button
                          key={url + idx}
                          type="button"
                          onClick={() => setSlideIdx(idx)}
                          className={`relative overflow-hidden rounded-lg border-2 bg-white transition ${
                            idx === safeSlideIdx
                              ? 'border-[#255E57] ring-2 ring-[#255E57]/20'
                              : 'border-[#E7E5E0] opacity-80 hover:opacity-100'
                          }`}
                        >
                          <img
                            src={url}
                            alt={`Slide ${idx + 1}`}
                            className="aspect-[16/9] w-full object-cover"
                          />
                          <span className="absolute bottom-1 right-1 rounded bg-[#18181B]/75 px-1.5 py-0.5 font-mono text-[9.5px] text-white">
                            {String(idx + 1).padStart(2, '0')}
                          </span>
                        </button>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="rounded-xl border border-[#E7E5E0] bg-white p-6 text-center text-xs text-[#6B7280]">
                    未检测到渲染图片（请检查环境自检中 LibreOffice / Poppler 状态）
                  </div>
                )}
              </div>
            ) : effectiveArtifact.artifact_type === 'docx' ? (
              <div className="space-y-4">
                {previews.length > 0 ? (
                  previews.map((url, idx) => (
                    <div
                      key={url + idx}
                      className="overflow-hidden rounded-xl border border-[#E7E5E0] bg-white p-2 shadow-xs"
                    >
                      <div className="mb-1.5 flex items-center justify-between px-1 text-[11px] text-[#6B7280]">
                        <span className="font-mono">Page {idx + 1}</span>
                        <button
                          type="button"
                          onClick={() => setZoomedImg(url)}
                          className="inline-flex items-center gap-1 hover:text-[#255E57]"
                        >
                          <Maximize2 className="h-3 w-3" />
                          放大
                        </button>
                      </div>
                      <img
                        src={url}
                        alt={`Doc page ${idx + 1}`}
                        onClick={() => setZoomedImg(url)}
                        className="w-full cursor-zoom-in rounded border border-[#E7E5E0]/70"
                      />
                    </div>
                  ))
                ) : (
                  <div className="rounded-xl border border-[#E7E5E0] bg-white p-6 text-center text-xs text-[#6B7280]">
                    DOCX 已生成，可切换到「源码 Source」查看 `document.json` 或点击上方下载。
                  </div>
                )}
              </div>
            ) : (
              /* XLSX Full Explorer */
              <div className="space-y-4">
                {sheets.length > 0 && (
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap gap-1.5">
                      {sheets.map((s, idx) => (
                        <button
                          key={s.name + idx}
                          type="button"
                          onClick={() => setSheetIdx(idx)}
                          className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                            idx === sheetIdx
                              ? 'bg-[#255E57] text-white'
                              : 'border border-[#E7E5E0] bg-white text-[#3F3F46] hover:bg-[#F4F2EC]'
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
                          title={`锚定 Sheet: ${activeSheet.name}，仅针对该表改稿`}
                          className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-[#255E57]/30 bg-[#EBF3F1] px-2.5 py-1.5 text-xs font-semibold text-[#255E57] transition hover:bg-[#255E57] hover:text-white"
                        >
                          <Target className="h-3.5 w-3.5" />
                          定向修改此表
                        </button>
                      )}
                    </div>

                    {activeSheet && (
                      <>
                        <div className="overflow-x-auto rounded-xl border border-[#E7E5E0] bg-white shadow-2xs">
                          <table className="min-w-full border-collapse text-left text-xs">
                            {activeSheet.columns && activeSheet.columns.length > 0 && (
                              <thead className="bg-[#255E57] text-white">
                                <tr>
                                  {activeSheet.columns.map((c, idx) => (
                                    <th
                                      key={idx}
                                      className="whitespace-nowrap border-r border-white/15 px-3 py-2 font-medium last:border-r-0"
                                    >
                                      {c}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                            )}
                            <tbody className="divide-y divide-[#E7E5E0]">
                              {activeSheet.rows.map((r, rIdx) => (
                                <tr key={rIdx} className="even:bg-[#FAF9F6]">
                                  {r.map((cell, cIdx) => {
                                    const txt = cell === null || cell === undefined ? '' : String(cell);
                                    return (
                                      <td
                                        key={cIdx}
                                        className={`whitespace-nowrap border-r border-[#E7E5E0]/50 px-3 py-1.5 last:border-r-0 ${
                                          txt.startsWith('=')
                                            ? 'font-mono text-[11px] text-[#255E57]'
                                            : typeof cell === 'number'
                                              ? 'font-mono text-right'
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
                          <div className="rounded-xl border border-[#E7E5E0] bg-white p-3">
                            <div className="mb-2 text-xs font-semibold text-[#18181B]">
                              公式审计 ({activeSheet.formulas.length})
                            </div>
                            <div className="grid gap-1.5 sm:grid-cols-2">
                              {activeSheet.formulas.slice(0, 16).map((f, idx) => (
                                <div
                                  key={idx}
                                  className="flex items-center justify-between gap-2 rounded-lg bg-[#FAF9F6] px-2.5 py-1.5 font-mono text-[11px]"
                                >
                                  <span className="font-semibold text-[#C26B3F]">{f.cell}</span>
                                  <span className="truncate text-[#255E57]">{f.formula}</span>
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
                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-[#52525B]">打印排版渲染预览</div>
                    {previews.map((url, idx) => (
                      <img
                        key={url + idx}
                        src={url}
                        alt={`Sheet preview ${idx + 1}`}
                        onClick={() => setZoomedImg(url)}
                        className="w-full cursor-zoom-in rounded-xl border border-[#E7E5E0] bg-white shadow-2xs"
                      />
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* SOURCE CODE TAB */}
        {activeTab === 'source' && (
          <div className="flex h-full min-h-[420px] flex-col">
            {sortedFiles.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#6B7280]">
                当前工作区暂无源码文件，生成产物后即可查看 `outline.md`、`theme.js`、`build.js` 等完整源码。
              </div>
            ) : (
              <div className="flex flex-1 flex-col overflow-hidden">
                {/* File Selector Strip */}
                <div className="flex gap-1.5 overflow-x-auto border-b border-[#E7E5E0] bg-white px-3 py-2">
                  {sortedFiles.map((file) => {
                    const active = selectedFile === file.path;
                    return (
                      <button
                        key={file.path}
                        type="button"
                        onClick={() => setSelectedFile(file.path)}
                        className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs transition ${
                          active
                            ? 'border-[#255E57]/40 bg-[#EBF3F1] font-semibold text-[#255E57]'
                            : 'border-[#E7E5E0] bg-[#FAF9F6] text-[#3F3F46] hover:bg-white'
                        }`}
                      >
                        {getFileIcon(file.name)}
                        <span className="font-mono text-[11px]">{file.path}</span>
                        {typeof file.size_bytes === 'number' && (
                          <span className="text-[10px] text-[#6B7280]">
                            {formatBytes(file.size_bytes)}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>

                {/* Code Viewer */}
                <div className="relative flex flex-1 flex-col overflow-hidden bg-[#18181B]">
                  <div className="flex items-center justify-between border-b border-white/10 px-3.5 py-2 text-[11px] text-zinc-400">
                    <span className="font-mono">{selectedFile}</span>
                    <button
                      type="button"
                      onClick={handleCopyCode}
                      className="inline-flex items-center gap-1 rounded bg-white/10 px-2 py-0.5 text-[11px] text-zinc-200 hover:bg-white/20"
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
                    <div className="flex-1 overflow-auto p-3.5 font-mono text-[11.5px] leading-relaxed text-zinc-100">
                      <table className="w-full border-collapse">
                        <tbody>
                          {fileContent.split('\n').map((line, idx) => (
                            <tr key={idx} className="hover:bg-white/5">
                              <td className="w-9 select-none pr-3 text-right align-top text-zinc-500">
                                {idx + 1}
                              </td>
                              <td className="whitespace-pre text-zinc-100">{line || ' '}</td>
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
          <div className="space-y-4 p-4">
            {/* Validation Card */}
            <div className="rounded-xl border border-[#E7E5E0] bg-white p-4">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="h-4.5 w-4.5 text-[#255E57]" />
                  <h3 className="text-sm font-semibold text-[#18181B]">
                    确定性 QA 校验报告 (.validation.json)
                  </h3>
                </div>
                {effectiveArtifact && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                      effectiveArtifact.qa_status.toLowerCase().includes('pass') ||
                      effectiveArtifact.qa_status.toLowerCase() === 'ok'
                        ? 'bg-[#EBF3F1] text-[#255E57]'
                        : 'bg-amber-50 text-amber-700'
                    }`}
                  >
                    {effectiveArtifact.qa_status.toLowerCase().includes('pass') ||
                    effectiveArtifact.qa_status.toLowerCase() === 'ok' ? (
                      <CheckCircle2 className="h-3 w-3" />
                    ) : (
                      <AlertTriangle className="h-3 w-3" />
                    )}
                    {effectiveArtifact.qa_status}
                  </span>
                )}
              </div>

              {validation ? (
                <div className="space-y-3">
                  {/* Key metrics grid */}
                  <div className="grid grid-cols-2 gap-2 text-xs">
                    {Object.entries(validation)
                      .filter(
                        ([, v]) =>
                          typeof v === 'string' ||
                          typeof v === 'number' ||
                          typeof v === 'boolean',
                      )
                      .slice(0, 10)
                      .map(([k, v]) => (
                        <div
                          key={k}
                          className="rounded-lg border border-[#E7E5E0]/80 bg-[#FAF9F6] px-2.5 py-2"
                        >
                          <div className="font-mono text-[10px] uppercase text-[#6B7280]">{k}</div>
                          <div className="mt-0.5 truncate font-mono text-xs font-semibold text-[#18181B]">
                            {String(v)}
                          </div>
                        </div>
                      ))}
                  </div>

                  {/* Full validation JSON */}
                  <details className="rounded-lg border border-[#E7E5E0] bg-[#FAF9F6]" open>
                    <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-[#52525B]">
                      完整校验详情 JSON
                    </summary>
                    <pre className="max-h-64 overflow-auto border-t border-[#E7E5E0] bg-white p-3 font-mono text-[11px] text-[#27272A]">
                      {JSON.stringify(validation, null, 2)}
                    </pre>
                  </details>
                </div>
              ) : (
                <p className="text-xs text-[#6B7280]">
                  尚未加载到 `.validation.json` 校验数据。产物完成编译与质检后会自动展示 SHA-256、结构完整性、配色一致性、动画覆盖率或公式审计结果。
                </p>
              )}
            </div>

            {/* Decision Record Card */}
            <div className="rounded-xl border border-[#E7E5E0] bg-white p-4">
              <h3 className="mb-2 text-sm font-semibold text-[#18181B]">
                设计决策追溯 (decision-record.json)
              </h3>
              {decisionRecord ? (
                <pre className="max-h-72 overflow-auto rounded-lg border border-[#E7E5E0] bg-[#FAF9F6] p-3 font-mono text-[11px] leading-relaxed text-[#27272A]">
                  {JSON.stringify(decisionRecord, null, 2)}
                </pre>
              ) : (
                <p className="text-xs text-[#6B7280]">
                  记录本次产物的模板选择、版式节奏、配色依据与数据来源映射。
                </p>
              )}
            </div>
          </div>
        )}

        {/* VERSIONS, DIFF & ROLLBACK TAB */}
        {activeTab === 'versions' && (
          <div className="space-y-3 p-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-[#255E57]" />
                <h3 className="text-sm font-semibold text-[#18181B]">
                  产物版本历史与回滚
                </h3>
              </div>
              <button
                type="button"
                onClick={onRefreshVersions}
                disabled={loadingVersions}
                className="inline-flex items-center gap-1 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1 text-[11px] font-medium text-[#52525B] transition hover:border-[#255E57]/40 hover:text-[#255E57] disabled:opacity-50"
              >
                <RefreshCw className={`h-3 w-3 ${loadingVersions ? 'animate-spin' : ''}`} />
                刷新版本
              </button>
            </div>

            {loadingVersions && sortedVersionsDesc.length === 0 ? (
              <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#E7E5E0] bg-white py-12 text-xs text-[#6B7280]">
                <Loader2 className="h-4 w-4 animate-spin text-[#255E57]" />
                正在加载版本记录...
              </div>
            ) : sortedVersionsDesc.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#DFDDD6] bg-white px-6 py-14 text-center">
                <History className="mb-3 h-8 w-8 text-[#D4D4D8]" />
                <p className="text-sm font-medium text-[#3F3F46]">暂无历史版本快照</p>
                <p className="mt-1 max-w-xs text-xs leading-relaxed text-[#6B7280]">
                  每次生成、改稿或换肤完成后都会自动沉淀版本快照，支持按版本对比语义 Diff 与一键回滚。
                </p>
              </div>
            ) : (
              <div className="relative space-y-3 pl-5">
                {/* Vertical Timeline Spine */}
                <div className="pointer-events-none absolute top-3 bottom-3 left-[7px] w-px bg-[#E7E5E0]" />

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
                    <div key={v.version} className="relative">
                      {/* Timeline Node Dot */}
                      <span
                        className={`absolute -left-5 top-3.5 flex h-3.5 w-3.5 items-center justify-center rounded-full ring-4 ring-[#FAF9F6] ${
                          isCurrent
                            ? 'bg-[#255E57]'
                            : 'border-2 border-[#C7C3B8] bg-white'
                        }`}
                      />

                      <div
                        className={`overflow-hidden rounded-xl border bg-white transition-colors ${
                          isCurrent
                            ? 'border-[#255E57]/45 shadow-[0_2px_8px_rgba(37,94,87,0.06)]'
                            : 'border-[#E7E5E0]'
                        }`}
                      >
                        <div className="p-3.5">
                          {/* Version Title Row */}
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                              <span
                                className={`inline-flex items-center rounded-md px-2 py-0.5 font-mono text-[11px] font-bold ${
                                  isCurrent
                                    ? 'bg-[#255E57] text-white'
                                    : 'bg-[#F4F2EC] text-[#3F3F46] ring-1 ring-[#E7E5E0]'
                                }`}
                              >
                                v{v.version}
                              </span>
                              {isCurrent && (
                                <span className="rounded-full bg-[#EBF3F1] px-2 py-0.5 text-[10px] font-semibold text-[#255E57] ring-1 ring-[#C7DDD8]">
                                  当前
                                </span>
                              )}
                              <ArtifactBadge type={v.artifact_type} size="xs" />
                              <span className="truncate text-xs font-semibold text-[#18181B]">
                                {v.title}
                              </span>
                            </div>

                            {v.qa_status && (
                              <span
                                className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                                  qaOk
                                    ? 'bg-[#EBF3F1] text-[#255E57]'
                                    : 'bg-amber-50 text-amber-700 ring-1 ring-amber-200/80'
                                }`}
                              >
                                {qaOk ? (
                                  <CheckCircle2 className="h-2.5 w-2.5" />
                                ) : (
                                  <AlertTriangle className="h-2.5 w-2.5" />
                                )}
                                {v.qa_status}
                              </span>
                            )}
                          </div>

                          {/* Summary */}
                          {v.summary && (
                            <p className="mt-1.5 text-xs leading-relaxed text-[#3F3F46]">
                              {v.summary}
                            </p>
                          )}

                          {/* Metadata Row */}
                          <div className="mt-2 flex flex-wrap items-center gap-2 text-[10.5px] text-[#6B7280]">
                            {v.created_at && (
                              <span className="inline-flex items-center gap-1 font-mono">
                                <Clock className="h-3 w-3 text-[#9CA3AF]" />
                                {formatVersionTime(v.created_at)}
                              </span>
                            )}
                            {v.template_id && (
                              <span className="rounded bg-[#FAF9F6] px-1.5 py-0.5 font-mono text-[10px] text-[#52525B] ring-1 ring-[#E7E5E0]">
                                {v.template_id}
                              </span>
                            )}
                            {v.sha256 && (
                              <span
                                title={`SHA-256: ${v.sha256}`}
                                className="rounded bg-[#FAF9F6] px-1.5 py-0.5 font-mono text-[10px] text-[#9CA3AF]"
                              >
                                #{v.sha256.slice(0, 8)}
                              </span>
                            )}
                          </div>

                          {/* Action Buttons */}
                          {(canDiff || !isCurrent) && (
                            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#E7E5E0]/70 pt-2.5">
                              {canDiff && prevVersion !== null && (
                                <button
                                  type="button"
                                  onClick={() => void handleToggleDiff(v.version, prevVersion)}
                                  className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                                    diffOpen
                                      ? 'border-[#255E57]/45 bg-[#EBF3F1] text-[#1F4E48]'
                                      : 'border-[#E7E5E0] bg-[#FAF9F6] text-[#3F3F46] hover:border-[#255E57]/40 hover:bg-white hover:text-[#255E57]'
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
                                  className="inline-flex items-center gap-1 rounded-lg border border-[#E7C2AE] bg-[#FBF1EB]/60 px-2.5 py-1 text-[11px] font-medium text-[#B25429] transition hover:border-[#C26B3F] hover:bg-[#FBF1EB] disabled:opacity-50"
                                >
                                  {isRollingBack ? (
                                    <>
                                      <Loader2 className="h-3 w-3 animate-spin" />
                                      正在回滚...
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
                        </div>

                        {/* Expandable Diff Panel */}
                        {diffOpen && (
                          <div className="border-t border-[#E7E5E0] bg-[#FAF9F6]/85 p-3">
                            {diffLoading ? (
                              <div className="flex items-center gap-2 py-2 text-xs text-[#6B7280]">
                                <Loader2 className="h-3.5 w-3.5 animate-spin text-[#255E57]" />
                                正在对比 v{prevVersion} → v{v.version} 语义差异...
                              </div>
                            ) : diffError ? (
                              <div className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-2 text-xs text-red-700">
                                {diffError}
                              </div>
                            ) : diffData ? (
                              <div className="space-y-2.5">
                                <div className="flex items-center justify-between text-[11px] text-[#52525B]">
                                  <span className="font-semibold text-[#18181B]">
                                    语义变更摘要 (v{diffData.from_version} → v{diffData.to_version})
                                  </span>
                                  <span className="font-mono text-[10.5px] text-[#6B7280]">
                                    {diffData.changes.length} 处变动
                                  </span>
                                </div>

                                {diffData.changes.length > 0 ? (
                                  <div className="space-y-1.5">
                                    {diffData.changes.map((chg, cIdx) => {
                                      const badgeStyle =
                                        chg.kind === 'added'
                                          ? 'bg-emerald-50 text-emerald-700 ring-emerald-200'
                                          : chg.kind === 'removed'
                                            ? 'bg-red-50 text-red-700 ring-red-200'
                                            : 'bg-amber-50 text-amber-800 ring-amber-200';
                                      const badgeText =
                                        chg.kind === 'added'
                                          ? '+ 新增'
                                          : chg.kind === 'removed'
                                            ? '- 删除'
                                            : '~ 修改';
                                      return (
                                        <div
                                          key={`${chg.target}-${cIdx}`}
                                          className="flex items-start gap-2 rounded-lg border border-[#E7E5E0]/90 bg-white px-2.5 py-1.5 text-xs"
                                        >
                                          <span
                                            className={`mt-0.5 inline-flex shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ring-1 ${badgeStyle}`}
                                          >
                                            {badgeText}
                                          </span>
                                          <div className="min-w-0 flex-1">
                                            {chg.target && (
                                              <span className="mr-1.5 font-mono text-[11px] font-semibold text-[#18181B]">
                                                {chg.target}
                                              </span>
                                            )}
                                            <span className="text-[11.5px] text-[#3F3F46]">
                                              {chg.detail}
                                            </span>
                                          </div>
                                        </div>
                                      );
                                    })}
                                  </div>
                                ) : (
                                  <div className="rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-2 text-xs text-[#6B7280]">
                                    两个版本间未检出结构化语义差异。
                                  </div>
                                )}

                                {diffData.unified_diff && (
                                  <details className="overflow-hidden rounded-lg border border-[#E7E5E0] bg-[#18181B]">
                                    <summary className="cursor-pointer select-none px-3 py-1.5 font-mono text-[11px] text-zinc-300 hover:bg-white/5">
                                      查看 Unified JSON Diff ({diffData.unified_diff.split('\n').length} 行)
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
          onClick={() => setZoomedImg(null)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-6 backdrop-blur-xs"
        >
          <div className="relative max-h-[92vh] max-w-[92vw]" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              onClick={() => setZoomedImg(null)}
              className="absolute -top-3 -right-3 rounded-full bg-white p-1.5 text-[#18181B] shadow-lg hover:bg-[#F4F2EC]"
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
