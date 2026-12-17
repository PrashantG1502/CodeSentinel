import { useCallback, useEffect, useState, type ReactNode } from 'react';
import {
  FolderGit2,
  LayoutDashboard,
  Menu,
  PlayCircle,
  Settings,
  ShieldCheck,
  X,
} from 'lucide-react';
import { NavLink, useLocation } from 'react-router-dom';
import { fetchAuthProviders, fetchCurrentUser } from '../../api/auth.ts';
import { fetchHealth } from '../../api/runs.ts';
import type { ThemePreference } from '../../hooks/useTheme.ts';
import type { AuthenticatedUserResponse } from '../../types/contracts.ts';
import './AppShell.css';

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
  icon: typeof LayoutDashboard;
}

export interface AppShellProps {
  pageTitle?: string;
  headerActions?: ReactNode;
  themePreference?: ThemePreference;
  resolvedTheme?: 'light' | 'dark';
  onCycleTheme?: () => void;
  children: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Dashboard', end: true, icon: LayoutDashboard },
  { to: '/run/new', label: 'New Verification', icon: PlayCircle },
  { to: '/repositories', label: 'Repositories', icon: FolderGit2 },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell({
  pageTitle = 'Dashboard',
  headerActions,
  themePreference = 'dark',
  resolvedTheme = 'dark',
  onCycleTheme,
  children,
}: AppShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);
  const [currentUser, setCurrentUser] = useState<AuthenticatedUserResponse | null>(null);
  const location = useLocation();

  const loadHeaderStatus = useCallback(async () => {
    try {
      const health = await fetchHealth();
      setApiHealthy(health?.status === 'ok' && health?.database === 'ok');
    } catch {
      setApiHealthy(false);
    }

    try {
      const providersStatus = await fetchAuthProviders();
      if (providersStatus?.session_authenticated) {
        const profile = await fetchCurrentUser();
        setCurrentUser(profile ?? null);
      } else {
        setCurrentUser(null);
      }
    } catch {
      setCurrentUser(null);
    }
  }, []);

  useEffect(() => {
    void loadHeaderStatus();
    const handler = () => {
      void loadHeaderStatus();
    };
    window.addEventListener('codesentinel:auth-changed', handler);
    return () => window.removeEventListener('codesentinel:auth-changed', handler);
  }, [loadHeaderStatus]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileNavOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileNavOpen(false);
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mobileNavOpen]);

  return (
    <div className="cs-shell">
      {mobileNavOpen && (
        <div
          className="cs-drawer-backdrop"
          aria-hidden="true"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <aside
        id="primary-sidebar"
        className={`cs-sidebar${mobileNavOpen ? ' cs-sidebar--open' : ''}`}
        aria-label="Sidebar"
      >
        <div>
          <div className="cs-sidebar-brand">
            <span className="cs-brand-mark" aria-hidden="true">
              <ShieldCheck size={18} />
            </span>
            <div className="cs-brand-text">
              <span className="cs-brand-name">CodeSentinel</span>
              <span className="cs-brand-subtitle">Verification Console</span>
            </div>
            <button
              type="button"
              className="cs-sidebar-close"
              aria-label="Close navigation menu"
              onClick={() => setMobileNavOpen(false)}
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>

          <nav aria-label="Primary navigation">
            <ul className="cs-nav-list">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      end={item.end}
                      className="cs-nav-link"
                    >
                      <Icon size={16} aria-hidden="true" />
                      <span>{item.label}</span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </nav>
        </div>

        <div className="cs-sidebar-footer">
          Execution status and test outcome are tracked separately.
        </div>
      </aside>

      <div className="cs-main-column">
        <header className="cs-header">
          <div className="cs-header-left">
            <button
              type="button"
              className="cs-menu-toggle"
              aria-label={mobileNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileNavOpen}
              aria-controls="primary-sidebar"
              onClick={() => setMobileNavOpen((prev) => !prev)}
            >
              <Menu size={18} aria-hidden="true" />
            </button>
            <h1 className="cs-page-title">{pageTitle}</h1>
            <span
              className={`badge ${
                apiHealthy === null
                  ? 'badge-neutral'
                  : apiHealthy
                    ? 'badge-success'
                    : 'badge-error'
              }`}
              title="Backend & PostgreSQL readiness (/health)"
            >
              {apiHealthy === null
                ? 'api: checking'
                : apiHealthy
                  ? 'api: ready'
                  : 'api: offline'}
            </span>
          </div>

          <div className="cs-header-actions">
            {headerActions}
            {onCycleTheme && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={onCycleTheme}
                aria-label={`Theme: ${themePreference}`}
              >
                Theme: {themePreference} ({resolvedTheme})
              </button>
            )}
            <NavLink to="/signin" className="btn btn-sm">
              {currentUser ? currentUser.display_name : 'Account'}
            </NavLink>
          </div>
        </header>

        <main className="cs-main-content">{children}</main>
      </div>
    </div>
  );
}
