import { CodeSentinelApiError } from './client.ts';

export type ApiErrorKind =
  | 'network_unavailable'
  | 'timeout'
  | 'http_error'
  | 'invalid_response'
  | 'aborted'
  | 'unconfigured_endpoint';

export interface ApiErrorDetail {
  field?: string;
  issue?: string;
  type?: string;
}

export interface ApiErrorOptions {
  kind: ApiErrorKind;
  message: string;
  statusCode?: number;
  code?: string;
  requestId?: string;
  details?: ApiErrorDetail[];
  cause?: unknown;
}

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly statusCode?: number;
  readonly code?: string;
  readonly requestId?: string;
  readonly details: ApiErrorDetail[];

  constructor(options: ApiErrorOptions) {
    super(options.message, { cause: options.cause });
    this.name = 'ApiError';
    this.kind = options.kind;
    this.statusCode = options.statusCode;
    this.code = options.code;
    this.requestId = options.requestId;
    this.details = options.details ?? [];
  }
}

export type NormalizedApiError = ApiError | CodeSentinelApiError;

export function isApiError(error: unknown): error is NormalizedApiError {
  return error instanceof ApiError || error instanceof CodeSentinelApiError;
}

/**
 * Converts unknown errors into honest, user-facing diagnostic messages without
 * fabricating success or exposing raw internal stack traces.
 */
export function formatApiErrorMessage(error: unknown): string {
  if (isApiError(error)) {
    switch (error.kind) {
      case 'network_unavailable':
        return 'Backend API is unavailable. Check that the backend server is running and reachable.';
      case 'timeout':
        return 'The request to the backend API timed out. Please retry.';
      case 'unconfigured_endpoint':
        return error.message;
      case 'http_error': {
        const baseMessage = error.statusCode
          ? `Backend returned HTTP ${error.statusCode}: ${error.message}`
          : error.message;
        if (
          error.statusCode === 429 &&
          error instanceof CodeSentinelApiError &&
          error.retryAfterSeconds !== undefined
        ) {
          return `${baseMessage} Retry after ${error.retryAfterSeconds}s.`;
        }
        return baseMessage;
      }
      case 'invalid_response':
        return 'Backend returned an unexpected response format.';
      case 'aborted':
        return 'Request was cancelled.';
    }
  }

  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }

  return 'An unexpected error occurred while communicating with the backend.';
}
