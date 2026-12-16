import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { App } from './App.tsx';

function mockHealthOk() {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(JSON.stringify({ status: 'ok', database: 'ok' }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    }),
  );
}

describe('AppShell and navigation', () => {
  it('renders CodeSentinel brand, primary navigation items, and navigates across routes', async () => {
    mockHealthOk();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText('CodeSentinel')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument();
    expect(
      await screen.findByText('No verification runs tracked in this session'),
    ).toBeInTheDocument();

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
    expect(screen.getByText('Repositories workspace placeholder')).toBeInTheDocument();

    fireEvent.click(settingsLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument();
    expect(settingsLink).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('Settings placeholder')).toBeInTheDocument();
  });

  it('toggles responsive mobile drawer state and closes on Escape', async () => {
    mockHealthOk();
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    await screen.findByText('No verification runs tracked in this session');

    const toggleButton = screen.getByLabelText('Open navigation menu');
    const sidebar = screen.getByRole('complementary', { name: 'Sidebar' });

    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('cs-sidebar--open');

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute('aria-expanded', 'true');
    expect(sidebar.className).toContain('cs-sidebar--open');

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(toggleButton).toHaveAttribute('aria-expanded', 'false');
    expect(sidebar.className).not.toContain('cs-sidebar--open');
  });
});
