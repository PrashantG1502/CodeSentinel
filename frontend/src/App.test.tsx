import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { App } from './App.tsx';

describe('AppShell and navigation', () => {
  it('renders CodeSentinel brand, primary navigation items, and navigates across routes', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByText('CodeSentinel')).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Dashboard' })).toBeInTheDocument();

    const dashboardLink = screen.getByRole('link', { name: 'Dashboard' });
    const repositoriesLink = screen.getByRole('link', { name: 'Repositories' });
    const settingsLink = screen.getByRole('link', { name: 'Settings' });

    expect(dashboardLink).toHaveAttribute('aria-current', 'page');

    fireEvent.click(repositoriesLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Repositories' })).toBeInTheDocument();
    expect(repositoriesLink).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('Repositories workspace placeholder')).toBeInTheDocument();

    fireEvent.click(settingsLink);
    expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument();
    expect(settingsLink).toHaveAttribute('aria-current', 'page');
    expect(screen.getByText('Settings placeholder')).toBeInTheDocument();
  });

  it('toggles responsive mobile drawer state and closes on Escape', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    );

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
