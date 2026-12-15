import { buildApiUrl, requestJson } from "./client";
import type {
  AuthenticatedUserResponse,
  AuthProvidersStatusResponse,
} from "../types/contracts";

export function fetchAuthProviders(): Promise<AuthProvidersStatusResponse> {
  return requestJson<AuthProvidersStatusResponse>("/api/v1/auth/providers", {
    method: "GET",
  });
}

export function fetchCurrentUser(): Promise<AuthenticatedUserResponse> {
  return requestJson<AuthenticatedUserResponse>("/api/v1/auth/me", {
    method: "GET",
  });
}

export function logoutSession(): Promise<void> {
  return requestJson<void>("/api/v1/auth/logout", {
    method: "POST",
  });
}

export function getOAuthStartUrl(provider: "google" | "github"): string {
  return buildApiUrl(`/api/v1/auth/${provider}`);
}
