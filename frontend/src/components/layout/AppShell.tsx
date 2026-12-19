import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import {
  Activity,
  CheckCircle2,
  FlaskConical,
  FolderGit2,
  GitPullRequest,
  LayoutDashboard,
  Loader2,
  Menu,
  Monitor,
  Moon,
  PlayCircle,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sun,
  User,
  WifiOff,
  X,
} from 'lucide-react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { fetchAuthProviders, fetchCurrentUser } from '../../api/auth.ts';
import { fetchHealth } from '../../api/runs.ts';
import { useOptionalDemo } from '../../demo/DemoContext.tsx';
import type { ThemePreference } from '../../hooks/useTheme.ts';
import type { AuthenticatedUserResponse } from '../../types/contracts.ts';
import { useOptionalToast } from '../common/ToastProvider.tsx';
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
  { to: '/patch-review', label: 'Patch Review', icon: GitPullRequest },
  { to: '/impact', label: 'Impact View', icon: Activity },
  { to: '/security', label: 'Security', icon: ShieldAlert },
  { to: '/settings', label: 'Settings', icon: Settings },
];

const DRAWER_FOCUSABLE_SELECTOR =
  'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])';

function renderThemeIcon(preference: ThemePreference) {
  if (preference === 'light') {
    return <Sun size={14} aria-hidden="true" />;
  }
  if (preference === 'dark') {
    return <Moon size={14} aria-hidden="true" />;
  }
  return <Monitor size={14} aria-hidden="true" />;
}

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
  const navigate = useNavigate();
  const demo = useOptionalDemo();
  const toast = useOptionalToast();

  const mainRef = useRef<HTMLElement | null>(null);
  const sidebarRef = useRef<HTMLElement | null>(null);
  const menuToggleRef = useRef<HTMLButtonElement | null>(null);
  const drawerCloseRef = useRef<HTMLButtonElement | null>(null);
  const restoreTriggerFocusRef = useRef(false);
  const wasMobileNavOpenRef = useRef(false);
  const isMountedRef = useRef(true);
  const statusReqIdRef = useRef(0);
  const prevApiHealthyRef = useRef<boolean | null>(null);

  const loadHeaderStatus = useCallback(async () => {
    const reqId = ++statusReqIdRef.current;

    try {
      const health = await fetchHealth();
      if (!isMountedRef.current || reqId !== statusReqIdRef.current) {
        return;
      }
      const nextHealthy = health?.status === 'ok' && health?.database === 'ok';
      const prevHealthy = prevApiHealthyRef.current;
      prevApiHealthyRef.current = nextHealthy;
      setApiHealthy(nextHealthy);

      if (prevHealthy !== null && prevHealthy !== nextHealthy) {
        if (nextHealthy) {
          toast?.notify({
            tone: 'success',
            title: 'API reconnected',
            message: 'Backend and database readiness checks are healthy again.',
          });
        } else {
          toast?.notify({
            tone: 'warning',
            title: 'API offline',
            message: 'Backend or database readiness check reported unavailable.',
          });
        }
      }
    } catch {
      if (!isMountedRef.current || reqId !== statusReqIdRef.current) {
        return;
      }
      const prevHealthy = prevApiHealthyRef.current;
      prevApiHealthyRef.current = false;
      setApiHealthy(false);

      if (prevHealthy === true) {
        toast?.notify({
          tone: 'error',
          title: 'API unreachable',
          message: 'Lost connection to the backend health endpoint (/health).',
        });
      }
    }

    try {
      const providersStatus = await fetchAuthProviders();
      if (!isMountedRef.current || reqId !== statusReqIdRef.current) {
        return;
      }
      if (providersStatus?.session_authenticated) {
        const profile = await fetchCurrentUser();
        if (!isMountedRef.current || reqId !== statusReqIdRef.current) {
          return;
        }
        setCurrentUser(profile ?? null);
      } else {
        setCurrentUser(null);
      }
    } catch {
      if (!isMountedRef.current || reqId !== statusReqIdRef.current) {
        return;
      }
      setCurrentUser(null);
    }
  }, [toast]);

  useEffect(() => {
    isMountedRef.current = true;
    void loadHeaderStatus();
    const handler = () => {
      void loadHeaderStatus();
    };
    window.addEventListener('codesentinel:auth-changed', handler);
    return () => {
      isMountedRef.current = false;
      window.removeEventListener('codesentinel:auth-changed', handler);
    };
  }, [loadHeaderStatus]);

  const closeMobileDrawer = useCallback((restoreFocus: boolean) => {
    restoreTriggerFocusRef.current = restoreFocus;
    setMobileNavOpen(false);
  }, []);

  useEffect(() => {
    restoreTriggerFocusRef.current = false;
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (mobileNavOpen) {
      wasMobileNavOpenRef.current = true;
      drawerCloseRef.current?.focus();
    } else if (wasMobileNavOpenRef.current) {
      wasMobileNavOpenRef.current = false;
      if (restoreTriggerFocusRef.current) {
        restoreTriggerFocusRef.current = false;
        menuToggleRef.current?.focus();
      }
    }
  }, [mobileNavOpen]);

  useEffect(() => {
    if (!mobileNavOpen) {
      return;
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeMobileDrawer(true);
        return;
      }

      if (event.key === 'Tab' && sidebarRef.current) {
        const focusable = Array.from(
          sidebarRef.current.querySelectorAll<HTMLElement>(DRAWER_FOCUSABLE_SELECTOR),
        );
        if (focusable.length === 0) {
          return;
        }
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const active = document.activeElement;

        if (event.shiftKey) {
          if (active === first || !sidebarRef.current.contains(active)) {
            event.preventDefault();
            last.focus();
          }
        } else if (active === last || !sidebarRef.current.contains(active)) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mobileNavOpen, closeMobileDrawer]);

  return (
    <div className="cs-shell">
      <a
        href="#main-content"
        className="cs-skip-link"
        onClick={(event) => {
          event.preventDefault();
          mainRef.current?.focus();
        }}
      >
        Skip to main content
      </a>

      {mobileNavOpen && (
        <div
          className="cs-drawer-backdrop"
          aria-hidden="true"
          onClick={() => closeMobileDrawer(true)}
        />
      )}

      <aside
        id="primary-sidebar"
        ref={sidebarRef}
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
              ref={drawerCloseRef}
              type="button"
              className="cs-sidebar-close"
              aria-label="Close navigation menu"
              onClick={() => closeMobileDrawer(true)}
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
              ref={menuToggleRef}
              type="button"
              className="cs-menu-toggle"
              aria-label="Open navigation menu"
              aria-expanded={mobileNavOpen}
              aria-controls="primary-sidebar"
              onClick={() => {
                if (mobileNavOpen) {
                  closeMobileDrawer(true);
                } else {
                  setMobileNavOpen(true);
                }
              }}
            >
              <Menu size={18} aria-hidden="true" />
            </button>
            <h1 className="cs-page-title">{pageTitle}</h1>
            <div className="cs-header-statuses">
              {demo?.isDemoMode ? (
                <span
                  className="badge badge-warning cs-demo-badge"
                  role="status"
                  title="Local sample workspace — no real mutations are sent"
                >
                  <FlaskConical size={12} aria-hidden="true" />
                  <span>DEMO MODE — SAMPLE DATA</span>
                </span>
              ) : null}
              <span
                className={`badge ${
                  apiHealthy === null
                    ? 'badge-neutral'
                    : apiHealthy
                      ? 'badge-success'
                      : 'badge-error'
                }`}
                role="status"
                aria-live="polite"
                title="Backend & PostgreSQL readiness (/health)"
              >
                {apiHealthy === null ? (
                  <Loader2 size={12} aria-hidden="true" className="cs-spinner" />
                ) : apiHealthy ? (
                  <CheckCircle2 size={12} aria-hidden="true" />
                ) : (
                  <WifiOff size={12} aria-hidden="true" />
                )}
                <span>
                  {apiHealthy === null
                    ? 'api: checking'
                    : apiHealthy
                      ? 'api: ready'
                      : 'api: offline'}
                </span>
              </span>
            </div>
          </div>

          <div className="cs-header-actions">
            {headerActions}
            {demo?.isDemoMode ? (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  demo.exitDemoMode();
                  toast?.notify({
                    tone: 'info',
                    message: 'Exited Demo Mode — returned to sign-in.',
                  });
                  navigate('/signin');
                }}
              >
                Exit Demo Mode
              </button>
            ) : null}
            {onCycleTheme && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={onCycleTheme}
                aria-label={`Theme: ${themePreference}`}
                title={`Theme preference: ${themePreference} (resolved: ${resolvedTheme})`}
              >
                {renderThemeIcon(themePreference)}
                <span>Theme: {themePreference} ({resolvedTheme})</span>
              </button>
            )}
            <NavLink to={currentUser ? '/settings' : '/signin'} className="btn btn-sm">
              <User size={14} aria-hidden="true" />
              <span>{currentUser ? currentUser.display_name : 'Account'}</span>
            </NavLink>
          </div>
        </header>

        <main
          id="main-content"
          ref={mainRef}
          tabIndex={-1}
          aria-label="Main content"
          className="cs-main-content"
        >
          <div key={location.pathname} className="cs-route-view">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
