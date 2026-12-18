import { Unplug } from 'lucide-react';
import '../ui.css';

export interface DisconnectedStateProps {
  title?: string;
  description?: string;
  onRetry?: () => void;
  retryLabel?: string;
  retryDisabled?: boolean;
}

export function DisconnectedState({
  title = 'Local verification runner disconnected',
  description = 'No active local runner is connected to execute checks. Start the isolated runner or check backend connectivity.',
  onRetry,
  retryLabel = 'Recheck connection',
  retryDisabled = false,
}: DisconnectedStateProps) {
  const effectiveRetryLabel =
    retryDisabled && retryLabel === 'Recheck connection'
      ? 'Rechecking connection...'
      : retryLabel;

  return (
    <div className="cs-state-panel cs-state-panel--error" role="alert">
      <Unplug size={18} aria-hidden="true" className="cs-state-icon" />
      <div className="cs-state-content">
        <p className="cs-state-title">{title}</p>
        <p className="cs-state-description">{description}</p>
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
