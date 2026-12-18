import type { RunAiAnalysisResponse } from "../../types/contracts";
import { ErrorBanner } from "../common/ErrorBanner";
import { sanitizeLogText } from "../../utils/safeText";

function analysisTone(status: string): string {
  switch (status) {
    case "completed":
      return "badge-success";
    case "degraded":
      return "badge-warning";
    case "skipped":
    default:
      return "badge-neutral";
  }
}

export function AiAnalysisPanel({
  analysis,
  isTerminal,
  isPollingAi = false,
  error = null,
  onRetry,
}: {
  analysis: RunAiAnalysisResponse | null;
  isTerminal: boolean;
  isPollingAi?: boolean;
  error?: unknown;
  onRetry?: () => void;
}) {
  const awaitingAi = !isTerminal || isPollingAi;

  return (
    <div className="card stack" data-testid="ai-analysis-panel">
      <div className="row-between">
        <div className="row" style={{ flexWrap: "wrap" }}>
          <h3 style={{ margin: 0 }}>AI Triage & Grounded Facts</h3>
          {analysis ? (
            <span className={`badge ${analysisTone(analysis.analysis_status)}`}>
              ai: {analysis.analysis_status}
            </span>
          ) : error ? (
            <span className="badge badge-warning">ai: error</span>
          ) : (
            <span className="badge badge-neutral">
              {awaitingAi ? "ai: awaiting completion" : "ai: unavailable"}
            </span>
          )}
        </div>
        {analysis ? (
          <span className="help-text mono">
            {analysis.provider}
            {analysis.model ? ` / ${analysis.model}` : ""}
          </span>
        ) : null}
      </div>

      <ErrorBanner error={error} onRetry={onRetry} />

      {!analysis ? (
        !error ? (
          <div className="help-text">
            {awaitingAi
              ? isTerminal
                ? "AI analysis is finalizing..."
                : "AI analysis runs after isolated test execution finishes."
              : "No persisted AI analysis record is available for this run."}
          </div>
        ) : null
      ) : (
        <div className="stack">
          <div
            className="card stack"
            style={{ backgroundColor: "var(--bg-primary)", gap: "0.4rem" }}
          >
            <div className="row">
              <span className="badge badge-info">AI Suggestion Summary</span>
              {analysis.rejected_ungrounded_count > 0 ? (
                <span className="help-text">
                  Filtered {analysis.rejected_ungrounded_count} ungrounded AI candidate(s)
                </span>
              ) : null}
            </div>
            <p style={{ margin: 0 }}>{sanitizeLogText(analysis.summary)}</p>
            {analysis.diagnostic_note ? (
              <div className="help-text">{sanitizeLogText(analysis.diagnostic_note)}</div>
            ) : null}
          </div>

          <div className="stack" style={{ gap: "0.4rem" }}>
            <div className="row">
              <span className="badge badge-success">Verified Execution Facts</span>
              <span className="help-text">
                Extracted deterministically from runner output (not AI-generated)
              </span>
            </div>
            {analysis.verified_facts.length === 0 ? (
              <div className="help-text">No failure facts extracted from execution.</div>
            ) : (
              <div className="stack" style={{ gap: "0.4rem" }}>
                {analysis.verified_facts.map((fact, idx) => (
                  <div
                    key={`${fact.source}-${idx}`}
                    className="card"
                    style={{ backgroundColor: "var(--bg-primary)", padding: "0.65rem" }}
                  >
                    <div className="row" style={{ flexWrap: "wrap" }}>
                      <span className="badge badge-neutral">{fact.source}</span>
                      <strong>{sanitizeLogText(fact.summary)}</strong>
                      {fact.file_path ? (
                        <span className="help-text mono">
                          {sanitizeLogText(fact.file_path)}
                          {fact.line !== null ? `:${fact.line}` : ""}
                        </span>
                      ) : null}
                    </div>
                    <div className="help-text mono" style={{ marginTop: "0.25rem" }}>
                      {sanitizeLogText(fact.evidence)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
