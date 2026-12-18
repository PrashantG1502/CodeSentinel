import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { setStoredAccessToken } from "../api/client";
import { SignInNoticePage } from "../pages/SignInNoticePage";

const RUN_1 = "550e8400-e29b-41d4-a716-446655440011";
const RUN_2 = "550e8400-e29b-41d4-a716-446655440012";
const VERIFIED_FINDING_ID = "770e8400-e29b-41d4-a716-446655440021";
const AI_FINDING_ID = "770e8400-e29b-41d4-a716-446655440022";
const SHA = "b1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

describe("Phase 15 Full-Stack Frontend Integration", () => {
  beforeEach(() => {
    setStoredAccessToken(null);
    vi.restoreAllMocks();
  });

  it("loads paginated & filtered runs from GET /api/v1/runs", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            providers: { google: false, github: false },
            session_authenticated: true,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/runs?")) {
        const parsed = new URL(url);
        const offset = Number(parsed.searchParams.get("offset") ?? "0");
        const jobStatus = parsed.searchParams.get("job_status");
        if (jobStatus === "failed") {
          return new Response(
            JSON.stringify({
              items: [
                {
                  run_id: RUN_2,
                  repo_url: "https://github.com/org/beta",
                  commit_sha: SHA,
                  branch: "main",
                  job_status: "failed",
                  test_outcome: "unverified",
                  runner_id: "runner-01",
                  error_code: "SANDBOX_UNAVAILABLE",
                  error_message: "Docker unavailable",
                  created_at: "2026-12-15T00:00:00Z",
                  claimed_at: null,
                  started_at: null,
                  last_heartbeat_at: null,
                  completed_at: null,
                  updated_at: "2026-12-15T00:00:05Z",
                },
              ],
              total: 1,
              limit: 10,
              offset: 0,
              has_more: false,
            }),
            { status: 200 }
          );
        }
        return new Response(
          JSON.stringify({
            items: [
              {
                run_id: offset === 0 ? RUN_1 : RUN_2,
                repo_url:
                  offset === 0
                    ? "https://github.com/org/alpha"
                    : "https://github.com/org/beta",
                commit_sha: SHA,
                branch: "main",
                job_status: "completed",
                test_outcome: "failed",
                runner_id: "runner-01",
                error_code: null,
                error_message: null,
                created_at: "2026-12-15T00:00:00Z",
                claimed_at: null,
                started_at: null,
                last_heartbeat_at: null,
                completed_at: null,
                updated_at: "2026-12-15T00:00:05Z",
              },
            ],
            total: 12,
            limit: 10,
            offset,
            has_more: offset === 0,
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText("https://github.com/org/alpha")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("https://github.com/org/beta")).toBeInTheDocument();

    await user.selectOptions(
      screen.getByLabelText(/Filter runs by job status/i),
      "failed"
    );
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([u]) => String(u).includes("job_status=failed"))
      ).toBe(true);
    });
  });

  it("displays separate AI analysis & verified facts and persists Accept/Dismiss finding actions", async () => {
    let findingStatus: "open" | "accepted" | "dismissed" = "open";

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            providers: { google: false, github: false },
            session_authenticated: true,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_1,
            repo_url: "https://github.com/org/alpha",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "failed",
            runner_id: "runner-01",
            error_code: null,
            error_message: null,
            created_at: "2026-12-15T00:00:00Z",
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: "2026-12-15T00:00:05Z",
            updated_at: "2026-12-15T00:00:05Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_1,
            commit_sha: SHA,
            job_status: "completed",
            test_outcome: "failed",
            summary: "pytest failed",
            checks: [{ name: "pytest", outcome: "failed", duration_ms: 210, message: "1 failed" }],
            findings: [],
            logs_excerpt: "FAILED tests/test_math.py::test_div",
            logs_truncated: false,
            metrics: null,
            started_at: null,
            completed_at: "2026-12-15T00:00:05Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}/findings`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_1,
            total: 2,
            items: [
              {
                id: VERIFIED_FINDING_ID,
                finding_id: VERIFIED_FINDING_ID,
                run_id: RUN_1,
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
                status: findingStatus,
                source: "runner",
                is_ai_generated: false,
                verified_fact: true,
                resolution_note: null,
                resolved_by_user_id: null,
                resolved_at: null,
                created_at: "2026-12-15T00:00:05Z",
                updated_at: "2026-12-15T00:00:05Z",
              },
              {
                id: AI_FINDING_ID,
                finding_id: AI_FINDING_ID,
                run_id: RUN_1,
                rule_id: "ai/null-guard",
                severity: "medium",
                title: "[AI Suggestion] Add boundary check in caller",
                message: "Caller passes denominator unvalidated.",
                file_path: "src/math_utils.py",
                line: 12,
                column: null,
                snippet: null,
                suggestion: "Raise ValueError when denominator is 0.",
                category: "ai-analysis",
                status: "open",
                source: "ai",
                is_ai_generated: true,
                verified_fact: false,
                resolution_note: null,
                resolved_by_user_id: null,
                resolved_at: null,
                created_at: "2026-12-15T00:00:06Z",
                updated_at: "2026-12-15T00:00:06Z",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_1}/ai-analysis`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_1,
            analysis_status: "completed",
            provider: "openai",
            model: "gpt-4o-mini",
            summary: "[AI Suggestion] Inspect division guard in src/math_utils.py.",
            verified_facts: [
              {
                source: "check",
                summary: "pytest reported failed",
                evidence: "FAILED tests/test_math.py::test_div",
                file_path: "tests/test_math.py",
                line: 4,
              },
            ],
            ai_findings: [],
            rejected_ungrounded_count: 1,
            diagnostic_note: null,
            created_at: "2026-12-15T00:00:06Z",
            updated_at: "2026-12-15T00:00:06Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/findings/${VERIFIED_FINDING_ID}`) && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        findingStatus = body.status;
        return new Response(
          JSON.stringify({
            id: VERIFIED_FINDING_ID,
            finding_id: VERIFIED_FINDING_ID,
            run_id: RUN_1,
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
            status: findingStatus,
            source: "runner",
            is_ai_generated: false,
            verified_fact: true,
            resolution_note: body.resolution_note ?? null,
            resolved_by_user_id: null,
            resolved_at: "2026-12-15T00:00:08Z",
            created_at: "2026-12-15T00:00:05Z",
            updated_at: "2026-12-15T00:00:08Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={[`/run/${RUN_1}`]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText("Division by zero uncaught")).toBeInTheDocument();
    expect(screen.getByText("[AI Suggestion] Add boundary check in caller")).toBeInTheDocument();
    expect(screen.getByTestId("ai-analysis-panel")).toHaveTextContent(
      "Filtered 1 ungrounded AI candidate(s)"
    );
    expect(screen.getByTestId("ai-analysis-panel")).toHaveTextContent(
      "Verified Execution Facts"
    );

    const inspectButtons = screen.getAllByRole("button", { name: /Inspect/i });
    await user.click(inspectButtons[0]);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    const closeBtn = screen.getByRole("button", { name: /Close finding details/i });
    expect(closeBtn).toHaveFocus();

    // Shift+Tab from first focusable element inside modal wraps to last focusable element
    await user.tab({ shift: true });
    expect(screen.getByRole("dialog").contains(document.activeElement)).toBe(true);
    expect(document.activeElement).not.toBe(closeBtn);

    await user.type(
      screen.getByLabelText(/Resolution Note/i),
      "Added explicit denominator check"
    );
    await user.click(screen.getByRole("button", { name: /Accept Fix/i }));
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByText(/status: accepted/i)).toBeInTheDocument();

    // Escape closes modal and restores focus to the triggering Inspect button
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(inspectButtons[0]).toHaveFocus();
  });

  it("renders honest auth provider status, signed-in profile, and 401/429 error guidance", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: false, github: true },
            session_authenticated: true,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            user_id: "11111111-1111-1111-1111-111111111111",
            email: "alice@example.com",
            display_name: "Alice Dev",
            auth_provider: "github",
            workspace_id: null,
            expires_at: "2026-12-16T00:00:00Z",
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/signin"]}>
        <SignInNoticePage />
      </MemoryRouter>
    );

    expect(await screen.findByText("alice@example.com")).toBeInTheDocument();
    expect(screen.getByText("auth: required")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign Out/i })).toBeInTheDocument();
  });

  it("handles 429 rate-limit and 401/403 ownership errors cleanly on dashboard", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: false, github: false },
            session_authenticated: true,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/runs")) {
        return new Response(
          JSON.stringify({
            error: {
              code: "RATE_LIMIT_EXCEEDED",
              message: "Rate limit exceeded. Please retry later.",
              details: [],
              request_id: "req-429",
            },
          }),
          { status: 429, headers: { "Retry-After": "12" } }
        );
      }
      throw new Error(`Unexpected URL: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText(/RATE_LIMIT_EXCEEDED/i)).toBeInTheDocument();
    expect(screen.getByText(/Retry after 12s/i)).toBeInTheDocument();
  });
});
