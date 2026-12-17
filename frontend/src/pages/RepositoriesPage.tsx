import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { fetchAuthProviders } from '../api/auth.ts';
import { formatApiErrorMessage, isApiError } from '../api/errors.ts';
import {
  createGitHubRun,
  disconnectGitHub,
  fetchGitHubStatus,
  listGitHubBranches,
  listGitHubRepositories,
  startGitHubAuthorize,
} from '../api/github.ts';
import { DisconnectedState } from '../components/states/DisconnectedState.tsx';
import { EmptyState } from '../components/states/EmptyState.tsx';
import { ErrorState } from '../components/states/ErrorState.tsx';
import { LoadingState } from '../components/states/LoadingState.tsx';
import '../components/ui.css';
import { useRecentRuns } from '../hooks/useRecentRuns.ts';
import type {
  GitHubBranchSummary,
  GitHubConnectionStatusResponse,
  GitHubRepositorySummary,
} from '../types/contracts.ts';
import { formatRunTimestamp, shortCommitSha } from '../utils/formatters.ts';

const PAGE_SIZE = 10;

function isSafeHttpUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

export function RepositoriesPage() {
  const navigate = useNavigate();
  const { addRunId } = useRecentRuns();

  const [loadingStatus, setLoadingStatus] = useState(true);
  const [sessionAuthenticated, setSessionAuthenticated] = useState(false);
  const [githubStatus, setGithubStatus] =
    useState<GitHubConnectionStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<unknown>(null);

  const [repos, setRepos] = useState<GitHubRepositorySummary[]>([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [reposError, setReposError] = useState<unknown>(null);
  const [searchInput, setSearchInput] = useState('');
  const [activeQuery, setActiveQuery] = useState('');
  const [visibility, setVisibility] = useState<'all' | 'public' | 'private'>('all');
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);

  const [selectedRepo, setSelectedRepo] = useState<GitHubRepositorySummary | null>(null);
  const [branches, setBranches] = useState<GitHubBranchSummary[]>([]);
  const [selectedBranch, setSelectedBranch] = useState('');
  const [loadingBranches, setLoadingBranches] = useState(false);
  const [branchError, setBranchError] = useState<unknown>(null);

  const [actionError, setActionError] = useState<unknown>(null);
  const [submittingRepoId, setSubmittingRepoId] = useState<number | null>(null);
  const [authorizing, setAuthorizing] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const loadGitHubRepositoriesPage = useCallback(
    async (
      params: {
        q: string;
        visibility: 'all' | 'public' | 'private';
        page: number;
      },
      signal?: AbortSignal,
    ) => {
      setLoadingRepos(true);
      setReposError(null);
      try {
        const response = await listGitHubRepositories(
          {
            q: params.q || undefined,
            visibility: params.visibility,
            page: params.page,
            perPage: PAGE_SIZE,
          },
          signal,
        );
        if (signal?.aborted) {
          return;
        }
        setRepos(Array.isArray(response.items) ? response.items : []);
        setHasMore(Boolean(response.has_more));
      } catch (err) {
        if (
          signal?.aborted ||
          (isApiError(err) && err.kind === 'aborted') ||
          (err instanceof DOMException && err.name === 'AbortError')
        ) {
          return;
        }
        setRepos([]);
        setReposError(err);
      } finally {
        if (!signal?.aborted) {
          setLoadingRepos(false);
        }
      }
    },
    [],
  );

  const loadWorkspace = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoadingStatus(true);
    setStatusError(null);
    setActionError(null);

    try {
      const providers = await fetchAuthProviders(controller.signal);
      if (controller.signal.aborted) {
        return;
      }

      if (!providers.session_authenticated) {
        setSessionAuthenticated(false);
        setGithubStatus(null);
        setRepos([]);
        return;
      }

      setSessionAuthenticated(true);
      const ghStatus = await fetchGitHubStatus(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setGithubStatus(ghStatus);

      if (ghStatus.connected) {
        await loadGitHubRepositoriesPage(
          { q: activeQuery, visibility, page },
          controller.signal,
        );
      } else {
        setRepos([]);
      }
    } catch (err) {
      if (
        controller.signal.aborted ||
        (isApiError(err) && err.kind === 'aborted') ||
        (err instanceof DOMException && err.name === 'AbortError')
      ) {
        return;
      }
      const apiErr = isApiError(err) ? err : null;
      if (apiErr?.statusCode === 401) {
        setSessionAuthenticated(false);
        setGithubStatus(null);
        setRepos([]);
        return;
      }
      setStatusError(err);
    } finally {
      if (!controller.signal.aborted) {
        setLoadingStatus(false);
      }
    }
  }, [activeQuery, visibility, page, loadGitHubRepositoriesPage]);

  useEffect(() => {
    void loadWorkspace();
    const handler = () => {
      void loadWorkspace();
    };
    window.addEventListener('codesentinel:auth-changed', handler);
    return () => {
      abortRef.current?.abort();
      window.removeEventListener('codesentinel:auth-changed', handler);
    };
  }, [loadWorkspace]);

  const handleConnectGitHub = async () => {
    if (authorizing) {
      return;
    }
    setAuthorizing(true);
    setActionError(null);
    try {
      const resp = await startGitHubAuthorize();
      if (!isSafeHttpUrl(resp.authorize_url)) {
        throw new Error('Backend returned an unsafe GitHub authorization URL.');
      }
      window.location.assign(resp.authorize_url);
    } catch (err) {
      setActionError(err);
    } finally {
      setAuthorizing(false);
    }
  };

  const handleDisconnectGitHub = async () => {
    if (disconnecting) {
      return;
    }
    setDisconnecting(true);
    setActionError(null);
    try {
      await disconnectGitHub();
      setSelectedRepo(null);
      setBranches([]);
      await loadWorkspace();
    } catch (err) {
      setActionError(err);
    } finally {
      setDisconnecting(false);
    }
  };

  const handleInspectBranches = async (repo: GitHubRepositorySummary) => {
    setSelectedRepo(repo);
    setBranches([]);
    setSelectedBranch(repo.default_branch);
    setBranchError(null);
    setLoadingBranches(true);
    try {
      const response = await listGitHubBranches(repo.owner, repo.name);
      const items = Array.isArray(response.items) ? response.items : [];
      setBranches(items);
      const defaultMatch = items.find((b) => b.name === response.default_branch);
      setSelectedBranch(defaultMatch?.name ?? items[0]?.name ?? repo.default_branch);
    } catch (err) {
      setBranchError(err);
    } finally {
      setLoadingBranches(false);
    }
  };

  const handleRunVerification = async (
    repo: GitHubRepositorySummary,
    branchName?: string,
    commitSha?: string,
  ) => {
    if (submittingRepoId !== null) {
      return;
    }
    setSubmittingRepoId(repo.id);
    setActionError(null);
    try {
      const created = await createGitHubRun({
        owner: repo.owner,
        repo: repo.name,
        branch: branchName ?? repo.default_branch,
        commit_sha: commitSha ?? undefined,
      });
      addRunId(created.run_id);
      navigate(`/run/${created.run_id}`);
    } catch (err) {
      setActionError(err);
    } finally {
      setSubmittingRepoId(null);
    }
  };

  const handleSearchSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setActiveQuery(searchInput.trim());
  };

  const statusApiErr = isApiError(statusError) ? statusError : null;
  const isStatusDisconnected =
    statusApiErr?.kind === 'network_unavailable' || statusApiErr?.statusCode === 503;

  const reposApiErr = isApiError(reposError) ? reposError : null;
  const isReposDisconnected =
    reposApiErr?.kind === 'network_unavailable' || reposApiErr?.statusCode === 503;

  const actionApiErr = isApiError(actionError) ? actionError : null;
  const branchApiErr = isApiError(branchError) ? branchError : null;

  const activeBranchRecord =
    branches.find((item) => item.name === selectedBranch) ?? null;

  return (
    <section aria-labelledby="repositories-section-heading" className="cs-stack">
      <div className="cs-card cs-row-between">
        <div>
          <h2 id="repositories-section-heading" className="cs-card-title">
            Repositories Workspace
          </h2>
          <p className="cs-help" style={{ margin: '4px 0 0' }}>
            Browse authorized GitHub repositories, inspect branch head commits, and start pinned verification runs.
          </p>
        </div>
        <div className="cs-row">
          {githubStatus?.connected && (
            <span className="cs-badge cs-badge--success">
              GitHub: @{githubStatus.github_login ?? 'connected'}
            </span>
          )}
          <button
            type="button"
            className="cs-button"
            onClick={() => void loadWorkspace()}
            disabled={loadingStatus || loadingRepos}
          >
            Refresh
          </button>
          <Link to="/run/new" className="cs-button cs-button--primary">
            Submit URL Run
          </Link>
        </div>
      </div>

      {actionError ? (
        <ErrorState
          title="Repository action failed"
          description={formatApiErrorMessage(actionError)}
          code={actionApiErr?.code}
          requestId={actionApiErr?.requestId}
          details={actionApiErr?.details}
        />
      ) : null}

      {loadingStatus ? (
        <LoadingState
          title="Loading repositories workspace"
          description="Checking authentication session and GitHub repository connection status."
        />
      ) : statusError ? (
        isStatusDisconnected ? (
          <DisconnectedState
            title="Backend API unavailable"
            description={formatApiErrorMessage(statusError)}
            onRetry={() => void loadWorkspace()}
            retryDisabled={loadingStatus}
          />
        ) : (
          <ErrorState
            title="Unable to load repository workspace"
            description={formatApiErrorMessage(statusError)}
            code={statusApiErr?.code}
            requestId={statusApiErr?.requestId}
            details={statusApiErr?.details}
            onRetry={() => void loadWorkspace()}
            retryDisabled={loadingStatus}
          />
        )
      ) : !sessionAuthenticated ? (
        <EmptyState
          title="Sign in to browse authorized GitHub repositories"
          description="GitHub repository discovery requires an authenticated backend session (/api/v1/github/repositories). Generic workspace and local fixture catalog endpoints are not available on the current backend; manual HTTP/HTTPS repository URL runs remain available under New Verification."
          action={
            <div className="cs-row">
              <Link to="/signin" className="cs-button cs-button--primary">
                Sign In / Account
              </Link>
              <Link to="/run/new" className="cs-button">
                New Verification Run
              </Link>
            </div>
          }
        />
      ) : githubStatus && !githubStatus.oauth_configured ? (
        <EmptyState
          title="GitHub OAuth is not configured on the backend"
          description="Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET on the FastAPI backend to enable GitHub repository listing. You can still submit public or accessible repository URLs directly."
          action={
            <Link to="/run/new" className="cs-button cs-button--primary">
              Submit Verification Run by URL
            </Link>
          }
        />
      ) : !githubStatus?.connected ? (
        <EmptyState
          title="Connect GitHub to list your repositories"
          description="Authorize GitHub OAuth to browse public and private repositories, view branch SHAs, and trigger runs without storing tokens in browser state."
          action={
            <div className="cs-row">
              <button
                type="button"
                className="cs-button cs-button--primary"
                onClick={() => void handleConnectGitHub()}
                disabled={authorizing}
              >
                {authorizing ? 'Redirecting to GitHub...' : 'Connect GitHub'}
              </button>
              <Link to="/run/new" className="cs-button">
                Submit URL Run
              </Link>
            </div>
          }
        />
      ) : (
        <div className="cs-stack">
          <div className="cs-card cs-stack">
            <div className="cs-row-between">
              <form
                className="cs-row"
                style={{ flex: 1, flexWrap: 'wrap' }}
                onSubmit={handleSearchSubmit}
              >
                <div className="cs-field" style={{ flex: 1, minWidth: '220px' }}>
                  <label htmlFor="repo-search-input" className="cs-meta-label">
                    Search repositories
                  </label>
                  <input
                    id="repo-search-input"
                    type="search"
                    className="cs-input"
                    placeholder="owner/repo or keyword"
                    value={searchInput}
                    onChange={(e) => setSearchInput(e.target.value)}
                  />
                </div>
                <div className="cs-field">
                  <label htmlFor="repo-visibility-select" className="cs-meta-label">
                    Visibility
                  </label>
                  <select
                    id="repo-visibility-select"
                    aria-label="Filter repositories by visibility"
                    className="cs-select"
                    value={visibility}
                    onChange={(e) => {
                      setPage(1);
                      setVisibility(
                        e.target.value as 'all' | 'public' | 'private',
                      );
                    }}
                  >
                    <option value="all">All</option>
                    <option value="public">Public</option>
                    <option value="private">Private</option>
                  </select>
                </div>
                <button type="submit" className="cs-button">
                  Search
                </button>
              </form>

              <button
                type="button"
                className="cs-button cs-button--danger"
                onClick={() => void handleDisconnectGitHub()}
                disabled={disconnecting}
              >
                {disconnecting ? 'Disconnecting...' : 'Disconnect GitHub'}
              </button>
            </div>

            {loadingRepos ? (
              <LoadingState
                title="Loading repositories"
                description="Fetching authorized repositories from GET /api/v1/github/repositories."
              />
            ) : reposError ? (
              isReposDisconnected ? (
                <DisconnectedState
                  title="GitHub repository service unavailable"
                  description={formatApiErrorMessage(reposError)}
                  onRetry={() => void loadWorkspace()}
                  retryDisabled={loadingRepos}
                />
              ) : (
                <ErrorState
                  title="Failed to list GitHub repositories"
                  description={formatApiErrorMessage(reposError)}
                  code={reposApiErr?.code}
                  requestId={reposApiErr?.requestId}
                  details={reposApiErr?.details}
                  onRetry={() => void loadWorkspace()}
                  retryDisabled={loadingRepos}
                />
              )
            ) : repos.length === 0 ? (
              <EmptyState
                title="No matching repositories found"
                description="Adjust search or visibility filters, or verify repository access on GitHub."
                action={
                  activeQuery || visibility !== 'all' ? (
                    <button
                      type="button"
                      className="cs-button"
                      onClick={() => {
                        setSearchInput('');
                        setActiveQuery('');
                        setVisibility('all');
                        setPage(1);
                      }}
                    >
                      Reset filters
                    </button>
                  ) : undefined
                }
              />
            ) : (
              <>
                <div className="cs-table-wrap">
                  <table className="cs-table">
                    <thead>
                      <tr>
                        <th>Repository</th>
                        <th>Visibility</th>
                        <th>Default Branch</th>
                        <th>Updated</th>
                        <th>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {repos.map((repo) => (
                        <tr key={repo.id}>
                          <td>
                            <div className="cs-mono">
                              <strong>{repo.full_name}</strong>
                            </div>
                            {repo.description && (
                              <div className="cs-help">{repo.description}</div>
                            )}
                          </td>
                          <td>
                            <span
                              className={`cs-badge ${
                                repo.private ? 'cs-badge--warning' : 'cs-badge--neutral'
                              }`}
                            >
                              {repo.private ? 'Private' : 'Public'}
                            </span>
                          </td>
                          <td className="cs-mono">{repo.default_branch}</td>
                          <td className="cs-help">
                            {formatRunTimestamp(repo.updated_at)}
                          </td>
                          <td>
                            <div className="cs-row">
                              <button
                                type="button"
                                className="cs-button"
                                onClick={() => void handleInspectBranches(repo)}
                              >
                                Branches
                              </button>
                              <button
                                type="button"
                                className="cs-button cs-button--primary"
                                onClick={() => void handleRunVerification(repo)}
                                disabled={submittingRepoId !== null}
                              >
                                {submittingRepoId === repo.id
                                  ? 'Starting...'
                                  : 'Verify Default Branch'}
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="cs-row-between">
                  <span className="cs-help">Page {page}</span>
                  <div className="cs-row">
                    <button
                      type="button"
                      className="cs-button"
                      disabled={page <= 1 || loadingRepos}
                      onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      className="cs-button"
                      disabled={!hasMore || loadingRepos}
                      onClick={() => setPage((prev) => prev + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>

          {selectedRepo && (
            <section
              className="cs-card cs-stack"
              aria-label={`Branches for ${selectedRepo.full_name}`}
            >
              <div className="cs-row-between">
                <h3 className="cs-card-title">
                  Branches: <span className="cs-mono">{selectedRepo.full_name}</span>
                </h3>
                <button
                  type="button"
                  className="cs-button"
                  onClick={() => setSelectedRepo(null)}
                >
                  Close
                </button>
              </div>

              {loadingBranches ? (
                <LoadingState
                  title="Loading branches"
                  description="Fetching repository branches and pinned head commit SHAs."
                />
              ) : branchError ? (
                <ErrorState
                  title="Unable to load repository branches"
                  description={formatApiErrorMessage(branchError)}
                  code={branchApiErr?.code}
                  requestId={branchApiErr?.requestId}
                  onRetry={() => void handleInspectBranches(selectedRepo)}
                />
              ) : branches.length === 0 ? (
                <EmptyState
                  title="No branches returned"
                  description="No branches were listed for this repository."
                />
              ) : (
                <div className="cs-row-between" style={{ flexWrap: 'wrap' }}>
                  <div className="cs-field" style={{ flex: 1, minWidth: '240px' }}>
                    <label htmlFor="selected-branch-select" className="cs-meta-label">
                      Branch & Pinned Commit
                    </label>
                    <select
                      id="selected-branch-select"
                      className="cs-select cs-mono"
                      value={selectedBranch}
                      onChange={(e) => setSelectedBranch(e.target.value)}
                    >
                      {branches.map((branch) => (
                        <option key={branch.name} value={branch.name}>
                          {branch.name} ({shortCommitSha(branch.commit_sha, 8)})
                          {branch.protected ? ' [protected]' : ''}
                        </option>
                      ))}
                    </select>
                    {activeBranchRecord && (
                      <span className="cs-help cs-mono">
                        Pinned SHA: {activeBranchRecord.commit_sha}
                      </span>
                    )}
                  </div>
                  <button
                    type="button"
                    className="cs-button cs-button--primary"
                    disabled={!activeBranchRecord || submittingRepoId !== null}
                    onClick={() => {
                      if (!activeBranchRecord) return;
                      void handleRunVerification(
                        selectedRepo,
                        activeBranchRecord.name,
                        activeBranchRecord.commit_sha,
                      );
                    }}
                  >
                    {submittingRepoId === selectedRepo.id
                      ? 'Starting...'
                      : 'Verify Selected Branch'}
                  </button>
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </section>
  );
}
