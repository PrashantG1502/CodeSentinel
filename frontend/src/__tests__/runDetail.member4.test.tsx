
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

function mockTerminalRun(
  status: "failed" | "timed_out",
  errorCode: string,
  errorMessage: string
) {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);

    if (url.endsWith("/health")) {
      return new Response(
        JSON.stringify({ status: "ok", database: "ok" }),
        { status: 200 }
      );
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
          job_status: status,
          test_outcome: "not_run",
          runner_id: null,
          error_code: errorCode,
          error_message: errorMessage,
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
          job_status: status,
          test_outcome: "not_run",
          summary: null,
          checks: [],
          findings: [],
          logs_excerpt: null,
          logs_truncated: false,
          metrics: null,
          started_at: "2026-12-14T18:00:03Z",
          completed_at: "2026-12-14T18:00:06Z",
        }),
        { status: 200 }
      );
    }

    throw new Error(`Unexpected URL: ${url}`);
  });
}

describe("Run Detail, Findings Modal & Cancellation (/run/:id)", () => {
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

      if (
        url.endsWith(`/api/v1/runs/${RUN_ID}/cancel`) &&
        init?.method === "POST"
      ) {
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

    const cancelButton = await screen.findByRole("button", {
      name: /Cancel Run/i,
    });

    await user.click(cancelButton);

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Cancelled"
    );
  });

  it("displays a failed job and its execution error", async () => {
    const errorMessage = "Runner execution failed.";

    mockTerminalRun("failed", "RUNNER_FAILED", errorMessage);

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Failed"
    );

    expect(
      screen.getByText(errorMessage).closest('[role="alert"]')
    ).toHaveTextContent("RUNNER_FAILED");
  });

  it("displays a timed-out job and its execution error", async () => {
    const errorMessage = "Run exceeded the maximum execution time.";

    mockTerminalRun("timed_out", "RUN_TIMEOUT", errorMessage);

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Timed out"
    );

    expect(
      screen.getByText(errorMessage).closest('[role="alert"]')
    ).toHaveTextContent("RUN_TIMEOUT");
  });
});
