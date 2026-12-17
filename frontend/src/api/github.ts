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
  query?: string;
  visibility?: "all" | "public" | "private";
  page?: number;
  perPage?: number;
}

export function fetchGitHubStatus(): Promise<GitHubConnectionStatusResponse> {
  return requestJson<GitHubConnectionStatusResponse>("/api/v1/github/status", {
    method: "GET",
  });
}

export function requestGitHubAuthorize(): Promise<GitHubAuthorizeResponse> {
  return requestJson<GitHubAuthorizeResponse>("/api/v1/github/authorize", {
    method: "POST",
  });
}

export function disconnectGitHub(): Promise<void> {
  return requestJson<void>("/api/v1/github/connection", {
    method: "DELETE",
  });
}

export function listGitHubRepositories(
  params: ListGitHubReposParams = {}
): Promise<GitHubRepositoryListResponse> {
  const search = new URLSearchParams();
  if (params.query?.trim()) search.set("q", params.query.trim());
  if (params.visibility) search.set("visibility", params.visibility);
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.perPage !== undefined) search.set("per_page", String(params.perPage));
  const qs = search.toString();
  return requestJson<GitHubRepositoryListResponse>(
    `/api/v1/github/repositories${qs ? `?${qs}` : ""}`,
    { method: "GET" }
  );
}

export function listGitHubBranches(
  owner: string,
  repo: string
): Promise<GitHubBranchListResponse> {
  return requestJson<GitHubBranchListResponse>(
    `/api/v1/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/branches`,
    { method: "GET" }
  );
}

export function getGitHubSource(
  owner: string,
  repo: string,
  params: { ref?: string; path?: string } = {}
): Promise<GitHubSourceRetrievalResponse> {
  const search = new URLSearchParams();
  if (params.ref?.trim()) search.set("ref", params.ref.trim());
  if (params.path?.trim()) search.set("path", params.path.trim());
  const qs = search.toString();
  return requestJson<GitHubSourceRetrievalResponse>(
    `/api/v1/github/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/source${qs ? `?${qs}` : ""}`,
    { method: "GET" }
  );
}

export function createGitHubRun(
  payload: GitHubRunCreateRequest
): Promise<RunCreateResponse> {
  return requestJson<RunCreateResponse>("/api/v1/github/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
