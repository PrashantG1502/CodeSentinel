import { Loader2 } from 'lucide-react';
import '../ui.css';

export interface LoadingStateProps {
  title?: string;
  description?: string;
}

export function LoadingState({
  title = 'Loading verification data',
  description = 'Fetching current status from the CodeSentinel backend.',
}: LoadingStateProps) {
  return (
    <div
      className="cs-state-panel cs-state-panel--neutral"
      role="status"
      aria-live="polite"
    >
      <Loader2 size={18} aria-hidden="true" className="cs-state-icon cs-spinner" />
      <div className="cs-state-content">
        <p className="cs-state-title">{title}</p>
        {description && <p className="cs-state-description">{description}</p>}
      </div>
    </div>
  );
}
