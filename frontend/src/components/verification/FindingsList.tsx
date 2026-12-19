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

export type FindingSortOrder = 'severity_desc' | 'severity_asc' | 'original';

export interface FindingsListProps {
  findings: VerificationFinding[];
  title?: string;
  headingLevel?: 'h2' | 'h3';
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

const SORT_OPTIONS: Array<{ value: FindingSortOrder; label: string }> = [
  { value: 'severity_desc', label: 'Severity: Critical -> Info' },
  { value: 'severity_asc', label: 'Severity: Info -> Critical' },
  { value: 'original', label: 'Original order' },
];

/**
 * Explicit severity precedence order used for sorting:
 * critical (5) > high (4) > medium (3) > low (2) > info (1).
 */
export const FINDING_SEVERITY_RANK: Record<FindingSeverity, number> = {
  critical: 5,
  high: 4,
  medium: 3,
  low: 2,
  info: 1,
};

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
  headingLevel = 'h3',
}: FindingsListProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [severityFilter, setSeverityFilter] = useState<'all' | FindingSeverity>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | FindingActionStatus>('all');
  const [sortOrder, setSortOrder] = useState<FindingSortOrder>('severity_desc');
  const [selectedFinding, setSelectedFinding] = useState<VerificationFinding | null>(
    null,
  );

  const hasStatusField = useMemo(
    () => findings.some((finding) => finding.status !== undefined),
    [findings],
  );

  const filteredAndSortedFindings = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const filtered = findings.filter((finding) => {
      if (severityFilter !== 'all' && finding.severity !== severityFilter) {
        return false;
      }
      if (hasStatusField && statusFilter !== 'all' && finding.status !== statusFilter) {
        return false;
      }
      if (query) {
        const searchable = [
          finding.title,
          finding.ruleId ?? '',
          finding.filePath,
          finding.category ?? '',
          finding.message,
          finding.suggestion ?? '',
        ]
          .join(' ')
          .toLowerCase();
        if (!searchable.includes(query)) {
          return false;
        }
      }
      return true;
    });

    if (sortOrder === 'original') {
      return filtered;
    }

    return [...filtered].sort((a, b) => {
      const diff =
        FINDING_SEVERITY_RANK[a.severity] - FINDING_SEVERITY_RANK[b.severity];
      return sortOrder === 'severity_desc' ? -diff : diff;
    });
  }, [findings, searchQuery, severityFilter, statusFilter, hasStatusField, sortOrder]);

  const hasActiveFilters =
    searchQuery.trim().length > 0 ||
    severityFilter !== 'all' ||
    (hasStatusField && statusFilter !== 'all');

  const resetFilters = () => {
    setSearchQuery('');
    setSeverityFilter('all');
    setStatusFilter('all');
    setSortOrder('severity_desc');
  };

  const countLabel =
    filteredAndSortedFindings.length === findings.length
      ? `${findings.length} ${findings.length === 1 ? 'finding' : 'findings'}`
      : `${filteredAndSortedFindings.length} of ${findings.length} findings`;

  const HeaderHeading = headingLevel;
  const ItemHeading = headingLevel === 'h2' ? 'h3' : 'h4';

  return (
    <section className="cs-card" aria-label={title}>
      <div className="cs-card-header">
        <HeaderHeading className="cs-card-title">
          <FileWarning size={16} aria-hidden="true" />
          <span>{title}</span>
        </HeaderHeading>
        <div className="cs-row">
          <span className="cs-card-meta cs-mono">{countLabel}</span>
          {(hasActiveFilters || sortOrder !== 'severity_desc') && (
            <button
              type="button"
              className="cs-button"
              onClick={resetFilters}
            >
              Clear filters
            </button>
          )}
        </div>
      </div>

      {findings.length > 0 && (
        <div className="cs-filters-bar">
          <div className="cs-field" style={{ flex: 1, minWidth: '210px' }}>
            <label htmlFor="findings-search-input" className="cs-meta-label">
              Search
            </label>
            <input
              id="findings-search-input"
              aria-label="Search findings"
              className="cs-input"
              type="search"
              placeholder="Filter by title, rule ID, file path, or message"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
            />
          </div>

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
            <label htmlFor="findings-sort-order" className="cs-meta-label">
              Sort Order
            </label>
            <select
              id="findings-sort-order"
              aria-label="Sort findings by severity"
              className="cs-select"
              value={sortOrder}
              onChange={(event) =>
                setSortOrder(event.target.value as FindingSortOrder)
              }
            >
              {SORT_OPTIONS.map((option) => (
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
      ) : filteredAndSortedFindings.length === 0 ? (
        <EmptyState
          title="No findings match the selected filters"
          description="Adjust or reset the search query or severity filter to view reported verification findings."
          action={
            <button
              type="button"
              className="cs-button"
              onClick={resetFilters}
            >
              Reset filters
            </button>
          }
        />
      ) : (
        <ul className="cs-findings-list">
          {filteredAndSortedFindings.map((finding) => (
            <li key={finding.id} className="cs-finding-item">
              <div className="cs-finding-top">
                <div className="cs-finding-title-group">
                  <span className={`cs-badge cs-badge--${SEVERITY_TONE[finding.severity]}`}>
                    {finding.severity.toUpperCase()}
                  </span>
                  <ItemHeading className="cs-finding-title">
                    {finding.title}
                  </ItemHeading>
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
