import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { getRuntimeConfig } from '../api/config.ts';
import {
  mapContractFindingToDomain,
  type RunResultsResponse,
  type RunStatusResponse,
} from '../api/contracts.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import { cancelRun, getRunResults, getRunStatus } from '../api/runs.ts';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import { UnverifiedState } from '../components/states/UnverifiedState.tsx';
import { JobStatusBadge } from '../components/status/JobStatusBadge.tsx';
import { TestOutcomeBadge } from '../components/status/TestOutcomeBadge.tsx';
import '../components/ui.css';
import { AiExplanationPanel } from '../components/verification/AiExplanationPanel.tsx';
import { FindingsList } from '../components/verification/FindingsList.tsx';
import { SafeLogViewer } from '../components/verification/SafeLogViewer.tsx';
import { TestCounts } from '../components/verification/TestCounts.tsx';
import {
  canHaveExecutionResults,
  isTerminalJobStatus,
} from '../domain/verification.ts';
import { usePolling } from '../hooks/usePolling.ts';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import { formatDurationMs, formatRunTimestamp } from '../utils/formatters.ts';

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

interface RunDetailBundle {
  status: RunStatusResponse;
  results: RunResultsResponse | null;
}

export function RunDetailPage() {
  const { runId = '' } = useParams();
  const { addRunId } = useRecentRuns();
  const isValidRunId = UUID_RE.test(runId);

  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<unknown>(null);

  useEffect(() => {
    setCancelling(false);
    setCancelError(null);
  }, [runId]);

  const fetchRunBundle = useCallback(
    async (signal: AbortSignal): Promise<RunDetailBundle> => {
      const status = await getRunStatus(runId, signal);
      if (!canHaveExecutionResults(status.job_status)) {
        return { status, results: null };
      }
      const results = await getRunResults(runId, signal);
      return { status, results };
    },
    [runId],
  );

  const shouldStopPolling = useCallback(
    (bundle: RunDetailBundle) => isTerminalJobStatus(bundle.status.job_status),
    [],
  );

  const {
    data,
    viewState,
    error,
    errorMessage,
    isPolling,
    refresh,
  } = usePolling<RunDetailBundle>({
    pollKey: isValidRunId ? `run-detail:${runId}` : null,
    fetcher: fetchRunBundle,
    shouldStop: shouldStopPolling,
    intervalMs: getRuntimeConfig().pollIntervalMs,
    enabled: isValidRunId,
    stopOnError: true,
  });

  useEffect(() => {
    if (data?.status.run_id) {
      addRunId(data.status.run_id);
    }
  }, [data?.status.run_id, addRunId]);

  const handleCancel = async () => {
    if (!isValidRunId || cancelling) {
      return;
    }
    setCancelling(true);
    setCancelError(null);
    try {
      await cancelRun(runId);
      refresh();
    } catch (err) {
      setCancelError(err);
    } finally {
      setCancelling(false);
    }
  };

  if (!isValidRunId) {
    return (
      <section className="cs-stack" aria-label="Invalid run identifier">
        <ErrorState
          title="Invalid verification run ID"
          description={`"${runId}" is not a valid canonical UUID run identifier.`}
          code="INVALID_RUN_ID"
        />
        <div>
          <Link to="/" className="cs-button">
            Back to Dashboard
          </Link>
        </div>
      </section>
    );
  }

  const statusData = data?.status ?? null;
  const resultsData = data?.results ?? null;
  const mappedFindings = useMemo(
    () =>
      resultsData
        ? resultsData.findings.map((finding, index) =>
            mapContractFindingToDomain(finding, index),
          )
        : [],
    [resultsData],
  );
  const isTerminal =
    statusData !== null && isTerminalJobStatus(statusData.job_status);

  const apiErr = isApiError(error) ? error : null;
  const isDisconnected =
    apiErr?.kind === 'network_unavailable' || apiErr?.statusCode === 503;

  const cancelApiErr = isApiError(cancelError) ? cancelError : null;

  return (
    <section aria-labelledby="run-detail-heading" className="cs-stack">
      <div className="cs-row-between">
        <div>
          <h2 id="run-detail-heading" className="cs-card-title">
            Verification Run Details
          </h2>
          <span className="cs-help cs-mono">{runId}</span>
        </div>
        <div className="cs-row">
          <button
            type="button"
            className="cs-button"
            onClick={refresh}
            disabled={viewState === 'loading' || viewState === 'refreshing'}
          >
            Refresh
          </button>
          {statusData && !isTerminal && (
            <button
              type="button"
              className="cs-button cs-button--danger"
              onClick={() => void handleCancel()}
              disabled={cancelling}
            >
              {cancelling ? 'Cancelling...' : 'Cancel Run'}
            </button>
          )}
          <Link to="/run/new" className="cs-button">
            New Run
          </Link>
          <Link to="/" className="cs-button">
            Dashboard
          </Link>
        </div>
      </div>

      {(viewState === 'idle' || viewState === 'loading') && !statusData && !error && (
        <LoadingState
          title="Loading verification run"
          description="Fetching run status and execution results from the backend."
        />
      )}

      {error ? (
        isDisconnected ? (
          <DisconnectedState
            title="Backend API unavailable"
            description={errorMessage ?? formatApiErrorMessage(error)}
            onRetry={refresh}
          />
        ) : (
          <ErrorState
            title="Unable to load verification run"
            description={errorMessage ?? formatApiErrorMessage(error)}
            code={apiErr?.code}
            requestId={apiErr?.requestId}
            details={apiErr?.details}
            onRetry={refresh}
          />
        )
      ) : null}

      {cancelError ? (
        <ErrorState
          title="Unable to cancel run"
          description={formatApiErrorMessage(cancelError)}
          code={cancelApiErr?.code}
          requestId={cancelApiErr?.requestId}
          details={cancelApiErr?.details}
        />
      ) : null}

      {statusData && (
        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <div className="cs-row">
              <JobStatusBadge status={statusData.job_status} />
              <TestOutcomeBadge outcome={statusData.test_outcome} />
              {isPolling && !isTerminal && (
                <span className="cs-help" role="status">
                  Polling live status...
                </span>
              )}
            </div>
            <span className="cs-help cs-mono">
              Commit: {statusData.commit_sha}
            </span>
          </div>

          <div className="cs-meta-grid">
            <div>
              <div className="cs-meta-label">Repository</div>
              <div className="cs-meta-value cs-mono">{statusData.repo_url}</div>
            </div>
            <div>
              <div className="cs-meta-label">Branch</div>
              <div className="cs-meta-value cs-mono">
                {statusData.branch ?? '—'}
              </div>
            </div>
            <div>
              <div className="cs-meta-label">Runner</div>
              <div className="cs-meta-value cs-mono">
                {statusData.runner_id ?? 'unassigned'}
              </div>
            </div>
            <div>
              <div className="cs-meta-label">Created</div>
              <div className="cs-meta-value">
                {formatRunTimestamp(statusData.created_at)}
              </div>
            </div>
            <div>
              <div className="cs-meta-label">Started</div>
              <div className="cs-meta-value">
                {formatRunTimestamp(statusData.started_at)}
              </div>
            </div>
            <div>
              <div className="cs-meta-label">Completed</div>
              <div className="cs-meta-value">
                {formatRunTimestamp(statusData.completed_at)}
              </div>
            </div>
          </div>

          {statusData.error_message && (
            statusData.error_code === 'SANDBOX_UNAVAILABLE' ? (
              <DisconnectedState
                title={`Runner sandbox unavailable (${statusData.error_code})`}
                description={statusData.error_message}
                onRetry={refresh}
              />
            ) : (
              <ErrorState
                title={statusData.error_code ?? 'Run execution error'}
                description={statusData.error_message}
                code={statusData.error_code ?? undefined}
              />
            )
          )}

          {statusData.test_outcome === 'unverified' && (
            <UnverifiedState
              title="Verification outcome is unverified"
              description="Execution did not produce verified test results and must not be treated as passing."
            />
          )}
        </div>
      )}

      {resultsData && (
        <>
          {resultsData.summary && (
            <div className="cs-card">
              <strong>Summary:</strong> {resultsData.summary}
            </div>
          )}

          <section className="cs-card cs-stack" aria-label="Check counts and metrics">
            <h3 className="cs-card-title">Execution Metrics</h3>
            <TestCounts
              counts={
                resultsData.metrics
                  ? {
                      passed: resultsData.metrics.checks_passed,
                      failed: resultsData.metrics.checks_failed,
                      error: resultsData.metrics.checks_error,
                      total: resultsData.metrics.checks_total,
                    }
                  : null
              }
              durationMs={resultsData.metrics?.duration_ms ?? null}
            />
          </section>

          <section className="cs-card cs-stack" aria-label="Executed checks">
            <div className="cs-row-between">
              <h3 className="cs-card-title">
                Checks ({resultsData.checks.length})
              </h3>
            </div>
            {resultsData.checks.length === 0 ? (
              <p className="cs-help" style={{ margin: 0 }}>
                No check outcomes recorded yet for this run.
              </p>
            ) : (
              <div className="cs-table-wrap">
                <table className="cs-table">
                  <thead>
                    <tr>
                      <th>Check</th>
                      <th>Outcome</th>
                      <th>Duration</th>
                      <th>Message</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resultsData.checks.map((check) => (
                      <tr key={check.name}>
                        <td className="cs-mono">{check.name}</td>
                        <td>
                          <TestOutcomeBadge outcome={check.outcome} scope="check" />
                        </td>
                        <td className="cs-help cs-mono">
                          {formatDurationMs(check.duration_ms)}
                        </td>
                        <td>{check.message ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <FindingsList findings={mappedFindings} />

          <SafeLogViewer
            logs={
              resultsData.logs_excerpt !== null
                ? {
                    text: resultsData.logs_excerpt,
                    truncated: resultsData.logs_truncated,
                    lineCount: resultsData.logs_excerpt
                      ? resultsData.logs_excerpt.split('\n').length
                      : 0,
                  }
                : null
            }
          />
        </>
      )}

      {statusData && !resultsData && !isTerminal && (
        <LoadingState
          title="Execution results pending"
          description="Checks, findings, and execution logs will be fetched once the verification job completes."
        />
      )}

      {statusData && (
        <AiExplanationPanel
          explanation={null}
          availability={isTerminal ? 'unavailable' : 'pending'}
          unavailableTitle={
            isTerminal
              ? 'AI analysis unavailable on current backend contract'
              : 'AI analysis pending'
          }
          unavailableDescription={
            isTerminal
              ? 'No server-side AI analysis endpoint is exposed on the current backend contract. Pending Member 4 and Member 1 integration.'
              : 'Advisory AI analysis waits for verification completion and requires the confirmed server-side AI endpoint (Members 1 & 4).'
          }
        />
      )}
    </section>
  );
}
