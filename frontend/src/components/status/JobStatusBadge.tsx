import {
  Ban,
  CheckCircle2,
  Clock,
  Loader2,
  PlayCircle,
  TimerOff,
  XCircle,
} from 'lucide-react';
import type { JobStatus } from '../../domain/verification.ts';
import '../ui.css';

export interface JobStatusBadgeProps {
  status: JobStatus;
}

interface BadgeMeta {
  label: string;
  tone: 'neutral' | 'info' | 'warning' | 'error';
  icon: typeof Clock;
  spin?: boolean;
}

const JOB_STATUS_META: Record<JobStatus, BadgeMeta> = {
  queued: { label: 'Job: Queued', tone: 'neutral', icon: Clock },
  claimed: { label: 'Job: Claimed', tone: 'info', icon: PlayCircle },
  running: { label: 'Job: Running', tone: 'info', icon: Loader2, spin: true },
  completed: { label: 'Job: Completed', tone: 'neutral', icon: CheckCircle2 },
  failed: { label: 'Job: Failed', tone: 'error', icon: XCircle },
  cancelled: { label: 'Job: Cancelled', tone: 'neutral', icon: Ban },
  timed_out: { label: 'Job: Timed out', tone: 'warning', icon: TimerOff },
};

export function JobStatusBadge({ status }: JobStatusBadgeProps) {
  const meta = JOB_STATUS_META[status];
  const Icon = meta.icon;

  return (
    <span
      className={`cs-badge cs-badge--${meta.tone}`}
      data-testid="job-status-badge"
      aria-label={`Job execution status: ${meta.label.replace(/^Job:\s*/, '')}`}
    >
      <Icon
        size={13}
        aria-hidden="true"
        className={meta.spin ? 'cs-spinner' : undefined}
      />
      <span>{meta.label}</span>
    </span>
  );
}
