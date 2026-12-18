import { requestJson } from "./client";
import type {
  GitHubAuthorizeResponse,
  GitHubBranchListResponse,
  GitHubConnectionStatusResponse,
  GitHubRepositoryListResponse,
  GitHubRunCreateRequest,
  GitHubSourceRetrievalResponse,
  RunCreateResponse,
} from "../types/contracts";

export interface ListGitHubReposParams {
  q?: string;
  query?: string;
  visibility?: "all" | "public" | "private";
  page?: number;
  perPage?: number;
}

export function fetchGitHubStatus(
  signal?: AbortSignal
): Promise<GitHubConnectionStatusResponse> {
  return requestJson<GitHubConnectionStatusResponse>("/api/v1/github/status", {
    method: "GET",
    signal,
  });
}

export function requestGitHubAuthorize(
  signal?: AbortSignal
): Promise<GitHubAuthorizeResponse> {
  return requestJson<GitHubAuthorizeResponse>("/api/v1/github/authorize", {
    method: "POST",
    signal,
  });
}

export const startGitHubAuthorize = requestGitHubAuthorize;

export function disconnectGitHub(signal?: AbortSignal): Promise<void> {
  return requestJson<void>("/api/v1/github/connection", {
    method: "DELETE",
    signal,
  });
}

export function listGitHubRepositories(
  params: ListGitHubReposParams = {},
  signal?: AbortSignal
): Promise<GitHubRepositoryListResponse> {
  const search = new URLSearchParams();
  const queryText = params.q?.trim() || params.query?.trim();
  if (queryText) search.set("q", queryText);
  if (params.visibility) search.set("visibility", params.visibility);
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.perPage !== undefined) search.set("per_page", String(params.perPage));
  const qs = search.toString();
  return requestJson<GitHubRepositoryListResponse>(
    `/api/v1/github/repositories${qs ? `?${qs}` : ""}`,
    {
      method: "GET",
      signal,
    }
  );
}

export function listGitHubBranches(
  owner: string,
  repo: string,
  perPage?: number,
  signal?: AbortSignal
): Promise<GitHubBranchListResponse> {
  const search = new URLSearchParams();
  if (perPage !== undefined) search.set("per_page", String(perPage));
  const qs = search.toString();
  return requestJson<GitHubBranchListResponse>(
    `/api/v1/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/branches${qs ? `?${qs}` : ""}`,
    {
      method: "GET",
      signal,
    }
  );
}

export function getGitHubSource(
  owner: string,
  repo: string,
  params: { ref?: string; path?: string } = {},
  signal?: AbortSignal
): Promise<GitHubSourceRetrievalResponse> {
  const search = new URLSearchParams();
  if (params.ref?.trim()) search.set("ref", params.ref.trim());
  if (params.path?.trim()) search.set("path", params.path.trim());
  const qs = search.toString();
  return requestJson<GitHubSourceRetrievalResponse>(
    `/api/v1/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/source${qs ? `?${qs}` : ""}`,
    {
      method: "GET",
      signal,
    }
  );
}

export function createGitHubRun(
  payload: GitHubRunCreateRequest,
  signal?: AbortSignal
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>("/api/v1/github/runs", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
