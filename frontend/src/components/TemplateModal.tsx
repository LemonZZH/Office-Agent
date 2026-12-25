import React, { useEffect, useMemo, useState } from 'react';
import {
  BookmarkPlus,
  Check,
  Loader2,
  Palette,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import type { ConcreteArtifactType, StudioTemplate } from '../types/studio';
import { ArtifactBadge, extractTemplateColors } from './ArtifactBadge';

type FilterTab = 'all' | ConcreteArtifactType | 'custom';

interface TemplateModalProps {
  open: boolean;
  mode: 'browse' | 'save';
  templates: StudioTemplate[];
  selectedTemplateId: string | null;
  activeSessionId: string | null;
  hasActiveArtifact: boolean;
  onClose: () => void;
  onSelectTemplate: (tpl: StudioTemplate) => void;
  onDeleteTemplate: (id: string) => Promise<void>;
  onSaveFromSession: (payload: {
    session_id: string;
    name: string;
    description?: string;
    scenario?: string;
    tags?: string[];
  }) => Promise<void>;
  onSwitchMode: (mode: 'browse' | 'save') => void;
}

const TemplateMiniPreview: React.FC<{ template: StudioTemplate }> = ({ template }) => {
  const c = extractTemplateColors(template);

  if (template.artifact_type === 'pptx') {
    return (
      <div
        className="relative aspect-[16/9] w-full overflow-hidden rounded-lg border border-black/8 p-3 transition-transform duration-200 group-hover:scale-[1.01]"
        style={{ backgroundColor: c.bg, color: c.text }}
      >
        {/* Subtle decorative motif */}
        <div
          className="absolute -right-6 -top-6 h-20 w-20 rounded-full opacity-18"
          style={{ backgroundColor: c.accent }}
        />
        <div
          className="mb-2 h-1 w-8 rounded-full"
          style={{ backgroundColor: c.accent }}
        />
        <div className="text-[11px] font-bold leading-tight line-clamp-1" style={{ color: c.text }}>
          {template.name}
        </div>
        <div className="mt-1 text-[9px] opacity-75 line-clamp-1" style={{ color: c.muted }}>
          {template.scenario || '专业演示文稿模板'}
        </div>
        <div className="mt-3 grid grid-cols-3 gap-1.5">
          {[0, 1, 2].map((i) => (
            <div
              key={i}
              className="rounded p-1.5"
              style={{
                backgroundColor: c.surface,
                borderTop: `2px solid ${i === 0 ? c.primary : i === 1 ? c.accent : c.primary}`,
              }}
            >
              <div
                className="h-1.5 w-6 rounded-xs opacity-80"
                style={{ backgroundColor: c.primary }}
              />
              <div
                className="mt-1 h-1 w-full rounded-xs opacity-30"
                style={{ backgroundColor: c.text }}
              />
              <div
                className="mt-0.5 h-1 w-2/3 rounded-xs opacity-20"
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
      <div
        className="relative aspect-[16/9] w-full overflow-hidden rounded-lg border border-black/8 bg-[#F4F2EC] p-2.5"
      >
        <div className="mx-auto flex h-full w-[78%] flex-col rounded-sm bg-white p-2.5 shadow-2xs ring-1 ring-black/5">
          <div className="flex items-center justify-between border-b pb-1.5" style={{ borderColor: `${c.primary}30` }}>
            <div className="h-2 w-20 rounded-xs" style={{ backgroundColor: c.primary }} />
            <div className="h-1.5 w-6 rounded-xs" style={{ backgroundColor: c.accent }} />
          </div>
          <div className="mt-2 space-y-1">
            <div className="h-1 w-full rounded-full bg-zinc-200" />
            <div className="h-1 w-5/6 rounded-full bg-zinc-200" />
          </div>
          <div
            className="mt-2 rounded-xs border-l-2 px-1.5 py-1"
            style={{ backgroundColor: c.surface, borderLeftColor: c.accent }}
          >
            <div className="h-1 w-3/4 rounded-xs opacity-55" style={{ backgroundColor: c.primary }} />
          </div>
          <div className="mt-auto grid grid-cols-3 gap-1 pt-1">
            <div className="h-2.5 rounded-xs" style={{ backgroundColor: c.primary }} />
            <div className="h-2.5 rounded-xs" style={{ backgroundColor: c.primary, opacity: 0.75 }} />
            <div className="h-2.5 rounded-xs" style={{ backgroundColor: c.primary, opacity: 0.55 }} />
          </div>
        </div>
      </div>
    );
  }

  // XLSX Mini Sheet Preview
  return (
    <div className="relative aspect-[16/9] w-full overflow-hidden rounded-lg border border-black/8 bg-white p-2.5">
      <div
        className="flex items-center justify-between rounded-t px-2 py-1 text-[9px] font-semibold text-white"
        style={{ backgroundColor: c.primary }}
      >
        <span className="truncate">{template.name}</span>
        <span className="font-mono opacity-85">fx</span>
      </div>
      <div className="mt-1 grid grid-cols-4 gap-px bg-[#E7E5E0] text-[8px]">
        {[0, 1, 2, 3].map((row) =>
          [0, 1, 2, 3].map((col) => (
            <div
              key={`${row}-${col}`}
              className="h-3.5 px-1 py-0.5"
              style={{
                backgroundColor:
                  row === 0 ? c.surface : row % 2 === 1 ? '#FFFFFF' : `${c.surface}80`,
              }}
            >
              <div
                className="h-1.5 rounded-full"
                style={{
                  width: col === 0 ? '75%' : '55%',
                  backgroundColor: col === 3 && row > 0 ? c.accent : '#A1A1AA',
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

export const TemplateModal: React.FC<TemplateModalProps> = ({
  open,
  mode,
  templates,
  selectedTemplateId,
  activeSessionId,
  hasActiveArtifact,
  onClose,
  onSelectTemplate,
  onDeleteTemplate,
  onSaveFromSession,
  onSwitchMode,
}) => {
  const [filter, setFilter] = useState<FilterTab>('all');
  const [search, setSearch] = useState('');
  const [deletingId, setDeletingId] = useState<string | null>(null);

  // Save form state
  const [tplName, setTplName] = useState('');
  const [tplDesc, setTplDesc] = useState('');
  const [tplScenario, setTplScenario] = useState('');
  const [tplTags, setTplTags] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return templates.filter((t) => {
      if (filter === 'custom' && !t.is_custom) return false;
      if (filter !== 'all' && filter !== 'custom' && t.artifact_type !== filter) return false;
      if (!q) return true;
      const hay = `${t.name} ${t.description ?? ''} ${t.scenario ?? ''} ${(t.tags ?? []).join(' ')}`.toLowerCase();
      return hay.includes(q);
    });
  }, [templates, filter, search]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await onDeleteTemplate(id);
    } finally {
      setDeletingId(null);
    }
  };

  const handleSaveSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSessionId || !tplName.trim()) return;
    setSaving(true);
    setSaveError(null);
    try {
      await onSaveFromSession({
        session_id: activeSessionId,
        name: tplName.trim(),
        description: tplDesc.trim() || undefined,
        scenario: tplScenario.trim() || undefined,
        tags: tplTags
          .split(/[,，\s]+/)
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setTplName('');
      setTplDesc('');
      setTplScenario('');
      setTplTags('');
      onSwitchMode('browse');
      setFilter('custom');
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : '保存模板失败');
    } finally {
      setSaving(false);
    }
  };

  const customCount = templates.filter((t) => t.is_custom).length;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="设计模板库"
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
    >
      <button
        type="button"
        aria-label="关闭模板库"
        onClick={onClose}
        className="fixed inset-0 bg-black/45 backdrop-blur-xs"
      />
      <div
        className="relative z-10 flex max-h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-[0_24px_64px_-16px_rgba(15,17,21,0.3),0_0_0_1px_rgba(15,17,21,0.08)] animate-modal-in motion-reduce:animate-none"
      >
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-black/[0.07] bg-white px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold tracking-[-0.015em] text-[#141413]">
              {mode === 'save' ? '保存当前会话为自定义模板' : '设计模板库'}
            </h2>
            <p className="mt-0.5 text-[12px] text-[#66635E]">
              {mode === 'save'
                ? '提取当前工作区的视觉配色与排版规范，下次对话一键复用'
                : '内置与自定义视觉模板，点击即可应用到当前对话'}
            </p>
          </div>

          <div className="flex items-center gap-2">
            {mode === 'browse' && activeSessionId && hasActiveArtifact && (
              <button
                type="button"
                onClick={() => onSwitchMode('save')}
                className="press-tactile inline-flex items-center gap-1.5 rounded-lg bg-[#FAF0EA] px-3 py-1.5 text-xs font-medium text-[#A24D24] hover:bg-[#F5E4D8]"
              >
                <BookmarkPlus className="h-3.5 w-3.5" />
                保存当前样式为模板
              </button>
            )}
            {mode === 'save' && (
              <button
                type="button"
                onClick={() => onSwitchMode('browse')}
                className="rounded-lg border border-black/[0.09] bg-white px-3 py-1.5 text-xs font-medium text-[#44423E] hover:bg-[#F5F4F0]"
              >
                返回模板库
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="关闭模板库"
              className="rounded-md p-1.5 text-[#66635E] transition-colors hover:bg-black/[0.05] hover:text-[#141413]"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Save From Session View */}
        {mode === 'save' ? (
          <form onSubmit={handleSaveSubmit} className="mx-auto w-full max-w-xl space-y-4 p-6">
            <div>
              <label htmlFor="tpl-save-name" className="mb-1.5 block text-xs font-semibold text-[#18181B]">
                模板名称 <span className="text-[#C26B3F]">*</span>
              </label>
              <input
                id="tpl-save-name"
                aria-label="模板名称"
                type="text"
                required
                value={tplName}
                onChange={(e) => setTplName(e.target.value)}
                placeholder="例如：Q4 季度复盘深青风模板"
                className="w-full rounded-xl border border-[#E7E5E0] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#255E57] focus-visible:outline-2 focus-visible:outline-[#255E57]"
              />
            </div>

            <div>
              <label htmlFor="tpl-save-scenario" className="mb-1.5 block text-xs font-semibold text-[#18181B]">适用场景</label>
              <input
                id="tpl-save-scenario"
                aria-label="适用场景"
                type="text"
                value={tplScenario}
                onChange={(e) => setTplScenario(e.target.value)}
                placeholder="例如：高管经营汇报 / 客户方案 / 技术评审"
                className="w-full rounded-xl border border-[#E7E5E0] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#255E57] focus-visible:outline-2 focus-visible:outline-[#255E57]"
              />
            </div>

            <div>
              <label htmlFor="tpl-save-desc" className="mb-1.5 block text-xs font-semibold text-[#18181B]">模板说明</label>
              <textarea
                id="tpl-save-desc"
                aria-label="模板说明"
                rows={3}
                value={tplDesc}
                onChange={(e) => setTplDesc(e.target.value)}
                placeholder="简述该模板的视觉调性、版式特点和推荐用途..."
                className="w-full rounded-xl border border-[#E7E5E0] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#255E57] focus-visible:outline-2 focus-visible:outline-[#255E57]"
              />
            </div>

            <div>
              <label htmlFor="tpl-save-tags" className="mb-1.5 block text-xs font-semibold text-[#18181B]">
                标签（逗号或空格分隔）
              </label>
              <input
                id="tpl-save-tags"
                aria-label="模板标签"
                type="text"
                value={tplTags}
                onChange={(e) => setTplTags(e.target.value)}
                placeholder="商务, 浅色, 数据图表"
                className="w-full rounded-xl border border-[#E7E5E0] bg-white px-3.5 py-2.5 text-sm text-[#18181B] focus:border-[#255E57] focus-visible:outline-2 focus-visible:outline-[#255E57]"
              />
            </div>

            {saveError && (
              <div className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-700">
                {saveError}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => onSwitchMode('browse')}
                className="rounded-xl border border-[#E7E5E0] bg-white px-4 py-2 text-xs font-medium text-[#52525B] hover:bg-[#F4F2EC]"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={saving || !tplName.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#255E57] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1D4B45] disabled:opacity-50"
              >
                {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <BookmarkPlus className="h-3.5 w-3.5" />}
                保存到我的模板库
              </button>
            </div>
          </form>
        ) : (
          <>
            {/* Filter Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-black/[0.07] bg-[#F7F7F8] px-5 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { id: 'all', label: `全部 (${templates.length})` },
                    { id: 'pptx', label: 'PPTX 幻灯片' },
                    { id: 'docx', label: 'DOCX 文档' },
                    { id: 'xlsx', label: 'XLSX 表格' },
                    { id: 'custom', label: `我的自定义模板 (${customCount})` },
                  ] as const
                ).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setFilter(t.id)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                      filter === t.id
                        ? 'bg-[#141413] text-white'
                        : 'text-[#5C5954] hover:bg-black/[0.05] hover:text-[#141413]'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              <div className="relative w-full sm:w-56">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9CA3AF]" />
                <input
                  type="text"
                  aria-label="搜索模板名称或场景"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="搜索模板名称或场景..."
                  className="w-full rounded-lg border border-[#E7E5E0] bg-white py-1.5 pl-8 pr-3 text-xs text-[#18181B] focus:border-[#255E57] focus-visible:outline-2 focus-visible:outline-[#255E57]"
                />
              </div>
            </div>

            {/* Template Grid */}
            <div className="flex-1 overflow-y-auto p-5">
              {filtered.length === 0 ? (
                <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-[#DFDDD6] bg-white py-16 text-center">
                  <Palette className="mb-2 h-8 w-8 text-[#D4D4D8]" />
                  <p className="text-sm font-medium text-[#3F3F46]">暂无匹配的模板</p>
                  <p className="mt-1 text-xs text-[#6B7280]">
                    {filter === 'custom'
                      ? '在对话中生成满意的文档后，点击「存为模板」即可沉淀到这里。'
                      : '请尝试切换分类或清空搜索关键词。'}
                  </p>
                </div>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {filtered.map((tpl) => {
                    const colors = extractTemplateColors(tpl);
                    const isSelected = selectedTemplateId === tpl.id;
                    const swatches = [colors.bg, colors.primary, colors.accent, colors.surface].filter(
                      Boolean,
                    );

                    return (
                      <div
                        key={tpl.id}
                        className={`group flex flex-col overflow-hidden rounded-2xl border bg-white p-3.5 transition-[border-color,box-shadow] hover:shadow-md ${
                          isSelected
                            ? 'border-[#255E57] ring-2 ring-[#255E57]/20'
                            : 'border-[#E7E5E0] hover:border-[#255E57]/40'
                        }`}
                      >
                        <TemplateMiniPreview template={tpl} />

                        <div className="mt-3 flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5">
                              <h3 className="truncate text-sm font-semibold text-[#18181B]">
                                {tpl.name}
                              </h3>
                              {tpl.is_custom && (
                                <span className="shrink-0 rounded bg-[#FBF1EB] px-1.5 py-0.5 text-[9.5px] font-medium text-[#B25429]">
                                  自定义
                                </span>
                              )}
                            </div>
                            <p className="mt-0.5 line-clamp-2 text-[11.5px] leading-relaxed text-[#6B7280]">
                              {tpl.description || tpl.scenario || '高质量结构化办公模板'}
                            </p>
                          </div>
                          <ArtifactBadge type={tpl.artifact_type} size="xs" />
                        </div>

                        {/* Palette Swatches & Highlights */}
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-1">
                            {swatches.map((hex, i) => (
                              <span
                                key={`${hex}-${i}`}
                                title={hex}
                                className="h-3.5 w-4 rounded-xs border border-black/15"
                                style={{ backgroundColor: hex }}
                              />
                            ))}
                          </div>
                          {tpl.layout_highlights && tpl.layout_highlights.length > 0 && (
                            <span className="truncate text-[10.5px] text-[#6B7280]">
                              {tpl.layout_highlights.slice(0, 2).join(' · ')}
                            </span>
                          )}
                        </div>

                        {/* Tags */}
                        {tpl.tags && tpl.tags.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1">
                            {tpl.tags.slice(0, 3).map((tag) => (
                              <span
                                key={tag}
                                className="rounded bg-[#FAF9F6] px-1.5 py-0.5 text-[10px] text-[#52525B] ring-1 ring-[#E7E5E0]"
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}

                        {/* Actions */}
                        <div className="mt-auto flex items-center gap-2 pt-3">
                          <button
                            type="button"
                            onClick={() => {
                              onSelectTemplate(tpl);
                              onClose();
                            }}
                            className={`press-tactile flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                              isSelected
                                ? 'bg-[#ECF4F2] text-[#1F5C52]'
                                : 'bg-[#141413] text-white hover:bg-[#2B2A28]'
                            }`}
                          >
                            {isSelected ? (
                              <>
                                <Check className="h-3.5 w-3.5" />
                                当前已选中
                              </>
                            ) : (
                              '使用此模板'
                            )}
                          </button>

                          {tpl.is_custom && (
                            <button
                              type="button"
                              disabled={deletingId === tpl.id}
                              onClick={() => handleDelete(tpl.id)}
                              title="删除自定义模板"
                              className="rounded-xl border border-[#E7E5E0] p-1.5 text-[#6B7280] transition hover:border-red-200 hover:bg-red-50 hover:text-red-600 disabled:opacity-40"
                            >
                              {deletingId === tpl.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Trash2 className="h-3.5 w-3.5" />
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
