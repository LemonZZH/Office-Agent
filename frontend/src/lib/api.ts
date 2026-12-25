import type {
  ActiveRunInfo,
  ActiveRunResponse,
  AmbiguousPreferenceItem,
  ApprovalRequiredEvent,
  ArtifactPayload,
  ArtifactRollbackResponse,
  ArtifactType,
  ArtifactVersionDiff,
  ArtifactVersionSummary,
  ChatMessage,
  CompactionLogEntry,
  ConcreteArtifactType,
  ContextCompactedEvent,
  ContextStats,
  DeliveryRecord,
  HealthResponse,
  MemoryOverview,
  MemoryPreferenceItem,
  MemorySuggestion,
  ModelSettingsPayload,
  ModelTestResult,
  PinnedTarget,
  CancelRunResponse,
  OutlineItem,
  OutlinePreview,
  PinnedWorkspaceCard,
  PlanStep,
  ProviderConfig,
  SSEEvent,
  SSEEventType,
  SessionDetail,
  SessionSummary,
  StructuredAnchor,
  StudioTemplate,
  TokenEconomyStats,
  ToolCallTrace,
  UploadedFile,
  VersionDiffChange,
  VisualReviewEvent,
  VisualReviewIssue,
  WorkspaceFileNode,
  WorkspaceOverview,
} from '../types/studio';

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    let msg = `请求失败 (${res.status})`;
    try {
      const errData = await res.json();
      msg = errData.detail || errData.message || errData.error || msg;
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) msg = txt.slice(0, 220);
    }
    throw new Error(msg);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

function normalizeMessage(raw: Record<string, unknown>): ChatMessage {
  const eventsRaw = (raw.events ?? raw.events_json ?? []) as Array<Record<string, unknown>>;
  const events = Array.isArray(eventsRaw)
    ? eventsRaw
    : typeof eventsRaw === 'string'
      ? safeJsonParse<Array<Record<string, unknown>>>(eventsRaw, [])
      : [];

  let thinking = typeof raw.thinking === 'string' ? raw.thinking : '';
  let plan: PlanStep[] = Array.isArray(raw.plan) ? (raw.plan as PlanStep[]) : [];
  const toolsMap = new Map<string, ToolCallTrace>();
  let outline: OutlinePreview | null = normalizeOutlinePreview(raw.outline);
  let approvalRequired: ApprovalRequiredEvent | null = normalizeApprovalRequired(
    raw.approval_required,
  );
  let approvalStatus: ChatMessage['approval_status'] = approvalRequired ? 'pending' : undefined;
  let artifact: ArtifactPayload | null = normalizeArtifact(raw.artifact ?? raw.artifact_json);
  let contextCompacted: ContextCompactedEvent | null = normalizeContextCompacted(raw.context_compacted);
  let visualReview: VisualReviewEvent | null = normalizeVisualReview(raw.visual_review);
  const suggestions: MemorySuggestion[] = [];
  let runId = typeof raw.run_id === 'string' ? raw.run_id : undefined;
  let model = typeof raw.model === 'string' ? raw.model : undefined;
  let provider = typeof raw.provider === 'string' ? raw.provider : undefined;
  let memoryApplied: string[] = Array.isArray(raw.memory_applied)
    ? (raw.memory_applied as string[])
    : [];
  let durationMs = typeof raw.duration_ms === 'number' ? raw.duration_ms : undefined;

  for (const ev of events) {
    const type = String(ev.type ?? ev.event ?? '');
    const data = (ev.data ?? ev.payload ?? ev) as Record<string, unknown>;
    if (type === 'run_start') {
      if (typeof data.run_id === 'string') runId = data.run_id;
      if (typeof data.model === 'string') model = data.model;
      if (typeof data.provider === 'string') provider = data.provider;
      if (Array.isArray(data.memory_applied)) {
        memoryApplied = data.memory_applied.map(String);
      }
    } else if (type === 'context_compacted') {
      const normalized = normalizeContextCompacted(data);
      if (normalized) contextCompacted = normalized;
    } else if (type === 'thinking') {
      thinking += String(data.delta ?? data.text ?? '');
    } else if (type === 'plan' && Array.isArray(data.steps)) {
      plan = data.steps as PlanStep[];
    } else if (type === 'tool_start') {
      const id = String(data.tool_call_id ?? data.id ?? `${data.name}-${toolsMap.size}`);
      toolsMap.set(id, {
        tool_call_id: id,
        name: String(data.name ?? 'tool'),
        label: typeof data.label === 'string' ? data.label : undefined,
        arguments: (data.arguments as Record<string, unknown>) ?? {},
        status: 'running',
      });
    } else if (type === 'tool_result') {
      const id = String(data.tool_call_id ?? data.id ?? '');
      const existing = toolsMap.get(id) ?? {
        tool_call_id: id || `tool-${toolsMap.size}`,
        name: String(data.name ?? 'tool'),
        status: 'done' as const,
      };
      toolsMap.set(existing.tool_call_id, {
        ...existing,
        status: data.ok === false ? 'error' : 'done',
        ok: data.ok !== false,
        summary: typeof data.summary === 'string' ? data.summary : undefined,
        duration_ms: typeof data.duration_ms === 'number' ? data.duration_ms : undefined,
        output: data.output,
      });
    } else if (type === 'outline_preview') {
      const parsedOutline = normalizeOutlinePreview(data);
      if (parsedOutline) outline = parsedOutline;
    } else if (type === 'approval_required') {
      const parsedApproval = normalizeApprovalRequired(data);
      if (parsedApproval) {
        approvalRequired = parsedApproval;
        approvalStatus = 'pending';
        if (parsedApproval.run_id) runId = parsedApproval.run_id;
        if (parsedApproval.outline) outline = parsedApproval.outline;
      }
    } else if (type === 'artifact_ready') {
      artifact = normalizeArtifact(data);
      if (approvalRequired) approvalStatus = 'approved';
    } else if (type === 'visual_review') {
      const normalized = normalizeVisualReview(data);
      if (normalized) visualReview = normalized;
    } else if (type === 'memory_suggestion') {
      suggestions.push({
        id: String(data.id ?? `mem-${suggestions.length}`),
        key: String(data.key ?? 'preference'),
        value: String(data.value ?? ''),
        label: String(data.label ?? `${data.key}: ${data.value}`),
        reason: typeof data.reason === 'string' ? data.reason : undefined,
        polarity: String(data.polarity ?? 'prefer'),
        artifact_type: typeof data.artifact_type === 'string' ? data.artifact_type : undefined,
        scenario: typeof data.scenario === 'string' ? data.scenario : undefined,
        status: 'pending',
      });
    } else if (type === 'run_complete') {
      if (typeof data.duration_ms === 'number') durationMs = data.duration_ms;
      if (approvalRequired && approvalStatus === 'pending') {
        approvalStatus = 'approved';
      }
    }
  }

  return {
    id: String(raw.id ?? raw.message_id ?? crypto.randomUUID()),
    role: raw.role === 'user' ? 'user' : 'assistant',
    content: String(raw.content ?? ''),
    created_at: String(raw.created_at ?? new Date().toISOString()),
    artifact_type: (raw.artifact_type as ArtifactType) ?? undefined,
    template_id: typeof raw.template_id === 'string' ? raw.template_id : undefined,
    template_name: typeof raw.template_name === 'string' ? raw.template_name : undefined,
    attached_files: Array.isArray(raw.attached_files)
      ? (raw.attached_files as ChatMessage['attached_files'])
      : undefined,
    run_id: runId,
    streaming: false,
    model,
    provider,
    memory_applied: memoryApplied.length > 0 ? memoryApplied : undefined,
    context_compacted: contextCompacted,
    thinking: thinking || undefined,
    plan: plan.length > 0 ? plan : undefined,
    tools: toolsMap.size > 0 ? Array.from(toolsMap.values()) : undefined,
    outline,
    approval_required: approvalRequired,
    approval_status: approvalStatus,
    visual_review: visualReview,
    artifact,
    memory_suggestions: suggestions.length > 0 ? suggestions : undefined,
    duration_ms: durationMs,
  };
}

export function normalizeOutlinePreview(raw: unknown): OutlinePreview | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;

  const rawItems = Array.isArray(obj.items) ? obj.items : [];
  if (!obj.title && rawItems.length === 0) return null;

  const items: OutlineItem[] = rawItems
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item, idx) => ({
      index: toOptionalNumber(item.index) ?? idx + 1,
      title: String(item.title ?? `第 ${idx + 1} 项`),
      summary: typeof item.summary === 'string' ? item.summary : '',
      layout: typeof item.layout === 'string' ? item.layout : undefined,
      points: Array.isArray(item.points) ? item.points.map(String) : undefined,
    }));

  return {
    title: String(obj.title ?? '内容大纲'),
    artifact_type: String(obj.artifact_type ?? 'pptx'),
    template_name: typeof obj.template_name === 'string' ? obj.template_name : undefined,
    items,
  };
}

export function normalizeApprovalRequired(raw: unknown): ApprovalRequiredEvent | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;

  const runId = typeof obj.run_id === 'string' ? obj.run_id : '';
  const outline = normalizeOutlinePreview(obj.outline);
  if (!runId && !outline) return null;

  return {
    run_id: runId,
    checkpoint_id: typeof obj.checkpoint_id === 'string' ? obj.checkpoint_id : undefined,
    checkpoint_type: 'outline_approval',
    artifact_type: String(obj.artifact_type ?? outline?.artifact_type ?? 'pptx'),
    outline: outline ?? {
      title: '待确认大纲',
      artifact_type: String(obj.artifact_type ?? 'pptx'),
      items: [],
    },
    message: typeof obj.message === 'string' ? obj.message : undefined,
  };
}

export function normalizeArtifact(raw: unknown): ArtifactPayload | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;
  const filename = String(obj.filename ?? '');
  const workspaceName = String(obj.workspace_name ?? '');
  if (!filename && !workspaceName) return null;

  const rawType = String(obj.artifact_type ?? 'pptx').toLowerCase();
  const artifactType: ConcreteArtifactType =
    rawType === 'docx' ? 'docx' : rawType === 'xlsx' ? 'xlsx' : 'pptx';

  return {
    workspace_name: workspaceName,
    artifact_type: artifactType,
    filename,
    download_url: String(obj.download_url ?? ''),
    preview_urls: Array.isArray(obj.preview_urls) ? obj.preview_urls.map(String) : [],
    page_count: Number(obj.page_count ?? (Array.isArray(obj.preview_urls) ? obj.preview_urls.length : 0)),
    qa_status: String(obj.qa_status ?? 'passed'),
    validation: (obj.validation as Record<string, unknown>) ?? null,
    sheets: Array.isArray(obj.sheets) ? (obj.sheets as ArtifactPayload['sheets']) : undefined,
    source_files: Array.isArray(obj.source_files) ? obj.source_files.map(String) : undefined,
    doc_summary: (obj.doc_summary as ArtifactPayload['doc_summary']) ?? undefined,
  };
}

function toOptionalNumber(val: unknown): number | undefined {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  if (typeof val === 'string' && val.trim() !== '') {
    const n = Number(val);
    if (Number.isFinite(n)) return n;
  }
  return undefined;
}

function toStringArray(val: unknown): string[] | undefined {
  if (!Array.isArray(val)) return undefined;
  const cleaned = val
    .map((item) => (typeof item === 'string' ? item.trim() : item != null ? String(item).trim() : ''))
    .filter(Boolean);
  return cleaned;
}

function normalizeZone(val: unknown): 'green' | 'yellow' | 'red' | undefined {
  if (val === 'green' || val === 'yellow' || val === 'red') return val;
  return undefined;
}

export function normalizeStructuredAnchor(raw: unknown): StructuredAnchor | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;

  const anchor: StructuredAnchor = {
    goal_and_audience:
      typeof obj.goal_and_audience === 'string' && obj.goal_and_audience.trim()
        ? obj.goal_and_audience.trim()
        : undefined,
    locked_constraints: toStringArray(obj.locked_constraints),
    artifact_state:
      typeof obj.artifact_state === 'string' && obj.artifact_state.trim()
        ? obj.artifact_state.trim()
        : undefined,
    verified_facts: toStringArray(obj.verified_facts),
    pending_decisions: toStringArray(obj.pending_decisions),
    rejected_directions: toStringArray(obj.rejected_directions),
  };

  const hasAny =
    Boolean(anchor.goal_and_audience) ||
    Boolean(anchor.artifact_state) ||
    Boolean(anchor.locked_constraints && anchor.locked_constraints.length > 0) ||
    Boolean(anchor.verified_facts && anchor.verified_facts.length > 0) ||
    Boolean(anchor.pending_decisions && anchor.pending_decisions.length > 0) ||
    Boolean(anchor.rejected_directions && anchor.rejected_directions.length > 0);

  return hasAny ? anchor : null;
}

export function normalizeContextCompacted(raw: unknown): ContextCompactedEvent | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;

  const compactedCount = toOptionalNumber(obj.compacted_count);
  const tokensSaved = toOptionalNumber(obj.tokens_saved);
  const tokensBefore = toOptionalNumber(obj.tokens_before);
  const tokensAfter = toOptionalNumber(obj.tokens_after);
  if (
    compactedCount === undefined &&
    tokensSaved === undefined &&
    tokensBefore === undefined &&
    !obj.anchor
  ) {
    return null;
  }

  return {
    trigger: obj.trigger === 'manual' ? 'manual' : 'auto',
    zone: normalizeZone(obj.zone) ?? 'red',
    compacted_count: compactedCount ?? 0,
    kept_count: toOptionalNumber(obj.kept_count) ?? 0,
    tokens_before: tokensBefore ?? 0,
    tokens_after: tokensAfter ?? 0,
    tokens_saved: tokensSaved ?? Math.max(0, (tokensBefore ?? 0) - (tokensAfter ?? 0)),
    anchor: normalizeStructuredAnchor(obj.anchor),
  };
}

export function normalizeVisualReview(raw: unknown): VisualReviewEvent | null {
  if (!raw) return null;
  const obj =
    typeof raw === 'string'
      ? safeJsonParse<Record<string, unknown> | null>(raw, null)
      : (raw as Record<string, unknown>);
  if (!obj || typeof obj !== 'object') return null;

  const hasSignal =
    typeof obj.status === 'string' ||
    typeof obj.verdict === 'string' ||
    typeof obj.summary === 'string' ||
    obj.score !== undefined ||
    obj.pages_reviewed !== undefined;
  if (!hasSignal) return null;

  const rawStatus = typeof obj.status === 'string' ? obj.status.toLowerCase() : '';
  const rawVerdict = typeof obj.verdict === 'string' ? obj.verdict.toLowerCase() : '';
  const verdict: 'pass' | 'revise' =
    rawVerdict === 'revise' || rawStatus === 'revise' ? 'revise' : 'pass';
  const status: 'passed' | 'revise' | 'skipped' =
    rawStatus === 'skipped'
      ? 'skipped'
      : rawStatus === 'revise' || verdict === 'revise'
        ? 'revise'
        : 'passed';
  const mode: 'vlm' | 'heuristic' = obj.mode === 'vlm' ? 'vlm' : 'heuristic';

  const rawIssues = Array.isArray(obj.issues) ? obj.issues : [];
  const issues: VisualReviewIssue[] = rawIssues
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item) => {
      const sevRaw = String(item.severity ?? 'medium').toLowerCase();
      const severity: 'high' | 'medium' | 'low' =
        sevRaw === 'high' ? 'high' : sevRaw === 'low' ? 'low' : 'medium';
      return {
        page: toOptionalNumber(item.page) ?? 1,
        severity,
        category: String(item.category ?? 'layout'),
        description: String(item.description ?? ''),
        suggested_action:
          typeof item.suggested_action === 'string' && item.suggested_action.trim()
            ? item.suggested_action.trim()
            : undefined,
      };
    })
    .filter((issue) => Boolean(issue.description));

  return {
    status,
    verdict,
    mode,
    reviewer_model:
      typeof obj.reviewer_model === 'string' && obj.reviewer_model.trim()
        ? obj.reviewer_model.trim()
        : mode === 'vlm'
          ? 'vlm-critic'
          : 'pillow-visual-heuristic',
    score: toOptionalNumber(obj.score) ?? 0,
    pages_reviewed: toOptionalNumber(obj.pages_reviewed) ?? 0,
    summary: typeof obj.summary === 'string' ? obj.summary : '',
    issues,
  };
}

function normalizePinnedWorkspaceCard(raw: unknown): PinnedWorkspaceCard | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  const card: PinnedWorkspaceCard = {
    artifact_type: typeof obj.artifact_type === 'string' ? obj.artifact_type : null,
    title: typeof obj.title === 'string' ? obj.title : undefined,
    template_id: typeof obj.template_id === 'string' ? obj.template_id : null,
    item_count: toOptionalNumber(obj.item_count),
    items_preview: toStringArray(obj.items_preview),
    qa_status: typeof obj.qa_status === 'string' ? obj.qa_status : null,
  };
  if (
    !card.title &&
    !card.artifact_type &&
    card.item_count === undefined &&
    (!card.items_preview || card.items_preview.length === 0)
  ) {
    return null;
  }
  return card;
}

function normalizeTokenEconomy(raw: unknown): TokenEconomyStats | null {
  if (!raw || typeof raw !== 'object') return null;
  const obj = raw as Record<string, unknown>;
  const bbRaw =
    obj.budget_breakdown && typeof obj.budget_breakdown === 'object'
      ? (obj.budget_breakdown as Record<string, unknown>)
      : null;

  const budget_breakdown = bbRaw
    ? {
        system_static: toOptionalNumber(bbRaw.system_static),
        workspace_memory: toOptionalNumber(bbRaw.workspace_memory),
        compacted_anchor: toOptionalNumber(bbRaw.compacted_anchor),
        recent_turns: toOptionalNumber(bbRaw.recent_turns),
      }
    : undefined;

  return {
    prompt_tokens_total: toOptionalNumber(obj.prompt_tokens_total),
    completion_tokens_total: toOptionalNumber(obj.completion_tokens_total),
    cache_hit_tokens_total: toOptionalNumber(obj.cache_hit_tokens_total),
    cache_hit_rate: toOptionalNumber(obj.cache_hit_rate),
    tokens_saved_by_compaction: toOptionalNumber(obj.tokens_saved_by_compaction),
    tokens_saved_by_pruning: toOptionalNumber(obj.tokens_saved_by_pruning),
    budget_breakdown,
  };
}

function normalizeCompactionHistory(raw: unknown): CompactionLogEntry[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item) => {
      const before = toOptionalNumber(item.tokens_before) ?? 0;
      const after = toOptionalNumber(item.tokens_after) ?? 0;
      return {
        id:
          typeof item.id === 'string' || typeof item.id === 'number'
            ? item.id
            : undefined,
        trigger: item.trigger === 'manual' ? 'manual' : 'auto',
        compacted_count: toOptionalNumber(item.compacted_count) ?? 0,
        tokens_before: before,
        tokens_after: after,
        tokens_saved: toOptionalNumber(item.tokens_saved) ?? Math.max(0, before - after),
        created_at: typeof item.created_at === 'string' ? item.created_at : '',
      };
    });
}

function normalizeAmbiguousPreferences(raw: unknown): AmbiguousPreferenceItem[] | undefined {
  if (!Array.isArray(raw)) return undefined;
  return raw
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map((item) => ({
      key: String(item.key ?? item.preference_key ?? 'preference'),
      value: item.value ?? item.preference_value ?? item.values ?? '',
      score: toOptionalNumber(item.score ?? item.confidence),
    }));
}

export function normalizeContextStats(raw: unknown): ContextStats | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const obj = raw as Record<string, unknown>;
  const maxTokens = toOptionalNumber(obj.max_tokens ?? obj.max_context_tokens);
  const compactedSummary =
    typeof obj.compacted_summary === 'string'
      ? obj.compacted_summary
      : typeof obj.summary_preview === 'string'
        ? obj.summary_preview
        : null;

  return {
    message_count: toOptionalNumber(obj.message_count) ?? 0,
    estimated_tokens: toOptionalNumber(obj.estimated_tokens) ?? 0,
    max_tokens: maxTokens,
    max_context_tokens: toOptionalNumber(obj.max_context_tokens) ?? maxTokens,
    usage_ratio: toOptionalNumber(obj.usage_ratio),
    char_count: toOptionalNumber(obj.char_count ?? obj.active_chars ?? obj.total_chars),
    total_chars: toOptionalNumber(obj.total_chars),
    active_chars: toOptionalNumber(obj.active_chars),
    max_chars: toOptionalNumber(obj.max_chars),
    file_count: toOptionalNumber(obj.file_count),
    has_summary: typeof obj.has_summary === 'boolean' ? obj.has_summary : Boolean(compactedSummary),
    compacted_count: toOptionalNumber(obj.compacted_count),
    compacted_summary: compactedSummary,
    summary_preview: typeof obj.summary_preview === 'string' ? obj.summary_preview : compactedSummary,
    compacted_at: typeof obj.compacted_at === 'string' ? obj.compacted_at : null,
    watermark_zone: normalizeZone(obj.watermark_zone),
    auto_compact_threshold: toOptionalNumber(obj.auto_compact_threshold),
    soft_trim_threshold: toOptionalNumber(obj.soft_trim_threshold),
    anchor: normalizeStructuredAnchor(obj.anchor),
    pinned_workspace_card: normalizePinnedWorkspaceCard(obj.pinned_workspace_card),
    token_economy: normalizeTokenEconomy(obj.token_economy),
    compaction_history: normalizeCompactionHistory(obj.compaction_history),
    ambiguous_preferences: normalizeAmbiguousPreferences(obj.ambiguous_preferences),
  };
}

function safeJsonParse<T>(value: string, fallback: T): T {
  try {
    return JSON.parse(value) as T;
  } catch {
    return fallback;
  }
}

export async function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/health');
}

function unwrapProviderConfig(data: Record<string, unknown>): Record<string, unknown> {
  if (typeof data.provider === 'object' && data.provider !== null) {
    return data.provider as Record<string, unknown>;
  }
  if (typeof data.config === 'object' && data.config !== null) {
    return data.config as Record<string, unknown>;
  }
  return data;
}

export async function getModelSettings(): Promise<ProviderConfig> {
  const data = await request<Record<string, unknown>>('/settings/model');
  const inner = unwrapProviderConfig(data);
  return {
    mode: String(inner.mode ?? inner.provider ?? 'demo'),
    model: String(inner.model ?? 'deepseek-chat'),
    reasoner_model:
      typeof inner.reasoner_model === 'string' ? inner.reasoner_model : 'deepseek-reasoner',
    base_url: String(inner.base_url ?? 'https://api.deepseek.com'),
    has_api_key: Boolean(inner.has_api_key),
    api_key_masked:
      typeof inner.api_key_masked === 'string' ? inner.api_key_masked : undefined,
    vision_enabled:
      typeof inner.vision_enabled === 'boolean' ? inner.vision_enabled : Boolean(inner.vision_enabled),
    vision_base_url:
      typeof inner.vision_base_url === 'string' ? inner.vision_base_url : '',
    vision_model:
      typeof inner.vision_model === 'string' ? inner.vision_model : '',
    has_vision_api_key: Boolean(inner.has_vision_api_key),
    vision_api_key_masked:
      typeof inner.vision_api_key_masked === 'string' ? inner.vision_api_key_masked : undefined,
  };
}

export async function updateModelSettings(payload: ModelSettingsPayload): Promise<ProviderConfig> {
  const data = await request<Record<string, unknown>>('/settings/model', {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
  const inner = unwrapProviderConfig(data);
  return {
    mode: String(inner.mode ?? inner.provider ?? payload.mode ?? 'demo'),
    model: String(inner.model ?? payload.model ?? 'deepseek-chat'),
    reasoner_model:
      typeof inner.reasoner_model === 'string'
        ? inner.reasoner_model
        : payload.reasoner_model ?? 'deepseek-reasoner',
    base_url: String(inner.base_url ?? payload.base_url ?? 'https://api.deepseek.com'),
    has_api_key: Boolean(inner.has_api_key),
    api_key_masked:
      typeof inner.api_key_masked === 'string' ? inner.api_key_masked : undefined,
    vision_enabled:
      typeof inner.vision_enabled === 'boolean'
        ? inner.vision_enabled
        : payload.vision_enabled ?? false,
    vision_base_url:
      typeof inner.vision_base_url === 'string'
        ? inner.vision_base_url
        : payload.vision_base_url ?? '',
    vision_model:
      typeof inner.vision_model === 'string'
        ? inner.vision_model
        : payload.vision_model ?? '',
    has_vision_api_key: Boolean(inner.has_vision_api_key),
    vision_api_key_masked:
      typeof inner.vision_api_key_masked === 'string' ? inner.vision_api_key_masked : undefined,
  };
}

export async function testModelConnection(payload?: ModelSettingsPayload): Promise<ModelTestResult> {
  return request<ModelTestResult>('/settings/model/test', {
    method: 'POST',
    body: JSON.stringify(payload ?? {}),
  });
}

export async function listSessions(): Promise<SessionSummary[]> {
  const data = await request<SessionSummary[] | { sessions?: SessionSummary[]; items?: SessionSummary[] }>(
    '/sessions',
  );
  if (Array.isArray(data)) return data;
  return data.sessions ?? data.items ?? [];
}

export async function createSession(payload?: {
  title?: string;
  artifact_type?: ArtifactType;
  template_id?: string | null;
}): Promise<SessionDetail> {
  const raw = await request<Record<string, unknown>>('/sessions', {
    method: 'POST',
    body: JSON.stringify(payload ?? {}),
  });
  const s = (raw.session ?? raw) as Record<string, unknown>;
  return {
    id: String(s.id ?? s.session_id),
    title: String(s.title ?? '新建对话'),
    artifact_type: (s.artifact_type as string) ?? 'auto',
    template_id: typeof s.template_id === 'string' ? s.template_id : null,
    workspace_name: typeof s.workspace_name === 'string' ? s.workspace_name : null,
    created_at: String(s.created_at ?? new Date().toISOString()),
    updated_at: String(s.updated_at ?? new Date().toISOString()),
    messages: Array.isArray(s.messages)
      ? (s.messages as Record<string, unknown>[]).map(normalizeMessage)
      : [],
    files: Array.isArray(s.files) ? (s.files as UploadedFile[]) : [],
    context_stats: normalizeContextStats(s.context_stats),
  };
}

export async function getSession(sessionId: string): Promise<SessionDetail> {
  const raw = await request<Record<string, unknown>>(`/sessions/${encodeURIComponent(sessionId)}`);
  const s = (raw.session ?? raw) as Record<string, unknown>;
  const messagesRaw = (s.messages ?? raw.messages ?? []) as Record<string, unknown>[];
  const filesRaw = (s.files ?? raw.files ?? []) as UploadedFile[];
  const statsRaw = normalizeContextStats(s.context_stats ?? raw.context_stats);

  return {
    id: String(s.id ?? s.session_id ?? sessionId),
    title: String(s.title ?? '未命名对话'),
    artifact_type: (s.artifact_type as string) ?? 'auto',
    template_id: typeof s.template_id === 'string' ? s.template_id : null,
    workspace_name: typeof s.workspace_name === 'string' ? s.workspace_name : null,
    created_at: String(s.created_at ?? new Date().toISOString()),
    updated_at: String(s.updated_at ?? new Date().toISOString()),
    messages: Array.isArray(messagesRaw) ? messagesRaw.map(normalizeMessage) : [],
    files: Array.isArray(filesRaw) ? filesRaw : [],
    context_stats: statsRaw,
    compacted_summary:
      typeof s.compacted_summary === 'string'
        ? s.compacted_summary
        : statsRaw?.compacted_summary ?? null,
    last_artifact: normalizeArtifact(s.last_artifact ?? raw.last_artifact),
  };
}

export async function updateSession(
  sessionId: string,
  patch: { title?: string; artifact_type?: string; template_id?: string | null },
): Promise<SessionSummary> {
  return request<SessionSummary>(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  });
}

export async function deleteSession(sessionId: string): Promise<void> {
  await request<unknown>(`/sessions/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
  });
}

export async function compactSession(sessionId: string): Promise<{
  ok?: boolean;
  summary?: string;
  context_stats?: ContextStats;
  anchor?: StructuredAnchor | null;
}> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/compact`,
    {
      method: 'POST',
      body: JSON.stringify({}),
    },
  );
  const stats = normalizeContextStats(raw.context_stats);
  const anchor = normalizeStructuredAnchor(raw.anchor ?? stats?.anchor);
  return {
    ok: typeof raw.ok === 'boolean' ? raw.ok : true,
    summary: typeof raw.summary === 'string' ? raw.summary : stats?.compacted_summary ?? undefined,
    context_stats: stats ? { ...stats, anchor: stats.anchor ?? anchor } : undefined,
    anchor,
  };
}

export async function uploadSessionFile(sessionId: string, file: File): Promise<UploadedFile> {
  const form = new FormData();
  form.append('file', file);
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/files`,
    {
      method: 'POST',
      body: form,
    },
  );
  const item = (raw.file ?? raw) as Record<string, unknown>;
  return {
    id: String(item.id ?? crypto.randomUUID()),
    filename: String(item.filename ?? file.name),
    ext: String(item.ext ?? file.name.split('.').pop() ?? ''),
    kind: String(item.kind ?? 'document'),
    size_bytes: Number(item.size_bytes ?? file.size),
    summary: String(item.summary ?? '已解析上传文件'),
    preview_text: typeof item.preview_text === 'string' ? item.preview_text : undefined,
    palette_hint: Array.isArray(item.palette_hint) ? item.palette_hint.map(String) : undefined,
    pptx_theme_hint:
      item.pptx_theme_hint && typeof item.pptx_theme_hint === 'object'
        ? (item.pptx_theme_hint as Record<string, unknown>)
        : null,
    metadata: (item.metadata as Record<string, unknown>) ?? undefined,
    created_at: typeof item.created_at === 'string' ? item.created_at : new Date().toISOString(),
  };
}

export async function getSessionWorkspace(sessionId: string): Promise<WorkspaceOverview> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/workspace`,
  );
  const filesRaw = (raw.files ?? raw.source_files ?? []) as Array<string | WorkspaceFileNode>;
  const files: WorkspaceFileNode[] = filesRaw.map((f) => {
    if (typeof f === 'string') {
      const parts = f.split('/');
      const name = parts[parts.length - 1] || f;
      const ext = name.includes('.') ? name.split('.').pop() : '';
      return { path: f, name, ext };
    }
    return {
      path: f.path || f.name,
      name: f.name || f.path.split('/').pop() || f.path,
      size_bytes: f.size_bytes,
      kind: f.kind,
      ext: f.ext || (f.name?.includes('.') ? f.name.split('.').pop() : ''),
    };
  });

  return {
    workspace_name: String(raw.workspace_name ?? ''),
    artifact_type: typeof raw.artifact_type === 'string' ? raw.artifact_type : undefined,
    files,
    artifact: normalizeArtifact(raw.artifact),
    validation: (raw.validation as Record<string, unknown>) ?? null,
    decision_record: (raw.decision_record as Record<string, unknown>) ?? null,
  };
}

export async function getWorkspaceFileContent(
  sessionId: string,
  filePath: string,
): Promise<{ path: string; content: string; language?: string }> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/workspace/file?path=${encodeURIComponent(filePath)}`,
  );
  return {
    path: String(raw.path ?? filePath),
    content:
      typeof raw.content === 'string'
        ? raw.content
        : typeof raw.text === 'string'
          ? raw.text
          : JSON.stringify(raw, null, 2),
    language: typeof raw.language === 'string' ? raw.language : undefined,
  };
}

export async function listTemplates(artifactType?: ConcreteArtifactType): Promise<StudioTemplate[]> {
  const query = artifactType ? `?artifact_type=${encodeURIComponent(artifactType)}` : '';
  const data = await request<StudioTemplate[] | { templates?: StudioTemplate[]; items?: StudioTemplate[] }>(
    `/templates${query}`,
  );
  const arr = Array.isArray(data) ? data : data.templates ?? data.items ?? [];
  return arr.map((t) => ({
    ...t,
    is_custom: Boolean(t.is_custom ?? t.custom ?? (t.builtin === false)),
    palette: t.palette ?? t.theme ?? {},
  }));
}

export async function saveTemplateFromSession(payload: {
  session_id: string;
  name: string;
  description?: string;
  scenario?: string;
  tags?: string[];
}): Promise<StudioTemplate> {
  const raw = await request<Record<string, unknown>>('/templates/save-from-session', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  const t = (raw.template ?? raw) as unknown as StudioTemplate;
  return {
    ...t,
    is_custom: true,
    palette: t.palette ?? t.theme ?? {},
  };
}

export async function deleteTemplate(templateId: string): Promise<void> {
  await request<unknown>(`/templates/${encodeURIComponent(templateId)}`, {
    method: 'DELETE',
  });
}

export async function getMemoryOverview(params?: {
  artifact_type?: string;
  scenario?: string;
}): Promise<MemoryOverview> {
  const qs = new URLSearchParams();
  if (params?.artifact_type) qs.set('artifact_type', params.artifact_type);
  if (params?.scenario) qs.set('scenario', params.scenario);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  const raw = await request<Record<string, unknown>>(`/memory${suffix}`);

  const rawPrefs = (raw.preferences ?? raw.active_preferences ?? []) as Record<string, unknown>[];
  const preferences: MemoryPreferenceItem[] = Array.isArray(rawPrefs)
    ? rawPrefs.map((p, idx) => ({
        event_id: String(p.event_id ?? p.id ?? `pref-${idx}`),
        key: String(p.key ?? p.preference_key ?? 'style'),
        value: String(p.value ?? p.preference_value ?? ''),
        polarity: String(p.polarity ?? 'prefer'),
        score: typeof p.score === 'number' ? p.score : undefined,
        confidence: typeof p.confidence === 'number' ? p.confidence : undefined,
        scope: typeof p.scope === 'string' ? p.scope : undefined,
        artifact_type: typeof p.artifact_type === 'string' ? p.artifact_type : null,
        scenario: typeof p.scenario === 'string' ? p.scenario : null,
        source: typeof p.source === 'string' ? p.source : undefined,
        note: typeof p.note === 'string' ? p.note : undefined,
        created_at: typeof p.created_at === 'string' ? p.created_at : typeof p.timestamp === 'string' ? p.timestamp : undefined,
      }))
    : [];

  const rawDeliveries = (raw.deliveries ?? raw.delivery_index ?? []) as DeliveryRecord[];

  return {
    preferences,
    deliveries: Array.isArray(rawDeliveries) ? rawDeliveries : [],
    active_events: Array.isArray(raw.active_events)
      ? (raw.active_events as Record<string, unknown>[])
      : undefined,
    profile_md: typeof raw.profile_md === 'string' ? raw.profile_md : undefined,
  };
}

export async function addMemoryPreference(payload: {
  key: string;
  value: string;
  polarity: 'prefer' | 'avoid' | string;
  artifact_type?: string;
  scenario?: string;
  note?: string;
  source?: string;
}): Promise<unknown> {
  return request('/memory/preference', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function retractMemoryEvent(eventId: string): Promise<unknown> {
  return request(`/memory/retract/${encodeURIComponent(eventId)}`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
}

async function consumeSSEStream(
  res: Response,
  onEvent: (event: SSEEvent) => void,
  errorPrefix = '连接失败',
): Promise<void> {
  if (!res.ok) {
    let msg = `${errorPrefix} (${res.status})`;
    try {
      const errData = await res.json();
      msg = errData.detail || errData.message || msg;
    } catch {
      const txt = await res.text().catch(() => '');
      if (txt) msg = txt.slice(0, 200);
    }
    throw new Error(msg);
  }

  if (!res.body) {
    throw new Error('后端未返回 SSE 流');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const dispatchFrame = (frame: string) => {
    const lines = frame.split(/\r?\n/);
    let eventName = 'message';
    const dataLines: string[] = [];

    for (const line of lines) {
      if (!line || line.startsWith(':')) continue;
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart());
      }
    }

    if (dataLines.length === 0) return;
    const rawData = dataLines.join('\n');
    if (rawData === '[DONE]') return;

    let parsed: Record<string, unknown>;
    try {
      const j = JSON.parse(rawData);
      parsed = typeof j === 'object' && j !== null ? (j as Record<string, unknown>) : { value: j };
    } catch {
      parsed = { delta: rawData };
    }

    const type = (eventName !== 'message' ? eventName : String(parsed.type ?? 'token')) as SSEEventType;
    if (type === 'context_compacted') {
      const normalized = normalizeContextCompacted(parsed);
      onEvent({
        type,
        data: (normalized ? { ...parsed, ...normalized } : parsed) as Record<string, unknown>,
      });
      return;
    }
    if (type === 'visual_review') {
      const normalized = normalizeVisualReview(parsed);
      onEvent({
        type,
        data: (normalized ? { ...parsed, ...normalized } : parsed) as Record<string, unknown>,
      });
      return;
    }
    if (type === 'approval_required') {
      const normalized = normalizeApprovalRequired(parsed);
      onEvent({
        type,
        data: (normalized ? { ...parsed, ...normalized } : parsed) as Record<string, unknown>,
      });
      return;
    }
    onEvent({ type, data: parsed });
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      if (buffer.trim()) {
        dispatchFrame(buffer);
      }
      break;
    }

    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? '';
    for (const part of parts) {
      if (part.trim()) {
        dispatchFrame(part);
      }
    }
  }
}

export async function streamChat(
  sessionId: string,
  payload: {
    message: string;
    artifact_type: ArtifactType;
    template_id: string | null;
    use_reasoner: boolean;
    enable_visual_critic?: boolean;
    require_outline_approval?: boolean;
    pinned_target?: PinnedTarget | null;
  },
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/sessions/${encodeURIComponent(sessionId)}/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
    signal,
  });

  await consumeSSEStream(res, onEvent, '发送失败');
}

export async function resumeRun(
  sessionId: string,
  runId: string,
  payload: {
    approved: boolean;
    edited_outline?: OutlinePreview;
    feedback?: string;
  },
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(
    `${API_BASE}/sessions/${encodeURIComponent(sessionId)}/runs/${encodeURIComponent(runId)}/resume`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
      signal,
    },
  );

  await consumeSSEStream(res, onEvent, '恢复执行失败');
}

export async function getActiveRun(sessionId: string): Promise<ActiveRunResponse> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/active-run`,
  );
  const arRaw = raw.active_run;
  if (!arRaw || typeof arRaw !== 'object') {
    return { active_run: null };
  }
  const obj = arRaw as Record<string, unknown>;
  const rawStatus = String(obj.status ?? 'completed');
  const status: ActiveRunInfo['status'] =
    rawStatus === 'running' ||
    rawStatus === 'awaiting_approval' ||
    rawStatus === 'completed' ||
    rawStatus === 'error'
      ? rawStatus
      : 'completed';
  const checkpoint = normalizeApprovalRequired(obj.checkpoint);
  return {
    active_run: {
      run_id: String(obj.run_id ?? ''),
      status,
      last_seq: toOptionalNumber(obj.last_seq) ?? 0,
      checkpoint: checkpoint
        ? {
            ...checkpoint,
            run_id: checkpoint.run_id || String(obj.run_id ?? ''),
          }
        : null,
    },
  };
}

export async function subscribeRunEvents(
  runId: string,
  afterSeq: number,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(
    `${API_BASE}/runs/${encodeURIComponent(runId)}/events?after_seq=${encodeURIComponent(String(afterSeq))}`,
    {
      method: 'GET',
      headers: {
        Accept: 'text/event-stream',
      },
      signal,
    },
  );

  await consumeSSEStream(res, onEvent, '断线重连失败');
}

function normalizeVersionSummary(raw: Record<string, unknown>): ArtifactVersionSummary {
  return {
    version: toOptionalNumber(raw.version) ?? 1,
    created_at: typeof raw.created_at === 'string' ? raw.created_at : '',
    artifact_type: String(raw.artifact_type ?? 'pptx'),
    title: String(raw.title ?? '未命名产物'),
    template_id: typeof raw.template_id === 'string' ? raw.template_id : null,
    summary: String(raw.summary ?? ''),
    qa_status: typeof raw.qa_status === 'string' ? raw.qa_status : undefined,
    sha256: typeof raw.sha256 === 'string' ? raw.sha256 : undefined,
    is_current: typeof raw.is_current === 'boolean' ? raw.is_current : undefined,
  };
}

export async function getSessionVersions(sessionId: string): Promise<ArtifactVersionSummary[]> {
  const raw = await request<
    ArtifactVersionSummary[] | { versions?: Record<string, unknown>[] }
  >(`/sessions/${encodeURIComponent(sessionId)}/versions`);
  const list = Array.isArray(raw) ? raw : raw.versions ?? [];
  return list
    .filter((item): item is Record<string, unknown> => Boolean(item && typeof item === 'object'))
    .map(normalizeVersionSummary);
}

export async function getVersionDiff(
  sessionId: string,
  fromV: number,
  toV: number,
): Promise<ArtifactVersionDiff> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/versions/diff?from_v=${encodeURIComponent(String(fromV))}&to_v=${encodeURIComponent(String(toV))}`,
  );
  const rawChanges = Array.isArray(raw.changes) ? raw.changes : [];
  const changes: VersionDiffChange[] = rawChanges
    .filter((c): c is Record<string, unknown> => Boolean(c && typeof c === 'object'))
    .map((c) => {
      const k = String(c.kind ?? 'modified');
      const kind: VersionDiffChange['kind'] =
        k === 'added' ? 'added' : k === 'removed' ? 'removed' : 'modified';
      return {
        kind,
        target: String(c.target ?? ''),
        detail: String(c.detail ?? ''),
      };
    });

  return {
    from_version: toOptionalNumber(raw.from_version) ?? fromV,
    to_version: toOptionalNumber(raw.to_version) ?? toV,
    artifact_type: String(raw.artifact_type ?? 'pptx'),
    changes,
    unified_diff: typeof raw.unified_diff === 'string' ? raw.unified_diff : '',
  };
}

export async function rollbackVersion(
  sessionId: string,
  version: number,
): Promise<ArtifactRollbackResponse> {
  const raw = await request<Record<string, unknown>>(
    `/sessions/${encodeURIComponent(sessionId)}/versions/${encodeURIComponent(String(version))}/rollback`,
    {
      method: 'POST',
      body: JSON.stringify({}),
    },
  );
  const artifact = normalizeArtifact(raw.artifact);
  if (!artifact) {
    throw new Error('回滚成功但未返回有效产物信息');
  }
  const rawVersions = Array.isArray(raw.versions) ? (raw.versions as Record<string, unknown>[]) : [];
  return {
    ok: raw.ok !== false,
    restored_from: toOptionalNumber(raw.restored_from) ?? version,
    new_version: toOptionalNumber(raw.new_version) ?? version + 1,
    artifact,
    versions: rawVersions
      .filter((v): v is Record<string, unknown> => Boolean(v && typeof v === 'object'))
      .map(normalizeVersionSummary),
  };
}

export async function cancelRun(runId: string): Promise<CancelRunResponse> {
  const raw = await request<Record<string, unknown>>(`/runs/${encodeURIComponent(runId)}/cancel`, {
    method: 'POST',
    body: JSON.stringify({}),
  });
  return {
    ok: raw.ok !== false,
    run_id: String(raw.run_id ?? runId),
    status: String(raw.status ?? 'cancelled'),
  };
}

export async function createTemplateFromFile(payload: {
  session_id: string;
  filename: string;
  name: string;
  description?: string;
}): Promise<StudioTemplate> {
  const raw = await request<Record<string, unknown>>('/templates/from-file', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  const t = (raw.template ?? raw) as unknown as StudioTemplate;
  return { ...t, is_custom: true, palette: t.palette ?? t.theme ?? {} };
}
