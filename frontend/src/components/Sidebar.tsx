import React from 'react';
import {
  Brain,
  Cpu,
  LayoutGrid,
  Plus,
  Settings,
  Trash2,
  X,
} from 'lucide-react';
import type { ProviderConfig, SessionSummary } from '../types/studio';
import { ArtifactIcon, formatRelativeTime, getArtifactMeta } from './ArtifactBadge';

interface SidebarProps {
  sessions: SessionSummary[];
  activeSessionId: string | null;
  provider: ProviderConfig | null;
  templateCount: number;
  memoryCount: number;
  onNewSession: () => void;
  onSelectSession: (id: string) => void;
  onDeleteSession: (id: string) => void;
  onOpenTemplates: () => void;
  onOpenMemory: () => void;
  onOpenSettings: () => void;
  onCloseMobile?: () => void;
}

/**
 * Collapsible Studio Projects / Documents Drawer (macOS / Figma file browser style).
 * Replaces the permanent ChatGPT-style history sidebar so the Document Stage leads the viewport.
 */
export const Sidebar: React.FC<SidebarProps> = ({
  sessions,
  activeSessionId,
  provider,
  templateCount,
  memoryCount,
  onNewSession,
  onSelectSession,
  onDeleteSession,
  onOpenTemplates,
  onOpenMemory,
  onOpenSettings,
  onCloseMobile,
}) => {
  const isDemo = !provider || provider.mode === 'demo';
  const modelLabel = isDemo
    ? 'Demo 演示模式'
    : `${provider.model || 'deepseek-chat'}`;

  return (
    <aside className="flex h-full w-[280px] shrink-0 flex-col border-r border-black/[0.08] bg-[#F7F7F8]">
      {/* Drawer Header */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-black/[0.07] px-3.5">
        <span className="text-[13px] font-semibold tracking-[-0.01em] text-[#0F1115]">
          所有文档项目
        </span>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={onNewSession}
            title="新建文档项目"
            aria-label="新建对话"
            className="press-tactile inline-flex h-7 items-center gap-1 rounded-md bg-[#0F1115] px-2.5 text-[11.5px] font-medium text-white hover:bg-[#23262E]"
          >
            <Plus className="h-3.5 w-3.5 shrink-0" />
            <span>新建</span>
          </button>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-md p-1.5 text-[#525866] hover:bg-black/[0.06] hover:text-[#0F1115]"
              aria-label="收起侧栏"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Model Connection Row */}
      <div className="border-b border-black/[0.06] px-2.5 py-2">
        <button
          type="button"
          onClick={() => {
            onOpenSettings();
            onCloseMobile?.();
          }}
          title="点击切换模型或配置接口"
          className="flex w-full items-center justify-between gap-2 rounded-md px-2 py-1 text-left text-[11px] text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
        >
          <span className="flex min-w-0 items-center gap-1.5">
            <Cpu className={`h-3.5 w-3.5 shrink-0 ${isDemo ? 'text-[#C2410C]' : 'text-[#047857]'}`} />
            <span className="truncate font-mono">{modelLabel}</span>
          </span>
          <span className="shrink-0 text-[10.5px] text-[#868C98]">
            {isDemo ? 'Demo' : '已连接'}
          </span>
        </button>
      </div>

      {/* Document Projects List */}
      <div className="flex-1 overflow-y-auto px-2 py-2.5">
        <div className="mb-1.5 flex items-center justify-between px-2 text-[11px] font-medium text-[#868C98]">
          <span>最近文档</span>
          <span className="font-mono tabular-nums">{sessions.length}</span>
        </div>

        {sessions.length === 0 ? (
          <div className="px-2.5 py-8 text-[12px] leading-relaxed text-[#868C98]">
            暂无历史项目，点击右上角「新建」开始制作 PPT、Word 或 Excel。
          </div>
        ) : (
          <div className="space-y-0.5">
            {sessions.map((session) => {
              const active = session.id === activeSessionId;
              const badgeType =
                session.last_artifact?.artifact_type ||
                (session.artifact_type && session.artifact_type !== 'auto'
                  ? session.artifact_type
                  : null);
              const meta = badgeType ? getArtifactMeta(badgeType) : null;

              return (
                <div
                  key={session.id}
                  onClick={() => {
                    onSelectSession(session.id);
                    onCloseMobile?.();
                  }}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onSelectSession(session.id);
                      onCloseMobile?.();
                    }
                  }}
                  className={`group flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-2 transition-colors ${
                    active
                      ? 'bg-black/[0.07] text-[#0F1115]'
                      : 'text-[#373C47] hover:bg-black/[0.04] hover:text-[#0F1115]'
                  }`}
                >
                  <div className="flex min-w-0 flex-1 items-start gap-2.5">
                    <span className={`mt-0.5 shrink-0 ${meta ? meta.text : 'text-[#868C98]'}`}>
                      <ArtifactIcon type={badgeType} className="h-3.5 w-3.5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div
                        title={session.title || '未命名文档'}
                        className={`truncate text-[13px] leading-snug ${
                          active ? 'font-semibold text-[#0F1115]' : 'font-normal'
                        }`}
                      >
                        {session.title || '未命名文档'}
                      </div>
                      <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-[#868C98]">
                        {meta && <span className="font-mono text-[10px]">{meta.short}</span>}
                        {meta && <span aria-hidden="true">·</span>}
                        <span className="truncate tabular-nums">
                          {formatRelativeTime(session.updated_at || session.created_at)}
                        </span>
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    title="删除项目"
                    aria-label={`删除项目 ${session.title || '未命名文档'}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteSession(session.id);
                    }}
                    className="shrink-0 rounded-md p-1 text-[#868C98] opacity-60 transition-opacity hover:bg-red-500/10 hover:text-red-600 focus-visible:opacity-100 lg:opacity-0 lg:group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Bottom Workspace Utilities */}
      <div className="space-y-0.5 border-t border-black/[0.07] p-2">
        <button
          type="button"
          onClick={() => {
            onOpenTemplates();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-[#373C47] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
        >
          <span className="inline-flex items-center gap-2">
            <LayoutGrid className="h-3.5 w-3.5 shrink-0 text-[#525866]" />
            模板库
          </span>
          <span className="font-mono text-[11px] tabular-nums text-[#868C98]">
            {templateCount}
          </span>
        </button>

        <button
          type="button"
          onClick={() => {
            onOpenMemory();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-[#373C47] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
        >
          <span className="inline-flex items-center gap-2">
            <Brain className="h-3.5 w-3.5 shrink-0 text-[#525866]" />
            记忆与上下文
          </span>
          {memoryCount > 0 && (
            <span className="font-mono text-[11px] tabular-nums text-[#868C98]">
              {memoryCount}
            </span>
          )}
        </button>

        <button
          type="button"
          onClick={() => {
            onOpenSettings();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium text-[#373C47] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115]"
        >
          <span className="inline-flex items-center gap-2">
            <Settings className="h-3.5 w-3.5 shrink-0 text-[#525866]" />
            模型设置
          </span>
          <span className="text-[11px] text-[#868C98]">
            {isDemo ? 'Demo' : '已连接'}
          </span>
        </button>
      </div>
    </aside>
  );
};
