import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { FileText, Folder, FolderGit2, GitBranch } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { fetchAuthProviders } from "../api/auth";
import { formatApiErrorMessage, isApiError } from "../api/errors";
import {
  createGitHubRun,
  disconnectGitHub,
  fetchGitHubStatus,
  getGitHubSource,
  listGitHubBranches,
  listGitHubRepositories,
  startGitHubAuthorize,
} from "../api/github";
import { useOptionalToast } from "../components/common/ToastProvider";
import { CodePreviewPanel } from "../components/repositories/CodePreviewPanel";
import { DisconnectedState } from "../components/states/DisconnectedState";
import { EmptyState } from "../components/states/EmptyState";
import { ErrorState } from "../components/states/ErrorState";
import { LoadingState } from "../components/states/LoadingState";
import "../components/ui.css";
import { useRecentRuns } from "../hooks/useRecentRuns";
import { useOptionalDemo } from "../demo/DemoContext";
import {
  DEMO_BRANCHES_BY_REPO,
  DEMO_FILES_BY_PATH,
  DEMO_REPOSITORIES,
  DEMO_TREE_BY_REPO,
} from "../demo/demoData";
import type {
  GitHubBranchSummary,
  GitHubConnectionStatusResponse,
  GitHubRepositorySummary,
  GitHubSourceRetrievalResponse,
} from "../types/contracts";
import { formatRunTimestamp, shortCommitSha } from "../utils/formatters";
import "./RepositoriesPage.css";

const PAGE_SIZE = 10;

function isSafeHttpUrl(rawUrl: string): boolean {
  try {
    const parsed = new URL(rawUrl);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function RepositoriesPage() {
  const navigate = useNavigate();
  const demo = useOptionalDemo();
  const toast = useOptionalToast();
  const { addRunId } = useRecentRuns();

  const [loadingStatus, setLoadingStatus] = useState(true);
  const [sessionAuthenticated, setSessionAuthenticated] = useState(false);
  const [githubStatus, setGithubStatus] =
    useState<GitHubConnectionStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<unknown>(null);

  const [repos, setRepos] = useState<GitHubRepositorySummary[]>([]);
  const [loadingRepos, setLoadingRepos] = useState(false);
  const [reposError, setReposError] = useState<unknown>(null);
  const [searchInput, setSearchInput] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [visibility, setVisibility] = useState<"all" | "public" | "private">("all");
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(false);

  const [selectedRepo, setSelectedRepo] = useState<GitHubRepositorySummary | null>(null);
  const [branches, setBranches] = useState<GitHubBranchSummary[]>([]);
  const [selectedBranch, setSelectedBranch] = useState("");
  const [loadingBranches, setLoadingBranches] = useState(false);
  const [branchError, setBranchError] = useState<unknown>(null);

  const [sourceData, setSourceData] = useState<GitHubSourceRetrievalResponse | null>(null);
  const [treeSnapshot, setTreeSnapshot] = useState<GitHubSourceRetrievalResponse | null>(null);
  const [loadingSource, setLoadingSource] = useState(false);
  const [sourceError, setSourceError] = useState<unknown>(null);

  const [actionError, setActionError] = useState<unknown>(null);
  const [submittingRepoId, setSubmittingRepoId] = useState<number | null>(null);
  const [authorizing, setAuthorizing] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const branchAbortRef = useRef<AbortController | null>(null);
  const branchRequestIdRef = useRef(0);
  const sourceAbortRef = useRef<AbortController | null>(null);
  const sourceRequestIdRef = useRef(0);

  const loadGitHubRepositoriesPage = useCallback(
    async (
      params: {
        q: string;
        visibility: "all" | "public" | "private";
        page: number;
      },
      signal?: AbortSignal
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
          signal
        );
        if (signal?.aborted) {
          return;
        }
        setRepos(Array.isArray(response.items) ? response.items : []);
        setHasMore(Boolean(response.has_more));
      } catch (err) {
        if (
          signal?.aborted ||
          (isApiError(err) && err.kind === "aborted") ||
          (err instanceof DOMException && err.name === "AbortError")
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
    []
  );

  const loadWorkspace = useCallback(async () => {
    if (demo?.isDemoMode) {
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoadingStatus(true);
    setStatusError(null);
    setActionError(null);
    try {
      const authStatus = await fetchAuthProviders(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setSessionAuthenticated(authStatus.session_authenticated);
      if (!authStatus.session_authenticated) {
        setGithubStatus(null);
        setRepos([]);
        setSelectedRepo(null);
        setSourceData(null);
        return;
      }

      const ghStatus = await fetchGitHubStatus(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setGithubStatus(ghStatus);
      if (!ghStatus.connected) {
        setRepos([]);
        setSelectedRepo(null);
        setSourceData(null);
      }
    } catch (err) {
      if (
        controller.signal.aborted ||
        (isApiError(err) && err.kind === "aborted") ||
        (err instanceof DOMException && err.name === "AbortError")
      ) {
        return;
      }
      setStatusError(err);
    } finally {
      if (!controller.signal.aborted) {
        setLoadingStatus(false);
      }
    }
  }, [demo?.isDemoMode]);

  useEffect(() => {
    void loadWorkspace();
    const onAuthChanged = () => {
      void loadWorkspace();
    };
    window.addEventListener("codesentinel:auth-changed", onAuthChanged);
    return () => {
      window.removeEventListener("codesentinel:auth-changed", onAuthChanged);
      abortRef.current?.abort();
      branchAbortRef.current?.abort();
      sourceAbortRef.current?.abort();
    };
  }, [loadWorkspace]);

  useEffect(() => {
    if (!sessionAuthenticated || !githubStatus?.connected) {
      return;
    }
    const controller = new AbortController();
    void loadGitHubRepositoriesPage(
      { q: activeQuery, visibility, page },
      controller.signal
    );
    return () => controller.abort();
  }, [
    sessionAuthenticated,
    githubStatus,
    activeQuery,
    visibility,
    page,
    loadGitHubRepositoriesPage,
  ]);

  const handleConnectGitHub = async () => {
    setAuthorizing(true);
    setActionError(null);
    try {
      const response = await startGitHubAuthorize();
      if (!isSafeHttpUrl(response.authorize_url)) {
        throw new Error(
          "Backend returned an unsafe GitHub authorization URL; navigation aborted."
        );
      }
      window.location.assign(response.authorize_url);
    } catch (err) {
      setActionError(err);
      setAuthorizing(false);
    }
  };

  const handleDisconnectGitHub = async () => {
    setDisconnecting(true);
    setActionError(null);
    branchAbortRef.current?.abort();
    sourceAbortRef.current?.abort();
    branchRequestIdRef.current += 1;
    sourceRequestIdRef.current += 1;
    try {
      await disconnectGitHub();
      setSelectedRepo(null);
      setBranches([]);
      setSourceData(null);
      setTreeSnapshot(null);
      toast?.notify({
        tone: "info",
        title: "GitHub disconnected",
        message: "GitHub repository access has been revoked for this session.",
      });
      await loadWorkspace();
    } catch (err) {
      setActionError(err);
      toast?.notify({
        tone: "error",
        title: "Disconnect failed",
        message: formatApiErrorMessage(err),
      });
    } finally {
      setDisconnecting(false);
    }
  };

  const loadSource = useCallback(
    async (repo: GitHubRepositorySummary, ref?: string, path = "") => {
      sourceAbortRef.current?.abort();
      const controller = new AbortController();
      sourceAbortRef.current = controller;
      const requestId = ++sourceRequestIdRef.current;

      setLoadingSource(true);
      setSourceError(null);
      try {
        const res = await getGitHubSource(
          repo.owner,
          repo.name,
          { ref, path },
          controller.signal
        );
        if (controller.signal.aborted || sourceRequestIdRef.current !== requestId) {
          return;
        }
        setSourceData(res);
        if (res.kind === "tree") {
          setTreeSnapshot(res);
        }
      } catch (err) {
        if (
          controller.signal.aborted ||
          sourceRequestIdRef.current !== requestId ||
          (isApiError(err) && err.kind === "aborted") ||
          (err instanceof DOMException && err.name === "AbortError")
        ) {
          return;
        }
        setSourceData(null);
        setSourceError(err);
      } finally {
        if (!controller.signal.aborted && sourceRequestIdRef.current === requestId) {
          setLoadingSource(false);
        }
      }
    },
    []
  );

  const handleInspectBranches = async (repo: GitHubRepositorySummary) => {
    if (demo?.isDemoMode) {
      setSelectedRepo(repo);
      const repoBranches = DEMO_BRANCHES_BY_REPO[repo.full_name] ?? [];
      setBranches(repoBranches);
      setSelectedBranch(repoBranches[0]?.name ?? repo.default_branch);
      setSourceData(DEMO_TREE_BY_REPO[repo.full_name] ?? null);
      setBranchError(null);
      setSourceError(null);
      return;
    }
    branchAbortRef.current?.abort();
    sourceAbortRef.current?.abort();
    sourceRequestIdRef.current += 1;
    const controller = new AbortController();
    branchAbortRef.current = controller;
    const requestId = ++branchRequestIdRef.current;

    setSelectedRepo(repo);
    setBranches([]);
    setSelectedBranch(repo.default_branch);
    setBranchError(null);
    setSourceData(null);
    setTreeSnapshot(null);
    setSourceError(null);
    setLoadingBranches(true);
    try {
      const response = await listGitHubBranches(
        repo.owner,
        repo.name,
        undefined,
        controller.signal
      );
      if (controller.signal.aborted || branchRequestIdRef.current !== requestId) {
        return;
      }
      const items = Array.isArray(response.items) ? response.items : [];
      setBranches(items);
      const defaultMatch = items.find((b) => b.name === response.default_branch);
      const resolvedBranch =
        defaultMatch?.name ?? items[0]?.name ?? repo.default_branch;
      setSelectedBranch(resolvedBranch);
      void loadSource(repo, resolvedBranch, "");
    } catch (err) {
      if (
        controller.signal.aborted ||
        branchRequestIdRef.current !== requestId ||
        (isApiError(err) && err.kind === "aborted") ||
        (err instanceof DOMException && err.name === "AbortError")
      ) {
        return;
      }
      setBranchError(err);
    } finally {
      if (!controller.signal.aborted && branchRequestIdRef.current === requestId) {
        setLoadingBranches(false);
      }
    }
  };

  const handleRunVerification = async (
    repo: GitHubRepositorySummary,
    branchName?: string,
    commitSha?: string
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
      toast?.notify({
        tone: "info",
        title: "Verification run queued",
        message: `Started verification for ${repo.full_name} (${branchName ?? repo.default_branch}).`,
      });
      navigate(`/run/${created.run_id}`);
    } catch (err) {
      setActionError(err);
      toast?.notify({
        tone: "error",
        title: "Verification launch failed",
        message: formatApiErrorMessage(err),
      });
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

  if (demo?.isDemoMode) {
    const activeRepo = selectedRepo ?? DEMO_REPOSITORIES[0];
    const activeBranches = DEMO_BRANCHES_BY_REPO[activeRepo.full_name] ?? [];
    const activeTree = DEMO_TREE_BY_REPO[activeRepo.full_name] ?? null;
    const selectedFile =
      sourceData?.kind === "file" && sourceData.repository === activeRepo.full_name
        ? sourceData
        : null;

    return (
      <section aria-labelledby="repositories-section-heading" className="cs-stack">
        <div className="cs-card cs-row-between">
          <div>
            <h2 id="repositories-section-heading" className="cs-card-title">
              <FolderGit2 size={18} aria-hidden="true" />
              <span>Repositories Workspace</span>
            </h2>
            <p className="cs-help" style={{ margin: "4px 0 0" }}>
              Sample repository browser (Demo Mode) — inspect branches and source files without connecting GitHub OAuth.
            </p>
          </div>
          <div className="cs-row">
            <span className="badge badge-warning cs-demo-badge">DEMO MODE — SAMPLE DATA</span>
            <Link to="/run/demo-run-001" className="cs-button cs-button--primary">
              Inspect Sample Run
            </Link>
          </div>
        </div>

        <div className="cs-card cs-stack">
          {DEMO_REPOSITORIES.map((repo) => {
            const isSelectedRepo = activeRepo.id === repo.id;
            return (
              <div
                key={repo.id}
                className={`cs-card cs-row-between${isSelectedRepo ? " cs-repo-card-selected" : ""}`}
                style={isSelectedRepo ? undefined : { backgroundColor: "var(--bg-subtle)" }}
              >
                <div>
                  <div className="cs-mono" style={{ fontWeight: 600 }}>{repo.full_name}</div>
                  <div className="cs-help">{repo.description}</div>
                </div>
                <button
                  type="button"
                  className={`cs-button${isSelectedRepo ? " cs-button--primary" : ""}`}
                  aria-pressed={isSelectedRepo}
                  onClick={() => void handleInspectBranches(repo)}
                >
                  Inspect Sample Repo
                </button>
              </div>
            );
          })}
        </div>

        <div className="cs-card cs-stack">
          <div className="cs-row-between">
            <h3 className="cs-card-title" style={{ fontSize: "1rem" }}>
              <GitBranch size={15} aria-hidden="true" />
              <span>{activeRepo.full_name} — Source &amp; Branches (Sample data)</span>
            </h3>
            <select
              aria-label="Sample branch"
              className="cs-select cs-mono"
              value={selectedBranch || activeBranches[0]?.name || "main"}
              onChange={(e) => setSelectedBranch(e.target.value)}
            >
              {activeBranches.map((b) => (
                <option key={b.name} value={b.name}>
                  {b.name} ({shortCommitSha(b.commit_sha)})
                </option>
              ))}
            </select>
          </div>

          <div className="cs-repo-workspace-grid">
            <div className="cs-stack" style={{ gap: "var(--space-2)" }}>
              <div className="cs-meta-label">Sample Files</div>
              {activeTree?.kind === "tree" && activeTree.entries.length > 0 ? (
                <ul className="cs-file-tree-list">
                  {activeTree.entries.map((entry) => {
                    const isFileSelected = selectedFile?.path === entry.path;
                    const fileFindings = demo.demoFindings.filter(
                      (f) => f.file_path === entry.path,
                    );
                    return (
                      <li key={entry.path}>
                        <button
                          type="button"
                          className={`cs-file-entry${isFileSelected ? " cs-file-entry--active" : ""}`}
                          aria-pressed={isFileSelected}
                          onClick={() =>
                            setSourceData(DEMO_FILES_BY_PATH[entry.path] ?? activeTree)
                          }
                        >
                          <span className="cs-mono" style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                            <FileText size={13} aria-hidden="true" />
                            <span>{entry.path}</span>
                          </span>
                          <span className="cs-row" style={{ gap: "6px" }}>
                            {fileFindings.length > 0 && (
                              <span
                                className={`badge ${
                                  fileFindings.some((f) => f.severity === "high" || f.severity === "critical")
                                    ? "badge-error"
                                    : "badge-warning"
                                }`}
                              >
                                {fileFindings[0].severity}
                              </span>
                            )}
                            <span className="cs-help cs-mono">{entry.size ?? 0} B</span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="cs-help" style={{ margin: 0 }}>
                  No sample files available for this repository.
                </p>
              )}
            </div>

            <div className="cs-stack">
              {selectedFile ? (
                <>
                  <CodePreviewPanel
                    filePath={selectedFile.path}
                    content={selectedFile.content ?? ""}
                    sizeBytes={selectedFile.size}
                    truncated={selectedFile.truncated}
                  />
                  {(() => {
                    const matching = demo.demoFindings.filter(
                      (f) => f.file_path === selectedFile.path,
                    );
                    if (matching.length === 0) return null;
                    return (
                      <div className="cs-stack" style={{ gap: "6px" }}>
                        <div className="cs-meta-label">Sample Findings in {selectedFile.path}</div>
                        {matching.map((f) => (
                          <div
                            key={f.finding_id}
                            className="cs-card"
                            style={{ padding: "8px 12px", backgroundColor: "var(--bg-subtle)" }}
                          >
                            <div className="cs-row-between">
                              <span className="cs-mono" style={{ fontWeight: 600, fontSize: "0.75rem" }}>
                                {f.rule_id} · {f.severity} · {f.status}
                              </span>
                              {f.line ? <span className="cs-mono cs-help">line {f.line}</span> : null}
                            </div>
                            <div className="cs-help">{f.title}</div>
                          </div>
                        ))}
                      </div>
                    );
                  })()}
                </>
              ) : (
                <EmptyState
                  title="Select a sample file to preview"
                  description="Choose a file from the sample tree on the left to inspect its formatted source and sample findings."
                />
              )}
            </div>
          </div>
        </div>
      </section>
    );
  }
  const isStatusDisconnected =
    statusApiErr?.kind === "network_unavailable" || statusApiErr?.statusCode === 503;

  const reposApiErr = isApiError(reposError) ? reposError : null;
  const isReposDisconnected =
    reposApiErr?.kind === "network_unavailable" || reposApiErr?.statusCode === 503;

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
          <p className="cs-help" style={{ margin: "4px 0 0" }}>
            Browse authorized GitHub repositories, inspect branch head commits, and start pinned verification runs.
          </p>
        </div>
        <div className="cs-row">
          {githubStatus?.connected && (
            <span className="cs-badge cs-badge--success">
              GitHub: <span>@{githubStatus.github_login ?? "connected"}</span>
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
          />
        ) : (
          <ErrorState
            title="Unable to load repositories workspace"
            description={formatApiErrorMessage(statusError)}
            code={statusApiErr?.code}
            requestId={statusApiErr?.requestId}
            details={statusApiErr?.details}
            onRetry={() => void loadWorkspace()}
          />
        )
      ) : !sessionAuthenticated ? (
        <div className="cs-card cs-stack">
          <EmptyState
            title="Sign in to browse authorized GitHub repositories"
            description="Sign in with your CodeSentinel account first, or submit any public repository URL directly."
          />
          <div className="cs-row">
            <Link to="/signin" className="cs-button cs-button--primary">
              Sign In / Account
            </Link>
            <Link to="/run/new" className="cs-button">
              Submit Public Repository URL
            </Link>
          </div>
        </div>
      ) : !githubStatus?.oauth_configured ? (
        <div className="cs-card cs-stack">
          <ErrorState
            title="GitHub OAuth is not configured"
            description="Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET on the backend to authorize private and public repository discovery."
            code="OAUTH_NOT_CONFIGURED"
          />
        </div>
      ) : !githubStatus.connected ? (
        <div className="cs-card cs-stack">
          <EmptyState
            title="Connect GitHub to list your repositories"
            description="Authorize read access so CodeSentinel can list your public and private repositories, resolve branch head commits, and run pinned verification."
          />
          <div className="cs-row">
            <button
              type="button"
              className="cs-button cs-button--primary"
              onClick={() => void handleConnectGitHub()}
              disabled={authorizing}
            >
              {authorizing ? "Redirecting to GitHub..." : "Connect GitHub"}
            </button>
          </div>
        </div>
      ) : (
        <div className="cs-stack">
          <div className="cs-card cs-stack">
            <div className="cs-row-between" style={{ flexWrap: "wrap" }}>
              <form
                onSubmit={handleSearchSubmit}
                className="cs-row"
                style={{ flexWrap: "wrap" }}
              >
                <input
                  type="search"
                  className="cs-input"
                  aria-label="Search repositories"
                  placeholder="Search owner/repo..."
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  style={{ minWidth: "220px" }}
                />
                <select
                  className="cs-select"
                  aria-label="Filter repository visibility"
                  value={visibility}
                  onChange={(e) => {
                    setPage(1);
                    setVisibility(
                      e.target.value as "all" | "public" | "private"
                    );
                  }}
                >
                  <option value="all">Visibility: all</option>
                  <option value="private">Visibility: private</option>
                  <option value="public">Visibility: public</option>
                </select>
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
                {disconnecting ? "Disconnecting..." : "Disconnect GitHub"}
              </button>
            </div>

            {loadingRepos ? (
              <LoadingState
                title="Loading authorized repositories"
                description="Fetching repository list from GitHub via the CodeSentinel backend."
              />
            ) : reposError ? (
              isReposDisconnected ? (
                <DisconnectedState
                  title="GitHub repository service unavailable"
                  description={formatApiErrorMessage(reposError)}
                  onRetry={() => void loadWorkspace()}
                  retryLabel="Recheck connection"
                />
              ) : (
                <ErrorState
                  title="Unable to load authorized repositories"
                  description={formatApiErrorMessage(reposError)}
                  code={reposApiErr?.code}
                  requestId={reposApiErr?.requestId}
                  onRetry={() =>
                    void loadGitHubRepositoriesPage({
                      q: activeQuery,
                      visibility,
                      page,
                    })
                  }
                />
              )
            ) : repos.length === 0 ? (
              <EmptyState
                title="No matching repositories found"
                description="Try clearing the search filter or verifying GitHub repository permissions."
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
                            <div className="cs-stack" style={{ gap: "2px" }}>
                              <strong className="cs-mono">{repo.full_name}</strong>
                              {repo.description ? (
                                <span className="cs-help">{repo.description}</span>
                              ) : null}
                            </div>
                          </td>
                          <td>
                            <span
                              className={`cs-badge ${
                                repo.private
                                  ? "cs-badge--warning"
                                  : "cs-badge--neutral"
                              }`}
                            >
                              {repo.private ? "Private" : "Public"}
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
                                className="cs-button"
                                onClick={() => void handleInspectBranches(repo)}
                              >
                                Inspect & Verify
                              </button>
                              <button
                                type="button"
                                className="cs-button cs-button--primary"
                                onClick={() => void handleRunVerification(repo)}
                                disabled={submittingRepoId !== null}
                              >
                                {submittingRepoId === repo.id
                                  ? "Starting..."
                                  : "Verify Default Branch"}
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
                  onClick={() => {
                    setSelectedRepo(null);
                    setSourceData(null);
                    setSourceError(null);
                  }}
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
                <div className="cs-row-between" style={{ flexWrap: "wrap" }}>
                  <div className="cs-field" style={{ flex: 1, minWidth: "240px" }}>
                    <label htmlFor="selected-branch-select" className="cs-meta-label">
                      Branch & Pinned Commit
                    </label>
                    <select
                      id="selected-branch-select"
                      className="cs-select cs-mono"
                      value={selectedBranch}
                      onChange={(e) => {
                        const nextBranch = e.target.value;
                        setSelectedBranch(nextBranch);
                        void loadSource(selectedRepo, nextBranch, "");
                      }}
                    >
                      {branches.map((branch) => (
                        <option key={branch.name} value={branch.name}>
                          {branch.name} ({shortCommitSha(branch.commit_sha, 8)})
                          {branch.protected ? " [protected]" : ""}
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
                        activeBranchRecord.commit_sha
                      );
                    }}
                  >
                    {submittingRepoId === selectedRepo.id
                      ? "Starting..."
                      : "Verify Selected Branch"}
                  </button>
                </div>
              )}

              {loadingSource ? (
                <LoadingState
                  title="Loading repository source"
                  description="Retrieving directory tree or file contents..."
                />
              ) : sourceError ? (
                <ErrorState
                  title="Unable to retrieve repository source"
                  description={formatApiErrorMessage(sourceError)}
                  onRetry={() => void loadSource(selectedRepo, selectedBranch, "")}
                />
              ) : sourceData ? (
                <div className="cs-stack">
                  <div className="cs-row-between">
                    <span className="cs-help cs-mono">
                      Source ({sourceData.ref}): /{sourceData.path || "(root)"}
                    </span>
                    {sourceData.path ? (
                      <button
                        type="button"
                        className="cs-button"
                        onClick={() => {
                          const parts = sourceData.path.split("/").filter(Boolean);
                          parts.pop();
                          void loadSource(
                            selectedRepo,
                            selectedBranch,
                            parts.join("/")
                          );
                        }}
                      >
                        Up
                      </button>
                    ) : null}
                  </div>
                  {sourceData.kind === "tree" ? (
                    <ul className="cs-file-tree-list">
                      {sourceData.entries.map((entry) => (
                        <li key={entry.path}>
                          <button
                            type="button"
                            className="cs-file-entry cs-mono"
                            aria-label={entry.type === "dir" ? `${entry.name}/` : entry.name}
                            onClick={() =>
                              void loadSource(selectedRepo, selectedBranch, entry.path)
                            }
                          >
                            <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                              {entry.type === "dir" ? (
                                <Folder size={13} aria-hidden="true" />
                              ) : (
                                <FileText size={13} aria-hidden="true" />
                              )}
                              <span>{entry.type === "dir" ? `${entry.name}/` : entry.name}</span>
                            </span>
                            {typeof entry.size === "number" && entry.type !== "dir" ? (
                              <span className="cs-help">{entry.size} B</span>
                            ) : null}
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="cs-repo-workspace-grid">
                      {treeSnapshot && treeSnapshot.kind === "tree" ? (
                        <ul className="cs-file-tree-list">
                          {treeSnapshot.entries.map((entry) => {
                            const isSelectedFile = sourceData.path === entry.path;
                            return (
                              <li key={entry.path}>
                                <button
                                  type="button"
                                  className={`cs-file-entry cs-mono${
                                    isSelectedFile ? " cs-file-entry--active" : ""
                                  }`}
                                  aria-pressed={isSelectedFile}
                                  onClick={() =>
                                    void loadSource(selectedRepo, selectedBranch, entry.path)
                                  }
                                >
                                  <span style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                                    {entry.type === "dir" ? (
                                      <Folder size={13} aria-hidden="true" />
                                    ) : (
                                      <FileText size={13} aria-hidden="true" />
                                    )}
                                    <span>{entry.type === "dir" ? `${entry.name}/` : entry.name}</span>
                                  </span>
                                </button>
                              </li>
                            );
                          })}
                        </ul>
                      ) : null}
                      <CodePreviewPanel
                        filePath={sourceData.path}
                        content={sourceData.content ?? ""}
                        sizeBytes={sourceData.size}
                        truncated={sourceData.truncated}
                      />
                    </div>
                  )}
                </div>
              ) : null}
            </section>
          )}
        </div>
      )}
    </section>
  );
}
