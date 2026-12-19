import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App.tsx";

describe("PatchReviewPage (/patch-review)", () => {
  afterEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders line-numbered diff preview, expandable explanation, and isolated Demo Mode toast", async () => {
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
      <MemoryRouter initialEntries={["/patch-review"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("region", { name: "Demo patch diff preview" })).toBeInTheDocument();
    const whyBtn = screen.getByRole("button", { name: /Why this patch\?/i });
    expect(whyBtn).toHaveAttribute("aria-expanded", "true");
    expect(
      screen.getByText(/Throw an authentication error immediately when sigHeader is missing/i),
    ).toBeInTheDocument();

    fireEvent.click(whyBtn);
    expect(whyBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(whyBtn);
    expect(whyBtn).toHaveAttribute("aria-expanded", "true");

    fireEvent.click(screen.getByRole("button", { name: "Accept finding" }));
    expect(await screen.findByText(/Sample finding updated/i)).toBeInTheDocument();

    const patchCalls = fetchSpy.mock.calls.filter(([u]) => String(u).includes("/findings"));
    expect(patchCalls).toHaveLength(0);
  });

  it("prevents duplicate finding status submissions while saving and shows error toast on failure", async () => {
    const RUN_ID = "550e8400-e29b-41d4-a716-446655440000";
    const FINDING_ID = "660e8400-e29b-41d4-a716-446655440001";
    let resolvePatch!: (resp: Response) => void;
    const patchPromise = new Promise<Response>((resolve) => {
      resolvePatch = resolve;
    });

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 }),
        );
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              auth_required: false,
              session_authenticated: true,
              providers: { google: false, github: false },
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/runs?")) {
        return Promise.resolve(
          new Response(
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
          ),
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/findings`)) {
        return Promise.resolve(
          new Response(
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
            { status: 200 },
          ),
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/patches`)) {
        return Promise.resolve(
          new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), { status: 200 }),
        );
      }
      if (url.endsWith(`/api/v1/findings/${FINDING_ID}`) && init?.method === "PATCH") {
        return patchPromise;
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });

    render(
      <MemoryRouter initialEntries={["/patch-review"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>,
    );

    const acceptBtn = await screen.findByRole("button", { name: "Accept finding" });
    fireEvent.click(acceptBtn);
    fireEvent.click(acceptBtn);

    const patchCalls = fetchSpy.mock.calls.filter(
      ([u, init]) => String(u).includes(`/api/v1/findings/${FINDING_ID}`) && init?.method === "PATCH",
    );
    expect(patchCalls).toHaveLength(1);

    resolvePatch(
      new Response(
        JSON.stringify({ error: { code: "SERVER_ERROR", message: "Database timeout" } }),
        { status: 500 },
      ),
    );

    expect(await screen.findByText("Update failed")).toBeInTheDocument();
  });
});
