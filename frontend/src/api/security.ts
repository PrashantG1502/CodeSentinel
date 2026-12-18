import { requestJson } from "./client.ts";
import type {
  RunCreateResponse,
  SecurityScanCreateRequest,
  SecurityScanDetailResponse,
  SecurityScanListResponse,
} from "../types/contracts.ts";

export function listSecurityScans(
  limit = 20,
  signal?: AbortSignal,
): Promise<SecurityScanListResponse> {
  return requestJson<SecurityScanListResponse>(
    `/api/v1/security/scans?limit=${encodeURIComponent(String(limit))}`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}

export function createSecurityScan(
  payload: SecurityScanCreateRequest,
  signal?: AbortSignal,
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>(
    "/api/v1/security/scans",
    {
      method: "POST",
      body: JSON.stringify(payload),
      ...(signal ? { signal } : {}),
    },
  );
}

export function getSecurityScanDetail(
  runId: string,
  signal?: AbortSignal,
): Promise<SecurityScanDetailResponse> {
  return requestJson<SecurityScanDetailResponse>(
    `/api/v1/security/scans/${encodeURIComponent(runId)}`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}
