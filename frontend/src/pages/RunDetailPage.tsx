import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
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

  const fetchRunDetails = useCallback(async () => {
    if (!runId) return;
    try {
      const [nextStatus, nextResults] = await Promise.all([
        getRunStatus(runId),
        getRunResults(runId),
      ]);
      setStatusData(nextStatus);
      setResultsData(nextResults);
      setError(null);
      addRunId(nextStatus.run_id);

      const [findingsSettlement, aiSettlement] = await Promise.allSettled([
        getRunFindings(runId),
        getRunAiAnalysis(runId),
      ]);
      if (
        findingsSettlement.status === "fulfilled" &&
        Array.isArray(findingsSettlement.value?.items)
      ) {
        setPersistedFindings(findingsSettlement.value.items);
      } else {
        setPersistedFindings(null);
      }
      if (
        aiSettlement.status === "fulfilled" &&
        aiSettlement.value &&
        typeof aiSettlement.value.analysis_status === "string"
      ) {
        setAiAnalysis(aiSettlement.value);
      } else {
        setAiAnalysis(null);
      }
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [runId, addRunId]);

  useEffect(() => {
    setLoading(true);
    setStatusData(null);
    setResultsData(null);
    setPersistedFindings(null);
    setAiAnalysis(null);
    setError(null);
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
            onClick={() => void fetchRunDetails()}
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
          <AiAnalysisPanel analysis={aiAnalysis} isTerminal={isTerminal} />
          <ChecksTable checks={resultsData.checks} />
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
