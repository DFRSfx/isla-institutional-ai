export type UserRole = "admin" | "direction" | "faculty" | "student";
export type ModelTier = "fast" | "balanced" | "accurate" | "cloud";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  researcher_id: string | null;
  permissions: string[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface SourceCitation {
  source_type: string;
  label: string;
  endpoint_or_filename: string;
  snapshot_id: string;
  version: string;
  content_hash: string;
  record_count: number;
  synced_at: string;
}

export interface ReportBundle {
  report_id: string;
  title: string;
  reproducibility_id: string;
  pdf_url: string;
  excel_url: string;
  pdf_size_bytes: number;
  excel_size_bytes: number;
  created_at?: string;
  scope?: Record<string, unknown>;
}

export interface AnnualPoint {
  year: number;
  publications: number;
  scopus: number;
  wos: number;
  indexed_scopus_or_wos: number;
  q1: number;
  q2: number;
  q3: number;
  q4: number;
  citations: number;
  open_access: number;
}

export interface AnalyticsSummary {
  kpis: {
    publications: number;
    scopus: number;
    scopus_pct: number;
    wos: number;
    wos_pct: number;
    indexed_scopus_or_wos: number;
    indexed_pct: number;
    q1: number;
    q2: number;
    q3: number;
    q4: number;
    citations: number;
    avg_citations: number;
    open_access: number;
    open_access_pct: number;
    scoped_researchers_count: number;
  };
  annual_evolution: AnnualPoint[];
  top_researchers?: Array<{
    researcher_id: string;
    name: string;
    school_code: string | null;
    publications: number;
    scopus: number;
    wos: number;
    q1: number;
    citations: number;
  }>;
  year_comparison?: {
    year_a: number;
    year_b: number;
    deltas: Record<string, { year_a: number; year_b: number; delta: number; delta_pct: number }>;
  } | null;
  reproducibility_id: string;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  needs_clarification: boolean;
  plan: string[];
  tool_calls: Array<Record<string, unknown>>;
  sources: SourceCitation[];
  report_bundle: ReportBundle | null;
  analytics_summary: AnalyticsSummary | null;
}

export interface ConversationItem {
  id: string;
  title: string;
  is_pinned: boolean;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  sources_json: SourceCitation[];
  tool_calls_json: Array<Record<string, unknown>>;
  created_at: string;
  // Campos enriquecidos em memória durante a sessão ativa
  plan?: string[];
  report_bundle?: ReportBundle | null;
  analytics_summary?: AnalyticsSummary | null;
  needs_clarification?: boolean;
  elapsed_seconds?: number;
  thinking_text?: string | null;
  feedback_rating?: "up" | "down" | null;
  feedback_reason?: string | null;
  feedback_at?: string | null;
}

export interface SourcesSummary {
  portal_version: string | null;
  portal_record_count: number;
  portal_synced_at: string | null;
  excel_version: string | null;
  excel_record_count: number;
  excel_synced_at: string | null;
  coverage_note: string;
}

export interface DataQualityReport {
  generated_at: string;
  reference_year: number;
  portal_version: string | null;
  portal_synced_at: string | null;
  total_active_publications: number;
  future_dated_publications: number;
  missing_quartile_count: number;
  missing_quartile_pct: number;
  phd_teachers_missing_scopus_total: number;
  phd_teachers_missing_scopus_by_school: Record<string, number>;
  total_students: number;
  students_with_linked_publications: number;
  pending_author_matches: number;
}

export interface ProductionMetrics {
  started_at: string;
  llm_provider: string;
  llm_model: string;
  external_endpoint: boolean;
  total_requests: number;
  error_count: number;
  error_rate_pct: number;
  fallback_count: number;
  fallback_rate_pct: number;
  audit_fallbacks_total: number;
  domain_gate_blocked: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  tokens_in_est: number;
  tokens_out_est: number;
  cost_usd_est: number;
  monthly_cost_cap_usd: number;
  budget_used_pct: number;
  budget_exceeded: boolean;
  ollama: {
    status: string;
    latency_ms: number;
    models_count?: number;
    error?: string;
  };
}

export interface FeedbackSummary {
  total: number;
  up: number;
  down: number;
  recent_negative: Array<{
    message_id: string;
    conversation_id: string;
    reason: string | null;
    feedback_at: string | null;
    answer_preview: string;
  }>;
}

export interface SourceSnapshot {
  id: string;
  source_type: string;
  source_version: string | null;
  endpoint_or_filename: string;
  content_hash: string;
  record_count: number;
  records_created: number;
  records_updated: number;
  records_unchanged: number;
  records_removed: number;
  cache_ttl_minutes: number | null;
  forced_nocache: boolean;
  diff_summary: Record<string, unknown>;
  synced_at: string;
}

export interface ExcelPreviewResponse {
  filename: string;
  file_sha256: string;
  sheet_names: string[];
  selected_sheet: string;
  detected_headers: string[];
  column_mapping: Record<string, string>;
  inferred_types: Record<string, string>;
  total_rows: number;
  with_ciencia_vitae_id: number;
  distinct_ciencia_vitae_ids: number;
  duplicates: Array<{ field: string; value: string; rows: number[] }>;
  warnings: Array<{ row: number; code: string; message: string }>;
  errors: Array<{ row: number; code: string; message: string }>;
  unconfirmed_code_distributions: Record<string, Record<string, number>>;
  sample_rows: Array<Record<string, unknown>>;
}

export interface ExcelImportRecord {
  id: string;
  filename: string;
  file_sha256: string;
  sheet_names: string[];
  selected_sheet: string;
  total_rows: number;
  imported_rows: number;
  created_rows: number;
  updated_rows: number;
  duplicate_count: number;
  warning_count: number;
  error_count: number;
  status: string;
  imported_at: string;
}

export interface AuditLogItem {
  id: string;
  user_id: string | null;
  user_role: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  status: string;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface PendingAuthorMatchCandidate {
  id: string;
  name: string;
  ciencia_vitae_id: string | null;
  email: string | null;
  school_code: string | null;
}

export interface PendingAuthorMatch {
  authorship_id: string;
  publication_id: string;
  publication_title: string;
  publication_year: number | null;
  raw_name: string | null;
  raw_ciencia_vitae_id: string | null;
  raw_email: string | null;
  match_method: string;
  match_confidence: string;
  current_researcher_id: string | null;
  candidates: PendingAuthorMatchCandidate[];
}
