import type {
  HealthResponse,
  RunCancelResponse,
  RunCreateRequest,
  RunCreateResponse,
  RunResultsResponse,
  RunStatusResponse,
} from './contracts.ts';
import { requestJson } from './http.ts';

/**
 * Typed backend API client functions for CodeSentinel Phase 1 endpoints:
 * - GET  /health
 * - POST /api/v1/runs
 * - GET  /api/v1/runs/{run_id}
 * - GET  /api/v1/runs/{run_id}/results
 * - POST /api/v1/runs/{run_id}/cancel
 *
 * Note: GET /api/v1/runs (list endpoint) is not implemented on the checked-out
 * `nikhil` backend branch (`backend/app/api/v1/runs.py`).
 */

export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>('/health', {
    method: 'GET',
    signal,
  });
}

export function createRun(
  payload: RunCreateRequest,
  signal?: AbortSignal,
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>('/api/v1/runs', {
    method: 'POST',
    body: payload,
    signal,
  });
}

export function getRunStatus(
  runId: string,
  signal?: AbortSignal,
): Promise<RunStatusResponse> {
  return requestJson<RunStatusResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}`,
    {
      method: 'GET',
      signal,
    },
  );
}

export function getRunResults(
  runId: string,
  signal?: AbortSignal,
): Promise<RunResultsResponse> {
  return requestJson<RunResultsResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/results`,
    {
      method: 'GET',
      signal,
    },
  );
}

export function cancelRun(
  runId: string,
  signal?: AbortSignal,
): Promise<RunCancelResponse> {
  return requestJson<RunCancelResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/cancel`,
    {
      method: 'POST',
      signal,
    },
  );
}
