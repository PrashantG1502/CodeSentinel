import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { JobStatus, TestOutcome } from '../../domain/verification.ts';
import { JobStatusBadge } from './JobStatusBadge.tsx';
import { TestOutcomeBadge } from './TestOutcomeBadge.tsx';

describe('JobStatusBadge and TestOutcomeBadge', () => {
  it('renders all job_status variants with explicit job execution labels', () => {
    const statuses: Array<[JobStatus, string]> = [
      ['queued', 'Job: Queued'],
      ['claimed', 'Job: Claimed'],
      ['running', 'Job: Running'],
      ['completed', 'Job: Completed'],
      ['failed', 'Job: Failed'],
      ['cancelled', 'Job: Cancelled'],
      ['timed_out', 'Job: Timed out'],
    ];

    for (const [status, expectedLabel] of statuses) {
      const { unmount } = render(<JobStatusBadge status={status} />);
      expect(screen.getByText(expectedLabel)).toBeInTheDocument();
      unmount();
    }
  });

  it('renders all test_outcome variants and keeps unverified distinct from passed', () => {
    const outcomes: Array<[TestOutcome, string, string]> = [
      ['passed', 'Tests: Passed', 'cs-badge--success'],
      ['failed', 'Tests: Failed', 'cs-badge--error'],
      ['error', 'Tests: Error', 'cs-badge--error'],
      ['not_run', 'Tests: Not run', 'cs-badge--neutral'],
      ['unverified', 'Tests: Unverified', 'cs-badge--warning'],
    ];

    for (const [outcome, expectedLabel, expectedClass] of outcomes) {
      const { unmount } = render(<TestOutcomeBadge outcome={outcome} />);
      const textEl = screen.getByText(expectedLabel);
      expect(textEl.parentElement).toHaveClass(expectedClass);
      unmount();
    }
  });

  it('allows displaying a completed job alongside failed tests without conflating them', () => {
    render(
      <div>
        <JobStatusBadge status="completed" />
        <TestOutcomeBadge outcome="failed" />
      </div>,
    );

    expect(screen.getByLabelText('Job execution status: Completed')).toBeInTheDocument();
    expect(screen.getByLabelText('Test outcome: Failed')).toBeInTheDocument();
    expect(screen.getByTestId('job-status-badge')).toHaveTextContent('Job: Completed');
    expect(screen.getByTestId('test-outcome-badge')).toHaveTextContent('Tests: Failed');
  });

  it('supports check-level scope without the run-level Tests prefix', () => {
    render(<TestOutcomeBadge outcome="failed" scope="check" />);

    expect(screen.getByLabelText('Check outcome: Failed')).toBeInTheDocument();
    expect(screen.getByText('Failed')).toBeInTheDocument();
    expect(screen.queryByText('Tests: Failed')).not.toBeInTheDocument();
  });
});
