import { useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import type {
  FindingSeverity,
  VerificationFinding,
} from '../../domain/verification.ts';
import { sanitizeLogText } from '../../utils/safeText.ts';
import '../ui.css';

export interface FindingDetailModalProps {
  finding: VerificationFinding | null;
  onClose: () => void;
}

const SEVERITY_TONE: Record<
  FindingSeverity,
  'error' | 'warning' | 'info' | 'neutral'
> = {
  critical: 'error',
  high: 'error',
  medium: 'warning',
  low: 'info',
  info: 'neutral',
};

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

function formatLocation(finding: VerificationFinding): string {
  if (finding.line !== undefined && finding.column !== undefined) {
    return `${finding.filePath}:${finding.line}:${finding.column}`;
  }
  if (finding.line !== undefined) {
    return `${finding.filePath}:${finding.line}`;
  }
  return finding.filePath;
}

export function FindingDetailModal({
  finding,
  onClose,
}: FindingDetailModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const wasOpenRef = useRef(false);
  const backdropPointerDownRef = useRef(false);

  useEffect(() => {
    if (finding) {
      if (!wasOpenRef.current) {
        previousFocusRef.current =
          document.activeElement instanceof HTMLElement
            ? document.activeElement
            : null;
        wasOpenRef.current = true;
      }

      if (closeButtonRef.current) {
        closeButtonRef.current.focus();
      } else {
        dialogRef.current?.focus();
      }
    } else if (wasOpenRef.current) {
      wasOpenRef.current = false;
      const trigger = previousFocusRef.current;
      previousFocusRef.current = null;
      if (trigger && trigger.isConnected) {
        trigger.focus();
      }
    }
  }, [finding]);

  useEffect(() => {
    if (!finding) {
      return;
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key === 'Tab' && dialogRef.current) {
        const focusable = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
        ).filter((el) => el.offsetParent !== null || el === document.activeElement);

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

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [finding, onClose]);

  if (!finding) {
    return null;
  }

  return (
    <div
      className="cs-modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        backdropPointerDownRef.current = event.target === event.currentTarget;
      }}
      onClick={(event) => {
        const clickedBackdrop =
          event.target === event.currentTarget && backdropPointerDownRef.current;
        backdropPointerDownRef.current = false;
        if (clickedBackdrop) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        className="cs-modal-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="finding-detail-modal-title"
        aria-describedby="finding-detail-modal-desc"
        tabIndex={-1}
      >
        <div className="cs-card-header">
          <div className="cs-finding-title-group">
            <span className={`cs-badge cs-badge--${SEVERITY_TONE[finding.severity]}`}>
              {finding.severity.toUpperCase()}
            </span>
            <h2 id="finding-detail-modal-title" className="cs-card-title">
              {finding.title}
            </h2>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            className="cs-button"
            onClick={onClose}
            aria-label="Close finding details"
          >
            <X size={16} aria-hidden="true" />
            <span>Close</span>
          </button>
        </div>

        <div id="finding-detail-modal-desc" className="cs-stack">
          <div className="cs-meta-grid">
            <div>
              <div className="cs-meta-label">Location</div>
              <div className="cs-meta-value cs-mono">{formatLocation(finding)}</div>
            </div>
            <div>
              <div className="cs-meta-label">Rule ID</div>
              <div className="cs-meta-value cs-mono">{finding.ruleId ?? '—'}</div>
            </div>
            <div>
              <div className="cs-meta-label">Category</div>
              <div className="cs-meta-value">{finding.category ?? '—'}</div>
            </div>
            <div>
              <div className="cs-meta-label">Triage Status</div>
              <div className="cs-meta-value">
                {finding.status ?? 'Unavailable (not in backend contract)'}
              </div>
            </div>
          </div>

          <div>
            <h3 className="cs-ai-block-title">Description</h3>
            <p className="cs-ai-body">{sanitizeLogText(finding.message)}</p>
          </div>

          {finding.snippet ? (
            <div>
              <h3 className="cs-ai-block-title">Code Evidence</h3>
              <pre className="cs-finding-snippet">
                <code>{sanitizeLogText(finding.snippet)}</code>
              </pre>
            </div>
          ) : null}

          <div>
            <h3 className="cs-ai-block-title">Suggested Remediation</h3>
            <p className="cs-ai-body">
              {finding.suggestion
                ? sanitizeLogText(finding.suggestion)
                : 'No suggested remediation was returned by the verification runner.'}
            </p>
          </div>

          {!finding.status && (
            <div className="cs-log-notice" role="note">
              Triage actions (accept / dismiss / apply fix) are unavailable because the current backend contract does not expose finding triage endpoints.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
