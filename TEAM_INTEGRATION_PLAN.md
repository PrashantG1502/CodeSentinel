# CodeSentinel — Team Integration Plan

> **Purpose:** Coordinate Frontend, AI Analyzer, Backend, Contracts, and Secure Runner integration across all four team members without merge conflicts or duplicated schemas.
> **Baseline PR:** [PR #1 — CodeSentinel: Shared Contracts, Backend and Secure Runner](https://github.com/PrashantG1502/CodeSentinel/pull/1) (`saumyaraj` → `main`, merged at `085a857`).

---

## 1. Current Repository & Branch State (Last Fetched: 2026-12-15)

| Member | Branch | Current Head | Diff vs `origin/main` (`085a857`) | Current Contents | Work Status |
|---|---|---|---|---|---|
| **Saumya Raj** | `saumyaraj` | `80b6c3b` (local WIP uncommitted) | Ancestor of `085a857` (`1` merge commit behind `origin/main`) | `contracts/`, `backend/`, `runner/`, `.env.example`, `README.md` | **Ready for Phase 14–17 PR** (fast-forward/merge `origin/main` first; commit only owned files) |
| **Nikhil** | `origin/nikhil` (remote updated!) | `334ff39` (`c803efa`, `334ff39`) | `+13 files` ahead (`+3332` lines); local `nikhil` still at `085a857` | `frontend/` foundation (`Vite` + `/api` proxy, `lucide-react`, `tsconfig.app/node.json`, `App.tsx`) | **In Progress on GitHub** (`frontend/` foundation pushed; reconcile 9 overlapping files with integrated UI) |
| **Prakhar** | `prakhar` | `085a857` (local WIP `ai/` uncommitted) | `0 files` ahead | `main` baseline (`ai/` untracked locally) | **Ready for AI PR** (`ai/` owns 12 files cleanly; no conflicts) |
| **Prashant** | `prashant` | `085a857` | `0 files` ahead | `main` baseline | **Ready** (coordinate findings/auth/shell UI & E2E QA with Nikhil) |

---

## 2. Implemented Backend & Contract Baseline (PR #1)

All teammates integrate against `codesentinel_contracts` (`contracts/`) and the FastAPI service (`backend/`):

### 2.1 Implemented Endpoints

| Method | Path | Auth | Request Schema | Response Schema | Notes |
|---|---|---|---|---|---|
| `GET` | `/health` | None | — | `{"status": "ok", "database": "ok"}` | Returns `503` if PostgreSQL unreachable |
| `GET` | `/api/v1/runs` | Optional/JWT (`AUTH_REQUIRED`) | Query filters | `RunListResponse` | Paginated (`limit`, `offset`), filtered (`job_status`, `test_outcome`, `repo_url`, `commit_sha`, `workspace_id`), owner-scoped |
| `POST` | `/api/v1/runs` | Optional/JWT (`AUTH_REQUIRED`) | `RunCreateRequest` | `RunCreateResponse` (`201`, or `200` replay) | Pins 40-char `commit_sha`; `409` on idempotency conflict |
| `GET` | `/api/v1/runs/{run_id}` | Owner / JWT | — | `RunStatusResponse` | Separates `job_status` from `test_outcome`; `401`/`403` on unauthorized access |
| `GET` | `/api/v1/runs/{run_id}/results` | Owner / JWT | — | `RunResultsResponse` | Preserves runner contract facts (`checks`, runner `findings`, bounded logs) |
| `GET` | `/api/v1/runs/{run_id}/findings` | Owner / JWT | Query filters | `RunFindingsListResponse` | Persisted normalized findings with `status`, `source`, `is_ai_generated`, `verified_fact` |
| `GET` | `/api/v1/runs/{run_id}/ai-analysis` | Owner / JWT | — | `RunAiAnalysisResponse` | Post-run `codesentinel_ai` summary, `verified_facts`, and separate AI findings |
| `POST` | `/api/v1/runs/{run_id}/cancel` | Owner / JWT | — | `RunCancelResponse` | Idempotent if cancelled; `409` if already terminal |
| `PATCH` | `/api/v1/findings/{finding_id}` | Owner / JWT | `FindingUpdateRequest` | `PersistedFindingResponse` | Triage transition (`open \| accepted \| dismissed \| fixed`) + optional `resolution_note` |
| `GET` | `/api/v1/auth/providers` | Public | — | `AuthProvidersStatusResponse` | Honest OAuth provider configuration & session state |
| `GET` | `/api/v1/auth/me` | JWT / Cookie | — | `AuthenticatedUserResponse` | Authenticated user profile (`401` if unauthenticated) |
| `POST` | `/api/v1/auth/logout` | Public | — | `204 No Content` | Clears HttpOnly `cs_session` cookie |
| `GET` | `/api/v1/auth/google` (+ `/callback`) | Public | Query `code`, `state` | `302 Redirect` / `503` | Real Google OAuth (`503 OAUTH_NOT_CONFIGURED` until credentials set) |
| `GET` | `/api/v1/auth/github` (+ `/callback`) | Public | Query `code`, `state` | `302 Redirect` / `503` | Real GitHub OAuth (`503 OAUTH_NOT_CONFIGURED` until credentials set) |
| `POST` | `/api/v1/runner/claim` | Runner Bearer | `RunnerClaimRequest` | `RunnerClaimResponse` | Atomic claim via `FOR UPDATE SKIP LOCKED` + optional stale lease sweep |
| `POST` | `/api/v1/runner/runs/{run_id}/heartbeat` | Runner Bearer | `RunnerHeartbeatRequest` | `RunnerHeartbeatResponse` | Extends lease; signals `cancel_requested` |
| `POST` | `/api/v1/runner/runs/{run_id}/results` | Runner Bearer | `RunnerResultSubmissionRequest` | `RunnerResultSubmissionResponse` | Idempotent (`201` / `200` duplicate / `409` conflict); persists findings + schedules AI analysis |

### 2.2 Core Enums & Error Envelope

- **`JobStatus`:** `queued | claimed | running | completed | failed | cancelled | timed_out`
- **`TestOutcome`:** `passed | failed | error | not_run | unverified`
- **`FindingSeverity`:** `info | low | medium | high | critical`
- **Important:** `job_status` and `test_outcome` are independent. A run with `job_status: "completed"` can validly have `test_outcome: "failed"`.
- **Error Envelope (`401`, `404`, `409`, `422`, `503`):**
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "Human-readable description",
      "details": [{ "field": "body.commit_sha", "issue": "...", "type": "..." }],
      "request_id": "uuid"
    }
  }
  ```

---

## 3. Member Responsibilities & Implementation Requirements

### 3.1 Nikhil (`nikhil`) — Frontend Core & Run Lifecycle UI

- **Owned Directory:** `frontend/`
- **Core Deliverables:**
  1. **Dashboard & Run Submission Screen:** Follow hybrid light/dark theme and dashboard-first direction (`docs/DESIGN.md` / Stitch designs). Form accepting `repo_url` (HTTP/HTTPS without embedded credentials), `commit_sha` (40-char hex SHA), optional `branch`, optional `checks_requested` (allowlisted names: `pytest`, `ruff`, `unittest`, `npm_test`, `tsc`, `go_test`), and `timeout_seconds` (`5..600`).
  2. **Live Run Status & Polling View:** Poll `GET /api/v1/runs/{run_id}` until `job_status` reaches a terminal state (`completed`, `failed`, `cancelled`, `timed_out`), displaying `job_status`, `test_outcome`, `commit_sha`, `runner_id`, and lifecycle timestamps separately.
  3. **Results & Findings View:** Fetch `GET /api/v1/runs/{run_id}/results` to render `checks[]`, `findings[]`, `metrics`, and bounded `logs_excerpt` (indicating when `logs_truncated` is `true`).
  4. **Cancellation Action:** Trigger `POST /api/v1/runs/{run_id}/cancel` with loading/disabled state while in flight and clear `409` handling if already completed.
  5. **States & Error Handling:** Implement loading, empty, error, and success states for every API call, surfacing `error.code` and `error.message` safely without exposing secrets.
- **Exact JSON Contracts to Follow:**
  - `contracts/examples/frontend/run_create_request.json`
  - `contracts/examples/frontend/run_create_response.json`
  - `contracts/examples/frontend/run_status_response.json`
  - `contracts/examples/frontend/run_results_completed_failed_tests.json`
- **API Base URL / CORS:** Read backend URL from environment (e.g., `NEXT_PUBLIC_API_BASE_URL` or `VITE_API_BASE_URL`, default `http://localhost:3001`); ensure origin is included in backend `CORS_ORIGINS`.

---

### 3.2 Prakhar (`prakhar`) — AI Analyzer Module

- **Owned Directory:** `ai/`
- **Core Deliverables:**
  1. **Structured Input Consumption:** Accept `RunResultsResponse` (imported from `codesentinel_contracts` or parsed from `GET /api/v1/runs/{run_id}/results`), including `commit_sha`, `job_status`, `test_outcome`, `checks[]`, `findings[]`, `logs_excerpt`, and `metrics`.
  2. **Contract-Compliant Findings Output:** Emit `Finding` models (reusing `codesentinel_contracts.Finding` and `FindingSeverity`) with accurate `rule_id`, `severity` (`info | low | medium | high | critical`), `title`, `message`, repository-relative `file_path` (no leading `/` or `..`), optional `line`/`column`/`snippet`, and actionable `suggestion`.
  3. **Strict Grounding (No Fabrication):** Never invent file paths, line numbers, test failures, or findings absent from the real execution output or verified source context. If logs/checks show no issues or insufficient data, return zero fabricated findings and clearly state uncertainty.
  4. **Failure Isolation:** All AI provider calls must use explicit timeouts and exception handling. AI failure, rate limits, or missing API keys must degrade gracefully (returning empty AI insights / diagnostic warning) and **must never** overwrite or fail a completed run's `job_status` or `test_outcome`.
  5. **Secret Safety:** Load AI provider keys from environment variables only (never hardcode keys, never log keys, never commit `.env`).
- **Exact JSON Contracts to Follow:**
  - `contracts/examples/ai/finding_example.json`
  - `contracts/examples/ai/run_results_with_findings.json`
  - `contracts/codesentinel_contracts/results.py` (`Finding`, `RunResultsResponse`)

---

### 3.3 Prashant (`prashant`) — Frontend Auth / Findings UX / Integration QA *(Confirm Exact Split with Team)*

> [!IMPORTANT]
> Confirm the exact scope split between **Nikhil** and **Prashant** before coding (see `docs/TEAM.md` Section 2 where Auth/Dashboard, Findings UI, and Testing/CI are split across members). Do not duplicate files owned by Nikhil inside `frontend/`.

- **Proposed Deliverables (Confirm with Team):**
  1. **Option A (Frontend Split):** Own Auth UI shell (Google/GitHub sign-in buttons/session state per provisional auth direction in `docs/SECURITY.md`), Theme Toggle (light/dark/system), and Findings Detail Modal / Severity Filters / Accept-Dismiss UX (`frontend/src/components/auth/`, `frontend/src/components/findings/`).
  2. **Option B (Integration & E2E QA):** Own cross-module E2E smoke test suite (`e2e/` using Playwright or HTTPX) validating the 14 smoke-test scenarios in `docs/TESTING.md`, plus Docker verification on a Docker-enabled host.
- **Boundary Rule:** Coordinate component paths inside `frontend/` with Nikhil upfront so two branches never edit the same files. Request backend additions (`GET /api/v1/runs` list endpoint, `PATCH /api/v1/findings/{id}`, or `/auth/*`) via coordinated backend changes rather than bypassing `contracts/`.

---

## 4. File Ownership Matrix (Conflict Prevention)

| Path | Owner | Rule |
|---|---|---|
| `contracts/` | Shared (PR #1 baseline by Saumya) | Changes require team agreement + `pytest` pass on all examples |
| `backend/` | Saumya (API/DB) | Coordinate new endpoints (`GET /api/v1/runs`, AI persistence, OAuth) via PR |
| `runner/` | Saumya | Isolated local runner; no changes needed by Frontend/AI |
| `frontend/` | Nikhil + Prashant (split subdirs) | Implemented locally; coordinate before committing/PR |
| `ai/` | Prakhar | Implemented locally (`codesentinel-ai`); imports `codesentinel_contracts` without modifying shared schemas |
| `.env.example`, `.gitignore`, `docs/` | Shared | Append/update cleanly in small PRs; never delete another member's keys or ignore rules |
| `TEAM_INTEGRATION_PLAN.md` | Shared | Coordination reference |

---

## 5. Dependencies Between Frontend, AI, Backend & Runner

```mermaid
flowchart LR
    PR1["PR #1 Merged to main\n(contracts + backend + runner)"] --> FE["Nikhil / Prashant\nfrontend/"]
    PR1 --> AI["Prakhar\nai/"]
    FE -->|"Calls POST/GET /api/v1/runs*"| BE["FastAPI Backend + PostgreSQL"]
    BE <-->|"Claim / Heartbeat / Submit"| RN["Local Isolated Runner"]
    BE -->|"RunResultsResponse"| AI
    AI -->|"Structured Findings / Explanations"| BE
    BE -->|"Updated RunResultsResponse"| FE
```

### Critical Ordering & Missing Coordination Points

1. **Merge PR #1 first** (after team review) so `contracts/`, `backend/`, and `runner/` land on `main`.
2. **Backend additions needed before full UI + AI E2E:**
   - `GET /api/v1/runs` (paginated run history for Dashboard recent runs list).
   - AI result attachment endpoint or service hook (e.g., `POST /api/v1/runs/{run_id}/ai-analysis` or internal async call) if AI findings are persisted in PostgreSQL rather than computed on-demand.
   - Optional `PATCH /api/v1/findings/{finding_id}` if finding accept/dismiss actions are persisted for the demo.
   - OAuth routes (`/auth/google`, `/auth/github`, `/auth/me`) if Member 1/Prashant implements live sign-in for the demo.

---

## 6. Branch & PR Workflow

1. Review and merge **PR #1** (`saumyaraj` → `main`).
2. Each member syncs their working branch from updated `main`:
   ```bash
   git fetch origin
   git checkout <your-branch>   # nikhil | prakhar | prashant
   git merge origin/main
   ```
3. Work **strictly within your owned directory** (`frontend/`, `ai/`, `e2e/`).
4. Never commit `.env`, `.venv/`, `node_modules/`, `__pycache__/`, `.pytest_cache/`, build artifacts, or real API keys.
5. Run local module tests + `contracts` validation before pushing.
6. Open a PR from `<your-branch>` → `main` (never force-push, never push directly to `main`, never modify another member's branch).

---

## 7. Integration Acceptance Criteria & Required Tests

A member PR is ready to merge into `main` only when:

### 7.1 Frontend (`nikhil` / `prashant`)
- [ ] Submits valid `RunCreateRequest` (`repo_url` + 40-char `commit_sha`) to `POST /api/v1/runs` and handles `422` validation errors cleanly.
- [ ] Polls `GET /api/v1/runs/{run_id}` and renders `job_status` and `test_outcome` independently (explicitly handles `job_status="completed"` with `test_outcome="failed"`).
- [ ] Renders `RunResultsResponse` checks, findings, metrics, and truncation notice (`logs_truncated`).
- [ ] Supports `POST /api/v1/runs/{run_id}/cancel` with disabled/loading state and `409` handling.
- [ ] Unit/component tests pass covering loading, error, empty, failed-test, and cancelled states.

### 7.2 AI Analyzer (`prakhar`)
- [ ] Imports and validates against `codesentinel_contracts` (`RunResultsResponse`, `Finding`, `FindingSeverity`) without redefining enums/schemas.
- [ ] Produces deterministic/grounded findings and explanations from real test/check outputs with zero fabricated file paths or findings.
- [ ] Tests prove graceful degradation when AI API key is missing, rate-limited, or times out (completed run remains intact).
- [ ] Zero secrets hardcoded or logged.

### 7.3 Full-Stack E2E (All Members Together)
- [ ] Backend starts with `alembic upgrade head` against PostgreSQL.
- [ ] Live Docker execution verified on a Docker-enabled host with pre-pulled base images (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine`) under `--network=none`.
- [ ] End-to-end flow passes: Frontend submit → Backend queue → Runner clone/checkout/execute → Backend persist → AI analyze → Frontend display (success, failed tests, timeout, cancellation, and invalid input).

---

## 8. Phase 9 Contribution Tracking & Active Blockers

### 8.1 Workstream Status Summary

| Workstream | Status | Details |
|---|---|---|
| Phase 0 documentation (`main`) | ✅ **Completed** | Base repo docs (`af8c53e`), `DESIGN.md` hybrid theme tokens & route map |
| Phase 1 shared contracts (`contracts/`) | ✅ **Completed** | `codesentinel-contracts` + 12 JSON examples (`64/64` tests passing) |
| Phase 2 backend & PostgreSQL (`backend/`) | ✅ **Completed** | FastAPI + SQLAlchemy + Alembic (`19/19` baseline tests merged at `085a857`) |
| Phase 14 backend enhancements (`backend/`) | ✅ **Implemented (Local)** | `GET /api/v1/runs`, persistent `findings` + `PATCH /api/v1/findings/{finding_id}`, background `codesentinel_ai` integration, JWT/cookie auth & ownership checks, honest `503` unconfigured OAuth, stale lease sweeper, rate limiting, Alembic `20261215_0002` (`27/27` backend + PostgreSQL 17 tests passing) |
| Phase 3 secure local runner (`runner/`) | ✅ **Completed** | `codesentinel-runner` (`17/17` tests passing; fail-closed verified) |
| PR #1 (`saumyaraj` → `main`) | ✅ **Completed** | Merged at `085a857`; `main`, `nikhil`, `prakhar`, `prashant` synced |
| Frontend (`frontend/`) | ✅ **Integrated (Local)** | React + TypeScript + Vite (`DESIGN.md` tokens/routes, server-side `GET /api/v1/runs`, findings `PATCH` triage, separate AI analysis panel, honest `/signin` auth UX; `12/12` Vitest passing, `tsc -b && vite build` passing; uncommitted locally) |
| Live Docker container execution | 🟡 **In Progress / Blocked** | Verified via mocked subprocess/Docker; needs Docker Engine + WSL2 host |
| AI Analyzer (`ai/`) | ✅ **Implemented (Local)** | Grounded `codesentinel-ai` (`OpenAICompatibleProvider`, `GeminiProvider`, `NoOpProvider`, anti-fabrication grounding; uncommitted locally) |
| Stitch approved design links (`DESIGN.md`) | ⏳ **Not Started** | All 6 screen links still marked `[TBD]` in `docs/DESIGN.md` |

### 8.2 Pending Tasks & Integration Blockers

1. **Merge PR #1 (`saumyaraj` → `main`):** Blocks `nikhil`, `prakhar`, and `prashant` from branching/merging cleanly off the implemented `contracts/` and `backend/` baseline.
2. **Frontend & AI branches empty on GitHub:** No code exists on `nikhil`, `prakhar`, or `prashant` yet (`0` commits ahead of `main`, `0` forks, `1` total PR).
3. **Frontend ↔ Backend missing endpoints for full `DESIGN.md` parity:**
   - `GET /api/v1/runs` (needed for Dashboard "Recent Runs" screen `/`).
   - `PATCH /api/v1/findings/{finding_id}` (needed for Finding Detail Modal `[Accept Fix]` / `[Dismiss]` actions on `/run/:id`).
   - `/auth/*` routes (needed for `/signin` and `/settings` if included in 2-day demo).
4. **AI ↔ Backend contract hook:** Decide whether AI analysis runs via a backend endpoint/worker hook or frontend-triggered service after `job_status == "completed"`.
5. **Docker host verification:** Run live container checks (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine` with `--network=none`) on a Docker-enabled host.

---

## 9. Phase 10 — PR #1 Review & Merge Readiness

- **Review Status:** **APPROVED** (Phase 1–3 MVP baseline ready to merge into `main`; `0` blockers within PR #1 scope)
- **PR Scope & Hygiene:** `67` files changed (`+7394 / -10`), `0` deleted files, `0` secrets, `0` `.env`/`.venv`/cache/temp files, `mergeable: MERGEABLE`, `mergeStateStatus: CLEAN` (`git merge-tree` dry-run clean).
- **Re-Verified Tests (100 / 100 Passing):**
  - `contracts/tests`: **64 passed, 0 failed, 0 skipped** (`0.23s`)
  - `backend/tests` (live isolated PostgreSQL 17): **19 passed, 0 failed, 0 skipped** (`6.17s`)
  - `runner/tests`: **17 passed, 0 failed, 0 skipped** (`2.10s`, mocked HTTP/subprocess/Docker/git)
  - OpenAPI: `8` endpoints and `21` component schemas verified.
- **Non-Blocking Post-Merge Follow-Ups:**
  1. Verify live Docker container execution on a Docker-enabled host (`runner/codesentinel_runner/sandbox.py`).
  2. Add stale-lease sweeper in `backend/app/services/runner_service.py` if abandoned `claimed`/`running` runs need automatic `timed_out` transition.
  3. Add `GET /api/v1/runs`, `PATCH /api/v1/findings/{finding_id}`, OAuth, and AI integration endpoints once Frontend/AI PRs arrive.
  4. Sync Phase 0 docs (`docs/API.md`, `docs/DATA_MODEL.md`, `docs/DECISIONS.md`) in a docs PR after merging PR #1.

---

## 10. Phase 11 — Post-Merge Synchronization Check (Blocked on PR #1 Merge)

- **Checked GitHub State:** `gh pr view 1` returned `"state": "OPEN"`, `"mergedAt": null`, `"mergeCommit": null`. `git ls-remote origin` confirms `origin/main`, `origin/nikhil`, `origin/prakhar`, and `origin/prashant` all remain at `af8c53e` (`chore: add CodeSentinel project documentation`), while `origin/saumyaraj` sits at `80b6c3b`.
- **Synchronization Status:** **Blocked** — `contracts/`, `backend/`, and `runner/` are **not yet on `origin/main`**, so synchronizing `nikhil`, `prakhar`, and `prashant` with `origin/main` cannot propagate PR #1's changes until PR #1 is actually merged on GitHub.
- **Required Next Step:** Complete the merge of PR #1 into `main` on GitHub (`https://github.com/PrashantG1502/CodeSentinel/pull/1`), then fetch `origin/main` and fast-forward/merge `origin/main` into `nikhil`, `prakhar`, and `prashant` (with explicit push approval).

---

## 11. Phase 14 — Backend Enhancements Verification Summary

- **Implemented Scope (Local, Uncommitted):**
  - Alembic `20261215_0002_phase14_findings_ai_auth.py` (adds `users.provider_subject`, `verification_runs.owner_user_id`, `findings`, `run_ai_analyses`; verified `upgrade` + `downgrade` on PostgreSQL 17).
  - `GET /api/v1/runs` pagination/filtering, `GET /api/v1/runs/{run_id}/findings`, `PATCH /api/v1/findings/{finding_id}`, and `GET /api/v1/runs/{run_id}/ai-analysis`.
  - Background `codesentinel_ai.ResultsAnalyzer` execution after result submission; separates `verified_facts` from AI findings without mutating `job_status` or `test_outcome`.
  - HS256 JWT + HttpOnly `cs_session` authentication, user/workspace ownership isolation, honest `503 OAUTH_NOT_CONFIGURED` until `GOOGLE_CLIENT_ID`/`SECRET` or `GITHUB_CLIENT_ID`/`SECRET` are supplied, stale runner lease sweeper, and sliding-window rate limiting (`429 RATE_LIMIT_EXCEEDED`).
- **Verification Results:**
  - `contracts/tests`: **64 passed, 0 failed, 0 skipped** (`0.24s`).
  - `backend/tests` (live isolated PostgreSQL 17): **27 passed, 0 failed, 0 skipped** (`8.52s`).
  - `ai/tests`: **7 passed, 0 failed, 0 skipped** (`0.32s`).
  - OpenAPI schema: `18` paths and `30` component schemas verified.
- **Remaining External Setup:**
  1. Supply real `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`/`GITHUB_CLIENT_SECRET`, and strong `JWT_SECRET`/`SESSION_SECRET` (`>= 16` chars) in `.env` when enabling live OAuth redirects.
  2. Set `AUTH_REQUIRED=true` in production environments (or leave `false` for unauthenticated local demo workflows).
  3. Commit/push coordinated frontend, AI, and Phase 14 backend updates after team review.

---

## 12. Phase 15 — Full-Stack Integration & E2E Verification Summary

- **Completed Integrations:**
  - **CORS, Ports & Client Config:** Aligned `backend/app/core/config.py` + `.env.example` (`CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173`) and `frontend/vite.config.ts` (`port: 3000`). Upgraded `frontend/src/api/client.ts` with `credentials: "include"`, optional session Bearer JWT support, `Retry-After` parsing for `429`, `204` handling, and structured error mapping (`401`, `403`, `422`, `429`, `500`/`503`, `NETWORK_ERROR`).
  - **Dashboard (`GET /api/v1/runs`):** Connected `DashboardPage.tsx` directly to `listRuns` with pagination (`limit`, `offset`, `Previous`/`Next`) and `job_status` / `test_outcome` filters.
  - **Findings & Accept/Dismiss Triage:** Connected `RunDetailPage.tsx`, `FindingsPanel.tsx`, and `FindingDetailModal.tsx` to `GET /api/v1/runs/{run_id}/findings` and `PATCH /api/v1/findings/{finding_id}` (`open | accepted | dismissed | fixed`), distinguishing `Verified` findings from `AI Suggestion` findings.
  - **AI Analysis Panel:** Added `AiAnalysisPanel.tsx` backed by `GET /api/v1/runs/{run_id}/ai-analysis`, displaying deterministic `Verified Execution Facts` separately from `AI Suggestion Summary` and grounded diagnostics.
  - **Honest Authentication UX:** Wired `AppShell.tsx` and `SignInNoticePage.tsx` to `GET /api/v1/auth/providers`, `/api/v1/auth/me`, `/api/v1/auth/logout`, and `/api/v1/auth/{google,github}` (enabling OAuth redirects only when configured, plus optional session Bearer JWT entry for ownership verification).
  - **Background AI Ownership Fix Discovered During Live E2E:** Extracted `runs_service.build_run_results_response` for internal use by `ai_service.run_ai_analysis_on_session` so background AI analysis on user-owned runs (`owner_user_id IS NOT NULL`) executes cleanly while public API routes strictly retain `enforce_run_ownership`.

- **Files Changed / Added in Phase 15:**
  - Backend/Config: `.env.example`, `backend/app/core/config.py`, `backend/app/services/runs_service.py`, `backend/app/services/ai_service.py`, `backend/tests/test_phase14_enhancements.py`.
  - Frontend: `frontend/vite.config.ts`, `frontend/README.md`, `frontend/src/types/contracts.ts`, `frontend/src/api/client.ts`, `frontend/src/api/runs.ts`, `frontend/src/api/auth.ts`, `frontend/src/components/common/ErrorBanner.tsx`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/components/findings/FindingsPanel.tsx`, `frontend/src/components/findings/FindingDetailModal.tsx`, `frontend/src/components/runs/AiAnalysisPanel.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/RunDetailPage.tsx`, `frontend/src/pages/SignInNoticePage.tsx`, `frontend/src/__tests__/dashboard.test.tsx`, `frontend/src/__tests__/phase15Integration.test.tsx`.

- **Verified Test Results (Post-Final-Edit):**
  - `contracts/tests`: **64 passed, 0 failed, 0 skipped** (`0.37s`).
  - `backend/tests` (live isolated PostgreSQL 17.12): **27 passed, 0 failed, 0 skipped** (`9.70s`).
  - `runner/tests`: **17 passed, 0 failed, 0 skipped** (`2.21s`).
  - `ai/tests`: **7 passed, 0 failed, 0 skipped** (`0.43s`).
  - `frontend` Vitest (`npm test`): **12 passed, 0 failed** across `5` test files (`5.33s`); production build (`tsc -b && vite build`): **0 errors** (`891ms`).
  - **Live Full-Stack E2E Stack (`task-1192`):** Verified PostgreSQL 17 + Alembic `head` + Uvicorn (`127.0.0.1:13001`) + Vite preview (`127.0.0.1:13000`) + CORS `GET/POST/PATCH` + `AUTH_REQUIRED=true` Alice/Bob `401`/`403` isolation + honest `503` unconfigured OAuth + ephemeral HTTP Git server + `RunnerWorker` fail-closed `SANDBOX_UNAVAILABLE` check + `RunnerWorker` controlled E2E run + background AI analysis + `PATCH /api/v1/findings/{finding_id}` triage + run cancellation.

- **Known Limitations & Remaining Blockers for Phase 16:**
  1. **Docker Engine Not Installed on Host:** Live container execution (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine` with `--network=none`) remains unverified on this host; live `RunnerWorker` verified fail-closed `SANDBOX_UNAVAILABLE` behavior and controlled non-Docker E2E execution.
  2. **External OAuth & LLM Credentials Unconfigured:** Real Google/GitHub OAuth callbacks and live external LLM completions (`AI_PROVIDER=openai|gemini`) require real `.env` credentials (`GOOGLE_CLIENT_ID/SECRET`, `GITHUB_CLIENT_ID/SECRET`, `AI_API_KEY`).
  3. **Browser UI E2E (Playwright/DevTools):** Frontend UI flows were verified via Vitest DOM integration tests (`12/12`) plus live Vite preview HTTP serving alongside live Uvicorn/PostgreSQL; full headless-browser UI automation against live Uvicorn/Postgres is recommended for Phase 16 once branches/commits are ready.
  4. **Pending Git Synchronization:** Coordinated changes across `backend/`, `frontend/`, `ai/`, `.env.example`, and `TEAM_INTEGRATION_PLAN.md` remain intentionally uncommitted locally for review.

---

## 13. Phase 16 — Docker Verification & Security Hardening Summary

- **Docker & WSL2 Environment Check:**
  - `docker` CLI & Docker Desktop: **Unavailable** (`Docker Desktop.exe` not present, CLI missing).
  - `wsl --status`: **Unavailable** (`The Windows Subsystem for Linux is not installed`).
  - Manual prerequisites for Docker host verification: enable WSL2 (`wsl --install`), install Docker Desktop / Docker Engine, start daemon (`docker info`), and pre-pull `python:3.12-slim`, `node:20-slim`, and `golang:1.22-alpine`.
  - Live fail-closed confirmation: executing `RunnerWorker` + `DockerSandboxExecutor` without Docker cleanly refused host execution and reported `job_status="failed"`, `test_outcome="unverified"`, `error_code="SANDBOX_UNAVAILABLE"`.

- **Security Audit & Hardening Fixes Applied:**
  1. **JWT & OAuth State Strictness ([security.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/core/security.py)):** Rejected boolean/non-finite (`NaN`, `Infinity`) timestamps via `_strict_json_loads` + `_validate_finite_timestamp`, enforced `typ="JWT"` when header `typ` is present, and added bounded single-use nonce consumption to `verify_oauth_state` to prevent OAuth state replay.
  2. **Identity Email Conflict Guard ([runs_service.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/services/runs_service.py)):** Rejected distinct JWT `user_id` claims colliding on an existing user's email with `409 ACCOUNT_CONFLICT` instead of re-binding ownership.
  3. **OAuth Redirect Validation ([auth.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/api/v1/auth.py)):** Added `_safe_redirect_target` enforcing `http`/`https` or relative `/` targets for session redirects (`503 AUTH_MISCONFIGURED` on unsafe schemes/protocol-relative URLs).
  4. **Bounded Rate-Limiter Memory ([rate_limit.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/core/rate_limit.py)):** Capped `InMemoryRateLimiter._buckets` (`max_tracked_keys=10_000`) with stale/oldest key eviction to prevent heap exhaustion under IP-spray attacks.
  5. **Log Redaction & CRLF Neutralization ([logging.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/core/logging.py)):** Added key/token scrubbing (`token=`, `access_token=`, `client_secret=`, `api_key=`, `sk-...`, `AIza...`, `ghp_...`/`gho_...`) and `\r`/`\n` neutralization.
  6. **HTTP Security Headers ([main.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/backend/app/main.py)):** Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on `/api/` routes.
  7. **Docker CLI & Bind-Mount Hardening ([config.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/runner/codesentinel_runner/config.py), [sandbox.py](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/runner/codesentinel_runner/sandbox.py)):** Validated container image names against `_DOCKER_IMAGE_RE` (blocking flag injection such as `--privileged`) and rejected `,`, `\r`, `\n`, `\x00` in `--mount type=bind,src=...` workspace paths.

- **Verification Matrix (Post-Final-Edit):**
  - **LIVE VERIFIED:**
    - `backend/tests` on isolated PostgreSQL 17.12: **32 passed, 0 failed, 0 skipped** (`9.94s`, `task-1272`), including `test_phase16_security_hardening.py` and Alembic `0001`/`0002` upgrade/downgrade.
    - Full-stack HTTP E2E (`task-1278`, `21s`): PostgreSQL 17 + Alembic `head` + Uvicorn + Vite `preview` + CORS `GET/POST/PATCH` + Alice/Bob `401`/`403` isolation + honest `503` OAuth + local HTTP Git clone/checkout + fail-closed `SANDBOX_UNAVAILABLE` + background AI + `PATCH /api/v1/findings/{finding_id}` + cancellation.
    - `contracts/tests`: **64 passed, 0 failed, 0 skipped** (`0.24s`).
  - **MOCKED VERIFIED:**
    - `runner/tests`: **18 passed, 0 failed, 0 skipped** (`2.15s`, mocked `docker`/`subprocess`/HTTP + real local git flags).
    - `ai/tests`: **7 passed, 0 failed, 0 skipped** (`0.34s`, mocked AI HTTP responses + anti-fabrication grounding).
    - `frontend` Vitest (`jsdom`, mocked `fetch`): **12 passed, 0 failed** across `5` files (`5.29s`); `tsc -b && vite build`: **0 errors** (`870ms`, `task-1273`).
  - **STATICALLY AUDITED:** Authorization/ownership checks, SQLAlchemy parameterized queries, Git `--no-checkout`/hooks/symlink guards, command allowlists, log/secret filtering, CORS/cookie/JWT/state rules, and AI evidence corpus grounding.
  - **NOT VERIFIED:**
    - Live Docker container runs (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine` with `--network=none`).
    - Headless Playwright / live Browser DevTools UI E2E against live Uvicorn + PostgreSQL (Playwright not installed; `chrome.exe` headless probe inside sandbox returned no output).
    - Live Google/GitHub OAuth token exchange & live external LLM API calls (no external credentials on host).

- **Phase 17 Readiness:** Ready for code review & commit synchronization on a Docker-enabled host to complete live container verification and headless Playwright E2E.

---

## 14. Phase 17 — Final Audit, E2E, Performance & Demo Readiness

### 14.1 Final Overall Assessment
**READY WITH LIMITATIONS** — Core orchestration (`contracts/`, `backend/`, `runner/`, `ai/`, `frontend/`) integrates end-to-end, all regression tests pass (`133` unit/integration tests + live full-stack E2E + `tsc -b && vite build`), zero secrets/TODOs are committed, and security hardenings are verified. Remaining limitations are environmental/external: Docker Engine/WSL2, Playwright browser automation, live OAuth client credentials, and live external LLM keys are not present on this Windows host.

### 14.2 Repository & Hygiene Audit
- **Code/Doc Consistency:** Updated root [README.md](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/README.md) with architecture overview, Windows PowerShell setup commands, `.env` guide, Alembic startup, 3-terminal launch instructions, and judge demo script.
- **Secret / TODO / Hygiene Scan:** Verified `0` `TODO`/`FIXME` items and `0` real secrets/tokens across `contracts/`, `backend/`, `runner/`, `ai/`, and `frontend/` (scanned `13` regex matches — all inside synthetic unit test fixtures or `package-lock.json` SRI hash). Verified `0` untracked `.env`, `.sqlite`, `.db`, `.pem`, or `.key` files.

### 14.3 Final Regression & Build Counts (Re-Verified in Phase 17)
- `contracts/tests` (`pytest`): **64 passed, 0 failed, 0 skipped** (`0.25s`)
- `backend/tests` (live isolated PostgreSQL 17.12, `task-1321`): **32 passed, 0 failed, 0 skipped** (`9.70s`, including live Alembic `0001`/`0002` upgrade/downgrade and Phase 16 security hardening tests)
- `runner/tests` (`pytest`): **18 passed, 0 failed, 0 skipped** (`2.11s`, mocked `docker`/`subprocess`/HTTP)
- `ai/tests` (`pytest`): **7 passed, 0 failed, 0 skipped** (`0.32s`, mocked HTTP providers + grounding tests)
- `frontend` (`vitest` + `tsc -b && vite build`, `task-1322`): **12 passed, 0 failed** across `5` files (`5.16s`); production bundle built in `901ms` (`dist/index.html` `0.42 kB` / `0.29 kB` gzip, CSS `6.75 kB` / `1.98 kB` gzip, JS `305.13 kB` / `94.39 kB` gzip)
- Live Full-Stack HTTP E2E (`task-1278`, post-code-edit): Passed all 10 end-to-end steps against PostgreSQL 17 + Uvicorn + Vite `preview` + HTTP Git server + `RunnerWorker` + background AI analyzer (`SANDBOX_UNAVAILABLE` fail-closed verified live; run execution used controlled non-Docker E2E adapter).

### 14.4 Live Performance Measurements (`task-1312`, 250 Seeded Runs & Findings on PostgreSQL 17)
- **PostgreSQL Query Plan (`EXPLAIN ANALYZE`):** `Index Scan using ix_verification_runs_owner_user_id` — Planning `0.158 ms`, Execution `0.164 ms` (`top-N heapsort Memory: 33kB`; post-MVP optimization: composite `(owner_user_id, created_at DESC)` index for multi-thousand-row tables).
- **`GET /health` (`n=30`):** median `1.58 ms`, p95 `2.27 ms`, max `19.16 ms`.
- **`GET /api/v1/runs` filtered + paginated (`n=30`, 250-row DB):** median `4.12 ms`, p95 `5.68 ms`, max `56.36 ms`.
- **`POST /api/v1/runs` concurrent batch (`16` requests / `8` threads):** `16/16` succeeded (`201`), median `39.32 ms`, p95 `120.83 ms`, max `122.17 ms`.
- **`POST /api/v1/runner/claim` concurrency (`16` queued runs / `8` workers `FOR UPDATE SKIP LOCKED`):** `16` unique claims, `0` duplicate claims.
- **Log Bounding (`256 KB` -> `65,536 B`):** `6.59 ms`.

### 14.5 Demo Readiness Checklist
- [x] Root [README.md](file:///e:/PROJECTS/Code%20Sentinel%202.0/CodeSentinel/README.md) includes setup, migrations, startup, demo steps, troubleshooting, and judge script.
- [x] All `contracts`, `backend`, `runner`, `ai`, and `frontend` tests + production build pass.
- [x] Live PostgreSQL 17, Uvicorn, Vite `preview`, `RunnerWorker`, and AI background pipeline verified together.
- [ ] Docker Engine + base images (`python:3.12-slim`, `node:20-slim`, `golang:1.22-alpine`) — requires Docker-enabled demo host.
- [ ] Optional external OAuth / LLM keys in `.env` — only needed if demonstrating real OAuth login or cloud LLM responses (otherwise `/signin` and `NoOpProvider` work honestly out-of-the-box).

### 14.6 Git & Team Integration Plan
- **Current Branches (after live `git fetch --all --prune`):**
  - `origin/main`, `main`, `prakhar`, `origin/prakhar`, `prashant`, `origin/prashant`, local `nikhil`: `085a857` (PR #1 merge commit)
  - `origin/nikhil`: `334ff39` (ahead of `085a857` via `c803efa` + `334ff39`: `frontend/` Vite + React 19 foundation, `13` files)
  - `saumyaraj`, `origin/saumyaraj`: `80b6c3b` (fast-forwards cleanly to `085a857`)
- **Detected Overlap Risk:** Local untracked `frontend/` (`38` integrated UI files) overlaps on `9` foundation filenames with `origin/nikhil` (`frontend/.env.example`, `frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/src/App.tsx`, `frontend/src/main.tsx`, `frontend/src/vite-env.d.ts`).
- **Recommended Safe Commit & PR Order (Post-Review):**
  1. `saumyaraj`: Merge/fast-forward `origin/main` (`085a857`), explicitly stage only `.env.example`, `README.md`, `TEAM_INTEGRATION_PLAN.md`, `backend/`, and `runner/` updates (never `ai/` or `frontend/`), commit, push `saumyaraj`, and merge PR #2 into `main`.
  2. `prakhar`: Checkout `prakhar`, pull/merge updated `main`, copy/stage only `ai/` (`12` files) + any AI-only doc adjustments, run `pytest`, commit, push `prakhar`, and open/merge AI PR into `main`.
  3. `nikhil` & `prashant`: Fast-forward local `nikhil` to `origin/nikhil` (`334ff39`), merge updated `main`, reconcile the `9` overlapping `frontend/` files cleanly (preserving Nikhil's `lucide-react`, `tsconfig.app.json`/`tsconfig.node.json`, and Vite `/api` proxy support alongside the integrated pages, hooks, findings modal, AI panel, and Vitest suites), verify `npm test && npm run build`, push `nikhil`/`prashant`, and open/merge Frontend PR into `main`.
  4. Never force-push or overwrite another member's branch; verify on a Docker-enabled machine before demo freeze.
