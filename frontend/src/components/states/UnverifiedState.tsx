import { ShieldAlert } from 'lucide-react';
import '../ui.css';

export interface UnverifiedStateProps {
  title?: string;
  description?: string;
}

export function UnverifiedState({
  title = 'Verification outcome is unverified',
  description = 'This run has not produced a verified passing test outcome and must not be treated as passing.',
}: UnverifiedStateProps) {
  return (
    <div className="cs-state-panel cs-state-panel--warning" role="status">
      <ShieldAlert size={18} aria-hidden="true" className="cs-state-icon" />
      <div className="cs-state-content">
        <p className="cs-state-title">{title}</p>
        {description && <p className="cs-state-description">{description}</p>}
      </div>
    </div>
  );
}
