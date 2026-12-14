import type { ReactNode } from 'react';
import { Inbox } from 'lucide-react';
import '../ui.css';

export interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="cs-state-panel cs-state-panel--neutral">
      <Inbox size={18} aria-hidden="true" className="cs-state-icon" />
      <div className="cs-state-content">
        <p className="cs-state-title">{title}</p>
        {description && <p className="cs-state-description">{description}</p>}
        {action && <div className="cs-state-actions">{action}</div>}
      </div>
    </div>
  );
}
