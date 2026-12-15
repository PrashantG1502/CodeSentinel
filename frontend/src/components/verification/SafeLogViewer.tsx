import { Terminal } from 'lucide-react';
import type { BoundedLogOutput } from '../../domain/verification.ts';
import { boundLogOutput } from '../../utils/safeText.ts';
import { EmptyState } from '../states/EmptyState.tsx';
import '../ui.css';

export interface SafeLogViewerProps {
  logs?: BoundedLogOutput | null;
  rawText?: string | null;
  title?: string;
  maxLines?: number;
  maxChars?: number;
}

/**
 * Renders runner output strictly as plain text inside <pre><code>.
 * Never interprets HTML or executes embedded markup.
 */
export function SafeLogViewer({
  logs,
  rawText,
  title = 'Execution Logs',
  maxLines,
  maxChars,
}: SafeLogViewerProps) {
  const sourceText = logs ? logs.text : (rawText ?? '');
  const bounded = boundLogOutput(sourceText, maxLines, maxChars);
  const isTruncated = Boolean(logs?.truncated || bounded.truncated);

  return (
    <section className="cs-card" aria-label={title}>
      <div className="cs-card-header">
        <h2 className="cs-card-title">
          <Terminal size={16} aria-hidden="true" />
          <span>{title}</span>
        </h2>
        <span className="cs-card-meta cs-mono">
          {bounded.lineCount} {bounded.lineCount === 1 ? 'line' : 'lines'}
        </span>
      </div>

      {isTruncated && (
        <div className="cs-log-notice" role="status">
          Log output is bounded to the most recent {bounded.maxLinesApplied} lines for safe display.
        </div>
      )}

      {bounded.text.length === 0 ? (
        <EmptyState
          title="No log output available"
          description="Runner output has not been emitted yet or no logs were captured for this run."
        />
      ) : (
        <pre className="cs-log-pre" tabIndex={0} aria-label={`${title} output`}>
          <code>{bounded.text}</code>
        </pre>
      )}
    </section>
  );
}
