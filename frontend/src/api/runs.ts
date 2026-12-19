import { requestJson } from "./client.ts";
import type {
  FindingSeverity,
  FindingStatus,
  FindingUpdateRequest,
  HealthResponse,
  JobStatus,
  PersistedFinding,
  RunAiAnalysisResponse,
  RunCancelResponse,
  RunCreateRequest,
  RunCreateResponse,
  RunFindingsListResponse,
  RunImpactResponse,
  RunListResponse,
  RunResultsResponse,
  RunStatusResponse,
  TestOutcome,
} from "../types/contracts.ts";

export interface ListRunsParams {
  limit?: number;
  offset?: number;
  jobStatus?: JobStatus | "";
  testOutcome?: TestOutcome | "";
  repoUrl?: string;
  commitSha?: string;
}

export interface ListRunFindingsParams {
  status?: FindingStatus | "";
  severity?: FindingSeverity | "";
  includeAi?: boolean;
}

function withSignal(
  init: RequestInit,
  signal?: AbortSignal,
): RequestInit {
  return signal ? { ...init, signal } : init;
}

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", withSignal({ method: "GET" }, signal));
}

export function listRuns(
  params: ListRunsParams = {},
  signal?: AbortSignal,
): Promise<RunListResponse> {
  const search = new URLSearchParams();
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  if (params.offset !== undefined) search.set("offset", String(params.offset));
  if (params.jobStatus) search.set("job_status", params.jobStatus);
  if (params.testOutcome) search.set("test_outcome", params.testOutcome);
  if (params.repoUrl?.trim()) search.set("repo_url", params.repoUrl.trim());
  if (params.commitSha?.trim()) search.set("commit_sha", params.commitSha.trim());
  const qs = search.toString();
  return requestJson<RunListResponse>(
    `/api/v1/runs${qs ? `?${qs}` : ""}`,
    withSignal({ method: "GET" }, signal),
  );
}

export function createRun(
  payload: RunCreateRequest,
  signal?: AbortSignal,
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>(
    "/api/v1/runs",
    withSignal(
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      signal,
    ),
  );
}

export function getRunStatus(
  runId: string,
  signal?: AbortSignal,
): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}`,
    withSignal({ method: "GET" }, signal),
  );
}

export function getRunResults(
  runId: string,
  signal?: AbortSignal,
): Promise<RunResultsResponse> {
  return requestJson<RunResultsResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/results`,
    withSignal({ method: "GET" }, signal),
  );
}

export function getRunFindings(
  runId: string,
  params: ListRunFindingsParams = {},
  signal?: AbortSignal,
): Promise<RunFindingsListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.severity) search.set("severity", params.severity);
  if (params.includeAi !== undefined) {
    search.set("include_ai", String(params.includeAi));
  }
  const qs = search.toString();
  return requestJson<RunFindingsListResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/findings${qs ? `?${qs}` : ""}`,
    withSignal({ method: "GET" }, signal),
  );
}

export function updateFindingStatus(
  findingId: string,
  payload: FindingUpdateRequest,
  signal?: AbortSignal,
): Promise<PersistedFinding> {
  return requestJson<PersistedFinding>(
    `/api/v1/findings/${encodeURIComponent(findingId)}`,
    withSignal(
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
      signal,
    ),
  );
}

export function getRunAiAnalysis(
  runId: string,
  signal?: AbortSignal,
): Promise<RunAiAnalysisResponse> {
  return requestJson<RunAiAnalysisResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/ai-analysis`,
    withSignal({ method: "GET" }, signal),
  );
}

export function getRunImpact(
  runId: string,
  signal?: AbortSignal,
): Promise<RunImpactResponse> {
  return requestJson<RunImpactResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/impact`,
    withSignal({ method: "GET" }, signal),
  );
}

export function cancelRun(
  runId: string,
  signal?: AbortSignal,
): Promise<RunCancelResponse> {
  return requestJson<RunCancelResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/cancel`,
    withSignal({ method: "POST" }, signal),
  );
}
