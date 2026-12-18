import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { TestIntelligencePanel } from "../components/runs/TestIntelligencePanel";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const TEST_ID = "aa0e8400-e29b-41d4-a716-446655440011";
const SHA = "a".repeat(40);
const DIGEST = "c".repeat(64);

describe("AI Auto Test Generation & Flaky Test Detection on /run/:id", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("generates grounded test, enforces approval gate before sandbox run, and renders flaky tests", async () => {
    const user = userEvent.setup();
    let status: "proposed" | "approved" | "verifying" = "proposed";

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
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
            repo_url: "https://github.com/acme/pay",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "failed",
            runner_id: "r1",
            error_code: null,
            error_message: null,
            created_at: "2026-12-18T10:00:00Z",
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: "2026-12-18T10:00:10Z",
            updated_at: "2026-12-18T10:00:10Z",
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
            summary: "1 failed",
            checks: [{ name: "pytest", outcome: "failed", duration_ms: 100, message: "failed" }],
            findings: [],
            logs_excerpt: "FAILED",
            logs_truncated: false,
            metrics: {
              duration_ms: 100,
              checks_total: 1,
              checks_passed: 0,
              checks_failed: 1,
              checks_error: 0,
              findings_count: 0,
            },
            started_at: "2026-12-18T10:00:00Z",
            completed_at: "2026-12-18T10:00:10Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
        return new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`) && (!init?.method || init.method === "GET")) {
        return new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`) && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            test_id: TEST_ID,
            baseline_run_id: RUN_ID,
            baseline_commit_sha: SHA,
            framework: "pytest",
            target_file_path: "app/webhook.py",
            test_file_path: "tests/test_webhook_sig.py",
            target_behavior: "Reject missing signature",
            rationale: "Guards webhook entry",
            test_code: "def test_sig():\n    assert True",
            content_digest: DIGEST,
            source_references: ["app/webhook.py:4"],
            limitations: ["Not yet demonstrated against failing baseline."],
            provider: "gemini",
            model: "gemini-3.1-flash-lite",
            status,
            decision_note: null,
            decided_by_user_id: null,
            decided_at: null,
            candidate_run_id: null,
            created_at: "2026-12-18T10:01:00Z",
            updated_at: "2026-12-18T10:01:00Z",
          }),
          { status: 201 }
        );
      }
      if (url.endsWith(`/api/v1/generated-tests/${TEST_ID}/decision`) && init?.method === "POST") {
        status = "approved";
        return new Response(
          JSON.stringify({
            test_id: TEST_ID,
            baseline_run_id: RUN_ID,
            baseline_commit_sha: SHA,
            framework: "pytest",
            target_file_path: "app/webhook.py",
            test_file_path: "tests/test_webhook_sig.py",
            target_behavior: "Reject missing signature",
            rationale: "Guards webhook entry",
            test_code: "def test_sig():\n    assert True",
            content_digest: DIGEST,
            source_references: ["app/webhook.py:4"],
            limitations: ["Not yet demonstrated against failing baseline."],
            provider: "gemini",
            model: "gemini-3.1-flash-lite",
            status: "approved",
            decision_note: null,
            decided_by_user_id: null,
            decided_at: "2026-12-18T10:02:00Z",
            candidate_run_id: null,
            created_at: "2026-12-18T10:01:00Z",
            updated_at: "2026-12-18T10:02:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/generated-tests/${TEST_ID}/verify`) && init?.method === "POST") {
        status = "verifying";
        return new Response(
          JSON.stringify({
            test_id: TEST_ID,
            baseline_run_id: RUN_ID,
            baseline_commit_sha: SHA,
            framework: "pytest",
            target_file_path: "app/webhook.py",
            test_file_path: "tests/test_webhook_sig.py",
            target_behavior: "Reject missing signature",
            rationale: "Guards webhook entry",
            test_code: "def test_sig():\n    assert True",
            content_digest: DIGEST,
            source_references: ["app/webhook.py:4"],
            limitations: ["Not yet demonstrated against failing baseline."],
            provider: "gemini",
            model: "gemini-3.1-flash-lite",
            status: "verifying",
            decision_note: null,
            decided_by_user_id: null,
            decided_at: "2026-12-18T10:02:00Z",
            candidate_run_id: RUN_ID,
            created_at: "2026-12-18T10:01:00Z",
            updated_at: "2026-12-18T10:03:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/flaky-tests")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                repo_url: "https://github.com/acme/pay",
                test_nodeid: "check:pytest",
                classification: "suspected_flaky",
                sample_size: 4,
                passed_count: 2,
                failed_count: 2,
                error_count: 0,
                failure_rate: 0.5,
                confidence: "medium",
                comparable_environments: 1,
                comparable_commits: 1,
                limitations: [],
                history: [],
              },
            ],
            total: 1,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={[`/run/${RUN_ID}`]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("check:pytest")).toBeInTheDocument();
    expect(screen.getByText(/suspected_flaky · medium confidence/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Generate Grounded Test" }));
    expect(await screen.findByText(/tests\/test_webhook_sig\.py \(pytest\)/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run in Sandbox" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Approve Test" }));
    const runBtn = await screen.findByRole("button", { name: "Run in Sandbox" });
    expect(runBtn).toBeEnabled();

    await user.click(runBtn);
    expect(await screen.findByText("verifying")).toBeInTheDocument();
  });

  it("isolates Demo Mode on /run/demo-run-001 without real AI or mutation requests", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            session_authenticated: false,
            providers: { google: false, github: true },
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/signin"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    await user.click(await screen.findByRole("button", { name: "Explore Demo Workspace" }));
    const callsBefore = fetchSpy.mock.calls.length;

    const inspectLinks = await screen.findAllByRole("link", { name: "Inspect Run" });
    await user.click(inspectLinks[0]);
    expect(await screen.findByText("Demo sample only")).toBeInTheDocument();
    expect(screen.getByText(/tests\/webhook\.signature\.test\.ts/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate Grounded Test" })).toBeDisabled();
    expect(fetchSpy.mock.calls.length).toBe(callsBefore);
  });

  it.each([
    ["verified"],
    ["verification_failed"],
    ["blocked"],
  ] as const)(
    "polls verifying generated test until terminal status '%s' and stops",
    async (terminalStatus) => {
      let pollCount = 0;
      const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
        const url = String(input);
        if (url.endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`)) {
          pollCount += 1;
          const status = pollCount >= 2 ? terminalStatus : "verifying";
          return new Response(
            JSON.stringify({
              run_id: RUN_ID,
              total: 1,
              items: [
                {
                  test_id: TEST_ID,
                  baseline_run_id: RUN_ID,
                  baseline_commit_sha: SHA,
                  framework: "pytest",
                  target_file_path: "app/webhook.py",
                  test_file_path: "tests/test_webhook_gen.py",
                  target_behavior: "Verify signature",
                  rationale: "Grounded test",
                  test_code: "def test_sig(): assert True\n",
                  content_digest: DIGEST,
                  source_references: ["app/webhook.py:1"],
                  limitations: [],
                  provider: "gemini",
                  model: "gemini-3.1-flash-lite",
                  status,
                  decision_note: null,
                  candidate_run_id: RUN_ID,
                  created_at: "2026-12-18T12:00:00Z",
                  updated_at: "2026-12-18T12:00:00Z",
                },
              ],
            }),
            { status: 200 }
          );
        }
        if (url.includes("/api/v1/flaky-tests")) {
          return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
        }
        return new Response(JSON.stringify({}), { status: 404 });
      });

      render(
        <TestIntelligencePanel
          runId={RUN_ID}
          repoUrl="https://github.com/acme/pay"
          isDemo={false}
          pollIntervalMs={10}
          maxPollAttempts={5}
        />
      );

      expect(await screen.findByText("verifying")).toBeInTheDocument();
      expect(await screen.findByText(terminalStatus)).toBeInTheDocument();

      const callsAtTerminal = fetchSpy.mock.calls.filter(([u]) =>
        String(u).endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`)
      ).length;
      await new Promise((r) => setTimeout(r, 50));
      const callsAfter = fetchSpy.mock.calls.filter(([u]) =>
        String(u).endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`)
      ).length;
      expect(callsAfter).toBe(callsAtTerminal);
    }
  );

  it("recovers from transient poll failure, bounds repeated errors, and cleans up on run switch/unmount", async () => {
    const RUN_B = "660e8400-e29b-41d4-a716-446655440099";
    let callsRunA = 0;
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/generated-tests`)) {
        callsRunA += 1;
        if (callsRunA === 1) {
          return new Response(
            JSON.stringify({
              run_id: RUN_ID,
              total: 1,
              items: [
                {
                  test_id: TEST_ID,
                  baseline_run_id: RUN_ID,
                  baseline_commit_sha: SHA,
                  framework: "pytest",
                  target_file_path: "app/webhook.py",
                  test_file_path: "tests/test_webhook_gen.py",
                  target_behavior: "Verify signature",
                  rationale: "Grounded test",
                  test_code: "def test_sig(): assert True\n",
                  content_digest: DIGEST,
                  source_references: ["app/webhook.py:1"],
                  limitations: [],
                  provider: "gemini",
                  model: "gemini-3.1-flash-lite",
                  status: "verifying",
                  decision_note: null,
                  candidate_run_id: RUN_ID,
                  created_at: "2026-12-18T12:00:00Z",
                  updated_at: "2026-12-18T12:00:00Z",
                },
              ],
            }),
            { status: 200 }
          );
        }
        return new Response(
          JSON.stringify({ error: { code: "SERVER_ERROR", message: "Transient failure" } }),
          { status: 500 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_B}/generated-tests`)) {
        return new Response(JSON.stringify({ run_id: RUN_B, total: 0, items: [] }), { status: 200 });
      }
      if (url.includes("/api/v1/flaky-tests")) {
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    const { rerender, unmount } = render(
      <TestIntelligencePanel
        runId={RUN_ID}
        repoUrl="https://github.com/acme/pay"
        isDemo={false}
        pollIntervalMs={10}
        maxPollAttempts={6}
      />
    );

    expect(await screen.findByText("verifying")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Transient failure/i);
    });
    // 1 initial load + 3 consecutive poll failures = 4 calls max
    expect(callsRunA).toBe(4);

    // Switching runId clears stale items & error and stops polling old run
    rerender(
      <TestIntelligencePanel
        runId={RUN_B}
        repoUrl="https://github.com/acme/pay"
        isDemo={false}
        pollIntervalMs={10}
        maxPollAttempts={6}
      />
    );
    expect(await screen.findByText(/No generated test proposals recorded for this run/i)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    const callsBeforeUnmount = fetchSpy.mock.calls.length;
    unmount();
    await new Promise((r) => setTimeout(r, 40));
    expect(fetchSpy.mock.calls.length).toBe(callsBeforeUnmount);
  });
});
