import type { TestCounts as TestCountsData } from '../../domain/verification.ts';
import { formatDurationMs } from '../../utils/formatters.ts';
import '../ui.css';

export interface TestCountsProps {
  counts?: TestCountsData | null;
  durationMs?: number | null;
}

export function TestCounts({ counts, durationMs }: TestCountsProps) {
  const passed = counts ? String(counts.passed) : '—';
  const failed = counts ? String(counts.failed) : '—';
  const thirdLabel = counts?.error !== undefined && counts.skipped === undefined ? 'Error' : 'Skipped';
  const thirdValue = counts
    ? counts.error !== undefined && counts.skipped === undefined
      ? String(counts.error)
      : counts.skipped !== undefined
        ? String(counts.skipped)
        : '—'
    : '—';
  const total = counts ? String(counts.total) : '—';

  return (
    <dl className="cs-counts" aria-label="Test counts and duration">
      <div className="cs-count-item">
        <dt className="cs-count-label">Passed</dt>
        <dd className="cs-count-value cs-count-value--passed">{passed}</dd>
      </div>
      <div className="cs-count-item">
        <dt className="cs-count-label">Failed</dt>
        <dd className="cs-count-value cs-count-value--failed">{failed}</dd>
      </div>
      <div className="cs-count-item">
        <dt className="cs-count-label">{thirdLabel}</dt>
        <dd className="cs-count-value">{thirdValue}</dd>
      </div>
      <div className="cs-count-item">
        <dt className="cs-count-label">Total</dt>
        <dd className="cs-count-value">{total}</dd>
      </div>
      {durationMs !== undefined && (
        <div className="cs-count-item">
          <dt className="cs-count-label">Duration</dt>
          <dd className="cs-count-value">{formatDurationMs(durationMs)}</dd>
        </div>
      )}
    </dl>
  );
}
