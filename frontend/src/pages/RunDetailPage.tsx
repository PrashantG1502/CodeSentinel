import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CodeSentinelApiError } from "../api/client";
import { getRuntimeConfig } from "../api/config";
import {
  mapContractFindingToDomain,
  type RunResultsResponse,
  type RunStatusResponse,
} from "../api/contracts";
import { formatApiErrorMessage, isApiError } from "../api/errors";
import {
  cancelRun,
  getRunAiAnalysis,
  getRunFindings,
  getRunResults,
  getRunStatus,
  updateFindingStatus,
} from "../api/runs";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { FindingsPanel } from "../components/findings/FindingsPanel";
import { AiAnalysisPanel } from "../components/runs/AiAnalysisPanel";
import { TestIntelligencePanel } from "../components/runs/TestIntelligencePanel";
import { DisconnectedState } from "../components/states/DisconnectedState";
import { ErrorState } from "../components/states/ErrorState";
import { LoadingState } from "../components/states/LoadingState";
import { UnverifiedState } from "../components/states/UnverifiedState";
import { JobStatusBadge } from "../components/status/JobStatusBadge";
import { TestOutcomeBadge } from "../components/status/TestOutcomeBadge";
import "../components/ui.css";
import { AiExplanationPanel } from "../components/verification/AiExplanationPanel";
import { FindingsList } from "../components/verification/FindingsList";
import { SafeLogViewer } from "../components/verification/SafeLogViewer";
import { TestCounts } from "../components/verification/TestCounts";
import {
  canHaveExecutionResults,
  isTerminalJobStatus,
} from "../domain/verification";
import { usePolling } from "../hooks/usePolling";
import { useRecentRuns } from "../hooks/useRecentRuns";
import { useOptionalDemo } from "../demo/DemoContext";
import { DEMO_AI_BY_RUN, DEMO_RESULTS_MAP } from "../demo/demoData";
import type {
  FindingStatus,
  PersistedFinding,
  RunAiAnalysisResponse,
} from "../types/contracts";
import { formatDurationMs, formatRunTimestamp } from "../utils/formatters";

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;
const POLL_INTERVAL_MS = 2000;
const MAX_POST_TERMINAL_AI_POLLS = 10;

function isNotFoundError(err: unknown): boolean {
  if (err instanceof CodeSentinelApiError && err.status === 404) return true;
  if (isApiError(err) && err.statusCode === 404) return true;
  return false;
}

interface RunDetailBundle {
  status: RunStatusResponse;
  results: RunResultsResponse | null;
  resultsError: unknown;
  persistedFindings: PersistedFinding[] | null;
  findingsError: unknown;
  aiAnalysis: RunAiAnalysisResponse | null;
  aiError: unknown;
}

export function RunDetailPage() {
  const params = useParams();
  const runId = params.runId ?? params.id ?? "";
  const demo = useOptionalDemo();
  const isDemo = Boolean(demo?.isDemoMode);
  const { addRunId } = useRecentRuns();
  const isValidRunId = isDemo ? Boolean(runId) : UUID_RE.test(runId);

  const [cancelling, setCancelling] = useState(false);
  const [cancelError, setCancelError] = useState<unknown>(null);
  const [triageFindingsOverride, setTriageFindingsOverride] = useState<
    PersistedFinding[] | null
  >(null);
  const [findingsErrorOverride, setFindingsErrorOverride] = useState<
    unknown | undefined
  >(undefined);
  const [aiAnalysisOverride, setAiAnalysisOverride] = useState<
    RunAiAnalysisResponse | null | undefined
  >(undefined);
  const [aiErrorOverride, setAiErrorOverride] = useState<unknown | undefined>(
    undefined
  );
  const [aiPollAttempts, setAiPollAttempts] = useState(0);
  const activeRunIdRef = useRef(runId);
  const enrichmentInFlightRef = useRef(false);

  activeRunIdRef.current = runId;

  useEffect(() => {
    setCancelling(false);
    setCancelError(null);
    setTriageFindingsOverride(null);
    setFindingsErrorOverride(undefined);
    setAiAnalysisOverride(undefined);
    setAiErrorOverride(undefined);
    setAiPollAttempts(0);
    enrichmentInFlightRef.current = false;
  }, [runId]);

  const fetchRunBundle = useCallback(
    async (signal: AbortSignal): Promise<RunDetailBundle> => {
      if (isDemo && demo) {
        const status = demo.demoRunStatuses[runId];
        if (!status) {
          throw new CodeSentinelApiError({
            status: 404,
            code: "DEMO_RUN_NOT_FOUND",
            message: `Sample run "${runId}" was not found in Demo Mode.`,
          });
        }
        return {
          status,
          results: DEMO_RESULTS_MAP[runId] ?? null,
          resultsError: null,
          persistedFindings: demo.demoFindings.filter((f) => f.run_id === runId),
          findingsError: null,
          aiAnalysis: DEMO_AI_BY_RUN[runId] ?? null,
          aiError: null,
        };
      }
      const status = await getRunStatus(runId, signal);
      if (!canHaveExecutionResults(status.job_status)) {
        return {
          status,
          results: null,
          resultsError: null,
          persistedFindings: null,
          findingsError: null,
          aiAnalysis: null,
          aiError: null,
        };
      }

      try {
        const results = await getRunResults(runId, signal);
        const [findingsSettlement, aiSettlement] = await Promise.allSettled([
          getRunFindings(runId, {}, signal),
          getRunAiAnalysis(runId, signal),
        ]);

        let persistedFindings: PersistedFinding[] | null = null;
        let findingsError: unknown = null;
        if (findingsSettlement.status === "fulfilled") {
          persistedFindings = Array.isArray(findingsSettlement.value?.items)
            ? findingsSettlement.value.items
            : null;
        } else if (!isNotFoundError(findingsSettlement.reason)) {
          findingsError = findingsSettlement.reason;
        }

        let aiAnalysis: RunAiAnalysisResponse | null = null;
        let aiError: unknown = null;
        if (aiSettlement.status === "fulfilled") {
          aiAnalysis =
            aiSettlement.value &&
            typeof aiSettlement.value.analysis_status === "string"
              ? aiSettlement.value
              : null;
        } else if (!isNotFoundError(aiSettlement.reason)) {
          aiError = aiSettlement.reason;
        }

        return {
          status,
          results,
          resultsError: null,
          persistedFindings,
          findingsError,
          aiAnalysis,
          aiError,
        };
      } catch (err) {
        if (
          signal.aborted ||
          (isApiError(err) && err.kind === "aborted") ||
          (err instanceof DOMException && err.name === "AbortError")
        ) {
          throw err;
        }
        return {
          status,
          results: null,
          resultsError: err,
          persistedFindings: null,
          findingsError: null,
          aiAnalysis: null,
          aiError: null,
        };
      }
    },
    [runId]
  );

  const shouldStopPolling = useCallback(
    (bundle: RunDetailBundle) => isTerminalJobStatus(bundle.status.job_status),
    []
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
      setTriageFindingsOverride(data.persistedFindings);
      setFindingsErrorOverride(undefined);
      setAiAnalysisOverride(undefined);
      setAiErrorOverride(undefined);
    }
  }, [data, addRunId]);

  const fetchEnrichment = useCallback(async (targetRunId: string) => {
    if (!targetRunId || enrichmentInFlightRef.current) return;
    enrichmentInFlightRef.current = true;
    try {
      const [findingsSettlement, aiSettlement] = await Promise.allSettled([
        getRunFindings(targetRunId),
        getRunAiAnalysis(targetRunId),
      ]);
      if (activeRunIdRef.current !== targetRunId) return;

      if (findingsSettlement.status === "fulfilled") {
        setFindingsErrorOverride(null);
        setTriageFindingsOverride(
          Array.isArray(findingsSettlement.value?.items)
            ? findingsSettlement.value.items
            : null
        );
      } else if (isNotFoundError(findingsSettlement.reason)) {
        setFindingsErrorOverride(null);
      } else {
        setFindingsErrorOverride(findingsSettlement.reason);
      }

      if (aiSettlement.status === "fulfilled") {
        setAiErrorOverride(null);
        setAiAnalysisOverride(
          aiSettlement.value &&
            typeof aiSettlement.value.analysis_status === "string"
            ? aiSettlement.value
            : null
        );
      } else if (isNotFoundError(aiSettlement.reason)) {
        setAiErrorOverride(null);
        setAiAnalysisOverride(null);
      } else {
        setAiErrorOverride(aiSettlement.reason);
      }
    } finally {
      enrichmentInFlightRef.current = false;
    }
  }, []);

  const activeBundle =
    data && data.status.run_id.toLowerCase() === runId.toLowerCase() ? data : null;
  const statusData = activeBundle?.status ?? null;
  const resultsData = activeBundle?.results ?? null;
  const resultsError = activeBundle?.resultsError ?? null;
  const persistedFindings =
    activeBundle !== null
      ? (triageFindingsOverride ?? activeBundle.persistedFindings)
      : null;
  const findingsError =
    findingsErrorOverride !== undefined
      ? findingsErrorOverride
      : (activeBundle?.findingsError ?? null);
  const aiAnalysis =
    aiAnalysisOverride !== undefined
      ? aiAnalysisOverride
      : (activeBundle?.aiAnalysis ?? null);
  const aiError =
    aiErrorOverride !== undefined
      ? aiErrorOverride
      : (activeBundle?.aiError ?? null);

  const shouldPollPostTerminalAi =
    !error &&
    statusData !== null &&
    resultsData !== null &&
    (statusData.job_status === "completed" || statusData.job_status === "failed") &&
    aiAnalysis === null &&
    aiError === null &&
    aiPollAttempts < MAX_POST_TERMINAL_AI_POLLS;

  useEffect(() => {
    if (!shouldPollPostTerminalAi || !runId) return;

    const timer = window.setTimeout(() => {
      setAiPollAttempts((prev) => prev + 1);
      void fetchEnrichment(runId);
    }, POLL_INTERVAL_MS);

    return () => window.clearTimeout(timer);
  }, [shouldPollPostTerminalAi, aiPollAttempts, runId, fetchEnrichment]);

  const handleCancel = async () => {
    if (isDemo && demo && runId) {
      demo.cancelDemoRun(runId);
      refresh();
      return;
    }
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

  const handleUpdateFindingStatus = async (
    findingId: string,
    nextStatus: FindingStatus,
    resolutionNote?: string
  ) => {
    const updated =
      isDemo && demo
        ? demo.updateDemoFinding(
            findingId,
            nextStatus,
            (resolutionNote ?? "").trim() || null
          )
        : await updateFindingStatus(findingId, {
            status: nextStatus,
            resolution_note: resolutionNote,
          });
    if (!updated) {
      return;
    }
    setTriageFindingsOverride((prev) => {
      const base = prev ?? data?.persistedFindings ?? null;
      return base
        ? base.map((item) =>
            item.finding_id === updated.finding_id ? updated : item
          )
        : base;
    });
  };

  const mappedFindings = useMemo(
    () =>
      resultsData
        ? resultsData.findings.map((finding, index) =>
            mapContractFindingToDomain(finding, index)
          )
        : [],
    [resultsData]
  );
  const isTerminal =
    statusData !== null && isTerminalJobStatus(statusData.job_status);

  const apiErr = isApiError(error) ? error : null;
  const isNotFound = apiErr?.statusCode === 404;
  const isDisconnected =
    apiErr?.kind === "network_unavailable" || apiErr?.statusCode === 503;

  const resultsApiErr = isApiError(resultsError) ? resultsError : null;
  const isResultsDisconnected =
    resultsApiErr?.kind === "network_unavailable" || resultsApiErr?.statusCode === 503;

  const cancelApiErr = isApiError(cancelError) ? cancelError : null;
  const isRefreshing = viewState === "refreshing";
  const showLastKnownStatus = Boolean(error) && !isNotFound && statusData !== null;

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

  return (
    <section aria-labelledby="run-detail-heading" className="cs-stack">
      <div className="cs-row-between">
        <div>
          <h1 id="run-detail-heading" className="cs-card-title">
            Verification Run Details
          </h1>
          <span className="cs-help cs-mono">{runId}</span>
        </div>
        <div className="cs-row">
          <button
            type="button"
            className="cs-button"
            onClick={() => {
              setAiPollAttempts(0);
              refresh();
            }}
            disabled={viewState === "loading" || isRefreshing}
          >
            {isRefreshing ? "Refreshing..." : "Refresh"}
          </button>
          {statusData && !isTerminal && !error && (
            <button
              type="button"
              className="cs-button cs-button--danger"
              onClick={() => void handleCancel()}
              disabled={cancelling}
            >
              {cancelling ? "Cancelling..." : "Cancel Run"}
            </button>
          )}
          <Link to={`/patch-review/${runId}`} className="cs-button">
            Patch Review
          </Link>
          <Link to={`/impact/${runId}`} className="cs-button">
            Impact View
          </Link>
          <Link to="/run/new" className="cs-button">
            New Run
          </Link>
          <Link to="/" className="cs-button">
            Dashboard
          </Link>
        </div>
      </div>

      {(viewState === "idle" || viewState === "loading") && !statusData && !error && (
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

      {statusData && !isNotFound && (
        <div className="cs-card cs-stack">
          {showLastKnownStatus && (
            <div className="cs-advisory-note" role="status">
              Last-known status (refresh failed) — current results, checks, findings, and logs are hidden until status refresh succeeds.
            </div>
          )}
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
                {statusData.branch ?? "—"}
              </div>
            </div>
            <div>
              <div className="cs-meta-label">Runner</div>
              <div className="cs-meta-value cs-mono">
                {statusData.runner_id ?? "unassigned"}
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
            statusData.error_code === "SANDBOX_UNAVAILABLE" ? (
              <DisconnectedState
                title={`Runner sandbox unavailable (${statusData.error_code})`}
                description={statusData.error_message}
                onRetry={refresh}
              />
            ) : (
              <ErrorState
                title={statusData.error_code ?? "Run execution error"}
                description={statusData.error_message}
                code={statusData.error_code ?? undefined}
              />
            )
          )}

          {statusData.test_outcome === "unverified" && (
            <UnverifiedState
              title="Verification outcome is unverified"
              description="Execution did not produce verified test results and must not be treated as passing."
            />
          )}
        </div>
      )}

      {!error && resultsData && (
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
                        <td>{check.message ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <ErrorBanner
            error={findingsError}
            onRetry={() => {
              setFindingsErrorOverride(undefined);
              void fetchEnrichment(runId);
            }}
          />

          {persistedFindings !== null ? (
            <FindingsPanel
              findings={persistedFindings}
              onUpdateStatus={handleUpdateFindingStatus}
            />
          ) : (
            <FindingsList findings={mappedFindings} />
          )}

          <SafeLogViewer
            logs={
              resultsData.logs_excerpt !== null
                ? {
                    text: resultsData.logs_excerpt,
                    truncated: resultsData.logs_truncated,
                    lineCount: resultsData.logs_excerpt
                      ? resultsData.logs_excerpt.split("\n").length
                      : 0,
                  }
                : null
            }
          />
        </>
      )}

      {!error && statusData && resultsError ? (
        <div className="cs-stack">
          {isResultsDisconnected ? (
            <DisconnectedState
              title="Execution results unavailable"
              description={formatApiErrorMessage(resultsError)}
              onRetry={isRefreshing ? undefined : refresh}
              retryDisabled={isRefreshing}
            />
          ) : (
            <ErrorState
              title="Unable to load execution results"
              description={formatApiErrorMessage(resultsError)}
              code={resultsApiErr?.code}
              requestId={resultsApiErr?.requestId}
              details={resultsApiErr?.details}
              onRetry={isRefreshing ? undefined : refresh}
              retryDisabled={isRefreshing}
            />
          )}
          {isRefreshing && (
            <div className="cs-row" role="status">
              <button type="button" className="cs-button" disabled aria-busy="true">
                {isResultsDisconnected ? "Rechecking..." : "Retrying..."}
              </button>
              <span className="cs-help">Retrying execution results request...</span>
            </div>
          )}
        </div>
      ) : null}

      {!error && statusData && !resultsData && !resultsError && !isTerminal && (
        <LoadingState
          title="Execution results pending"
          description="Checks, findings, and execution logs will be fetched once the verification job completes."
        />
      )}

      {!error && statusData && (
        aiAnalysis || aiError || shouldPollPostTerminalAi ? (
          <AiAnalysisPanel
            analysis={aiAnalysis}
            isTerminal={isTerminal}
            isPollingAi={shouldPollPostTerminalAi}
            error={aiError}
            onRetry={() => {
              setAiErrorOverride(undefined);
              setAiPollAttempts(0);
              void fetchEnrichment(runId);
            }}
          />
        ) : (
          <AiExplanationPanel
            explanation={null}
            availability={isTerminal ? "unavailable" : "pending"}
            unavailableTitle={
              isTerminal
                ? "AI analysis unavailable on current backend contract"
                : "AI analysis pending"
            }
            unavailableDescription={
              isTerminal
                ? "No server-side AI analysis record is available yet for this verification run."
                : "Advisory AI analysis runs after verification execution completes."
            }
          />
        )
      )}

      {!error && statusData && (
        <TestIntelligencePanel
          runId={statusData.run_id}
          repoUrl={statusData.repo_url}
          isDemo={isDemo}
        />
      )}
    </section>
  );
}
