import { useCallback, useEffect, useMemo, useState } from "react";
import { Loader2, ShieldCheck } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { isApiError } from "../api/errors";
import { listGitHubRepositories } from "../api/github";
import { updateFindingStatus } from "../api/runs";
import {
  createSecurityScan,
  getSecurityScanDetail,
  listSecurityScans,
} from "../api/security";
import { useOptionalToast } from "../components/common/ToastProvider";
import { EmptyState } from "../components/states/EmptyState";
import { ErrorState } from "../components/states/ErrorState";
import { LoadingState } from "../components/states/LoadingState";
import { JobStatusBadge } from "../components/status/JobStatusBadge";
import { TestOutcomeBadge } from "../components/status/TestOutcomeBadge";
import { useOptionalDemo } from "../demo/DemoContext";
import { formatDurationMs } from "../utils/formatters";
import {
  DEMO_REPOSITORIES,
  DEMO_SECURITY_SCAN_DETAILS,
  DEMO_SECURITY_SCANS,
} from "../demo/demoData";
import type {
  FindingSeverity,
  FindingStatus,
  GitHubRepositorySummary,
  PersistedFinding,
  SecurityCheckName,
  SecurityScanDetailResponse,
  SecurityScanSummary,
} from "../types/contracts";

const AVAILABLE_SECURITY_SCANNERS: Array<{
  id: SecurityCheckName;
  label: string;
  description: string;
}> = [
  {
    id: "ruff_security",
    label: "Python SAST (ruff_security)",
    description: "Offline flake8-bandit (S*) security ruleset inside Docker sandbox.",
  },
  {
    id: "secret_scan",
    label: "Secret detection (secret_scan)",
    description: "Offline credential & private-key pattern scan with redaction.",
  },
  {
    id: "npm_audit",
    label: "Node SCA (npm_audit)",
    description: "npm dependency audit (requires registry access; fails closed if offline).",
  },
];

export function SecurityPage() {
  const { runId: routeRunId } = useParams<{ runId?: string }>();
  const navigate = useNavigate();
  const demo = useOptionalDemo();
  const toast = useOptionalToast();
  const isDemo = Boolean(demo?.isDemoMode);

  const [scans, setScans] = useState<SecurityScanSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>(routeRunId ?? "");
  const [detail, setDetail] = useState<SecurityScanDetailResponse | null>(null);
  const [repos, setRepos] = useState<GitHubRepositorySummary[]>([]);
  const [selectedRepoFullName, setSelectedRepoFullName] = useState("");
  const [branchInput, setBranchInput] = useState("");
  const [selectedScanners, setSelectedScanners] = useState<SecurityCheckName[]>([
    "ruff_security",
    "secret_scan",
  ]);
  const [severityFilter, setSeverityFilter] = useState<FindingSeverity | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [launching, setLaunching] = useState(false);
  const [launchError, setLaunchError] = useState<string | null>(null);
  const [updatingFindingId, setUpdatingFindingId] = useState<string | null>(null);
  const [triageError, setTriageError] = useState<string | null>(null);

  const loadSecurityData = useCallback(
    async (targetRunId?: string) => {
      if (isDemo && demo) {
        setScans(DEMO_SECURITY_SCANS);
        const resolved = targetRunId || routeRunId || DEMO_SECURITY_SCANS[0]?.run_id || "";
        setSelectedRunId(resolved);
        const baseDetail = DEMO_SECURITY_SCAN_DETAILS[resolved] ?? null;
        if (baseDetail) {
          setDetail({
            ...baseDetail,
            findings: demo.demoFindings.filter((f) => f.run_id === resolved),
          });
        } else {
          setDetail(null);
        }
        setRepos(DEMO_REPOSITORIES);
        setSelectedRepoFullName(DEMO_REPOSITORIES[0]?.full_name ?? "");
        setLoading(false);
        setError(null);
        return;
      }

      setLoading(true);
      setError(null);
      try {
        const [scansResp, reposResp] = await Promise.all([
          listSecurityScans(20),
          listGitHubRepositories({ page: 1, perPage: 30 }).catch(() => null),
        ]);
        setScans(scansResp.items);
        if (reposResp && reposResp.items.length > 0) {
          setRepos(reposResp.items);
          setSelectedRepoFullName((prev) => prev || reposResp.items[0].full_name);
        }
        const resolvedRunId =
          targetRunId || routeRunId || scansResp.items[0]?.run_id || "";
        setSelectedRunId(resolvedRunId);
        if (resolvedRunId) {
          const detailResp = await getSecurityScanDetail(resolvedRunId);
          setDetail(detailResp);
        } else {
          setDetail(null);
        }
      } catch (err: unknown) {
        if (isApiError(err) && err.kind === "aborted") {
          return;
        }
        setError(err);
      } finally {
        setLoading(false);
      }
    },
    [demo, isDemo, routeRunId]
  );

  useEffect(() => {
    void loadSecurityData(routeRunId);
  }, [loadSecurityData, routeRunId]);

  const toggleScanner = (scanner: SecurityCheckName) => {
    setSelectedScanners((prev) =>
      prev.includes(scanner)
        ? prev.length > 1
          ? prev.filter((item) => item !== scanner)
          : prev
        : [...prev, scanner]
    );
  };

  const handleLaunchScan = async () => {
    if (isDemo) {
      setLaunchError("Demo Mode uses sample data only; live security scans are disabled.");
      return;
    }
    const repo = repos.find((r) => r.full_name === selectedRepoFullName);
    if (!repo) {
      setLaunchError("Connect GitHub and select an authorized repository first.");
      return;
    }
    setLaunching(true);
    setLaunchError(null);
    try {
      const created = await createSecurityScan({
        owner: repo.owner,
        repo: repo.name,
        branch: branchInput.trim() || repo.default_branch,
        checks_requested: selectedScanners,
      });
      toast?.notify({
        tone: "info",
        title: "Security scan queued",
        message: `Running ${selectedScanners.join(", ")} on ${repo.full_name}.`,
      });
      navigate(`/security/${created.run_id}`);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to queue security scan.";
      setLaunchError(msg);
      toast?.notify({ tone: "error", title: "Security scan failed", message: msg });
    } finally {
      setLaunching(false);
    }
  };

  const handleSelectScan = async (runId: string) => {
    setSelectedRunId(runId);
    if (isDemo && demo) {
      const base = DEMO_SECURITY_SCAN_DETAILS[runId] ?? null;
      setDetail(
        base
          ? { ...base, findings: demo.demoFindings.filter((f) => f.run_id === runId) }
          : null
      );
      return;
    }
    try {
      const nextDetail = await getSecurityScanDetail(runId);
      setDetail(nextDetail);
    } catch (err: unknown) {
      setError(err);
    }
  };

  const handleFindingDecision = async (
    finding: PersistedFinding,
    status: FindingStatus
  ) => {
    setTriageError(null);
    if (isDemo && demo) {
      demo.updateDemoFinding(finding.finding_id, status, finding.resolution_note);
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              findings: prev.findings.map((f) =>
                f.finding_id === finding.finding_id ? { ...f, status } : f
              ),
            }
          : prev
      );
      toast?.notify({
        tone: "info",
        title: "Sample finding updated",
        message: `Demo security finding marked "${status}" locally (no backend mutation).`,
      });
      return;
    }
    setUpdatingFindingId(finding.finding_id);
    try {
      const updated = await updateFindingStatus(finding.finding_id, { status });
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              findings: prev.findings.map((f) =>
                f.finding_id === updated.finding_id ? updated : f
              ),
            }
          : prev
      );
      toast?.notify({
        tone: "success",
        title: "Finding updated",
        message: `Security finding saved as "${updated.status}".`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to update finding status.";
      setTriageError(msg);
      toast?.notify({ tone: "error", title: "Update failed", message: msg });
    } finally {
      setUpdatingFindingId(null);
    }
  };

  const filteredFindings = useMemo(() => {
    const list = detail?.findings ?? [];
    if (severityFilter === "all") {
      return list;
    }
    return list.filter((item) => item.severity === severityFilter);
  }, [detail, severityFilter]);

  if (loading) {
    return <LoadingState title="Loading repository security scans..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Unable to load repository security data"
        description={
          error instanceof Error
            ? error.message
            : "Failed to load repository security scans."
        }
        code={isApiError(error) ? error.code : undefined}
        requestId={isApiError(error) ? error.requestId : undefined}
        onRetry={() => void loadSecurityData(selectedRunId)}
      />
    );
  }

  return (
    <section aria-labelledby="security-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="security-heading" className="cs-card-title">
            Repository security
          </h2>
          <p className="cs-help" style={{ margin: "4px 0 0" }}>
            {isDemo
              ? "Demo Mode — illustrative security scan sample data (no real scans or mutations)."
              : "Authorized repository SAST, secret detection, and SCA executed inside the fail-closed Docker sandbox."}
          </p>
        </div>
        {detail ? (
          <Link to={`/run/${detail.run_id}`} className="cs-button">
            Open Verification Details
          </Link>
        ) : null}
      </div>

      <div className="cs-card cs-stack">
        <div className="cs-row-between">
          <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
            Start security scan
          </h3>
          {isDemo ? <span className="badge badge-warning">Disabled in Demo Mode</span> : null}
        </div>
        {launchError ? (
          <div role="alert" className="cs-help" style={{ color: "var(--accent-error)" }}>
            {launchError}
          </div>
        ) : null}
        <div className="cs-row" style={{ flexWrap: "wrap", gap: "var(--space-4)" }}>
          <label className="cs-stack" style={{ gap: "4px", minWidth: "240px" }}>
            <span className="cs-help">Authorized repository</span>
            <select
              aria-label="Security scan repository"
              className="input"
              value={selectedRepoFullName}
              onChange={(e) => setSelectedRepoFullName(e.target.value)}
              disabled={isDemo || repos.length === 0}
            >
              {repos.length === 0 ? (
                <option value="">Connect GitHub in Repositories first</option>
              ) : (
                repos.map((repo) => (
                  <option key={repo.id} value={repo.full_name}>
                    {repo.full_name}
                  </option>
                ))
              )}
            </select>
          </label>
          <label className="cs-stack" style={{ gap: "4px", minWidth: "180px" }}>
            <span className="cs-help">Branch (optional)</span>
            <input
              aria-label="Security scan branch"
              className="input"
              type="text"
              placeholder="default branch"
              value={branchInput}
              onChange={(e) => setBranchInput(e.target.value)}
              disabled={isDemo}
            />
          </label>
        </div>
        <div className="cs-row" style={{ flexWrap: "wrap", gap: "12px" }}>
          {AVAILABLE_SECURITY_SCANNERS.map((scanner) => (
            <label key={scanner.id} className="cs-row" style={{ gap: "6px" }}>
              <input
                type="checkbox"
                checked={selectedScanners.includes(scanner.id)}
                onChange={() => toggleScanner(scanner.id)}
                disabled={isDemo}
              />
              <span>{scanner.label}</span>
            </label>
          ))}
        </div>
        <div>
          <button
            type="button"
            className="cs-button cs-button--primary"
            disabled={isDemo || launching || repos.length === 0}
            onClick={() => void handleLaunchScan()}
          >
            {launching ? "Queueing scan..." : "Run Security Scan"}
          </button>
        </div>
      </div>

      {scans.length === 0 || !detail ? (
        <EmptyState
          title="No security scans recorded yet"
          description="Select an authorized GitHub repository above to queue a sandboxed security scan."
          action={
            <Link to="/repositories" className="cs-button">
              Manage GitHub Repositories
            </Link>
          }
        />
      ) : (
        <>
          <div className="cs-card cs-row-between">
            <label className="cs-row" style={{ gap: "8px" }}>
              <span className="cs-help">Scan history:</span>
              <select
                aria-label="Select security scan"
                className="input"
                value={selectedRunId}
                onChange={(e) => void handleSelectScan(e.target.value)}
              >
                {scans.map((s) => (
                  <option key={s.run_id} value={s.run_id}>
                    {s.commit_sha.slice(0, 7)} — {s.repo_url} ({s.severity_counts.total_open} open)
                  </option>
                ))}
              </select>
            </label>
            <div className="cs-row">
              <JobStatusBadge status={detail.job_status} />
              <TestOutcomeBadge outcome={detail.test_outcome} />
              <span className="cs-mono cs-help">commit {detail.commit_sha.slice(0, 7)}</span>
            </div>
          </div>

          {(detail.job_status === "queued" ||
            detail.job_status === "claimed" ||
            detail.job_status === "running") && (
            <div className="cs-state-panel cs-state-panel--neutral" role="status" aria-live="polite">
              <Loader2 size={18} aria-hidden="true" className="cs-state-icon cs-spinner" />
              <div className="cs-state-content">
                <p className="cs-state-title">Sandbox security scan in progress</p>
                <p className="cs-state-description">
                  Job status is {detail.job_status}. Scanner results will appear once the isolated runner finishes.
                </p>
              </div>
            </div>
          )}

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(280px, 100%), 1fr))",
              gap: "var(--space-5)",
            }}
          >
            <div className="cs-card cs-stack">
              <div className="cs-row-between">
                <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                  <ShieldCheck size={16} aria-hidden="true" />
                  <span>Security posture</span>
                </h3>
                <div className="cs-row">
                  {isDemo && <span className="badge badge-warning cs-demo-badge">DEMO MODE — SAMPLE DATA</span>}
                  <span
                    className={`badge ${
                      detail.posture.status === "scored" && detail.posture.score !== null
                        ? detail.posture.score >= 80
                          ? "badge-success"
                          : detail.posture.score >= 50
                            ? "badge-warning"
                            : "badge-error"
                        : "badge-neutral"
                    }`}
                  >
                    {detail.posture.status === "scored" && detail.posture.score !== null
                      ? `${detail.posture.score}/100 · ${detail.posture.level}`
                      : "Unverified"}
                  </span>
                </div>
              </div>
              {detail.posture.status === "scored" && detail.posture.score !== null && (
                <div
                  role="progressbar"
                  aria-valuenow={detail.posture.score}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label="Security posture score"
                  style={{
                    height: "10px",
                    borderRadius: "var(--radius-full)",
                    backgroundColor: "var(--bg-subtle)",
                    overflow: "hidden",
                  }}
                >
                  <div
                    style={{
                      height: "100%",
                      width: `${Math.min(100, Math.max(0, detail.posture.score))}%`,
                      backgroundColor:
                        detail.posture.score >= 80
                          ? "var(--accent-success)"
                          : detail.posture.score >= 50
                            ? "var(--accent-warning)"
                            : "var(--accent-error)",
                    }}
                  />
                </div>
              )}
              <p className="cs-help" style={{ margin: 0 }}>
                {detail.posture.explanation}
              </p>
              <div className="cs-help">
                Coverage: {detail.posture.executed_scanners}/{detail.posture.requested_scanners} scanners executed
              </div>
              {detail.posture.limitations.length > 0 ? (
                <ul className="cs-help" style={{ margin: 0, paddingLeft: "18px" }}>
                  {detail.posture.limitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              ) : null}
            </div>

            <div className="cs-card cs-stack">
              <div className="cs-row-between">
                <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                  Scanner coverage
                </h3>
                {isDemo && <span className="badge badge-warning cs-demo-badge">SAMPLE DATA</span>}
              </div>
              <div className="cs-table-wrap">
                <table className="cs-table">
                  <thead>
                    <tr>
                      <th>Scanner</th>
                      <th>Status</th>
                      <th>Duration</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {AVAILABLE_SECURITY_SCANNERS.map((def) => {
                      const reported = detail.scanners.find((s) => s.name === def.id);
                      const status = reported?.status ?? "not_run";
                      const badgeClass =
                        status === "passed"
                          ? "badge-success"
                          : status === "failed" || status === "error"
                            ? "badge-error"
                            : status === "unavailable"
                              ? "badge-warning"
                              : "badge-neutral";
                      return (
                        <tr key={def.id}>
                          <td>
                            <div className="cs-mono" style={{ fontWeight: 600 }}>
                              {def.id}
                            </div>
                            <div className="cs-help">{def.label}</div>
                          </td>
                          <td>
                            <span className={`badge ${badgeClass}`}>{status}</span>
                          </td>
                          <td className="cs-mono cs-help">
                            {formatDurationMs(reported?.duration_ms)}
                          </td>
                          <td className="cs-help">
                            {reported?.message ?? "Not requested in this scan"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {(detail.error_message || detail.scanners.some((s) => s.message)) && (
            <div className="cs-card cs-stack">
              <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                Scan execution log summary
              </h3>
              <pre className="cs-log-pre" tabIndex={0}>
                <code>
                  {[
                    `# Scan ${detail.run_id} (${detail.job_status} / ${detail.test_outcome})`,
                    ...detail.scanners.map(
                      (s) =>
                        `[${s.name}] status=${s.status} duration=${formatDurationMs(s.duration_ms)}${
                          s.message ? ` — ${s.message}` : ""
                        }`,
                    ),
                    ...(detail.error_message ? [`[error] ${detail.error_message}`] : []),
                  ].join("\n")}
                </code>
              </pre>
            </div>
          )}

          <div className="cs-card cs-stack">
            <div className="cs-row-between">
              <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                Security findings ({filteredFindings.length})
              </h3>
              <label className="cs-row" style={{ gap: "8px" }}>
                <span className="cs-help">Severity:</span>
                <select
                  aria-label="Filter findings by severity"
                  className="input"
                  value={severityFilter}
                  onChange={(e) =>
                    setSeverityFilter(e.target.value as FindingSeverity | "all")
                  }
                >
                  <option value="all">All</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                  <option value="info">Info</option>
                </select>
              </label>
            </div>
            {triageError ? (
              <div role="alert" className="cs-help" style={{ color: "var(--accent-error)" }}>
                {triageError}
              </div>
            ) : null}
            {filteredFindings.length === 0 ? (
              <p className="cs-help" style={{ margin: 0 }}>
                No findings match the current severity filter.
              </p>
            ) : (
              <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "10px" }}>
                {filteredFindings.map((finding) => (
                  <li
                    key={finding.finding_id}
                    className="cs-card cs-stack"
                    style={{ backgroundColor: "var(--bg-subtle)" }}
                  >
                    <div className="cs-row-between">
                      <span className="cs-mono" style={{ fontWeight: 600 }}>
                        {finding.rule_id} · {finding.severity} · {finding.status}
                      </span>
                      <span className="cs-mono cs-help">
                        {finding.file_path}
                        {finding.line ? `:${finding.line}` : ""}
                      </span>
                    </div>
                    <div style={{ fontWeight: 600 }}>{finding.title}</div>
                    <p className="cs-help" style={{ margin: 0 }}>
                      {finding.message}
                    </p>
                    {finding.suggestion ? (
                      <p className="cs-help" style={{ margin: 0 }}>
                        <strong>Remediation:</strong> {finding.suggestion}
                      </p>
                    ) : null}
                    <div className="cs-row" style={{ flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="cs-button"
                        disabled={updatingFindingId === finding.finding_id}
                        onClick={() => void handleFindingDecision(finding, "accepted")}
                      >
                        Accept
                      </button>
                      <button
                        type="button"
                        className="cs-button"
                        disabled={updatingFindingId === finding.finding_id}
                        onClick={() => void handleFindingDecision(finding, "fixed")}
                      >
                        Mark Fixed
                      </button>
                      <button
                        type="button"
                        className="cs-button"
                        disabled={updatingFindingId === finding.finding_id}
                        onClick={() => void handleFindingDecision(finding, "dismissed")}
                      >
                        Dismiss
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </section>
  );
}
