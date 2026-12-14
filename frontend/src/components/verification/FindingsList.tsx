import { FileWarning } from 'lucide-react';
import type {
  FindingSeverity,
  VerificationFinding,
} from '../../domain/verification.ts';
import { EmptyState } from '../states/EmptyState.tsx';
import '../ui.css';

export interface FindingsListProps {
  findings: VerificationFinding[];
  title?: string;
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
  return (
    <section className="cs-card" aria-label={title}>
      <div className="cs-card-header">
        <h2 className="cs-card-title">
          <FileWarning size={16} aria-hidden="true" />
          <span>{title}</span>
        </h2>
        <span className="cs-card-meta cs-mono">
          {findings.length} {findings.length === 1 ? 'finding' : 'findings'}
        </span>
      </div>

      {findings.length === 0 ? (
        <EmptyState
          title="No findings reported"
          description="No issues were flagged in the current verification results."
        />
      ) : (
        <ul className="cs-findings-list">
          {findings.map((finding) => (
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
                </div>
                <span className="cs-finding-location">
                  {formatLocation(finding)}
                </span>
              </div>

              <p className="cs-finding-message">{finding.message}</p>

              {finding.snippet && (
                <pre className="cs-finding-snippet">
                  <code>{finding.snippet}</code>
                </pre>
              )}

              {finding.suggestion && (
                <p className="cs-finding-suggestion">
                  <strong>Suggested action:</strong> {finding.suggestion}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
