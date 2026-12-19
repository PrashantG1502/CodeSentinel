import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App.tsx';
import { ErrorBoundary } from './components/common/ErrorBoundary.tsx';

function mockBaselineApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.endsWith('/health')) {
      return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    if (url.endsWith('/api/v1/auth/providers')) {
      return new Response(
        JSON.stringify({
          auth_required: true,
          providers: { google: false, github: false },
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
    if (url.includes('/api/v1/runs')) {
      return new Response(
        JSON.stringify({ items: [], total: 0, limit: 10, offset: 0, has_more: false }),
        { status: 200 },
      );
    }
    return new Response(JSON.stringify({}), { status: 404 });
  });
}

describe('AppShell and integrated navigation', () => {
  it('renders CodeSentinel brand, primary navigation items, and navigates across routes', async () => {
    mockBaselineApi();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText('CodeSentinel')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument();
    expect(await screen.findByText('No recent verification runs')).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Dev User' })).toHaveAttribute(
      'href',
      '/settings',
    );

    const dashboardLink = screen.getByRole('link', { name: 'Dashboard' });
    const newVerificationLink = screen.getByRole('link', { name: 'New Verification' });
    const repositoriesLink = screen.getByRole('link', { name: 'Repositories' });
    const settingsLink = screen.getByRole('link', { name: 'Settings' });

    expect(dashboardLink).toHaveAttribute('aria-current', 'page');

    fireEvent.click(newVerificationLink);
    expect(
      screen.getByRole('heading', { level: 1, name: 'New Verification Run' }),
    ).toBeInTheDocument();
    expect(newVerificationLink).toHaveAttribute('aria-current', 'page');

    fireEvent.click(repositoriesLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Repositories' })).toBeInTheDocument();
    expect(repositoriesLink).toHaveAttribute('aria-current', 'page');
    expect(
      await screen.findByRole('button', { name: 'Connect GitHub' }),
    ).toBeInTheDocument();

    fireEvent.click(settingsLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument();
    expect(settingsLink).toHaveAttribute('aria-current', 'page');
  });

  it('toggles responsive mobile drawer state and closes on Escape', async () => {
    mockBaselineApi();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    await screen.findByText('No recent verification runs');

    const toggleButton = screen.getByLabelText('Open navigation menu');
    const sidebar = screen.getByRole('complementary', { name: 'Sidebar' });

    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('cs-sidebar--open');

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute('aria-expanded', 'true');
    expect(sidebar.className).toContain('cs-sidebar--open');
    const closeDrawerBtn = screen.getByLabelText('Close navigation menu');
    expect(closeDrawerBtn).toHaveFocus();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('cs-sidebar--open');
    expect(toggleButton).toHaveFocus();
  });

  it('provides a working skip-to-main-content link and restores drawer focus on Close button click', async () => {
    mockBaselineApi();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    await screen.findByText('No recent verification runs');

    const skipLink = screen.getByRole('link', { name: 'Skip to main content' });
    const main = screen.getByRole('main', { name: 'Main content' });
    expect(skipLink).toHaveAttribute('href', '#main-content');
    expect(main).toHaveAttribute('id', 'main-content');

    fireEvent.click(skipLink);
    expect(main).toHaveFocus();

    const toggleButton = screen.getByLabelText('Open navigation menu');
    fireEvent.click(toggleButton);
    const closeBtn = screen.getByLabelText('Close navigation menu');
    expect(closeBtn).toHaveFocus();

    // Shift+Tab from first item inside open drawer wraps to last navigation link
    fireEvent.keyDown(window, { key: 'Tab', shiftKey: true });
    expect(screen.getByRole('link', { name: 'Settings' })).toHaveFocus();

    fireEvent.click(closeBtn);
    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(toggleButton).toHaveFocus();
  });

  it('catches unexpected render errors in ErrorBoundary and renders ErrorState', () => {
    const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function Boom(): never {
      throw new Error('Simulated UI crash');
    }

    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    );

    expect(
      screen.getByText(/Unexpected application error/i),
    ).toBeInTheDocument();
    expect(screen.getByText('Simulated UI crash')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
    consoleErrorSpy.mockRestore();
  });

  it('exposes all seven primary routes in the sidebar navigation', async () => {
    mockBaselineApi();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    await screen.findByText('No recent verification runs');

    const expectedRoutes: Array<[string, string]> = [
      ['Dashboard', '/'],
      ['New Verification', '/run/new'],
      ['Repositories', '/repositories'],
      ['Patch Review', '/patch-review'],
      ['Impact View', '/impact'],
      ['Security', '/security'],
      ['Settings', '/settings'],
    ];

    for (const [label, href] of expectedRoutes) {
      expect(screen.getByRole('link', { name: label })).toHaveAttribute('href', href);
    }
  });

  it('reports api: offline when /health fails and notifies on health transitions', async () => {
    let healthy = true;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.endsWith('/health')) {
        if (!healthy) {
          return new Response(JSON.stringify({ status: 'error', database: 'down' }), {
            status: 503,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/api/v1/auth/providers')) {
        return new Response(
          JSON.stringify({
            auth_required: false,
            providers: { google: false, github: false },
            session_authenticated: true,
          }),
          { status: 200 },
        );
      }
      if (url.includes('/api/v1/runs')) {
        return new Response(
          JSON.stringify({ items: [], total: 0, limit: 10, offset: 0, has_more: false }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 404 });
    });

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(await screen.findByText('api: ready')).toBeInTheDocument();

    healthy = false;
    act(() => {
      window.dispatchEvent(new Event('codesentinel:auth-changed'));
    });

    expect(await screen.findByText('api: offline')).toBeInTheDocument();
    expect(await screen.findByText('API unreachable')).toBeInTheDocument();
  });
});
