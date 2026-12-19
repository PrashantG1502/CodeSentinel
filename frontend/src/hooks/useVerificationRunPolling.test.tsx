import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api/errors.ts';
import type { VerificationGateway } from '../api/verificationGateway.ts';
import type { VerificationRunDetail } from '../domain/verification.ts';
import { useVerificationRunPolling } from './useVerificationRunPolling.ts';

function makeRunDetail(
  overrides: Partial<VerificationRunDetail> = {},
): VerificationRunDetail {
  return {
    id: 'run-1',
    targetId: 'repo-1',
    targetName: 'sample-repo',
    pinnedCommitSha: 'abcdef1234567',
    createdAt: '2026-12-15T00:00:00Z',
    jobStatus: 'running',
    testOutcome: 'not_run',
    findings: [],
    ...overrides,
  };
}

function createMockGateway(
  getRunDetail: VerificationGateway['getRunDetail'],
): VerificationGateway {
  return {
    contractStatus: 'confirmed',
    checkHealth: vi.fn(),
    listTargets: vi.fn(),
    listRuns: vi.fn(),
    getRunDetail,
    createRun: vi.fn(),
  };
}

describe('useVerificationRunPolling', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('polls during non-terminal job states and stops on terminal state even when tests failed', async () => {
    const getRunDetail = vi
      .fn<VerificationGateway['getRunDetail']>()
      .mockResolvedValueOnce(makeRunDetail({ jobStatus: 'queued', testOutcome: 'not_run' }))
      .mockResolvedValueOnce(makeRunDetail({ jobStatus: 'running', testOutcome: 'not_run' }))
      .mockResolvedValueOnce(
        makeRunDetail({
          jobStatus: 'completed',
          testOutcome: 'failed',
          counts: { passed: 4, failed: 1, skipped: 0, total: 5 },
          durationMs: 2400,
        }),
      );

    const gateway = createMockGateway(getRunDetail);

    const { result } = renderHook(() =>
      useVerificationRunPolling({
        runId: 'run-1',
        gateway,
        intervalMs: 1000,
      }),
    );

    await act(async () => {
      await Promise.resolve();
    });
    expect(getRunDetail).toHaveBeenCalledTimes(1);
    expect(result.current.data?.jobStatus).toBe('queued');
    expect(result.current.isPolling).toBe(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(getRunDetail).toHaveBeenCalledTimes(2);
    expect(result.current.data?.jobStatus).toBe('running');
    expect(result.current.isPolling).toBe(true);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(getRunDetail).toHaveBeenCalledTimes(3);
    expect(result.current.data?.jobStatus).toBe('completed');
    expect(result.current.data?.testOutcome).toBe('failed');
    expect(result.current.isPolling).toBe(false);

    // Advance well past the interval to prove polling stopped
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(getRunDetail).toHaveBeenCalledTimes(3);
  });

  it('surfaces honest errors without fabricating success and allows manual refresh', async () => {
    const getRunDetail = vi
      .fn<VerificationGateway['getRunDetail']>()
      .mockRejectedValueOnce(
        new ApiError({
          kind: 'network_unavailable',
          message: 'Backend unreachable',
        }),
      )
      .mockResolvedValueOnce(
        makeRunDetail({
          jobStatus: 'completed',
          testOutcome: 'passed',
        }),
      );

    const gateway = createMockGateway(getRunDetail);

    const { result } = renderHook(() =>
      useVerificationRunPolling({
        runId: 'run-1',
        gateway,
        intervalMs: 1000,
      }),
    );

    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.viewState).toBe('error');
    expect(result.current.data).toBeNull();
    expect(result.current.errorMessage).toContain('Backend API is unavailable');
    expect(result.current.isPolling).toBe(false);

    await act(async () => {
      result.current.refresh();
      await Promise.resolve();
    });

    expect(result.current.viewState).toBe('ready');
    expect(result.current.data?.testOutcome).toBe('passed');
  });

  it('aborts in-flight requests and stops timers on unmount', async () => {
    let capturedSignal: AbortSignal | undefined;
    const getRunDetail = vi.fn<VerificationGateway['getRunDetail']>((_id, signal) => {
      capturedSignal = signal;
      return new Promise(() => {});
    });

    const gateway = createMockGateway(getRunDetail);

    const { unmount } = renderHook(() =>
      useVerificationRunPolling({
        runId: 'run-1',
        gateway,
        intervalMs: 1000,
      }),
    );

    expect(capturedSignal?.aborted).toBe(false);
    unmount();
    expect(capturedSignal?.aborted).toBe(true);
  });

  it('aborts prior run request and clears stale data when runId changes on navigation', async () => {
    let firstSignal: AbortSignal | undefined;
    const getRunDetail = vi.fn<VerificationGateway['getRunDetail']>((id, signal) => {
      if (id === 'run-1') {
        firstSignal = signal;
        return new Promise((_resolve, reject) => {
          signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'));
          });
        });
      }
      return Promise.resolve(
        makeRunDetail({
          id,
          jobStatus: 'completed',
          testOutcome: 'passed',
        }),
      );
    });

    const gateway = createMockGateway(getRunDetail);

    const { result, rerender } = renderHook(
      ({ runId }: { runId: string }) =>
        useVerificationRunPolling({ runId, gateway, intervalMs: 1000 }),
      { initialProps: { runId: 'run-1' } },
    );

    expect(firstSignal?.aborted).toBe(false);
    rerender({ runId: 'run-2' });

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(firstSignal?.aborted).toBe(true);
    expect(result.current.error).toBeNull();
    expect(result.current.data?.id).toBe('run-2');
    expect(result.current.isPolling).toBe(false);
  });
});
