import { Terminal } from 'lucide-react';
import type { BoundedLogOutput } from '../../domain/verification.ts';
import { boundLogOutput, sanitizeLogText } from '../../utils/safeText.ts';
import { EmptyState } from '../states/EmptyState.tsx';
import '../ui.css';

export interface SafeLogViewerProps {
  logs?: BoundedLogOutput | null;
  rawText?: string | null;
  title?: string;
  maxLines?: number;
  maxChars?: number;
  headingLevel?: 'h2' | 'h3';
}

/**
 * Renders runner output strictly as plain text inside <pre><code>.
 * Sanitizes untrusted control/ANSI sequences and never interprets HTML.
 */
export function SafeLogViewer({
  logs,
  rawText,
  title = 'Execution Logs',
  maxLines,
  maxChars,
  headingLevel = 'h3',
}: SafeLogViewerProps) {
  const sourceText = logs ? logs.text : (rawText ?? '');
  const sanitized = sanitizeLogText(sourceText);
  const bounded = boundLogOutput(sanitized, maxLines, maxChars);
  const isTruncated = Boolean(logs?.truncated || bounded.truncated);
  const HeadingTag = headingLevel;

  return (
    <section className="cs-card" aria-label={title}>
      <div className="cs-card-header">
        <HeadingTag className="cs-card-title">
          <Terminal size={16} aria-hidden="true" />
          <span>{title}</span>
        </HeadingTag>
        <span className="cs-card-meta cs-mono">
          {bounded.lineCount} {bounded.lineCount === 1 ? 'line' : 'lines'}
        </span>
      </div>

      {isTruncated && (
        <div className="cs-log-notice" role="status">
          {logs?.truncated
            ? `Backend logs truncated at size limit — output is bounded to the most recent ${bounded.maxLinesApplied} lines for safe display.`
            : `Log output is bounded to the most recent ${bounded.maxLinesApplied} lines for safe display.`}
        </div>
      )}

      {bounded.text.trim().length === 0 ? (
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
