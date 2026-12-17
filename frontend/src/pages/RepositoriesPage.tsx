import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { fetchAuthProviders, getOAuthStartUrl } from "../api/auth";
import {
  createGitHubRun,
  disconnectGitHub,
  fetchGitHubStatus,
  getGitHubSource,
  listGitHubBranches,
  listGitHubRepositories,
  requestGitHubAuthorize,
} from "../api/github";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { useRecentRuns } from "../hooks/useRecentRuns";
import type {
  AuthProvidersStatusResponse,
  GitHubBranchSummary,
  GitHubConnectionStatusResponse,
  GitHubRepositorySummary,
  GitHubSourceRetrievalResponse,
} from "../types/contracts";

export function RepositoriesPage() {
  const navigate = useNavigate();
  const { addRunId } = useRecentRuns();

  const [authStatus, setAuthStatus] = useState<AuthProvidersStatusResponse | null>(null);
  const [ghStatus, setGhStatus] = useState<GitHubConnectionStatusResponse | null>(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [authorizing, setAuthorizing] = useState(false);

  const [repos, setRepos] = useState<GitHubRepositorySummary[]>([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [visibility, setVisibility] = useState<"all" | "public" | "private">("all");

  const [selectedRepo, setSelectedRepo] = useState<GitHubRepositorySummary | null>(null);
  const [branches, setBranches] = useState<GitHubBranchSummary[]>([]);
  const [selectedBranch, setSelectedBranch] = useState("");
  const [selectedSha, setSelectedSha] = useState("");
  const [loadingBranches, setLoadingBranches] = useState(false);

  const [sourceData, setSourceData] = useState<GitHubSourceRetrievalResponse | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);
  const [submittingRun, setSubmittingRun] = useState(false);

  const loadRepositories = useCallback(
    async (qValue: string, visValue: "all" | "public" | "private") => {
      setLoadingRepos(true);
      setError(null);
      try {
        const res = await listGitHubRepositories({
          query: qValue,
          visibility: visValue,
          page: 1,
          perPage: 30,
        });
        setRepos(res.items);
      } catch (err) {
        setRepos([]);
        setError(err);
      } finally {
        setLoadingRepos(false);
      }
    },
    []
  );

  const loadConnectionState = useCallback(async () => {
    setLoadingStatus(true);
    setError(null);
    try {
      const providers = await fetchAuthProviders();
      setAuthStatus(providers);
      if (!providers.session_authenticated) {
        setGhStatus(null);
        setRepos([]);
        return;
      }
      const status = await fetchGitHubStatus();
      setGhStatus(status);
      if (status.connected) {
        await loadRepositories(searchQuery, visibility);
      } else {
        setRepos([]);
      }
    } catch (err) {
      setError(err);
    } finally {
      setLoadingStatus(false);
    }
  }, [loadRepositories, searchQuery, visibility]);

  useEffect(() => {
    void loadConnectionState();
    const handler = () => {
      void loadConnectionState();
    };
    window.addEventListener("codesentinel:auth-changed", handler);
    return () => window.removeEventListener("codesentinel:auth-changed", handler);
  }, [loadConnectionState]);

  const handleAuthorizeGitHub = async () => {
    setAuthorizing(true);
    setError(null);
    try {
      const { authorize_url } = await requestGitHubAuthorize();
      window.location.assign(authorize_url);
    } catch (err) {
      setError(err);
      setAuthorizing(false);
    }
  };

  const handleDisconnect = async () => {
    setAuthorizing(true);
    setError(null);
    try {
      await disconnectGitHub();
      setSelectedRepo(null);
      setBranches([]);
      setSourceData(null);
      setRepos([]);
      await loadConnectionState();
    } catch (err) {
      setError(err);
    } finally {
      setAuthorizing(false);
    }
  };

  const loadSourceAtPath = async (
    repo: GitHubRepositorySummary,
    ref: string,
    path: string
  ) => {
    setLoadingSource(true);
    setError(null);
    try {
      const data = await getGitHubSource(repo.owner, repo.name, { ref, path });
      setSourceData(data);
    } catch (err) {
      setError(err);
    } finally {
      setLoadingSource(false);
    }
  };

  const handleSelectRepo = async (repo: GitHubRepositorySummary) => {
    setSelectedRepo(repo);
    setBranches([]);
    setSelectedBranch(repo.default_branch);
    setSelectedSha("");
    setSourceData(null);
    setLoadingBranches(true);
    setError(null);
    try {
      const branchRes = await listGitHubBranches(repo.owner, repo.name);
      setBranches(branchRes.items);
      const defaultMatch =
        branchRes.items.find((b) => b.name === branchRes.default_branch) ??
        branchRes.items[0];
      const nextBranch = defaultMatch?.name ?? repo.default_branch;
      const nextSha = defaultMatch?.commit_sha ?? "";
      setSelectedBranch(nextBranch);
      setSelectedSha(nextSha);
      await loadSourceAtPath(repo, nextSha || nextBranch, "");
    } catch (err) {
      setError(err);
    } finally {
      setLoadingBranches(false);
    }
  };

  const handleBranchChange = async (branchName: string) => {
    setSelectedBranch(branchName);
    const match = branches.find((b) => b.name === branchName);
    const nextSha = match?.commit_sha ?? "";
    setSelectedSha(nextSha);
    if (selectedRepo) {
      await loadSourceAtPath(selectedRepo, nextSha || branchName, "");
    }
  };

  const handleLaunchRun = async () => {
    if (!selectedRepo) return;
    setSubmittingRun(true);
    setError(null);
    try {
      const created = await createGitHubRun({
        owner: selectedRepo.owner,
        repo: selectedRepo.name,
        branch: selectedBranch || selectedRepo.default_branch,
        commit_sha: selectedSha || undefined,
      });
      addRunId(created.run_id);
      navigate(`/run/${created.run_id}`);
    } catch (err) {
      setError(err);
      setSubmittingRun(false);
    }
  };

  const handleSearchSubmit = (event: FormEvent) => {
    event.preventDefault();
    setSearchQuery(searchInput);
    if (ghStatus?.connected) {
      void loadRepositories(searchInput, visibility);
    }
  };

  const parentPath =
    sourceData && sourceData.path
      ? sourceData.path.split("/").slice(0, -1).join("/")
      : "";

  const githubOAuthReady =
    ghStatus?.oauth_configured ?? authStatus?.providers.github ?? false;

  return (
    <div className="stack">
      <div className="row-between">
        <div className="stack" style={{ gap: "0.25rem" }}>
          <h1 style={{ margin: 0, fontSize: "1.4rem" }}>Repositories</h1>
          <span className="help-text">
            Authorize GitHub access to browse public/private repositories, inspect source
            files, and launch pinned verification runs.
          </span>
        </div>
        {ghStatus?.connected ? (
          <div className="row">
            <span className="badge badge-success">@{ghStatus.github_login}</span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => void handleAuthorizeGitHub()}
              disabled={authorizing}
            >
              Reauthorize GitHub
            </button>
            <button
              type="button"
              className="btn btn-sm btn-danger"
              onClick={() => void handleDisconnect()}
              disabled={authorizing}
            >
              Disconnect
            </button>
          </div>
        ) : null}
      </div>

      <ErrorBanner error={error} onRetry={() => void loadConnectionState()} />

      {loadingStatus ? (
        <LoadingSkeleton lines={4} />
      ) : !authStatus?.session_authenticated ? (
        <div className="card stack">
          <h2 style={{ margin: 0, fontSize: "1.1rem" }}>GitHub Authorization Required</h2>
          <p className="help-text" style={{ margin: 0 }}>
            Sign in with GitHub (or apply an authenticated session on Account &amp;
            Authentication) to authorize CodeSentinel for your private and public GitHub
            repositories.
          </p>
          <div className="row">
            {githubOAuthReady ? (
              <a className="btn btn-primary" href={getOAuthStartUrl("github")}>
                Sign in with GitHub
              </a>
            ) : (
              <button type="button" className="btn" disabled>
                GitHub OAuth (not configured)
              </button>
            )}
            <Link to="/signin" className="btn">
              Account &amp; Session
            </Link>
          </div>
        </div>
      ) : !ghStatus?.connected ? (
        <div className="card stack">
          <h2 style={{ margin: 0, fontSize: "1.1rem" }}>Connect Your GitHub Account</h2>
          <p className="help-text" style={{ margin: 0 }}>
            Your current CodeSentinel session is active, but no GitHub repository
            authorization token is stored yet. Authorize GitHub to grant repository access.
          </p>
          <div className="row">
            {githubOAuthReady ? (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => void handleAuthorizeGitHub()}
                disabled={authorizing}
              >
                {authorizing ? "Redirecting..." : "Authorize GitHub Repositories"}
              </button>
            ) : (
              <button type="button" className="btn" disabled>
                GitHub OAuth (not configured)
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="stack">
          <form className="card row-between" onSubmit={handleSearchSubmit}>
            <div className="row" style={{ flex: 1, flexWrap: "wrap" }}>
              <input
                type="search"
                className="input"
                aria-label="Filter GitHub repositories"
                placeholder="Search repositories by name or description..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                style={{ minWidth: "240px", flex: 1 }}
              />
              <select
                className="select"
                aria-label="Filter repository visibility"
                value={visibility}
                onChange={(e) => {
                  const nextVis = e.target.value as "all" | "public" | "private";
                  setVisibility(nextVis);
                  void loadRepositories(searchInput, nextVis);
                }}
                style={{ width: "auto" }}
              >
                <option value="all">Visibility: all</option>
                <option value="private">Visibility: private</option>
                <option value="public">Visibility: public</option>
              </select>
              <button type="submit" className="btn btn-sm" disabled={loadingRepos}>
                Search
              </button>
            </div>
          </form>

          {loadingRepos ? (
            <LoadingSkeleton lines={4} />
          ) : repos.length === 0 ? (
            <EmptyState
              title="No authorized repositories matched"
              description="Adjust your search filter or verify repository permissions in your GitHub authorization."
            />
          ) : (
            <div className="card stack">
              <div className="row-between">
                <h2 style={{ margin: 0, fontSize: "1.05rem" }}>Authorized Repositories</h2>
                <span className="help-text">
                  Scopes: {ghStatus.scopes.length ? ghStatus.scopes.join(", ") : "default"}
                </span>
              </div>
              <table className="table">
                <thead>
                  <tr>
                    <th>Repository</th>
                    <th>Visibility</th>
                    <th>Default Branch</th>
                    <th>Permissions</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {repos.map((repo) => {
                    const isSelected = selectedRepo?.full_name === repo.full_name;
                    return (
                      <tr key={repo.id}>
                        <td>
                          <strong>{repo.full_name}</strong>
                          {repo.description ? (
                            <div className="help-text">{repo.description}</div>
                          ) : null}
                        </td>
                        <td>
                          <span
                            className={`badge ${repo.private ? "badge-warning" : "badge-neutral"}`}
                          >
                            {repo.private ? "private" : "public"}
                          </span>
                        </td>
                        <td className="mono">{repo.default_branch}</td>
                        <td>
                          <span className="badge badge-info">
                            {repo.permissions.admin
                              ? "admin"
                              : repo.permissions.push
                                ? "write"
                                : "read"}
                          </span>
                        </td>
                        <td>
                          <button
                            type="button"
                            className={`btn btn-sm ${isSelected ? "btn-primary" : ""}`}
                            onClick={() => void handleSelectRepo(repo)}
                          >
                            {isSelected ? "Selected" : "Inspect & Verify"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {selectedRepo ? (
            <div className="card stack" data-testid="selected-github-repo">
              <div className="row-between">
                <div className="stack" style={{ gap: "0.2rem" }}>
                  <h2 style={{ margin: 0, fontSize: "1.1rem" }}>{selectedRepo.full_name}</h2>
                  <span className="help-text mono">
                    {selectedSha ? `Pinned SHA: ${selectedSha}` : "Resolving branch commit..."}
                  </span>
                </div>
                <div className="row">
                  <select
                    className="select"
                    aria-label="Select branch"
                    value={selectedBranch}
                    onChange={(e) => void handleBranchChange(e.target.value)}
                    disabled={loadingBranches || branches.length === 0}
                    style={{ width: "auto" }}
                  >
                    {branches.map((branch) => (
                      <option key={branch.name} value={branch.name}>
                        {branch.name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleLaunchRun()}
                    disabled={submittingRun || loadingBranches}
                  >
                    {submittingRun ? "Queuing Verification..." : "Verify Selected Branch"}
                  </button>
                </div>
              </div>

              {loadingSource ? (
                <LoadingSkeleton lines={4} />
              ) : sourceData ? (
                <div className="stack">
                  <div className="row-between">
                    <span className="help-text mono">
                      Source ({sourceData.ref}): /{sourceData.path || ""}
                    </span>
                    {sourceData.path ? (
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() =>
                          void loadSourceAtPath(
                            selectedRepo,
                            selectedSha || selectedBranch,
                            parentPath
                          )
                        }
                      >
                        Up to /{parentPath}
                      </button>
                    ) : null}
                  </div>

                  {sourceData.kind === "tree" ? (
                    <ul
                      style={{
                        listStyle: "none",
                        margin: 0,
                        padding: 0,
                        display: "grid",
                        gap: "0.35rem",
                      }}
                    >
                      {sourceData.entries.map((entry) => (
                        <li key={entry.path} className="row-between">
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() =>
                              void loadSourceAtPath(
                                selectedRepo,
                                selectedSha || selectedBranch,
                                entry.path
                              )
                            }
                          >
                            {entry.type === "dir" ? `[dir] ${entry.name}` : entry.name}
                          </button>
                          <span className="help-text mono">
                            {entry.type === "dir" ? "directory" : `${entry.size} B`}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="stack">
                      {sourceData.truncated ? (
                        <div className="help-text">
                          Preview truncated at maximum preview size ({sourceData.size} bytes total).
                        </div>
                      ) : null}
                      <pre
                        style={{
                          margin: 0,
                          padding: "0.75rem",
                          borderRadius: "6px",
                          backgroundColor: "var(--bg-code)",
                          border: "1px solid var(--border-subtle)",
                          overflowX: "auto",
                          fontSize: "0.82rem",
                        }}
                      >
                        {sourceData.content ?? ""}
                      </pre>
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
