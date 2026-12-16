import { useMemo, useState } from 'react';
import { FileWarning } from 'lucide-react';
import type {
  FindingActionStatus,
  FindingSeverity,
  VerificationFinding,
} from '../../domain/verification.ts';
import { sanitizeLogText } from '../../utils/safeText.ts';
import { EmptyState } from '../states/EmptyState.tsx';
import '../ui.css';
import { FindingDetailModal } from './FindingDetailModal.tsx';

export interface FindingsListProps {
  findings: VerificationFinding[];
  title?: string;
}

const SEVERITY_OPTIONS: Array<{ value: 'all' | FindingSeverity; label: string }> = [
  { value: 'all', label: 'All severities' },
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
  { value: 'info', label: 'Info' },
];

const STATUS_OPTIONS: Array<{ value: 'all' | FindingActionStatus; label: string }> = [
  { value: 'all', label: 'All statuses' },
  { value: 'open', label: 'Open' },
  { value: 'accepted', label: 'Accepted' },
  { value: 'dismissed', label: 'Dismissed' },
  { value: 'fixed', label: 'Fixed' },
];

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

function formatLocation(finding: VerificationFinding): string {
  if (finding.line !== undefined && finding.column !== undefined) {
    return `${finding.filePath}:${finding.line}:${finding.column}`;
  }
  if (finding.line !== undefined) {
    return `${finding.filePath}:${finding.line}`;
  }
  return finding.filePath;
}

export function FindingsList({
  findings,
  title = 'Verification Findings',
}: FindingsListProps) {
  const [severityFilter, setSeverityFilter] = useState<'all' | FindingSeverity>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | FindingActionStatus>('all');
  const [selectedFinding, setSelectedFinding] = useState<VerificationFinding | null>(
    null,
  );

  const hasStatusField = useMemo(
    () => findings.some((finding) => finding.status !== undefined),
    [findings],
  );

  const filteredFindings = useMemo(
    () =>
      findings.filter((finding) => {
        if (severityFilter !== 'all' && finding.severity !== severityFilter) {
          return false;
        }
        if (hasStatusField && statusFilter !== 'all' && finding.status !== statusFilter) {
          return false;
        }
        return true;
      }),
    [findings, severityFilter, statusFilter, hasStatusField],
  );

  const countLabel =
    filteredFindings.length === findings.length
      ? `${findings.length} ${findings.length === 1 ? 'finding' : 'findings'}`
      : `${filteredFindings.length} of ${findings.length} findings`;

  return (
    <section className="cs-card" aria-label={title}>
      <div className="cs-card-header">
        <h2 className="cs-card-title">
          <FileWarning size={16} aria-hidden="true" />
          <span>{title}</span>
        </h2>
        <span className="cs-card-meta cs-mono">{countLabel}</span>
      </div>

      {findings.length > 0 && (
        <div className="cs-filters-bar">
          <div className="cs-field">
            <label htmlFor="findings-severity-filter" className="cs-meta-label">
              Severity
            </label>
            <select
              id="findings-severity-filter"
              aria-label="Filter findings by severity"
              className="cs-select"
              value={severityFilter}
              onChange={(event) =>
                setSeverityFilter(event.target.value as 'all' | FindingSeverity)
              }
            >
              {SEVERITY_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>

          <div className="cs-field">
            <label htmlFor="findings-status-filter" className="cs-meta-label">
              Triage Status
            </label>
            <select
              id="findings-status-filter"
              aria-label="Filter findings by status"
              className="cs-select"
              value={hasStatusField ? statusFilter : 'all'}
              disabled={!hasStatusField}
              onChange={(event) =>
                setStatusFilter(event.target.value as 'all' | FindingActionStatus)
              }
            >
              {hasStatusField ? (
                STATUS_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))
              ) : (
                <option value="all">Unavailable in backend contract</option>
              )}
            </select>
          </div>
        </div>
      )}

      {findings.length === 0 ? (
        <EmptyState
          title="No findings reported"
          description="No issues were flagged in the current verification results."
        />
      ) : filteredFindings.length === 0 ? (
        <EmptyState
          title="No findings match the selected filters"
          description="Adjust or reset the severity filter to view reported verification findings."
          action={
            <button
              type="button"
              className="cs-button"
              onClick={() => {
                setSeverityFilter('all');
                setStatusFilter('all');
              }}
            >
              Reset filters
            </button>
          }
        />
      ) : (
        <ul className="cs-findings-list">
          {filteredFindings.map((finding) => (
            <li key={finding.id} className="cs-finding-item">
              <div className="cs-finding-top">
                <div className="cs-finding-title-group">
                  <span className={`cs-badge cs-badge--${SEVERITY_TONE[finding.severity]}`}>
                    {finding.severity.toUpperCase()}
                  </span>
                  <h3 className="cs-finding-title">{finding.title}</h3>
                  {finding.ruleId && (
                    <span className="cs-card-meta cs-mono">{finding.ruleId}</span>
                  )}
                  {finding.category && (
                    <span className="cs-badge cs-badge--neutral">{finding.category}</span>
                  )}
                </div>
                <div className="cs-row">
                  <span className="cs-finding-location">
                    {formatLocation(finding)}
                  </span>
                  <button
                    type="button"
                    className="cs-button"
                    onClick={() => setSelectedFinding(finding)}
                  >
                    Inspect
                  </button>
                </div>
              </div>

              <p className="cs-finding-message">{sanitizeLogText(finding.message)}</p>

              {finding.snippet && (
                <pre className="cs-finding-snippet">
                  <code>{sanitizeLogText(finding.snippet)}</code>
                </pre>
              )}

              {finding.suggestion && (
                <p className="cs-finding-suggestion">
                  <strong>Suggested action:</strong> {sanitizeLogText(finding.suggestion)}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}

      <FindingDetailModal
        finding={selectedFinding}
        onClose={() => setSelectedFinding(null)}
      />
    </section>
  );
}
