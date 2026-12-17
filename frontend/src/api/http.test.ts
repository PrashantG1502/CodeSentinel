import { describe, expect, it, vi } from 'vitest';
import { getRuntimeConfig } from './config.ts';
import { ApiError, formatApiErrorMessage } from './errors.ts';
import { requestJson } from './http.ts';
import { PendingContractVerificationGateway } from './verificationGateway.ts';

describe('runtime config', () => {
  it('reads non-secret VITE_* defaults safely', () => {
    const cfg = getRuntimeConfig({});
    expect(cfg.apiBaseUrl).toBe('/api');
    expect(cfg.pollIntervalMs).toBe(2500);
    expect(cfg.demoModeEnabled).toBe(false);
  });

  it('enforces minimum polling interval and parses demo mode flag', () => {
    const cfg = getRuntimeConfig({
      VITE_API_BASE_URL: 'http://localhost:8000/api/',
      VITE_POLL_INTERVAL_MS: '200',
      VITE_DEMO_MODE: 'true',
    });

    expect(cfg.apiBaseUrl).toBe('http://localhost:8000/api');
    expect(cfg.pollIntervalMs).toBe(2500);
    expect(cfg.demoModeEnabled).toBe(true);
  });
});

describe('requestJson', () => {
  it('parses successful JSON responses', async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    const result = await requestJson<{ ok: boolean }>('/health', {
      baseUrl: 'http://localhost:3001/api',
      fetchImpl: mockFetch,
    });

    expect(result).toEqual({ ok: true });
    expect(mockFetch).toHaveBeenCalledWith(
      'http://localhost:3001/api/health',
      expect.objectContaining({ method: 'GET' }),
    );
  });

  it('throws structured http_error on non-2xx responses', async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: 'RUNNER_DISCONNECTED',
            message: 'No local runner available',
            request_id: 'req_42',
          },
        }),
        { status: 503, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    await expect(
      requestJson('/health', { fetchImpl: mockFetch }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      kind: 'http_error',
      statusCode: 503,
      code: 'RUNNER_DISCONNECTED',
      requestId: 'req_42',
      message: 'No local runner available',
    });
  });

  it('avoids double-prefixing /health and /api/* when baseUrl is /api', async () => {
    const mockFetch = vi.fn().mockImplementation(async () =>
      new Response(JSON.stringify({ ok: true }), { status: 200 }),
    );

    await requestJson('/health', { baseUrl: '/api', fetchImpl: mockFetch });
    await requestJson('/api/v1/runs', { baseUrl: '/api', fetchImpl: mockFetch });

    expect(mockFetch).toHaveBeenNthCalledWith(1, '/health', expect.any(Object));
    expect(mockFetch).toHaveBeenNthCalledWith(2, '/api/v1/runs', expect.any(Object));
  });

  it('classifies network failures honestly as network_unavailable', async () => {
    const mockFetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));

    try {
      await requestJson('/health', { fetchImpl: mockFetch });
      expect.unreachable('Expected ApiError');
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect((error as ApiError).kind).toBe('network_unavailable');
      expect(formatApiErrorMessage(error)).toContain('Backend API is unavailable');
    }
  });

  it('classifies malformed 200 JSON as invalid_response', async () => {
    const mockFetch = vi.fn().mockResolvedValue(
      new Response('not-json', { status: 200 }),
    );

    await expect(
      requestJson('/health', { fetchImpl: mockFetch }),
    ).rejects.toMatchObject({
      kind: 'invalid_response',
      statusCode: 200,
    });
  });

  it('aborts when timeoutMs elapses', async () => {
    const mockFetch = vi.fn((_input: RequestInfo | URL, init?: RequestInit) => {
      return new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new DOMException('Aborted', 'AbortError'));
        });
      });
    });

    await expect(
      requestJson('/slow', { timeoutMs: 10, fetchImpl: mockFetch }),
    ).rejects.toMatchObject({
      kind: 'timeout',
    });
  });
});

describe('PendingContractVerificationGateway', () => {
  it('rejects honestly rather than fabricating responses before Member 1 confirms endpoints', async () => {
    const gateway = new PendingContractVerificationGateway();
    expect(gateway.contractStatus).toBe('pending_member_1');

    await expect(gateway.listRuns()).rejects.toMatchObject({
      kind: 'unconfigured_endpoint',
      code: 'CONTRACT_PENDING_MEMBER_1',
    });
  });
});
