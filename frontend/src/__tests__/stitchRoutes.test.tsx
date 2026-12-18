import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
const FINDING_ID = "660e8400-e29b-41d4-a716-446655440001";
const SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";

function mockStandardApis(
  onPatchFinding?: (body: unknown) => void,
  extraHandler?: (url: string) => Promise<Response | undefined>
) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (extraHandler) {
      const custom = await extraHandler(url);
      if (custom) {
        return custom;
      }
    }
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
    if (url.includes("/api/v1/runs?") || url.endsWith("/api/v1/runs")) {
      return new Response(
        JSON.stringify({
          items: [
            {
              run_id: RUN_ID,
              repo_url: "https://github.com/example-org/codesentinel-sample",
              commit_sha: SHA,
              branch: "main",
              job_status: "completed",
              test_outcome: "failed",
              created_at: "2026-12-18T10:00:00Z",
            },
          ],
          total: 1,
          limit: 20,
          offset: 0,
          has_more: false,
        }),
        { status: 200 }
      );
    }
    if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
      return new Response(
        JSON.stringify({
          run_id: RUN_ID,
          items: [
            {
              finding_id: FINDING_ID,
              run_id: RUN_ID,
              rule_id: "F401",
              severity: "medium",
              status: "open",
              title: "Unused import os",
              message: "`os` imported but unused",
              file_path: "src/app.py",
              line: 1,
              column: 8,
              snippet: "import os",
              suggestion: "Remove unused import os",
              category: "lint",
              resolution_note: null,
              created_at: "2026-12-18T10:00:05Z",
              updated_at: "2026-12-18T10:00:05Z",
            },
          ],
          total: 1,
        }),
        { status: 200 }
      );
    }
    if (url.endsWith(`/api/v1/findings/${FINDING_ID}`) && init?.method === "PATCH") {
      const parsed = JSON.parse(String(init.body));
      onPatchFinding?.(parsed);
      return new Response(
        JSON.stringify({
          finding_id: FINDING_ID,
          run_id: RUN_ID,
          rule_id: "F401",
          severity: "medium",
          status: parsed.status,
          title: "Unused import os",
          message: "`os` imported but unused",
          file_path: "src/app.py",
          line: 1,
          column: 8,
          snippet: "import os",
          suggestion: "Remove unused import os",
          category: "lint",
          resolution_note: parsed.resolution_note ?? null,
          created_at: "2026-12-18T10:00:05Z",
          updated_at: "2026-12-18T10:01:00Z",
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
          checks: [
            { name: "ruff", outcome: "failed", duration_ms: 42, message: "1 issue" },
          ],
          findings: [
            {
              finding_id: FINDING_ID,
              rule_id: "F401",
              severity: "medium",
              title: "Unused import os",
              message: "`os` imported but unused",
              file_path: "src/app.py",
              line: 1,
              column: 8,
            },
          ],
          logs_excerpt: "src/app.py:1:8: F401 unused",
          logs_truncated: false,
          metrics: {
            duration_ms: 42,
            checks_total: 1,
            checks_passed: 0,
            checks_failed: 1,
            checks_error: 0,
            findings_count: 1,
          },
          created_at: "2026-12-18T10:00:00Z",
          completed_at: "2026-12-18T10:00:05Z",
        }),
        { status: 200 }
      );
    }
    if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
      return new Response(
        JSON.stringify({
          run_id: RUN_ID,
          commit_sha: SHA,
          job_status: "completed",
          test_outcome: "failed",
          analysis_status: "completed",
          provider: "gemini",
          model: "gemini-3.1-flash-lite",
          summary: "Ruff flagged an unused import in src/app.py.",
          verified_facts: [
            {
              source: "check",
              summary: "Ruff exited with code 1",
              evidence: "src/app.py:1:8",
            },
          ],
          findings: [],
          rejected_ungrounded_count: 0,
          created_at: "2026-12-18T10:00:06Z",
        }),
        { status: 200 }
      );
    }
    return new Response(JSON.stringify({}), { status: 404 });
  });
}

describe("Stitch redesigned routes (Sign-In, Patch Review, Impact View)", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    vi.resetAllMocks();
  });

  it("renders the dedicated sign-in page outside the dashboard shell", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            session_authenticated: false,
            providers: { google: false, github: false },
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

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Enter your engineering workspace",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("complementary", { name: "Sidebar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: "Account" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open demo workspace" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Google OAuth not configured" })).toBeDisabled();
    expect(screen.getByText("Use a session token instead")).toBeInTheDocument();
  });

  it("rejects a session token unless the backend confirms it", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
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
      return new Response(JSON.stringify({}), { status: 404 });
    });
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/signin"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByRole("heading", { name: "Sign in" });
    await user.click(screen.getByText("Use a session token instead"));
    await user.type(screen.getByLabelText("Session Bearer Token"), "not-a-valid-token");
    await user.click(screen.getByRole("button", { name: "Use session token" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The backend did not accept this session token.",
    );
    expect(window.sessionStorage.getItem("codesentinel.bearer_token")).toBeNull();
    expect(screen.queryByRole("heading", { level: 1, name: "Dashboard" })).not.toBeInTheDocument();
  });

  it("redirects unauthenticated / and clears stale token, then supports full Demo Mode without real mutations", async () => {
    window.sessionStorage.setItem("codesentinel.bearer_token", "stale.invalid.token");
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
            providers: { google: true, github: true },
          }),
          { status: 200 }
        );
      }
      throw new Error(`Unexpected real API call in Demo Mode: ${url}`);
    });
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    // Redirected to /signin and cleared stale token
    expect(await screen.findByText(/Enter your engineering workspace/i)).toBeInTheDocument();
    expect(window.sessionStorage.getItem("codesentinel.bearer_token")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Open demo workspace" }));

    const demoBadges = await screen.findAllByText("DEMO MODE — SAMPLE DATA");
    expect(demoBadges.length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("https://github.com/acme/payment-service").length).toBeGreaterThanOrEqual(1);
    // Navigate to Repositories & Patch Review in Demo Mode
    await user.click(screen.getByRole("link", { name: "Repositories" }));
    expect(await screen.findByText("acme/payment-service")).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Patch Review" }));
    expect(await screen.findByText(/UI preview only — not an applied patch/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Accept finding" }));
    const mutationCalls = fetchSpy.mock.calls.filter(([u]) => {
      const s = String(u);
      return s.includes("/api/v1/findings") || s.includes("/api/v1/runs") || s.includes("/api/v1/github");
    });
    expect(mutationCalls).toHaveLength(0);

    // Exit Demo Mode returns to /signin
    await user.click(screen.getByRole("button", { name: "Exit Demo Mode" }));
    expect(await screen.findByText(/Enter your engineering workspace/i)).toBeInTheDocument();
  });

  it("redirects authenticated user from /signin to dashboard", async () => {
    mockStandardApis();
    render(
      <MemoryRouter initialEntries={["/signin"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByRole("heading", { level: 1, name: "Dashboard" })).toBeInTheDocument();
  });

  it("loads Patch Review, labels preview honestly, and persists finding decisions", async () => {
    let capturedPatch: unknown = null;
    mockStandardApis((body) => {
      capturedPatch = body;
    });
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/patch-review"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText(/UI preview only — not an applied patch/i)).toBeInTheDocument();
    expect(screen.getByText("Remove unused import os")).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Resolution note/i), "Verified safe to clean");
    await user.click(screen.getByRole("button", { name: "Accept finding" }));

    expect(capturedPatch).toEqual({
      status: "accepted",
      resolution_note: "Verified safe to clean",
    });
  });

  it("loads Impact View with affected files, AI facts, and honest fallback notice", async () => {
    mockStandardApis();
    render(
      <MemoryRouter initialEntries={["/impact"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("1. Affected files (1)")).toBeInTheDocument();
    expect(screen.getByText("src/app.py")).toBeInTheDocument();
    expect(screen.getByText("Edges unavailable")).toBeInTheDocument();
    expect(screen.getByText("Ruff exited with code 1")).toBeInTheDocument();
  });

  it("renders repository-derived import edges, direct vs inferred test links, and explainable risk score", async () => {
    mockStandardApis(undefined, async (url) => {
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/impact`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA,
            analysis_scope: "file_imports_and_risk",
            analysis_status: "complete",
            source_access_available: true,
            supported_languages: ["python", "typescript", "javascript"],
            affected_files: ["src/app.py"],
            parsed_files: ["src/app.py", "tests/test_app.py"],
            unsupported_files: [],
            associated_tests: ["tests/test_app.py"],
            edges: [
              {
                source: "src/app.py",
                target: "src/helper.py",
                relationship_type: "direct_import",
                confidence: "high",
                evidence: "Direct import 'src.helper' at line 1.",
                line: 1,
              },
              {
                source: "tests/test_app.py",
                target: "src/app.py",
                relationship_type: "inferred_test_naming",
                confidence: "medium",
                evidence: "Filename 'test_app.py' matches module stem 'app'.",
                line: null,
              },
            ],
            risk: {
              score: 42,
              level: "medium",
              confidence: "high",
              is_estimate: true,
              explanation: "Heuristic change-risk estimate 42/100.",
              factors: [
                {
                  key: "findings",
                  label: "Open/accepted findings severity & volume",
                  points: 5,
                  max_points: 35,
                  status: "observed",
                  evidence: "1 active finding(s) across 1 total recorded.",
                },
              ],
              missing_evidence: [],
            },
            limitations: [],
          }),
          { status: 200 }
        );
      }
      return undefined;
    });

    render(
      <MemoryRouter initialEntries={["/impact"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText("src/app.py → src/helper.py")).toBeInTheDocument();
    expect(screen.getByText(/Direct import · high/i)).toBeInTheDocument();
    expect(screen.getByText(/Inferred naming · medium/i)).toBeInTheDocument();
    expect(screen.getByText("42/100 · medium (high confidence)")).toBeInTheDocument();
    expect(screen.getByText(/Heuristic estimate — not a confirmed defect/i)).toBeInTheDocument();
  });

  it("supports proposing, human-approving, and verifying a candidate patch with comparison", async () => {
    const user = userEvent.setup();
    const PATCH_ID = "990e8400-e29b-41d4-a716-446655440009";
    const DIGEST = "a".repeat(64);
    let patchStatus: "proposed" | "approved" | "verifying" | "verified" = "proposed";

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
      if (url.includes("/api/v1/runs?")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                run_id: RUN_ID,
                repo_url: "https://github.com/acme/sample",
                commit_sha: SHA,
                branch: "main",
                job_status: "completed",
                test_outcome: "failed",
                created_at: "2026-12-18T10:00:00Z",
              },
            ],
            total: 1,
            limit: 20,
            offset: 0,
            has_more: false,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
        return new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/patches`) && (!init?.method || init.method === "GET")) {
        return new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), { status: 200 });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/patches`) && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            patch_id: PATCH_ID,
            baseline_run_id: RUN_ID,
            finding_id: null,
            baseline_commit_sha: SHA,
            title: "Fix unused import",
            unified_diff: "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n-import os",
            diff_digest: DIGEST,
            status: patchStatus,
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
      if (url.endsWith(`/api/v1/patches/${PATCH_ID}/decision`) && init?.method === "POST") {
        patchStatus = "approved";
        return new Response(
          JSON.stringify({
            patch_id: PATCH_ID,
            baseline_run_id: RUN_ID,
            finding_id: null,
            baseline_commit_sha: SHA,
            title: "Fix unused import",
            unified_diff: "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n-import os",
            diff_digest: DIGEST,
            status: "approved",
            decision_note: "Looks safe",
            decided_by_user_id: null,
            decided_at: "2026-12-18T10:02:00Z",
            candidate_run_id: null,
            created_at: "2026-12-18T10:01:00Z",
            updated_at: "2026-12-18T10:02:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/patches/${PATCH_ID}/verify`) && init?.method === "POST") {
        patchStatus = "verified";
        return new Response(
          JSON.stringify({
            patch_id: PATCH_ID,
            baseline_run_id: RUN_ID,
            finding_id: null,
            baseline_commit_sha: SHA,
            title: "Fix unused import",
            unified_diff: "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n-import os",
            diff_digest: DIGEST,
            status: "verifying",
            decision_note: "Looks safe",
            decided_by_user_id: null,
            decided_at: "2026-12-18T10:02:00Z",
            candidate_run_id: RUN_ID,
            created_at: "2026-12-18T10:01:00Z",
            updated_at: "2026-12-18T10:03:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/patches/${PATCH_ID}/comparison`)) {
        return new Response(
          JSON.stringify({
            patch: {
              patch_id: PATCH_ID,
              baseline_run_id: RUN_ID,
              finding_id: null,
              baseline_commit_sha: SHA,
              title: "Fix unused import",
              unified_diff: "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n-import os",
              diff_digest: DIGEST,
              status: patchStatus,
              decision_note: "Looks safe",
              decided_by_user_id: null,
              decided_at: "2026-12-18T10:02:00Z",
              candidate_run_id: patchStatus === "verified" ? RUN_ID : null,
              created_at: "2026-12-18T10:01:00Z",
              updated_at: "2026-12-18T10:03:00Z",
            },
            overall_verdict: patchStatus === "verified" ? "fixed" : "unverified",
            baseline_job_status: "completed",
            baseline_test_outcome: "failed",
            candidate_job_status: patchStatus === "verified" ? "completed" : null,
            candidate_test_outcome: patchStatus === "verified" ? "passed" : null,
            check_deltas: [],
            finding_deltas: [],
            summary:
              patchStatus === "verified"
                ? "Candidate verification finished (passed): verdict=fixed."
                : "Candidate verification has not been queued yet.",
            limitations: [],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/patch-review"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    await user.type(await screen.findByLabelText("Candidate patch title"), "Fix unused import");
    await user.type(screen.getByLabelText("Candidate unified diff"), "--- a/app.py\n+++ b/app.py\n@@ -1 +0,0 @@\n-import os");
    await user.click(screen.getByRole("button", { name: "Propose Candidate Patch" }));

    expect(await screen.findByText("Fix unused import")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Verify Candidate in Sandbox" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Approve Patch" }));
    const verifyBtn = await screen.findByRole("button", { name: "Verify Candidate in Sandbox" });
    expect(verifyBtn).toBeEnabled();

    await user.click(verifyBtn);
    expect(await screen.findByText("Verdict: fixed")).toBeInTheDocument();
  });
});
