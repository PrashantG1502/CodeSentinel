import { requestJson } from "./client.ts";
import type {
  FlakyTestListResponse,
  GeneratedTestListResponse,
  GeneratedTestResponse,
} from "../types/contracts.ts";

export function listGeneratedTests(
  runId: string,
  signal?: AbortSignal,
): Promise<GeneratedTestListResponse> {
  return requestJson<GeneratedTestListResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/generated-tests`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}

export function generateTestForRun(
  runId: string,
  targetFileHint?: string,
  signal?: AbortSignal,
): Promise<GeneratedTestResponse> {
  return requestJson<GeneratedTestResponse>(
    `/api/v1/runs/${encodeURIComponent(runId)}/generated-tests`,
    {
      method: "POST",
      body: JSON.stringify(
        targetFileHint?.trim() ? { target_file_hint: targetFileHint.trim() } : {},
      ),
      ...(signal ? { signal } : {}),
    },
  );
}

export function decideGeneratedTest(
  testId: string,
  payload: {
    decision: "approve" | "reject";
    content_digest: string;
    decision_note?: string | null;
  },
  signal?: AbortSignal,
): Promise<GeneratedTestResponse> {
  return requestJson<GeneratedTestResponse>(
    `/api/v1/generated-tests/${encodeURIComponent(testId)}/decision`,
    {
      method: "POST",
      body: JSON.stringify(payload),
      ...(signal ? { signal } : {}),
    },
  );
}

export function verifyGeneratedTest(
  testId: string,
  signal?: AbortSignal,
): Promise<GeneratedTestResponse> {
  return requestJson<GeneratedTestResponse>(
    `/api/v1/generated-tests/${encodeURIComponent(testId)}/verify`,
    {
      method: "POST",
      ...(signal ? { signal } : {}),
    },
  );
}

export function listFlakyTests(
  repoUrl?: string,
  signal?: AbortSignal,
): Promise<FlakyTestListResponse> {
  const qs = repoUrl?.trim() ? `?repo_url=${encodeURIComponent(repoUrl.trim())}` : "";
  return requestJson<FlakyTestListResponse>(
    `/api/v1/flaky-tests${qs}`,
    signal ? { method: "GET", signal } : { method: "GET" },
  );
}
