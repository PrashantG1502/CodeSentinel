import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App.tsx";

describe("ImpactViewPage (/impact)", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders interactive Demo Mode dependency graph, 52/100 risk score, and filters findings on node click", async () => {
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
      <MemoryRouter initialEntries={["/impact"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    const graph = await screen.findByRole("img", {
      name: /Impact dependency graph with 3 files and 2 edges \(Demo Mode sample\)/i,
    });
    expect(graph).toBeInTheDocument();

    const webhookNode = screen.getByRole("button", { name: /webhook\.ts \(High, 1 findings\)/i });
    const retryNode = screen.getByRole("button", { name: /retry\.ts \(Medium, 1 findings\)/i });
    const testNode = screen.getByRole("button", { name: /webhook\.test\.ts \(Test, 0 findings\)/i });
    expect(webhookNode).toBeInTheDocument();
    expect(retryNode).toBeInTheDocument();
    expect(testNode).toBeInTheDocument();

    expect(screen.getByRole("progressbar", { name: "Change-risk score" })).toHaveAttribute(
      "aria-valuenow",
      "52",
    );

    fireEvent.click(webhookNode);
    expect(webhookNode).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Findings in src\/payments\/webhook\.ts \(1\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Clear Selection" }));
    expect(webhookNode).toHaveAttribute("aria-pressed", "false");

    const impactCalls = fetchSpy.mock.calls.filter(([u]) => String(u).includes("/impact"));
    expect(impactCalls).toHaveLength(0);
  });

  it("renders affected file nodes without inventing edges when backend impact endpoint returns 404", async () => {
    const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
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
          { status: 200 },
        );
      }
      if (url.includes("/api/v1/runs?")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                run_id: RUN_ID,
                repo_url: "https://github.com/org/repo",
                commit_sha: "a".repeat(40),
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
          { status: 200 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: "a".repeat(40),
            job_status: "completed",
            test_outcome: "failed",
            summary: "1 failed",
            checks: [],
            findings: [
              {
                finding_id: "f1",
                rule_id: "E501",
                severity: "low",
                title: "Line too long",
                message: "Line exceeds limit",
                file_path: "src/main.py",
                line: 12,
                column: 1,
              },
            ],
            logs_excerpt: null,
            logs_truncated: false,
            metrics: null,
            started_at: null,
            completed_at: null,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/impact"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText(/No verified dependency edges available for this run/i),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /main\.py \(Affected, 1 findings\)/i })).toBeInTheDocument();
  });
});
