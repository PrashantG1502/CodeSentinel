import { requestJson } from "./client.ts";
import type {
  GitHubAuthorizeResponse,
  GitHubBranchListResponse,
  GitHubConnectionStatusResponse,
  GitHubRepositoryListResponse,
  GitHubRunCreateRequest,
  RunCreateResponse,
} from "../types/contracts.ts";

export interface ListGitHubReposParams {
  q?: string;
  visibility?: "all" | "public" | "private";
  page?: number;
  perPage?: number;
}

export function fetchGitHubStatus(
  signal?: AbortSignal,
): Promise<GitHubConnectionStatusResponse> {
  return requestJson<GitHubConnectionStatusResponse>("/api/v1/github/status", {
    method: "GET",
    signal,
  });
}

export function startGitHubAuthorize(
  signal?: AbortSignal,
): Promise<GitHubAuthorizeResponse> {
  return requestJson<GitHubAuthorizeResponse>("/api/v1/github/authorize", {
    method: "POST",
    signal,
  });
}

export function disconnectGitHub(signal?: AbortSignal): Promise<void> {
  return requestJson<void>("/api/v1/github/connection", {
    method: "DELETE",
    signal,
  });
}

export function listGitHubRepositories(
  params: ListGitHubReposParams = {},
  signal?: AbortSignal,
): Promise<GitHubRepositoryListResponse> {
  const search = new URLSearchParams();
  if (params.q?.trim()) search.set("q", params.q.trim());
  if (params.visibility) search.set("visibility", params.visibility);
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.perPage !== undefined) search.set("per_page", String(params.perPage));
  const qs = search.toString();
  return requestJson<GitHubRepositoryListResponse>(
    `/api/v1/github/repositories${qs ? `?${qs}` : ""}`,
    {
      method: "GET",
      signal,
    },
  );
}

export function listGitHubBranches(
  owner: string,
  repo: string,
  perPage = 50,
  signal?: AbortSignal,
): Promise<GitHubBranchListResponse> {
  const search = new URLSearchParams({ per_page: String(perPage) });
  return requestJson<GitHubBranchListResponse>(
    `/api/v1/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/branches?${search.toString()}`,
    {
      method: "GET",
      signal,
    },
  );
}

export function createGitHubRun(
  payload: GitHubRunCreateRequest,
  signal?: AbortSignal,
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>("/api/v1/github/runs", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
