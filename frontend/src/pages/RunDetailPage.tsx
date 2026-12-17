import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { CodeSentinelApiError } from "../api/client";
import {
  cancelRun,
  getRunAiAnalysis,
  getRunFindings,
  getRunResults,
  getRunStatus,
  updateFindingStatus,
} from "../api/runs";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { JobStatusBadge, TestOutcomeBadge } from "../components/common/StatusBadge";
import { FindingsPanel } from "../components/findings/FindingsPanel";
import { AiAnalysisPanel } from "../components/runs/AiAnalysisPanel";
import { ChecksTable } from "../components/runs/ChecksTable";
import { LogsViewer } from "../components/runs/LogsViewer";
import { useRecentRuns } from "../hooks/useRecentRuns";
import {
  TERMINAL_JOB_STATUSES,
  type Finding,
  type FindingStatus,
  type PersistedFinding,
  type RunAiAnalysisResponse,
  type RunResultsResponse,
  type RunStatusResponse,
} from "../types/contracts";

const POLL_INTERVAL_MS = 2000;
const MAX_POST_TERMINAL_AI_POLLS = 10;

function isNotFoundError(err: unknown): boolean {
  return err instanceof CodeSentinelApiError && err.status === 404;
}

export function RunDetailPage() {
  const { id: runId = "" } = useParams();
  const { addRunId } = useRecentRuns();
  const [statusData, setStatusData] = useState<RunStatusResponse | null>(null);
  const [resultsData, setResultsData] = useState<RunResultsResponse | null>(null);
  const [persistedFindings, setPersistedFindings] = useState<PersistedFinding[] | null>(
    null
  );
  const [aiAnalysis, setAiAnalysis] = useState<RunAiAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [cancelError, setCancelError] = useState<unknown>(null);
  const [findingsError, setFindingsError] = useState<unknown>(null);
  const [aiError, setAiError] = useState<unknown>(null);
  const [aiPollAttempts, setAiPollAttempts] = useState(0);
  const activeRunIdRef = useRef(runId);
  const enrichmentInFlightRef = useRef(false);

  activeRunIdRef.current = runId;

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
        setFindingsError(null);
        if (Array.isArray(findingsSettlement.value?.items)) {
          setPersistedFindings(findingsSettlement.value.items);
        } else {
          setPersistedFindings(null);
        }
      } else if (isNotFoundError(findingsSettlement.reason)) {
        setFindingsError(null);
        setPersistedFindings(null);
      } else {
        setFindingsError(findingsSettlement.reason);
      }

      if (aiSettlement.status === "fulfilled") {
        setAiError(null);
        if (
          aiSettlement.value &&
          typeof aiSettlement.value.analysis_status === "string"
        ) {
          setAiAnalysis(aiSettlement.value);
        } else {
          setAiAnalysis(null);
        }
      } else if (isNotFoundError(aiSettlement.reason)) {
        setAiError(null);
        setAiAnalysis(null);
      } else {
        setAiError(aiSettlement.reason);
      }
    } finally {
      enrichmentInFlightRef.current = false;
    }
  }, []);

  const fetchRunDetails = useCallback(async () => {
    if (!runId) return;
    const targetRunId = runId;
    try {
      const [nextStatus, nextResults] = await Promise.all([
        getRunStatus(targetRunId),
        getRunResults(targetRunId),
      ]);
      if (activeRunIdRef.current !== targetRunId) return;

      setStatusData(nextStatus);
      setResultsData(nextResults);
      setError(null);
      addRunId(nextStatus.run_id);

      await fetchEnrichment(targetRunId);
    } catch (err) {
      if (activeRunIdRef.current !== targetRunId) return;
      setError(err);
    } finally {
      if (activeRunIdRef.current === targetRunId) {
        setLoading(false);
      }
    }
  }, [runId, addRunId, fetchEnrichment]);

  useEffect(() => {
    setLoading(true);
    setStatusData(null);
    setResultsData(null);
    setPersistedFindings(null);
    setAiAnalysis(null);
    setError(null);
    setCancelError(null);
    setFindingsError(null);
    setAiError(null);
    setAiPollAttempts(0);
    enrichmentInFlightRef.current = false;
    void fetchRunDetails();
  }, [fetchRunDetails]);

  useEffect(() => {
    if (!statusData) return;
    if (TERMINAL_JOB_STATUSES.has(statusData.job_status)) return;

    const timer = window.setInterval(() => {
      void fetchRunDetails();
    }, POLL_INTERVAL_MS);

    return () => window.clearInterval(timer);
  }, [statusData, fetchRunDetails]);

  const shouldPollPostTerminalAi =
    statusData !== null &&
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
    if (!runId) return;
    setCancelling(true);
    setCancelError(null);
    try {
      await cancelRun(runId);
      await fetchRunDetails();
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
    const updated = await updateFindingStatus(findingId, {
      status: nextStatus,
      resolution_note: resolutionNote,
    });
    setPersistedFindings((prev) =>
      prev
        ? prev.map((item) =>
            item.finding_id === updated.finding_id ? updated : item
          )
        : prev
    );
  };

  if (loading && !statusData) {
    return <LoadingSkeleton lines={5} />;
  }

  const isTerminal =
    statusData !== null && TERMINAL_JOB_STATUSES.has(statusData.job_status);

  const displayedFindings: Array<Finding | PersistedFinding> =
    persistedFindings !== null
      ? persistedFindings
      : (resultsData?.findings ?? []);

  return (
    <div className="stack">
      <div className="row-between">
        <div className="stack" style={{ gap: "0.2rem" }}>
          <h1 style={{ margin: 0, fontSize: "1.35rem" }}>Verification Run</h1>
          <span className="help-text mono">{runId}</span>
        </div>
        <div className="row">
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              setAiPollAttempts(0);
              void fetchRunDetails();
            }}
          >
            Refresh
          </button>
          {statusData && !isTerminal ? (
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={() => void handleCancel()}
              disabled={cancelling}
            >
              {cancelling ? "Cancelling..." : "Cancel Run"}
            </button>
          ) : null}
          <Link to="/" className="btn btn-sm">
            Dashboard
          </Link>
        </div>
      </div>

      <ErrorBanner error={error} onRetry={() => void fetchRunDetails()} />
      <ErrorBanner error={cancelError} />

      {statusData ? (
        <div className="card stack">
          <div className="row-between">
            <div className="row">
              <JobStatusBadge status={statusData.job_status} />
              <TestOutcomeBadge outcome={statusData.test_outcome} />
              {!isTerminal ? (
                <span className="help-text">Polling live status...</span>
              ) : null}
            </div>
            <span className="help-text mono">
              Commit: {statusData.commit_sha}
            </span>
          </div>

          <div className="grid-cards">
            <div>
              <div className="help-text">Repository</div>
              <div className="mono">{statusData.repo_url}</div>
            </div>
            <div>
              <div className="help-text">Branch</div>
              <div className="mono">{statusData.branch ?? "—"}</div>
            </div>
            <div>
              <div className="help-text">Runner</div>
              <div className="mono">{statusData.runner_id ?? "unassigned"}</div>
            </div>
            <div>
              <div className="help-text">Updated</div>
              <div>{new Date(statusData.updated_at).toLocaleString()}</div>
            </div>
          </div>

          {statusData.error_message ? (
            <div className="alert alert-warning">
              <strong>{statusData.error_code ?? "RUN_ERROR"}</strong>:{" "}
              {statusData.error_message}
            </div>
          ) : null}
        </div>
      ) : null}

      {resultsData?.summary ? (
        <div className="card">
          <strong>Summary:</strong> {resultsData.summary}
        </div>
      ) : null}

      {resultsData?.metrics ? (
        <div className="grid-cards">
          <div className="card">
            <div className="help-text">Duration</div>
            <strong>{resultsData.metrics.duration_ms} ms</strong>
          </div>
          <div className="card">
            <div className="help-text">Checks Passed</div>
            <strong>
              {resultsData.metrics.checks_passed} / {resultsData.metrics.checks_total}
            </strong>
          </div>
          <div className="card">
            <div className="help-text">Checks Failed</div>
            <strong>{resultsData.metrics.checks_failed}</strong>
          </div>
          <div className="card">
            <div className="help-text">Findings</div>
            <strong>{resultsData.metrics.findings_count}</strong>
          </div>
        </div>
      ) : null}

      {resultsData ? (
        <>
          <AiAnalysisPanel
            analysis={aiAnalysis}
            isTerminal={isTerminal}
            isPollingAi={shouldPollPostTerminalAi}
            error={aiError}
            onRetry={() => {
              setAiError(null);
              setAiPollAttempts(0);
              void fetchEnrichment(runId);
            }}
          />
          <ChecksTable checks={resultsData.checks} />
          <ErrorBanner
            error={findingsError}
            onRetry={() => {
              setFindingsError(null);
              void fetchEnrichment(runId);
            }}
          />
          <FindingsPanel
            findings={displayedFindings}
            onUpdateStatus={handleUpdateFindingStatus}
          />
          <LogsViewer
            logsExcerpt={resultsData.logs_excerpt}
            logsTruncated={resultsData.logs_truncated}
          />
        </>
      ) : null}
    </div>
  );
}
