import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { fetchAuthProviders, fetchCurrentUser, logoutSession } from '../api/auth.ts';
import { getApiBaseUrl, getStoredAccessToken, setStoredAccessToken } from '../api/client.ts';
import { getRuntimeConfig } from '../api/config.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { disconnectGitHub, fetchGitHubStatus } from '../api/github.ts';
import { fetchHealth } from '../api/runs.ts';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { EmptyState } from '../components/states/EmptyState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import '../components/ui.css';
import type { ThemePreference } from '../hooks/useTheme.ts';
import type {
  AuthenticatedUserResponse,
  AuthProvidersStatusResponse,
  GitHubConnectionStatusResponse,
  HealthResponse,
} from '../types/contracts.ts';
import { formatRunTimestamp } from '../utils/formatters.ts';

interface SettingsPageProps {
  themePreference: ThemePreference;
  resolvedTheme: 'light' | 'dark';
  onChangeTheme: (pref: ThemePreference) => void;
}

const THEME_OPTIONS: Array<{ value: ThemePreference; label: string; hint: string }> = [
  { value: 'system', label: 'System', hint: 'Match OS light or dark preference' },
  { value: 'light', label: 'Light', hint: 'Light workspace surface' },
  { value: 'dark', label: 'Dark', hint: 'Dark workspace surface' },
];

export function SettingsPage({
  themePreference,
  resolvedTheme,
  onChangeTheme,
}: SettingsPageProps) {
  const runtime = getRuntimeConfig();
  const hasSessionToken = Boolean(getStoredAccessToken());

  const [loading, setLoading] = useState(true);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<unknown>(null);

  const [providersStatus, setProvidersStatus] =
    useState<AuthProvidersStatusResponse | null>(null);
  const [user, setUser] = useState<AuthenticatedUserResponse | null>(null);
  const [githubStatus, setGithubStatus] =
    useState<GitHubConnectionStatusResponse | null>(null);
  const [authError, setAuthError] = useState<unknown>(null);
  const [disconnectingGitHub, setDisconnectingGitHub] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const loadSettingsStatus = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setHealthError(null);
    setAuthError(null);

    try {
      const [healthSettlement, providersSettlement] = await Promise.allSettled([
        fetchHealth(controller.signal),
        fetchAuthProviders(controller.signal),
      ]);

      if (controller.signal.aborted) {
        return;
      }

      if (healthSettlement.status === 'fulfilled') {
        setHealth(healthSettlement.value);
      } else {
        setHealth(null);
        if (
          !(
            (isApiError(healthSettlement.reason) &&
              healthSettlement.reason.kind === 'aborted') ||
            (healthSettlement.reason instanceof DOMException &&
              healthSettlement.reason.name === 'AbortError')
          )
        ) {
          setHealthError(healthSettlement.reason);
        }
      }

      if (providersSettlement.status === 'fulfilled') {
        const providerInfo = providersSettlement.value;
        setProvidersStatus(providerInfo);

        if (providerInfo.session_authenticated) {
          const [userSettlement, ghSettlement] = await Promise.allSettled([
            fetchCurrentUser(controller.signal),
            fetchGitHubStatus(controller.signal),
          ]);
          if (controller.signal.aborted) {
            return;
          }
          setUser(
            userSettlement.status === 'fulfilled' ? userSettlement.value : null,
          );
          if (ghSettlement.status === 'fulfilled') {
            setGithubStatus(ghSettlement.value);
          } else {
            setGithubStatus(null);
            if (userSettlement.status === 'rejected') {
              setAuthError(userSettlement.reason);
            }
          }
        } else {
          setUser(null);
          setGithubStatus(null);
        }
      } else {
        setProvidersStatus(null);
        setUser(null);
        setGithubStatus(null);
        if (
          !(
            (isApiError(providersSettlement.reason) &&
              providersSettlement.reason.kind === 'aborted') ||
            (providersSettlement.reason instanceof DOMException &&
              providersSettlement.reason.name === 'AbortError')
          )
        ) {
          setAuthError(providersSettlement.reason);
        }
      }
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadSettingsStatus();
    const handler = () => {
      void loadSettingsStatus();
    };
    window.addEventListener('codesentinel:auth-changed', handler);
    return () => {
      abortRef.current?.abort();
      window.removeEventListener('codesentinel:auth-changed', handler);
    };
  }, [loadSettingsStatus]);

  const handleDisconnectGitHub = async () => {
    if (disconnectingGitHub) {
      return;
    }
    setDisconnectingGitHub(true);
    setAuthError(null);
    try {
      await disconnectGitHub();
      await loadSettingsStatus();
    } catch (err) {
      setAuthError(err);
    } finally {
      setDisconnectingGitHub(false);
    }
  };

  const handleSignOut = async () => {
    if (signingOut) {
      return;
    }
    setSigningOut(true);
    setAuthError(null);
    try {
      await logoutSession();
      setStoredAccessToken(null);
      window.dispatchEvent(new Event('codesentinel:auth-changed'));
    } catch (err) {
      setAuthError(err);
    } finally {
      setSigningOut(false);
    }
  };

  const healthApiErr = isApiError(healthError) ? healthError : null;
  const isHealthDisconnected =
    healthApiErr?.kind === 'network_unavailable' ||
    healthApiErr?.statusCode === 503 ||
    (health !== null && (health.status !== 'ok' || health.database !== 'ok'));

  const authApiErr = isApiError(authError) ? authError : null;
  const isAuthDisconnected =
    authApiErr?.kind === 'network_unavailable' || authApiErr?.statusCode === 503;

  return (
    <section aria-labelledby="settings-section-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="settings-section-heading" className="cs-card-title">
            Workspace Settings
          </h2>
          <p className="cs-help" style={{ margin: '4px 0 0' }}>
            Configure display theme, inspect non-secret API runtime settings, and review authentication status.
          </p>
        </div>
        <button
          type="button"
          className="cs-button"
          onClick={() => void loadSettingsStatus()}
          disabled={loading}
        >
          {loading ? 'Refreshing...' : 'Refresh status'}
        </button>
      </div>

      <section className="cs-card cs-stack" aria-labelledby="theme-preference-heading">
        <div className="cs-row-between">
          <div>
            <h2 id="theme-preference-heading" className="cs-card-title">
              Theme Preference
            </h2>
            <p className="cs-help" style={{ margin: '4px 0 0' }}>
              Hybrid theme supports system preference or explicit light/dark override
              (currently rendering: <strong>{resolvedTheme}</strong>).
            </p>
          </div>
          <span className="cs-badge cs-badge--neutral">
            Active: {themePreference} ({resolvedTheme})
          </span>
        </div>

        <div className="cs-row" role="group" aria-label="Theme mode selection">
          {THEME_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={`cs-button ${themePreference === option.value ? 'cs-button--primary' : ''}`}
              onClick={() => onChangeTheme(option.value)}
              aria-pressed={themePreference === option.value}
              title={option.hint}
            >
              {option.label}
            </button>
          ))}
        </div>
      </section>

      <section className="cs-card cs-stack" aria-labelledby="backend-config-heading">
        <div className="cs-row-between">
          <h2 id="backend-config-heading" className="cs-card-title">
            Backend Connection & Runtime Configuration
          </h2>
          <span
            className={`cs-badge ${
              loading
                ? 'cs-badge--neutral'
                : health && !isHealthDisconnected
                  ? 'cs-badge--success'
                  : 'cs-badge--error'
            }`}
          >
            {loading
              ? 'Checking readiness'
              : health && !isHealthDisconnected
                ? `API: ${health.status} · DB: ${health.database}`
                : 'Backend unavailable'}
          </span>
        </div>

        {loading && !health && !healthError ? (
          <LoadingState
            title="Checking backend connection"
            description="Verifying API and PostgreSQL readiness via /health."
          />
        ) : healthError ? (
          isHealthDisconnected ? (
            <DisconnectedState
              title="Backend API unavailable"
              description={formatApiErrorMessage(healthError)}
              onRetry={() => void loadSettingsStatus()}
              retryDisabled={loading}
            />
          ) : (
            <ErrorState
              title="Unable to verify backend health"
              description={formatApiErrorMessage(healthError)}
              code={healthApiErr?.code}
              requestId={healthApiErr?.requestId}
              details={healthApiErr?.details}
              onRetry={() => void loadSettingsStatus()}
              retryDisabled={loading}
            />
          )
        ) : null}

        <dl className="cs-meta-grid" style={{ margin: 0 }}>
          <div>
            <dt className="cs-meta-label">API Base URL (VITE_API_BASE_URL)</dt>
            <dd className="cs-meta-value cs-mono" style={{ margin: 0 }}>
              {getApiBaseUrl()}
            </dd>
          </div>
          <div>
            <dt className="cs-meta-label">Polling Interval (VITE_POLL_INTERVAL_MS)</dt>
            <dd className="cs-meta-value cs-mono" style={{ margin: 0 }}>
              {runtime.pollIntervalMs} ms
            </dd>
          </div>
          <div>
            <dt className="cs-meta-label">Demo Mode (VITE_DEMO_MODE)</dt>
            <dd className="cs-meta-value cs-mono" style={{ margin: 0 }}>
              {runtime.demoModeEnabled ? 'enabled' : 'disabled'}
            </dd>
          </div>
          <div>
            <dt className="cs-meta-label">Session Bearer Token</dt>
            <dd className="cs-meta-value" style={{ margin: 0 }}>
              {hasSessionToken ? 'Stored in sessionStorage (hidden)' : 'Not set'}
            </dd>
          </div>
        </dl>

        <p className="cs-help" style={{ margin: 0 }}>
          Only non-secret <span className="cs-mono">VITE_*</span> configuration values are visible in the browser. Gemini keys, OAuth secrets, and runner tokens remain server-side.
        </p>
      </section>

      <section className="cs-card cs-stack" aria-labelledby="auth-status-heading">
        <div className="cs-row-between">
          <h2 id="auth-status-heading" className="cs-card-title">
            Authentication & GitHub Status
          </h2>
          {providersStatus && (
            <span
              className={`cs-badge ${
                providersStatus.auth_required ? 'cs-badge--info' : 'cs-badge--neutral'
              }`}
            >
              {providersStatus.auth_required ? 'Auth required' : 'Auth optional'}
            </span>
          )}
        </div>

        {loading && !providersStatus && !authError ? (
          <LoadingState
            title="Loading authentication status"
            description="Checking server OAuth providers and active session status."
          />
        ) : authError ? (
          isAuthDisconnected ? (
            <DisconnectedState
              title="Authentication service unavailable"
              description={formatApiErrorMessage(authError)}
              onRetry={() => void loadSettingsStatus()}
              retryDisabled={loading}
            />
          ) : (
            <ErrorState
              title="Unable to load authentication status"
              description={formatApiErrorMessage(authError)}
              code={authApiErr?.code}
              requestId={authApiErr?.requestId}
              details={authApiErr?.details}
              onRetry={() => void loadSettingsStatus()}
              retryDisabled={loading}
            />
          )
        ) : user ? (
          <div className="cs-stack">
            <div className="cs-meta-grid">
              <div>
                <div className="cs-meta-label">Signed-in User</div>
                <div className="cs-meta-value">{user.display_name}</div>
                <div className="cs-help cs-mono">{user.email}</div>
              </div>
              <div>
                <div className="cs-meta-label">Auth Provider</div>
                <div className="cs-meta-value cs-mono">
                  {user.auth_provider ?? 'jwt'}
                </div>
              </div>
              <div>
                <div className="cs-meta-label">GitHub Repository Access</div>
                <div className="cs-meta-value">
                  {githubStatus === null
                    ? 'Unavailable'
                    : githubStatus.connected
                      ? `Connected (@${githubStatus.github_login ?? 'github'})`
                      : githubStatus.oauth_configured
                        ? 'Not linked'
                        : 'OAuth not configured on server'}
                </div>
                {githubStatus?.updated_at && (
                  <div className="cs-help">
                    Updated {formatRunTimestamp(githubStatus.updated_at)}
                  </div>
                )}
              </div>
            </div>

            <div className="cs-row">
              <button
                type="button"
                className="cs-button cs-button--danger"
                onClick={() => void handleSignOut()}
                disabled={signingOut}
              >
                {signingOut ? 'Signing out...' : 'Sign out'}
              </button>
              <Link to="/repositories" className="cs-button">
                Browse Repositories
              </Link>
              {githubStatus?.connected && (
                <button
                  type="button"
                  className="cs-button cs-button--danger"
                  onClick={() => void handleDisconnectGitHub()}
                  disabled={disconnectingGitHub}
                >
                  {disconnectingGitHub ? 'Disconnecting...' : 'Disconnect GitHub'}
                </button>
              )}
            </div>
          </div>
        ) : (
          <EmptyState
            title="Not signed in"
            description="Sign in with Google or GitHub (when configured on the backend) or apply a session token to access user-scoped runs and GitHub repositories."
            action={
              <Link to="/signin" className="cs-button cs-button--primary">
                Open Sign-In & Account
              </Link>
            }
          />
        )}
      </section>
    </section>
  );
}
