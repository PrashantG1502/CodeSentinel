import type {
  FindingSeverity,
  JobStatus,
  TestOutcome,
  VerificationFinding,
} from '../domain/verification.ts';

/**
 * Exact backend DTO types matching `codesentinel_contracts` (`contracts/`)
 * and `backend/app/api/health.py` + `backend/app/api/v1/runs.py`.
 */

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

export interface RunMetrics {
  duration_ms: number;
  checks_total: number;
  checks_passed: number;
  checks_failed: number;
  checks_error: number;
  findings_count: number;
}

export interface ContractFinding {
  finding_id?: string | null;
  rule_id: string;
  severity: FindingSeverity;
  title: string;
  message: string;
  file_path: string;
  line?: number | null;
  column?: number | null;
  snippet?: string | null;
  suggestion?: string | null;
  category?: string | null;
}

export function mapContractFindingToDomain(
  finding: ContractFinding,
  index: number,
): VerificationFinding {
  return {
    id: finding.finding_id ?? `${finding.rule_id}:${finding.file_path}:${finding.line ?? 0}:${index}`,
    ruleId: finding.rule_id,
    severity: finding.severity,
    title: finding.title,
    message: finding.message,
    filePath: finding.file_path,
    line: finding.line ?? undefined,
    column: finding.column ?? undefined,
    snippet: finding.snippet ?? undefined,
    suggestion: finding.suggestion ?? undefined,
    category: finding.category ?? undefined,
  };
}

export interface RunResultsResponse {
  run_id: string;
  commit_sha: string;
  job_status: JobStatus;
  test_outcome: TestOutcome;
  summary: string | null;
  checks: TestCheck[];
  findings: ContractFinding[];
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

/** Allowlisted check names implemented in `runner/codesentinel_runner/detector.py`. */
export const SUPPORTED_CHECK_NAMES = [
  'pytest',
  'ruff',
  'unittest',
  'npm_test',
  'tsc',
  'go_test',
] as const;
