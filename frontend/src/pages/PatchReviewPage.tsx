import { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { isApiError } from "../api/errors";
import {
  createRunPatch,
  decideCandidatePatch,
  getPatchComparison,
  listRunPatches,
  verifyCandidatePatch,
} from "../api/patches";
import { getRunFindings, listRuns, updateFindingStatus } from "../api/runs";
import { useOptionalToast } from "../components/common/ToastProvider";
import { UnifiedDiffViewer } from "../components/patches/UnifiedDiffViewer";
import { EmptyState } from "../components/states/EmptyState";
import { ErrorState } from "../components/states/ErrorState";
import { LoadingState } from "../components/states/LoadingState";
import { JobStatusBadge } from "../components/status/JobStatusBadge";
import { TestOutcomeBadge } from "../components/status/TestOutcomeBadge";
import { useOptionalDemo } from "../demo/DemoContext";
import { DEMO_PATCH_PREVIEWS } from "../demo/demoData";
import type {
  CandidatePatchResponse,
  FindingStatus,
  PatchComparisonResponse,
  PersistedFinding,
  RunListResponse,
} from "../types/contracts";

type RunListItem = RunListResponse["items"][number];

export function PatchReviewPage() {
  const { runId: routeRunId } = useParams<{ runId?: string }>();
  const demo = useOptionalDemo();
  const toast = useOptionalToast();
  const isDemo = Boolean(demo?.isDemoMode);
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>(routeRunId ?? "");
  const [findings, setFindings] = useState<PersistedFinding[]>([]);
  const [selectedFindingId, setSelectedFindingId] = useState<string>("");
  const [resolutionNote, setResolutionNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [savingStatus, setSavingStatus] = useState<FindingStatus | null>(null);
  const [saveError, setSaveError] = useState<unknown>(null);

  const [patches, setPatches] = useState<CandidatePatchResponse[]>([]);
  const [selectedPatchId, setSelectedPatchId] = useState<string>("");
  const [comparison, setComparison] = useState<PatchComparisonResponse | null>(null);
  const [patchTitle, setPatchTitle] = useState("");
  const [patchDiff, setPatchDiff] = useState("");
  const [patchDecisionNote, setPatchDecisionNote] = useState("");
  const [patchBusy, setPatchBusy] = useState(false);
  const [patchError, setPatchError] = useState<string | null>(null);
  const [whyOpen, setWhyOpen] = useState(true);

  const loadData = useCallback(async (targetRunId?: string) => {
    if (isDemo && demo) {
      setRuns(demo.demoRuns);
      const resolved = targetRunId || routeRunId || demo.demoRuns[0]?.run_id || "";
      setSelectedRunId(resolved);
      const matching = demo.demoFindings.filter((f) => f.run_id === resolved);
      setFindings(matching);
      setSelectedFindingId(matching[0]?.finding_id ?? "");
      setResolutionNote(matching[0]?.resolution_note ?? "");
      setLoading(false);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const listResp = await listRuns({ limit: 20 });
      setRuns(listResp.items);
      const resolvedRunId =
        targetRunId || routeRunId || listResp.items[0]?.run_id || "";
      setSelectedRunId(resolvedRunId);
      if (!resolvedRunId) {
        setFindings([]);
        setSelectedFindingId("");
        return;
      }
      const [findingsResp, patchesResp] = await Promise.all([
        getRunFindings(resolvedRunId),
        listRunPatches(resolvedRunId).catch(() => ({ run_id: resolvedRunId, items: [], total: 0 })),
      ]);
      setFindings(findingsResp.items);
      const first = findingsResp.items[0];
      setSelectedFindingId(first?.finding_id ?? "");
      setResolutionNote(first?.resolution_note ?? "");

      setPatches(patchesResp.items);
      const firstPatch = patchesResp.items[0];
      setSelectedPatchId(firstPatch?.patch_id ?? "");
      if (firstPatch) {
        const comp = await getPatchComparison(firstPatch.patch_id).catch(() => null);
        setComparison(comp);
      } else {
        setComparison(null);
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
    void loadData(routeRunId);
  }, [loadData, routeRunId]);

  const handleSelectRun = async (runId: string) => {
    setSelectedRunId(runId);
    setSaveError(null);
    setPatchError(null);
    setPatchDecisionNote("");
    await loadData(runId);
  };

  const selectedFinding =
    findings.find((item) => item.finding_id === selectedFindingId) ??
    findings[0] ??
    null;

  const selectedRun = runs.find((r) => r.run_id === selectedRunId) ?? null;
  const selectedPatch =
    patches.find((p) => p.patch_id === selectedPatchId) ?? patches[0] ?? null;

  const refreshComparison = async (patchId: string) => {
    if (isDemo) return;
    try {
      const comp = await getPatchComparison(patchId);
      setComparison(comp);
      setPatches((prev) =>
        prev.map((p) => (p.patch_id === comp.patch.patch_id ? comp.patch : p))
      );
    } catch (err) {
      setPatchError(
        err instanceof Error ? err.message : "Failed to load patch comparison."
      );
    }
  };

  const handleProposePatch = async () => {
    if (isDemo || !selectedRunId || patchBusy) return;
    if (!patchTitle.trim() || !patchDiff.trim()) {
      setPatchError("Provide both a patch title and a unified diff.");
      return;
    }
    setPatchBusy(true);
    setPatchError(null);
    try {
      const created = await createRunPatch(selectedRunId, {
        title: patchTitle.trim(),
        unified_diff: patchDiff,
        finding_id: selectedFinding?.finding_id ?? null,
      });
      setPatches((prev) => [created, ...prev]);
      setSelectedPatchId(created.patch_id);
      setPatchTitle("");
      setPatchDiff("");
      toast?.notify({
        tone: "success",
        title: "Candidate patch proposed",
        message: `"${created.title}" queued for human approval.`,
      });
      await refreshComparison(created.patch_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to propose candidate patch.";
      setPatchError(msg);
      toast?.notify({ tone: "error", title: "Patch proposal failed", message: msg });
    } finally {
      setPatchBusy(false);
    }
  };

  const handlePatchDecision = async (decision: "approve" | "reject") => {
    if (isDemo || !selectedPatch || patchBusy) return;
    setPatchBusy(true);
    setPatchError(null);
    try {
      const updated = await decideCandidatePatch(selectedPatch.patch_id, {
        decision,
        diff_digest: selectedPatch.diff_digest,
        decision_note: patchDecisionNote.trim() || null,
      });
      setPatches((prev) =>
        prev.map((p) => (p.patch_id === updated.patch_id ? updated : p))
      );
      toast?.notify({
        tone: decision === "approve" ? "success" : "info",
        title: decision === "approve" ? "Patch approved" : "Patch rejected",
        message: `"${updated.title}" marked as ${updated.status}.`,
      });
      await refreshComparison(updated.patch_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to record patch decision.";
      setPatchError(msg);
      toast?.notify({ tone: "error", title: "Patch decision failed", message: msg });
    } finally {
      setPatchBusy(false);
    }
  };

  const handleVerifyPatch = async () => {
    if (isDemo || !selectedPatch || patchBusy) return;
    setPatchBusy(true);
    setPatchError(null);
    try {
      const updated = await verifyCandidatePatch(selectedPatch.patch_id);
      setPatches((prev) =>
        prev.map((p) => (p.patch_id === updated.patch_id ? updated : p))
      );
      toast?.notify({
        tone: "info",
        title: "Sandbox verification queued",
        message: `Running candidate verification for "${updated.title}".`,
      });
      await refreshComparison(updated.patch_id);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to launch candidate verification.";
      setPatchError(msg);
      toast?.notify({ tone: "error", title: "Verification launch failed", message: msg });
    } finally {
      setPatchBusy(false);
    }
  };

  const handleFindingDecision = async (nextStatus: FindingStatus) => {
    if (!selectedFinding || savingStatus !== null) {
      return;
    }
    if (isDemo && demo) {
      const updated = demo.updateDemoFinding(
        selectedFinding.finding_id,
        nextStatus,
        resolutionNote.trim() || null
      );
      if (updated) {
        setFindings((prev) =>
          prev.map((item) =>
            item.finding_id === updated.finding_id ? updated : item
          )
        );
        setResolutionNote(updated.resolution_note ?? "");
        toast?.notify({
          tone: "info",
          title: "Sample finding updated",
          message: `Demo state set to "${nextStatus}" locally (no backend mutation).`,
        });
      }
      return;
    }
    setSavingStatus(nextStatus);
    setSaveError(null);
    try {
      const updated = await updateFindingStatus(selectedFinding.finding_id, {
        status: nextStatus,
        resolution_note: resolutionNote.trim() || null,
      });
      setFindings((prev) =>
        prev.map((item) =>
          item.finding_id === updated.finding_id ? updated : item
        )
      );
      setResolutionNote(updated.resolution_note ?? "");
      toast?.notify({
        tone: "success",
        title: "Finding updated",
        message: `Status saved as "${updated.status}".`,
      });
    } catch (err) {
      setSaveError(err);
      toast?.notify({
        tone: "error",
        title: "Update failed",
        message: err instanceof Error ? err.message : "Failed to update finding status.",
      });
    } finally {
      setSavingStatus(null);
    }
  };

  if (loading) {
    return <LoadingState title="Loading patch review workspace..." />;
  }

  if (error) {
    const errMsg =
      error instanceof Error ? error.message : "Unable to load patch review data.";
    return (
      <ErrorState
        title="Unable to load patch review"
        description={errMsg}
        onRetry={() => void loadData(selectedRunId)}
      />
    );
  }

  return (
    <section aria-labelledby="patch-review-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="patch-review-heading" className="cs-card-title">
            Patch review
          </h2>
          <p className="cs-help" style={{ margin: "4px 0 0" }}>
            Inspect finding remediation proposals and persist review decisions against verified runs.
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
                onChange={(e) => void handleSelectRun(e.target.value)}
              >
                {runs.map((run) => (
                  <option key={run.run_id} value={run.run_id}>
                    {run.commit_sha.slice(0, 7)} — {run.repo_url}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {selectedRunId ? (
            <Link to={`/run/${selectedRunId}`} className="cs-button">
              Open Verification Details
            </Link>
          ) : null}
        </div>
      </div>

      {selectedRun ? (
        <div className="cs-card cs-row-between">
          <div className="cs-row">
            <JobStatusBadge status={selectedRun.job_status} />
            <TestOutcomeBadge outcome={selectedRun.test_outcome} />
            <span className="cs-mono cs-help">
              commit {selectedRun.commit_sha.slice(0, 7)}
            </span>
            <span className="cs-mono cs-help">
              {new Date(selectedRun.created_at).toISOString().replace("T", " ").slice(0, 19)} UTC
            </span>
          </div>
          <Link to={`/impact/${selectedRun.run_id}`} className="cs-button">
            Open Impact View
          </Link>
        </div>
      ) : null}

      {findings.length === 0 ? (
        <EmptyState
          title="No findings available for patch review"
          description="Select a verification run with persisted findings or submit a new run to review proposed remediations."
          action={
            <Link to="/run/new" className="cs-button cs-button--primary">
              Start New Verification
            </Link>
          }
        />
      ) : (
        <div className="cs-patch-grid">
          <div className="cs-card cs-stack">
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              Findings queue ({findings.length})
            </h3>
            <div className="cs-stack" style={{ gap: "8px" }}>
              {findings.map((finding) => {
                const active = selectedFinding?.finding_id === finding.finding_id;
                return (
                  <button
                    key={finding.finding_id}
                    type="button"
                    className="cs-button"
                    style={{
                      textAlign: "left",
                      justifyContent: "space-between",
                      display: "flex",
                      flexDirection: "column",
                      alignItems: "flex-start",
                      gap: "4px",
                      borderColor: active ? "var(--accent-primary)" : undefined,
                      backgroundColor: active ? "var(--accent-primary-soft)" : undefined,
                    }}
                    onClick={() => {
                      setSelectedFindingId(finding.finding_id);
                      setResolutionNote(finding.resolution_note ?? "");
                      setSaveError(null);
                    }}
                  >
                    <span className="cs-mono" style={{ fontSize: "0.75rem" }}>
                      {finding.rule_id} · {finding.severity} · {finding.status}
                    </span>
                    <span style={{ fontWeight: 600 }}>{finding.title}</span>
                    <span className="cs-mono cs-help" style={{ fontSize: "0.75rem" }}>
                      {finding.file_path}
                      {finding.line ? `:${finding.line}` : ""}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {selectedFinding ? (
            <div className="cs-stack">
              <div className="cs-card cs-stack">
                <div className="cs-row-between">
                  <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                    Proposed change &amp; expected impact
                  </h3>
                  <div className="cs-row">
                    <span
                      className={`badge ${
                        selectedFinding.severity === "critical" || selectedFinding.severity === "high"
                          ? "badge-error"
                          : selectedFinding.severity === "medium"
                            ? "badge-warning"
                            : "badge-neutral"
                      }`}
                    >
                      {selectedFinding.severity}
                    </span>
                    <span className="badge badge-warning">
                      UI preview only — not an applied patch
                    </span>
                  </div>
                </div>
                <p style={{ margin: 0 }}>{selectedFinding.message}</p>
                <div className="cs-mono cs-help">
                  Target: {selectedFinding.file_path}
                  {selectedFinding.line ? `:${selectedFinding.line}` : ""}
                  {selectedFinding.verified_fact ? " · verified fact" : ""}
                </div>
                {selectedFinding.snippet ? (
                  <pre className="cs-log-pre">
                    <code>{selectedFinding.snippet}</code>
                  </pre>
                ) : null}
                {isDemo && DEMO_PATCH_PREVIEWS[selectedFinding.finding_id] ? (
                  <div className="cs-stack" style={{ gap: "6px" }}>
                    <div className="cs-help">
                      Demonstration diff preview (simulated sample patch — not applied):
                    </div>
                    <UnifiedDiffViewer
                      diff={DEMO_PATCH_PREVIEWS[selectedFinding.finding_id]}
                      ariaLabel="Demo patch diff preview"
                    />
                  </div>
                ) : null}
                {(selectedFinding.suggestion || selectedFinding.message) && (
                  <div className="cs-stack" style={{ gap: "6px" }}>
                    <button
                      type="button"
                      className="cs-button"
                      aria-expanded={whyOpen}
                      onClick={() => setWhyOpen((prev) => !prev)}
                      style={{ alignSelf: "flex-start" }}
                    >
                      {whyOpen ? (
                        <ChevronDown size={14} aria-hidden="true" />
                      ) : (
                        <ChevronRight size={14} aria-hidden="true" />
                      )}
                      <span>Why this patch?</span>
                    </button>
                    {whyOpen && (
                      <div
                        className="cs-card"
                        style={{ backgroundColor: "var(--bg-subtle)" }}
                      >
                        <div className="cs-help" style={{ marginBottom: "4px" }}>
                          Remediation guidance (review-only; no automated patch generation endpoint on backend)
                        </div>
                        <p style={{ margin: 0 }}>
                          {selectedFinding.suggestion || selectedFinding.message}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="cs-card cs-stack">
                <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
                  Review decision
                </h3>
                {saveError ? (
                  <div role="alert" className="cs-help" style={{ color: "var(--accent-error)" }}>
                    {saveError instanceof Error ? saveError.message : "Failed to update finding status."}
                  </div>
                ) : null}
                <label className="cs-stack" style={{ gap: "6px" }}>
                  <span className="cs-help">Resolution note</span>
                  <textarea
                    className="input"
                    rows={3}
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                    placeholder="Document review rationale or verification evidence..."
                  />
                </label>
                <div className="cs-row" style={{ flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="cs-button cs-button--primary"
                    disabled={savingStatus !== null}
                    onClick={() => void handleFindingDecision("accepted")}
                  >
                    {savingStatus === "accepted" ? "Saving..." : "Accept finding"}
                  </button>
                  <button
                    type="button"
                    className="cs-button"
                    disabled={savingStatus !== null}
                    onClick={() => void handleFindingDecision("fixed")}
                  >
                    {savingStatus === "fixed" ? "Saving..." : "Mark Fixed"}
                  </button>
                  <button
                    type="button"
                    className="cs-button"
                    disabled={savingStatus !== null}
                    onClick={() => void handleFindingDecision("dismissed")}
                  >
                    {savingStatus === "dismissed" ? "Saving..." : "Dismiss"}
                  </button>
                  <button
                    type="button"
                    className="cs-button"
                    disabled={savingStatus !== null}
                    onClick={() => void handleFindingDecision("open")}
                  >
                    {savingStatus === "open" ? "Saving..." : "Reopen"}
                  </button>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {!isDemo && selectedRunId ? (
        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              Candidate patch lifecycle &amp; sandbox verification
            </h3>
            {selectedPatch ? (
              <span className="badge badge-neutral">
                {selectedPatch.status}
              </span>
            ) : null}
          </div>

          {patchError ? (
            <div role="alert" className="cs-help" style={{ color: "var(--accent-error)" }}>
              {patchError}
            </div>
          ) : null}

          <div className="cs-stack" style={{ gap: "8px" }}>
            <label className="cs-stack" style={{ gap: "4px" }}>
              <span className="cs-help">Candidate patch title</span>
              <input
                aria-label="Candidate patch title"
                className="input"
                type="text"
                value={patchTitle}
                onChange={(e) => setPatchTitle(e.target.value)}
                placeholder="e.g., Remove unused import os"
              />
            </label>
            <label className="cs-stack" style={{ gap: "4px" }}>
              <span className="cs-help">Unified diff</span>
              <textarea
                aria-label="Candidate unified diff"
                className="input cs-mono"
                rows={4}
                value={patchDiff}
                onChange={(e) => setPatchDiff(e.target.value)}
                placeholder={"--- a/app/file.py\n+++ b/app/file.py\n@@ -1 +1 @@\n-old\n+new"}
              />
            </label>
            <div>
              <button
                type="button"
                className="cs-button"
                disabled={patchBusy}
                onClick={() => void handleProposePatch()}
              >
                Propose Candidate Patch
              </button>
            </div>
          </div>

          {selectedPatch ? (
            <div className="cs-card cs-stack" style={{ backgroundColor: "var(--bg-subtle)" }}>
              <div className="cs-row-between">
                <strong>{selectedPatch.title}</strong>
                <span className="cs-mono cs-help">
                  digest {selectedPatch.diff_digest.slice(0, 12)}
                </span>
              </div>
              <UnifiedDiffViewer
                diff={selectedPatch.unified_diff}
                ariaLabel={`Unified diff for ${selectedPatch.title}`}
              />
              {selectedPatch.status === "proposed" ? (
                <div className="cs-stack" style={{ gap: "8px" }}>
                  <input
                    aria-label="Patch approval note"
                    className="input"
                    type="text"
                    value={patchDecisionNote}
                    onChange={(e) => setPatchDecisionNote(e.target.value)}
                    placeholder="Optional approval or rejection rationale..."
                  />
                  <div className="cs-row">
                    <button
                      type="button"
                      className="cs-button cs-button--primary"
                      disabled={patchBusy}
                      onClick={() => void handlePatchDecision("approve")}
                    >
                      Approve Patch
                    </button>
                    <button
                      type="button"
                      className="cs-button"
                      disabled={patchBusy}
                      onClick={() => void handlePatchDecision("reject")}
                    >
                      Reject Patch
                    </button>
                  </div>
                </div>
              ) : null}

              <div className="cs-row">
                <button
                  type="button"
                  className="cs-button cs-button--primary"
                  disabled={patchBusy || selectedPatch.status !== "approved"}
                  onClick={() => void handleVerifyPatch()}
                >
                  Verify Candidate in Sandbox
                </button>
                <button
                  type="button"
                  className="cs-button"
                  disabled={patchBusy}
                  onClick={() => void refreshComparison(selectedPatch.patch_id)}
                >
                  Refresh Comparison
                </button>
              </div>

              {comparison ? (
                <div className="cs-stack" style={{ gap: "6px" }}>
                  <div className="cs-row-between">
                    <strong>Baseline vs. Candidate</strong>
                    <span className="badge badge-neutral">
                      Verdict: {comparison.overall_verdict}
                    </span>
                  </div>
                  <p className="cs-help" style={{ margin: 0 }}>
                    {comparison.summary}
                  </p>
                  {comparison.limitations.length > 0 ? (
                    <ul className="cs-help" style={{ margin: 0, paddingLeft: "18px" }}>
                      {comparison.limitations.map((lim, i) => (
                        <li key={i}>{lim}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
