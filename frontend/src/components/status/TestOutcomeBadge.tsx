import {
  AlertTriangle,
  CheckCircle2,
  CircleSlash,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import type { TestOutcome } from '../../domain/verification.ts';
import '../ui.css';

export interface TestOutcomeBadgeProps {
  outcome: TestOutcome;
  /** Distinguish run-level test outcome from individual executed check outcome. */
  scope?: 'run' | 'check';
}

interface OutcomeMeta {
  shortLabel: string;
  tone: 'success' | 'error' | 'warning' | 'neutral';
  icon: typeof CheckCircle2;
}

const TEST_OUTCOME_META: Record<TestOutcome, OutcomeMeta> = {
  passed: { shortLabel: 'Passed', tone: 'success', icon: CheckCircle2 },
  failed: { shortLabel: 'Failed', tone: 'error', icon: XCircle },
  error: { shortLabel: 'Error', tone: 'error', icon: AlertTriangle },
  not_run: { shortLabel: 'Not run', tone: 'neutral', icon: CircleSlash },
  unverified: { shortLabel: 'Unverified', tone: 'warning', icon: ShieldAlert },
};

export function TestOutcomeBadge({
  outcome,
  scope = 'run',
}: TestOutcomeBadgeProps) {
  const meta = TEST_OUTCOME_META[outcome];
  const Icon = meta.icon;
  const label = scope === 'run' ? `Tests: ${meta.shortLabel}` : meta.shortLabel;
  const ariaPrefix = scope === 'run' ? 'Test outcome' : 'Check outcome';

  return (
    <span
      className={`cs-badge cs-badge--${meta.tone}`}
      data-testid="test-outcome-badge"
      aria-label={`${ariaPrefix}: ${meta.shortLabel}`}
    >
      <Icon size={13} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
