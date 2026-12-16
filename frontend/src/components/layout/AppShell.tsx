import { useEffect, useState, type ReactNode } from 'react';
import { FolderGit2, LayoutDashboard, Menu, PlayCircle, Settings, ShieldCheck, X } from 'lucide-react';
import { NavLink, useLocation } from 'react-router-dom';
import './AppShell.css';

export interface AppShellProps {
  pageTitle: string;
  headerActions?: ReactNode;
  children: ReactNode;
}

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
  icon: typeof LayoutDashboard;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Dashboard', end: true, icon: LayoutDashboard },
  { to: '/run/new', label: 'New Verification', icon: PlayCircle },
  { to: '/repositories', label: 'Repositories', icon: FolderGit2 },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export function AppShell({ pageTitle, headerActions, children }: AppShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const location = useLocation();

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
              {NAV_ITEMS.map(({ to, label, end, icon: Icon }) => (
                <li key={to}>
                  <NavLink to={to} end={end} className="cs-nav-link">
                    <Icon size={17} aria-hidden="true" />
                    <span>{label}</span>
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="cs-sidebar-footer">
          <span>Option A · Local Isolated Runner</span>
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
          </div>

          {headerActions && <div className="cs-header-actions">{headerActions}</div>}
        </header>

        <main className="cs-main-content">{children}</main>
      </div>
    </div>
  );
}
