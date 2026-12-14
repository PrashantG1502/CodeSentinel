import { useCallback } from 'react';
import { getRuntimeConfig } from '../api/config.ts';
import {
  defaultVerificationGateway,
  type VerificationGateway,
} from '../api/verificationGateway.ts';
import {
  isTerminalJobStatus,
  type VerificationRunDetail,
} from '../domain/verification.ts';
import { usePolling, type UsePollingResult } from './usePolling.ts';

export interface UseVerificationRunPollingOptions {
  runId: string | null | undefined;
  gateway?: VerificationGateway;
  intervalMs?: number;
  enabled?: boolean;
}

/**
 * Polls verification run details via the injected VerificationGateway and
 * automatically stops polling once the job reaches a terminal JobStatus.
 */
export function useVerificationRunPolling({
  runId,
  gateway = defaultVerificationGateway,
  intervalMs = getRuntimeConfig().pollIntervalMs,
  enabled = true,
}: UseVerificationRunPollingOptions): UsePollingResult<VerificationRunDetail> {
  const fetcher = useCallback(
    (signal: AbortSignal) => {
      if (!runId) {
        return Promise.reject(new Error('Verification run ID is required.'));
      }
      return gateway.getRunDetail(runId, signal);
    },
    [gateway, runId],
  );

  const shouldStop = useCallback(
    (detail: VerificationRunDetail) => isTerminalJobStatus(detail.jobStatus),
    [],
  );

  return usePolling<VerificationRunDetail>({
    pollKey: runId ? `run:${runId}` : null,
    fetcher,
    shouldStop,
    intervalMs,
    enabled: Boolean(runId) && enabled,
    stopOnError: true,
  });
}
