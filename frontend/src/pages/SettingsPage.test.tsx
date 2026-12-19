import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { useTheme } from '../hooks/useTheme.ts';
import { SettingsPage } from './SettingsPage.tsx';

function SettingsHarness() {
  const { preference, resolved, setPreference } = useTheme();
  return (
    <SettingsPage
      themePreference={preference}
      resolvedTheme={resolved}
      onChangeTheme={setPreference}
    />
  );
}

describe('SettingsPage (/settings)', () => {
  it('switches themes cleanly and renders non-secret configuration without exposing secrets', async () => {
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

    window.sessionStorage.setItem('codesentinel.bearer_token', 'super-secret-jwt-value');

    render(
      <MemoryRouter initialEntries={['/settings']}>
        <SettingsHarness />
      </MemoryRouter>,
    );

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Workspace Settings' }),
    ).toBeInTheDocument();
    expect(await screen.findByText('API: ok · DB: ok')).toBeInTheDocument();
    expect(screen.getByText('Not signed in')).toBeInTheDocument();
    expect(screen.getByText('Stored in sessionStorage (hidden)')).toBeInTheDocument();
    expect(screen.queryByText('super-secret-jwt-value')).not.toBeInTheDocument();

    const lightBtn = screen.getByRole('button', { name: 'Light' });
    fireEvent.click(lightBtn);
    expect(lightBtn).toHaveAttribute('aria-pressed', 'true');
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');

    const darkBtn = screen.getByRole('button', { name: 'Dark' });
    fireEvent.click(darkBtn);
    expect(darkBtn).toHaveAttribute('aria-pressed', 'true');
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');

    window.sessionStorage.removeItem('codesentinel.bearer_token');
  });

  it('displays authenticated user, GitHub connection status, and supports disconnect', async () => {
    let githubConnected = true;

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
            connected: githubConnected,
            github_login: githubConnected ? 'octocat' : null,
            github_user_id: githubConnected ? '42' : null,
            scopes: githubConnected ? ['read:user', 'repo'] : [],
            updated_at: '2026-12-16T10:00:00Z',
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/connection') && init?.method === 'DELETE') {
        githubConnected = false;
        return new Response(null, { status: 204 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/settings']}>
        <SettingsHarness />
      </MemoryRouter>,
    );

    const authSection = screen.getByRole('region', {
      name: 'Authentication & GitHub Status',
    });
    expect(await within(authSection).findByText('Dev User')).toBeInTheDocument();
    expect(within(authSection).getByText('Connected (@octocat)')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Disconnect GitHub' }));

    expect(await screen.findByText('Not linked')).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(
        ([u, init]) =>
          String(u).endsWith('/api/v1/github/connection') && init?.method === 'DELETE',
      ),
    ).toBe(true);
  });

  it('signs out from Settings and clears the stored bearer token', async () => {
    let authenticated = true;
    let logoutCalled = false;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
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
            providers: { google: false, github: false },
            session_authenticated: authenticated,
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
            auth_provider: 'google',
            workspace_id: null,
            expires_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/github/status')) {
        return new Response(
          JSON.stringify({
            oauth_configured: false,
            connected: false,
            github_login: null,
            github_user_id: null,
            scopes: [],
            updated_at: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith('/api/v1/auth/logout') && init?.method === 'POST') {
        logoutCalled = true;
        authenticated = false;
        return new Response(null, { status: 204 });
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    window.sessionStorage.setItem('codesentinel.bearer_token', 'test-session-token');
    render(
      <MemoryRouter initialEntries={['/settings']}>
        <SettingsHarness />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Dev User')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));

    expect(await screen.findByText('Not signed in')).toBeInTheDocument();
    expect(logoutCalled).toBe(true);
    expect(window.sessionStorage.getItem('codesentinel.bearer_token')).toBeNull();
  });

  it('displays disconnected error states when backend is unreachable and recovers on retry', async () => {
    let shouldFail = true;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (shouldFail) {
        throw new TypeError('Failed to fetch');
      }
      if (url.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            providers: { google: false, github: false },
            session_authenticated: false,
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/settings']}>
        <SettingsHarness />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Backend API unavailable')).toBeInTheDocument();
    expect(screen.getByText('Authentication service unavailable')).toBeInTheDocument();

    shouldFail = false;
    fireEvent.click(screen.getAllByRole('button', { name: 'Recheck connection' })[0]);

    expect(await screen.findByText('API: ok · DB: ok')).toBeInTheDocument();
    expect(screen.getByText('Not signed in')).toBeInTheDocument();
  });
});
