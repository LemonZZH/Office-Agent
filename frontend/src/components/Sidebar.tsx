import React from 'react';
import {
  Brain,
  Cpu,
  LayoutGrid,
  MessageSquarePlus,
  PanelLeftClose,
  Settings,
  Trash2,
} from 'lucide-react';
import type { ProviderConfig, SessionSummary } from '../types/studio';
import { ArtifactBadge, formatRelativeTime } from './ArtifactBadge';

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
  const isDemo = !provider || provider.mode === 'demo' || !provider.has_api_key;
  const modelLabel = isDemo
    ? '本地演示模式 · Demo'
    : `${provider.model || 'deepseek-chat'}`;

  return (
    <aside className="flex h-full w-[268px] shrink-0 flex-col border-r border-[#E7E5E0] bg-[#F5F3EE]">
      {/* Brand Header */}
      <div className="border-b border-[#E7E5E0] px-4 pb-3.5 pt-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#255E57] text-white shadow-xs">
              <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="4" width="18" height="12" rx="2" />
                <path d="M8 20h8M12 16v4" />
                <path d="M7 9h4M7 12h7" strokeLinecap="round" />
                <circle cx="16.5" cy="9.5" r="1.5" fill="currentColor" stroke="none" />
              </svg>
            </div>
            <div>
              <div className="text-[14px] font-bold tracking-tight text-[#18181B]">
                Office-Agent Studio
              </div>
              <div className="text-[10.5px] font-medium text-[#6B7280]">
                PPT · Word · Excel 创作室
              </div>
            </div>
          </div>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              className="rounded-lg p-1.5 text-[#6B7280] hover:bg-[#EAE7DF] lg:hidden"
              aria-label="收起侧栏"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Live Model / Mode Pill */}
        <button
          type="button"
          onClick={onOpenSettings}
          title="点击切换模型或配置 DeepSeek API Key"
          className="mt-3 flex w-full items-center justify-between gap-2 rounded-lg border border-[#E7E5E0] bg-white px-2.5 py-1.5 text-left text-[11.5px] transition-colors hover:border-[#255E57]/40 hover:bg-[#FAF9F6]"
        >
          <span className="flex min-w-0 items-center gap-1.5">
            <span
              className={`h-2 w-2 shrink-0 rounded-full ${
                isDemo ? 'bg-[#C26B3F]' : 'bg-[#255E57]'
              }`}
            />
            <span className="truncate font-mono text-[11px] font-medium text-[#27272A]">
              {modelLabel}
            </span>
          </span>
          <Cpu className="h-3.5 w-3.5 shrink-0 text-[#6B7280]" />
        </button>

        {/* New Chat Button */}
        <button
          type="button"
          onClick={onNewSession}
          className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#255E57] px-3 py-2 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#1D4B45]"
        >
          <MessageSquarePlus className="h-3.5 w-3.5" />
          新建对话
        </button>
      </div>

      {/* Session List */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3">
        <div className="mb-1.5 flex items-center justify-between px-2 text-[10.5px] font-semibold uppercase tracking-wider text-[#6B7280]">
          <span>历史会话</span>
          <span className="font-mono">{sessions.length}</span>
        </div>

        {sessions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#DFDDD6] bg-white/50 px-3 py-6 text-center text-xs text-[#6B7280]">
            还没有对话记录
            <br />
            <span className="text-[11px]">点击上方「新建对话」开始创作</span>
          </div>
        ) : (
          <div className="space-y-1">
            {sessions.map((session) => {
              const active = session.id === activeSessionId;
              const badgeType =
                session.last_artifact?.artifact_type ||
                (session.artifact_type && session.artifact_type !== 'auto'
                  ? session.artifact_type
                  : null);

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
                  className={`group relative flex cursor-pointer items-start justify-between gap-2 rounded-xl border px-2.5 py-2 transition-all ${
                    active
                      ? 'border-[#255E57]/35 bg-white shadow-[0_1px_3px_rgba(37,94,87,0.08)]'
                      : 'border-transparent hover:border-[#E7E5E0] hover:bg-white/70'
                  }`}
                >
                  {active && (
                    <span className="absolute left-0 top-2.5 bottom-2.5 w-0.5 rounded-r bg-[#255E57]" />
                  )}
                  <div className="min-w-0 flex-1 pl-0.5">
                    <div
                      className={`truncate text-[12.5px] leading-snug ${
                        active ? 'font-semibold text-[#18181B]' : 'font-medium text-[#27272A]'
                      }`}
                    >
                      {session.title || '新建对话'}
                    </div>
                    <div className="mt-1 flex items-center gap-1.5">
                      {badgeType && <ArtifactBadge type={badgeType} size="xs" />}
                      <span className="text-[10.5px] text-[#6B7280]">
                        {formatRelativeTime(session.updated_at || session.created_at)}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    title="删除对话"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteSession(session.id);
                    }}
                    className="mt-0.5 rounded-md p-1 text-[#9CA3AF] opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Bottom Studio Navigation */}
      <div className="space-y-1 border-t border-[#E7E5E0] bg-[#F5F3EE] p-2.5">
        <button
          type="button"
          onClick={() => {
            onOpenTemplates();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium text-[#27272A] transition-colors hover:bg-white hover:text-[#18181B]"
        >
          <span className="inline-flex items-center gap-2">
            <LayoutGrid className="h-4 w-4 text-[#255E57]" />
            模板库
          </span>
          <span className="rounded-full bg-[#E7E5E0]/80 px-1.5 py-0.5 font-mono text-[10px] text-[#52525B]">
            {templateCount}
          </span>
        </button>

        <button
          type="button"
          onClick={() => {
            onOpenMemory();
            onCloseMobile?.();
          }}
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium text-[#27272A] transition-colors hover:bg-white hover:text-[#18181B]"
        >
          <span className="inline-flex items-center gap-2">
            <Brain className="h-4 w-4 text-[#C26B3F]" />
            记忆与上下文
          </span>
          {memoryCount > 0 && (
            <span className="rounded-full bg-[#FBF1EB] px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#B25429]">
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
          className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium text-[#27272A] transition-colors hover:bg-white hover:text-[#18181B]"
        >
          <span className="inline-flex items-center gap-2">
            <Settings className="h-4 w-4 text-[#6B7280]" />
            模型设置
          </span>
          <span className="text-[10.5px] text-[#6B7280]">
            {isDemo ? 'Demo' : '已连接'}
          </span>
        </button>
      </div>
    </aside>
  );
};
