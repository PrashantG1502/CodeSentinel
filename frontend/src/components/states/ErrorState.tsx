import { AlertCircle } from 'lucide-react';
import type { ApiErrorDetail } from '../../api/errors.ts';
import '../ui.css';

export interface ErrorStateProps {
  title?: string;
  description: string;
  code?: string;
  requestId?: string;
  details?: ApiErrorDetail[];
  onRetry?: () => void;
  retryLabel?: string;
  retryDisabled?: boolean;
}

export function ErrorState({
  title = 'Unable to load data',
  description,
  code,
  requestId,
  details,
  onRetry,
  retryLabel = 'Retry',
  retryDisabled = false,
}: ErrorStateProps) {
  const effectiveRetryLabel =
    retryDisabled && retryLabel === 'Retry' ? 'Retrying...' : retryLabel;

  return (
    <div className="cs-state-panel cs-state-panel--error" role="alert">
      <AlertCircle size={18} aria-hidden="true" className="cs-state-icon" />
      <div className="cs-state-content">
        <p className="cs-state-title">
          {code ? `${title} (${code})` : title}
        </p>
        <p className="cs-state-description">{description}</p>
        {details && details.length > 0 && (
          <ul className="cs-error-details">
            {details.map((item, idx) => (
              <li key={`${item.field ?? 'field'}-${idx}`}>
                {item.field ? <span className="cs-mono">{item.field}: </span> : null}
                {item.issue ?? 'Invalid value'}
              </li>
            ))}
          </ul>
        )}
        {requestId && (
          <p className="cs-state-meta cs-mono">Request ID: {requestId}</p>
        )}
        {onRetry && (
          <div className="cs-state-actions">
            <button
              type="button"
              className="cs-button"
              onClick={retryDisabled ? undefined : onRetry}
              disabled={retryDisabled}
              aria-busy={retryDisabled || undefined}
            >
              {effectiveRetryLabel}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
