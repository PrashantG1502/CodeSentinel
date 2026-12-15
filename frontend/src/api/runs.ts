import { requestJson } from "./client";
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
  RunListResponse,
  RunResultsResponse,
  RunStatusResponse,
  TestOutcome,
} from "../types/contracts";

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

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", { method: "GET" });
}

export function listRuns(params: ListRunsParams = {}): Promise<RunListResponse> {
  const search = new URLSearchParams();
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  if (params.offset !== undefined) search.set("offset", String(params.offset));
  if (params.jobStatus) search.set("job_status", params.jobStatus);
  if (params.testOutcome) search.set("test_outcome", params.testOutcome);
  if (params.repoUrl?.trim()) search.set("repo_url", params.repoUrl.trim());
  if (params.commitSha?.trim()) search.set("commit_sha", params.commitSha.trim());
  const qs = search.toString();
  return requestJson<RunListResponse>(`/api/v1/runs${qs ? `?${qs}` : ""}`, {
    method: "GET",
  });
}

export function createRun(payload: RunCreateRequest): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>("/api/v1/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRunStatus(runId: string): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}`,
    { method: "GET" }
  );
}

export function getRunResults(runId: string): Promise<RunResultsResponse> {
  return requestJson<RunResultsResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/results`,
    { method: "GET" }
  );
}

export function getRunFindings(
  runId: string,
  params: ListRunFindingsParams = {}
): Promise<RunFindingsListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.severity) search.set("severity", params.severity);
  if (params.includeAi !== undefined) search.set("include_ai", String(params.includeAi));
  const qs = search.toString();
  return requestJson<RunFindingsListResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/findings${qs ? `?${qs}` : ""}`,
    { method: "GET" }
  );
}

export function updateFindingStatus(
  findingId: string,
  payload: FindingUpdateRequest
): Promise<PersistedFinding> {
  return requestJson<PersistedFinding>(
    `/api/v1/findings/${encodeURIComponent(findingId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function getRunAiAnalysis(runId: string): Promise<RunAiAnalysisResponse> {
  return requestJson<RunAiAnalysisResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/ai-analysis`,
    { method: "GET" }
  );
}

export function cancelRun(runId: string): Promise<RunCancelResponse> {
  return requestJson<RunCancelResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/cancel`,
    { method: "POST" }
  );
}
