import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const VALID_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";
const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";

describe("Run Submission Flow (/run/new)", () => {
  it("validates commit SHA and embedded URL credentials client-side", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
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
      return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/run/new"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    fireEvent.change(await screen.findByLabelText(/Repository URL/i), {
      target: { value: "https://user:secret@github.com/org/repo" },
    });
    fireEvent.change(screen.getByLabelText(/Pinned Commit SHA/i), {
      target: { value: "abc1234" },
    });
    await user.click(screen.getByRole("button", { name: /Create Verification Run/i }));

    expect(
      screen.getByText(/must not contain embedded credentials/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/full 40-character hexadecimal Git SHA-1/i)
    ).toBeInTheDocument();
  });

  it("submits valid run and navigates to run detail page", async () => {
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
      if (url.endsWith("/api/v1/runs") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: VALID_SHA,
            job_status: "queued",
            test_outcome: "not_run",
            created_at: "2026-12-14T18:00:00Z",
          }),
          { status: 201 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/example-org/codesentinel-sample",
            commit_sha: VALID_SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "passed",
            runner_id: "local-runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-14T18:00:00Z",
            claimed_at: "2026-12-14T18:00:02Z",
            started_at: "2026-12-14T18:00:03Z",
            last_heartbeat_at: "2026-12-14T18:00:04Z",
            completed_at: "2026-12-14T18:00:05Z",
            updated_at: "2026-12-14T18:00:05Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: VALID_SHA,
            job_status: "completed",
            test_outcome: "passed",
            summary: "All checks passed.",
            checks: [],
            findings: [],
            logs_excerpt: "1 passed",
            logs_truncated: false,
            metrics: null,
            started_at: "2026-12-14T18:00:03Z",
            completed_at: "2026-12-14T18:00:05Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected fetch URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/run/new"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    fireEvent.change(await screen.findByLabelText(/Repository URL/i), {
      target: { value: "https://github.com/example-org/codesentinel-sample" },
    });
    fireEvent.change(screen.getByLabelText(/Pinned Commit SHA/i), {
      target: { value: VALID_SHA },
    });
    await user.click(screen.getByRole("button", { name: /Create Verification Run/i }));

    expect(await screen.findByTestId("job-status-badge")).toHaveTextContent(
      "Job: Completed"
    );
    expect(screen.getByTestId("test-outcome-badge")).toHaveTextContent(
      "Tests: Passed"
    );
  });
});
