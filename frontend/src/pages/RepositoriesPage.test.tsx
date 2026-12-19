import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from '../App.tsx';
import { RepositoriesPage } from './RepositoriesPage.tsx';

const SHA_BRANCH = 'c1c2c3d4e5f60718293a4b5c6d7e8f9012345678';
const RUN_CREATED_ID = '550e8400-e29b-41d4-a716-446655440055';

describe('RepositoriesPage (/repositories)', () => {
  it('shows honest sign-in empty state when unauthenticated', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            providers: { google: false, github: true },
            session_authenticated: false,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/repositories']}>
        <RepositoriesPage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('Sign in to browse authorized GitHub repositories'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sign In / Account' })).toHaveAttribute(
      'href',
      '/signin',
    );
  });

  it('prompts GitHub connection when authenticated but not linked', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: false, github: true },
            session_authenticated: true,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/auth/me')) {
        return new Response(
          JSON.stringify({
            user_id: '11111111-1111-1111-1111-111111111111',
            email: 'dev@example.com',
            display_name: 'Dev User',
            auth_provider: 'github',
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/status')) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected: false,
            github_login: null,
            github_user_id: null,
            scopes: [],
            updated_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/authorize') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            authorize_url: 'javascript:alert(1)',
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/repositories']}>
        <App />
      </MemoryRouter>,
    );

    const connectBtn = await screen.findByRole('button', { name: 'Connect GitHub' });
    fireEvent.click(connectBtn);

    expect(
      await screen.findByText(/unsafe GitHub authorization URL/i),
    ).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(
        ([u, init]) =>
          String(u).endsWith('/api/v1/github/authorize') && init?.method === 'POST',
      ),
    ).toBe(true);
  });

  it('lists authorized GitHub repositories, inspects branches, and triggers a pinned verification run', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: false, github: true },
            session_authenticated: true,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/auth/me')) {
        return new Response(
          JSON.stringify({
            user_id: '11111111-1111-1111-1111-111111111111',
            email: 'dev@example.com',
            display_name: 'Dev User',
            auth_provider: 'github',
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/status')) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected: true,
            github_login: 'octocat',
            github_user_id: '42',
            scopes: ['repo'],
            updated_at: '2026-12-16T10:00:00Z',
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/github/repositories?')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 101,
                owner: 'example-org',
                name: 'codesentinel-sample',
                full_name: 'example-org/codesentinel-sample',
                private: true,
                default_branch: 'main',
                html_url: 'https://github.com/example-org/codesentinel-sample',
                clone_url: 'https://github.com/example-org/codesentinel-sample.git',
                description: 'Sample Python service for verification',
                updated_at: '2026-12-16T10:00:00Z',
                permissions: {
                  pull: true,
                  push: true,
                  admin: false,
                  maintain: false,
                  triage: false,
                },
              },
            ],
            page: 1,
            per_page: 10,
            has_more: false,
          }),
          { status: 200 },
        );
      }
      if (
        url.includes(
          '/api/v1/github/repositories/example-org/codesentinel-sample/branches',
        )
      ) {
        return new Response(
          JSON.stringify({
            repository: 'example-org/codesentinel-sample',
            default_branch: 'main',
            items: [
              {
                name: 'main',
                commit_sha: SHA_BRANCH,
                protected: true,
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/runs') && init?.method === 'POST') {
        return new Response(
          JSON.stringify({
            run_id: RUN_CREATED_ID,
            commit_sha: SHA_BRANCH,
            job_status: 'queued',
            test_outcome: 'not_run',
            created_at: '2026-12-16T10:05:00Z',
          }),
          { status: 201 },
        );
      }
      if (url.endsWith(`/api/v1/runs/${RUN_CREATED_ID}`)) {
        return new Response(
          JSON.stringify({
            run_id: RUN_CREATED_ID,
            repo_url: 'https://github.com/example-org/codesentinel-sample',
            commit_sha: SHA_BRANCH,
            branch: 'main',
            job_status: 'queued',
            test_outcome: 'not_run',
            runner_id: null,
            error_code: null,
            error_message: null,
            created_at: '2026-12-16T10:05:00Z',
            claimed_at: null,
            started_at: null,
            last_heartbeat_at: null,
            completed_at: null,
            updated_at: '2026-12-16T10:05:00Z',
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/repositories']}>
        <App />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('example-org/codesentinel-sample'),
    ).toBeInTheDocument();
    const repoTable = screen.getByRole('table');
    expect(within(repoTable).getByText('Private')).toBeInTheDocument();
    expect(
      within(repoTable).getByText('Sample Python service for verification'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Branches' }));
    expect(await screen.findByText(`Pinned SHA: ${SHA_BRANCH}`)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Verify Selected Branch' }));
    expect(await screen.findByText('Job: Queued')).toBeInTheDocument();

    const ghPost = fetchMock.mock.calls.find(
      ([u, init]) => String(u).endsWith('/api/v1/github/runs') && init?.method === 'POST',
    );
    expect(ghPost).toBeDefined();
    expect(JSON.parse(String(ghPost?.[1]?.body))).toEqual({
      owner: 'example-org',
      repo: 'codesentinel-sample',
      branch: 'main',
      commit_sha: SHA_BRANCH,
    });
  });

  it('displays disconnected error and recovers on retry when repository listing fails', async () => {
    let repoFailedOnce = true;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: true,
            providers: { google: false, github: true },
            session_authenticated: true,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/auth/me')) {
        return new Response(
          JSON.stringify({
            user_id: '11111111-1111-1111-1111-111111111111',
            email: 'dev@example.com',
            display_name: 'Dev User',
            auth_provider: 'github',
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/status')) {
        return new Response(
          JSON.stringify({
            oauth_configured: true,
            connected: true,
            github_login: 'octocat',
            github_user_id: '42',
            scopes: ['repo'],
            updated_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/github/repositories')) {
        if (repoFailedOnce) {
          repoFailedOnce = false;
          throw new TypeError('Failed to fetch');
        }
        return new Response(
          JSON.stringify({ items: [], page: 1, per_page: 10, has_more: false }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/repositories']}>
        <App />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText('GitHub repository service unavailable'),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Recheck connection' }));
    expect(
      await screen.findByText('No matching repositories found'),
    ).toBeInTheDocument();
  });

  it('renders Demo Mode sample repository tree, line-numbered code preview, and sample findings without real API calls', async () => {
    window.sessionStorage.setItem('codesentinel.demo_mode', '1');
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), { status: 200 });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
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
      <MemoryRouter initialEntries={['/repositories']}>
        <App />
      </MemoryRouter>,
    );

    const demoBadges = await screen.findAllByText('DEMO MODE — SAMPLE DATA');
    expect(demoBadges.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Select a sample file to preview')).toBeInTheDocument();

    const webhookFileBtn = screen.getByRole('button', { name: /src\/payments\/webhook\.ts/i });
    fireEvent.click(webhookFileBtn);
    expect(webhookFileBtn).toHaveAttribute('aria-pressed', 'true');
    expect(
      screen.getByRole('region', { name: 'Code preview for src/payments/webhook.ts' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Sample Findings in src\/payments\/webhook\.ts/i)).toBeInTheDocument();
    expect(screen.getByText(/CS-SEC-104/i)).toBeInTheDocument();

    const githubCalls = fetchSpy.mock.calls.filter(([u]) => String(u).includes('/api/v1/github'));
    expect(githubCalls).toHaveLength(0);
    window.sessionStorage.clear();
  });
});
