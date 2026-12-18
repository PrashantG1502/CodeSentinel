# CodeSentinel 2.0 — Milestone 4.1 Post-Merge Readiness Audit

**Audit Date:** 2026-12-15  
**Auditor:** Member 2 (Frontend Owner) — Read-only Post-Merge Inspection  
**Classification Legend:** `PASS` (Implemented & verified) · `PARTIAL` (Implemented but incomplete/unverified) · `FAIL` (Broken/incorrect) · `NOT IMPLEMENTED` (Missing) · `BLOCKED` (Missing runtime/dependency/external prerequisite)

---

## A. Executive Summary

**Overall Integration Verdict: NOT READY FOR FULL INTEGRATION (`PARTIAL` / `BLOCKED`)**

The merged codebase shows **strong engineering quality inside individual modules**:
- `contracts/` (`codesentinel_contracts`), `backend/` (FastAPI + SQLAlchemy 2 + Alembic), and `runner/` (Docker-isolated Option A worker) share a strict, well-aligned Pydantic v2 contract with clean separation of `JobStatus` vs `TestOutcome`, idempotency, commit-SHA pinning, and fail-closed sandbox checks.
- `frontend/` passes TypeScript typecheck, 36 Vitest unit/component tests, and production Vite build with zero fabricated results.

However, **four critical blockers prevent end-to-end integration and demo execution today**:
1. **Local runtime prerequisites missing (`BLOCKED`):** Python `>=3.11`, PostgreSQL, and Docker Engine are not installed/accessible on this host, so `contracts`, `backend`, and `runner` test suites could not be executed here.
2. **Backend/Contracts missing endpoints required by the Frontend (`NOT IMPLEMENTED` / `FAIL`):** `backend/` has no `GET /api/v1/runs` (list runs), no repository/fixture selection endpoint, no runner-health/status readout, and no AI analysis / proposed-patch / re-test endpoints. Frontend still uses `PendingContractVerificationGateway`.
3. **Runner submits empty `findings=[]` (`PARTIAL`):** `RunnerWorker` executes checks in Docker and captures `logs_excerpt`, but never parses test/lint output into `Finding` records (`findings=[]`, `findings_count=0` in `runner/codesentinel_runner/worker.py`), and no demo fixture repository exists.
4. **Git branch & `.gitignore` baseline discrepancy (`FAIL`):** Local `HEAD` is `nikhil` (`9fdae55`), while local `main` and cached `origin/main` still point to `af8c53e` (Phase 0 docs only), and root `.gitignore` ignores `runner/`.

---

## B. Repository Baseline

| Check | Observed Value | Status |
|---|---|---|
| Checked-out branch | `nikhil` (commit `9fdae55`) — **not `main`** | **FAIL** (vs expected `main`) |
| Local `main` commit | `af8c53e` (`chore: add CodeSentinel project documentation`) | **FAIL** (stale vs merged code) |
| Cached remote refs | `origin/main` = `af8c53e`; `origin/prakhar` = `085a857` (PR #1 from `saumyaraj`); `origin/saumyaraj` = `80b6c3b` (`runner`) over `5d6bae6` (`contracts` + `backend`) | **PARTIAL** |
| Local working tree | Clean before this audit (`git status --short` empty) | **PASS** |
| Top-level modules present | `contracts/`, `backend/`, `runner/`, `frontend/`, `docs/`, `.env.example`, `PRD.md`, `README.md`, `AGENTS.md` | **PASS** |
| `.env` files present | Only `.env.example` and `frontend/.env.example` (no `.env` configured locally) | **NOT IMPLEMENTED** (setup needed) |

---

## C. Module Assessment

### 1. Shared Contracts (`contracts/`) — `PARTIAL` (Code `PASS`, Execution `BLOCKED`)
- **Implemented (`contracts/codesentinel_contracts/`):**
  - `enums.py`: `JobStatus` (`queued`, `claimed`, `running`, `completed`, `failed`, `cancelled`, `timed_out`), `TestOutcome` (`passed`, `failed`, `error`, `not_run`, `unverified`), `FindingSeverity` (`info`, `low`, `medium`, `high`, `critical`).
  - `runs.py`, `results.py`, `runner.py`, `limits.py`, `validators.py`: Strict `extra="forbid"` Pydantic v2 models, 40-char SHA-1 `CommitSha`, canonical UUIDs, relative path traversal validation, `http`/`https` `SafeRepoUrl` rejecting embedded credentials, timezone-aware ISO-8601 datetimes, bounded `logs_excerpt` (`65,536` chars), `findings` (`100`), `checks` (`200`).
  - `examples/` + `tests/test_contracts.py` + `tests/test_examples.py`: 12 JSON examples including `run_results_completed_failed_tests.json` proving `job_status="completed"` with `test_outcome="failed"`.
- **Gaps:** No schemas for `GET /api/v1/runs` list response, repositories/fixtures, runner connectivity/heartbeat status, AI analysis, proposed fix diffs, or re-test linkage.
- **Test execution:** **BLOCKED** (no Python `>=3.11` interpreter available locally).

### 2. Backend (`backend/`) — `PARTIAL` (Core Lifecycle `PASS` by inspection, Missing UI/AI endpoints, Execution `BLOCKED`)
- **Implemented (`backend/app/`):**
  - `main.py`: FastAPI app with CORS (`CORS_ORIGINS=http://localhost:3000`, `GET/POST/OPTIONS`), `X-Request-ID` middleware, structured exception handlers (`core/errors.py`).
  - `api/health.py`: `GET /health` checking PostgreSQL via `SELECT 1` (`200` / `503`).
  - `api/v1/runs.py` & `services/runs_service.py`: `POST /api/v1/runs` (idempotent via SHA-256 `request_fingerprint`), `GET /api/v1/runs/{run_id}`, `GET /api/v1/runs/{run_id}/results`, `POST /api/v1/runs/{run_id}/cancel` (`409` on completed/failed/timed_out).
  - `api/v1/runner.py` & `services/runner_service.py`: Bearer-protected (`hmac.compare_digest` in `api/deps.py`) `POST /api/v1/runner/claim` (`FOR UPDATE SKIP LOCKED`), `POST /api/v1/runner/runs/{run_id}/heartbeat`, `POST /api/v1/runner/runs/{run_id}/results` (idempotent via `submission_digest`, enforces `commit_sha` match and `MAX_LOG_BYTES`).
  - `db/models.py` & `alembic/versions/20261214_0001_initial_schema.py`: `users`, `workspaces` (placeholders), `verification_runs`, `run_results`.
- **Gaps & Risks:**
  - **Missing endpoints:** No `GET /api/v1/runs` list endpoint, no workspace/repository/fixture endpoint, no runner connectivity status endpoint, no AI analysis endpoint or DB table.
  - **No expired-lease reaper:** `record_heartbeat()` rejects expired leases with `409 LEASE_EXPIRED` (`runner_service.py` line 125), but no background reaper transitions crashed/abandoned jobs out of `claimed`/`running` into `failed`/`timed_out` or re-queues them.
  - **`VerificationRun.workspace_id` has no FK constraint** (`models.py` line 126).
- **Test execution:** **BLOCKED** (no Python `>=3.11` locally; no PostgreSQL instance for `@pytest.mark.postgres` or Alembic live migration).

### 3. Runner (`runner/`) — `PARTIAL` (Isolation Design Strong, Findings/Fixture Gaps, Execution `BLOCKED`)
- **Implemented (`runner/codesentinel_runner/`):**
  - `config.py`, `api_client.py`, `logging.py`: `RunnerSettings` (`SecretStr` token, fail-closed `require_auth_token()`), `RunnerApiClient` matching `codesentinel_contracts` endpoints with bounded retries on `submit_results`, `SensitiveDataFilter` redacting bearer tokens and URL credentials.
  - `workspace.py`: `GitWorkspaceManager` runs `git clone --no-checkout` with `core.hooksPath` empty dir, `core.symlinks=false`, `core.fsmonitor=false`, `protocol.file.allow=never`, `submodule.recurse=false`, `rev-parse HEAD == commit_sha` check, symlink walk rejection, guaranteed `finally` cleanup.
  - `detector.py` & `sandbox.py`: Immutable `SUPPORTED_CHECKS` (`pytest`, `ruff`, `unittest`, `npm_test`, `tsc`, `go_test`) executed with `shell=False` inside Docker (`--network=none`, `--cap-drop=ALL`, `--security-opt=no-new-privileges:true`, `--read-only`, `--user 65534:65534`, CPU/mem/PID/ulimit/tmpfs caps, read-only `/workspace`), fail-closed `SANDBOX_UNAVAILABLE` if Docker is unreachable.
- **Gaps & Risks:**
  - **Findings always empty (`worker.py` lines 264, 402, 411, 445):** Runner hardcodes `findings=[]` and `findings_count=0` instead of extracting structured findings from `pytest`/`ruff`/etc.
  - **Offline container tooling:** Default `python:3.12-slim` / `node:20-slim` images do not bundle `pytest` or `ruff`, and `--network=none` prevents runtime `pip install`; pre-built images with check tools are required.
  - **No local fixture support without HTTP git:** `contracts` requires `http://` or `https://` `repo_url` (`protocol.file.allow=never` blocks `file://`), and no demo fixture repository exists in the repo.
- **Test execution:** **BLOCKED** (no Python `>=3.11` and no Docker Engine installed locally).

### 4. Frontend (`frontend/`) — `PARTIAL` (Milestones 1–3 `PASS`, Backend Adapter & Core Pages `NOT IMPLEMENTED`)
- **Implemented (`frontend/src/`):**
  - React 19 + TypeScript 5.8 + Vite 6 + React Router 7 + Vitest.
  - Hybrid AppShell (`AppShell.tsx`), 11 reusable components (`JobStatusBadge`, `TestOutcomeBadge`, `TestCounts`, `SafeLogViewer`, `FindingsList`, `AiExplanationPanel`, `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState`), `usePolling` / `useVerificationRunPolling`, `requestJson`, `PendingContractVerificationGateway`, plain-text `sanitizeLogText` / `boundLogOutput`.
  - Placeholder pages only for `DashboardPage`, `RepositoriesPage`, `SettingsPage`; no Verification Details page, no fabricated successes, no browser secrets.
- **Gaps:** Not yet connected to `backend/` (`/api/v1/runs*`), and provisional domain types differ from `contracts/` (see Section F).
- **Test execution:** **PASS** (`tsc -b --noEmit`, `vitest run` 8 files / 36 tests, `vite build`).

### 5. AI Integration Readiness (Member 4) — `NOT IMPLEMENTED`
- **Available backend data:** `run_results` stores `summary`, `checks`, `findings` (currently `[]` from runner), `logs_excerpt` (`<=65,536` chars), `metrics`; `verification_runs` stores `repo_url`, `commit_sha`, `branch`, `job_status`, `test_outcome`, `error_code`, `error_message`.
- **Missing:** No `GEMINI_API_KEY` config in `backend/app/core/config.py`, no `ai_service.py`, no Pydantic analysis schema in `contracts/`, no DB persistence table/column, and no `/api/v1/runs/{run_id}/analysis` (or extended results) endpoint.
- **Recommended Boundary for Member 4:**
  - Server-side FastAPI service (`backend/app/services/ai_service.py`) reading `GEMINI_API_KEY` via `SecretStr` (never browser/runner/contracts).
  - Prompt wraps untrusted `logs_excerpt`, `findings`, and `repo_url` in strict delimiter blocks (mitigating prompt injection) and validates Gemini JSON output through a strict Pydantic `extra="forbid"` contract (`analysis_status`: `pending | ready | failed | unavailable`, `summary`, `root_cause`, `risk_notes`, optional `proposed_patch`, `generated_at`, `error_message`).
  - Failed/unavailable Gemini calls must degrade gracefully without altering `job_status` or `test_outcome`.

---

## D. Actual Post-Merge Test & Environment Results

| Module / Check | Command Executed | Outcome | Details / Blocker |
|---|---|---|---|
| **Frontend typecheck** | `npm.cmd run typecheck` (`tsc -b --noEmit`) | **PASS** | Exit `0`, 0 TypeScript errors. |
| **Frontend unit/component tests** | `npm.cmd test` (`vitest run`) | **PASS** | Exit `0`, **8 files / 36 tests passed** (`App.test.tsx`, `VerificationComponents.test.tsx`, `useVerificationRunPolling.test.tsx`, `States.test.tsx`, `StatusBadges.test.tsx`, `http.test.ts`, `safeText.test.ts`, `verification.test.ts`). |
| **Frontend production build** | `npm.cmd run build` (`tsc -b && vite build`) | **PASS** | Exit `0`, built `dist/index.html` (`0.42 kB`), CSS (`11.93 kB`), JS (`274.02 kB`). |
| **Shared contracts tests** | `python --version` / `uv python list --only-installed` | **BLOCKED** | Python `>=3.11` & `pytest` not installed locally (`python.exe`/`py.exe` are inaccessible Windows Store stubs, OS error 1920; `uv` reports 0 installed Pythons). |
| **Backend tests & Alembic** | Environment probe | **BLOCKED** | Blocked by missing Python `>=3.11` (`pytest`, `alembic`) and missing PostgreSQL (`psql` not found; live `@pytest.mark.postgres` tests require `TEST_DATABASE_URL`). |
| **Runner tests & Docker sandbox** | Environment probe (`docker --version`) | **BLOCKED** | Blocked by missing Python `>=3.11` (`pytest`) and missing Docker Engine/Desktop (`docker` not installed). |
| **Repo-level integration tests** | Repository search | **NOT IMPLEMENTED** | No cross-module E2E test suite exists yet. |

---

## E. Cross-Module Integration Map

| Step | Workflow Step | Source Files | Status | Tests | Missing / Mismatch |
|---|---|---|---|---|---|
| 1 | Frontend requests verification | `frontend/src/api/verificationGateway.ts`, `frontend/src/pages/DashboardPage.tsx` | **NOT IMPLEMENTED** | `http.test.ts` (mocked) | Still `PendingContractVerificationGateway`; no Dashboard form yet. |
| 2 | Backend validates & creates run | `backend/app/api/v1/runs.py`, `backend/app/services/runs_service.py` | **PARTIAL** (code `PASS`, execution `BLOCKED`) | `test_api_integration.py` (not run here) | Needs `repo_url` + 40-char `commit_sha`; no `GET /api/v1/runs` list endpoint. |
| 3 | Database persists run | `backend/app/db/models.py`, `20261214_0001_initial_schema.py` | **PARTIAL** | `test_postgres_specific.py` (not run here) | PostgreSQL not installed locally; `workspace_id` lacks FK. |
| 4 | Runner claims run | `runner/codesentinel_runner/worker.py`, `backend/app/api/v1/runner.py` | **PARTIAL** | `test_sandbox_and_worker.py`, `test_api_integration.py` | Contracts match (`RunnerClaimRequest`/`Response`); needs Python + PG + `.env`. |
| 5 | Runner executes checks | `runner/codesentinel_runner/sandbox.py`, `workspace.py`, `detector.py` | **PARTIAL** | `test_config_and_security.py`, `test_workspace_and_detector.py` | Needs Docker Engine + pre-built tool images + HTTP-accessible demo repo. |
| 6 | Runner submits results | `runner/codesentinel_runner/api_client.py`, `worker.py` | **PARTIAL** | `test_sandbox_and_worker.py` | Submits `findings=[]`; no structured check-to-finding parser yet. |
| 7 | Backend persists results | `backend/app/services/runner_service.py`, `models.py` | **PARTIAL** | `test_api_integration.py` | Missing background lease-expiry reaper if runner crashes mid-run. |
| 8 | Frontend retrieves status & results | `frontend/src/hooks/useVerificationRunPolling.ts` | **PARTIAL** | `useVerificationRunPolling.test.tsx` | Needs `HttpVerificationGateway` calling `/runs/{id}` + `/runs/{id}/results` + field mapping. |
| 9 | AI service analyzes findings | — | **NOT IMPLEMENTED** | None | Member 4 Gemini service, contract schema, DB storage, and endpoint missing. |
| 10 | Frontend displays AI, fix & re-test | `frontend/src/components/verification/AiExplanationPanel.tsx` | **NOT IMPLEMENTED** | `VerificationComponents.test.tsx` | No Verification Details page, patch diff viewer, or re-test endpoint/flow yet. |

**Job Status vs. Test Outcome Verification:** `contracts` (`enums.py`, `run_results_completed_failed_tests.json`), `backend` (`test_full_runner_lifecycle_completed_with_failed_tests_and_idempotency`), `runner` (`test_worker_completed_with_failed_tests_and_idempotent_retry`), and `frontend` (`JobStatusBadge`, `TestOutcomeBadge`, `verification.test.ts`) **all preserve the strict separation** between `job_status="completed"` and `test_outcome="failed"`.

---

## F. Contract Compatibility (Frontend ↔ Backend ↔ Runner ↔ Contracts)

### Confirmed Matches
- **`JobStatus`, `TestOutcome`, `FindingSeverity` enums:** Exact match across `contracts`, `backend`, `runner`, and `frontend`.
- **Backend ↔ Runner (`/api/v1/runner/*`):** Exact match — `runner` directly imports `codesentinel_contracts`.
- **Error envelope:** `backend/app/core/errors.py` (`{error: {code, message, details, request_id}}`) matches `extractBackendErrorDetails()` in `frontend/src/api/http.ts`.
- **Ports & CORS:** Backend `API_PORT=3001`, `CORS_ORIGINS=http://localhost:3000`, Runner `RUNNER_API_BASE_URL=http://localhost:3001`, Frontend Vite proxy `http://localhost:3001`.

### Confirmed Mismatches & Missing Contract Pieces
1. **Frontend `CreateVerificationInput` vs `RunCreateRequest`:** Backend requires `repo_url` (HTTP/HTTPS) and 40-char `commit_sha`; frontend provisional type has `targetId` and optional `pinnedCommitSha`.
2. **Frontend `TestCounts` vs `RunMetrics`:** Backend sends `checks_total`, `checks_passed`, `checks_failed`, `checks_error`, `duration_ms`, `findings_count` (check-suite counts, no `skipped` field); frontend `TestCounts` expects `passed`, `failed`, `skipped`, `total`.
3. **Frontend `VerificationRunDetail` vs Split Backend Endpoints:** Backend splits `GET /api/v1/runs/{run_id}` (`RunStatusResponse`) and `GET /api/v1/runs/{run_id}/results` (`RunResultsResponse`, which also carries `checks: TestCheck[]` and `summary`). Frontend adapter must compose both and map `snake_case` -> `camelCase`.
4. **Missing Backend Endpoints Needed by Frontend MVP:**
   - `GET /api/v1/runs` (recent runs list for Dashboard).
   - Repositories/fixtures catalog or clear curated target metadata (if repo/fixture selection comes from backend).
   - Runner availability/health indicator (or `/health` extension).
   - AI analysis, proposed fix diff, and re-test run creation/linking.

---

## G. Security & Reliability Assessment

| Control | Status | Evidence |
|---|---|---|
| Runner bearer authentication (`hmac.compare_digest`, fail-closed 503) | **PASS** (Implemented) | `backend/app/api/deps.py` lines 19–43. |
| Secrets excluded from logs, container env, git env, and browser | **PASS** (Implemented) | `runner/logging.py`, `sandbox.py` (`_minimal_docker_cli_env`), `workspace.py` (`_minimal_git_env`), `frontend/.env.example`. |
| Git clone hardening (no hooks, no symlinks, no `file://`, exact SHA check) | **PASS** (Implemented) | `runner/codesentinel_runner/workspace.py` lines 93–207. |
| Container isolation (`--network=none`, `--cap-drop=ALL`, `--read-only`, non-root `65534:65534`, limits) | **PASS** (Design implemented, live Docker **BLOCKED**) | `runner/codesentinel_runner/sandbox.py` lines 124–182; shares host kernel (Option A documented limitation). |
| XSS-safe plain-text log & snippet rendering | **PASS** (Implemented & tested) | `frontend/src/components/verification/SafeLogViewer.tsx`, `FindingsList.tsx`, `VerificationComponents.test.tsx`. |
| Bounded log payloads (`<= 65,536` bytes) | **PASS** (Implemented) | `contracts/limits.py`, `backend/services/runner_service.py`, `runner/sandbox.py`. |
| User authentication (Google/GitHub OAuth + MFA) | **NOT IMPLEMENTED** | Only `users`/`workspaces` DB tables exist (`backend/app/db/models.py`); public `/api/v1/runs*` endpoints are unauthenticated. |
| API rate limiting | **NOT IMPLEMENTED** | Documented in `docs/SECURITY.md` (Section 11) only; no rate limiter in `backend/app/main.py`. |
| Expired runner lease recovery | **NOT IMPLEMENTED** | Expired leases return `409` on heartbeat, but stuck `claimed`/`running` rows are not reaped. |
| Frontend `npm audit` findings | **PARTIAL** | Earlier `npm.cmd install` reported 3 vulnerabilities (1 moderate, 2 critical) in frontend dependencies. |

---

## H. Critical Blockers

1. **Missing Python `>=3.11`, PostgreSQL, and Docker on local demo/audit host** — prevents running `contracts`, `backend`, and `runner` tests, Alembic migrations, and Docker sandbox checks.
2. **Git branch mismatch (`main` at `af8c53e` vs `nikhil` at `9fdae55`)** and **`.gitignore` ignoring `runner/`**.
3. **Missing `GET /api/v1/runs` (and fixture/AI/re-test contracts)** between Member 1 and Member 2.
4. **Runner emits `findings=[]`** and lacks pre-built Docker images containing `pytest`/`ruff` plus a concrete HTTP-clonable demo target fixture.

---

## I. Documentation Inconsistencies

- **`README.md` (root):** Still says *"Phase 0 — No implementation exists yet"* (lines 3, 75, 97), ignoring `contracts/`, `backend/`, `runner/`, and `frontend/`.
- **`docs/TEAM.md` & `docs/ROADMAP.md`:** Still assign Member 2 to backend/runner integration instead of Frontend, and Member 1 to Auth/Dashboard instead of Backend.
- **`docs/API.md` & `docs/DATA_MODEL.md`:** Still list unapproved `/api/runs` and SQLite proposals that contradict implemented `/api/v1/runs` + PostgreSQL + `codesentinel_contracts`.
- **`docs/DECISIONS.md` & `docs/ENVIRONMENT.md`:** Stack items `O-001`–`O-005` remain marked `TBD`, and `docs/ENVIRONMENT.md` still references `NEXT_PUBLIC_` instead of `VITE_`.
- **Root `.env.example`:** Mixes legacy unimplemented OAuth/callback vars (`RUNNER_DISPATCH_TOKEN`, `RUNNER_CALLBACK_SECRET`) with the actually implemented `RUNNER_AUTH_TOKEN`, `CORS_ORIGINS`, `DATABASE_URL`.
- **Root `.gitignore`:** Line 137 ignores `runner/`, conflicting with committed `runner/` module.

---

## J. Recommended Task Order for Milestone 4

1. **Sync Git & Local Runtime Environment (Team / Shared):** Fast-forward/merge `main` cleanly with all member work (with human approval), fix `.gitignore` (`runner/` vs `runner-work/`), and provision Python `3.11+`, PostgreSQL, and Docker Desktop to execute `contracts`, `backend`, and `runner` test suites.
2. **Contract Extension for List Runs, AI Analysis, Patch, & Re-test (Member 1 + Member 4 + Member 2):**
   - Member 1 adds `GET /api/v1/runs` (recent runs), runner health/heartbeat visibility, and lease-expiry reaper.
   - Member 1 + Member 4 finalize AI analysis contract/endpoint + `proposed_fix` / re-test support.
3. **Runner Demo Readiness (Member 3):** Build/tag runner sandbox image with `pytest`/`ruff`, add basic structured finding parsing (or confirm AI consumes `logs_excerpt` + `checks`), and verify against a real HTTP-accessible sample repo with a failing test + fix commit.
4. **Frontend Integration & Priority Screens (Member 2):**
   - Align `frontend/src/domain/verification.ts` (`TestCounts` -> `checks_error` + `checks_total`, `RunCreateRequest` fields) and implement `HttpVerificationGateway` against `/api/v1/runs*` + `/health`.
   - Build Priority 1 **Dashboard** (repo/fixture input, "New verification", recent runs, runner/backend status) and Priority 2 **Verification Details** (status vs outcome, checks, counts, duration, logs, findings, AI analysis, proposed fix, re-test).
5. **Member 4 Gemini Backend Integration:** Implement server-side `ai_service.py` using `GEMINI_API_KEY`, strict Pydantic output validation, and untrusted-input isolation.
6. **End-to-End Smoke Verification:** Run full flow (`Dashboard` -> `POST /api/v1/runs` -> `Runner` Docker execution -> `GET /results` -> `AI analysis` -> `re-test`) against live PostgreSQL and Docker.

---

## K. Team Responsibility Matrix

| Member | Assigned Milestone 4 Responsibilities | Key Dependencies |
|---|---|---|
| **Member 1 (Backend & API)** | Add `GET /api/v1/runs` list endpoint, runner availability status, expired-lease reaper, AI analysis DB persistence/endpoint, and confirm final OpenAPI contract & CORS/ports. | `contracts/`, PostgreSQL |
| **Member 2 (Frontend & UI/UX)** | Implement `HttpVerificationGateway` + DTO mappers matching `codesentinel_contracts`, update `TestCounts`/`useVerificationRunPolling` for `checks_error` & re-tests, build Dashboard + Verification Details + optional Patch Review, and add integration tests + frontend README. | Member 1 confirmed endpoints & Member 4 AI schema |
| **Member 3 (Verification Runner)** | Parse check failures/lint into `Finding` items (or coordinate log-first contract), provide pre-baked Docker check image (`pytest`/`ruff`), verify live Docker sandbox & demo fixture repo cloning, and coordinate `.gitignore` fix for `runner/`. | Docker Engine, Member 1 backend |
| **Member 4 (AI Analysis)** | Define AI explanation + proposed-fix contract in `contracts/`, implement server-side Gemini integration in `backend/` with strict output validation and untrusted-input prompt delimiters, and handle unavailable/failed AI states honestly. | `GEMINI_API_KEY` (server-side), Member 1 persistence/routes, Member 3 run results |
