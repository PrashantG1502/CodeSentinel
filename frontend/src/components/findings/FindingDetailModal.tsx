import { useEffect, useRef, useState } from "react";
import type {
  Finding,
  FindingStatus,
  PersistedFinding,
} from "../../types/contracts";
import { sanitizeLogText } from "../../utils/safeText.ts";
import { ErrorBanner } from "../common/ErrorBanner";
import { SeverityBadge } from "../common/StatusBadge";

type DisplayFinding = Finding | PersistedFinding;

function isPersisted(finding: DisplayFinding): finding is PersistedFinding {
  return "status" in finding && "is_ai_generated" in finding;
}

interface FindingDetailModalProps {
  finding: DisplayFinding | null;
  onClose: () => void;
  onUpdateStatus?: (
    findingId: string,
    status: FindingStatus,
    resolutionNote?: string
  ) => Promise<void>;
}

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function FindingDetailModal({
  finding,
  onClose,
  onUpdateStatus,
}: FindingDetailModalProps) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [updateError, setUpdateError] = useState<unknown>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);
  const backdropPointerDownRef = useRef(false);
  const activeFindingKeyRef = useRef<string | null>(null);

  const findingKey = finding
    ? `${finding.finding_id ?? finding.rule_id}:${finding.file_path}:${finding.line ?? ""}`
    : null;

  useEffect(() => {
    if (finding) {
      if (!wasOpenRef.current) {
        previousFocusRef.current =
          document.activeElement instanceof HTMLElement
            ? document.activeElement
            : null;
        wasOpenRef.current = true;
        if (closeButtonRef.current) {
          closeButtonRef.current.focus();
        } else {
          dialogRef.current?.focus();
        }
      }
      if (activeFindingKeyRef.current !== findingKey) {
        activeFindingKeyRef.current = findingKey;
        setNote(isPersisted(finding) ? (finding.resolution_note ?? "") : "");
        setUpdateError(null);
      }
    } else if (wasOpenRef.current) {
      wasOpenRef.current = false;
      activeFindingKeyRef.current = null;
      const trigger = previousFocusRef.current;
      previousFocusRef.current = null;
      if (trigger && trigger.isConnected) {
        trigger.focus();
      }
    }
  }, [finding, findingKey]);

  const isOpen = finding !== null;
  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key === "Tab" && dialogRef.current) {
        const focusable = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
        ).filter(
          (el) => !el.hasAttribute("hidden") && el.getAttribute("aria-hidden") !== "true",
        );

        if (focusable.length === 0) {
          event.preventDefault();
          dialogRef.current.focus();
          return;
        }

        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        const active = document.activeElement;

        if (event.shiftKey) {
          if (active === first || !dialogRef.current.contains(active)) {
            event.preventDefault();
            last.focus();
          }
        } else if (active === last || !dialogRef.current.contains(active)) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  if (!finding) return null;

  const location = [
    finding.file_path,
    finding.line !== null ? `L${finding.line}` : null,
    finding.column !== null ? `C${finding.column}` : null,
  ]
    .filter(Boolean)
    .join(":");

  const persisted = isPersisted(finding);
  const findingId = finding.finding_id;
  const isAi = persisted ? finding.is_ai_generated : false;
  const currentStatus: FindingStatus | null = persisted ? finding.status : null;

  const handleTransition = async (nextStatus: FindingStatus) => {
    if (!findingId || !onUpdateStatus) return;
    setSaving(true);
    setUpdateError(null);
    try {
      await onUpdateStatus(findingId, nextStatus, note.trim() || undefined);
    } catch (err) {
      setUpdateError(err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        backdropPointerDownRef.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        if (backdropPointerDownRef.current && event.target === event.currentTarget) {
          onClose();
        }
        backdropPointerDownRef.current = false;
      }}
    >
      <div
        ref={dialogRef}
        className="modal-panel stack"
        role="dialog"
        aria-modal="true"
        aria-labelledby="finding-modal-title"
        aria-describedby="finding-modal-desc"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="row-between">
          <div className="row" style={{ flexWrap: "wrap" }}>
            <SeverityBadge severity={finding.severity} />
            <span className={`badge ${isAi ? "badge-info" : "badge-success"}`}>
              {isAi ? "AI Suggestion" : "Verified Finding"}
            </span>
            {currentStatus ? (
              <span className="badge badge-neutral">status: {currentStatus}</span>
            ) : null}
            <span className="mono">{finding.rule_id}</span>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            className="btn btn-sm"
            aria-label="Close finding details"
            onClick={onClose}
          >
            Close
          </button>
        </div>

        <h2 id="finding-modal-title" style={{ margin: 0, fontSize: "1.15rem" }}>
          {finding.title}
        </h2>

        <div id="finding-modal-desc" className="stack">
        <div className="help-text mono">
          Location: {location}
          {finding.category ? ` · Category: ${finding.category}` : ""}
        </div>

        {isAi ? (
          <div className="alert alert-warning">
            This finding was generated by the AI analyzer from grounded execution logs
            and should be verified independently from deterministic runner checks.
          </div>
        ) : null}

        <div>
          <strong>Details</strong>
          <p style={{ margin: "0.35rem 0 0 0" }}>{sanitizeLogText(finding.message)}</p>
        </div>

        {finding.snippet ? (
          <div>
            <strong>Code Snippet</strong>
            <pre className="code-block" style={{ marginTop: "0.35rem" }}>
              {sanitizeLogText(finding.snippet)}
            </pre>
          </div>
        ) : null}

        {finding.suggestion ? (
          <div>
            <strong>Suggested Remediation</strong>
            <p style={{ margin: "0.35rem 0 0 0" }}>{sanitizeLogText(finding.suggestion)}</p>
          </div>
        ) : null}

        {persisted && findingId && onUpdateStatus ? (
          <div
            className="stack"
            style={{
              borderTop: "1px solid var(--border-subtle)",
              paddingTop: "0.75rem",
            }}
          >
            <ErrorBanner error={updateError} />
            <div className="field">
              <label htmlFor="finding-resolution-note">Resolution Note (optional)</label>
              <input
                id="finding-resolution-note"
                type="text"
                className="input"
                placeholder="Reason for accepting, dismissing, or fixing..."
                value={note}
                onChange={(e) => setNote(e.target.value)}
                disabled={saving}
              />
            </div>
            <div className="row" style={{ flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                disabled={saving || currentStatus === "accepted"}
                onClick={() => void handleTransition("accepted")}
              >
                {saving ? "Saving..." : "Accept Fix"}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                disabled={saving || currentStatus === "fixed"}
                onClick={() => void handleTransition("fixed")}
              >
                Mark Fixed
              </button>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                disabled={saving || currentStatus === "dismissed"}
                onClick={() => void handleTransition("dismissed")}
              >
                Dismiss
              </button>
              {currentStatus !== "open" ? (
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={saving}
                  onClick={() => void handleTransition("open")}
                >
                  Reopen
                </button>
              ) : null}
            </div>
          </div>
        ) : null}
        </div>
      </div>
    </div>
  );
}
