/**
 * Provisional frontend domain types for CodeSentinel.
 *
 * IMPORTANT: These represent UI/domain concepts derived from agreed product rules.
 * Backend DTOs, endpoint URLs, and field mappings remain pending Member 1's
 * confirmed FastAPI contract.
 */

/**
 * Execution lifecycle state of a verification job.
 * Kept strictly separate from TestOutcome: a job can reach `completed` while tests fail.
 */
export type JobStatus =
  | 'queued'
  | 'claimed'
  | 'running'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'timed_out';

/**
 * Outcome of the verification test suite itself.
 */
export type TestOutcome =
  | 'passed'
  | 'failed'
  | 'error'
  | 'not_run'
  | 'unverified';

export const TERMINAL_JOB_STATUSES: ReadonlySet<JobStatus> = new Set<JobStatus>([
  'completed',
  'failed',
  'cancelled',
  'timed_out',
]);

/**
 * Job statuses that can have persisted execution results/logs submitted by the runner
 * (matches `RESULT_SUBMISSION_JOB_STATUSES` in `codesentinel_contracts/enums.py`).
 */
export const RESULT_BEARING_JOB_STATUSES: ReadonlySet<JobStatus> = new Set<JobStatus>([
  'completed',
  'failed',
  'timed_out',
]);

export function isTerminalJobStatus(status: JobStatus): boolean {
  return TERMINAL_JOB_STATUSES.has(status);
}

export function canHaveExecutionResults(status: JobStatus): boolean {
  return RESULT_BEARING_JOB_STATUSES.has(status);
}

/**
 * A verification is considered fully verified and passing only when the job
 * completed execution AND the test outcome explicitly passed.
 */
export function isVerificationPassing(
  jobStatus: JobStatus,
  testOutcome: TestOutcome,
): boolean {
  return jobStatus === 'completed' && testOutcome === 'passed';
}

export type RunnerConnectivityStatus = 'connected' | 'disconnected' | 'unknown';

export type FindingSeverity = 'critical' | 'high' | 'medium' | 'low' | 'info';

export type FindingActionStatus = 'open' | 'accepted' | 'dismissed' | 'fixed';

/** @provisional Pending Member 1's confirmed backend schema. */
export interface TestCounts {
  passed: number;
  failed: number;
  skipped?: number;
  error?: number;
  total: number;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface RepositoryTarget {
  id: string;
  name: string;
  targetType: 'repository' | 'fixture';
  defaultBranch?: string;
  pinnedCommitSha?: string;
  description?: string;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface VerificationFinding {
  id: string;
  ruleId?: string;
  category?: string;
  severity: FindingSeverity;
  title: string;
  message: string;
  filePath: string;
  line?: number;
  column?: number;
  snippet?: string;
  suggestion?: string;
  status?: FindingActionStatus;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface BoundedLogOutput {
  text: string;
  truncated: boolean;
  lineCount: number;
  maxLinesApplied?: number;
}

/** @provisional Pending Member 1's confirmed backend schema (Member 4 Gemini output served via Member 1 API). */
export interface AiExplanation {
  summary: string;
  rootCause?: string;
  riskNotes?: string;
  generatedAt?: string;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface ProposedFix {
  summary?: string;
  diffText: string;
  affectedFiles: string[];
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface RetestResult {
  jobStatus: JobStatus;
  testOutcome: TestOutcome;
  counts?: TestCounts;
  durationMs?: number;
  pinnedCommitSha?: string;
  completedAt?: string;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface VerificationRunSummary {
  id: string;
  targetId: string;
  targetName: string;
  pinnedCommitSha?: string;
  createdAt: string;
  startedAt?: string;
  completedAt?: string;
  durationMs?: number;
  jobStatus: JobStatus;
  testOutcome: TestOutcome;
  counts?: TestCounts;
  runnerStatus?: RunnerConnectivityStatus;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface VerificationRunDetail extends VerificationRunSummary {
  logs?: BoundedLogOutput;
  findings: VerificationFinding[];
  aiExplanation?: AiExplanation;
  proposedFix?: ProposedFix;
  retestResult?: RetestResult;
  errorMessage?: string;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface CreateVerificationInput {
  targetId: string;
  pinnedCommitSha?: string;
  branch?: string;
}

/** @provisional Pending Member 1's confirmed backend schema. */
export interface BackendHealthStatus {
  apiReachable: boolean;
  runnerStatus: RunnerConnectivityStatus;
  checkedAt: string;
  message?: string;
}
