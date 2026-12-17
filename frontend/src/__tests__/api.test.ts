import { describe, expect, it, vi } from "vitest";
import { buildApiUrl, CodeSentinelApiError } from "../api/client";
import { disconnectGitHub } from "../api/github";
import { cancelRun, createRun, fetchHealth, getRunResults, getRunStatus } from "../api/runs";

describe("Frontend API Client", () => {
  it("parses structured backend error envelopes cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: {
            code: "VALIDATION_ERROR",
            message: "Request validation failed.",
            details: [
              { field: "body.commit_sha", issue: "must be 40 hex chars", type: "value_error" },
            ],
            request_id: "req-123",
          },
        }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      )
    );

    await expect(
      createRun({ repo_url: "https://github.com/org/repo", commit_sha: "bad" })
    ).rejects.toMatchObject({
      name: "CodeSentinelApiError",
      status: 422,
      code: "VALIDATION_ERROR",
      message: "Request validation failed.",
      requestId: "req-123",
    } satisfies Partial<CodeSentinelApiError>);
  });

  it("handles network failures with NETWORK_ERROR", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new Error("Connection refused"));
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
            run_id: "550e8400-e29b-41d4-a716-446655440000",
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
            run_id: "550e8400-e29b-41d4-a716-446655440000",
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
            run_id: "550e8400-e29b-41d4-a716-446655440000",
            commit_sha: "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            job_status: "cancelled",
            test_outcome: "not_run",
            cancelled_at: "2026-12-14T18:00:12Z",
          }),
          { status: 200 }
        )
      );

    const status = await getRunStatus("550e8400-e29b-41d4-a716-446655440000");
    expect(status.job_status).toBe("running");

    const results = await getRunResults("550e8400-e29b-41d4-a716-446655440000");
    expect(results.test_outcome).toBe("failed");

    const cancelled = await cancelRun("550e8400-e29b-41d4-a716-446655440000");
    expect(cancelled.job_status).toBe("cancelled");
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("avoids double-prefixing /api or /health when Vite proxy base URL is /api", () => {
    vi.stubEnv("VITE_API_BASE_URL", "/api");
    expect(buildApiUrl("/api/v1/runs")).toBe("/api/v1/runs");
    expect(buildApiUrl("/health")).toBe("/health");
    vi.unstubAllEnvs();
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
      expect.objectContaining({ method: "DELETE", credentials: "include" })
    );

    await expect(disconnectGitHub()).rejects.toMatchObject({
      name: "CodeSentinelApiError",
      status: 401,
      code: "UNAUTHORIZED",
      message: "Authentication credentials are required.",
      requestId: "req-204-err",
    } satisfies Partial<CodeSentinelApiError>);
  });
});
