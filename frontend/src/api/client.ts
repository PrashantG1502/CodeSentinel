import type { ApiErrorDetail, ApiErrorEnvelope } from "../types/contracts";
import { getRuntimeConfig } from "./config";

const DEFAULT_API_BASE_URL = "http://localhost:3001";
const SESSION_TOKEN_KEY = "codesentinel.bearer_token";

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  const base = configured && configured.length > 0 ? configured : DEFAULT_API_BASE_URL;
  return base.replace(/\/+$/, "");
}

export function buildApiUrl(path: string): string {
  const base = getApiBaseUrl();
  if (!base) {
    return path;
  }
  // In Vite proxy mode (VITE_API_BASE_URL="/api"), avoid double-prefixing /api/... or /health
  if (
    base === "/api" &&
    (path === "/api" || path.startsWith("/api/") || path === "/health")
  ) {
    return path;
  }
  return `${base}${path}`;
}

export function getStoredAccessToken(): string | null {
  try {
    const token = window.sessionStorage.getItem(SESSION_TOKEN_KEY)?.trim();
    return token && token.length > 0 ? token : null;
  } catch {
    return null;
  }
}

export function setStoredAccessToken(token: string | null): void {
  try {
    const cleaned = token?.trim() ?? "";
    if (!cleaned) {
      window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
    } else {
      window.sessionStorage.setItem(SESSION_TOKEN_KEY, cleaned);
    }
  } catch {
    // Ignore storage access errors in restricted browsers
  }
}

export class CodeSentinelApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetail[];
  readonly requestId?: string;
  readonly retryAfterSeconds?: number;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    requestId?: string;
    retryAfterSeconds?: number;
  }) {
    super(params.message);
    this.name = "CodeSentinelApiError";
    this.status = params.status;
    this.code = params.code;
    this.details = params.details ?? [];
    this.requestId = params.requestId;
    this.retryAfterSeconds = params.retryAfterSeconds;
  }

  get statusCode(): number | undefined {
    return this.status > 0 ? this.status : undefined;
  }

  get kind():
    | "network_unavailable"
    | "http_error"
    | "aborted"
    | "timeout"
    | "invalid_response" {
    if (this.code === "ABORTED") {
      return "aborted";
    }
    if (this.code === "TIMEOUT") {
      return "timeout";
    }
    if (this.code === "INVALID_RESPONSE") {
      return "invalid_response";
    }
    if (this.status === 0 || this.code === "NETWORK_ERROR") {
      return "network_unavailable";
    }
    return "http_error";
  }
}

function isApiErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (typeof value !== "object" || value === null) return false;
  const err = (value as Record<string, unknown>).error;
  if (typeof err !== "object" || err === null) return false;
  return (
    typeof (err as Record<string, unknown>).code === "string" &&
    typeof (err as Record<string, unknown>).message === "string"
  );
}

export async function requestJson<T>(
  path: string,
  init: RequestInit = {}
): Promise<T> {
  const url = buildApiUrl(path);
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!headers.has("Authorization")) {
    const bearer = getStoredAccessToken();
    if (bearer) {
      headers.set("Authorization", `Bearer ${bearer}`);
    }
  }

  if (init.signal?.aborted) {
    throw new CodeSentinelApiError({
      status: 0,
      code: "ABORTED",
      message: "Request was cancelled.",
    });
  }

  const timeoutMs = getRuntimeConfig().requestTimeoutMs;
  const controller = new AbortController();
  let timedOut = false;

  const onCallerAbort = () => {
    controller.abort();
  };
  init.signal?.addEventListener("abort", onCallerAbort, { once: true });

  const timeoutHandle =
    timeoutMs > 0
      ? setTimeout(() => {
          timedOut = true;
          controller.abort();
        }, timeoutMs)
      : undefined;

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers,
      signal: controller.signal,
      credentials: init.credentials ?? "include",
    });
  } catch (err) {
    if (timeoutHandle !== undefined) {
      clearTimeout(timeoutHandle);
    }
    init.signal?.removeEventListener("abort", onCallerAbort);

    if (timedOut && !init.signal?.aborted) {
      throw new CodeSentinelApiError({
        status: 0,
        code: "TIMEOUT",
        message: `Backend request timed out after ${timeoutMs}ms.`,
      });
    }
    if (
      init.signal?.aborted ||
      (err instanceof DOMException && err.name === "AbortError")
    ) {
      throw new CodeSentinelApiError({
        status: 0,
        code: "ABORTED",
        message: "Request was cancelled.",
      });
    }
    throw new CodeSentinelApiError({
      status: 0,
      code: "NETWORK_ERROR",
      message:
        err instanceof Error && err.message
          ? `Unable to reach CodeSentinel API (${err.message}).`
          : "Unable to reach CodeSentinel API.",
    });
  }

  let rawText = "";
  try {
    rawText = response.status === 204 ? "" : await response.text();
  } finally {
    if (timeoutHandle !== undefined) {
      clearTimeout(timeoutHandle);
    }
    init.signal?.removeEventListener("abort", onCallerAbort);
  }

  let parsed: unknown = null;
  if (rawText.trim().length > 0) {
    try {
      parsed = JSON.parse(rawText);
    } catch {
      if (response.ok) {
        throw new CodeSentinelApiError({
          status: response.status,
          code: "INVALID_RESPONSE",
          message: "Backend returned malformed JSON.",
        });
      }
      parsed = null;
    }
  }

  if (!response.ok) {
    const retryHeader = response.headers?.get("Retry-After");
    const retryAfterSeconds = retryHeader ? Number.parseInt(retryHeader, 10) : undefined;
    if (isApiErrorEnvelope(parsed)) {
      throw new CodeSentinelApiError({
        status: response.status,
        code: parsed.error.code,
        message: parsed.error.message,
        details: parsed.error.details,
        requestId: parsed.error.request_id,
        retryAfterSeconds: Number.isFinite(retryAfterSeconds)
          ? retryAfterSeconds
          : undefined,
      });
    }
    throw new CodeSentinelApiError({
      status: response.status,
      code: `HTTP_${response.status}`,
      message: response.statusText || `Request failed with status ${response.status}`,
      retryAfterSeconds: Number.isFinite(retryAfterSeconds)
        ? retryAfterSeconds
        : undefined,
    });
  }

  return (rawText ? parsed : undefined) as T;
}
