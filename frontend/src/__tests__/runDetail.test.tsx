import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { FindingDetailModal } from "../components/findings/FindingDetailModal";
import type { PersistedFinding } from "../types/contracts";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

describe("Run Detail, Findings Modal & Cancellation (/run/:id)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });
  it("displays completed job with failed tests, truncated logs, and finding modal", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "failed",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: "2026-12-14T18:00:02Z",
            started_at: "2026-12-14T18:00:03Z",
            last_heartbeat_at: "2026-12-14T18:00:05Z",
            completed_at: "2026-12-14T18:00:06Z",
            updated_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "completed",
            test_outcome: "failed",
            summary: "1 of 2 checks failed.",
            checks: [
              { name: "ruff", outcome: "passed", duration_ms: 420, message: "ok" },
              {
                name: "pytest",
                outcome: "failed",
                duration_ms: 1850,
                message: "1 test failed",
              },
            ],
            findings: [
              {
                finding_id: "770e8400-e29b-41d4-a716-446655440001",
                rule_id: "pytest/assertion-failure",
                severity: "high",
                title: "Expired token check failed",
                message: "Expected 401 status code when token is expired, got 200.",
                file_path: "tests/test_auth.py",
                line: 28,
                column: 5,
                snippet: "assert response.status_code == 401",
                suggestion: "Verify token expiration validation.",
                category: "unit-test",
              },
            ],
            logs_excerpt: "FAILED tests/test_auth.py",
            logs_truncated: true,
            metrics: {
              duration_ms: 2270,
              checks_total: 2,
              checks_passed: 1,
              checks_failed: 1,
              checks_error: 0,
              findings_count: 1,
            },
            started_at: "2026-12-14T18:00:03Z",
            completed_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Completed"
    );
    expect(screen.getAllByTestId("test-outcome-badge")[0]).toHaveTextContent(
      "Tests: Failed"
    );
    expect(screen.getByText(/logs truncated at size limit/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Inspect/i }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Verify token expiration validation/i)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Close/i }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("cancels an active queued run", async () => {
    let cancelled = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/cancel`) && init?.method === "POST") {
        cancelled = true;
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "cancelled",
            test_outcome: "not_run",
            cancelled_at: "2026-12-14T18:00:05Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: SHA,
            branch: "main",
            job_status: cancelled ? "cancelled" : "queued",
            test_outcome: "not_run",
            runner_id: null,
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: null,
            updated_at: "2026-12-14T18:00:05Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: cancelled ? "cancelled" : "queued",
            test_outcome: "not_run",
            summary: null,
            checks: [],
            findings: [],
            logs_excerpt: null,
            logs_truncated: false,
            metrics: null,
            started_at: null,
            completed_at: null,
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    const cancelButton = await screen.findByRole("button", { name: /Cancel Run/i });
    await user.click(cancelButton);

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Cancelled"
    );
  });

  it("displays structured error when cancelling a run fails with 409", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/cancel`) && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            error: {
              code: "RUN_ALREADY_TERMINAL",
              message: "Cannot cancel a run that has already completed.",
              details: [],
              request_id: "req-cancel-409",
            },
          }),
          { status: 409 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: SHA,
            branch: "main",
            job_status: "running",
            test_outcome: "not_run",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: "2026-12-14T18:00:02Z",
            started_at: "2026-12-14T18:00:03Z",
            last_heartbeat_at: "2026-12-14T18:00:04Z",
            completed_at: null,
            updated_at: "2026-12-14T18:00:04Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "running",
            test_outcome: "not_run",
            summary: null,
            checks: [],
            findings: [],
            logs_excerpt: null,
            logs_truncated: false,
            metrics: null,
            started_at: "2026-12-14T18:00:03Z",
            completed_at: null,
          }),
          { status: 200 }
        );
      }
      if (
        url.endsWith(`/api/v1/runs/${RUN_ID}/findings`) ||
        url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)
      ) {
        return new Response(JSON.stringify({ error: { code: "NOT_FOUND", message: "none" } }), {
          status: 404,
        });
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await user.click(await screen.findByRole("button", { name: /Cancel Run/i }));
    await waitFor(() => {
      expect(screen.getByText(/RUN_ALREADY_TERMINAL/i)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Cannot cancel a run that has already completed/i)
    ).toBeInTheDocument();
  });

  it("preserves draft resolution note across parent re-renders and shows update errors", async () => {
    const baseFinding: PersistedFinding = {
      id: "770e8400-e29b-41d4-a716-446655440001",
      finding_id: "770e8400-e29b-41d4-a716-446655440001",
      run_id: RUN_ID,
      rule_id: "pytest/failure",
      severity: "high",
      title: "Division by zero uncaught",
      message: "ZeroDivisionError in math_utils.py",
      file_path: "src/math_utils.py",
      line: 12,
      column: null,
      snippet: "return a / b",
      suggestion: "Guard against b == 0.",
      category: "unit-test",
      status: "open",
      source: "runner",
      is_ai_generated: false,
      verified_fact: true,
      resolution_note: null,
      resolved_by_user_id: null,
      resolved_at: null,
      created_at: "2026-12-15T00:00:05Z",
      updated_at: "2026-12-15T00:00:05Z",
    };
    const onUpdateStatus = vi.fn().mockRejectedValue(new Error("Permission denied"));

    const user = userEvent.setup();
    const { rerender } = render(
      <FindingDetailModal
        finding={{ ...baseFinding }}
        onClose={() => {}}
        onUpdateStatus={onUpdateStatus}
      />
    );

    const noteInput = screen.getByLabelText(/Resolution Note/i);
    await user.type(noteInput, "Investigating denominator check");
    expect(noteInput).toHaveValue("Investigating denominator check");

    // Simulate parent poll creating new finding object and new onClose callback reference
    rerender(
      <FindingDetailModal
        finding={{ ...baseFinding }}
        onClose={() => {}}
        onUpdateStatus={onUpdateStatus}
      />
    );
    expect(screen.getByLabelText(/Resolution Note/i)).toHaveValue(
      "Investigating denominator check"
    );

    await user.click(screen.getByRole("button", { name: /Accept Fix/i }));
    expect(await screen.findByText(/Permission denied/i)).toBeInTheDocument();
  });

  it("polls boundedly after terminal completion until background AI analysis persists", async () => {
    vi.useFakeTimers();
    let aiCalls = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "failed",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: "2026-12-14T18:00:02Z",
            started_at: "2026-12-14T18:00:03Z",
            last_heartbeat_at: "2026-12-14T18:00:05Z",
            completed_at: "2026-12-14T18:00:06Z",
            updated_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "completed",
            test_outcome: "failed",
            summary: "1 check failed",
            checks: [{ name: "pytest", outcome: "failed", duration_ms: 100, message: "fail" }],
            findings: [],
            logs_excerpt: "FAILED test_a",
            logs_truncated: false,
            metrics: null,
            started_at: "2026-12-14T18:00:03Z",
            completed_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            total: 0,
            items: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        aiCalls += 1;
        if (aiCalls === 1) {
          return new Response(
            JSON.stringify({
              error: {
                code: "NOT_FOUND",
                message: "AI analysis is not available yet.",
                details: [],
              },
            }),
            { status: 404 }
          );
        }
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            analysis_status: "completed",
            provider: "gemini",
            model: "gemini-3.1-flash-lite",
            summary: "Grounded AI summary persisted after completion.",
            verified_facts: [],
            ai_findings: [],
            rejected_ungrounded_count: 0,
            diagnostic_note: null,
            created_at: "2026-12-14T18:00:07Z",
            updated_at: "2026-12-14T18:00:07Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(screen.getByTestId("ai-analysis-panel")).toHaveTextContent(
      "ai: awaiting completion"
    );
    expect(aiCalls).toBe(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2100);
    });

    expect(screen.getByTestId("ai-analysis-panel")).toHaveTextContent("ai: completed");
    expect(screen.getByTestId("ai-analysis-panel")).toHaveTextContent(
      "Grounded AI summary persisted after completion."
    );
    expect(aiCalls).toBe(2);

    // Ensure polling stops once AI analysis is persisted
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000);
    });
    expect(aiCalls).toBe(2);
  });

  it("distinguishes non-404 AI/findings errors from 404 and recovers on retry", async () => {
    let failAi = true;
    let failFindings = true;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: true,
            providers: { google: false, github: false },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "passed",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: "2026-12-14T18:00:06Z",
            updated_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "completed",
            test_outcome: "passed",
            summary: "ok",
            checks: [{ name: "pytest", outcome: "passed", duration_ms: 50, message: "ok" }],
            findings: [],
            logs_excerpt: "1 passed",
            logs_truncated: false,
            metrics: null,
            started_at: null,
            completed_at: "2026-12-14T18:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
        if (failFindings) {
          return new Response(
            JSON.stringify({
              error: {
                code: "INTERNAL_ERROR",
                message: "Findings query failed.",
                details: [],
                request_id: "req-findings-500",
              },
            }),
            { status: 500 }
          );
        }
        return new Response(
          JSON.stringify({ run_id: RUN_ID, total: 0, items: [] }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        if (failAi) {
          return new Response(
            JSON.stringify({
              error: {
                code: "UNAUTHORIZED",
                message: "Session expired.",
                details: [],
                request_id: "req-ai-401",
              },
            }),
            { status: 401 }
          );
        }
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            analysis_status: "completed",
            provider: "gemini",
            model: "gemini-3.1-flash-lite",
            summary: "Recovered AI analysis.",
            verified_facts: [],
            ai_findings: [],
            rejected_ungrounded_count: 0,
            diagnostic_note: null,
            created_at: "2026-12-14T18:00:07Z",
            updated_at: "2026-12-14T18:00:07Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText(/UNAUTHORIZED/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Authentication is required or your session expired/i)
    ).toBeInTheDocument();
    expect(screen.getByText(/INTERNAL_ERROR/i)).toBeInTheDocument();
    expect(screen.getByText(/Findings query failed/i)).toBeInTheDocument();

    failAi = false;
    failFindings = false;
    const retryButtons = screen.getAllByRole("button", { name: /Retry/i });
    fireEvent.click(retryButtons[0]);

    await waitFor(() => {
      expect(screen.getByText(/Recovered AI analysis/i)).toBeInTheDocument();
    });
    expect(screen.queryByText(/Findings query failed/i)).not.toBeInTheDocument();
  });
});
