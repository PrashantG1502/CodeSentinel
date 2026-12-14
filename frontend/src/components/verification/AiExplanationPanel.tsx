import { Sparkles } from 'lucide-react';
import type { AiExplanation } from '../../domain/verification.ts';
import { formatRunTimestamp } from '../../utils/formatters.ts';
import { ErrorState } from '../states/ErrorState.tsx';
import { LoadingState } from '../states/LoadingState.tsx';
import { UnverifiedState } from '../states/UnverifiedState.tsx';
import '../ui.css';

export interface AiExplanationPanelProps {
  explanation?: AiExplanation | null;
  isLoading?: boolean;
  errorMessage?: string | null;
  onRetry?: () => void;
}

export function AiExplanationPanel({
  explanation,
  isLoading = false,
  errorMessage,
  onRetry,
}: AiExplanationPanelProps) {
  return (
    <section className="cs-card" aria-label="AI Explanation">
      <div className="cs-card-header">
        <h2 className="cs-card-title">
          <Sparkles size={16} aria-hidden="true" />
          <span>AI Analysis</span>
        </h2>
        {explanation?.generatedAt && (
          <span className="cs-card-meta cs-mono">
            Generated {formatRunTimestamp(explanation.generatedAt)}
          </span>
        )}
      </div>

      {isLoading ? (
        <LoadingState
          title="Loading AI analysis"
          description="Waiting for backend-generated explanation."
        />
      ) : errorMessage ? (
        <ErrorState
          title="AI explanation unavailable"
          description={errorMessage}
          onRetry={onRetry}
        />
      ) : !explanation ? (
        <UnverifiedState
          title="AI explanation not yet available"
          description="No server-side AI analysis has been returned for this verification run."
        />
      ) : (
        <div className="cs-ai-sections">
          <div>
            <h3 className="cs-ai-block-title">Summary</h3>
            <p className="cs-ai-body">{explanation.summary}</p>
          </div>
          {explanation.rootCause && (
            <div>
              <h3 className="cs-ai-block-title">Root Cause</h3>
              <p className="cs-ai-body">{explanation.rootCause}</p>
            </div>
          )}
          {explanation.riskNotes && (
            <div>
              <h3 className="cs-ai-block-title">Risk Assessment</h3>
              <p className="cs-ai-body">{explanation.riskNotes}</p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
