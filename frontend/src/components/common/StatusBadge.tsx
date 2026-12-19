import type { FindingSeverity, JobStatus, TestOutcome } from "../../types/contracts";

function jobStatusTone(status: JobStatus): string {
  switch (status) {
    case "completed":
      return "badge-success";
    case "failed":
    case "timed_out":
      return "badge-error";
    case "cancelled":
      return "badge-warning";
    case "claimed":
    case "running":
      return "badge-info";
    case "queued":
    default:
      return "badge-neutral";
  }
}

function testOutcomeTone(outcome: TestOutcome): string {
  switch (outcome) {
    case "passed":
      return "badge-success";
    case "failed":
    case "error":
      return "badge-error";
    case "unverified":
      return "badge-warning";
    case "not_run":
    default:
      return "badge-neutral";
  }
}

function severityTone(severity: FindingSeverity): string {
  switch (severity) {
    case "critical":
    case "high":
      return "badge-error";
    case "medium":
      return "badge-warning";
    case "low":
      return "badge-info";
    case "info":
    default:
      return "badge-neutral";
  }
}

export function JobStatusBadge({ status }: { status: JobStatus }) {
  return (
    <span className={`badge ${jobStatusTone(status)}`} data-testid="job-status-badge">
      job: {status}
    </span>
  );
}

export function TestOutcomeBadge({ outcome }: { outcome: TestOutcome }) {
  return (
    <span
      className={`badge ${testOutcomeTone(outcome)}`}
      data-testid="test-outcome-badge"
    >
      tests: {outcome}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: FindingSeverity }) {
  return <span className={`badge ${severityTone(severity)}`}>{severity}</span>;
}
