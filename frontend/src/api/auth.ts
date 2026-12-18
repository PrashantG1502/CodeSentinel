import { buildApiUrl, requestJson } from "./client.ts";
import type {
  AuthenticatedUserResponse,
  AuthProvidersStatusResponse,
} from "../types/contracts.ts";

export function fetchAuthProviders(
  signal?: AbortSignal,
): Promise<AuthProvidersStatusResponse> {
  return requestJson<AuthProvidersStatusResponse>("/api/v1/auth/providers", {
    method: "GET",
    signal,
  });
}

export function fetchCurrentUser(
  signal?: AbortSignal,
): Promise<AuthenticatedUserResponse> {
  return requestJson<AuthenticatedUserResponse>("/api/v1/auth/me", {
    method: "GET",
    signal,
  });
}

export function logoutSession(signal?: AbortSignal): Promise<void> {
  return requestJson<void>("/api/v1/auth/logout", {
    method: "POST",
    signal,
  });
}

export function getOAuthStartUrl(provider: "google" | "github"): string {
  return buildApiUrl(`/api/v1/auth/${provider}`);
}
