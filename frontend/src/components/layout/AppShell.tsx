import { useCallback, useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { fetchAuthProviders, fetchCurrentUser } from "../../api/auth";
import { fetchHealth } from "../../api/runs";
import type { ThemePreference } from "../../hooks/useTheme";
import type { AuthenticatedUserResponse } from "../../types/contracts";

interface AppShellProps {
  themePreference: ThemePreference;
  resolvedTheme: "light" | "dark";
  onCycleTheme: () => void;
  children: ReactNode;
}

export function AppShell({
  themePreference,
  resolvedTheme,
  onCycleTheme,
  children,
}: AppShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);
  const [currentUser, setCurrentUser] = useState<AuthenticatedUserResponse | null>(null);

  const loadHeaderStatus = useCallback(async () => {
    try {
      const health = await fetchHealth();
      setApiHealthy(health?.status === "ok" && health?.database === "ok");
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
    window.addEventListener("codesentinel:auth-changed", handler);
    return () => window.removeEventListener("codesentinel:auth-changed", handler);
  }, [loadHeaderStatus]);

  useEffect(() => {
    if (!mobileMenuOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileMenuOpen]);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="header-left">
          <button
            type="button"
            className="btn btn-sm mobile-menu-btn"
            aria-label="Toggle navigation"
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((v) => !v)}
          >
            Menu
          </button>
          <NavLink to="/" className="brand-link">
            <span>CodeSentinel</span>
          </NavLink>
          <span
            className={`badge ${
              apiHealthy === null
                ? "badge-neutral"
                : apiHealthy
                  ? "badge-success"
                  : "badge-error"
            }`}
            title="Backend & PostgreSQL readiness (/health)"
          >
            {apiHealthy === null
              ? "api: checking"
              : apiHealthy
                ? "api: ready"
                : "api: offline"}
          </span>
        </div>

        <div className="header-right">
          <button
            type="button"
            className="btn btn-sm"
            onClick={onCycleTheme}
            aria-label={`Theme: ${themePreference}`}
          >
            Theme: {themePreference} ({resolvedTheme})
          </button>
          <NavLink to="/signin" className="btn btn-sm">
            {currentUser ? currentUser.display_name : "Account"}
          </NavLink>
        </div>
      </header>

      <div className="app-body">
        <aside
          className={`app-sidebar ${mobileMenuOpen ? "open" : ""}`}
          aria-label="Primary navigation"
        >
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setMobileMenuOpen(false)}
          >
            Dashboard
          </NavLink>
          <NavLink
            to="/run/new"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setMobileMenuOpen(false)}
          >
            New Verification Run
          </NavLink>
          <NavLink
            to="/repositories"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setMobileMenuOpen(false)}
          >
            Repositories
          </NavLink>
          <NavLink
            to="/settings"
            className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}
            onClick={() => setMobileMenuOpen(false)}
          >
            Settings
          </NavLink>
        </aside>

        <main className="app-main">{children}</main>
      </div>

      <footer className="app-footer">
        <span>CodeSentinel — Isolated Local Runner &amp; Grounded AI Analysis</span>
        <span>Contracts: /api/v1</span>
      </footer>
    </div>
  );
}
