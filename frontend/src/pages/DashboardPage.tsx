import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type { HealthResponse, RunStatusResponse } from '../api/contracts.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { fetchHealth, getRunStatus } from '../api/runs.ts';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { EmptyState } from '../components/states/EmptyState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import { JobStatusBadge } from '../components/status/JobStatusBadge.tsx';
import { TestOutcomeBadge } from '../components/status/TestOutcomeBadge.tsx';
import '../components/ui.css';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import { formatRunTimestamp, shortCommitSha } from '../utils/formatters.ts';

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

export function DashboardPage() {
  const navigate = useNavigate();
  const { runIds, addRunId, removeRunId } = useRecentRuns();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [runs, setRuns] = useState<RunStatusResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<unknown>(null);

  const [lookupId, setLookupId] = useState('');
  const [lookupError, setLookupError] = useState<string | null>(null);
  const loadAbortRef = useRef<AbortController | null>(null);

  const loadDashboard = useCallback(async () => {
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;

    setLoading(true);
    setLoadError(null);
    try {
      const healthResp = await fetchHealth(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setHealth(healthResp);

      if (runIds.length === 0) {
        setRuns([]);
        return;
      }

      const settled = await Promise.allSettled(
        runIds.map((id) => getRunStatus(id, controller.signal)),
      );
      if (controller.signal.aborted) {
        return;
      }
      const hydrated: RunStatusResponse[] = [];
      let firstFailure: unknown = null;

      for (const outcome of settled) {
        if (outcome.status === 'fulfilled') {
          hydrated.push(outcome.value);
        } else if (!firstFailure) {
          firstFailure = outcome.reason;
        }
      }

      setRuns(hydrated);
      if (firstFailure && hydrated.length === 0) {
        setLoadError(firstFailure);
      }
    } catch (err) {
      if (
        controller.signal.aborted ||
        (isApiError(err) && err.kind === 'aborted') ||
        (err instanceof DOMException && err.name === 'AbortError')
      ) {
        return;
      }
      setHealth(null);
      setRuns([]);
      setLoadError(err);
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [runIds]);

  useEffect(() => {
    void loadDashboard();
    return () => {
      loadAbortRef.current?.abort();
    };
  }, [loadDashboard]);

  const handleLookupSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = lookupId.trim();
    if (!UUID_RE.test(trimmed)) {
      setLookupError('Enter a valid canonical UUID run ID.');
      return;
    }
    setLookupError(null);
    addRunId(trimmed);
    navigate(`/run/${trimmed}`);
  };

  const apiErr = isApiError(loadError) ? loadError : null;
  const isDisconnected =
    apiErr?.kind === 'network_unavailable' ||
    apiErr?.statusCode === 503 ||
    (health !== null && (health.status !== 'ok' || health.database !== 'ok'));

  return (
    <section aria-labelledby="dashboard-section-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="dashboard-section-heading" className="cs-card-title">
            Verification Dashboard
          </h2>
          <p className="cs-help" style={{ margin: '4px 0 0' }}>
            Start pinned verification runs, inspect backend status, and review real run outcomes.
          </p>
        </div>
        <div className="cs-row">
          <span
            className={`cs-badge ${
              loading
                ? 'cs-badge--neutral'
                : health && !isDisconnected
                  ? 'cs-badge--success'
                  : 'cs-badge--error'
            }`}
          >
            {loading
              ? 'API: Checking'
              : health && !isDisconnected
                ? `API: ${health.status} · DB: ${health.database}`
                : 'API: Disconnected'}
          </span>
          <button
            type="button"
            className="cs-button"
            onClick={() => void loadDashboard()}
            disabled={loading}
          >
            Refresh
          </button>
          <Link to="/run/new" className="cs-button cs-button--primary">
            New Verification Run
          </Link>
        </div>
      </div>

      <form className="cs-card cs-row-between" onSubmit={handleLookupSubmit} noValidate>
        <div className="cs-field" style={{ flex: 1, minWidth: '240px' }}>
          <label htmlFor="lookup-run-id" className="cs-label">
            Open Run by ID
          </label>
          <input
            id="lookup-run-id"
            className="cs-input cs-mono"
            type="text"
            placeholder="550e8400-e29b-41d4-a716-446655440000"
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
          />
          {lookupError && (
            <span className="cs-field-error" role="alert">
              {lookupError}
            </span>
          )}
        </div>
        <button type="submit" className="cs-button">
          Open Run
        </button>
      </form>

      {loadError ? (
        isDisconnected ? (
          <DisconnectedState
            title="Backend API or database unavailable"
            description={formatApiErrorMessage(loadError)}
            onRetry={() => void loadDashboard()}
          />
        ) : (
          <ErrorState
            title="Failed to load verification status"
            description={formatApiErrorMessage(loadError)}
            code={apiErr?.code}
            requestId={apiErr?.requestId}
            details={apiErr?.details}
            onRetry={() => void loadDashboard()}
          />
        )
      ) : null}

      {loading ? (
        <LoadingState
          title="Loading dashboard"
          description="Checking backend readiness and hydrating tracked verification runs."
        />
      ) : !loadError && runs.length === 0 ? (
        <EmptyState
          title="No verification runs tracked in this session"
          description="Create a new verification run or open an existing run ID above. Server-wide run listing (GET /api/v1/runs) is not implemented on the current nikhil backend branch, so only runs fetched from GET /api/v1/runs/{run_id} appear here."
          action={
            <Link to="/run/new" className="cs-button cs-button--primary">
              New Verification Run
            </Link>
          }
        />
      ) : runs.length > 0 ? (
        <section className="cs-card cs-stack" aria-label="Tracked verification runs">
          <div className="cs-row-between">
            <h3 className="cs-card-title">Recent Runs ({runs.length})</h3>
            <span className="cs-help">
              Hydrated live via GET /api/v1/runs/{'{run_id}'}
            </span>
          </div>
          <div className="cs-table-wrap">
            <table className="cs-table">
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Commit</th>
                  <th>Job Status</th>
                  <th>Test Outcome</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.run_id}>
                    <td>
                      <div className="cs-mono">
                        <Link to={`/run/${run.run_id}`}>
                          {run.run_id.slice(0, 8)}...
                        </Link>
                      </div>
                      <div className="cs-help">{run.repo_url}</div>
                    </td>
                    <td className="cs-mono">{shortCommitSha(run.commit_sha, 8)}</td>
                    <td>
                      <JobStatusBadge status={run.job_status} />
                    </td>
                    <td>
                      <TestOutcomeBadge outcome={run.test_outcome} />
                    </td>
                    <td className="cs-help">{formatRunTimestamp(run.created_at)}</td>
                    <td>
                      <div className="cs-row">
                        <Link to={`/run/${run.run_id}`} className="cs-button">
                          View
                        </Link>
                        <button
                          type="button"
                          className="cs-button"
                          onClick={() => removeRunId(run.run_id)}
                          aria-label={`Remove ${run.run_id} from dashboard`}
                        >
                          Hide
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}
    </section>
  );
}
