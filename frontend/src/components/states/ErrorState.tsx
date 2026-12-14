import { AlertCircle } from 'lucide-react';
import '../ui.css';

export interface ErrorStateProps {
  title?: string;
  description: string;
  onRetry?: () => void;
  retryLabel?: string;
}

export function ErrorState({
  title = 'Unable to load data',
  description,
  onRetry,
  retryLabel = 'Retry',
}: ErrorStateProps) {
  return (
    <div className="cs-state-panel cs-state-panel--error" role="alert">
      <AlertCircle size={18} aria-hidden="true" className="cs-state-icon" />
      <div className="cs-state-content">
        <p className="cs-state-title">{title}</p>
        <p className="cs-state-description">{description}</p>
        {onRetry && (
          <div className="cs-state-actions">
            <button type="button" className="cs-button" onClick={onRetry}>
              {retryLabel}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
