import { requestJson } from "./client.ts";
import type {
  CandidatePatchCreateRequest,
  CandidatePatchDecisionRequest,
  CandidatePatchListResponse,
  CandidatePatchResponse,
  PatchComparisonResponse,
} from "../types/contracts.ts";

export function listRunPatches(
  runId: string,
  signal?: AbortSignal,
): Promise<CandidatePatchListResponse> {
  return requestJson<CandidatePatchListResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/patches`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}

export function createRunPatch(
  runId: string,
  payload: CandidatePatchCreateRequest,
  signal?: AbortSignal,
): Promise<CandidatePatchResponse> {
  return requestJson<CandidatePatchResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/patches`,
    {
      method: "POST",
      body: JSON.stringify(payload),
      ...(signal ? { signal } : {}),
    },
  );
}

export function decideCandidatePatch(
  patchId: string,
  payload: CandidatePatchDecisionRequest,
  signal?: AbortSignal,
): Promise<CandidatePatchResponse> {
  return requestJson<CandidatePatchResponse>(
    `/api/v1/patches/${encodeURIComponent(patchId)}/decision`,
    {
      method: "POST",
      body: JSON.stringify(payload),
      ...(signal ? { signal } : {}),
    },
  );
}

export function verifyCandidatePatch(
  patchId: string,
  signal?: AbortSignal,
): Promise<CandidatePatchResponse> {
  return requestJson<CandidatePatchResponse>(
    `/api/v1/patches/${encodeURIComponent(patchId)}/verify`,
    {
      method: "POST",
      ...(signal ? { signal } : {}),
    },
  );
}

export function getPatchComparison(
  patchId: string,
  signal?: AbortSignal,
): Promise<PatchComparisonResponse> {
  return requestJson<PatchComparisonResponse>(
    `/api/v1/patches/${encodeURIComponent(patchId)}/comparison`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}
