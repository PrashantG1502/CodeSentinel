import { describe, expect, it } from 'vitest';
import {
  isTerminalJobStatus,
  isVerificationPassing,
  type JobStatus,
  type TestOutcome,
} from './verification.ts';

describe('verification domain helpers', () => {
  it('identifies terminal vs non-terminal job statuses', () => {
    const nonTerminal: JobStatus[] = ['queued', 'claimed', 'running'];
    const terminal: JobStatus[] = ['completed', 'failed', 'cancelled', 'timed_out'];

    for (const status of nonTerminal) {
      expect(isTerminalJobStatus(status)).toBe(false);
    }

    for (const status of terminal) {
      expect(isTerminalJobStatus(status)).toBe(true);
    }
  });

  it('keeps job status and test outcome strictly separate', () => {
    expect(isVerificationPassing('completed', 'passed')).toBe(true);

    const failingOutcomes: TestOutcome[] = ['failed', 'error', 'not_run', 'unverified'];
    for (const outcome of failingOutcomes) {
      expect(isVerificationPassing('completed', outcome)).toBe(false);
    }

    expect(isVerificationPassing('running', 'passed')).toBe(false);
    expect(isVerificationPassing('failed', 'passed')).toBe(false);
    expect(isVerificationPassing('timed_out', 'unverified')).toBe(false);
  });
});
