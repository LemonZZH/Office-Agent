export type ArtifactType = 'auto' | 'pptx' | 'docx' | 'xlsx';
export type ConcreteArtifactType = 'pptx' | 'docx' | 'xlsx';

export interface ProviderConfig {
  mode: 'deepseek' | 'openai_compatible' | 'demo' | 'auto' | string;
  model: string;
  reasoner_model?: string;
  base_url: string;
  has_api_key: boolean;
  api_key_masked?: string;
  vision_enabled?: boolean;
  vision_base_url?: string;
  vision_model?: string;
  has_vision_api_key?: boolean;
  vision_api_key_masked?: string;
}

export interface DoctorCheckItem {
  name: string;
  ok: boolean;
  detail?: string;
}

export interface DoctorStatus {
  build_ready: boolean;
  render_ready: boolean;
  missing: string[];
  checks?: Record<string, boolean | { ok: boolean; detail?: string }> | DoctorCheckItem[];
}

export interface HealthResponse {
  ok: boolean;
  version: string;
  provider: ProviderConfig;
  doctor: DoctorStatus;
}

export interface ModelSettingsPayload {
  mode?: string;
  provider?: string;
  model?: string;
  reasoner_model?: string;
  base_url?: string;
  api_key?: string;
  vision_enabled?: boolean;
  vision_base_url?: string;
  vision_api_key?: string;
  vision_model?: string;
}

export interface ModelTestResult {
  ok: boolean;
  message: string;
  model?: string;
  provider?: string;
  latency_ms?: number;
  detail?: string;
}

export interface TemplatePalette {
  bg?: string;
  surface?: string;
  primary?: string;
  accent?: string;
  text?: string;
  muted?: string;
  line?: string;
  series?: string[];
  background_style?: string;
  font?: string;
  font_display?: string;
  motif?: string;
  // DOCX / XLSX tokens
  table_header_bg?: string;
  table_header_text?: string;
  table_stripe_bg?: string;
  callout_bg?: string;
  callout_border?: string;
  header_bg?: string;
  header_text?: string;
  accent_bg?: string;
  zebra_bg?: string;
  kpi_bg?: string;
  table_style?: string;
}

export interface StudioTemplate {
  id: string;
  name: string;
  artifact_type: ConcreteArtifactType;
  description?: string;
  scenario?: string;
  tags?: string[];
  is_custom?: boolean;
  custom?: boolean;
  builtin?: boolean;
  palette?: TemplatePalette;
  theme?: TemplatePalette;
  layout_highlights?: string[];
  sections?: string[];
  sheets?: string[];
  created_at?: string;
}

export interface UploadedFile {
  id: string;
  filename: string;
  ext: string;
  kind: string;
  size_bytes: number;
  summary: string;
  preview_text?: string;
  palette_hint?: string[];
  pptx_theme_hint?: Record<string, unknown> | null;
  metadata?: Record<string, unknown>;
  created_at?: string;
}

export interface PlanStep {
  id: string;
  title: string;
  status: 'pending' | 'in_progress' | 'running' | 'done' | 'completed' | 'error' | 'failed';
  detail?: string;
}

export interface ToolCallTrace {
  tool_call_id: string;
  name: string;
  label?: string;
  arguments?: Record<string, unknown> | string;
  status: 'running' | 'done' | 'error';
  ok?: boolean;
  summary?: string;
  duration_ms?: number;
  output?: unknown;
}

export interface OutlineItem {
  index: number;
  title: string;
  summary?: string;
  layout?: string;
  points?: string[];
}

export interface OutlinePreview {
  title: string;
  artifact_type: ConcreteArtifactType | string;
  template_name?: string;
  items: OutlineItem[];
}

export interface ArtifactProgress {
  stage: string;
  label: string;
  percent: number;
}

export interface SheetPreview {
  name: string;
  columns?: string[];
  rows: (string | number | boolean | null)[][];
  row_count?: number;
  formula_count?: number;
  formulas?: Array<{ cell: string; formula: string; value?: unknown }>;
}

export interface ArtifactPayload {
  workspace_name: string;
  artifact_type: ConcreteArtifactType;
  filename: string;
  download_url: string;
  preview_urls: string[];
  page_count: number;
  qa_status: string;
  validation?: Record<string, unknown> | null;
  sheets?: SheetPreview[];
  source_files?: string[];
  doc_summary?: {
    headings?: string[];
    table_count?: number;
    has_toc?: boolean;
    word_count?: number;
  };
}

export interface MemorySuggestion {
  id: string;
  key: string;
  value: string;
  label: string;
  reason?: string;
  polarity: 'prefer' | 'avoid' | string;
  artifact_type?: string;
  scenario?: string;
  status?: 'pending' | 'saved' | 'dismissed';
}

export interface StructuredAnchor {
  goal_and_audience?: string;
  locked_constraints?: string[];
  artifact_state?: string;
  verified_facts?: string[];
  pending_decisions?: string[];
  rejected_directions?: string[];
}

export interface ContextCompactedEvent {
  trigger: 'auto' | 'manual';
  zone: 'green' | 'yellow' | 'red';
  compacted_count: number;
  kept_count: number;
  tokens_before: number;
  tokens_after: number;
  tokens_saved: number;
  anchor?: StructuredAnchor | null;
}

export interface PinnedWorkspaceCard {
  artifact_type?: string | null;
  title?: string;
  template_id?: string | null;
  item_count?: number;
  items_preview?: string[];
  qa_status?: string | null;
}

export interface TokenEconomyBudgetBreakdown {
  system_static?: number;
  workspace_memory?: number;
  compacted_anchor?: number;
  recent_turns?: number;
}

export interface TokenEconomyStats {
  prompt_tokens_total?: number;
  completion_tokens_total?: number;
  cache_hit_tokens_total?: number;
  cache_hit_rate?: number; // 0..1
  tokens_saved_by_compaction?: number;
  tokens_saved_by_pruning?: number;
  budget_breakdown?: TokenEconomyBudgetBreakdown;
}

export interface CompactionLogEntry {
  id?: string | number;
  trigger: 'auto' | 'manual';
  compacted_count: number;
  tokens_before: number;
  tokens_after: number;
  tokens_saved: number;
  created_at: string;
}

export interface AmbiguousPreferenceItem {
  key: string;
  value: unknown;
  score?: number;
}

export interface ContextStats {
  message_count: number;
  estimated_tokens: number;
  max_tokens?: number;
  max_context_tokens?: number;
  usage_ratio?: number;
  char_count?: number;
  total_chars?: number;
  active_chars?: number;
  max_chars?: number;
  file_count?: number;
  has_summary?: boolean;
  compacted_count?: number;
  compacted_summary?: string | null;
  summary_preview?: string | null;
  compacted_at?: string | null;
  watermark_zone?: 'green' | 'yellow' | 'red';
  auto_compact_threshold?: number;
  soft_trim_threshold?: number;
  anchor?: StructuredAnchor | null;
  pinned_workspace_card?: PinnedWorkspaceCard | null;
  token_economy?: TokenEconomyStats | null;
  compaction_history?: CompactionLogEntry[];
  ambiguous_preferences?: AmbiguousPreferenceItem[];
}

export interface VisualReviewIssue {
  page: number;
  severity: 'high' | 'medium' | 'low';
  category: string;
  description: string;
  suggested_action?: string;
}

export interface VisualReviewEvent {
  status: 'passed' | 'revise' | 'skipped';
  verdict: 'pass' | 'revise';
  mode: 'vlm' | 'heuristic';
  reviewer_model: string;
  score: number;
  pages_reviewed: number;
  summary: string;
  issues: VisualReviewIssue[];
}

export interface ApprovalRequiredEvent {
  run_id: string;
  checkpoint_id?: string;
  checkpoint_type: 'outline_approval';
  artifact_type: string;
  outline: OutlinePreview;
  message?: string;
}

export interface ActiveRunInfo {
  run_id: string;
  status: 'running' | 'awaiting_approval' | 'completed' | 'error';
  last_seq: number;
  checkpoint?: ApprovalRequiredEvent | null;
}

export interface ActiveRunResponse {
  active_run: ActiveRunInfo | null;
}

export interface ArtifactVersionSummary {
  version: number;
  created_at: string;
  artifact_type: string;
  title: string;
  template_id?: string | null;
  summary: string;
  qa_status?: string;
  sha256?: string;
  is_current?: boolean;
}

export interface VersionDiffChange {
  kind: 'added' | 'removed' | 'modified';
  target: string;
  detail: string;
}

export interface ArtifactVersionDiff {
  from_version: number;
  to_version: number;
  artifact_type: string;
  changes: VersionDiffChange[];
  unified_diff: string;
}

export interface ArtifactRollbackResponse {
  ok: boolean;
  restored_from: number;
  new_version: number;
  artifact: ArtifactPayload;
  versions: ArtifactVersionSummary[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  // User metadata
  artifact_type?: ArtifactType;
  template_id?: string | null;
  template_name?: string | null;
  attached_files?: Array<{ filename: string; kind?: string; summary?: string }>;
  // Assistant rich live state
  run_id?: string;
  streaming?: boolean;
  model?: string;
  provider?: string;
  memory_applied?: string[];
  context_compacted?: ContextCompactedEvent | null;
  thinking?: string;
  plan?: PlanStep[];
  tools?: ToolCallTrace[];
  outline?: OutlinePreview | null;
  approval_required?: ApprovalRequiredEvent | null;
  approval_status?: 'pending' | 'submitting' | 'approved' | 'cancelled';
  progress?: ArtifactProgress | null;
  visual_review?: VisualReviewEvent | null;
  artifact?: ArtifactPayload | null;
  memory_suggestions?: MemorySuggestion[];
  duration_ms?: number;
  error?: string | null;
}

export interface SessionSummary {
  id: string;
  title: string;
  artifact_type?: ConcreteArtifactType | 'auto' | string | null;
  template_id?: string | null;
  workspace_name?: string | null;
  message_count?: number;
  file_count?: number;
  updated_at: string;
  created_at: string;
  last_artifact?: ArtifactPayload | null;
}

export interface SessionDetail extends SessionSummary {
  messages: ChatMessage[];
  files: UploadedFile[];
  context_stats?: ContextStats;
  compacted_summary?: string | null;
}

export interface WorkspaceFileNode {
  path: string;
  name: string;
  size_bytes?: number;
  kind?: string;
  ext?: string;
}

export interface WorkspaceOverview {
  workspace_name: string;
  artifact_type?: ConcreteArtifactType | string;
  files: WorkspaceFileNode[];
  artifact?: ArtifactPayload | null;
  validation?: Record<string, unknown> | null;
  decision_record?: Record<string, unknown> | null;
}

export interface MemoryPreferenceItem {
  event_id: string;
  key: string;
  value: string;
  polarity: 'prefer' | 'avoid' | string;
  score?: number;
  confidence?: number;
  scope?: string;
  artifact_type?: string | null;
  scenario?: string | null;
  source?: string;
  note?: string;
  created_at?: string;
}

export interface DeliveryRecord {
  id?: string;
  event_id?: string;
  title?: string;
  filename?: string;
  artifact_type?: string;
  workspace_name?: string;
  template_id?: string;
  scenario?: string;
  created_at?: string;
  timestamp?: string;
  qa_status?: string;
}

export interface MemoryOverview {
  preferences: MemoryPreferenceItem[];
  deliveries: DeliveryRecord[];
  active_events?: Record<string, unknown>[];
  profile_md?: string;
}

export type SSEEventType =
  | 'run_start'
  | 'context_compacted'
  | 'thinking'
  | 'plan'
  | 'tool_start'
  | 'tool_result'
  | 'outline_preview'
  | 'approval_required'
  | 'artifact_progress'
  | 'artifact_ready'
  | 'visual_review'
  | 'memory_suggestion'
  | 'token'
  | 'run_cancelled'
  | 'run_complete'
  | 'error';

export interface SSEEvent {
  type: SSEEventType;
  data: Record<string, unknown>;
}

export interface PinnedTarget {
  kind: 'slide' | 'section' | 'sheet';
  index?: number;
  name?: string;
  label: string;
}

export interface CancelRunResponse {
  ok: boolean;
  run_id: string;
  status: string;
}
