/**
 * Non-secret frontend runtime configuration read from Vite `VITE_*` variables.
 * Never store or read Gemini API keys, OAuth secrets, or runner tokens here.
 */
export interface FrontendRuntimeConfig {
  apiBaseUrl: string;
  pollIntervalMs: number;
  requestTimeoutMs: number;
  demoModeEnabled: boolean;
}

const DEFAULT_API_BASE_URL = '/api';
const DEFAULT_POLL_INTERVAL_MS = 2500;
const MIN_POLL_INTERVAL_MS = 1000;
const DEFAULT_REQUEST_TIMEOUT_MS = 15000;

export function parsePositiveInt(
  raw: string | undefined,
  fallback: number,
  minValue: number,
): number {
  if (!raw) {
    return fallback;
  }
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < minValue) {
    return fallback;
  }
  return parsed;
}

export function getRuntimeConfig(
  env: Record<string, string | boolean | undefined> = import.meta.env,
): FrontendRuntimeConfig {
  const rawBaseUrl = typeof env.VITE_API_BASE_URL === 'string'
    ? env.VITE_API_BASE_URL.trim()
    : '';
  const apiBaseUrl = (rawBaseUrl || DEFAULT_API_BASE_URL).replace(/\/+$/, '') || '/';

  const pollIntervalMs = parsePositiveInt(
    typeof env.VITE_POLL_INTERVAL_MS === 'string' ? env.VITE_POLL_INTERVAL_MS : undefined,
    DEFAULT_POLL_INTERVAL_MS,
    MIN_POLL_INTERVAL_MS,
  );

  const demoModeEnabled =
    env.VITE_DEMO_MODE === true ||
    (typeof env.VITE_DEMO_MODE === 'string' &&
      env.VITE_DEMO_MODE.trim().toLowerCase() === 'true');

  return {
    apiBaseUrl,
    pollIntervalMs,
    requestTimeoutMs: DEFAULT_REQUEST_TIMEOUT_MS,
    demoModeEnabled,
  };
}
