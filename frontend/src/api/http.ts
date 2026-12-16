import { getRuntimeConfig } from './config.ts';
import { ApiError, type ApiErrorDetail } from './errors.ts';

export interface RequestJsonOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  timeoutMs?: number;
  baseUrl?: string;
  fetchImpl?: typeof fetch;
}

function joinUrl(baseUrl: string, path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  const normalizedBase = baseUrl === '/' ? '' : baseUrl.replace(/\/+$/, '');
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  // In Vite proxy mode (VITE_API_BASE_URL="/api"), avoid double-prefixing /api/* or /health
  if (
    normalizedBase === '/api' &&
    (normalizedPath === '/api' ||
      normalizedPath.startsWith('/api/') ||
      normalizedPath === '/health')
  ) {
    return normalizedPath;
  }
  return `${normalizedBase}${normalizedPath}`;
}

function extractBackendErrorDetails(payload: unknown): {
  message?: string;
  code?: string;
  requestId?: string;
  details?: ApiErrorDetail[];
} {
  if (!payload || typeof payload !== 'object') {
    return {};
  }

  const record = payload as Record<string, unknown>;
  const nestedError =
    record.error && typeof record.error === 'object'
      ? (record.error as Record<string, unknown>)
      : null;

  const message =
    (nestedError && typeof nestedError.message === 'string' && nestedError.message) ||
    (typeof record.detail === 'string' && record.detail) ||
    (typeof record.message === 'string' && record.message) ||
    undefined;

  const code =
    (nestedError && typeof nestedError.code === 'string' && nestedError.code) ||
    (typeof record.code === 'string' && record.code) ||
    undefined;

  const requestId =
    (nestedError && typeof nestedError.request_id === 'string' && nestedError.request_id) ||
    (typeof record.request_id === 'string' && record.request_id) ||
    undefined;

  const rawDetails = nestedError?.details;
  const details: ApiErrorDetail[] | undefined = Array.isArray(rawDetails)
    ? rawDetails
        .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object')
        .map((item) => ({
          field: typeof item.field === 'string' ? item.field : undefined,
          issue: typeof item.issue === 'string' ? item.issue : undefined,
          type: typeof item.type === 'string' ? item.type : undefined,
        }))
    : undefined;

  return { message, code, requestId, details };
}

/**
 * Reusable JSON HTTP transport with explicit timeout, AbortSignal forwarding,
 * and honest classification of network/HTTP/parse failures.
 */
export async function requestJson<TResponse>(
  path: string,
  options: RequestJsonOptions = {},
): Promise<TResponse> {
  const runtime = getRuntimeConfig();
  const baseUrl = options.baseUrl ?? runtime.apiBaseUrl;
  const timeoutMs = options.timeoutMs ?? runtime.requestTimeoutMs;
  const fetchFn = options.fetchImpl ?? fetch;
  const url = joinUrl(baseUrl, path);

  const controller = new AbortController();
  let timedOut = false;

  const onCallerAbort = () => {
    controller.abort();
  };

  if (options.signal) {
    if (options.signal.aborted) {
      throw new ApiError({
        kind: 'aborted',
        message: 'Request was aborted before dispatch.',
      });
    }
    options.signal.addEventListener('abort', onCallerAbort, { once: true });
  }

  const timeoutHandle =
    timeoutMs > 0
      ? setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, timeoutMs)
      : undefined;

  try {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...options.headers,
    };

    let serializedBody: string | undefined;
    if (options.body !== undefined) {
      headers['Content-Type'] = headers['Content-Type'] ?? 'application/json';
      serializedBody = JSON.stringify(options.body);
    }

    const response = await fetchFn(url, {
      method: options.method ?? 'GET',
      headers,
      body: serializedBody,
      signal: controller.signal,
    });

    const rawText = await response.text();
    let parsedJson: unknown = undefined;

    if (rawText.trim().length > 0) {
      try {
        parsedJson = JSON.parse(rawText);
      } catch (parseError) {
        if (response.ok) {
          throw new ApiError({
            kind: 'invalid_response',
            statusCode: response.status,
            message: 'Backend returned malformed JSON.',
            cause: parseError,
          });
        }
      }
    }

    if (!response.ok) {
      const details = extractBackendErrorDetails(parsedJson);
      throw new ApiError({
        kind: 'http_error',
        statusCode: response.status,
        code: details.code,
        requestId: details.requestId,
        details: details.details,
        message: details.message ?? (response.statusText || 'Request failed'),
      });
    }

    return parsedJson as TResponse;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }

    if (timedOut) {
      throw new ApiError({
        kind: 'timeout',
        message: `Backend request timed out after ${timeoutMs}ms.`,
        cause: error,
      });
    }

    if (options.signal?.aborted || (error instanceof DOMException && error.name === 'AbortError')) {
      throw new ApiError({
        kind: 'aborted',
        message: 'Request was cancelled.',
        cause: error,
      });
    }

    throw new ApiError({
      kind: 'network_unavailable',
      message: 'Unable to reach the CodeSentinel backend API.',
      cause: error,
    });
  } finally {
    if (timeoutHandle !== undefined) {
      clearTimeout(timeoutHandle);
    }
    options.signal?.removeEventListener('abort', onCallerAbort);
  }
}
