import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Brain,
  Cpu,
  Download,
  FolderOpen,
  LayoutGrid,
  PanelRight,
  Plus,
} from 'lucide-react';
import {
  addMemoryPreference,
  compactSession,
  createSession,
  deleteSession,
  deleteTemplate,
  getActiveRun,
  getHealth,
  getMemoryOverview,
  getModelSettings,
  getSession,
  getSessionVersions,
  getSessionWorkspace,
  listSessions,
  cancelRun,
  createTemplateFromFile,
  listTemplates,
  normalizeApprovalRequired,
  normalizeArtifact,
  normalizeContextCompacted,
  normalizeContextStats,
  normalizeOutlinePreview,
  normalizeVisualReview,
  resumeRun,
  retractMemoryEvent,
  rollbackVersion,
  saveTemplateFromSession,
  streamChat,
  subscribeRunEvents,
  testModelConnection,
  updateModelSettings,
  uploadSessionFile,
} from './lib/api';
import type {
  ArtifactPayload,
  ArtifactType,
  ArtifactVersionSummary,
  ChatMessage,
  ContextStats,
  DoctorStatus,
  MemoryOverview,
  MemorySuggestion,
  ModelSettingsPayload,
  OutlinePreview,
  PinnedTarget,
  PlanStep,
  ProviderConfig,
  SSEEvent,
  SessionSummary,
  StudioTemplate,
  ToolCallTrace,
  UploadedFile,
  WorkspaceOverview,
} from './types/studio';
import { ChatPanel } from './components/ChatPanel';
import { MemoryDrawer, type MemoryDrawerTab } from './components/MemoryDrawer';
import { SettingsModal } from './components/SettingsModal';
import { Sidebar } from './components/Sidebar';
import { TemplateModal } from './components/TemplateModal';
import { WorkbenchPane, type WorkbenchTab } from './components/WorkbenchPane';

interface ToastMessage {
  id: string;
  text: string;
  tone: 'success' | 'error' | 'info';
}

export const App: React.FC = () => {
  // System & catalog state
  const [provider, setProvider] = useState<ProviderConfig | null>(null);
  const [doctor, setDoctor] = useState<DoctorStatus | null>(null);
  const [templates, setTemplates] = useState<StudioTemplate[]>([]);
  const [memory, setMemory] = useState<MemoryOverview | null>(null);
  const [loadingMemory, setLoadingMemory] = useState(false);

  // Session state
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [sessionTitle, setSessionTitle] = useState<string>('新建对话');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [uploadingFiles, setUploadingFiles] = useState<string[]>([]);
  const [contextStats, setContextStats] = useState<ContextStats | undefined>(undefined);
  const [compactedSummary, setCompactedSummary] = useState<string | null>(null);

  // Composer options
  const [artifactType, setArtifactType] = useState<ArtifactType>('auto');
  const [selectedTemplateId, setSelectedTemplateId] = useState<string | null>(null);
  const [useReasoner, setUseReasoner] = useState<boolean>(false);
  const [enableVisualCritic, setEnableVisualCritic] = useState<boolean>(false);
  const [requireOutlineApproval, setRequireOutlineApproval] = useState<boolean>(false);
  const visionDefaultInitializedRef = useRef<boolean>(false);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const abortRef = useRef<AbortController | null>(null);
  const activeRunIdRef = useRef<string | null>(null);
  const [pinnedTarget, setPinnedTarget] = useState<PinnedTarget | null>(null);
  const sessionLoadTokenRef = useRef<number>(0);

  // Right Workbench Inspector
  const [workbenchOpen, setWorkbenchOpen] = useState<boolean>(false);
  const [workbenchTab, setWorkbenchTab] = useState<WorkbenchTab>('preview');
  const [activeArtifact, setActiveArtifact] = useState<ArtifactPayload | null>(null);
  const [workspace, setWorkspace] = useState<WorkspaceOverview | null>(null);
  const [loadingWorkspace, setLoadingWorkspace] = useState<boolean>(false);
  const [versions, setVersions] = useState<ArtifactVersionSummary[]>([]);
  const [loadingVersions, setLoadingVersions] = useState<boolean>(false);

  // Modals & Drawers
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [templateModalOpen, setTemplateModalOpen] = useState(false);
  const [templateModalMode, setTemplateModalMode] = useState<'browse' | 'save'>('browse');
  const [memoryDrawerOpen, setMemoryDrawerOpen] = useState(false);
  const [memoryDrawerTab, setMemoryDrawerTab] = useState<MemoryDrawerTab>('preferences');
  const [settingsModalOpen, setSettingsModalOpen] = useState(false);
  const [toast, setToast] = useState<ToastMessage | null>(null);

  const showToast = useCallback((text: string, tone: ToastMessage['tone'] = 'info') => {
    const id = crypto.randomUUID();
    setToast({ id, text, tone });
    setTimeout(() => {
      setToast((curr) => (curr?.id === id ? null : curr));
    }, 3400);
  }, []);

  const refreshHealth = useCallback(async () => {
    try {
      const [h, settings] = await Promise.all([
        getHealth(),
        getModelSettings().catch(() => null),
      ]);
      const mergedProvider: ProviderConfig = settings
        ? { ...h.provider, ...settings }
        : h.provider;
      setProvider(mergedProvider);
      setDoctor(h.doctor);
      if (!visionDefaultInitializedRef.current) {
        visionDefaultInitializedRef.current = true;
        if (typeof mergedProvider.vision_enabled === 'boolean') {
          setEnableVisualCritic(mergedProvider.vision_enabled);
        }
      }
    } catch {
      // Backend might still be starting up in dev mode
    }
  }, []);

  const refreshTemplates = useCallback(async () => {
    try {
      const list = await listTemplates();
      setTemplates(list);
    } catch {
      // ignore
    }
  }, []);

  const refreshMemory = useCallback(async () => {
    setLoadingMemory(true);
    try {
      const overview = await getMemoryOverview();
      setMemory(overview);
    } catch {
      // ignore
    } finally {
      setLoadingMemory(false);
    }
  }, []);

  const refreshSessions = useCallback(async () => {
    try {
      const list = await listSessions();
      setSessions(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const refreshWorkspace = useCallback(async (sessionId: string) => {
    setLoadingWorkspace(true);
    try {
      const ws = await getSessionWorkspace(sessionId);
      setWorkspace(ws);
      if (ws.artifact) {
        setActiveArtifact(ws.artifact);
      }
    } catch {
      // Workspace may not exist yet before first artifact generation
    } finally {
      setLoadingWorkspace(false);
    }
  }, []);

  const refreshVersions = useCallback(async (sessionId: string) => {
    setLoadingVersions(true);
    try {
      const list = await getSessionVersions(sessionId);
      setVersions(list);
    } catch {
      // Versions endpoint may return empty or 404 before first artifact
      setVersions([]);
    } finally {
      setLoadingVersions(false);
    }
  }, []);

  const createStreamEventHandler = useCallback(
    (
      sid: string,
      assistantMsgId: string,
      fallbackArtifactType: string,
      onRunState?: { onApprovalRequired?: () => void },
    ) => {
      const patchAssistant = (updater: (msg: ChatMessage) => ChatMessage) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId ? updater(m) : m)),
        );
      };

      return (ev: SSEEvent) => {
        const d = ev.data;
        switch (ev.type) {
          case 'run_start': {
            if (typeof d.run_id === 'string') activeRunIdRef.current = d.run_id;
            patchAssistant((m) => ({
              ...m,
              run_id: typeof d.run_id === 'string' ? d.run_id : m.run_id,
              model: typeof d.model === 'string' ? d.model : m.model,
              provider: typeof d.provider === 'string' ? d.provider : m.provider,
              memory_applied: Array.isArray(d.memory_applied)
                ? d.memory_applied.map(String)
                : m.memory_applied,
            }));
            break;
          }
          case 'context_compacted': {
            const compacted = normalizeContextCompacted(d);
            if (compacted) {
              patchAssistant((m) => ({
                ...m,
                context_compacted: compacted,
              }));
              setContextStats((prev) => ({
                ...(prev ?? {
                  message_count: 1,
                  estimated_tokens: compacted.tokens_after,
                }),
                estimated_tokens: compacted.tokens_after || prev?.estimated_tokens || 0,
                watermark_zone: compacted.zone,
                has_summary: true,
                anchor: compacted.anchor ?? prev?.anchor ?? null,
              }));
              if (compacted.trigger === 'auto') {
                showToast(
                  `已自动压缩上下文：归档 ${compacted.compacted_count} 条旧消息，释放 ${compacted.tokens_saved.toLocaleString()} tokens`,
                  'info',
                );
              }
            }
            break;
          }
          case 'thinking': {
            const delta = String(d.delta ?? '');
            if (delta) {
              patchAssistant((m) => ({
                ...m,
                thinking: (m.thinking ?? '') + delta,
              }));
            }
            break;
          }
          case 'plan': {
            if (Array.isArray(d.steps)) {
              patchAssistant((m) => ({
                ...m,
                plan: d.steps as PlanStep[],
              }));
            }
            break;
          }
          case 'tool_start': {
            const id = String(d.tool_call_id ?? `tool-${Date.now()}`);
            const entry: ToolCallTrace = {
              tool_call_id: id,
              name: String(d.name ?? 'tool'),
              label: typeof d.label === 'string' ? d.label : undefined,
              arguments: (d.arguments as Record<string, unknown>) ?? {},
              status: 'running',
            };
            patchAssistant((m) => {
              const existing = m.tools ?? [];
              const idx = existing.findIndex((t) => t.tool_call_id === id);
              if (idx >= 0) {
                const next = [...existing];
                next[idx] = { ...next[idx], ...entry };
                return { ...m, tools: next };
              }
              return { ...m, tools: [...existing, entry] };
            });
            break;
          }
          case 'tool_result': {
            const id = String(d.tool_call_id ?? '');
            patchAssistant((m) => {
              const existing = m.tools ?? [];
              const idx = existing.findIndex((t) => t.tool_call_id === id);
              const updated: ToolCallTrace = {
                ...(idx >= 0
                  ? existing[idx]
                  : { tool_call_id: id || `tool-${existing.length}`, name: String(d.name ?? 'tool') }),
                status: d.ok === false ? 'error' : 'done',
                ok: d.ok !== false,
                summary: typeof d.summary === 'string' ? d.summary : undefined,
                duration_ms: typeof d.duration_ms === 'number' ? d.duration_ms : undefined,
                output: d.output,
              };
              if (idx >= 0) {
                const next = [...existing];
                next[idx] = updated;
                return { ...m, tools: next };
              }
              return { ...m, tools: [...existing, updated] };
            });
            break;
          }
          case 'outline_preview': {
            const parsedOutline = normalizeOutlinePreview(d) ?? {
              title: String(d.title ?? '内容大纲'),
              artifact_type: String(d.artifact_type ?? fallbackArtifactType),
              template_name: typeof d.template_name === 'string' ? d.template_name : undefined,
              items: Array.isArray(d.items) ? (d.items as OutlinePreview['items']) : [],
            };
            patchAssistant((m) => ({ ...m, outline: parsedOutline }));
            break;
          }
          case 'approval_required': {
            const approval = normalizeApprovalRequired(d);
            if (approval) {
              patchAssistant((m) => ({
                ...m,
                streaming: false,
                run_id: approval.run_id || m.run_id,
                outline: approval.outline ?? m.outline,
                approval_required: approval,
                approval_status: 'pending',
              }));
              onRunState?.onApprovalRequired?.();
              showToast('大纲已暂停等待审核，确认修改后可一键继续生成', 'info');
            }
            break;
          }
          case 'artifact_progress': {
            patchAssistant((m) => ({
              ...m,
              progress: {
                stage: String(d.stage ?? 'building'),
                label: String(d.label ?? '处理中...'),
                percent: Number(d.percent ?? 50),
              },
            }));
            break;
          }
          case 'artifact_ready': {
            const ready = normalizeArtifact(d);
            if (ready) {
              patchAssistant((m) => ({
                ...m,
                artifact: ready,
                approval_status: m.approval_required ? 'approved' : m.approval_status,
                progress: { stage: 'rendering', label: '构建与渲染完成', percent: 100 },
              }));
              setActiveArtifact(ready);
              void refreshWorkspace(sid);
              void refreshVersions(sid);
            }
            break;
          }
          case 'visual_review': {
            const review = normalizeVisualReview(d);
            if (review) {
              patchAssistant((m) => ({
                ...m,
                visual_review: review,
              }));
            }
            break;
          }
          case 'memory_suggestion': {
            const sug: MemorySuggestion = {
              id: String(d.id ?? crypto.randomUUID()),
              key: String(d.key ?? 'style'),
              value: String(d.value ?? ''),
              label: String(d.label ?? `${d.key}: ${d.value}`),
              reason: typeof d.reason === 'string' ? d.reason : undefined,
              polarity: String(d.polarity ?? 'prefer'),
              artifact_type: typeof d.artifact_type === 'string' ? d.artifact_type : undefined,
              scenario: typeof d.scenario === 'string' ? d.scenario : undefined,
              status: 'pending',
            };
            patchAssistant((m) => {
              const cur = m.memory_suggestions ?? [];
              if (cur.some((x) => x.id === sug.id)) return m;
              return { ...m, memory_suggestions: [...cur, sug] };
            });
            break;
          }
          case 'token': {
            const delta = String(d.delta ?? '');
            if (delta) {
              patchAssistant((m) => ({
                ...m,
                content: m.content + delta,
              }));
            }
            break;
          }
          case 'run_complete': {
            if (typeof d.session_title === 'string' && d.session_title.trim()) {
              setSessionTitle(d.session_title);
            }
            if (d.context_stats && typeof d.context_stats === 'object') {
              const normalizedStats = normalizeContextStats(d.context_stats);
              if (normalizedStats) {
                setContextStats(normalizedStats);
                if (normalizedStats.compacted_summary) {
                  setCompactedSummary(normalizedStats.compacted_summary);
                }
              }
            }
            patchAssistant((m) => ({
              ...m,
              streaming: false,
              approval_status:
                m.approval_status === 'submitting' ? 'approved' : m.approval_status,
              duration_ms: typeof d.duration_ms === 'number' ? d.duration_ms : m.duration_ms,
            }));
            break;
          }
          case 'run_cancelled': {
            activeRunIdRef.current = null;
            patchAssistant((m) => ({
              ...m,
              streaming: false,
              content: m.content || '已中止本次生成。',
              duration_ms: m.duration_ms,
            }));
            break;
          }
          case 'error': {
            const msg = String(d.message ?? '文档生成中断，请检查模型设置或网络连接后重试');
            const detail = typeof d.detail === 'string' ? `\n${d.detail}` : '';
            patchAssistant((m) => ({
              ...m,
              streaming: false,
              error: `${msg}${detail}`,
            }));
            break;
          }
        }
      };
    },
    [refreshVersions, refreshWorkspace, showToast],
  );

  const loadSessionDetail = useCallback(
    async (sessionId: string) => {
      // Cancel any in-flight stream from previous session
      if (abortRef.current) {
        abortRef.current.abort();
        abortRef.current = null;
        setIsStreaming(false);
      }

      const loadToken = ++sessionLoadTokenRef.current;

      try {
        const detail = await getSession(sessionId);
        if (sessionLoadTokenRef.current !== loadToken) return;

        setActiveSessionId(detail.id);
        setSessionTitle(detail.title || '未命名对话');
        setMessages(detail.messages);
        setFiles(detail.files);
        setContextStats(detail.context_stats);
        setCompactedSummary(detail.compacted_summary ?? null);
        if (detail.artifact_type && ['auto', 'pptx', 'docx', 'xlsx'].includes(detail.artifact_type)) {
          setArtifactType(detail.artifact_type as ArtifactType);
        } else {
          setArtifactType('auto');
        }
        setSelectedTemplateId(detail.template_id ?? null);

        // Find latest artifact from messages or detail
        const lastMsgArtifact =
          [...detail.messages].reverse().find((m) => m.artifact)?.artifact ??
          detail.last_artifact ??
          null;
        setActiveArtifact(lastMsgArtifact);
        setWorkspace(null);
        setVersions([]);
        if (lastMsgArtifact || detail.workspace_name) {
          void refreshWorkspace(detail.id);
          void refreshVersions(detail.id);
        }

        // Silently check for an active or paused HITL run to reconnect/resume
        const activeRunResp = await getActiveRun(detail.id).catch(() => ({ active_run: null }));
        if (sessionLoadTokenRef.current !== loadToken) return;

        const activeRun = activeRunResp.active_run;
        if (!activeRun || !activeRun.run_id) return;

        if (activeRun.status === 'awaiting_approval' && activeRun.checkpoint) {
          const checkpoint = activeRun.checkpoint;
          setMessages((prev) => {
            const last = prev[prev.length - 1];
            if (last && last.role === 'assistant') {
              return prev.map((m, idx) =>
                idx === prev.length - 1
                  ? {
                      ...m,
                      run_id: activeRun.run_id,
                      streaming: false,
                      outline: checkpoint.outline ?? m.outline,
                      approval_required: checkpoint,
                      approval_status: 'pending',
                    }
                  : m,
              );
            }
            const pendingMsg: ChatMessage = {
              id: `hitl-${activeRun.run_id}`,
              role: 'assistant',
              content: '',
              created_at: new Date().toISOString(),
              run_id: activeRun.run_id,
              streaming: false,
              outline: checkpoint.outline,
              approval_required: checkpoint,
              approval_status: 'pending',
            };
            return [...prev, pendingMsg];
          });
        } else if (activeRun.status === 'running') {
          const liveMsgId = `reconnect-${activeRun.run_id}`;
          setMessages((prev) => {
            const last = prev[prev.length - 1];
            const shell: ChatMessage = {
              id: liveMsgId,
              role: 'assistant',
              content: '',
              created_at: last?.role === 'assistant' ? last.created_at : new Date().toISOString(),
              run_id: activeRun.run_id,
              streaming: true,
              plan: [],
              tools: [],
              memory_suggestions: [],
            };
            // Replace trailing incomplete assistant placeholder if present, else append
            if (last && last.role === 'assistant' && !last.duration_ms && !last.artifact) {
              return [...prev.slice(0, -1), shell];
            }
            return [...prev, shell];
          });

          setIsStreaming(true);
          const controller = new AbortController();
          abortRef.current = controller;

          const handleEvent = createStreamEventHandler(
            detail.id,
            liveMsgId,
            detail.artifact_type || 'auto',
          );

          try {
            await subscribeRunEvents(activeRun.run_id, 0, handleEvent, controller.signal);
          } catch (err) {
            if ((err as Error)?.name !== 'AbortError') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === liveMsgId
                    ? {
                        ...m,
                        streaming: false,
                        error: err instanceof Error ? err.message : '断线重连流中断',
                      }
                    : m,
                ),
              );
            }
          } finally {
            if (sessionLoadTokenRef.current === loadToken) {
              setMessages((prev) =>
                prev.map((m) => (m.id === liveMsgId ? { ...m, streaming: false } : m)),
              );
              setIsStreaming(false);
              if (abortRef.current === controller) {
                abortRef.current = null;
              }
              void refreshSessions();
              void refreshMemory();
              void refreshWorkspace(detail.id);
              void refreshVersions(detail.id);
            }
          }
        }
      } catch (err) {
        if (sessionLoadTokenRef.current === loadToken) {
          showToast(err instanceof Error ? err.message : '加载会话失败', 'error');
        }
      }
    },
    [
      createStreamEventHandler,
      refreshMemory,
      refreshSessions,
      refreshVersions,
      refreshWorkspace,
      showToast,
    ],
  );

  // Initial boot
  useEffect(() => {
    void refreshHealth();
    void refreshTemplates();
    void refreshMemory();
    void refreshSessions().then((list) => {
      if (list.length > 0) {
        void loadSessionDetail(list[0].id);
      }
    });
  }, [refreshHealth, refreshTemplates, refreshMemory, refreshSessions, loadSessionDetail]);

  const handleNewSession = useCallback(async () => {
    if (isStreaming) {
      abortRef.current?.abort();
      setIsStreaming(false);
    }
    try {
      const created = await createSession({
        title: '新建对话',
        artifact_type: 'auto',
      });
      setActiveSessionId(created.id);
      setSessionTitle(created.title || '新建对话');
      setMessages([]);
      setFiles([]);
      setContextStats(created.context_stats);
      setCompactedSummary(null);
      setArtifactType('auto');
      setSelectedTemplateId(null);
      setActiveArtifact(null);
      setWorkspace(null);
      setVersions([]);
      setWorkbenchOpen(false);
      await refreshSessions();
    } catch {
      // Offline / backend starting fallback: reset local UI
      setActiveSessionId(null);
      setSessionTitle('新建对话');
      setMessages([]);
      setFiles([]);
      setActiveArtifact(null);
      setWorkspace(null);
      setVersions([]);
      setWorkbenchOpen(false);
    }
  }, [isStreaming, refreshSessions]);

  const handleDeleteSession = useCallback(
    async (id: string) => {
      try {
        await deleteSession(id);
        const nextList = await refreshSessions();
        if (activeSessionId === id) {
          if (nextList.length > 0) {
            await loadSessionDetail(nextList[0].id);
          } else {
            setActiveSessionId(null);
            setSessionTitle('新建对话');
            setMessages([]);
            setFiles([]);
            setActiveArtifact(null);
            setWorkspace(null);
            setVersions([]);
            setWorkbenchOpen(false);
          }
        }
        showToast('已删除对话', 'info');
      } catch (err) {
        showToast(err instanceof Error ? err.message : '删除失败', 'error');
      }
    },
    [activeSessionId, loadSessionDetail, refreshSessions, showToast],
  );

  const ensureActiveSession = useCallback(
    async (targetType?: ArtifactType, targetTemplateId?: string | null): Promise<string> => {
      if (activeSessionId) return activeSessionId;
      const created = await createSession({
        title: '新建对话',
        artifact_type: targetType ?? artifactType,
        template_id: targetTemplateId !== undefined ? targetTemplateId : selectedTemplateId,
      });
      setActiveSessionId(created.id);
      setSessionTitle(created.title || '新建对话');
      await refreshSessions();
      return created.id;
    },
    [activeSessionId, artifactType, selectedTemplateId, refreshSessions],
  );

  const handleUploadFiles = useCallback(
    async (fileList: FileList | File[]) => {
      const arr = Array.from(fileList);
      if (arr.length === 0) return;

      try {
        const sid = await ensureActiveSession();
        for (const f of arr) {
          setUploadingFiles((prev) => [...prev, f.name]);
          try {
            const uploaded = await uploadSessionFile(sid, f);
            setFiles((prev) => [...prev, uploaded]);
            showToast(`已解析 ${uploaded.filename}`, 'success');
          } catch (err) {
            showToast(
              `上传 ${f.name} 失败: ${err instanceof Error ? err.message : '未知错误'}`,
              'error',
            );
          } finally {
            setUploadingFiles((prev) => prev.filter((name) => name !== f.name));
          }
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : '无法创建会话以上传文件', 'error');
      }
    },
    [ensureActiveSession, showToast],
  );

  const handleSendMessage = useCallback(
    async (
      text: string,
      overrides?: { artifactType?: ArtifactType; templateId?: string | null },
    ) => {
      if (isStreaming) return;

      const effectiveType = overrides?.artifactType ?? artifactType;
      const effectiveTemplateId =
        overrides?.templateId !== undefined ? overrides.templateId : selectedTemplateId;

      if (overrides?.artifactType) setArtifactType(overrides.artifactType);
      if (overrides?.templateId !== undefined) setSelectedTemplateId(overrides.templateId);

      const tplObj = templates.find((t) => t.id === effectiveTemplateId) ?? null;

      let sid: string;
      try {
        sid = await ensureActiveSession(effectiveType, effectiveTemplateId);
      } catch (err) {
        showToast(
          `无法连接后端服务 (${err instanceof Error ? err.message : '请确认 8787 端口已启动'})`,
          'error',
        );
        return;
      }

      const sentPinned = pinnedTarget;
      setPinnedTarget(null);
      const userMsgId = `u-${crypto.randomUUID()}`;
      const assistantMsgId = `a-${crypto.randomUUID()}`;
      const nowIso = new Date().toISOString();

      const userMsg: ChatMessage = {
        id: userMsgId,
        role: 'user',
        content: text,
        created_at: nowIso,
        artifact_type: effectiveType,
        template_id: effectiveTemplateId,
        template_name: tplObj?.name ?? null,
        attached_files:
          messages.length === 0 && files.length > 0
            ? files.map((f) => ({ filename: f.filename, kind: f.kind, summary: f.summary }))
            : undefined,
      };

      const assistantMsg: ChatMessage = {
        id: assistantMsgId,
        role: 'assistant',
        content: '',
        created_at: nowIso,
        streaming: true,
        plan: [],
        tools: [],
        memory_suggestions: [],
      };

      setMessages((prev) => [...prev, userMsg, assistantMsg]);
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      const patchAssistant = (updater: (msg: ChatMessage) => ChatMessage) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId ? updater(m) : m)),
        );
      };

      const handleEvent = createStreamEventHandler(sid, assistantMsgId, effectiveType);

      try {
        await streamChat(
          sid,
          {
            message: text,
            artifact_type: effectiveType,
            template_id: effectiveTemplateId,
            use_reasoner: useReasoner,
            enable_visual_critic: enableVisualCritic,
            require_outline_approval: requireOutlineApproval,
            pinned_target: sentPinned,
          },
          handleEvent,
          controller.signal,
        );
      } catch (err) {
        if ((err as Error)?.name === 'AbortError') {
          patchAssistant((m) => ({
            ...m,
            streaming: false,
            content: m.content || '已手动停止本次生成。',
          }));
        } else {
          patchAssistant((m) => ({
            ...m,
            streaming: false,
            error: err instanceof Error ? err.message : '流式连接中断',
          }));
        }
      } finally {
        patchAssistant((m) => ({ ...m, streaming: false }));
        setIsStreaming(false);
        abortRef.current = null;
        activeRunIdRef.current = null;
        void refreshSessions();
        void refreshMemory();
        void refreshWorkspace(sid);
        void refreshVersions(sid);
      }
    },
    [
      isStreaming,
      artifactType,
      selectedTemplateId,
      templates,
      ensureActiveSession,
      messages.length,
      files,
      useReasoner,
      enableVisualCritic,
      requireOutlineApproval,
      pinnedTarget,
      createStreamEventHandler,
      refreshWorkspace,
      refreshVersions,
      refreshSessions,
      refreshMemory,
      showToast,
    ],
  );

  const handleResumeApproval = useCallback(
    async (
      messageId: string,
      runId: string,
      approved: boolean,
      editedOutline?: OutlinePreview,
      feedback?: string,
    ) => {
      if (isStreaming || !activeSessionId) return;
      const sid = activeSessionId;

      const patchAssistant = (updater: (msg: ChatMessage) => ChatMessage) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === messageId ? updater(m) : m)),
        );
      };

      patchAssistant((m) => ({
        ...m,
        streaming: true,
        error: null,
        outline: approved && editedOutline ? editedOutline : m.outline,
        approval_status: 'submitting',
      }));
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;

      let rePausedForApproval = false;
      const handleEvent = createStreamEventHandler(sid, messageId, artifactType, {
        onApprovalRequired: () => {
          rePausedForApproval = true;
        },
      });

      let failed = false;
      try {
        await resumeRun(
          sid,
          runId,
          {
            approved,
            edited_outline: approved ? editedOutline : undefined,
            feedback: feedback?.trim() || undefined,
          },
          handleEvent,
          controller.signal,
        );
      } catch (err) {
        failed = true;
        if ((err as Error)?.name === 'AbortError') {
          patchAssistant((m) => ({
            ...m,
            streaming: false,
            content: m.content || '已手动停止本次生成。',
          }));
        } else {
          const errMsg = err instanceof Error ? err.message : '恢复执行失败';
          patchAssistant((m) => ({
            ...m,
            streaming: false,
            approval_status: 'pending',
            error: errMsg,
          }));
          showToast(errMsg, 'error');
        }
      } finally {
        if (!failed) {
          patchAssistant((m) => ({
            ...m,
            streaming: false,
            approval_status: rePausedForApproval
              ? 'pending'
              : approved
                ? 'approved'
                : 'cancelled',
          }));
        }
        setIsStreaming(false);
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        void refreshSessions();
        void refreshMemory();
        void refreshWorkspace(sid);
        void refreshVersions(sid);
      }
    },
    [
      isStreaming,
      activeSessionId,
      artifactType,
      createStreamEventHandler,
      refreshSessions,
      refreshMemory,
      refreshWorkspace,
      refreshVersions,
      showToast,
    ],
  );

  const handleRefreshVersions = useCallback(() => {
    if (activeSessionId) void refreshVersions(activeSessionId);
  }, [activeSessionId, refreshVersions]);

  const handleVersionRollback = useCallback(
    async (version: number) => {
      if (!activeSessionId) return;
      try {
        const res = await rollbackVersion(activeSessionId, version);
        if (res.artifact) {
          setActiveArtifact(res.artifact);
        }
        if (res.versions && res.versions.length > 0) {
          setVersions(res.versions);
        } else {
          void refreshVersions(activeSessionId);
        }
        void refreshWorkspace(activeSessionId);
        void refreshSessions();
        showToast(`已回滚至 v${res.restored_from}（已生成新版本 v${res.new_version}）`, 'success');
      } catch (err) {
        showToast(err instanceof Error ? err.message : '回滚版本失败', 'error');
      }
    },
    [activeSessionId, refreshSessions, refreshVersions, refreshWorkspace, showToast],
  );

  const handleStopStreaming = useCallback(() => {
    const runId = activeRunIdRef.current;
    activeRunIdRef.current = null;
    if (runId) {
      void cancelRun(runId).catch(() => undefined);
    }
    abortRef.current?.abort();
  }, []);

  const handlePinTarget = useCallback(
    (target: PinnedTarget) => {
      setPinnedTarget(target);
      showToast(`已锚定 ${target.label}，下一条消息将仅修改该目标`, 'info');
    },
    [showToast],
  );

  const handleExtractTemplateFromFile = useCallback(
    async (file: UploadedFile) => {
      if (!activeSessionId) {
        showToast('请先创建会话后再提取模板', 'error');
        throw new Error('no session');
      }
      const baseName = file.filename.replace(/\.[^.]+$/, '') || file.filename;
      try {
        const tpl = await createTemplateFromFile({
          session_id: activeSessionId,
          filename: file.filename,
          name: `${baseName} 模板`,
          description: `从 ${file.filename} 提取的企业主题`,
        });
        await refreshTemplates();
        showToast(`已提取为模板「${tpl.name ?? baseName}」`, 'success');
      } catch (err) {
        showToast(err instanceof Error ? err.message : '提取模板失败', 'error');
        throw err;
      }
    },
    [activeSessionId, refreshTemplates, showToast],
  );

  const handleAcceptMemorySuggestion = useCallback(
    async (messageId: string, suggestion: MemorySuggestion) => {
      try {
        await addMemoryPreference({
          key: suggestion.key,
          value: suggestion.value,
          polarity: suggestion.polarity,
          artifact_type: suggestion.artifact_type,
          scenario: suggestion.scenario,
          note: suggestion.reason,
          source: 'chat_suggestion',
        });
        setMessages((prev) =>
          prev.map((m) =>
            m.id === messageId
              ? {
                  ...m,
                  memory_suggestions: m.memory_suggestions?.map((s) =>
                    s.id === suggestion.id ? { ...s, status: 'saved' as const } : s,
                  ),
                }
              : m,
          ),
        );
        await refreshMemory();
        showToast(`已记住偏好：${suggestion.label}`, 'success');
      } catch (err) {
        showToast(err instanceof Error ? err.message : '保存偏好失败', 'error');
      }
    },
    [refreshMemory, showToast],
  );

  const handleDismissMemorySuggestion = useCallback(
    (messageId: string, suggestionId: string) => {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId
            ? {
                ...m,
                memory_suggestions: m.memory_suggestions?.map((s) =>
                  s.id === suggestionId ? { ...s, status: 'dismissed' as const } : s,
                ),
              }
            : m,
        ),
      );
    },
    [],
  );

  const handleOpenWorkbench = useCallback(
    (artifact?: ArtifactPayload, tab: WorkbenchTab = 'preview') => {
      if (artifact) setActiveArtifact(artifact);
      setWorkbenchTab(tab);
      setWorkbenchOpen(true);
      if (activeSessionId) {
        void refreshWorkspace(activeSessionId);
        void refreshVersions(activeSessionId);
      }
    },
    [activeSessionId, refreshVersions, refreshWorkspace],
  );

  const handleSelectTemplate = useCallback((tpl: StudioTemplate) => {
    setSelectedTemplateId(tpl.id);
    setArtifactType(tpl.artifact_type);
  }, []);

  const handleSaveTemplateFromSession = useCallback(
    async (payload: {
      session_id: string;
      name: string;
      description?: string;
      scenario?: string;
      tags?: string[];
    }) => {
      await saveTemplateFromSession(payload);
      await refreshTemplates();
      showToast(`模板「${payload.name}」已保存到我的模板库`, 'success');
    },
    [refreshTemplates, showToast],
  );

  const handleDeleteTemplate = useCallback(
    async (id: string) => {
      await deleteTemplate(id);
      if (selectedTemplateId === id) setSelectedTemplateId(null);
      await refreshTemplates();
      showToast('已删除自定义模板', 'info');
    },
    [refreshTemplates, selectedTemplateId, showToast],
  );

  const handleSaveSettings = useCallback(
    async (payload: ModelSettingsPayload) => {
      const updated = await updateModelSettings(payload);
      setProvider(updated);
      if (typeof updated.vision_enabled === 'boolean') {
        setEnableVisualCritic(updated.vision_enabled);
      }
      await refreshHealth();
      showToast('模型设置已更新', 'success');
    },
    [refreshHealth, showToast],
  );

  const handleAddMemoryPreference = useCallback(
    async (payload: {
      key: string;
      value: string;
      polarity: 'prefer' | 'avoid';
      artifact_type?: string;
      scenario?: string;
      note?: string;
    }) => {
      await addMemoryPreference({ ...payload, source: 'studio_manual' });
      await refreshMemory();
      showToast('已写入长期偏好记忆', 'success');
    },
    [refreshMemory, showToast],
  );

  const handleRetractMemory = useCallback(
    async (eventId: string) => {
      await retractMemoryEvent(eventId);
      await refreshMemory();
      if (activeSessionId && !isStreaming) {
        try {
          const detail = await getSession(activeSessionId);
          if (detail.context_stats) {
            setContextStats(detail.context_stats);
          }
        } catch {
          // ignore silent refresh errors
        }
      }
      showToast('已撤回该偏好记忆', 'info');
    },
    [activeSessionId, isStreaming, refreshMemory, showToast],
  );

  const handleCompactContext = useCallback(async () => {
    if (!activeSessionId) return;
    try {
      const res = await compactSession(activeSessionId);
      if (res.summary) setCompactedSummary(res.summary);
      if (res.context_stats) {
        const normalizedStats = normalizeContextStats(res.context_stats);
        if (normalizedStats) {
          setContextStats(normalizedStats);
          if (normalizedStats.compacted_summary) {
            setCompactedSummary(normalizedStats.compacted_summary);
          }
        }
      }
      showToast('已完成当前会话上下文压缩', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : '压缩上下文失败', 'error');
    }
  }, [activeSessionId, showToast]);

  const selectedTemplate = templates.find((t) => t.id === selectedTemplateId) ?? null;
  const hasVlmConfigured = Boolean(
    provider?.vision_model?.trim() &&
      (provider.has_vision_api_key ||
        /(localhost|127\.0\.0\.1|192\.168\.)/i.test(provider.vision_base_url ?? '')),
  );

  const isDemoProvider = !provider || provider.mode === 'demo';
  const topModelLabel = isDemoProvider
    ? 'Demo'
    : provider.model || 'deepseek-chat';
  const isWorkspaceMode = messages.length > 0;
  const recentWithContent = sessions.filter((s) => s.title && s.title !== '新建对话').slice(0, 4);

  useEffect(() => {
    if (!mobileSidebarOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileSidebarOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileSidebarOpen]);

  return (
    <div className="flex h-[100dvh] w-full flex-col overflow-hidden bg-white text-[#0F1115]">
      {/* Unified Pro Desktop Top Toolbar (macOS Keynote / Figma / Linear Chrome) */}
      <header className="studio-translucent flex min-h-12 shrink-0 items-center justify-between gap-2 border-b border-black/[0.08] bg-[#F7F7F8]/95 px-2.5 pt-[env(safe-area-inset-top)] backdrop-blur-md sm:gap-3 sm:px-3.5">
        {/* Left: Brand + Projects Drawer + Breadcrumb */}
        <div className="flex min-w-0 flex-1 items-center gap-1 sm:flex-initial sm:gap-1.5">
          <button
            type="button"
            onClick={() => void handleNewSession()}
            title="回到工作室首页 / 新建文档"
            className="flex shrink-0 items-center gap-2 rounded-md p-1 text-left transition-colors hover:bg-black/[0.05] sm:px-1.5"
          >
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#0F1115] text-white">
              <svg viewBox="0 0 20 20" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.9">
                <rect x="3" y="3.5" width="14" height="10" rx="1.6" />
                <path d="M6.5 7.2h4.2M6.5 10h7" strokeLinecap="round" />
                <path d="M7.5 16.5h5" strokeLinecap="round" />
              </svg>
            </span>
            <span
              className={`text-[13px] font-semibold tracking-[-0.02em] text-[#0F1115] ${
                isWorkspaceMode ? 'hidden sm:inline' : 'inline'
              }`}
            >
              Office-Agent
            </span>
          </button>

          <span aria-hidden="true" className="h-3.5 w-px shrink-0 bg-black/[0.1]" />

          <button
            type="button"
            onClick={() => setMobileSidebarOpen(true)}
            aria-label="打开项目列表"
            title="打开历史文档项目"
            className="press-tactile inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-[12px] font-medium text-[#373C47] hover:bg-black/[0.055] hover:text-[#0F1115] sm:gap-1.5 sm:px-2"
          >
            <FolderOpen className="h-3.5 w-3.5 text-[#525866]" />
            <span className="hidden sm:inline">项目</span>
            <span className="font-mono text-[10.5px] tabular-nums text-[#868C98]">
              {sessions.length}
            </span>
          </button>

          {isWorkspaceMode && (
            <>
              <span aria-hidden="true" className="hidden text-[#C5C9D1] sm:inline">/</span>
              <h1
                title={sessionTitle || '未命名文档'}
                className="min-w-0 flex-1 truncate text-[12.5px] font-medium text-[#0F1115] sm:max-w-[200px] sm:flex-initial lg:max-w-[260px]"
              >
                {sessionTitle || '未命名文档'}
              </h1>
              <button
                type="button"
                onClick={() => void handleNewSession()}
                title="新建文档项目"
                className="press-tactile ml-1 hidden items-center gap-1 rounded-md px-2 py-1 text-[11.5px] font-medium text-[#525866] hover:bg-black/[0.055] hover:text-[#0F1115] sm:inline-flex"
              >
                <Plus className="h-3.5 w-3.5" />
                新建
              </button>
            </>
          )}
        </div>

        {/* Center: Document Stage Segmented Switcher (Active Workspace on Desktop) */}
        {isWorkspaceMode && (
          <nav
            aria-label="工作台视图切换"
            className="hidden items-center rounded-lg bg-black/[0.05] p-0.5 lg:inline-flex"
          >
            {(
              [
                { id: 'preview', label: '画布预览', count: activeArtifact?.preview_urls?.length },
                { id: 'source', label: '源码', count: workspace?.files?.length },
                { id: 'qa', label: '质检', count: undefined },
                { id: 'versions', label: '版本', count: versions.length > 0 ? versions.length : undefined },
              ] as const
            ).map((t) => {
              const active = workbenchTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setWorkbenchTab(t.id);
                    setWorkbenchOpen(true);
                    if (activeSessionId) {
                      void refreshWorkspace(activeSessionId);
                      if (t.id === 'versions') void refreshVersions(activeSessionId);
                    }
                  }}
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors ${
                    active
                      ? 'bg-white text-[#0F1115] shadow-[0_1px_2px_rgba(15,17,21,0.08)]'
                      : 'text-[#525866] hover:text-[#0F1115]'
                  }`}
                >
                  <span>{t.label}</span>
                  {typeof t.count === 'number' && t.count > 0 && (
                    <span className="font-mono text-[10px] tabular-nums text-[#868C98]">
                      {t.count}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        )}

        {/* Right: Global Tools + Model + Primary Export */}
        <div className="flex shrink-0 items-center gap-1">
          {contextStats && contextStats.message_count > 0 && (
            <button
              type="button"
              onClick={() => {
                setMemoryDrawerTab('context');
                setMemoryDrawerOpen(true);
              }}
              title="查看上下文窗口与 Token 经济性"
              className="hidden items-center gap-1 rounded-md px-2 py-1 font-mono text-[11px] tabular-nums text-[#525866] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115] xl:inline-flex"
            >
              {contextStats.estimated_tokens.toLocaleString()} tok
            </button>
          )}

          <button
            type="button"
            onClick={() => {
              setTemplateModalMode('browse');
              setTemplateModalOpen(true);
            }}
            title="浏览设计模板库"
            className="hidden items-center gap-1.5 rounded-md px-2 py-1 text-[12px] font-medium text-[#373C47] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115] md:inline-flex"
          >
            <LayoutGrid className="h-3.5 w-3.5 text-[#525866]" />
            <span>模板</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setMemoryDrawerTab('preferences');
              setMemoryDrawerOpen(true);
              void refreshMemory();
            }}
            title="记忆与上下文"
            className="hidden items-center gap-1.5 rounded-md px-2 py-1 text-[12px] font-medium text-[#373C47] transition-colors hover:bg-black/[0.05] hover:text-[#0F1115] md:inline-flex"
          >
            <Brain className="h-3.5 w-3.5 text-[#525866]" />
            <span>记忆</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setSettingsModalOpen(true);
              void refreshHealth();
            }}
            aria-label={`模型设置（当前：${topModelLabel}）`}
            title={`模型设置（当前：${topModelLabel}）`}
            className="inline-flex h-7 items-center justify-center gap-1.5 rounded-md border border-black/[0.08] bg-white px-2 text-[11.5px] font-medium text-[#272B33] transition-colors hover:border-black/[0.16] sm:max-w-[175px]"
          >
            <Cpu className={`h-3.5 w-3.5 shrink-0 ${isDemoProvider ? 'text-[#C2410C]' : 'text-[#047857]'}`} />
            <span className="hidden truncate font-mono text-[11px] sm:inline">{topModelLabel}</span>
          </button>

          {isWorkspaceMode && (
            <button
              type="button"
              onClick={() => {
                setWorkbenchOpen((v) => {
                  const next = !v;
                  if (next && activeSessionId) {
                    void refreshWorkspace(activeSessionId);
                    void refreshVersions(activeSessionId);
                  }
                  return next;
                });
              }}
              className="inline-flex h-7 items-center gap-1 rounded-md border border-black/[0.08] bg-white px-2 text-[11.5px] font-medium text-[#373C47] hover:bg-black/[0.04] lg:hidden"
            >
              <PanelRight className="h-3.5 w-3.5" />
              <span>画布</span>
            </button>
          )}

          {isWorkspaceMode && activeArtifact?.download_url && (
            <a
              href={activeArtifact.download_url}
              download={activeArtifact.filename}
              aria-label="导出交付文件"
              className="press-tactile inline-flex h-7 items-center gap-1.5 rounded-md bg-[#0F1115] px-2 text-[12px] font-medium text-white hover:bg-[#23262E] sm:px-2.5"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">导出</span>
            </a>
          )}
        </div>
      </header>

      {/* Slide-Over Projects Drawer (Available at any viewport) */}
      {mobileSidebarOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="文档项目列表"
          className="fixed inset-0 z-40 flex"
        >
          <button
            type="button"
            aria-label="关闭项目列表"
            onClick={() => setMobileSidebarOpen(false)}
            className="fixed inset-0 bg-black/30 backdrop-blur-[1px]"
          />
          <div className="relative z-10 h-full animate-drawer-left-in motion-reduce:animate-none">
            <Sidebar
              sessions={sessions}
              activeSessionId={activeSessionId}
              provider={provider}
              templateCount={templates.length}
              memoryCount={memory?.preferences.length ?? 0}
              onNewSession={() => {
                void handleNewSession();
                setMobileSidebarOpen(false);
              }}
              onSelectSession={(id) => void loadSessionDetail(id)}
              onDeleteSession={(id) => void handleDeleteSession(id)}
              onOpenTemplates={() => {
                setTemplateModalMode('browse');
                setTemplateModalOpen(true);
              }}
              onOpenMemory={() => {
                setMemoryDrawerTab('preferences');
                setMemoryDrawerOpen(true);
                void refreshMemory();
              }}
              onOpenSettings={() => {
                setSettingsModalOpen(true);
                void refreshHealth();
              }}
              onCloseMobile={() => setMobileSidebarOpen(false)}
            />
          </div>
        </div>
      )}

      {/* Main Studio Body: Launchpad (Full Canvas) OR Split Pro Workspace (Left Copilot + Right Hero Stage) */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div
          className={
            isWorkspaceMode
              ? 'flex h-full min-w-0 flex-1 flex-col lg:w-[416px] lg:flex-none xl:w-[448px] lg:border-r lg:border-black/[0.08]'
              : 'flex h-full min-w-0 flex-1 flex-col'
          }
        >
          <ChatPanel
            sessionTitle={sessionTitle}
            messages={messages}
            files={files}
            uploadingFiles={uploadingFiles}
            templates={templates}
            recentSessions={recentWithContent}
            onSelectRecentSession={(id) => void loadSessionDetail(id)}
            artifactType={artifactType}
            selectedTemplate={selectedTemplate}
            useReasoner={useReasoner}
            enableVisualCritic={enableVisualCritic}
            requireOutlineApproval={requireOutlineApproval}
            hasVlmConfigured={hasVlmConfigured}
            isStreaming={isStreaming}
            contextStats={contextStats}
            workbenchOpen={workbenchOpen}
            hasArtifact={Boolean(activeArtifact)}
            onArtifactTypeChange={setArtifactType}
            onClearTemplate={() => setSelectedTemplateId(null)}
            onSelectTemplateQuick={handleSelectTemplate}
            onOpenTemplates={() => {
              setTemplateModalMode('browse');
              setTemplateModalOpen(true);
            }}
            onToggleReasoner={() => setUseReasoner((v) => !v)}
            onToggleVisualCritic={() => setEnableVisualCritic((v) => !v)}
            onToggleOutlineApproval={() => setRequireOutlineApproval((v) => !v)}
            onResumeApproval={(msgId, runId, approved, editedOutline, feedback) =>
              void handleResumeApproval(msgId, runId, approved, editedOutline, feedback)
            }
            onSendMessage={(text, ov) => void handleSendMessage(text, ov)}
            onStopStreaming={handleStopStreaming}
            onUploadFiles={(fl) => void handleUploadFiles(fl)}
            onOpenWorkbench={handleOpenWorkbench}
            onToggleWorkbench={() => {
              setWorkbenchOpen((v) => {
                const next = !v;
                if (next && activeSessionId) {
                  void refreshWorkspace(activeSessionId);
                  void refreshVersions(activeSessionId);
                }
                return next;
              });
            }}
            onSaveAsTemplate={() => {
              setTemplateModalMode('save');
              setTemplateModalOpen(true);
            }}
            pinnedTarget={pinnedTarget}
            onPinTarget={handlePinTarget}
            onClearPinnedTarget={() => setPinnedTarget(null)}
            onExtractTemplateFromFile={handleExtractTemplateFromFile}
            onAcceptMemory={handleAcceptMemorySuggestion}
            onDismissMemory={handleDismissMemorySuggestion}
            onOpenContextDrawer={() => {
              setMemoryDrawerTab('context');
              setMemoryDrawerOpen(true);
            }}
            onOpenMobileSidebar={() => setMobileSidebarOpen(true)}
          />
        </div>

        {/* Hero Document Stage — Always Present in Active Workspace on Desktop (>=lg), Drawer on Mobile */}
        {isWorkspaceMode && (
          <div
            className={`${
              workbenchOpen
                ? 'fixed inset-0 top-12 z-30 flex bg-white lg:static lg:z-auto lg:flex-1'
                : 'hidden lg:flex lg:flex-1'
            } min-w-0`}
          >
            <WorkbenchPane
              sessionId={activeSessionId}
              artifact={activeArtifact}
              workspace={workspace}
              loadingWorkspace={loadingWorkspace}
              isStreaming={isStreaming}
              versions={versions}
              loadingVersions={loadingVersions}
              activeTab={workbenchTab}
              onTabChange={setWorkbenchTab}
              onRefreshWorkspace={() => {
                if (activeSessionId) {
                  void refreshWorkspace(activeSessionId);
                  void refreshVersions(activeSessionId);
                }
              }}
              onRefreshVersions={handleRefreshVersions}
              onVersionRollback={handleVersionRollback}
              onSaveAsTemplate={() => {
                setTemplateModalMode('save');
                setTemplateModalOpen(true);
              }}
              onPinTarget={handlePinTarget}
              onClose={() => setWorkbenchOpen(false)}
            />
          </div>
        )}
      </div>

      {/* Template Gallery & Save Modal */}
      <TemplateModal
        open={templateModalOpen}
        mode={templateModalMode}
        templates={templates}
        selectedTemplateId={selectedTemplateId}
        activeSessionId={activeSessionId}
        hasActiveArtifact={Boolean(activeArtifact)}
        onClose={() => setTemplateModalOpen(false)}
        onSelectTemplate={handleSelectTemplate}
        onDeleteTemplate={handleDeleteTemplate}
        onSaveFromSession={handleSaveTemplateFromSession}
        onSwitchMode={setTemplateModalMode}
      />

      {/* Memory & Context Drawer */}
      <MemoryDrawer
        open={memoryDrawerOpen}
        activeTab={memoryDrawerTab}
        onTabChange={setMemoryDrawerTab}
        onClose={() => setMemoryDrawerOpen(false)}
        memory={memory}
        loadingMemory={loadingMemory}
        sessionId={activeSessionId}
        contextStats={contextStats}
        sessionFiles={files}
        compactedSummary={compactedSummary}
        onAddPreference={handleAddMemoryPreference}
        onRetractEvent={handleRetractMemory}
        onCompactContext={handleCompactContext}
      />

      {/* Model & Doctor Settings Modal */}
      <SettingsModal
        open={settingsModalOpen}
        provider={provider}
        doctor={doctor}
        onClose={() => setSettingsModalOpen(false)}
        onSave={handleSaveSettings}
        onTest={testModelConnection}
      />

      {/* Subtle Floating Toast */}
      {toast && (
        <div className="pointer-events-none fixed bottom-5 left-1/2 z-50 -translate-x-1/2 animate-toast-in motion-reduce:animate-none">
          <div
            className={`rounded-full px-4 py-2 text-xs font-medium shadow-[0_8px_24px_-6px_rgba(20,19,17,0.28)] ${
              toast.tone === 'success'
                ? 'bg-[#1F5C52] text-white'
                : toast.tone === 'error'
                  ? 'bg-[#B91C1C] text-white'
                  : 'bg-[#141413] text-[#FCFBFA]'
            }`}
          >
            {toast.text}
          </div>
        </div>
      )}
    </div>
  );
};

export default App;
