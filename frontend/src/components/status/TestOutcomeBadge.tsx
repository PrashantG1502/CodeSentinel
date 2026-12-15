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
}

interface OutcomeMeta {
  label: string;
  tone: 'success' | 'error' | 'warning' | 'neutral';
  icon: typeof CheckCircle2;
}

const TEST_OUTCOME_META: Record<TestOutcome, OutcomeMeta> = {
  passed: { label: 'Tests: Passed', tone: 'success', icon: CheckCircle2 },
  failed: { label: 'Tests: Failed', tone: 'error', icon: XCircle },
  error: { label: 'Tests: Error', tone: 'error', icon: AlertTriangle },
  not_run: { label: 'Tests: Not run', tone: 'neutral', icon: CircleSlash },
  unverified: { label: 'Tests: Unverified', tone: 'warning', icon: ShieldAlert },
};

export function TestOutcomeBadge({ outcome }: TestOutcomeBadgeProps) {
  const meta = TEST_OUTCOME_META[outcome];
  const Icon = meta.icon;

  return (
    <span
      className={`cs-badge cs-badge--${meta.tone}`}
      aria-label={`Test outcome: ${meta.label.replace(/^Tests:\s*/, '')}`}
    >
      <Icon size={13} aria-hidden="true" />
      <span>{meta.label}</span>
    </span>
  );
}
