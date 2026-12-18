import { useCallback, useEffect, useState } from "react";
import {
  decideGeneratedTest,
  generateTestForRun,
  listFlakyTests,
  listGeneratedTests,
  verifyGeneratedTest,
} from "../../api/testIntelligence";
import { DEMO_FLAKY_TESTS, DEMO_GENERATED_TESTS } from "../../demo/demoData";
import type {
  FlakyTestSummary,
  GeneratedTestResponse,
} from "../../types/contracts";

interface TestIntelligencePanelProps {
  runId: string;
  repoUrl: string;
  isDemo: boolean;
}

export function TestIntelligencePanel({
  runId,
  repoUrl,
  isDemo,
}: TestIntelligencePanelProps) {
  const [generatedTests, setGeneratedTests] = useState<GeneratedTestResponse[]>([]);
  const [flakyTests, setFlakyTests] = useState<FlakyTestSummary[]>([]);
  const [targetHint, setTargetHint] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadIntelligence = useCallback(async () => {
    if (isDemo) {
      setGeneratedTests(
        DEMO_GENERATED_TESTS.filter((t) => t.baseline_run_id === runId)
      );
      setFlakyTests(
        DEMO_FLAKY_TESTS.filter((f) => f.repo_url === repoUrl)
      );
      setErrorMsg(null);
      return;
    }
    try {
      const [genResp, flakyResp] = await Promise.all([
        listGeneratedTests(runId).catch(() => null),
        listFlakyTests(repoUrl).catch(() => null),
      ]);
      if (genResp) {
        setGeneratedTests(genResp.items);
      }
      if (flakyResp) {
        setFlakyTests(flakyResp.items);
      }
    } catch {
      // Non-fatal enhancement panel; core verification results remain visible
    }
  }, [isDemo, repoUrl, runId]);

  useEffect(() => {
    void loadIntelligence();
  }, [loadIntelligence]);

  const handleGenerate = async () => {
    if (isDemo) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const created = await generateTestForRun(runId, targetHint);
      setGeneratedTests((prev) => [created, ...prev]);
      setTargetHint("");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to generate grounded test."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (
    item: GeneratedTestResponse,
    decision: "approve" | "reject"
  ) => {
    if (isDemo) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await decideGeneratedTest(item.test_id, {
        decision,
        content_digest: item.content_digest,
      });
      setGeneratedTests((prev) =>
        prev.map((t) => (t.test_id === updated.test_id ? updated : t))
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to update generated test decision."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleVerify = async (item: GeneratedTestResponse) => {
    if (isDemo) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const updated = await verifyGeneratedTest(item.test_id);
      setGeneratedTests((prev) =>
        prev.map((t) => (t.test_id === updated.test_id ? updated : t))
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to queue generated test execution."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="cs-stack" style={{ marginTop: "var(--space-5)" }}>
      <div className="cs-card cs-stack">
        <div className="cs-row-between">
          <div>
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              AI Auto Test Generation
            </h3>
            <p className="cs-help" style={{ margin: "4px 0 0" }}>
              Grounded test proposals require human approval before isolated sandbox execution.
            </p>
          </div>
          {isDemo ? <span className="badge badge-warning">Demo sample only</span> : null}
        </div>

        {errorMsg ? (
          <div role="alert" className="cs-help" style={{ color: "var(--accent-error)" }}>
            {errorMsg}
          </div>
        ) : null}

        <div className="cs-row" style={{ flexWrap: "wrap", gap: "8px" }}>
          <input
            aria-label="Target file hint for test generation"
            className="input"
            type="text"
            placeholder="Optional target file (e.g., app/webhook.py)"
            value={targetHint}
            onChange={(e) => setTargetHint(e.target.value)}
            disabled={isDemo || busy}
          />
          <button
            type="button"
            className="cs-button cs-button--primary"
            disabled={isDemo || busy}
            onClick={() => void handleGenerate()}
          >
            {busy ? "Generating..." : "Generate Grounded Test"}
          </button>
        </div>

        {generatedTests.length === 0 ? (
          <p className="cs-help" style={{ margin: 0 }}>
            No generated test proposals recorded for this run.
          </p>
        ) : (
          <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "10px" }}>
            {generatedTests.map((gt) => (
              <li
                key={gt.test_id}
                className="cs-card cs-stack"
                style={{ backgroundColor: "var(--bg-subtle)" }}
              >
                <div className="cs-row-between">
                  <span className="cs-mono" style={{ fontWeight: 600 }}>
                    {gt.test_file_path} ({gt.framework})
                  </span>
                  <span className="badge badge-neutral">{gt.status}</span>
                </div>
                <div className="cs-help">
                  <strong>Target:</strong> {gt.target_behavior}
                </div>
                <div className="cs-help">
                  <strong>Rationale:</strong> {gt.rationale}
                </div>
                <pre className="cs-log-pre">
                  <code>{gt.test_code}</code>
                </pre>
                {gt.limitations.length > 0 ? (
                  <div className="cs-help">{gt.limitations.join(" ")}</div>
                ) : null}
                <div className="cs-row" style={{ flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="cs-button cs-button--primary"
                    disabled={isDemo || busy || gt.status !== "proposed"}
                    onClick={() => void handleDecision(gt, "approve")}
                  >
                    Approve Test
                  </button>
                  <button
                    type="button"
                    className="cs-button"
                    disabled={isDemo || busy || gt.status !== "proposed"}
                    onClick={() => void handleDecision(gt, "reject")}
                  >
                    Reject Test
                  </button>
                  <button
                    type="button"
                    className="cs-button"
                    disabled={isDemo || busy || gt.status !== "approved"}
                    onClick={() => void handleVerify(gt)}
                  >
                    Run in Sandbox
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="cs-card cs-stack">
        <div className="cs-row-between">
          <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
            Flaky Test Detection
          </h3>
          <span className="badge badge-neutral">
            {flakyTests.length} tracked
          </span>
        </div>
        {flakyTests.length === 0 ? (
          <p className="cs-help" style={{ margin: 0 }}>
            No repeated test observations recorded yet for this repository.
          </p>
        ) : (
          <ul className="cs-stack" style={{ listStyle: "none", margin: 0, padding: 0, gap: "8px" }}>
            {flakyTests.map((ft) => (
              <li
                key={`${ft.repo_url}:${ft.test_nodeid}`}
                className="cs-card"
                style={{ padding: "10px 12px", backgroundColor: "var(--bg-subtle)" }}
              >
                <div className="cs-row-between">
                  <span className="cs-mono" style={{ fontWeight: 600 }}>
                    {ft.test_nodeid}
                  </span>
                  <span className="badge badge-neutral">
                    {ft.classification} · {ft.confidence} confidence
                  </span>
                </div>
                <div className="cs-help" style={{ marginTop: "4px" }}>
                  Sample: {ft.sample_size} runs ({ft.passed_count} passed, {ft.failed_count} failed, {ft.error_count} error) · Failure rate {(ft.failure_rate * 100).toFixed(0)}%
                </div>
                {ft.limitations.length > 0 ? (
                  <div className="cs-help" style={{ marginTop: "2px" }}>
                    {ft.limitations.join(" ")}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
