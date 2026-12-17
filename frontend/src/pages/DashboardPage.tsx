import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import type { HealthResponse, RunStatusResponse } from '../api/contracts.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { fetchHealth, getRunStatus, listRuns } from '../api/runs.ts';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { EmptyState } from '../components/states/EmptyState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import { JobStatusBadge } from '../components/status/JobStatusBadge.tsx';
import { TestOutcomeBadge } from '../components/status/TestOutcomeBadge.tsx';
import '../components/ui.css';
import type { JobStatus, TestOutcome } from '../domain/verification.ts';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import { formatRunTimestamp, shortCommitSha } from '../utils/formatters.ts';

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

const PAGE_LIMIT = 10;

const JOB_STATUS_FILTERS: Array<JobStatus | ''> = [
  '',
  'queued',
  'claimed',
  'running',
  'completed',
  'failed',
  'cancelled',
  'timed_out',
];

const OUTCOME_FILTERS: Array<TestOutcome | ''> = [
  '',
  'passed',
  'failed',
  'error',
  'not_run',
  'unverified',
];

export function DashboardPage() {
  const navigate = useNavigate();
  const { runIds, addRunId, removeRunId } = useRecentRuns();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [runs, setRuns] = useState<RunStatusResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [jobStatusFilter, setJobStatusFilter] = useState<JobStatus | ''>('');
  const [outcomeFilter, setOutcomeFilter] = useState<TestOutcome | ''>('');
  const [listSupported, setListSupported] = useState(true);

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

      try {
        const listResp = await listRuns(
          {
            limit: PAGE_LIMIT,
            offset,
            jobStatus: jobStatusFilter,
            testOutcome: outcomeFilter,
          },
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        const items = Array.isArray(listResp?.items) ? listResp.items : [];
        setListSupported(true);
        setRuns(items);
        setTotal(typeof listResp?.total === 'number' ? listResp.total : items.length);
        setHasMore(Boolean(listResp?.has_more));
        return;
      } catch (listErr) {
        const apiListErr = isApiError(listErr) ? listErr : null;
        if (
          apiListErr?.statusCode !== 404 &&
          apiListErr?.statusCode !== 405 &&
          apiListErr?.statusCode !== 501
        ) {
          throw listErr;
        }
        setListSupported(false);
      }

      if (runIds.length === 0) {
        setRuns([]);
        setTotal(0);
        setHasMore(false);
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
      setTotal(hydrated.length);
      setHasMore(false);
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
  }, [runIds, offset, jobStatusFilter, outcomeFilter]);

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

  const completedCount = runs.filter((r) => r.job_status === 'completed').length;
  const passedCount = runs.filter((r) => r.test_outcome === 'passed').length;
  const activeCount = runs.filter(
    (r) =>
      r.job_status === 'queued' ||
      r.job_status === 'claimed' ||
      r.job_status === 'running',
  ).length;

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

      <div className="cs-counts">
        <div className="cs-count-item">
          <div className="cs-count-label">Matching Runs</div>
          <div className="cs-count-value">{total}</div>
        </div>
        <div className="cs-count-item">
          <div className="cs-count-label">Active / Queued (Page)</div>
          <div className="cs-count-value">{activeCount}</div>
        </div>
        <div className="cs-count-item">
          <div className="cs-count-label">Completed Jobs (Page)</div>
          <div className="cs-count-value">{completedCount}</div>
        </div>
        <div className="cs-count-item">
          <div className="cs-count-label">Passed Suites (Page)</div>
          <div className="cs-count-value cs-count-value--passed">{passedCount}</div>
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
          description="Checking backend readiness and loading verification runs."
        />
      ) : !loadError && runs.length === 0 ? (
        <EmptyState
          title="No verification runs found"
          description="Create a new verification run or open an existing run ID above."
          action={
            <Link to="/run/new" className="cs-button cs-button--primary">
              New Verification Run
            </Link>
          }
        />
      ) : runs.length > 0 ? (
        <section className="cs-card cs-stack" aria-label="Tracked verification runs">
          <div className="cs-row-between">
            <h3 className="cs-card-title">Recent Runs ({total})</h3>
            <div className="cs-row" style={{ flexWrap: 'wrap' }}>
              {listSupported && (
                <>
                  <select
                    className="cs-select"
                    aria-label="Filter runs by job status"
                    value={jobStatusFilter}
                    onChange={(e) => {
                      setOffset(0);
                      setJobStatusFilter(e.target.value as JobStatus | '');
                    }}
                  >
                    {JOB_STATUS_FILTERS.map((opt) => (
                      <option key={opt || 'all'} value={opt}>
                        Job: {opt || 'all'}
                      </option>
                    ))}
                  </select>
                  <select
                    className="cs-select"
                    aria-label="Filter runs by test outcome"
                    value={outcomeFilter}
                    onChange={(e) => {
                      setOffset(0);
                      setOutcomeFilter(e.target.value as TestOutcome | '');
                    }}
                  >
                    {OUTCOME_FILTERS.map((opt) => (
                      <option key={opt || 'all'} value={opt}>
                        Outcome: {opt || 'all'}
                      </option>
                    ))}
                  </select>
                </>
              )}
              <span className="cs-help">
                {listSupported
                  ? 'Loaded via GET /api/v1/runs'
                  : 'Hydrated via GET /api/v1/runs/{run_id}'}
              </span>
            </div>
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
                        {!listSupported && (
                          <button
                            type="button"
                            className="cs-button"
                            onClick={() => removeRunId(run.run_id)}
                            aria-label={`Remove ${run.run_id} from dashboard`}
                          >
                            Hide
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {listSupported && (
            <div className="cs-row-between">
              <span className="cs-help">
                Showing {offset + 1}–{offset + runs.length} of {total} runs
              </span>
              <div className="cs-row">
                <button
                  type="button"
                  className="cs-button"
                  disabled={offset === 0 || loading}
                  onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_LIMIT))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="cs-button"
                  disabled={!hasMore || loading}
                  onClick={() => setOffset((prev) => prev + PAGE_LIMIT)}
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </section>
      ) : null}
    </section>
  );
}
