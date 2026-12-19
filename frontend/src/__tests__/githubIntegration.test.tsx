import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { setStoredAccessToken } from "../api/client";

const SHA_MAIN = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678";
const RUN_ID = "550e8400-e29b-41d4-a716-446655440099";

describe("GitHub Integration Repositories Workflow (/repositories)", () => {
  beforeEach(() => {
    setStoredAccessToken(null);
    vi.restoreAllMocks();
  });

  it("lists authorized private repositories, retrieves source code, and launches a verified run", async () => {
    setStoredAccessToken("fake-session-jwt");
    let capturedRunPayload: Record<string, unknown> | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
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
            user_id: "550e8400-e29b-41d4-a716-446655440001",
            email: "octo@example.com",
            display_name: "Octo Dev",
            auth_provider: "github",
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/github/status")) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected: true,
            github_login: "octo-dev",
            github_user_id: "4242",
            scopes: ["read:user", "user:email", "repo"],
            updated_at: "2026-12-16T10:00:00Z",
          }),
          { status: 200 }
        );
      }
      if (
        url.includes("/api/v1/github/repositories") &&
        !url.includes("/branches") &&
        !url.includes("/source")
      ) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 1001,
                owner: "octo-org",
                name: "private-app",
                full_name: "octo-org/private-app",
                private: true,
                default_branch: "main",
                html_url: "https://github.com/octo-org/private-app",
                clone_url: "https://github.com/octo-org/private-app.git",
                description: "Authorized private repo",
                updated_at: "2026-12-16T10:00:00Z",
                permissions: { pull: true, push: true, admin: false },
              },
            ],
            page: 1,
            per_page: 30,
            has_more: false,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/github/repositories/octo-org/private-app/branches")) {
        return new Response(
          JSON.stringify({
            repository: "octo-org/private-app",
            default_branch: "main",
            items: [{ name: "main", commit_sha: SHA_MAIN, protected: true }],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/github/repositories/octo-org/private-app/source")) {
        const parsed = new URL(url);
        const path = parsed.searchParams.get("path") ?? "";
        if (!path) {
          return new Response(
            JSON.stringify({
              repository: "octo-org/private-app",
              ref: SHA_MAIN,
              path: "",
              kind: "tree",
              entries: [
                { name: "app.py", path: "app.py", type: "file", size: 24, sha: "blob1" },
              ],
            }),
            { status: 200 }
          );
        }
        return new Response(
          JSON.stringify({
            repository: "octo-org/private-app",
            ref: SHA_MAIN,
            path: "app.py",
            kind: "file",
            sha: "blob1",
            size: 24,
            encoding: "utf-8",
            content: "print('hello sentinel')",
            truncated: false,
            entries: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/github/runs") && init?.method === "POST") {
        capturedRunPayload = JSON.parse(String(init.body));
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA_MAIN,
            job_status: "queued",
            test_outcome: "not_run",
            created_at: "2026-12-16T10:01:00Z",
          }),
          { status: 201 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            repo_url: "https://github.com/octo-org/private-app",
            commit_sha: SHA_MAIN,
            branch: "main",
            job_status: "queued",
            test_outcome: "not_run",
            runner_id: null,
            error_code: null,
            error_message: null,
            created_at: "2026-12-16T10:01:00Z",
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: null,
            updated_at: "2026-12-16T10:01:00Z",
          }),
          { status: 200 }
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/results`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_ID,
            commit_sha: SHA_MAIN,
            job_status: "queued",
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
      if (url.includes(`/api/v1/runs/${RUN_ID}/findings`)) {
        return new Response(JSON.stringify({ run_id: RUN_ID, items: [], total: 0 }), {
          status: 200,
        });
      }
      if (url.endsWith(`/api/v1/runs/${RUN_ID}/ai-analysis`)) {
        return new Response(JSON.stringify({}), { status: 404 });
      }
      throw new Error(`Unexpected request: ${url}`);
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/repositories"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    expect(await screen.findByText("octo-org/private-app")).toBeInTheDocument();
    expect(screen.getByText("@octo-dev")).toBeInTheDocument();
    expect(screen.getByText("Private")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Inspect & Verify" }));
    expect(await screen.findByRole("button", { name: "app.py" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "app.py" }));
    expect(await screen.findByText("print('hello sentinel')")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Verify Selected Branch" }));
    await waitFor(() => {
      expect(capturedRunPayload).toMatchObject({
        owner: "octo-org",
        repo: "private-app",
        branch: "main",
        commit_sha: SHA_MAIN,
      });
    });
    expect(
      await screen.findByRole("heading", { name: "Verification Run" })
    ).toBeInTheDocument();
    expect(await screen.findByText(RUN_ID)).toBeInTheDocument();
  });

  it("shows connect button for authenticated user without GitHub token and surfaces revoked token error", async () => {
    setStoredAccessToken("fake-session-jwt");
    let connected = true;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return new Response(JSON.stringify({ status: "ok", database: "ok" }), { status: 200 });
      }
      if (url.endsWith("/api/v1/auth/providers")) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: true, github: true },
            session_authenticated: true,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            user_id: "550e8400-e29b-41d4-a716-446655440001",
            email: "user@example.com",
            display_name: "User",
            auth_provider: "google",
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/github/status")) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected,
            github_login: connected ? "revoked-user" : null,
            github_user_id: null,
            scopes: [],
            updated_at: null,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/v1/github/repositories")) {
        return new Response(
          JSON.stringify({
            error: {
              code: "GITHUB_TOKEN_INVALID",
              message: "GitHub authorization token is invalid, expired, or revoked.",
              details: [],
            },
          }),
          { status: 401 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={["/repositories"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    expect(
      await screen.findByText(/GitHub authorization token is invalid, expired, or revoked/i)
    ).toBeInTheDocument();

    connected = false;
    act(() => {
      window.dispatchEvent(new Event("codesentinel:auth-changed"));
    });
    expect(
      await screen.findByRole("button", { name: "Connect GitHub" })
    ).toBeInTheDocument();
  });

  it("ignores stale branch and source responses when switching repositories quickly", async () => {
    let resolveAlphaBranches!: (res: Response) => void;
    let alphaSignalAborted = false;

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
            session_authenticated: true,
            auth_required: true,
            providers: [{ id: "google", name: "Google", enabled: true }],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/api/v1/github/status")) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected: true,
            github_login: "octocat",
            github_user_id: 1,
            scopes: ["repo"],
            updated_at: "2026-12-14T18:00:00Z",
          }),
          { status: 200 }
        );
      }
      if (
        url.includes("/api/v1/github/repositories") &&
        !url.includes("/branches") &&
        !url.includes("/source")
      ) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 101,
                name: "repo-alpha",
                full_name: "octocat/repo-alpha",
                owner: "octocat",
                private: false,
                default_branch: "main",
                html_url: "https://github.com/octocat/repo-alpha",
                description: "First repo",
                updated_at: "2026-12-14T18:00:00Z",
              },
              {
                id: 102,
                name: "repo-beta",
                full_name: "octocat/repo-beta",
                owner: "octocat",
                private: false,
                default_branch: "main",
                html_url: "https://github.com/octocat/repo-beta",
                description: "Second repo",
                updated_at: "2026-12-14T18:00:00Z",
              },
            ],
            page: 1,
            per_page: 20,
            has_next: false,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/octocat/repo-alpha/branches")) {
        init?.signal?.addEventListener("abort", () => {
          alphaSignalAborted = true;
        });
        return new Promise<Response>((resolve) => {
          resolveAlphaBranches = resolve;
        });
      }
      if (url.includes("/octocat/repo-beta/branches")) {
        return new Response(
          JSON.stringify({
            owner: "octocat",
            repo: "repo-beta",
            default_branch: "beta-branch",
            items: [
              {
                name: "beta-branch",
                commit_sha: "b".repeat(40),
                protected: false,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/octocat/repo-beta/source")) {
        return new Response(
          JSON.stringify({
            owner: "octocat",
            repo: "repo-beta",
            ref: "beta-branch",
            commit_sha: "b".repeat(40),
            path: "",
            kind: "tree",
            entries: [
              {
                name: "beta-file.ts",
                path: "beta-file.ts",
                type: "file",
                size: 120,
                sha: "c".repeat(40),
              },
            ],
            content: null,
            encoding: null,
            size: null,
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/repositories"]}>
        <Routes>
          <Route path="*" element={<AppRoutes />} />
        </Routes>
      </MemoryRouter>
    );

    const inspectButtons = await screen.findAllByRole("button", {
      name: /Inspect & Verify/i,
    });
    expect(inspectButtons).toHaveLength(2);

    await user.click(inspectButtons[0]);
    await user.click(inspectButtons[1]);

    expect(await screen.findByText("beta-file.ts")).toBeInTheDocument();
    expect(alphaSignalAborted).toBe(true);

    // Even if the stale alpha response resolves late, it must not overwrite beta state
    await act(async () => {
      resolveAlphaBranches(
        new Response(
          JSON.stringify({
            owner: "octocat",
            repo: "repo-alpha",
            default_branch: "alpha-branch",
            items: [
              {
                name: "alpha-branch",
                commit_sha: "a".repeat(40),
                protected: false,
              },
            ],
          }),
          { status: 200 }
        )
      );
    });

    expect(screen.getByText("beta-file.ts")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /alpha-branch/i })).not.toBeInTheDocument();
  });
});
