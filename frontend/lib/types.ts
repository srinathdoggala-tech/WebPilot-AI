export type TaskStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';

export type SourceStatus = 'visited' | 'content_extracted' | 'verified';

export type PersistenceMode = 'in_memory_temporary' | 'sqlite_persistent' | 'postgres_persistent';

export interface Finding {
  title: string;
  description: string;
  relevant_url: string;
  source_status: SourceStatus;
  evidence_excerpt: string | null;
}

export interface Source {
  title: string | null;
  url: string;
  domain: string;
  status: SourceStatus;
  evidence_excerpt: string | null;
}

export interface ExecutionMetadata {
  duration_ms: number | null;
  steps_completed: number;
  model: string | null;
  executed_at: string | null;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  model_requests: number;
  cost_usd: number | null;
  navigations_confirmed: number;
  navigation_errors: Record<string, number>;
  unverified_findings_dropped: number;
  unverified_sources_dropped: number;
}

export interface ResearchResult {
  summary: string;
  findings: Finding[];
  sources: Source[];
  execution_metadata: ExecutionMetadata;
}

export interface TaskError {
  error_code: string;
  message: string;
}

export interface TaskResponse {
  task_id: string;
  task: string;
  status: TaskStatus;
  allowed_domains: string[];
  policy_mode: 'read_only';
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
  duration_ms: number | null;
  current_step: string | null;
  steps_completed: number;
  max_steps: number;
  timeout_seconds: number;
  result: ResearchResult | null;
  error: TaskError | null;
  execution_metadata: ExecutionMetadata | null;
  persistence_mode: PersistenceMode;
}

export interface TaskListResponse {
  tasks: TaskResponse[];
  total: number;
  limit: number;
  offset: number;
  status_filter: TaskStatus | null;
}

export interface SystemStatusResponse {
  status: 'ok' | 'degraded';
  service: string;
  version: string;
  environment: string;
  execution_mode: 'read_only_background' | 'read_only_queued';
  persistence_mode: PersistenceMode;
  database_connected: boolean;
  worker_enabled: boolean;
  browser_mode: 'chromium' | 'cloud';
  llm_configured: boolean;
  max_concurrent_tasks: number;
  max_queued_tasks: number;
  active_tasks: number;
  total_tasks: number;
  default_allowed_domains: string[];
}

export interface ScenarioEvaluation {
  scenario_id: string;
  title: string;
  mode: 'deterministic_mocked' | 'live_browser';
  status: 'passed' | 'failed' | 'skipped';
  task_status: string | null;
  allowed_domains: string[];
  duration_ms: number | null;
  steps_completed: number | null;
  navigations_confirmed: number | null;
  navigation_errors: Record<string, number>;
  input_tokens: number | null;
  output_tokens: number | null;
  cache_read_tokens: number | null;
  model_requests: number | null;
  cost_usd: number | null;
  verified_findings: number | null;
  unverified_findings_dropped: number | null;
  sources_by_status: Record<string, number>;
  unverified_sources_dropped: number | null;
  notes: string;
}

export interface LifecycleCheckResult {
  check_name: string;
  status: 'passed' | 'failed' | 'skipped';
  detail: string;
}

export interface EvaluationReport {
  generated_at: string;
  execution_mode: 'deterministic_mocked' | 'live_browser' | 'live_skipped_missing_credentials';
  model: string | null;
  browser_mode: string | null;
  scenarios: ScenarioEvaluation[];
  lifecycle_checks: LifecycleCheckResult[];
  limitations: string[];
}

export interface TaskCreatePayload {
  task: string;
  allowed_domains?: string[];
  max_steps?: number;
  timeout_seconds?: number;
}
