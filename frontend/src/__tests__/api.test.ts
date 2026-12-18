import { afterEach, describe, expect, it, vi } from "vitest";
import {
  buildApiUrl,
  CodeSentinelApiError,
  setStoredAccessToken,
} from "../api/client";
import { disconnectGitHub } from "../api/github";
import {
  cancelRun,
  createRun,
  fetchHealth,
  getRunFindings,
  getRunResults,
  getRunStatus,
  listRuns,
  updateFindingStatus,
} from "../api/runs";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const FINDING_ID = "770e8400-e29b-41d4-a716-446655440001";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllEnvs();
  setStoredAccessToken(null);
});

describe("Frontend API Client", () => {
  it("parses structured backend error envelopes cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "VALIDATION_ERROR",
            message: "Request validation failed.",
            details: [
              {
                field: "body.commit_sha",
                issue: "must be 40 hex chars",
                type: "value_error",
              },
            ],
            request_id: "req-123",
          },
        }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      )
    );

    await expect(
      createRun({
        repo_url: "https://github.com/org/repo",
        commit_sha: "bad",
      })
    ).rejects.toMatchObject({
      name: "CodeSentinelApiError",
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Request validation failed.",
      requestId: "req-123",
    } satisfies Partial<CodeSentinelApiError>);
  });

  it("handles network failures with NETWORK_ERROR", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(
      new Error("Connection refused")
    );

    await expect(fetchHealth()).rejects.toMatchObject({
      code: "NETWORK_ERROR",
      status: 0,
    });
  });

  it("calls runs status, results, and cancel endpoints", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/repo",
            commit_sha: "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            branch: "main",
            job_status: "running",
            test_outcome: "not_run",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: "2026-12-14T18:00:02Z",
            started_at: "2026-12-14T18:00:03Z",
            last_heartbeat_at: "2026-12-14T18:00:10Z",
            completed_at: null,
            updated_at: "2026-12-14T18:00:10Z",
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            job_status: "completed",
            test_outcome: "failed",
            summary: "1 failed",
            checks: [],
            findings: [],
            logs_excerpt: null,
            logs_truncated: false,
            metrics: null,
            started_at: "2026-12-14T18:00:03Z",
            completed_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        )
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            job_status: "cancelled",
            test_outcome: "not_run",
            cancelled_at: "2026-12-14T18:00:12Z",
          }),
          { status: 200 }
        )
      );

    const status = await getRunStatus(RUN_ID);
    expect(status.job_status).toBe("running");

    const results = await getRunResults(RUN_ID);
    expect(results.test_outcome).toBe("failed");

    const cancelled = await cancelRun(RUN_ID);
    expect(cancelled.job_status).toBe("cancelled");

    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("avoids double-prefixing /api or /health when Vite proxy base URL is /api", () => {
    vi.stubEnv("VITE_API_BASE_URL", "/api");

    expect(buildApiUrl("/api/v1/runs")).toBe("/api/v1/runs");
    expect(buildApiUrl("/health")).toBe("/health");
  });

  it("serializes run list filters into query parameters", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [],
          total: 0,
          limit: 10,
          offset: 5,
        }),
        { status: 200 }
      )
    );

    await listRuns({
      limit: 10,
      offset: 5,
      jobStatus: "completed",
      testOutcome: "failed",
      repoUrl: " https://github.com/example/repo ",
      commitSha: " a1b2c3 ",
    });

    const requestedUrl = new URL(String(fetchMock.mock.calls[0][0]));

    expect(requestedUrl.pathname).toContain("/api/v1/runs");
    expect(requestedUrl.searchParams.get("limit")).toBe("10");
    expect(requestedUrl.searchParams.get("offset")).toBe("5");
    expect(requestedUrl.searchParams.get("job_status")).toBe("completed");
    expect(requestedUrl.searchParams.get("test_outcome")).toBe("failed");
    expect(requestedUrl.searchParams.get("repo_url")).toBe(
      "https://github.com/example/repo"
    );
    expect(requestedUrl.searchParams.get("commit_sha")).toBe("a1b2c3");
  });

  it("serializes finding filters including include_ai=false", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          run_id: RUN_ID,
          items: [],
          total: 0,
        }),
        { status: 200 }
      )
    );

    await getRunFindings(RUN_ID, {
      status: "open",
      severity: "high",
      includeAi: false,
    });

    const requestedUrl = new URL(String(fetchMock.mock.calls[0][0]));

    expect(requestedUrl.pathname).toContain(
      `/api/v1/runs/${RUN_ID}/findings`
    );
    expect(requestedUrl.searchParams.get("status")).toBe("open");
    expect(requestedUrl.searchParams.get("severity")).toBe("high");
    expect(requestedUrl.searchParams.get("include_ai")).toBe("false");
  });

  it("sends finding status PATCH with JSON payload and bearer token", async () => {
    setStoredAccessToken(" test-access-token ");

    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: FINDING_ID,
          finding_id: FINDING_ID,
          run_id: RUN_ID,
          rule_id: "security/token-validation",
          severity: "high",
          title: "Token validation",
          message: "Token expiration is not validated.",
          file_path: "src/auth.ts",
          line: 10,
          column: 2,
          snippet: "validate(token)",
          suggestion: "Check token expiration.",
          category: "security",
          status: "accepted",
          source: "runner",
          is_ai_generated: false,
          verified_fact: true,
          resolution_note: "Reviewed and accepted.",
          resolved_by_user_id: null,
          resolved_at: "2026-12-14T18:00:00Z",
          created_at: "2026-12-14T18:00:00Z",
          updated_at: "2026-12-14T18:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    const result = await updateFindingStatus(FINDING_ID, {
      status: "accepted",
      resolution_note: "Reviewed and accepted.",
    });

    expect(result.status).toBe("accepted");

    const [url, options] = fetchMock.mock.calls[0];
    const headers = new Headers(options?.headers);

    expect(String(url)).toContain(`/api/v1/findings/${FINDING_ID}`);
    expect(options?.method).toBe("PATCH");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("Authorization")).toBe(
      "Bearer test-access-token"
    );
    expect(options?.credentials).toBe("include");
    expect(JSON.parse(String(options?.body))).toEqual({
      status: "accepted",
      resolution_note: "Reviewed and accepted.",
    });
  });

  it("handles 204 No Content cleanly for disconnectGitHub without parsing JSON", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            error: {
              code: "UNAUTHORIZED",
              message: "Authentication credentials are required.",
              details: [],
              request_id: "req-204-err",
            },
          }),
          { status: 401, headers: { "Content-Type": "application/json" } }
        )
      );

    await expect(disconnectGitHub()).resolves.toBeUndefined();

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:3001/api/v1/github/connection",
      expect.objectContaining({
        method: "DELETE",
        credentials: "include",
      })
    );

    await expect(disconnectGitHub()).rejects.toMatchObject({
      name: "CodeSentinelApiError",
      status: 401,
      code: "UNAUTHORIZED",
      message: "Authentication credentials are required.",
      requestId: "req-204-err",
    } satisfies Partial<CodeSentinelApiError>);
  });

  it("throws INVALID_RESPONSE on malformed 2xx JSON", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("{not valid json", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await expect(fetchHealth()).rejects.toMatchObject({
      name: "CodeSentinelApiError",
      code: "INVALID_RESPONSE",
      kind: "invalid_response",
    });
  });

  it("aborts hung requests with TIMEOUT after configured requestTimeoutMs", async () => {
    vi.useFakeTimers();
    try {
      vi.spyOn(globalThis, "fetch").mockImplementationOnce((_input, init) => {
        return new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(new DOMException("The operation was aborted", "AbortError"));
          });
        });
      });

      const pending = fetchHealth();
      const expectation = expect(pending).rejects.toMatchObject({
        name: "CodeSentinelApiError",
        code: "TIMEOUT",
        kind: "timeout",
      });
      await vi.advanceTimersByTimeAsync(15000);
      await expectation;
    } finally {
      vi.useRealTimers();
    }
  });
});
