import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  fetchAuthProviders,
  fetchCurrentUser,
  getOAuthStartUrl,
  logoutSession,
} from "../api/auth";
import { getStoredAccessToken, setStoredAccessToken } from "../api/client";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { useOptionalDemo } from "../demo/DemoContext";
import type {
  AuthenticatedUserResponse,
  AuthProvidersStatusResponse,
} from "../types/contracts";

function emitAuthChanged(): void {
  window.dispatchEvent(new Event("codesentinel:auth-changed"));
}

export function SignInNoticePage() {
  const [providersStatus, setProvidersStatus] =
    useState<AuthProvidersStatusResponse | null>(null);
  const [user, setUser] = useState<AuthenticatedUserResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [bearerInput, setBearerInput] = useState(() => getStoredAccessToken() ?? "");
  const demo = useOptionalDemo();
  const navigate = useNavigate();
  const location = useLocation();
  const requestedFrom = (location.state as { from?: unknown } | null)?.from;
  const demoTarget =
    typeof requestedFrom === "string" &&
    requestedFrom.startsWith("/") &&
    !requestedFrom.startsWith("//") &&
    !requestedFrom.startsWith("/signin")
      ? requestedFrom
      : "/";

  const handleEnterDemo = () => {
    demo?.enterDemoMode();
    navigate(demoTarget, { replace: true });
  };

  const loadAuthState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const status = await fetchAuthProviders();
      setProvidersStatus(status);
      if (status.session_authenticated) {
        const profile = await fetchCurrentUser();
        setUser(profile);
      } else {
        setUser(null);
      }
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAuthState();
  }, [loadAuthState]);

  const handleLogout = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await logoutSession();
      setStoredAccessToken(null);
      setBearerInput("");
      setUser(null);
      emitAuthChanged();
      await loadAuthState();
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleApplyToken = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      setStoredAccessToken(bearerInput);
      emitAuthChanged();
      await loadAuthState();
    } finally {
      setSubmitting(false);
    }
  };

  const googleConfigured = providersStatus?.providers.google ?? false;
  const githubConfigured = providersStatus?.providers.github ?? false;

  return (
    <div className="cs-stack" style={{ maxWidth: "820px", margin: "0.5rem auto" }}>
      <div className="cs-card cs-stack">
        <div className="cs-row-between">
          <div>
            <p className="cs-help" style={{ margin: "0 0 0.25rem", textTransform: "uppercase", letterSpacing: "0.08em" }}>
              Workspace Access
            </p>
            <h2 className="cs-editorial" style={{ margin: 0, fontSize: "1.65rem" }}>
              Enter your engineering workspace
            </h2>
            <p className="cs-help" style={{ margin: "0.25rem 0 0" }}>
              Account &amp; Authentication — connect with a configured OAuth provider or active session token.
            </p>
          </div>
          {providersStatus ? (
            <span
              className={`badge ${
                providersStatus.auth_required ? "badge-info" : "badge-neutral"
              }`}
            >
              {providersStatus.auth_required ? "auth: required" : "auth: optional (demo)"}
            </span>
          ) : null}
        </div>

        <ErrorBanner error={error} onRetry={() => void loadAuthState()} />

        {loading ? (
          <LoadingSkeleton lines={3} />
        ) : user ? (
          <div className="stack">
            <div className="card" style={{ backgroundColor: "var(--bg-primary)" }}>
              <div className="help-text">Signed in as</div>
              <strong>{user.display_name}</strong>
              <div className="mono help-text">{user.email}</div>
              <div className="help-text" style={{ marginTop: "0.35rem" }}>
                Provider: {user.auth_provider ?? "jwt"} · User ID:{" "}
                <span className="mono">{user.user_id}</span>
              </div>
              {user.workspace_id ? (
                <div className="help-text">
                  Workspace: <span className="mono">{user.workspace_id}</span>
                </div>
              ) : null}
            </div>
            <div className="row">
              <button
                type="button"
                className="btn btn-danger"
                onClick={() => void handleLogout()}
                disabled={submitting}
              >
                {submitting ? "Signing out..." : "Sign Out"}
              </button>
              <Link to="/" className="btn btn-primary">
                Return to Dashboard
              </Link>
              <Link to="/repositories" className="btn">
                GitHub Repositories
              </Link>
            </div>
          </div>
        ) : (
          <div className="stack">
            <p className="help-text" style={{ margin: 0 }}>
              {providersStatus?.auth_required
                ? "Authentication is required by the backend server. Sign in with a configured OAuth provider or provide a valid session token."
                : "OAuth sign-in is optional when AUTH_REQUIRED=false. Unowned demo runs work directly, while user-owned runs enforce strict ownership checks."}
            </p>

            <div className="row" style={{ flexWrap: "wrap" }}>
              {googleConfigured ? (
                <a className="btn btn-primary" href={getOAuthStartUrl("google")}>
                  Sign in with Google
                </a>
              ) : (
                <button type="button" className="btn" disabled>
                  Google OAuth (not configured)
                </button>
              )}

              {githubConfigured ? (
                <a className="btn btn-primary" href={getOAuthStartUrl("github")}>
                  Sign in with GitHub
                </a>
              ) : (
                <button type="button" className="btn" disabled>
                  GitHub OAuth (not configured)
                </button>
              )}
            </div>

            {!googleConfigured || !githubConfigured ? (
              <div className="help-text">
                To enable live OAuth redirects, configure{" "}
                <span className="mono">GOOGLE_CLIENT_ID</span> /{" "}
                <span className="mono">GOOGLE_CLIENT_SECRET</span> or{" "}
                <span className="mono">GITHUB_CLIENT_ID</span> /{" "}
                <span className="mono">GITHUB_CLIENT_SECRET</span> and{" "}
                <span className="mono">JWT_SECRET</span> on the backend server.
              </div>
            ) : null}
          </div>
        )}
      </div>

      {demo ? (
        <div
          className="cs-card cs-stack"
          style={{
            borderColor: "var(--accent-primary-border)",
            backgroundColor: "var(--accent-primary-soft)",
          }}
        >
          <div className="cs-row-between">
            <div>
              <h2 className="cs-card-title" style={{ fontSize: "1.125rem" }}>
                Demo Workspace
              </h2>
              <p className="cs-help" style={{ margin: "4px 0 0" }}>
                Explore sample repositories, verification runs, findings, and patch-review
                workflows without connecting your account.
              </p>
            </div>
            <span className="badge badge-info">Sample data</span>
          </div>
          <div className="cs-row">
            <button
              type="button"
              className="cs-button cs-button--primary"
              onClick={handleEnterDemo}
            >
              Explore Demo Workspace
            </button>
            {demo.isDemoMode ? (
              <button
                type="button"
                className="cs-button"
                onClick={() => demo.exitDemoMode()}
              >
                Exit Demo Mode
              </button>
            ) : null}
          </div>
        </div>
      ) : null}

      <form className="card stack" onSubmit={(e) => void handleApplyToken(e)}>
        <h2 style={{ margin: 0, fontSize: "1rem" }}>Session Bearer Token (JWT)</h2>
        <div className="help-text">
          Optional client-side JWT (<span className="mono">sessionStorage</span>) for
          authenticated API testing when OAuth credentials are not configured.
        </div>
        <div className="field">
          <label htmlFor="bearer-jwt-input">Access Token</label>
          <input
            id="bearer-jwt-input"
            type="password"
            className="input mono"
            placeholder="Paste signed HS256 Bearer token (leave blank to clear)"
            value={bearerInput}
            onChange={(e) => setBearerInput(e.target.value)}
            autoComplete="off"
          />
        </div>
        <div className="row">
          <button type="submit" className="btn btn-sm" disabled={submitting}>
            Save Session Token
          </button>
          <button
            type="button"
            className="btn btn-sm"
            disabled={submitting}
            onClick={() => {
              setBearerInput("");
              setStoredAccessToken(null);
              emitAuthChanged();
              void loadAuthState();
            }}
          >
            Clear Token
          </button>
          <Link to="/" className="btn btn-sm">
            Dashboard
          </Link>
        </div>
      </form>

      <div className="cs-card cs-stack" style={{ backgroundColor: "var(--bg-subtle)" }}>
        <div className="cs-row-between">
          <h3 className="cs-card-title" style={{ fontSize: "0.95rem" }}>
            Unsupported Enterprise Methods
          </h3>
          <span className="badge badge-neutral">Not configured</span>
        </div>
        <p className="cs-help" style={{ margin: 0 }}>
          SAML SSO, two-factor authenticator enrollment, and self-service password reset are not
          implemented on the current backend server. Use configured Google/GitHub OAuth or a valid
          session Bearer token above.
        </p>
      </div>
    </div>
  );
}
