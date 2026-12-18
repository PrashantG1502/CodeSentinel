# CodeSentinel 2.0 — Milestone 4.2: Branch Reconciliation & Frontend Architecture Audit

**Audit Date:** 2026-12-16  
**Auditor:** Member 2 (Frontend Architecture & Integration Audit)  
**Scope:** Read-only comparison across local `nikhil`, local `main`, `origin/integration/full-project`, and `origin/main`  
**Classification Legend:** `CONFIRMED` · `LIKELY` · `NOT VERIFIED` · `BLOCKED`

---

## 1. Verified Git State

All observations below were verified directly via read-only Git commands (`git rev-parse`, `git status`, `git branch -vv`, `git log`, `git diff`) without mutating branches or fetching:

| Item | Observed State | Classification |
|---|---|---|
| Checked-out branch & `HEAD` | `nikhil` at `9fdae55772f5c59800f0c7dcc2d584d60ec763ea` (`feat(frontend): complete milestone 3 app shell and UI components`) | **CONFIRMED** |
| Working-tree status | Only 1 untracked file: `?? docs/MILESTONE_4_READINESS_AUDIT.md` (`git ls-files` confirms untracked); zero modified tracked files | **CONFIRMED** |
| Local `main` | `af8c53e` (`chore: add CodeSentinel project documentation`) — **29 commits behind `origin/main`** | **CONFIRMED** |
| Local `nikhil` vs `origin/nikhil` | `origin/nikhil` is at `49418e7` (`Merge pull request #5 from PrashantG1502/main`), **4 commits ahead** of local `nikhil` (`9fdae55`); `origin/nikhil..nikhil` is empty (zero unpushed local commits) | **CONFIRMED** |
| `origin/integration/full-project` | At `79173f8` (`All changes done`) — contains PR #2 (`4c88629`), PR #3 (`2ad15ca`), Member 4 AI (`0cddcaa`), backend/runner hardening (`fabec92`), and Phase 15 frontend reconciliation (`3f96458`, `c90a361`) | **CONFIRMED** |
| `origin/main` | At `af1b4f2` (`Fix backend test conftest imports`) — **already merged `origin/integration/full-project`** (`6684b8e`) plus PR #8 (`prashant`), PR #9 (`prakhar`, adding `backend/failure_analysis/`), PR #10 (`nikhil`), `15ea585`, and `af1b4f2` | **CONFIRMED** |
| `origin/main..origin/integration/full-project` | Empty (zero commits on `integration/full-project` missing from `origin/main`) | **CONFIRMED** |
| `origin/integration/full-project..origin/main` | 12 commits (`af1b4f2`, `15ea585`, `6684b8e`, `58fa4e9`, `6e600dd`, `a42f579`, `29fb70b`, `f8b82ce`, `fc80737`, `317c7a8`, `49418e7`, `7b9f202`), adding 19 files (`+2304/-6`, including `backend/failure_analysis/` and docs updates) | **CONFIRMED** |
| `origin/main..main` / `origin/main..nikhil` | Empty — neither local `main` nor local `nikhil` has any committed work absent from `origin/main` | **CONFIRMED** |

**Key takeaway:** **`origin/main` (`af1b4f2`)** is a strict superset of `origin/integration/full-project` (`79173f8`), `origin/nikhil` (`49418e7`), local `nikhil` (`9fdae55`), and local `main` (`af8c53e`). Its `frontend/` tree (`39` changed files vs `9fdae55`) is identical to `origin/integration/full-project:frontend/`.

---

## 2. Branch Comparison

| Branch | Head Commit | Frontend State | Backend / Runner / AI State | Integration Verdict |
|---|---|---|---|---|
| Local `main` | `af8c53e` | None (Phase 0 docs only) | None | Stale local pointer (**CONFIRMED**) |
| Local `nikhil` | `9fdae55` | Milestones 1–3 only (foundation, `VerificationGateway`, `usePolling`, `AppShell`, 11 reusable components, placeholder pages, 36 tests) | PR #1 `contracts/`, `backend/`, `runner/` only (missing Phase 14–16 endpoints & AI) | Outdated vs `origin/main` (**CONFIRMED**) |
| `origin/integration/full-project` | `79173f8` | Full integrated UI (`DashboardPage`, `NewRunPage`, `RunDetailPage`, `FindingDetailModal`, `FindingsPanel`, `AiAnalysisPanel`, `SignInNoticePage`, `api/runs.ts`, `api/client.ts`) + orphaned Milestone 2/3 files | Phase 14–16 backend, `ai/codesentinel_ai`, runner, `demo-fixtures/` | Superseded by `origin/main` (**CONFIRMED**) |
| **`origin/main`** | **`af1b4f2`** | Identical `frontend/` to `origin/integration/full-project` (`79173f8`) | Same as integration branch **plus** `backend/failure_analysis/` (`fc80737` / PR #9) & test conftest fix (`af1b4f2`) | **Primary integration target** (**CONFIRMED**) |

---

## 3. Frontend Architecture Comparison (Local `nikhil` vs `origin/main`)

Commit `3f96458` (`feat(frontend): reconcile Nikhil foundation with Phase 15 backend integration`) merged Member 2's Milestone 2/3 files side-by-side with the integrated Phase 15 UI rather than unifying them, leaving **two parallel frontend architectures** inside `frontend/src/` on `origin/main`:

### 3.1 API Layer
| File | Origin | Responsibility & Consumers on `origin/main` | Status |
|---|---|---|---|
| `frontend/src/api/client.ts` | Integration (`3f96458`) | Active HTTP client (`getApiBaseUrl`, `buildApiUrl`, `requestJson`, `CodeSentinelApiError`, sessionStorage bearer token, `credentials: "include"`). Imported by `api/runs.ts`, `api/auth.ts`, `ErrorBanner.tsx`, `SettingsPage.tsx`, `SignInNoticePage.tsx`, `phase15Integration.test.tsx`. | **CONFIRMED** (Active) |
| `frontend/src/api/runs.ts` | Integration (`3f96458`) | Active typed endpoint client (`fetchHealth`, `listRuns`, `createRun`, `getRunStatus`, `getRunResults`, `getRunFindings`, `updateFindingStatus`, `getRunAiAnalysis`, `cancelRun`). Imported by `AppShell.tsx`, `DashboardPage.tsx`, `NewRunPage.tsx`, `RunDetailPage.tsx`. | **CONFIRMED** (Active) |
| `frontend/src/api/auth.ts` | Integration (`3f96458`) | Active OAuth/session client (`fetchAuthProviders`, `fetchCurrentUser`, `logoutSession`, `getOAuthStartUrl`). Imported by `AppShell.tsx`, `SignInNoticePage.tsx`. | **CONFIRMED** (Active) |
| `frontend/src/api/http.ts` | `nikhil` (`9fdae55`) | Unused by pages; features `AbortSignal` forwarding + `timeoutMs` abort timer (missing in `api/client.ts`). Tested by `http.test.ts` and `usePolling.ts`. | **CONFIRMED** (Orphaned from pages) |
| `frontend/src/api/errors.ts` | `nikhil` (`9fdae55`) | Unused by pages; classifies `network_unavailable`, `timeout`, `aborted`, `invalid_response`, `unconfigured_endpoint`. Tested by `http.test.ts`. | **CONFIRMED** (Orphaned from pages) |
| `frontend/src/api/config.ts` | `nikhil` (`9fdae55`) | Unused by pages; reads `VITE_API_BASE_URL`, `VITE_POLL_INTERVAL_MS`, `VITE_DEMO_MODE`. Tested by `http.test.ts`. | **CONFIRMED** (Orphaned from pages) |
| `frontend/src/api/verificationGateway.ts` | `nikhil` (`9fdae55`) | `PendingContractVerificationGateway` stub; no longer needed once unified with `api/runs.ts`. Only imported by `http.test.ts` and `useVerificationRunPolling.ts`. | **CONFIRMED** (Superseded) |

### 3.2 Types
- **`frontend/src/types/contracts.ts` (`origin/main`):** Authoritative active frontend DTOs mirroring `contracts/codesentinel_contracts/` (`RunCreateRequest`, `RunStatusResponse`, `RunResultsResponse`, `Finding`, `TestCheck`, `RunMetrics`) AND `backend/app/schemas/__init__.py` (`RunListResponse`, `PersistedFinding`, `RunFindingsListResponse`, `FindingUpdateRequest`, `RunAiAnalysisResponse`, `AuthenticatedUserResponse`, `AuthProvidersStatusResponse`). Used by all active pages and components (**CONFIRMED**).
- **`frontend/src/domain/verification.ts` (`nikhil`):** Provisional camelCase UI models (`VerificationRunDetail`, `TestCounts` with `skipped` instead of `checks_error`, `ProposedFix`, `RetestResult`) created before Member 1's contract landed. Imported only by Milestone 2/3 components, `verificationGateway.ts`, `useVerificationRunPolling.ts`, and `safeText.ts` (**CONFIRMED**).

### 3.3 Hooks
- **`origin/main` active pages (`RunDetailPage.tsx` lines 506–515)** do **not** use `usePolling.ts` or `useVerificationRunPolling.ts`; instead `RunDetailPage.tsx` uses a raw `window.setInterval(..., 2000)` without `AbortController` or overlapping-request protection (**CONFIRMED**).
- **`frontend/src/hooks/usePolling.ts` (`nikhil`):** Sequential `setTimeout` + `AbortController` cleanup on unmount/key-change, tested in `useVerificationRunPolling.test.tsx`. Stronger polling implementation than `RunDetailPage.tsx`'s `setInterval`, currently unused by active pages (**CONFIRMED**).
- **`frontend/src/hooks/useRecentRuns.ts` & `useTheme.ts` (`origin/main`):** Active hooks used by `DashboardPage`, `NewRunPage`, `RunDetailPage`, and `App.tsx` (**CONFIRMED**).

---

## 4. Duplicate-File Analysis (With Import Evidence)

| Active Integration File (`origin/main`) | Milestone 2/3 Counterpart | Import / Usage Evidence on `origin/main` | Recommendation |
|---|---|---|---|
| `components/common/StatusBadge.tsx` (`JobStatusBadge`, `TestOutcomeBadge`, `SeverityBadge`) | `components/status/JobStatusBadge.tsx`, `TestOutcomeBadge.tsx` | `RecentRunsTable.tsx`, `RunDetailPage.tsx`, `ChecksTable.tsx`, `FindingsPanel.tsx`, `FindingDetailModal.tsx` all import `common/StatusBadge`; `status/*` only imported by `StatusBadges.test.tsx` | Keep one unified `JobStatusBadge`/`TestOutcomeBadge` (preserve accessible `aria-label`s from `status/*` + `data-testid` from `common/StatusBadge`) (**CONFIRMED**) |
| `components/common/EmptyState.tsx` | `components/states/EmptyState.tsx` | `DashboardPage` imports `common/EmptyState`; `RepositoriesPage` imports `states/EmptyState`; `States.test.tsx` tests `states/*` | Consolidate into one `EmptyState` and keep `DisconnectedState` / `UnverifiedState` for runner-offline & unverified UI states (**CONFIRMED**) |
| `components/common/ErrorBanner.tsx` | `components/states/ErrorState.tsx` | `DashboardPage`, `NewRunPage`, `RunDetailPage`, `FindingDetailModal`, `SignInNoticePage` import `ErrorBanner`; `ErrorState` only used in `AiExplanationPanel` & `States.test.tsx` | Merge `ErrorBanner` (supports `401`/`403`/`429`/`requestId`/details) as the primary error component (**CONFIRMED**) |
| `components/common/LoadingSkeleton.tsx` | `components/states/LoadingState.tsx` | Active pages use `LoadingSkeleton`; `LoadingState` only used in `AiExplanationPanel` & `States.test.tsx` | Keep `LoadingSkeleton` (and retain `role="status"` accessibility) (**CONFIRMED**) |
| `components/runs/LogsViewer.tsx` | `components/verification/SafeLogViewer.tsx` (+ `utils/safeText.ts`) | `RunDetailPage` uses `LogsViewer` (renders `<pre className="code-block">{logsExcerpt}</pre>` directly); `SafeLogViewer` adds ANSI stripping + line counting + client bounding | Wire `sanitizeLogText` into `LogsViewer` or replace `LogsViewer` with `SafeLogViewer` (**CONFIRMED**) |
| `components/findings/FindingsPanel.tsx` + `FindingDetailModal.tsx` | `components/verification/FindingsList.tsx` | `RunDetailPage` uses `FindingsPanel` (supports provenance/triage filters, modal inspect, `PATCH` status transitions); `FindingsList` is read-only and unused by pages | Retire `FindingsList` in favor of `FindingsPanel` + `FindingDetailModal` (**CONFIRMED**) |
| `components/runs/AiAnalysisPanel.tsx` | `components/verification/AiExplanationPanel.tsx` | `RunDetailPage` uses `AiAnalysisPanel` (matches `RunAiAnalysisResponse`, separates `Verified Execution Facts` vs `AI Suggestion Summary`); `AiExplanationPanel` unused by pages | Retire `AiExplanationPanel` in favor of `AiAnalysisPanel` (**CONFIRMED**) |
| `styles/global.css` (`.app-shell`, `.card`, `.badge`) | `components/layout/AppShell.css` (`.cs-shell`), `components/ui.css` (`.cs-card`) | `AppShell.tsx` on `origin/main` switched to `global.css` classes; `AppShell.css` is imported nowhere (`ui.css` only imported by `RepositoriesPage.tsx` and unused `states/*`/`status/*`/`verification/*`) | Remove orphaned `AppShell.css` / `ui.css` once `RepositoriesPage` and retained state components use `global.css` classes (**CONFIRMED**) |
| `api/client.ts` + `api/runs.ts` | `api/http.ts` + `api/errors.ts` + `api/config.ts` + `api/verificationGateway.ts` | All active pages use `client.ts` + `runs.ts`; `http.ts` / `verificationGateway.ts` unused by pages | Port `http.ts`'s `AbortSignal` + `timeoutMs` into `client.ts`, then remove `verificationGateway.ts` / `http.ts` / `errors.ts` (**CONFIRMED**) |

---

## 5. Page-by-Page Feature Status (`origin/main`)

| Component / Page | Implemented Behavior | API Endpoints Used | States Handled (Load/Empty/Err/Disconn) | Real vs Mock | Test Coverage | Missing Functionality |
|---|---|---|---|---|---|---|
| `DashboardPage.tsx` | Filterable (`job_status`, `test_outcome`) & paginated (`limit=10`) runs list, page summary stats, run UUID lookup, link to `/run/new` | `GET /api/v1/runs` | Loading (`LoadingSkeleton`), Empty (`EmptyState`), Error (`ErrorBanner` + Retry); **no runner-disconnected indicator** | Real API calls (**CONFIRMED**) | `dashboard.test.tsx`, `phase15Integration.test.tsx` (mocked `fetch`) | Repo/demo-fixture quick selection; runner health/online status; page-vs-total stat clarity |
| `NewRunPage.tsx` + `RunSubmissionForm.tsx` | Form for `repo_url` (HTTP/HTTPS, no embedded creds), 40-char `commit_sha`, `branch`, `timeout_seconds` (`5..600`), `checks_requested`, `idempotency_key`; navigates to `/run/:id` | `POST /api/v1/runs` | Submitting disabled state, field validation errors, `ErrorBanner` | Real API calls (**CONFIRMED**) | `runSubmission.test.tsx` (mocked `fetch`) | No repository or `demo-fixtures/basic_pytest` preset selector; no pre-fill from a prior failed run for re-verification |
| `RunDetailPage.tsx` | Displays `JobStatusBadge`, `TestOutcomeBadge`, `commit_sha`, `repo_url`, `branch`, `runner_id`, `updated_at`, metrics, checks, findings, logs, AI analysis; polls every 2s until terminal; Cancel button | `GET /api/v1/runs/{id}`, `/results`, `/findings`, `/ai-analysis`, `POST /cancel`, `PATCH /api/v1/findings/{id}` | Loading skeleton, `ErrorBanner` for status/results/cancel, `alert-warning` for `error_code`/`error_message`, empty checks/logs/findings; **silently swallows `/findings` & `/ai-analysis` errors via `Promise.allSettled`** | Real API calls (**CONFIRMED**) | `runDetail.test.tsx`, `phase15Integration.test.tsx` (mocked `fetch`) | Uses `setInterval` without `AbortController`; no explicit `DisconnectedState` banner; no proposed diff viewer; no "Re-verify / Re-run" button |
| `RepositoriesPage.tsx` | Renders `Repositories workspace placeholder` via `states/EmptyState` | None | Static placeholder only | None (**CONFIRMED**) | `App.test.tsx` | Workspace/repository listing & demo-fixture launcher not implemented |
| `SettingsPage.tsx` | Theme preference toggle (`system`, `light`, `dark`) + displays `getApiBaseUrl()` | None | Static UI | Real config readout (**CONFIRMED**) | `dashboard.test.tsx` (theme toggle via header) | Polling interval / runner status diagnostics |
| `FindingDetailModal.tsx` & `FindingsPanel.tsx` | Filter findings by provenance (`verified` vs `ai`), `status`, `severity`, text search; modal shows details, snippet (`<pre>`), suggestion, and `Accept Fix` / `Mark Fixed` / `Dismiss` / `Reopen` buttons | `PATCH /api/v1/findings/{id}` via callback | Empty list/filter messages, saving disabled state, `ErrorBanner` in modal | Real API calls (**CONFIRMED**) | `runDetail.test.tsx`, `phase15Integration.test.tsx` | No structured unified patch diff review or apply/re-test trigger |
| `AiAnalysisPanel.tsx` | Displays `analysis_status`, `provider`/`model`, `AI Suggestion Summary`, `rejected_ungrounded_count`, and deterministic `Verified Execution Facts` | Reads `RunAiAnalysisResponse` from `RunDetailPage` | Handles `null` (`awaiting completion` vs `unavailable`), `completed`/`degraded`/`skipped` | Real API data (**CONFIRMED**) | `phase15Integration.test.tsx` | Does not surface `/ai-analysis` fetch failure distinctly from `null`; `ai_findings` array is omitted from panel (relies on `FindingsPanel`) |

---

## 6. API & Contract Compatibility (`origin/main`)

1. **Public Run Endpoints (`backend/app/api/v1/runs.py` vs `frontend/src/api/runs.ts` & `types/contracts.ts`):**
   - `GET /api/v1/runs` (`limit`, `offset`, `job_status`, `test_outcome`, `repo_url`, `commit_sha`, `workspace_id` -> `RunListResponse`): **MATCHES** (`runs.ts` lines 44–56, `contracts.ts` lines 149–155) (**CONFIRMED**).
   - `POST /api/v1/runs` (`RunCreateRequest` -> `RunCreateResponse`): **MATCHES** (`RunSubmissionForm.tsx` lines 77–87, `contracts.py` / `runs.py` lines 30–52) (**CONFIRMED**).
   - `GET /api/v1/runs/{run_id}`, `GET /api/v1/runs/{run_id}/results`, `POST /api/v1/runs/{run_id}/cancel`: **MATCHES** (**CONFIRMED**).
   - `GET /api/v1/runs/{run_id}/findings` & `PATCH /api/v1/findings/{finding_id}`: **MATCHES** (`findings_service.py` line 32 populates both `id=record.id` and `finding_id=record.id`, matching `FindingDetailModal.tsx` line 287 `finding.finding_id`) (**CONFIRMED**).
   - `GET /api/v1/runs/{run_id}/ai-analysis`: **MATCHES** `RunAiAnalysisResponse` in `backend/app/schemas/__init__.py` lines 88–100 (**CONFIRMED**).
2. **Job Status vs. Test Outcome:** Strictly separated across `contracts/enums.py`, `backend`, `runner`, and `frontend/src/components/common/StatusBadge.tsx` (**CONFIRMED**).
3. **Auth & Error Handling:** `ErrorBanner.tsx` handles `CodeSentinelApiError` (`{error: {code, message, details, request_id}}`), `401`, `403`, `429` (`Retry-After`), and `status: 0` network errors, matching `backend/app/core/errors.py` (**CONFIRMED**).
4. **Detected Mismatches & Gaps:**
   - **Duplicate AI modules on `origin/main`:** `backend/app/services/findings_service.py` line 10 imports `ai/codesentinel_ai` (`AiAnalysisReport`, `VerifiedFact`), while PR #9 added an unconnected `backend/failure_analysis/` package (`schemas.py` has `PatchFile` / `FailureAnalysisResponse` not wired into `backend/app/main.py` or `runs.py`) (**CONFIRMED**).
   - **`RunStatusResponse` vs `RunDetailPage.tsx` (lines 459–462):** `RunDetailPage.tsx` calls `getRunResults(runId)` on every 2s poll tick alongside `getRunStatus(runId)`, even while `job_status` is `queued`/`running` (**CONFIRMED**).
   - **No `RunnerStatus` / `Repositories` / `Patch` / `Re-test` backend endpoints:** Neither `backend/app/api/v1/` nor `frontend` has a repository/fixture catalog API, proposed-patch diff API, or re-test endpoint (`parent_run_id`). On `RunDetailPage.tsx`, `PATCH /api/v1/findings/{id}` only updates triage `status` (`open | accepted | dismissed | fixed`), it does not apply code patches or launch re-verification (**CONFIRMED**).
   - **Frontend `usePolling` not wired:** `RunDetailPage.tsx` lines 506–515 uses `setInterval` without `AbortController`, whereas `hooks/usePolling.ts` already implements abort-safe sequential polling (**CONFIRMED**).
   - **`contracts/` vs `backend/app/schemas/__init__.py`:** `RunListResponse`, `PersistedFindingResponse`, `RunAiAnalysisResponse`, and auth schemas live in `backend/app/schemas/__init__.py` rather than `contracts/codesentinel_contracts/` (**CONFIRMED**).

---

## 7. Test Execution Results & Blockers

### Executed During This Audit (Local `nikhil` `9fdae55`, `frontend/`)
| Command | Result | Details |
|---|---|---|
| `npm.cmd run typecheck` (`tsc -b --noEmit`) | **CONFIRMED PASS** | Exit `0`, 0 errors |
| `npm.cmd test` (`vitest run`) | **CONFIRMED PASS** | Exit `0`, **8 files / 36 tests passed** (`App.test.tsx`, `VerificationComponents.test.tsx`, `States.test.tsx`, `StatusBadges.test.tsx`, `useVerificationRunPolling.test.tsx`, `http.test.ts`, `safeText.test.ts`, `verification.test.ts`) |
| `npm.cmd run build` (`tsc -b && vite build`) | **CONFIRMED PASS** | Exit `0`, `dist/index.html` (`0.42 kB`), CSS (`11.93 kB`), JS (`274.02 kB`) |

### `origin/main` Test Suites (Not Executed Locally)
| Suite | Status on This Host | Evidence / Blocker |
|---|---|---|
| `origin/main:frontend` (`__tests__/api.test.ts`, `dashboard.test.tsx`, `runSubmission.test.tsx`, `runDetail.test.tsx`, `phase15Integration.test.tsx`) | **NOT VERIFIED** | Not checked out on local branch; requires `@testing-library/user-event` (`^14.6.0`, declared in `origin/main:frontend/package.json` but not installed in local `node_modules/`) |
| `contracts/`, `backend/`, `runner/`, `ai/` (`pytest`) | **BLOCKED** | Earlier host checks confirmed no Python `>=3.11` interpreter, no PostgreSQL (`psql`), and no Docker Engine (`docker`) installed locally (`python.exe`/`py.exe` hit Windows Store stub OS error `1920`) |

---

## 8. Recommended Merge / Sync Strategy

**Treat `origin/main` (`af1b4f2`) as the authoritative integration baseline** (it already contains `origin/integration/full-project` `79173f8`, PR #2, PR #3, PR #8, PR #9, PR #10, and `af1b4f2`).

1. **Preserve local untracked audit docs safely:** Keep `docs/MILESTONE_4_READINESS_AUDIT.md` and `docs/MILESTONE_4_2_RECONCILIATION_AUDIT.md` (commit them on a docs/reconciliation branch or move aside temporarily before switching/pulling).
2. **Fast-forward local `main` and `nikhil` (human-executed, after approval):**
   - Since local `main` (`af8c53e`) and local `nikhil` (`9fdae55`) have **zero local commits absent from `origin/main`**, both fast-forward cleanly to `origin/main` (`af1b4f2`) without losing any code!
   - Create a dedicated reconciliation branch from updated `main` (e.g., `feat/frontend-reconcile`) for Milestone 4.3 cleanup.
3. **Install newly added frontend devDependency:** Run `npm.cmd install` in `frontend/` after syncing to install `@testing-library/user-event` (`^14.6.0`) required by `origin/main`'s integration tests.

---

## 9. Recommended Frontend Consolidation Order

1. **Sync & Baseline Verification:** Fast-forward/branch from `origin/main`, run `npm.cmd install`, and run `npm.cmd run typecheck && npm.cmd test && npm.cmd run build` to verify all 13 frontend test suites pass.
2. **Unify HTTP Client & Polling Safety (Zero Visual Regression):**
   - Port `AbortSignal` + `timeoutMs` from `api/http.ts` into `api/client.ts`.
   - Replace `RunDetailPage.tsx`'s `window.setInterval` with `usePolling` (sequential `setTimeout` + unmount/runId abort) and only fetch `/results` once `statusData` is claimed/running/terminal or on change.
   - Surface `/findings` and `/ai-analysis` errors cleanly instead of swallowing them in `Promise.allSettled`.
3. **Consolidate Duplicate Components & CSS:**
   - Keep `common/StatusBadge.tsx`, `common/ErrorBanner.tsx`, `common/EmptyState.tsx`, `common/LoadingSkeleton.tsx`, `findings/FindingsPanel.tsx`, `findings/FindingDetailModal.tsx`, `runs/AiAnalysisPanel.tsx`.
   - Wire `sanitizeLogText` from `utils/safeText.ts` into `runs/LogsViewer.tsx` (plus line-count/truncation indicator).
   - Keep `states/DisconnectedState.tsx` & `states/UnverifiedState.tsx`, styled with `styles/global.css` classes, and integrate them into `DashboardPage` (API/runner error) and `RunDetailPage` (`SANDBOX_UNAVAILABLE` / `unverified` outcome).
   - Remove unused orphaned files (`api/verificationGateway.ts`, `api/http.ts`, `api/errors.ts`, `api/config.ts`, `domain/verification.ts`, `components/status/*`, `components/verification/*`, `components/layout/AppShell.css`, `components/ui.css`, `hooks/useVerificationRunPolling.ts`) once their tests/behaviors are migrated onto the active modules.
4. **Complete Missing MVP UX Workflows:**
   - Implement `RepositoriesPage.tsx` + quick-select presets on `NewRunPage.tsx` (e.g., curated sample repo / `demo-fixtures/basic_pytest` guidance).
   - Add a **"Re-verify / Re-run"** action on `RunDetailPage.tsx` that navigates to `/run/new` pre-populated with `repo_url`, `branch`, `checks_requested`, and `timeout_seconds` so the developer can paste the fix commit SHA and prove the fix worked.
   - Add client-side `TestCounts` / duration formatting (`formatDurationMs`, `shortCommitSha`) using `utils/formatters.ts`.

---

## 10. Risks and Rollback Considerations

| Risk | Severity | Mitigation & Rollback |
|---|---|---|
| `@testing-library/user-event` missing until `npm.cmd install` runs after sync | **Medium** | Run `npm.cmd install` immediately after syncing `origin/main` before running `npm.cmd test`. |
| Removing orphaned Milestone 2/3 files drops test coverage for XSS log sanitization, abort-on-unmount polling, or `DisconnectedState` | **High** | Migrate those assertions into `LogsViewer`, `RunDetailPage`, `ErrorBanner`, and `client.ts` tests **before** deleting any orphaned file. |
| Backend has two unconnected AI modules (`ai/codesentinel_ai` vs `backend/failure_analysis`) | **Medium** | Keep `frontend` strictly bound to the active `/api/v1/runs/{run_id}/ai-analysis` (`RunAiAnalysisResponse`) endpoint already wired in `backend/app/api/v1/runs.py`; flag `backend/failure_analysis` to Members 1 & 4. |
| Local host lacks Python 3.11+, PostgreSQL, and Docker for live E2E smoke tests | **High** | Verify frontend against mocked contract tests locally, then run full-stack verification on a Python+Postgres+Docker host before demo freeze. |
| **Rollback:** Clean Git branch separation | **Low** | Because `main` / `nikhil` will fast-forward cleanly and consolidation happens on `feat/frontend-reconcile`, reverting any step is a single `git reset` or branch switch without touching `origin/main`. |

---

## 11. Sequenced Implementation Plan & Acceptance Criteria

| Step | Task | Acceptance Criteria |
|---|---|---|
| **1** | Sync local repo to `origin/main` (`af1b4f2`) & install `@testing-library/user-event` | `git status` clean; `npm.cmd test` runs all existing `origin/main` frontend tests (`13` files) and passes; `vite build` succeeds. |
| **2** | Harden `api/client.ts` (timeout + `AbortSignal`) & convert `RunDetailPage.tsx` polling to abort-safe `usePolling` | No overlapping requests during slow responses; in-flight fetches abort on unmount/route change; verified by unit tests with fake timers. |
| **3** | Consolidate UI components, integrate `sanitizeLogText` + `DisconnectedState` + `UnverifiedState`, and prune orphaned Milestone 2/3 files | Zero duplicate component directories; `LogsViewer` strips ANSI/control chars and renders HTML as literal text; `SANDBOX_UNAVAILABLE` / `unverified` show clear warning/disconnected states; no orphaned CSS files. |
| **4** | Implement `RepositoriesPage.tsx` + fixture/repo preset + `Re-verify Fix` flow from `RunDetailPage` to `NewRunPage` | User can pick a repo/fixture, start a run, inspect failure/logs/findings/AI, click Re-verify with pre-filled config, submit a fix SHA, and confirm `completed` + `passed`. |
| **5** | Final validation & full-stack smoke check (with Members 1, 3, 4 on Docker/PG host) | `typecheck`, `vitest`, `vite build`, and live end-to-end demo script all pass without console errors or fabricated success states. |
