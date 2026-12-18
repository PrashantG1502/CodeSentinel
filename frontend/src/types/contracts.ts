/**
 * Shared TypeScript API contracts matching codesentinel_contracts (Phase 1).
 */

export type JobStatus =
  | "queued"
  | "claimed"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "timed_out";

export type TestOutcome =
  | "passed"
  | "failed"
  | "error"
  | "not_run"
  | "unverified";

export type FindingSeverity = "info" | "low" | "medium" | "high" | "critical";

export const TERMINAL_JOB_STATUSES: ReadonlySet<JobStatus> = new Set([
  "completed",
  "failed",
  "cancelled",
  "timed_out",
]);

export const SUPPORTED_CHECK_NAMES = [
  "pytest",
  "ruff",
  "unittest",
  "npm_test",
  "tsc",
  "go_test",
] as const;

export type SupportedCheckName = (typeof SUPPORTED_CHECK_NAMES)[number];

export interface HealthResponse {
  status: string;
  database: string;
}

export interface RunCreateRequest {
  repo_url: string;
  commit_sha: string;
  branch?: string | null;
  checks_requested?: string[];
  timeout_seconds?: number;
  workspace_id?: string | null;
  idempotency_key?: string | null;
}

export interface RunCreateResponse {
  run_id: string;
  commit_sha: string;
  job_status: JobStatus;
  test_outcome: TestOutcome;
  created_at: string;
}

export interface RunStatusResponse {
  run_id: string;
  repo_url: string;
  commit_sha: string;
  branch: string | null;
  job_status: JobStatus;
  test_outcome: TestOutcome;
  runner_id: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  claimed_at: string | null;
  started_at: string | null;
  last_heartbeat_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface TestCheck {
  name: string;
  outcome: TestOutcome;
  duration_ms: number | null;
  message: string | null;
}

export interface Finding {
  finding_id: string | null;
  rule_id: string;
  severity: FindingSeverity;
  title: string;
  message: string;
  file_path: string;
  line: number | null;
  column: number | null;
  snippet: string | null;
  suggestion: string | null;
  category: string | null;
}

export interface RunMetrics {
  duration_ms: number;
  checks_total: number;
  checks_passed: number;
  checks_failed: number;
  checks_error: number;
  findings_count: number;
}

export interface RunResultsResponse {
  run_id: string;
  commit_sha: string;
  job_status: JobStatus;
  test_outcome: TestOutcome;
  summary: string | null;
  checks: TestCheck[];
  findings: Finding[];
  logs_excerpt: string | null;
  logs_truncated: boolean;
  metrics: RunMetrics | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface RunCancelResponse {
  run_id: string;
  commit_sha: string;
  job_status: JobStatus;
  test_outcome: TestOutcome;
  cancelled_at: string;
}

export interface ApiErrorDetail {
  field?: string;
  issue?: string;
  type?: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    request_id?: string;
  };
}

export type FindingStatus = "open" | "accepted" | "dismissed" | "fixed";

export interface RunListResponse {
  items: RunStatusResponse[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface PersistedFinding extends Finding {
  id: string;
  finding_id: string;
  run_id: string;
  status: FindingStatus;
  source: "runner" | "ai" | string;
  is_ai_generated: boolean;
  verified_fact: boolean;
  resolution_note: string | null;
  resolved_by_user_id: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RunFindingsListResponse {
  run_id: string;
  items: PersistedFinding[];
  total: number;
}

export interface FindingUpdateRequest {
  status: FindingStatus;
  resolution_note?: string | null;
}

export interface VerifiedFact {
  source: "check" | "finding" | "log";
  summary: string;
  evidence: string;
  file_path: string | null;
  line: number | null;
}

export interface RunAiAnalysisResponse {
  run_id: string;
  analysis_status: "completed" | "skipped" | "degraded" | string;
  provider: string;
  model: string | null;
  summary: string;
  verified_facts: VerifiedFact[];
  ai_findings: PersistedFinding[];
  rejected_ungrounded_count: number;
  diagnostic_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuthenticatedUserResponse {
  user_id: string;
  email: string;
  display_name: string;
  auth_provider: string | null;
  workspace_id: string | null;
  expires_at: string | null;
}

export interface AuthProvidersStatusResponse {
  auth_required: boolean;
  providers: {
    google: boolean;
    github: boolean;
    [key: string]: boolean;
  };
  session_authenticated: boolean;
}

export interface GitHubAuthorizeResponse {
  authorize_url: string;
}

export interface GitHubConnectionStatusResponse {
  oauth_configured: boolean;
  connected: boolean;
  github_login: string | null;
  github_user_id: string | null;
  scopes: string[];
  updated_at: string | null;
}

export interface GitHubRepoPermissions {
  pull: boolean;
  push: boolean;
  admin: boolean;
  maintain?: boolean;
  triage?: boolean;
}

export interface GitHubRepositorySummary {
  id: number;
  owner: string;
  name: string;
  full_name: string;
  private: boolean;
  default_branch: string;
  html_url: string;
  clone_url: string;
  description: string | null;
  updated_at: string | null;
  permissions: GitHubRepoPermissions;
}

export interface GitHubRepositoryListResponse {
  items: GitHubRepositorySummary[];
  page: number;
  per_page: number;
  has_more: boolean;
}

export interface GitHubBranchSummary {
  name: string;
  commit_sha: string;
  protected: boolean;
}

export interface GitHubBranchListResponse {
  repository: string;
  default_branch: string;
  items: GitHubBranchSummary[];
}

export interface GitHubSourceEntry {
  name: string;
  path: string;
  type: "file" | "dir" | "symlink" | "submodule";
  size: number;
  sha: string;
}

export interface GitHubSourceRetrievalResponse {
  repository: string;
  ref: string;
  path: string;
  kind: "tree" | "file";
  sha: string | null;
  size: number | null;
  encoding: string | null;
  content: string | null;
  truncated: boolean;
  entries: GitHubSourceEntry[];
}

export interface GitHubRunCreateRequest {
  owner: string;
  repo: string;
  commit_sha?: string | null;
  branch?: string | null;
  checks_requested?: string[];
  timeout_seconds?: number;
  workspace_id?: string | null;
  idempotency_key?: string | null;
}
