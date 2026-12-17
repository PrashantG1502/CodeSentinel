import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App.tsx';

function mockBaselineApi() {
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = typeof input === 'string' ? input : input.toString();
    if (url.endsWith('/health')) {
      return new Response(
        JSON.stringify({ status: 'ok', database: 'ok' }),
        { status: 200 },
      );
    }
    if (url.includes('/api/v1/auth/providers')) {
      return new Response(
        JSON.stringify({
          auth_required: false,
          providers: { google: false, github: false },
          session_authenticated: false,
        }),
        { status: 200 },
      );
    }
    if (url.includes('/api/v1/runs')) {
      return new Response(
        JSON.stringify({ items: [], total: 0, limit: 20, offset: 0, has_more: false }),
        { status: 200 },
      );
    }
    return new Response(JSON.stringify({}), { status: 404 });
  });
}

describe('AppShell and integrated navigation', () => {
  it('renders CodeSentinel brand, primary navigation items, and navigates across routes including Repositories', async () => {
    mockBaselineApi();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText('CodeSentinel')).toBeInTheDocument();
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Verification Dashboard' }),
    ).toBeInTheDocument();

    const dashboardLink = screen.getByRole('link', { name: 'Dashboard' });
    const repositoriesLink = screen.getByRole('link', { name: 'Repositories' });
    const settingsLink = screen.getByRole('link', { name: 'Settings' });

    expect(dashboardLink).toHaveAttribute('aria-current', 'page');

    fireEvent.click(repositoriesLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Repositories' })).toBeInTheDocument();
    expect(repositoriesLink).toHaveAttribute('aria-current', 'page');
    expect(await screen.findByText('GitHub Authorization Required')).toBeInTheDocument();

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

    await screen.findByRole('heading', { level: 1, name: 'Verification Dashboard' });

    const toggleButton = screen.getByLabelText('Toggle navigation');
    const sidebar = screen.getByRole('complementary', { name: 'Primary navigation' });

    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('open');

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute('aria-expanded', 'true');
    expect(sidebar.className).toContain('open');

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('open');
  });
});
