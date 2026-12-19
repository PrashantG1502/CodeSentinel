import { Sparkles } from 'lucide-react';
import type { AiExplanation } from '../../domain/verification.ts';
import { formatRunTimestamp } from '../../utils/formatters.ts';
import { sanitizeLogText } from '../../utils/safeText.ts';
import { EmptyState } from '../states/EmptyState.tsx';
import { ErrorState } from '../states/ErrorState.tsx';
import { LoadingState } from '../states/LoadingState.tsx';
import { UnverifiedState } from '../states/UnverifiedState.tsx';
import '../ui.css';

export type AiAnalysisAvailability = 'available' | 'pending' | 'unavailable' | 'empty';

export interface AiExplanationPanelProps {
  explanation?: AiExplanation | null;
  availability?: AiAnalysisAvailability;
  unavailableTitle?: string;
  unavailableDescription?: string;
  isLoading?: boolean;
  errorMessage?: string | null;
  onRetry?: () => void;
  headingLevel?: 'h2' | 'h3';
}

export function AiExplanationPanel({
  explanation,
  availability,
  unavailableTitle,
  unavailableDescription,
  isLoading = false,
  errorMessage,
  onRetry,
  headingLevel = 'h3',
}: AiExplanationPanelProps) {
  const effectiveAvailability: AiAnalysisAvailability =
    availability ?? (explanation ? 'available' : 'unavailable');

  const HeaderHeading = headingLevel;
  const SubHeading = headingLevel === 'h2' ? 'h3' : 'h4';

  return (
    <section className="cs-card" aria-label="AI Explanation">
      <div className="cs-card-header">
        <div className="cs-finding-title-group">
          <HeaderHeading className="cs-card-title">
            <Sparkles size={16} aria-hidden="true" />
            <span>AI Analysis</span>
          </HeaderHeading>
          <span className="cs-badge cs-badge--info">Advisory only</span>
        </div>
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
      ) : effectiveAvailability === 'pending' && !explanation ? (
        <LoadingState
          title={unavailableTitle ?? 'AI analysis pending'}
          description={
            unavailableDescription ??
            'Advisory AI explanation is pending completion of the verification job.'
          }
        />
      ) : effectiveAvailability === 'empty' && !explanation ? (
        <EmptyState
          title={unavailableTitle ?? 'No AI analysis returned'}
          description={
            unavailableDescription ??
            'The server-side AI service did not return analysis details for this verification run.'
          }
        />
      ) : !explanation ? (
        <UnverifiedState
          title={unavailableTitle ?? 'AI explanation not yet available'}
          description={
            unavailableDescription ??
            'No server-side AI analysis has been returned for this verification run.'
          }
        />
      ) : (
        <div className="cs-ai-sections">
          <div className="cs-advisory-note" role="note">
            Advisory AI analysis — treat suggestions as unverified guidance, separate from verified test outcomes and findings.
          </div>
          <div>
            <SubHeading className="cs-ai-block-title">Summary</SubHeading>
            <p className="cs-ai-body">{sanitizeLogText(explanation.summary)}</p>
          </div>
          {explanation.rootCause && (
            <div>
              <SubHeading className="cs-ai-block-title">Root Cause</SubHeading>
              <p className="cs-ai-body">{sanitizeLogText(explanation.rootCause)}</p>
            </div>
          )}
          {explanation.riskNotes && (
            <div>
              <SubHeading className="cs-ai-block-title">Risk Assessment</SubHeading>
              <p className="cs-ai-body">{sanitizeLogText(explanation.riskNotes)}</p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
