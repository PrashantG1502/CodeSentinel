
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const FINDING_ID = "770e8400-e29b-41d4-a716-446655440001";
const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

let currentStatus = "open";
let currentNote: string | null = null;
let patchFailure = false;
let patchRequests: Array<{ status: string; resolution_note?: string }> = [];

function findingFixture() {
  return {
    id: FINDING_ID,
    finding_id: FINDING_ID,
    run_id: RUN_ID,
    rule_id: "security/token-validation",
    severity: "high",
    title: "Expired token validation",
    message: "Expired tokens are not rejected.",
    file_path: "tests/test_auth.py",
    line: 28,
    column: 5,
    snippet: "assert response.status_code == 401",
    suggestion: "Verify token expiration validation.",
    category: "security",
    status: currentStatus,
    source: "runner",
    is_ai_generated: false,
    verified_fact: true,
    resolution_note: currentNote,
    resolved_by_user_id: null,
    resolved_at: null,
    created_at: "2026-12-14T18:00:00Z",
    updated_at: "2026-12-14T18:00:00Z",
  };
}

function installApiMocks() {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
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
          job_status: "completed",
          test_outcome: "passed",
          runner_id: "test-runner",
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
          summary: "All checks passed.",
          checks: [],
          findings: [],
          logs_excerpt: null,
          logs_truncated: false,
          metrics: null,
          started_at: null,
          completed_at: "2026-12-14T18:00:06Z",
        }),
        { status: 200 }
      );
    }

    if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
      return new Response(
        JSON.stringify({
          run_id: RUN_ID,
          items: [findingFixture()],
          total: 1,
        }),
        { status: 200 }
      );
    }

    if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
      return new Response(
        JSON.stringify({
          run_id: RUN_ID,
          analysis_status: "skipped",
          provider: "none",
          model: null,
          summary: "",
          verified_facts: [],
          ai_findings: [],
          rejected_ungrounded_count: 0,
          diagnostic_note: null,
          created_at: "2026-12-14T18:00:00Z",
          updated_at: "2026-12-14T18:00:00Z",
        }),
        { status: 200 }
      );
    }

    if (
      url.endsWith(`/api/v1/findings/${FINDING_ID}`) &&
      init?.method === "PATCH"
    ) {
      const payload = JSON.parse(String(init.body));
      patchRequests.push(payload);

      if (patchFailure) {
        return new Response(
          JSON.stringify({
            error: {
              code: "UPDATE_FAILED",
              message: "Unable to update finding status.",
            },
          }),
          {
            status: 500,
            headers: { "Content-Type": "application/json" },
          }
        );
      }

      currentStatus = payload.status;
      currentNote = payload.resolution_note ?? null;

      return new Response(
        JSON.stringify(findingFixture()),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    throw new Error(`Unexpected URL: ${url}`);
  });
}

async function openFinding(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /Inspect/i }));
  expect(screen.getByRole("dialog")).toBeInTheDocument();
}

describe("Finding status actions", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    currentStatus = "open";
    currentNote = null;
    patchFailure = false;
    patchRequests = [];
    installApiMocks();
  });

  it("accepts a finding and sends the accepted status", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);
    await user.click(screen.getByRole("button", { name: /Accept Fix/i }));

    await waitFor(() => {
      expect(patchRequests).toHaveLength(1);
      expect(patchRequests[0].status).toBe("accepted");
    });

    expect(await screen.findByText("status: accepted")).toBeInTheDocument();
  });

  it("marks a finding as fixed", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);
    await user.click(screen.getByRole("button", { name: /Mark Fixed/i }));

    await waitFor(() => {
      expect(patchRequests[0].status).toBe("fixed");
    });

    expect(await screen.findByText("status: fixed")).toBeInTheDocument();
  });

  it("dismisses a finding", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);
    await user.click(screen.getByRole("button", { name: /^Dismiss$/i }));

    await waitFor(() => {
      expect(patchRequests[0].status).toBe("dismissed");
    });

    expect(await screen.findByText("status: dismissed")).toBeInTheDocument();
  });

  it("reopens a resolved finding", async () => {
    currentStatus = "accepted";

    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);
    await user.click(screen.getByRole("button", { name: /Reopen/i }));

    await waitFor(() => {
      expect(patchRequests[0].status).toBe("open");
    });

    expect(await screen.findByText("status: open")).toBeInTheDocument();
  });

  it("trims and sends the resolution note", async () => {
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);

    await user.type(
      screen.getByLabelText(/Resolution Note/i),
      "  Reviewed and verified  "
    );

    await user.click(screen.getByRole("button", { name: /Accept Fix/i }));

    await waitFor(() => {
      expect(patchRequests[0]).toEqual({
        status: "accepted",
        resolution_note: "Reviewed and verified",
      });
    });
  });

  it("displays an API error when the status update fails", async () => {
    patchFailure = true;

    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await openFinding(user);

    await user.click(screen.getByRole("button", { name: /Accept Fix/i }));

    expect(
      await screen.findByText(/Unable to update finding status/i)
    ).toBeInTheDocument();

    expect(screen.getByText("status: open")).toBeInTheDocument();
  });
});
