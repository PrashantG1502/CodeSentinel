import type {
  BackendHealthStatus,
  CreateVerificationInput,
  RepositoryTarget,
  VerificationRunDetail,
  VerificationRunSummary,
} from '../domain/verification.ts';
import { ApiError } from './errors.ts';

/**
 * Frontend-to-backend integration boundary.
 *
 * PENDING MEMBER 1 CONFIRMATION:
 * Concrete HTTP paths, request DTOs, and response DTOs are intentionally NOT
 * hardcoded here. Once Member 1 finalizes the FastAPI contract, a concrete
 * HTTP adapter implementing `VerificationGateway` will map backend DTOs into
 * the frontend domain models.
 */
export interface VerificationGateway {
  readonly contractStatus: 'pending_member_1' | 'confirmed' | 'demo_mock';

  checkHealth(signal?: AbortSignal): Promise<BackendHealthStatus>;
  listTargets(signal?: AbortSignal): Promise<RepositoryTarget[]>;
  listRuns(signal?: AbortSignal): Promise<VerificationRunSummary[]>;
  getRunDetail(runId: string, signal?: AbortSignal): Promise<VerificationRunDetail>;
  createRun(input: CreateVerificationInput, signal?: AbortSignal): Promise<VerificationRunSummary>;
}

function unconfiguredError(operation: string): ApiError {
  return new ApiError({
    kind: 'unconfigured_endpoint',
    code: 'CONTRACT_PENDING_MEMBER_1',
    message: `Cannot ${operation}: backend API contract is pending Member 1's confirmation.`,
  });
}

/**
 * Honest default gateway used while Member 1's FastAPI endpoints are not yet finalized.
 * Never fabricates success responses.
 */
export class PendingContractVerificationGateway implements VerificationGateway {
  readonly contractStatus = 'pending_member_1' as const;

  async checkHealth(): Promise<BackendHealthStatus> {
    throw unconfiguredError('check backend health');
  }

  async listTargets(): Promise<RepositoryTarget[]> {
    throw unconfiguredError('load repositories or fixtures');
  }

  async listRuns(): Promise<VerificationRunSummary[]> {
    throw unconfiguredError('load verification runs');
  }

  async getRunDetail(): Promise<VerificationRunDetail> {
    throw unconfiguredError('load verification details');
  }

  async createRun(): Promise<VerificationRunSummary> {
    throw unconfiguredError('start a verification run');
  }
}

export const defaultVerificationGateway: VerificationGateway =
  new PendingContractVerificationGateway();
