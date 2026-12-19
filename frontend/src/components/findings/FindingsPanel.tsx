import { useMemo, useState } from "react";
import type {
  Finding,
  FindingSeverity,
  FindingStatus,
  PersistedFinding,
} from "../../types/contracts";
import { SeverityBadge } from "../common/StatusBadge";
import { sanitizeLogText } from "../../utils/safeText.ts";
import { FindingDetailModal } from "./FindingDetailModal";

const SEVERITY_OPTIONS: Array<FindingSeverity | "all"> = [
  "all",
  "critical",
  "high",
  "medium",
  "low",
  "info",
];

const STATUS_OPTIONS: Array<FindingStatus | "all"> = [
  "all",
  "open",
  "accepted",
  "dismissed",
  "fixed",
];

type DisplayFinding = Finding | PersistedFinding;

function isPersisted(finding: DisplayFinding): finding is PersistedFinding {
  return "status" in finding && "is_ai_generated" in finding;
}

function statusBadgeTone(status: FindingStatus): string {
  switch (status) {
    case "accepted":
    case "fixed":
      return "badge-success";
    case "dismissed":
      return "badge-warning";
    case "open":
    default:
      return "badge-neutral";
  }
}

interface FindingsPanelProps {
  findings: DisplayFinding[];
  onUpdateStatus?: (
    findingId: string,
    status: FindingStatus,
    resolutionNote?: string
  ) => Promise<void>;
}

export function FindingsPanel({ findings, onUpdateStatus }: FindingsPanelProps) {
  const [severityFilter, setSeverityFilter] = useState<FindingSeverity | "all">("all");
  const [statusFilter, setStatusFilter] = useState<FindingStatus | "all">("all");
  const [sourceFilter, setSourceFilter] = useState<"all" | "verified" | "ai">("all");
  const [query, setQuery] = useState("");
  const [activeFindingId, setActiveFindingId] = useState<string | null>(null);
  const [activeFallback, setActiveFallback] = useState<DisplayFinding | null>(null);

  const hasPersistedMetadata = findings.some(isPersisted);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return findings.filter((item) => {
      if (severityFilter !== "all" && item.severity !== severityFilter) {
        return false;
      }
      if (isPersisted(item)) {
        if (statusFilter !== "all" && item.status !== statusFilter) {
          return false;
        }
        if (sourceFilter === "verified" && item.is_ai_generated) {
          return false;
        }
        if (sourceFilter === "ai" && !item.is_ai_generated) {
          return false;
        }
      }
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.rule_id.toLowerCase().includes(q) ||
        item.file_path.toLowerCase().includes(q) ||
        item.message.toLowerCase().includes(q)
      );
    });
  }, [findings, severityFilter, statusFilter, sourceFilter, query]);

  const activeFinding =
    (activeFindingId
      ? findings.find((f) => f.finding_id === activeFindingId) ?? activeFallback
      : activeFallback) ?? null;

  return (
    <div className="card stack">
      <div className="row-between">
        <h3 style={{ margin: 0 }}>Findings ({findings.length})</h3>
        <div className="row" style={{ flexWrap: "wrap" }}>
          {hasPersistedMetadata ? (
            <>
              <select
                className="select"
                aria-label="Filter findings by provenance"
                value={sourceFilter}
                onChange={(e) =>
                  setSourceFilter(e.target.value as "all" | "verified" | "ai")
                }
                style={{ width: "auto" }}
              >
                <option value="all">Source: all</option>
                <option value="verified">Source: verified</option>
                <option value="ai">Source: AI suggestions</option>
              </select>
              <select
                className="select"
                aria-label="Filter findings by triage status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as FindingStatus | "all")
                }
                style={{ width: "auto" }}
              >
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt} value={opt}>
                    Status: {opt}
                  </option>
                ))}
              </select>
            </>
          ) : null}
          <select
            className="select"
            aria-label="Filter findings by severity"
            value={severityFilter}
            onChange={(e) =>
              setSeverityFilter(e.target.value as FindingSeverity | "all")
            }
            style={{ width: "auto" }}
          >
            {SEVERITY_OPTIONS.map((opt) => (
              <option key={opt} value={opt}>
                Severity: {opt}
              </option>
            ))}
          </select>
          <input
            type="search"
            className="input"
            aria-label="Search findings"
            placeholder="Search rule, file, message..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{ width: "210px" }}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="help-text">
          {findings.length === 0
            ? "No findings reported for this verification run."
            : "No findings match the current filter."}
        </div>
      ) : (
        <div className="stack">
          {filtered.map((finding, idx) => {
            const persisted = isPersisted(finding);
            const isAi = persisted ? finding.is_ai_generated : false;
            return (
              <div
                key={finding.finding_id ?? `${finding.rule_id}-${idx}`}
                className="card row-between"
                style={{ backgroundColor: "var(--bg-primary)" }}
              >
                <div className="stack" style={{ gap: "0.25rem" }}>
                  <div className="row" style={{ flexWrap: "wrap" }}>
                    <SeverityBadge severity={finding.severity} />
                    <span className={`badge ${isAi ? "badge-info" : "badge-success"}`}>
                      {isAi ? "AI Suggestion" : "Verified"}
                    </span>
                    {persisted ? (
                      <span className={`badge ${statusBadgeTone(finding.status)}`}>
                        {finding.status}
                      </span>
                    ) : null}
                    <strong>{sanitizeLogText(finding.title)}</strong>
                    <span className="help-text mono">{sanitizeLogText(finding.rule_id)}</span>
                  </div>
                  <div className="help-text mono">
                    {sanitizeLogText(finding.file_path)}
                    {finding.line !== null ? `:${finding.line}` : ""}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setActiveFindingId(finding.finding_id);
                    setActiveFallback(finding);
                  }}
                >
                  Inspect
                </button>
              </div>
            );
          })}
        </div>
      )}

      <FindingDetailModal
        finding={activeFinding}
        onClose={() => {
          setActiveFindingId(null);
          setActiveFallback(null);
        }}
        onUpdateStatus={onUpdateStatus}
      />
    </div>
  );
}
