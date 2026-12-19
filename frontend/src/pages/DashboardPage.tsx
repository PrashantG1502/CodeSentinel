import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { ChevronDown, ChevronRight, Loader2 } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import type { HealthResponse, RunStatusResponse } from '../api/contracts.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { fetchHealth, getRunStatus, listRuns } from '../api/runs.ts';
import {
  Activity24hChart,
  DashboardKpiGrid,
  OutcomeDonutChart,
} from '../components/dashboard/DashboardAnalytics.tsx';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { EmptyState } from '../components/states/EmptyState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import { JobStatusBadge } from '../components/status/JobStatusBadge.tsx';
import { TestOutcomeBadge } from '../components/status/TestOutcomeBadge.tsx';
import '../components/ui.css';
import { DEMO_RESULTS_MAP } from '../demo/demoData.ts';
import type { JobStatus, TestOutcome } from '../domain/verification.ts';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import { useOptionalDemo } from '../demo/DemoContext.tsx';
import { formatDurationMs, formatRunTimestamp, shortCommitSha } from '../utils/formatters.ts';
import './DashboardPage.css';

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

const PAGE_LIMIT = 10;

const JOB_STATUS_OPTIONS: Array<{ value: 'all' | JobStatus; label: string }> = [
  { value: 'all', label: 'All job statuses' },
  { value: 'queued', label: 'Queued' },
  { value: 'claimed', label: 'Claimed' },
  { value: 'running', label: 'Running' },
  { value: 'completed', label: 'Completed' },
  { value: 'failed', label: 'Failed' },
  { value: 'cancelled', label: 'Cancelled' },
  { value: 'timed_out', label: 'Timed out' },
];

const TEST_OUTCOME_OPTIONS: Array<{ value: 'all' | TestOutcome; label: string }> = [
  { value: 'all', label: 'All test outcomes' },
  { value: 'passed', label: 'Passed' },
  { value: 'failed', label: 'Failed' },
  { value: 'error', label: 'Error' },
  { value: 'not_run', label: 'Not run' },
  { value: 'unverified', label: 'Unverified' },
];

type HydrationFailureKind = 'not_found' | 'disconnected' | 'server_error';

interface RunHydrationFailure {
  runId: string;
  kind: HydrationFailureKind;
  message: string;
  code?: string;
  requestId?: string;
}

function classifyHydrationFailure(runId: string, reason: unknown): RunHydrationFailure {
  const apiErr = isApiError(reason) ? reason : null;
  const kind: HydrationFailureKind =
    apiErr?.statusCode === 404
      ? 'not_found'
      : apiErr?.kind === 'network_unavailable' || apiErr?.statusCode === 503
        ? 'disconnected'
        : 'server_error';

  return {
    runId,
    kind,
    message: formatApiErrorMessage(reason),
    code: apiErr?.code,
    requestId: apiErr?.requestId,
  };
}

function failureKindLabel(kind: HydrationFailureKind): string {
  switch (kind) {
    case 'not_found':
      return 'Not found (HTTP 404)';
    case 'disconnected':
      return 'Temporary connection / availability error';
    case 'server_error':
      return 'Temporary server error';
  }
}

export function DashboardPage() {
  const navigate = useNavigate();
  const demo = useOptionalDemo();
  const { runIds, addRunId, removeRunId, clearRunIds } = useRecentRuns();

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [runs, setRuns] = useState<RunStatusResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [listSupported, setListSupported] = useState(true);

  const [hydrationFailures, setHydrationFailures] = useState<RunHydrationFailure[]>([]);
  const [loading, setLoading] = useState(true);
  const [retryingFailures, setRetryingFailures] = useState(false);
  const [loadError, setLoadError] = useState<unknown>(null);

  const [lookupId, setLookupId] = useState('');
  const [lookupError, setLookupError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [jobStatusFilter, setJobStatusFilter] = useState<'all' | JobStatus>('all');
  const [testOutcomeFilter, setTestOutcomeFilter] = useState<'all' | TestOutcome>('all');
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const [expandedRunIds, setExpandedRunIds] = useState<Record<string, boolean>>({});

  const toggleRunExpanded = useCallback((runId: string) => {
    setExpandedRunIds((prev) => ({ ...prev, [runId]: !prev[runId] }));
  }, []);

  const loadAbortRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef(0);
  const listFiltersChangedRef = useRef(false);
  const latestQueryRef = useRef({
    offset,
    jobStatusFilter,
    testOutcomeFilter,
  });
  latestQueryRef.current = {
    offset,
    jobStatusFilter,
    testOutcomeFilter,
  };

  const loadDashboard = useCallback(async () => {
    if (demo?.isDemoMode) {
      setLoading(false);
      return;
    }
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;
    const requestSeq = ++requestSeqRef.current;

    const {
      offset: currentOffset,
      jobStatusFilter: currentJobStatus,
      testOutcomeFilter: currentTestOutcome,
    } = latestQueryRef.current;

    setLoading(true);
    setLoadError(null);
    try {
      const healthResp = await fetchHealth(controller.signal);
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current) {
        return;
      }
      setHealth(healthResp);

      try {
        const listResp = await listRuns(
          {
            limit: PAGE_LIMIT,
            offset: currentOffset,
            jobStatus: currentJobStatus === 'all' ? '' : currentJobStatus,
            testOutcome: currentTestOutcome === 'all' ? '' : currentTestOutcome,
          },
          controller.signal,
        );
        if (controller.signal.aborted || requestSeq !== requestSeqRef.current) {
          return;
        }
        const items = Array.isArray(listResp?.items) ? listResp.items : [];
        setListSupported(true);
        setRuns(items);
        setTotal(typeof listResp?.total === 'number' ? listResp.total : items.length);
        setHasMore(Boolean(listResp?.has_more));
        setHydrationFailures([]);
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
        setHydrationFailures([]);
        return;
      }

      const settled = await Promise.allSettled(
        runIds.map((id) => getRunStatus(id, controller.signal)),
      );
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current) {
        return;
      }

      const hydrated: RunStatusResponse[] = [];
      const failures: RunHydrationFailure[] = [];

      for (let i = 0; i < settled.length; i += 1) {
        const outcome = settled[i];
        const targetId = runIds[i];
        if (outcome.status === 'fulfilled') {
          hydrated.push(outcome.value);
        } else {
          if (
            (isApiError(outcome.reason) && outcome.reason.kind === 'aborted') ||
            (outcome.reason instanceof DOMException && outcome.reason.name === 'AbortError')
          ) {
            return;
          }
          failures.push(classifyHydrationFailure(targetId, outcome.reason));
        }
      }

      setRuns(hydrated);
      setTotal(hydrated.length);
      setHasMore(false);
      setHydrationFailures(failures);
    } catch (err) {
      if (
        controller.signal.aborted ||
        requestSeq !== requestSeqRef.current ||
        (isApiError(err) && err.kind === 'aborted') ||
        (err instanceof DOMException && err.name === 'AbortError')
      ) {
        return;
      }
      setHealth(null);
      setRuns([]);
      setHydrationFailures([]);
      setLoadError(err);
    } finally {
      if (!controller.signal.aborted && requestSeq === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [runIds]);

  const reloadServerList = useCallback(async () => {
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;
    const requestSeq = ++requestSeqRef.current;

    setLoading(true);
    setLoadError(null);
    try {
      const listResp = await listRuns(
        {
          limit: PAGE_LIMIT,
          offset,
          jobStatus: jobStatusFilter === 'all' ? '' : jobStatusFilter,
          testOutcome: testOutcomeFilter === 'all' ? '' : testOutcomeFilter,
        },
        controller.signal,
      );
      if (controller.signal.aborted || requestSeq !== requestSeqRef.current) {
        return;
      }
      const items = Array.isArray(listResp?.items) ? listResp.items : [];
      setRuns(items);
      setTotal(typeof listResp?.total === 'number' ? listResp.total : items.length);
      setHasMore(Boolean(listResp?.has_more));
    } catch (err) {
      if (
        controller.signal.aborted ||
        requestSeq !== requestSeqRef.current ||
        (isApiError(err) && err.kind === 'aborted') ||
        (err instanceof DOMException && err.name === 'AbortError')
      ) {
        return;
      }
      setLoadError(err);
    } finally {
      if (!controller.signal.aborted && requestSeq === requestSeqRef.current) {
        setLoading(false);
      }
    }
  }, [offset, jobStatusFilter, testOutcomeFilter]);

  useEffect(() => {
    void loadDashboard();
    return () => {
      loadAbortRef.current?.abort();
    };
  }, [loadDashboard]);

  useEffect(() => {
    if (!listFiltersChangedRef.current) {
      listFiltersChangedRef.current = true;
      return;
    }
    if (listSupported) {
      void reloadServerList();
    }
  }, [listSupported, reloadServerList]);

  const retryFailedRuns = useCallback(async () => {
    if (retryingFailures || hydrationFailures.length === 0) {
      return;
    }

    const failedIds = hydrationFailures.map((item) => item.runId);
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;

    setRetryingFailures(true);
    try {
      const settled = await Promise.allSettled(
        failedIds.map((id) => getRunStatus(id, controller.signal)),
      );
      if (controller.signal.aborted) {
        return;
      }

      const recovered = new Map<string, RunStatusResponse>();
      const remainingFailures: RunHydrationFailure[] = [];

      for (let i = 0; i < settled.length; i += 1) {
        const outcome = settled[i];
        const targetId = failedIds[i];
        if (outcome.status === 'fulfilled') {
          recovered.set(targetId, outcome.value);
        } else {
          if (
            (isApiError(outcome.reason) && outcome.reason.kind === 'aborted') ||
            (outcome.reason instanceof DOMException && outcome.reason.name === 'AbortError')
          ) {
            return;
          }
          remainingFailures.push(classifyHydrationFailure(targetId, outcome.reason));
        }
      }

      setRuns((prev) => {
        const byId = new Map(prev.map((run) => [run.run_id, run]));
        for (const [id, run] of recovered.entries()) {
          byId.set(id, run);
        }
        return runIds
          .map((id) => byId.get(id))
          .filter((run): run is RunStatusResponse => Boolean(run));
      });
      setHydrationFailures(remainingFailures);
    } finally {
      if (!controller.signal.aborted) {
        setRetryingFailures(false);
      }
    }
  }, [hydrationFailures, retryingFailures, runIds]);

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

  const handleConfirmClearHistory = () => {
    clearRunIds();
    setRuns([]);
    setTotal(0);
    setHasMore(false);
    setHydrationFailures([]);
    setSearchQuery('');
    setJobStatusFilter('all');
    setTestOutcomeFilter('all');
    setConfirmClearOpen(false);
  };

  const filteredRuns = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return runs.filter((run) => {
      if (jobStatusFilter !== 'all' && run.job_status !== jobStatusFilter) {
        return false;
      }
      if (testOutcomeFilter !== 'all' && run.test_outcome !== testOutcomeFilter) {
        return false;
      }
      if (query) {
        const haystack = [
          run.repo_url,
          run.commit_sha,
          run.run_id,
          run.branch ?? '',
        ]
          .join(' ')
          .toLowerCase();
        if (!haystack.includes(query)) {
          return false;
        }
      }
      return true;
    });
  }, [runs, searchQuery, jobStatusFilter, testOutcomeFilter]);

  const hasActiveFilters =
    searchQuery.trim().length > 0 ||
    jobStatusFilter !== 'all' ||
    testOutcomeFilter !== 'all';

  const resetFilters = () => {
    setOffset(0);
    setSearchQuery('');
    setJobStatusFilter('all');
    setTestOutcomeFilter('all');
  };

  const apiErr = isApiError(loadError) ? loadError : null;
  const isDisconnected =
    apiErr?.kind === 'network_unavailable' ||
    apiErr?.statusCode === 503 ||
    (health !== null && (health.status !== 'ok' || health.database !== 'ok'));

  const computeRunDuration = (run: RunStatusResponse): string => {
    if (!run.started_at || !run.completed_at) {
      return '—';
    }
    const startMs = Date.parse(run.started_at);
    const endMs = Date.parse(run.completed_at);
    if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || endMs < startMs) {
      return '—';
    }
    return formatDurationMs(endMs - startMs);
  };

  const hasExpandableSummary = (run: RunStatusResponse, demoSummary?: string | null): boolean =>
    Boolean(
      demoSummary ||
      run.error_message ||
      run.runner_id ||
      (run.started_at && run.completed_at),
    );

  const allFailuresDisconnected =
    hydrationFailures.length > 0 &&
    hydrationFailures.every((item) => item.kind === 'disconnected');
  const allFailuresNotFound =
    hydrationFailures.length > 0 &&
    hydrationFailures.every((item) => item.kind === 'not_found');

  const uniqueFailureDetails = hydrationFailures.map((item) => ({
    field: `${item.runId.slice(0, 8)}... (${failureKindLabel(item.kind)})`,
    issue: item.message,
  }));

  if (demo?.isDemoMode) {
    const filteredDemoRuns = demo.demoRuns.filter((run) => {
      if (jobStatusFilter !== 'all' && run.job_status !== jobStatusFilter) return false;
      if (testOutcomeFilter !== 'all' && run.test_outcome !== testOutcomeFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        if (
          !run.repo_url.toLowerCase().includes(q) &&
          !run.commit_sha.toLowerCase().includes(q) &&
          !run.run_id.toLowerCase().includes(q)
        ) {
          return false;
        }
      }
      return true;
    });

    return (
      <section aria-labelledby="dashboard-section-heading" className="cs-stack">
        <div className="cs-card cs-row-between">
          <div>
            <h2 id="dashboard-section-heading" className="cs-card-title">
              Verification Dashboard
            </h2>
            <p className="cs-help" style={{ margin: '4px 0 0' }}>
              Sample Demo Mode workspace — inspect runs, findings, patch previews, and impact views without a live runner.
            </p>
          </div>
          <div className="cs-row">
            <span className="badge badge-warning cs-demo-badge">DEMO MODE — SAMPLE DATA</span>
            <Link to="/repositories" className="cs-button cs-button--primary">
              Browse Sample Repositories
            </Link>
          </div>
        </div>

        <DashboardKpiGrid isDemoMode runs={demo.demoRuns} totalRuns={demo.demoRuns.length} />

        <div className="cs-charts-grid">
          <OutcomeDonutChart runs={demo.demoRuns} isDemoMode />
          <Activity24hChart runs={demo.demoRuns} isDemoMode />
        </div>

        <div className="cs-card cs-stack">
          <div className="cs-row" style={{ flexWrap: 'wrap', gap: '12px' }}>
            <input
              type="search"
              aria-label="Filter sample runs"
              className="input"
              placeholder="Filter by repo, SHA, or run ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              aria-label="Filter by job status"
              className="input"
              value={jobStatusFilter}
              onChange={(e) => setJobStatusFilter(e.target.value as 'all' | JobStatus)}
            >
              {JOB_STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter by test outcome"
              className="input"
              value={testOutcomeFilter}
              onChange={(e) => setTestOutcomeFilter(e.target.value as 'all' | TestOutcome)}
            >
              {TEST_OUTCOME_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {filteredDemoRuns.length === 0 ? (
            <EmptyState
              title="No sample runs match these filters"
              description="Clear or adjust the status/search filters to view the deterministic sample runs."
            />
          ) : (
            <div className="cs-table-wrap">
              <table className="cs-table">
                <thead>
                  <tr>
                    <th>Repository &amp; Commit</th>
                    <th>Job Status</th>
                    <th>Test Outcome</th>
                    <th>Created (UTC)</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDemoRuns.map((run) => {
                    const demoResult = DEMO_RESULTS_MAP[run.run_id];
                    const demoSummary = demoResult?.summary ?? null;
                    const canExpand = hasExpandableSummary(run, demoSummary);
                    const isExpanded = Boolean(expandedRunIds[run.run_id]);
                    const isRunning =
                      run.job_status === 'running' ||
                      run.job_status === 'claimed' ||
                      run.job_status === 'queued';
                    const isFailedOutcome =
                      run.test_outcome === 'failed' || run.test_outcome === 'error';
                    const summaryId = `demo-run-summary-${run.run_id}`;

                    return (
                      <FragmentRow
                        key={run.run_id}
                        rowClassName={`cs-runs-row${isRunning ? ' cs-runs-row--active' : ''}${
                          isFailedOutcome ? ' cs-runs-row--failed-tests' : ''
                        }`}
                        summaryId={summaryId}
                        canExpand={canExpand}
                        isExpanded={isExpanded}
                        colSpan={5}
                        mainCells={
                          <>
                            <td>
                              <div style={{ fontWeight: 600 }}>{run.repo_url}</div>
                              <div className="cs-mono cs-help">
                                {shortCommitSha(run.commit_sha)} · {run.branch ?? 'main'}
                              </div>
                              {isRunning && (
                                <div className="cs-running-hint">
                                  <Loader2 size={12} aria-hidden="true" className="cs-spinner" />
                                  <span>Execution in progress (sample state)</span>
                                </div>
                              )}
                            </td>
                            <td>
                              <JobStatusBadge status={run.job_status} />
                            </td>
                            <td>
                              <TestOutcomeBadge outcome={run.test_outcome} />
                            </td>
                            <td className="cs-mono cs-help">{formatRunTimestamp(run.created_at)}</td>
                            <td>
                              <div className="cs-row">
                                <Link to={`/run/${run.run_id}`} className="cs-button cs-button--primary">
                                  Inspect Run
                                </Link>
                                <Link to={`/patch-review/${run.run_id}`} className="cs-button">
                                  Patch Review
                                </Link>
                                {canExpand && (
                                  <button
                                    type="button"
                                    className="cs-button"
                                    aria-expanded={isExpanded}
                                    aria-controls={summaryId}
                                    onClick={() => toggleRunExpanded(run.run_id)}
                                  >
                                    {isExpanded ? (
                                      <ChevronDown size={14} aria-hidden="true" />
                                    ) : (
                                      <ChevronRight size={14} aria-hidden="true" />
                                    )}
                                    <span>Summary</span>
                                  </button>
                                )}
                              </div>
                            </td>
                          </>
                        }
                        summaryContent={
                          <div className="cs-run-summary-box">
                            <div className="cs-run-summary-grid">
                              <div>
                                <div className="cs-meta-label">Duration</div>
                                <div className="cs-meta-value cs-mono">{computeRunDuration(run)}</div>
                              </div>
                              <div>
                                <div className="cs-meta-label">Runner</div>
                                <div className="cs-meta-value cs-mono">{run.runner_id ?? '—'}</div>
                              </div>
                              <div>
                                <div className="cs-meta-label">Branch</div>
                                <div className="cs-meta-value cs-mono">{run.branch ?? 'main'}</div>
                              </div>
                            </div>
                            {demoSummary && <p className="cs-help" style={{ margin: 0 }}>{demoSummary}</p>}
                            {run.error_message && (
                              <p className="cs-field-error" style={{ margin: 0 }}>
                                {run.error_code ? `${run.error_code}: ` : ''}
                                {run.error_message}
                              </p>
                            )}
                          </div>
                        }
                      />
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    );
  }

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
            disabled={loading || retryingFailures}
          >
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
          <Link to="/run/new" className="cs-button cs-button--primary">
            New Verification Run
          </Link>
        </div>
      </div>

      {!loading && !loadError && (
        <DashboardKpiGrid isDemoMode={false} runs={runs} totalRuns={total} />
      )}

      {!loading && !loadError && runs.length > 0 && (
        <div className="cs-charts-grid">
          <OutcomeDonutChart runs={runs} isDemoMode={false} />
          <Activity24hChart runs={runs} isDemoMode={false} />
        </div>
      )}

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
            retryDisabled={loading}
          />
        ) : (
          <ErrorState
            title="Failed to load verification status"
            description={formatApiErrorMessage(loadError)}
            code={apiErr?.code}
            requestId={apiErr?.requestId}
            details={apiErr?.details}
            onRetry={() => void loadDashboard()}
            retryDisabled={loading}
          />
        )
      ) : null}

      {!loadError && !loading && runs.length === 0 && hydrationFailures.length > 0 ? (
        <div className="cs-stack">
          {allFailuresDisconnected ? (
            <DisconnectedState
              title="Unable to hydrate tracked verification runs"
              description={`${hydrationFailures.length} tracked ${hydrationFailures.length === 1 ? 'run' : 'runs'} failed to load because the backend API is unreachable or unavailable.`}
              onRetry={() => void retryFailedRuns()}
              retryDisabled={retryingFailures}
            />
          ) : (
            <ErrorState
              title={
                allFailuresNotFound
                  ? 'Tracked verification runs were not found'
                  : 'Failed to hydrate tracked verification runs'
              }
              description={
                allFailuresNotFound
                  ? 'None of the locally tracked verification runs were found on the backend (HTTP 404). You can retry or remove them from session history.'
                  : `${hydrationFailures.length} tracked ${hydrationFailures.length === 1 ? 'run' : 'runs'} could not be hydrated from GET /api/v1/runs/{run_id}.`
              }
              code={
                hydrationFailures.length === 1
                  ? hydrationFailures[0].code
                  : undefined
              }
              requestId={
                hydrationFailures.length === 1
                  ? hydrationFailures[0].requestId
                  : undefined
              }
              details={uniqueFailureDetails}
              onRetry={() => void retryFailedRuns()}
              retryDisabled={retryingFailures}
            />
          )}
          <div className="cs-row">
            <button
              type="button"
              className="cs-button cs-button--danger"
              onClick={handleConfirmClearHistory}
            >
              Remove unavailable runs from session
            </button>
          </div>
        </div>
      ) : null}

      {!loadError && runs.length > 0 && hydrationFailures.length > 0 ? (
        <div
          className="cs-state-panel cs-state-panel--warning"
          role="alert"
          aria-label="Partial run hydration warning"
        >
          <div className="cs-state-content cs-stack">
            <div className="cs-row-between">
              <div>
                <p className="cs-state-title">
                  {hydrationFailures.length} of {runIds.length} tracked{' '}
                  {runIds.length === 1 ? 'run' : 'runs'} could not be loaded
                </p>
                <p className="cs-state-description">
                  Successfully hydrated runs remain visible below. Unavailable runs are not omitted silently.
                </p>
              </div>
              <button
                type="button"
                className="cs-button"
                onClick={() => void retryFailedRuns()}
                disabled={retryingFailures || loading}
              >
                {retryingFailures ? 'Retrying failed runs...' : 'Retry failed runs'}
              </button>
            </div>
            <ul className="cs-error-details">
              {hydrationFailures.map((failure) => (
                <li key={failure.runId} className="cs-row-between" style={{ marginBottom: '6px' }}>
                  <span>
                    <span className="cs-mono">{failure.runId.slice(0, 8)}...</span> —{' '}
                    <strong>{failureKindLabel(failure.kind)}</strong>: {failure.message}
                  </span>
                  <button
                    type="button"
                    className="cs-button"
                    onClick={() => {
                      removeRunId(failure.runId);
                      setHydrationFailures((prev) =>
                        prev.filter((item) => item.runId !== failure.runId),
                      );
                    }}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : null}

      {loading ? (
        <LoadingState
          title="Loading dashboard"
          description="Checking backend readiness and loading verification runs."
        />
      ) : !loadError && runs.length === 0 && hydrationFailures.length === 0 ? (
        <div className="cs-stack">
          {listSupported && hasActiveFilters && (
            <div className="cs-row-between cs-card">
              <span className="cs-help">
                No runs match active backend filters.
              </span>
              <button type="button" className="cs-button" onClick={resetFilters}>
                Reset filters
              </button>
            </div>
          )}
          <EmptyState
            title={
              listSupported
                ? 'No recent verification runs'
                : 'No verification runs tracked in this session'
            }
            description={
              listSupported
                ? 'Submit a repository and pinned 40-character commit SHA to start an isolated verification run.'
                : 'Create a new verification run or open an existing run ID above.'
            }
            action={
              <Link to="/run/new" className="cs-button cs-button--primary">
                New Verification Run
              </Link>
            }
          />
        </div>
      ) : runs.length > 0 ? (
        <section className="cs-card cs-stack" aria-label="Tracked verification runs">
          <div className="cs-row-between">
            <div>
              <h3 className="cs-card-title">
                Recent Runs ({hasActiveFilters ? `${filteredRuns.length} of ${total}` : total})
              </h3>
              <span className="cs-help">
                {listSupported
                  ? 'Loaded via GET /api/v1/runs'
                  : 'Hydrated live via GET /api/v1/runs/{run_id}'}
              </span>
            </div>
            {!listSupported && runIds.length > 0 && (
              <button
                type="button"
                className="cs-button cs-button--danger"
                onClick={() => setConfirmClearOpen(true)}
                disabled={confirmClearOpen}
              >
                Clear session history
              </button>
            )}
          </div>

          {confirmClearOpen && (
            <div
              className="cs-advisory-note cs-row-between"
              role="region"
              aria-label="Confirm clear session history"
            >
              <span>
                Clear all {runIds.length} locally tracked verification{' '}
                {runIds.length === 1 ? 'run' : 'runs'} from this browser session?
              </span>
              <div className="cs-row">
                <button
                  type="button"
                  className="cs-button cs-button--danger"
                  onClick={handleConfirmClearHistory}
                >
                  Confirm clear
                </button>
                <button
                  type="button"
                  className="cs-button"
                  onClick={() => setConfirmClearOpen(false)}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          <div className="cs-filters-bar">
            <div className="cs-field" style={{ flex: 1, minWidth: '220px' }}>
              <label htmlFor="dashboard-run-search" className="cs-meta-label">
                Search tracked runs
              </label>
              <input
                id="dashboard-run-search"
                className="cs-input"
                type="search"
                placeholder="Filter by repository, commit SHA, or run ID"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>

            <div className="cs-field">
              <label htmlFor="dashboard-job-status-filter" className="cs-meta-label">
                Job Status
              </label>
              <select
                id="dashboard-job-status-filter"
                aria-label="Filter runs by job status"
                className="cs-select"
                value={jobStatusFilter}
                onChange={(e) => {
                  setOffset(0);
                  setJobStatusFilter(e.target.value as 'all' | JobStatus);
                }}
              >
                {JOB_STATUS_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="cs-field">
              <label htmlFor="dashboard-test-outcome-filter" className="cs-meta-label">
                Test Outcome
              </label>
              <select
                id="dashboard-test-outcome-filter"
                aria-label="Filter runs by test outcome"
                className="cs-select"
                value={testOutcomeFilter}
                onChange={(e) => {
                  setOffset(0);
                  setTestOutcomeFilter(e.target.value as 'all' | TestOutcome);
                }}
              >
                {TEST_OUTCOME_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {filteredRuns.length === 0 ? (
            <EmptyState
              title="No tracked runs match the selected filters"
              description="Adjust or reset the search query, job status, or test outcome filters."
              action={
                <button
                  type="button"
                  className="cs-button"
                  onClick={resetFilters}
                >
                  Reset filters
                </button>
              }
            />
          ) : (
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
                  {filteredRuns.map((run) => {
                    const canExpand = hasExpandableSummary(run);
                    const isExpanded = Boolean(expandedRunIds[run.run_id]);
                    const isRunning =
                      run.job_status === 'running' ||
                      run.job_status === 'claimed' ||
                      run.job_status === 'queued';
                    const isFailedOutcome =
                      run.test_outcome === 'failed' || run.test_outcome === 'error';
                    const summaryId = `run-summary-${run.run_id}`;

                    return (
                      <FragmentRow
                        key={run.run_id}
                        rowClassName={`cs-runs-row${isRunning ? ' cs-runs-row--active' : ''}${
                          isFailedOutcome ? ' cs-runs-row--failed-tests' : ''
                        }`}
                        summaryId={summaryId}
                        canExpand={canExpand}
                        isExpanded={isExpanded}
                        colSpan={6}
                        mainCells={
                          <>
                            <td>
                              <div className="cs-mono">
                                <Link to={`/run/${run.run_id}`}>
                                  {run.run_id.slice(0, 8)}...
                                </Link>
                              </div>
                              <div className="cs-help">{run.repo_url}</div>
                              {isRunning && (
                                <div className="cs-running-hint">
                                  <Loader2 size={12} aria-hidden="true" className="cs-spinner" />
                                  <span>Job active</span>
                                </div>
                              )}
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
                                {canExpand && (
                                  <button
                                    type="button"
                                    className="cs-button"
                                    aria-expanded={isExpanded}
                                    aria-controls={summaryId}
                                    onClick={() => toggleRunExpanded(run.run_id)}
                                  >
                                    {isExpanded ? (
                                      <ChevronDown size={14} aria-hidden="true" />
                                    ) : (
                                      <ChevronRight size={14} aria-hidden="true" />
                                    )}
                                    <span>Summary</span>
                                  </button>
                                )}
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
                          </>
                        }
                        summaryContent={
                          <div className="cs-run-summary-box">
                            <div className="cs-run-summary-grid">
                              <div>
                                <div className="cs-meta-label">Duration</div>
                                <div className="cs-meta-value cs-mono">{computeRunDuration(run)}</div>
                              </div>
                              <div>
                                <div className="cs-meta-label">Runner</div>
                                <div className="cs-meta-value cs-mono">{run.runner_id ?? '—'}</div>
                              </div>
                              <div>
                                <div className="cs-meta-label">Branch</div>
                                <div className="cs-meta-value cs-mono">{run.branch ?? '—'}</div>
                              </div>
                              <div>
                                <div className="cs-meta-label">Completed (UTC)</div>
                                <div className="cs-meta-value cs-mono">
                                  {formatRunTimestamp(run.completed_at)}
                                </div>
                              </div>
                            </div>
                            {run.error_message && (
                              <p className="cs-field-error" style={{ margin: 0 }}>
                                {run.error_code ? `${run.error_code}: ` : ''}
                                {run.error_message}
                              </p>
                            )}
                          </div>
                        }
                      />
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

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

interface FragmentRowProps {
  rowClassName: string;
  summaryId: string;
  canExpand: boolean;
  isExpanded: boolean;
  colSpan: number;
  mainCells: ReactNode;
  summaryContent: ReactNode;
}

function FragmentRow({
  rowClassName,
  summaryId,
  canExpand,
  isExpanded,
  colSpan,
  mainCells,
  summaryContent,
}: FragmentRowProps) {
  return (
    <Fragment>
      <tr className={rowClassName}>{mainCells}</tr>
      {canExpand && isExpanded && (
        <tr id={summaryId} className="cs-runs-summary-row">
          <td colSpan={colSpan}>{summaryContent}</td>
        </tr>
      )}
    </Fragment>
  );
}
