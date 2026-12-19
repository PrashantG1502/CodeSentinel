import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Github, Monitor, Moon, ShieldCheck, Sun } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  fetchAuthProviders,
  getOAuthStartUrl,
} from "../api/auth";
import { getStoredAccessToken, setStoredAccessToken } from "../api/client";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { useOptionalToast } from "../components/common/ToastProvider";
import { useOptionalDemo } from "../demo/DemoContext";
import type { ThemePreference } from "../hooks/useTheme";
import type { AuthProvidersStatusResponse } from "../types/contracts";
import "./SignInNoticePage.css";

interface SignInNoticePageProps {
  themePreference: ThemePreference;
  resolvedTheme: "light" | "dark";
  onCycleTheme: () => void;
}

function emitAuthChanged(): void {
  window.dispatchEvent(new Event("codesentinel:auth-changed"));
}

export function SignInNoticePage({
  themePreference,
  resolvedTheme,
  onCycleTheme,
}: SignInNoticePageProps) {
  const [providersStatus, setProvidersStatus] =
    useState<AuthProvidersStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [bearerInput, setBearerInput] = useState(() => getStoredAccessToken() ?? "");
  const demo = useOptionalDemo();
  const toast = useOptionalToast();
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
    toast?.notify({
      tone: "warning",
      title: "Demo Mode enabled",
      message: "Viewing local sample data. No real backend mutations will be sent.",
    });
    navigate(demoTarget, { replace: true });
  };

  const loadAuthState = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const status = await fetchAuthProviders();
      setProvidersStatus(status);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAuthState();
  }, [loadAuthState]);

  const handleApplyToken = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    const token = bearerInput.trim();
    try {
      setStoredAccessToken(token || null);
      if (!token) {
        emitAuthChanged();
        await loadAuthState();
        return;
      }

      const status = await fetchAuthProviders();
      setProvidersStatus(status);
      if (!status.session_authenticated) {
        setStoredAccessToken(null);
        setBearerInput("");
        throw new Error("The backend did not accept this session token.");
      }
      emitAuthChanged();
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const googleConfigured = providersStatus?.providers.google ?? false;
  const githubConfigured = providersStatus?.providers.github ?? false;

  return (
    <div className="cs-signin-page">
      <header className="cs-signin-header">
        <div className="cs-signin-brand">
          <span className="cs-signin-brand-mark" aria-hidden="true">
            <ShieldCheck size={19} />
          </span>
          <span>CodeSentinel</span>
        </div>
        <div className="cs-signin-header-actions">
          <span className="cs-signin-product-label">Verification Workbench</span>
          <button
            type="button"
            className="cs-button"
            onClick={onCycleTheme}
            aria-label={`Theme: ${themePreference}`}
          >
            {themePreference === "light" ? (
              <Sun size={14} aria-hidden="true" />
            ) : themePreference === "dark" ? (
              <Moon size={14} aria-hidden="true" />
            ) : (
              <Monitor size={14} aria-hidden="true" />
            )}
            <span>{themePreference === "system" ? "System" : themePreference} ({resolvedTheme})</span>
          </button>
        </div>
      </header>

      <main className="cs-signin-layout">
        <section className="cs-signin-intro" aria-labelledby="signin-heading">
          <p className="cs-signin-eyebrow">Automated verification &amp; patch review</p>
          <h1 id="signin-heading" className="cs-editorial">
            Enter your engineering workspace
          </h1>
          <p className="cs-signin-description">
            Authenticate to inspect commit verification runs, review proposed patches, and trace
            repository impact across connected services.
          </p>

          <div className="cs-signin-demo">
            <div className="cs-signin-demo-copy">
              <span className="cs-signin-demo-label">Read-only demo</span>
              <h2>Explore a sample workspace</h2>
              <p>
                Browse synthetic repositories, verification runs, findings, and patch-review
                workflows without connecting an account.
              </p>
            </div>
            <button
              type="button"
              className="cs-button cs-button--primary"
              onClick={handleEnterDemo}
            >
              Open demo workspace
            </button>
          </div>
        </section>

        <section className="cs-signin-card" aria-labelledby="signin-form-heading">
          <div className="cs-signin-card-heading">
            <div>
              <p className="cs-signin-eyebrow">Workspace access</p>
              <h2 id="signin-form-heading">Sign in</h2>
            </div>
            {providersStatus ? (
              <span
                className={`cs-signin-status ${
                  providersStatus.auth_required ? "cs-signin-status--required" : ""
                }`}
              >
                {providersStatus.auth_required ? "Authentication required" : "Optional for demo"}
              </span>
            ) : null}
          </div>
          <p className="cs-help">
            Continue with a provider configured by the CodeSentinel backend.
          </p>

          <ErrorBanner error={error} onRetry={() => void loadAuthState()} />

          {loading ? (
            <LoadingSkeleton lines={2} />
          ) : providersStatus ? (
            <div className="cs-signin-providers">
              {googleConfigured ? (
                <a className="cs-signin-provider" href={getOAuthStartUrl("google")}>
                  <span className="cs-google-mark" aria-hidden="true">G</span>
                  Continue with Google
                </a>
              ) : (
                <button type="button" className="cs-signin-provider" disabled>
                  Google OAuth not configured
                </button>
              )}
              {githubConfigured ? (
                <a className="cs-signin-provider" href={getOAuthStartUrl("github")}>
                  <Github size={18} aria-hidden="true" />
                  Continue with GitHub
                </a>
              ) : (
                <button type="button" className="cs-signin-provider" disabled>
                  GitHub OAuth not configured
                </button>
              )}
            </div>
          ) : (
            <p className="cs-signin-config-note">
              Provider availability could not be checked. Retry before continuing.
            </p>
          )}

          {!loading && providersStatus && (!googleConfigured || !githubConfigured) ? (
            <p className="cs-signin-config-note">
              Configure the provider credentials and session signing secret on the backend:
              <span className="cs-mono"> GOOGLE_CLIENT_ID</span> /
              <span className="cs-mono"> GOOGLE_CLIENT_SECRET</span>,
              <span className="cs-mono"> GITHUB_CLIENT_ID</span> /
              <span className="cs-mono"> GITHUB_CLIENT_SECRET</span>, and
              <span className="cs-mono"> JWT_SECRET</span>. Secret values remain server-side.
            </p>
          ) : null}

          <details className="cs-signin-token">
            <summary>Use a session token instead</summary>
            <form className="cs-stack" onSubmit={(event) => void handleApplyToken(event)}>
              <p className="cs-help">
                For authenticated API testing, provide a valid signed session token. The backend
                validates it before granting access.
              </p>
              <div className="field">
                <label htmlFor="bearer-jwt-input">Session Bearer Token</label>
                <input
                  id="bearer-jwt-input"
                  type="password"
                  className="input cs-mono"
                  placeholder="Paste a signed bearer token"
                  value={bearerInput}
                  onChange={(event) => setBearerInput(event.target.value)}
                  autoComplete="off"
                />
              </div>
              <div className="cs-row">
                <button type="submit" className="cs-button cs-button--primary" disabled={submitting}>
                  {submitting ? "Checking token..." : "Use session token"}
                </button>
                <button
                  type="button"
                  className="cs-button"
                  disabled={submitting}
                  onClick={() => {
                    setBearerInput("");
                    setStoredAccessToken(null);
                    emitAuthChanged();
                    void loadAuthState();
                  }}
                >
                  Clear token
                </button>
              </div>
            </form>
          </details>
        </section>
      </main>

      <footer className="cs-signin-footer">
        CodeSentinel Verification Workbench <span aria-hidden="true">·</span> Read-only demo available
      </footer>
    </div>
  );
}
