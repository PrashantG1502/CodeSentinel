import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const RUN_ID = "770e8400-e29b-41d4-a716-446655440000";
const FINDING_ID = "880e8400-e29b-41d4-a716-446655440001";
const SHA = "d".repeat(40);

describe("Repository Security Page (/security)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders empty state and recovers from API error on retry", async () => {
    const user = userEvent.setup();
    let shouldFail = true;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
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
      if (url.includes("/api/v1/security/scans?")) {
        if (shouldFail) {
          return new Response(
            JSON.stringify({ error: { code: "INTERNAL_ERROR", message: "Scan list failed" } }),
            { status: 500 }
          );
        }
        return new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 });
      }
      if (url.includes("/api/v1/github/repositories")) {
        return new Response(JSON.stringify({ items: [], page: 1, per_page: 30, has_more: false }), { status: 200 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/security"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      await screen.findByText(/Unable to load repository security data/i)
    ).toBeInTheDocument();
    shouldFail = false;
    await user.click(screen.getByRole("button", { name: /Retry/i }));
    expect(await screen.findByText("No security scans recorded yet")).toBeInTheDocument();
  });

  it("initiates a security scan, shows scanner coverage, filters findings, and persists triage", async () => {
    const user = userEvent.setup();
    let hasScan = false;
    let patchedStatus: string | null = null;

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
            providers: { google: false, github: true },
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/github/repositories")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 1,
                owner: "acme",
                name: "payment-service",
                full_name: "acme/payment-service",
                private: true,
                default_branch: "main",
                html_url: "https://github.com/acme/payment-service",
                clone_url: "https://github.com/acme/payment-service.git",
                description: "Payments",
                updated_at: "2026-12-18T10:00:00Z",
                permissions: { pull: true, push: false, admin: false },
              },
            ],
            page: 1,
            per_page: 30,
            has_more: false,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/security/scans") && init?.method === "POST") {
        hasScan = true;
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            job_status: "queued",
            test_outcome: "not_run",
            created_at: "2026-12-18T10:00:00Z",
          }),
          { status: 201 }
        );
      }
      if (url.includes("/api/v1/security/scans?")) {
        return new Response(
          JSON.stringify({
            items: hasScan
              ? [
                  {
                    run_id: RUN_ID,
                    repo_url: "https://github.com/acme/payment-service",
                    commit_sha: SHA,
                    branch: "main",
                    job_status: "completed",
                    test_outcome: "failed",
                    checks_requested: ["ruff_security", "secret_scan"],
                    severity_counts: { critical: 0, high: 1, medium: 0, low: 0, info: 0, total_open: 1 },
                    created_at: "2026-12-18T10:00:00Z",
                    completed_at: "2026-12-18T10:00:10Z",
                  },
                ]
              : [],
            total: hasScan ? 1 : 0,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/security/scans/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/acme/payment-service",
            commit_sha: SHA,
            branch: "main",
            job_status: "completed",
            test_outcome: "failed",
            error_code: null,
            error_message: null,
            scanners: [
              { name: "ruff_security", status: "failed", duration_ms: 120, message: "1 finding" },
              { name: "secret_scan", status: "passed", duration_ms: 80, message: "0 secrets" },
            ],
            findings: [
              {
                id: FINDING_ID,
                finding_id: FINDING_ID,
                run_id: RUN_ID,
                rule_id: "ruff/S603",
                severity: "high",
                title: "ruff/S603: subprocess call",
                message: "Check for execution of untrusted input",
                file_path: "app/exec.py",
                line: 14,
                column: 5,
                snippet: null,
                suggestion: "Avoid shell=True and validate arguments.",
                category: "security",
                status: patchedStatus ?? "open",
                source: "runner",
                is_ai_generated: false,
                verified_fact: true,
                resolution_note: null,
                resolved_by_user_id: null,
                resolved_at: null,
                created_at: "2026-12-18T10:00:05Z",
                updated_at: "2026-12-18T10:00:05Z",
              },
            ],
            posture: {
              status: "scored",
              score: 85,
              level: "high",
              is_estimate: true,
              executed_scanners: 2,
              requested_scanners: 2,
              explanation: "Posture score 85/100 (2/2 scanners executed; 1 open/accepted finding(s)).",
              limitations: ["A clean scan covers only the executed rulesets and does not prove the repository is completely secure."],
            },
            created_at: "2026-12-18T10:00:00Z",
            completed_at: "2026-12-18T10:00:10Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/findings/${FINDING_ID}`) && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        patchedStatus = body.status;
        return new Response(
          JSON.stringify({
            id: FINDING_ID,
            finding_id: FINDING_ID,
            run_id: RUN_ID,
            rule_id: "ruff/S603",
            severity: "high",
            title: "ruff/S603: subprocess call",
            message: "Check for execution of untrusted input",
            file_path: "app/exec.py",
            line: 14,
            column: 5,
            snippet: null,
            suggestion: "Avoid shell=True and validate arguments.",
            category: "security",
            status: body.status,
            source: "runner",
            is_ai_generated: false,
            verified_fact: true,
            resolution_note: null,
            resolved_by_user_id: null,
            resolved_at: null,
            created_at: "2026-12-18T10:00:05Z",
            updated_at: "2026-12-18T10:00:15Z",
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/security"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("No security scans recorded yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Run Security Scan" }));

    expect(await screen.findByText("85/100 · high")).toBeInTheDocument();
    expect(screen.getByText("ruff/S603: subprocess call")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter findings by severity"), "critical");
    expect(screen.getByText("No findings match the current severity filter.")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter findings by severity"), "all");
    await user.click(screen.getAllByRole("button", { name: "Accept" })[0]);
    expect(patchedStatus).toBe("accepted");
  });

  it("isolates Demo Mode on /security without making real scan or mutation requests", async () => {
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

    await user.click(await screen.findByRole("button", { name: "Open demo workspace" }));
    const callsBeforeSecurity = fetchSpy.mock.calls.length;

    await user.click(await screen.findByRole("link", { name: "Security" }));
    expect(await screen.findByText("Disabled in Demo Mode")).toBeInTheDocument();
    expect(screen.getByText(/85\/100 · high/i)).toBeInTheDocument();

    await user.click(screen.getAllByRole("button", { name: "Accept" })[0]);
    expect(fetchSpy.mock.calls.length).toBe(callsBeforeSecurity);
  });

  it("renders security posture gauge and 3-scanner coverage matrix in Demo Mode without backend calls", async () => {
    window.sessionStorage.setItem("codesentinel.demo_mode", "1");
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
            providers: { google: false, github: false },
          }),
          { status: 200 },
        );
      }
      throw new Error(`Unexpected real API call in Demo Mode: ${url}`);
    });

    render(
      <MemoryRouter initialEntries={["/security"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("progressbar", { name: "Security posture score" })).toHaveAttribute(
      "aria-valuenow",
      "85",
    );
    expect(screen.getByText("ruff_security")).toBeInTheDocument();
    expect(screen.getByText("secret_scan")).toBeInTheDocument();
    expect(screen.getByText("npm_audit")).toBeInTheDocument();
    expect(screen.getByText("Not requested in this scan")).toBeInTheDocument();
    expect(
      fetchSpy.mock.calls.some(([u]) => String(u).includes("/api/v1/security")),
    ).toBe(false);
    window.sessionStorage.clear();
  });
});
