import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { isApiError } from "../api/errors";
import { getRunAiAnalysis, getRunImpact, getRunResults, listRuns } from "../api/runs";
import { ImpactGraph, type ImpactGraphNode } from "../components/impact/ImpactGraph";
import { EmptyState } from "../components/states/EmptyState";
import { ErrorState } from "../components/states/ErrorState";
import { LoadingState } from "../components/states/LoadingState";
import { JobStatusBadge } from "../components/status/JobStatusBadge";
import { TestOutcomeBadge } from "../components/status/TestOutcomeBadge";
import { useOptionalDemo } from "../demo/DemoContext";
import {
  DEMO_AI_BY_RUN,
  DEMO_IMPACT_BY_RUN,
  DEMO_RESULTS_MAP,
} from "../demo/demoData";
import type {
  FindingSeverity,
  RunAiAnalysisResponse,
  RunImpactResponse,
  RunListResponse,
  RunResultsResponse,
} from "../types/contracts";

type RunListItem = RunListResponse["items"][number];

export function ImpactViewPage() {
  const { runId: routeRunId } = useParams<{ runId?: string }>();
  const demo = useOptionalDemo();
  const isDemo = Boolean(demo?.isDemoMode);
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>(routeRunId ?? "");
  const [results, setResults] = useState<RunResultsResponse | null>(null);
  const [aiAnalysis, setAiAnalysis] = useState<RunAiAnalysisResponse | null>(null);
  const [impact, setImpact] = useState<RunImpactResponse | null>(null);
  const [impactError, setImpactError] = useState<string | null>(null);
  const [selectedFilePath, setSelectedFilePath] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const loadImpact = useCallback(async (targetRunId?: string) => {
    if (isDemo && demo) {
      setRuns(demo.demoRuns);
      const resolved = targetRunId || routeRunId || demo.demoRuns[0]?.run_id || "";
      setSelectedRunId(resolved);
      setResults(DEMO_RESULTS_MAP[resolved] ?? null);
      setAiAnalysis(DEMO_AI_BY_RUN[resolved] ?? null);
      setImpact(DEMO_IMPACT_BY_RUN[resolved] ?? null);
      setImpactError(null);
      setLoading(false);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    setImpactError(null);
    try {
      const listResp = await listRuns({ limit: 20 });
      setRuns(listResp.items);
      const resolvedRunId =
        targetRunId || routeRunId || listResp.items[0]?.run_id || "";
      setSelectedRunId(resolvedRunId);
      if (!resolvedRunId) {
        setResults(null);
        setAiAnalysis(null);
        setImpact(null);
        return;
      }
      const resPayload = await getRunResults(resolvedRunId);
      setResults(resPayload);
      try {
        const aiPayload = await getRunAiAnalysis(resolvedRunId);
        setAiAnalysis(aiPayload);
      } catch (aiErr: unknown) {
        if (isApiError(aiErr) && aiErr.statusCode === 404) {
          setAiAnalysis(null);
        } else {
          throw aiErr;
        }
      }
      try {
        const impactPayload = await getRunImpact(resolvedRunId);
        setImpact(impactPayload);
      } catch (impErr: unknown) {
        setImpact(null);
        if (isApiError(impErr) && impErr.statusCode !== 404) {
          setImpactError(impErr.message || "Impact & risk endpoint unavailable.");
        }
      }
    } catch (err: unknown) {
      if (isApiError(err) && err.kind === "aborted") {
        return;
      }
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [demo, isDemo, routeRunId]);

  useEffect(() => {
    void loadImpact(routeRunId);
  }, [loadImpact, routeRunId]);

  const affectedFiles = useMemo(() => {
    if (!results) {
      return [];
    }
    const grouped = new Map<
      string,
      { path: string; count: number; severities: Set<FindingSeverity>; maxSeverity: FindingSeverity }
    >();
    const rank: Record<FindingSeverity, number> = {
      critical: 5,
      high: 4,
      medium: 3,
      low: 2,
      info: 1,
    };
    for (const finding of results.findings) {
      const existing = grouped.get(finding.file_path);
      if (existing) {
        existing.count += 1;
        existing.severities.add(finding.severity);
        if (rank[finding.severity] > rank[existing.maxSeverity]) {
          existing.maxSeverity = finding.severity;
        }
      } else {
        grouped.set(finding.file_path, {
          path: finding.file_path,
          count: 1,
          severities: new Set([finding.severity]),
          maxSeverity: finding.severity,
        });
      }
    }
    return Array.from(grouped.values()).sort(
      (a, b) => rank[b.maxSeverity] - rank[a.maxSeverity] || b.count - a.count,
    );
  }, [results]);

  const graphNodes: ImpactGraphNode[] = useMemo(() => {
    const fileMap = new Map(affectedFiles.map((f) => [f.path, f]));
    const associatedTests = new Set(impact?.associated_tests ?? []);
    const orderedPaths = new Set<string>();

    for (const f of affectedFiles) orderedPaths.add(f.path);
    for (const p of impact?.affected_files ?? []) orderedPaths.add(p);
    for (const t of associatedTests) orderedPaths.add(t);
    for (const edge of impact?.edges ?? []) {
      orderedPaths.add(edge.source);
      orderedPaths.add(edge.target);
    }

    return Array.from(orderedPaths).map((path) => {
      const info = fileMap.get(path);
      const isTest = associatedTests.has(path) || /(^|\/)tests?\b|\.test\.|_test\./i.test(path);
      if (isTest && !info) {
        return { path, role: "test", roleLabel: "Test", findingCount: 0 };
      }
      if (info?.maxSeverity === "critical" || info?.maxSeverity === "high") {
        return { path, role: "high", roleLabel: "High", findingCount: info.count };
      }
      if (info?.maxSeverity === "medium") {
        return { path, role: "medium", roleLabel: "Medium", findingCount: info.count };
      }
      return {
        path,
        role: isTest ? "test" : "affected",
        roleLabel: isTest ? "Test" : "Affected",
        findingCount: info?.count ?? 0,
      };
    });
  }, [affectedFiles, impact]);

  const filteredFindings = useMemo(() => {
    if (!results) return [];
    if (!selectedFilePath) return results.findings;
    return results.findings.filter((f) => f.file_path === selectedFilePath);
  }, [results, selectedFilePath]);

  if (loading) {
    return <LoadingState title="Loading impact view..." />;
  }

  if (error) {
    return (
      <ErrorState
        title="Unable to load impact view"
        description={error instanceof Error ? error.message : "Failed to load verification impact."}
        onRetry={() => void loadImpact(selectedRunId)}
      />
    );
  }

  if (!results) {
    return (
      <EmptyState
        title="No verification runs available"
        description="Run a verification job first to inspect affected files, verified facts, and check outcomes."
        action={
          <Link to="/run/new" className="cs-button cs-button--primary">
            Start New Verification
          </Link>
        }
      />
    );
  }

  return (
    <section aria-labelledby="impact-view-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="impact-view-heading" className="cs-card-title">
            Impact view
          </h2>
          <p className="cs-help" style={{ margin: "4px 0 0" }}>
            Affected files from persisted findings, grounded AI facts, and check execution outcomes.
          </p>
        </div>
        <div className="cs-row">
          {runs.length > 0 ? (
            <label className="cs-row" style={{ gap: "8px" }}>
              <span className="cs-help">Run:</span>
              <select
                aria-label="Select verification run"
                className="input"
                value={selectedRunId}
                onChange={(e) => void loadImpact(e.target.value)}
              >
                {runs.map((run) => (
                  <option key={run.run_id} value={run.run_id}>
                    {run.commit_sha.slice(0, 7)} — {run.repo_url}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <Link to={`/patch-review/${results.run_id}`} className="cs-button">
            Open Patch Review
          </Link>
          <Link to={`/run/${results.run_id}`} className="cs-button cs-button--primary">
            Open Verification Details
          </Link>
        </div>
      </div>

      <div className="cs-card cs-row-between">
        <div className="cs-row">
          <JobStatusBadge status={results.job_status} />
          <TestOutcomeBadge outcome={results.test_outcome} />
          <span className="cs-mono cs-help">
            commit {results.commit_sha.slice(0, 7)}
          </span>
        </div>
        <span className="cs-mono cs-help">
          {results.metrics ? `${results.metrics.checks_passed}/${results.metrics.checks_total} checks passed · ${results.metrics.findings_count} findings` : "Metrics unavailable"}
        </span>
      </div>

      <div className="cs-card cs-stack">
        <div className="cs-row-between">
          <div>
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              Dependency &amp; Impact Graph
            </h3>
            <span className="cs-help">
              Select a node to highlight connected edges and filter file findings.
            </span>
          </div>
          <div className="cs-row">
            {isDemo && <span className="badge badge-warning cs-demo-badge">DEMO MODE — SAMPLE DATA</span>}
            {selectedFilePath && (
              <button
                type="button"
                className="cs-button"
                onClick={() => setSelectedFilePath(null)}
              >
                Clear Selection
              </button>
            )}
          </div>
        </div>
        <ImpactGraph
          nodes={graphNodes}
          edges={impact?.edges ?? []}
          selectedPath={selectedFilePath}
          onSelectPath={setSelectedFilePath}
          isDemoMode={isDemo}
        />
      </div>

      <div className="cs-impact-grid">
        <div className="cs-card cs-stack">
          <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
            1. Affected files ({affectedFiles.length})
          </h3>
          {affectedFiles.length === 0 ? (
            <p className="cs-help" style={{ margin: 0 }}>
              No file-level findings reported for this run.
            </p>
          ) : (
            <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
              {affectedFiles.map((file) => {
                const isSelected = selectedFilePath === file.path;
                const fillColor =
                  file.maxSeverity === "critical" || file.maxSeverity === "high"
                    ? "var(--accent-error)"
                    : file.maxSeverity === "medium"
                      ? "var(--accent-warning)"
                      : "var(--accent-primary)";
                const barWidth = Math.min(100, Math.max(25, file.count * 35));
                return (
                  <li key={file.path}>
                    <button
                      type="button"
                      className={`cs-file-btn${isSelected ? " cs-file-btn--selected" : ""}`}
                      aria-pressed={isSelected}
                      onClick={() => setSelectedFilePath(isSelected ? null : file.path)}
                    >
                      <div className="cs-row-between" style={{ width: "100%" }}>
                        <span className="cs-mono" style={{ fontWeight: 600, fontSize: "0.8125rem" }}>
                          {file.path}
                        </span>
                        <span className="badge badge-neutral">{file.maxSeverity}</span>
                      </div>
                      <div className="cs-severity-bar" aria-hidden="true">
                        <div style={{ width: `${barWidth}%`, backgroundColor: fillColor }} />
                      </div>
                      <div className="cs-help">
                        {file.count} {file.count === 1 ? "finding" : "findings"} ({Array.from(file.severities).join(", ")})
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {selectedFilePath && (
            <div className="cs-stack" style={{ gap: "6px", marginTop: "var(--space-2)" }}>
              <div className="cs-meta-label">
                Findings in {selectedFilePath} ({filteredFindings.length})
              </div>
              {filteredFindings.length === 0 ? (
                <p className="cs-help" style={{ margin: 0 }}>
                  No persisted findings in this file.
                </p>
              ) : (
                filteredFindings.map((f, i) => (
                  <div
                    key={`${f.rule_id}-${i}`}
                    className="cs-card"
                    style={{ padding: "8px 10px", backgroundColor: "var(--bg-subtle)" }}
                  >
                    <div className="cs-mono" style={{ fontSize: "0.75rem", fontWeight: 600 }}>
                      {f.rule_id} · {f.severity}
                    </div>
                    <div className="cs-help">{f.title}</div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              2. File dependency &amp; test edges
            </h3>
            <span className="badge badge-neutral">
              {isDemo
                ? "Illustrative sample edges"
                : impact
                  ? `${impact.analysis_status} (${impact.edges.length} edges)`
                  : "Edges unavailable"}
            </span>
          </div>
          {impactError ? (
            <p className="cs-help" role="status" style={{ margin: 0 }}>
              {impactError}
            </p>
          ) : null}
          {impact && impact.edges.length > 0 ? (
            <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
              {impact.edges.map((edge, idx) => (
                <li
                  key={`edge-${idx}-${edge.source}-${edge.target}`}
                  className="cs-card"
                  style={{ padding: "10px 12px", backgroundColor: "var(--bg-subtle)" }}
                >
                  <div className="cs-row-between" style={{ gap: "8px" }}>
                    <span className="cs-mono" style={{ fontWeight: 600, fontSize: "0.8125rem" }}>
                      {edge.source} → {edge.target}
                    </span>
                    <span className="badge badge-neutral">
                      {edge.relationship_type === "inferred_test_naming"
                        ? "Inferred naming"
                        : edge.relationship_type === "direct_test_import"
                          ? "Direct test import"
                          : "Direct import"}{" "}
                      · {edge.confidence}
                    </span>
                  </div>
                  <div className="cs-help" style={{ marginTop: "2px" }}>
                    {edge.evidence}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="cs-help" style={{ margin: 0 }}>
              {impact && impact.limitations.length > 0
                ? impact.limitations[0]
                : "No file-level import or test-association edges were derived for this run."}
            </p>
          )}
          {impact && impact.unsupported_files.length > 0 ? (
            <p className="cs-help" style={{ margin: 0 }}>
              Unsupported or unparsed files: <span className="cs-mono">{impact.unsupported_files.join(", ")}</span>
            </p>
          ) : null}
          {aiAnalysis && aiAnalysis.verified_facts.length > 0 ? (
            <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
              {aiAnalysis.verified_facts.map((fact, idx) => (
                <li
                  key={`${fact.source}-${idx}`}
                  className="cs-card"
                  style={{ padding: "10px 12px", backgroundColor: "var(--bg-subtle)" }}
                >
                  <div style={{ fontWeight: 600 }}>{fact.summary}</div>
                  <div className="cs-mono cs-help" style={{ marginTop: "2px" }}>
                    [{fact.source}] {fact.evidence}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="cs-help" style={{ margin: 0 }}>
              No AI verified facts persisted for this run.
            </p>
          )}
        </div>

        <div className="cs-card cs-stack">
          <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
            3. Verification results
          </h3>
          {results.checks.length === 0 ? (
            <p className="cs-help" style={{ margin: 0 }}>
              No individual check records were emitted for this run.
            </p>
          ) : (
            <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
              {results.checks.map((check) => (
                <li
                  key={check.name}
                  className="cs-card cs-row-between"
                  style={{ padding: "10px 12px", backgroundColor: "var(--bg-subtle)" }}
                >
                  <div>
                    <div className="cs-mono" style={{ fontWeight: 600 }}>
                      {check.name}
                    </div>
                    <div className="cs-mono cs-help">{check.duration_ms} ms</div>
                  </div>
                  <span className="badge badge-neutral">{check.outcome}</span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              4. Change-risk estimate
            </h3>
            {impact ? (
              <span className="badge badge-neutral">
                {impact.risk.score}/100 · {impact.risk.level} ({impact.risk.confidence} confidence)
              </span>
            ) : (
              <span className="badge badge-neutral">Unavailable</span>
            )}
          </div>
          {impact ? (
            <>
              <div className="cs-risk-meter" role="progressbar" aria-valuenow={impact.risk.score} aria-valuemin={0} aria-valuemax={100} aria-label="Change-risk score">
                <div
                  className="cs-risk-meter-fill"
                  style={{
                    width: `${Math.min(100, Math.max(0, impact.risk.score))}%`,
                    backgroundColor:
                      impact.risk.level === "critical" || impact.risk.level === "high"
                        ? "var(--accent-error)"
                        : impact.risk.level === "medium"
                          ? "var(--accent-warning)"
                          : "var(--accent-success)",
                  }}
                />
              </div>
              <p className="cs-help" style={{ margin: 0 }}>
                {impact.risk.explanation} (Heuristic estimate — not a confirmed defect or full call graph.)
              </p>
              <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
                {impact.risk.factors.map((factor) => (
                  <li
                    key={factor.key}
                    className="cs-card"
                    style={{ padding: "10px 12px", backgroundColor: "var(--bg-subtle)" }}
                  >
                    <div className="cs-row-between">
                      <span style={{ fontWeight: 600 }}>{factor.label}</span>
                      <span className="cs-mono cs-help">
                        {factor.points}/{factor.max_points} ({factor.status})
                      </span>
                    </div>
                    <div className="cs-help" style={{ marginTop: "2px" }}>
                      {factor.evidence}
                    </div>
                  </li>
                ))}
              </ul>
              {impact.risk.missing_evidence.length > 0 ? (
                <div className="cs-help">
                  <strong>Missing evidence:</strong> {impact.risk.missing_evidence.join(" ")}
                </div>
              ) : null}
            </>
          ) : (
            <p className="cs-help" style={{ margin: 0 }}>
              Risk assessment unavailable for this run.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
