import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { listRuns } from "../api/runs";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { RecentRunsTable } from "../components/runs/RecentRunsTable";
import { useRecentRuns } from "../hooks/useRecentRuns";
import type { JobStatus, RunStatusResponse, TestOutcome } from "../types/contracts";

const UUID_RE =
  /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;

const PAGE_LIMIT = 10;

const JOB_STATUS_FILTERS: Array<JobStatus | ""> = [
  "",
  "queued",
  "claimed",
  "running",
  "completed",
  "failed",
  "cancelled",
  "timed_out",
];

const OUTCOME_FILTERS: Array<TestOutcome | ""> = [
  "",
  "passed",
  "failed",
  "error",
  "not_run",
  "unverified",
];

export function DashboardPage() {
  const navigate = useNavigate();
  const { addRunId } = useRecentRuns();
  const [runs, setRuns] = useState<RunStatusResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [jobStatusFilter, setJobStatusFilter] = useState<JobStatus | "">("");
  const [outcomeFilter, setOutcomeFilter] = useState<TestOutcome | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [lookupId, setLookupId] = useState("");
  const [lookupError, setLookupError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listRuns({
        limit: PAGE_LIMIT,
        offset,
        jobStatus: jobStatusFilter,
        testOutcome: outcomeFilter,
      });
      const items = Array.isArray(response?.items) ? response.items : [];
      setRuns(items);
      setTotal(typeof response?.total === "number" ? response.total : items.length);
      setHasMore(Boolean(response?.has_more));
    } catch (err) {
      setRuns([]);
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [offset, jobStatusFilter, outcomeFilter]);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  const handleLookup = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = lookupId.trim();
    if (!UUID_RE.test(trimmed)) {
      setLookupError("Enter a valid canonical UUID run ID.");
      return;
    }
    setLookupError(null);
    addRunId(trimmed);
    navigate(`/run/${trimmed}`);
  };

  const completedCount = runs.filter((r) => r.job_status === "completed").length;
  const passedCount = runs.filter((r) => r.test_outcome === "passed").length;
  const activeCount = runs.filter(
    (r) =>
      r.job_status === "queued" ||
      r.job_status === "claimed" ||
      r.job_status === "running"
  ).length;

  return (
    <div className="stack">
      <div className="card row-between">
        <div className="stack" style={{ gap: "0.25rem" }}>
          <h1 style={{ margin: 0, fontSize: "1.4rem" }}>Verification Dashboard</h1>
          <span className="help-text">
            Submit pinned commits, monitor isolated runner execution, and triage findings.
          </span>
        </div>
        <Link to="/run/new" className="btn btn-primary">
          New Verification Run
        </Link>
      </div>

      <div className="grid-cards">
        <div className="card">
          <div className="help-text">Matching Runs</div>
          <strong style={{ fontSize: "1.5rem" }}>{total}</strong>
        </div>
        <div className="card">
          <div className="help-text">Active / Queued (Page)</div>
          <strong style={{ fontSize: "1.5rem" }}>{activeCount}</strong>
        </div>
        <div className="card">
          <div className="help-text">Completed Jobs (Page)</div>
          <strong style={{ fontSize: "1.5rem" }}>{completedCount}</strong>
        </div>
        <div className="card">
          <div className="help-text">Passed Suites (Page)</div>
          <strong style={{ fontSize: "1.5rem" }}>{passedCount}</strong>
        </div>
      </div>

      <form className="card row-between" onSubmit={handleLookup} noValidate>
        <div className="field" style={{ flex: 1, minWidth: "240px" }}>
          <label htmlFor="lookup-run-id">Open Existing Run by ID</label>
          <input
            id="lookup-run-id"
            className="input mono"
            type="text"
            placeholder="550e8400-e29b-41d4-a716-446655440000"
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
          />
          {lookupError ? (
            <span className="field-error" role="alert">
              {lookupError}
            </span>
          ) : null}
        </div>
        <button type="submit" className="btn">
          Open Run
        </button>
      </form>

      <div className="row-between">
        <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Recent Runs</h2>
        <div className="row" style={{ flexWrap: "wrap" }}>
          <select
            className="select"
            aria-label="Filter runs by job status"
            value={jobStatusFilter}
            onChange={(e) => {
              setOffset(0);
              setJobStatusFilter(e.target.value as JobStatus | "");
            }}
            style={{ width: "auto" }}
          >
            {JOB_STATUS_FILTERS.map((opt) => (
              <option key={opt || "all"} value={opt}>
                Job: {opt || "all"}
              </option>
            ))}
          </select>
          <select
            className="select"
            aria-label="Filter runs by test outcome"
            value={outcomeFilter}
            onChange={(e) => {
              setOffset(0);
              setOutcomeFilter(e.target.value as TestOutcome | "");
            }}
            style={{ width: "auto" }}
          >
            {OUTCOME_FILTERS.map((opt) => (
              <option key={opt || "all"} value={opt}>
                Outcome: {opt || "all"}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => void loadRuns()}
            disabled={loading}
          >
            Refresh
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onRetry={() => void loadRuns()} />

      {loading ? (
        <LoadingSkeleton lines={4} />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No recent verification runs"
          description="Submit a repository and pinned 40-character commit SHA to start an isolated verification run."
          action={
            <Link to="/run/new" className="btn btn-primary">
              Create Verification Run
            </Link>
          }
        />
      ) : (
        <div className="stack">
          <RecentRunsTable runs={runs} />
          <div className="row-between">
            <span className="help-text">
              Showing {offset + 1}–{offset + runs.length} of {total} runs
            </span>
            <div className="row">
              <button
                type="button"
                className="btn btn-sm"
                disabled={offset === 0 || loading}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_LIMIT))}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={!hasMore || loading}
                onClick={() => setOffset((prev) => prev + PAGE_LIMIT)}
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
