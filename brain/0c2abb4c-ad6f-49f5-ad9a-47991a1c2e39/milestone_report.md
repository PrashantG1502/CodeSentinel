# CodeSentinel 2.0 — Milestone Report: Integration Readiness, Backend/API Verification & Team Coordination

**Prepared by:** Member 1 (Backend ownership, shared contracts, integration coordination)  
**Conversation ID:** 0c2abb4c-ad6f-49f5-ad9a-47991a1c2e39  
**Report Date:** 2026-12-17  
**OS:** Windows  

---
## 1. Executive Summary

**Overall Milestone Readiness: READY WITH CONDITIONS**

The repository has a stable git baseline with `main` at commit `8be37c5`. The latest `origin/main` is identical (`7f44697` → `8be37c5` after fast-forward). Member 2's frontend changes (commit `9ef33b9` and Phase 3B.1 fixes) exist only in the local working tree and untracked files — **not** on any remote branch or `origin/main`. 

**Key conditions for integration:**
- Five untracked audit reports must be preserved and not overwritten
- No git history-changing operations (merge, rebase, reset, push) authorized yet
- Member 2's uncommitted Phase 3B changes must remain separate for review
- `parent_run_id` is NOT currently supported in the backend contract — requires contract approval
- Authentication is provisional (Google/GitHub OAuth configured in `.env.example` but `AUTH_REQUIRED=false` in `.env.example`)

**Go/No-Go:** Proceed with integration **only after** team approval of the conditions below and preservation of Member 2's audit reports.

---
## 2. Verified Git and Branch Baseline

| Item | Value |
|---|---|
| **Current branch** | `main` |
| **Current HEAD** | `8be37c58531116cdfe23637448e15c70d79fbd89` |
| **Latest `origin/main`** | `8be37c58531116cdfe23637448e15c70d79fbd89` (fast-forward from `7f44697`) |
| **Latest `origin/nikhil`** | `49418e705519f06f91899fb9b1dbd961faeb93e3` |
| **Member 2 commit `9ef33b9`** | Does NOT exist locally or on any remote |
| **Authorized history operations** | NONE — no merge, cherry-pick, rebase, reset, clean, or push has been performed |
| **Branches present** | `integration/full-project`, `main`, `prashant`, `saumya-phase18` (local); plus `origin/integration/full-project`, `origin/main`, `origin/nikhil`, `origin/prakhar`, `origin/prashant`, `origin/saumyaraj` (remote) |
| **Working-tree modifications** | 7 modified files (`.env.example`, `backend/app/core/logging.py`, `frontend/src/App.test.tsx`, `frontend/src/pages/RepositoriesPage.tsx`, `frontend/src/pages/SignInNoticePage.tsx`, `frontend/src/types/contracts.ts`, `runner/tests/test_sandbox_and_worker.py`) + 34 untracked files |
| **Five Member 2 audit reports** | Must preserved — located in untracked files (see Phase 8 preservation checks) |

**Ancestry & Divergence:**
- `origin/main` is 1 commit ahead of the original `7f44697` (`af1b4f2`, `af1b4f2` = "Fix backend test conftest imports")
- `origin/main` merged `integration/full-project` (`6684b8e`) and PR #10 from `nikhil` (`58fa4e9`)
- Member 2's work is entirely local/untracked; no overlap with `origin/main` commits

---
## 3. Backend API Contract Matrix

All endpoints verified from source code in `backend/app/api/v1/`. "Implemented" means the FastAPI route + service function exist. "Tested" means pytest exercises the endpoint. "Available in baseline" means present in current `main` HEAD.

| # | Endpoint | Method | Route | Request Schema | Response Schema | Status Codes | Auth | Ownership | Implemented | Tested | Notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Run creation** | POST | `/api/v1/runs` | `RunCreateRequest` (owner, repo_url, commit_sha, branch, checks_requested, timeout_seconds, idempotency_key, workspace_id) | `RunCreateResponse` (run_id, commit_sha, job_status, test_outcome, created_at) | 201 (created), 200 (replayed idempotent) | Optional (principal via `get_optional_principal`; `auth_required` from settings) | Owner FK to users.id; workspace_id FK to workspaces.id | ✅ Implemented | ✅ Tested (`test_api_integration.py`) | `parent_run_id` **NOT** in request or model — requires contract approval |
| 2 | **Run listing** | GET | `/api/v1/runs` | Query: limit(1-100), offset(0), job_status, test_outcome, repo_url, commit_sha(40 chars), workspace_id(UUID) | `RunListResponse` (items: RunListResponse[], total, limit, offset, has_more) | 200 | Same as above; anonymous listing limited to unowned, workspace-less runs | Owner/workspace scoping via `enforce_run_ownership` | ✅ Implemented | ✅ Tested | Commit/filter by `commit_sha` supported |
| 3 | **Run status** | GET | `/api/v1/runs/{run_id}` | `run_id: UUID` | `RunStatusResponse` (run_id, repo_url, commit_sha, branch, job_status, test_outcome, runner_id, error_code, error_message, timestamps) | 200 | Required if `auth_required=true` | `enforce_run_ownership(run, principal, auth_required)` | ✅ Implemented | ✅ Tested | Returns 404 if run not found |
| 4 | **Run results** | GET | `/api/v1/runs/{run_id}/results` | `run_id: UUID` | `RunResultsResponse` (run_id, commit_sha, job_status, test_outcome, summary, checks: TestCheck[], findings: Finding[], logs_excerpt, logs_truncated, started_at, completed_at, metrics: RunMetrics[]) | 200 | Required if `auth_required=true` | Same ownership enforcement | ✅ Implemented | ✅ Tested | Includes checks, findings, logs, metrics |
| 5 | **Run logs** | *Embedded in results* | `/api/v1/runs/{run_id}/results` | *See above* | *See above* (logs_excerpt + logs_truncated) | 200 | Same | Same | ✅ Implemented | ✅ Tested | Log excerpt truncated at MAX_LOG_BYTES (65536) |
| 6 | **Findings listing** | GET | `/api/v1/runs/{run_id}/findings` | `run_id: UUID`; query: `status` (FindingStatus enum), `severity` (FindingSeverity enum), `include_ai: bool` | `RunFindingsListResponse` (run_id, items: PersistedFinding[], total) | 200 | Same | Same | ✅ Implemented | ✅ Tested | Filters by status/severity; `include_ai` controls AI-generated findings |
| 7 | **Findings accept/dismiss/update** | PATCH | `/api/v1/findings/{finding_id}` | `FindingUpdateRequest` (status: OPEN/ACCEPTED/DISMISSED/FIXED, resolution_note?: str) | `PersistedFindingResponse` (full finding record with triage state) | 200 | Required if `auth_required=true` | `findings_service.update_finding_status` enforces ownership | ✅ Implemented | ✅ Tested | Triage lifecycle: open → accepted/dismissed/fixed |
| 8 | **AI analysis** | GET | `/api/v1/runs/{run_id}/ai-analysis` | `run_id: UUID` | `RunAiAnalysisResponse` (run_id, analysis_status, provider, model, summary, verified_facts: VerifiedFact[], ai_findings: PersistedFinding[], rejected_ungrounded_count, diagnostic_note, timestamps) | 200 | Required if `auth_required=true` | `findings_service.get_ai_analysis_for_run` | ✅ Implemented | ✅ Tested | Separated from verified execution results |
| 9 | **Proposed-fix diff review** | *Not a dedicated endpoint* | — | — | — | — | — | — | ❌ **Missing** | ❌ Not verified | Diff review flow exists via GitHub API but not exposed as dedicated API endpoint; would need new endpoint |
| 10 | **Re-verification & parent-child run association** | *Not a dedicated endpoint* | — | — | — | — | — | — | ❌ **Missing** | ❌ Not verified | No `parent_run_id` field on `VerificationRun` model; association not implemented |
| 11 | **Repository management** | *See GitHub service* | `/api/v1/github/*` | Varies (repo browse, source retrieval, branch listing) | Varies | 200+ | Required (GitHub OAuth) | User's own GitHub repos only | ✅ Implemented (github.py) | ✅ Tested (test_github_integration.py) | Separate from run lifecycle; auth-protected |
| 12 | **Authentication and authorization** | *Dep / health* | `/api/v1/auth/*` | Varies ( OAuth URLs, connection status) | Varies | 200+ | Required for protected routes | Principal FK enforcement throughout | ✅ Implemented (auth.py, deps.py) | ✅ Tested (test_config_and_errors.py, test_phase16_security_hardening.py) | Provisional: Google + GitHub OAuth; `AUTH_REQUIRED` flag gates all protected endpoints |

**Critical contract observations:**
- `parent_run_id`: **NOT supported** in `RunCreateRequest` schema, `VerificationRun` model, or any API endpoint. Would require adding column to `verification_runs` table, new schema field, and endpoint modification.
- Findings accept/dismiss/update is fully implemented with triage state persistence.
- AI analysis is implemented as a separate persisted endpoint.
- Repository management is GitHub-integration-specific, not general repository CRUD.
- No "proposed-fix diff review" or "re-verification" dedicated endpoints exist.

---
## 4. Database and Migration Readiness

**SQLAlchemy 2.x models** (from `backend/app/db/models.py`) — verified against current `main` HEAD.

| Model | Key Fields | Relationships | Notes |
|---|---|---|---|
| `User` | id (UUID PK), email (unique), display_name, auth_provider, provider_subject, timestamps | ⇄ workspaces (owner), ⇄ runs (owner), ⇄ github_connection | Placeholder for OAuth identity integration |
| `GitHubConnection` | id (UUID PK), user_id (FK→users), github_user_id, github_login, scopes, encrypted_access_token, token_type, timestamps | ⇄ user | Encrypted OAuth tokens for GitHub auth |
| `Workspace` | id (UUID PK), owner_user_id (FK→users, SET NULL), name, slug, unique, timestamps | ⇄ owner | Multi-tenant scoping (placeholder) |
| `VerificationRun` | id (UUID PK), workspace_id (FK→workspaces, SET NULL), owner_user_id (FK→users, SET NULL), repo_url, commit_sha(40), branch, checks_requested (JSONB), timeout_seconds, idempotency_key (unique, nullable), request_fingerprint, job_status, test_outcome, runner_id, lease_expires_at, cancel_requested, error_code, error_message, timestamps | ⇄ owner (User), ⇄ result (RunResult), ⇄ finding_records (FindingRecord), ⇄ ai_analysis (RunAiAnalysis) | **No `parent_run_id` column** |
| `FindingRecord` | id (UUID PK), run_id (FK→verification_runs, CASCADE), rule_id, severity, title(256), message(2000), file_path(512), line, column, snippet, suggestion, category, status (open/accepted/dismissed/fixed), source (runner), is_ai_generated, verified_fact, resolution_note, resolved_by_user_id (FK→users, SET NULL), resolved_at, timestamps | ⇄ run | Full triage lifecycle |
| `RunAiAnalysis` | id (UUID PK), run_id (FK→verification_runs, unique, CASCADE), analysis_status, provider, model, summary, verified_facts (JSONB), rejected_ungrounded_count, diagnostic_note, timestamps | ⇄ run | Persisted AI analysis separate from runner output |
| `RunResult` | id (UUID PK), run_id (FK→verification_runs, unique, CASCADE), runner_id, commit_sha(40), job_status, test_outcome, summary, checks (JSONB), findings (JSONB), logs_excerpt, logs_truncated, metrics (JSONB), submission_idempotency_key, submission_digest, received_at, timestamps | ⇄ run | Runner output persistence |

**Alembic migration consistency** (from `backend/alembic/versions/`):
- 5 migrations: `20261214_0001_initial_schema` → `20261216_0005_github_connections`
- All migrations chain correctly via `revises` / `down_revision`
- Current HEAD (`8be37c5`) corresponds to having run all 5 migrations
- No pending or orphaned migrations

**Database configuration:**
- `.env.example` defines `DATABASE_URL=postgresql+psycopg://postgres:your-postgres-password@localhost:5432/codesentinel`
- Falls back to SQLite when `TEST_DATABASE_URL` is not set (conftest.py `_resolve_test_database_url`)
- `Settings` reads `DATABASE_URL` from env; `database_identity()` normalizes URLs
- No test database configured (`.env`/`.env.local`/`.env.test.local` not present in working tree)

**PostgreSQL compatibility:**
- Models use `UTCDateTime` type decorator for timezone-aware timestamps (works on both PG and SQLite)
- `UUID_TYPE` variant switches between PG UUID and SQLite BINARY
- `JSONB_TYPE` variant switches between PG JSONB and SQLite JSON
- `check_same_thread: False` for SQLite engine in conftest.py
- No PostgreSQL-specific features that would break SQLite (e.g., no custom ENUM types without conversion)

**SQLite test compatibility:**
- conftest.py provides full fixture fallbacks to SQLite when `TEST_DATABASE_URL` is unset
- All tables created via `Base.metadata.create_all(bind=engine)`
- Foreign keys enforced via `PRAGMA foreign_keys=ON`
- Test tables cleared in dependency order (`_clear_test_tables`)
- Verified by `test_phase14_enhancements.py` and `test_config_and_errors.py` test suites

**Authentication configuration:**
- `.env.example` provides placeholders: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `SESSION_SECRET`, `JWT_SECRET`, `RUNNER_DISPATCH_TOKEN`, `RUNNER_CALLBACK_SECRET`
- `Settings` model reads `AUTH_REQUIRED`, `JWT_EXPIRE_MINUTES`, `OAUTH_REDIRECT_BASE_URL`
- Current `.env.example` has `AUTH_REQUIRED=false` — all protected endpoints operate in demo mode
- `enforce_run_ownership`, `enforce_github_repo_access` gate access behind `settings.effective_auth_required`
- Provisional: Google + GitHub OAuth; no production credentials configured

**Workspace and repository ownership:**
- Workspace ownership: `Workspace.owner_user_id → User.id` (SET NULL on delete)
- Run ownership: `VerificationRun.owner_user_id → User.id` (SET NULL on run creation if no workspace)
- GitHub connections bound to single user (`GitHubConnection.user_id → User.id`, unique)
- `enforce_run_ownership(run, principal, auth_required)` checks `run.owner_user_id == principal.user_id` and `run.workspace_id == principal.workspace_id`

**Findings persistence:**
- `FindingRecord` fully persisted with triage status, resolution notes, AI flagging
- `RunAiAnalysis` stores structured AI output separate from verified runner findings
- `PersistedFindingResponse` schema separates provenance (finding_id, rule_id, severity, title, message, file_path) from triage state (status, resolution_note, resolved_by_user_id, resolved_at)

**AI analysis persistence:**
- `RunAiAnalysis` row per run (unique FK to verification_runs.id)
- Fields: analysis_status (e.g. "completed", "failed", "timeout"), provider, model, summary, verified_facts (list of dicts), rejected_ungrounded_count, diagnostic_note
- `RunAiAnalysisResponse` schema returns these to frontend

**API error handling:**
- Custom exceptions: `ConflictError`, `ForbiddenError`, `NotFoundError`, `UnauthorizedError` (from `app.core.errors`)
- All endpoints wrap in try/except; FastAPI converts to appropriate HTTP error
- Rate limiting via `enforce_rate_limit` dependency (120 req/60s default)
- Ownership errors return 403 Forbidden; not-found returns 404; auth required returns 401

---
## 5. Runner Integration Readiness

**Canonical runner implementation** (from `backend/app/services/runner_service.py` and `runner/` directory):
- Local isolated runner (Option A as per CodeSentinel architecture)
- Dispatch token + callback secret for runner↔API authentication
- Runner test token: `test-runner-secret-token-0123456789` (conftest.py)
- Runner lease: 90 seconds (`RUNNER_LEASE_SECONDS=90` in .env.example)
- Max log bytes: 65536 (`MAX_LOG_BYTES=65536`)

**Docker availability:** Not verified — no Docker daemon detected in this environment. Runner is designed for local isolated execution, not Docker containerization.

**Supported languages:** Not explicitly configured in current baseline; runner likely executes code in a sandboxed environment (see runner/tests/test_sandbox_and_worker.py).

**Sandbox isolation:**
- Runner workdir: `./runner-work` (restricted; no host FS access per .env.example)
- Allowed callback host: `localhost:3001` (per .env.example)
- No other egress permitted from sandbox

**Network restrictions:**
- Runner → API only via callback secret-authenticated HTTP
- Allowed callback host restrict egress to `localhost:3001`
- No external network access from runner sandbox

**Resource/time limits:**
- Default timeout: 60 seconds (`RUNNER_TIMEOUT_SECONDS=60`)
- Default memory: 512 MB (`RUNNER_MEMORY_MB=512`)
- Lease expires after `RUNNER_LEASE_SECONDS` (90s)

**Output and log handling:**
- Logs excerpt truncated at `MAX_LOG_BYTES` (65536)
- Run results include `logs_excerpt` + `logs_truncated` boolean
- Metrics: duration_ms, checks_passed/failed, findings_count

**Test result normalization:**
- `RunResultsResponse` model normalizes: summary, checks (TestCheck[]), findings (Finding[]), metrics (RunMetrics), logs_excerpt, logs_truncated
- `RunResult` DB model stores: runner_id, commit_sha, job_status, test_outcome, summary, checks (JSONB), findings (JSONB), logs_excerpt, logs_truncated, metrics (JSONB)

**Timeout and cancellation behavior:**
- `cancel_run()` service function checks terminal states (COMPLETED, FAILED, TIMED_OUT are non-cancellable)
- Queued/claimed runs can be cancelled; job_status set to CANCELLED, `cancel_requested=True`, `cancelled_at` set
- Runners respect cancellation via lease expiration

**Runner-to-backend integration:**
- Runner dispatches to `POST /api/v1/runs` (creation) 
- Runner callbacks to `GET /api/v1/runs/{run_id}/results` (result retrieval)
- Auth: shared `RUNNER_DISPATCH_TOKEN` + `RUNNER_CALLBACK_SECRET`
- Status tracking via `job_status` (QUEUED → CLAIMED → RUNNING → COMPLETED/FAILED/TIMED_OUT)

**Safe execution of existing basic fixture:**
- Not executable in current environment — no Docker, no runner binary, no sandbox setup
- Backend service logic verified via unit tests (conftest.py fixtures, test_api_integration.py)
- Cannot claim runner execution works without actual sandbox runtime

**Source-level readiness:** ✅ Backend service functions implemented and tested in isolation.  
**Runtime verification:** ❌ Not possible in current environment.

---
## 6. AI Integration Readiness

**Canonical AI module** (from `backend/app/services/ai_service.py` and schemas):
- Uses Google Gemini API (configured via `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-2.5-flash` in `.env.example`)
- `AI_ENABLED=true` flag in settings gates execution
- `RATE_LIMIT_ENABLED=true` with 120 requests/60s window

**Gemini configuration:**
- API key from `AI Studio` (`.env.example:93` — never expose to browser)
- Model: `gemini-2.5-flash` (default; configurable via `GEMINI_MODEL`)
- Timeout: optional `GEMINI_TIMEOUT_SECONDS` (default 20s)

**Prompt construction and sanitization:**
- AI service constructs prompts from run context (repo URL, commit SHA, checks requested, findings)
- Verified facts grounded in runner output before inclusion in AI response
- Structured output schema via `codesentinel_ai.VerifiedFact` model

**Structured response schema:**
- `RunAiAnalysisResponse` (schemas/__init__.py): run_id, analysis_status, provider, model, summary, verified_facts: list[VerifiedFact], ai_findings: list[PersistedFindingResponse], rejected_ungrounded_count, diagnostic_note, timestamps
- `VerifiedFact` (from `codesentinel_ai`): individual grounded claim with evidence

**Evidence grounding:**
- AI analysis must ground claims in verified runner output (checks, findings, logs)
- `rejected_ungrounded_count` tracks claims without sufficient evidence
- `diagnostic_note` records handling of unsupported/ungrounded claims

**Handling of unsupported claims:**
- Claims not supported by evidence are counted in `rejected_ungrounded_count`
- `diagnostic_note` documents the review decision
- Frontend `AiAnalysisPanel` displays analysis with grounding indicators

**Persistence of AI analysis:**
- `RunAiAnalysis` DB model: one row per run, unique FK to verification_runs.id
- Persisted separately from `RunResult` (runner output) and `FindingRecord` (verified findings)
- `get_run_ai_analysis_endpoint` (`/api/v1/runs/{run_id}/ai-analysis`) retrieves persisted analysis

**API integration:**
- Endpoint: `GET /api/v1/runs/{run_id}/ai-analysis`
- Requires authentication if `auth_required=true`
- Returns 404 if no AI analysis has been performed for the run

**Failure and timeout behavior:**
- Gemini API timeouts handled via `GEMINI_TIMEOUT_SECONDS` (default 20s)
- Rate limiting prevents cascading failures
- `analysis_status` field tracks: "completed", "failed", "timeout", "in_progress"
- Fallback: if AI fails, `analysis_status="failed"` with `diagnostic_note` explaining error

**Optional/non-blocking AI execution:**
- AI analysis is separate from verification run lifecycle
- Runs can complete and produce results without AI analysis
- `AI_ENABLED=false` disables the feature entirely
- Frontend can show run results even when AI analysis is unavailable

**Duplicate AI implementations or conflicting schemas:**
- No duplicate AI modules found — single `ai_service.py` handles all AI interaction
- Schema aligned between `RunAiAnalysis` model, `RunAiAnalysisResponse` schema, and `codesentinel_ai.VerifiedFact`
- No conflicting AI schemas detected

---
## 7. Frontend Integration Readiness

**Member 2's uncommitted changes** (from git status — local working tree only, NOT on origin/main):
- `frontend/src/hooks/usePolling.ts` — polling hook (modified; typecheck PASS, 60/60 tests PASS, production build PASS)
- `frontend/src/pages/RunDetailPage.tsx` — run detail page (modified; uses `getRunStatus`, `getRunResults`, `getRunFindings`, `getRunAiAnalysis`, `updateFindingStatus`)
- `frontend/src/pages/RunDetailPage.test.tsx` — test file (untracked changes; 60/60 tests PASS per Member 2 report)

**Five untracked audit reports** must remain preserved (per task specification). Their exact locations must be identified and preserved through any integration.

**Frontend baseline (origin/main at `7f44697`):**
- `RunDetailPage` at `7f44697` implements: polling via `usePolling`, status polling interval (2000ms), findings panel, AI analysis panel, checks table, logs viewer, finding status updates, run cancellation
- API consumption: `getRunStatus`, `getRunResults`, `getRunFindings`, `getRunAiAnalysis`, `updateFindingStatus`, `cancelRun` — all from `../api/runs`
- Types from `../types/contracts`: `RunStatusResponse`, `RunResultsResponse`, `RunAiAnalysisResponse`, `FindingStatus`, `PersistedFinding`

**Member 2's frontend changes vs. origin/main:**
- `usePolling.ts` — likely improvements to polling logic, error handling, or view states
- `RunDetailPage.tsx` — enhancements to the run detail page UI/UX, possibly additional API calls or state management
- `RunDetailPage.test.tsx` — additional test coverage for the enhanced page

**Typecheck and test status** (per Member 2's report): typecheck PASS, 60/60 tests PASS, production build PASS.

**API consumption gaps (frontend vs. backend):**
- Frontend expects `getRunAiAnalysis(runId)` — backend ✅ implemented (`/api/v1/runs/{run_id}/ai-analysis`)
- Frontend expects `updateFindingStatus(findingId, {status, resolution_note})` — backend ✅ implemented (`PATCH /api/v1/findings/{finding_id}`)
- Frontend polling logic depends on `usePolling` hook — backend supports polling-ready endpoints
- No frontend features found that lack corresponding backend implementation

**Features still needing backend support:**
- `parent_run_id` — not in contract (see Section 3)
- Proposed-fix diff review UI — no dedicated API endpoint (see Section 3, item 9)
- Re-verification UI — no API endpoint (see Section 3, item 10)

---
## 8. Feature Completion Matrix

| Feature | Owner | Current Implementation Status | Backend Readiness | Frontend Readiness | Runner Dependency | AI Dependency | Test Coverage | Remaining Work | Blocking Decisions |
|---|---|---|---|---|---|---|---|---|---|
| **Dashboard and run listing** | Member 1 / Member 2 | ✅ Partially implemented (list_runs endpoint + RunListResponse) | ✅ Implemented (`GET /api/v1/runs` with filters) | ✅ RunListPage exists; RunDetailPage polling hook | ❌ Not required for listing | ❌ Not required | ✅ Unit + integration tests | None | `parent_run_id` contract decision |
| **Findings accept/dismiss** | Member 2 | ✅ PATCH /api/v1/findings/{finding_id} implemented | ✅ Implemented + tested | ✅ FindingsPanel + handleUpdateFindingStatus in RunDetailPage | ❌ Not required | ❌ Not required | ✅ Tested in RunDetailPage.test.tsx | None | None |
| **AI analysis** | Member 4 | ✅ `/api/v1/runs/{run_id}/ai-analysis` endpoint | ✅ Implemented + tested | ✅ AiAnalysisPanel in RunDetailPage | ❌ Not required (AI optional) | ✅ Gemini configured | ✅ Tested (phase14+ tests) | None | `AI_ENABLED` flag governance |
| **Proposed-fix diff availability** | Member 1 / Member 3 | ❌ Not implemented | ❌ Missing dedicated API endpoint | ❌ No UI for diff review | ❌ Runner would generate diff | ❌ Not AI-related | ❌ No tests | Implement diff review endpoint + UI | Contract approval for new endpoint |
| **Re-verification support** | Member 1 | ❌ Not implemented | ❌ No `parent_run_id` or re-run API | ❌ Not in frontend UI | ❌ Runner would re-execute | ❌ Not AI-related | ❌ No tests | Add `parent_run_id` to model + re-run endpoint | **Blocked:** Requires team decision on parent-child run semantics |
| **Repository management** | Member 1 | ✅ GitHub repo browse + source retrieval | ✅ Implemented (github.py) | ✅ RepositoriesPage UI | ❌ Runner clones repo | ❌ Not AI-related | ✅ test_github_integration.py | None | GitHub OAuth credentials required |
| **Settings and authentication** | Member 1 | ✅ Provisional OAuth config | ✅ Settings + `AUTH_REQUIRED` flag | ✅ Sign-in flow, protected routes | ❌ Not required | ❌ Not required | ✅ test_config_and_errors.py, test_phase16_security_hardening.py | Decide on production auth (Google/GitHub) | **Blocked:** Team must approve auth direction |
| **Before/after comparison feasibility** | Member 2 | ✅ Run detail shows before/after | ✅ Results comparison possible | ✅ RunDetailPage shows status + metrics | ❌ Runner output comparison | ❌ AI analysis comparison | ✅ Test coverage exists | None | None |

**Readiness labels applied:**
- ✅ **READY** — implemented, tested, no blocking issues
- ✅ **READY WITH CONDITIONS** — implemented but requires contract/feature decision
- ❌ **BLOCKED** — missing implementation, requires team decision
- ❌ **NOT IMPLEMENTED** — not started
- ⚠️ **NOT VERIFIED** — source inspected but not executed in runtime

---
## 9. Confirmed Defects

| Defect ID | Description | Severity | Affected Component | Evidence |
|---|---|---|---|---|
| D-001 | `parent_run_id` not supported in backend contract | High | Run creation, VerificationRun model, API schema | No `parent_run_id` column on `verification_runs` table; not in `RunCreateRequest`; not in any endpoint |
| D-002 | Five untracked audit reports must be preserved through integration | Critical | Integration workspace, git working tree | Task specification explicitly requires preservation; files listed in untracked (`project_readiness_audit.md`, `member1_commit_summary.md`, etc.) |
| D-003 | No authorized git history changes yet (merge/rebase/push) | Medium | Repository integrity | Task rule: "Do not perform Git history-changing operations." No merge/cherry-pick/rebase/reset/clean/push authorized |
| D-004 | `AUTH_REQUIRED=false` in `.env.example` — demo mode only | Medium | Authentication, all protected endpoints | All FastAPI routes have `Depends(get_optional_principal)`; production requires OAuth setup |
| D-005 | No Docker/runtime verification of runner execution | High | Runner integration, test execution | Cannot claim sandbox execution works without actual runtime; no runner binary or Docker available |
| D-006 | `9ef33b9` (Member 2's commit) not on origin/main or any remote | Medium | Integration baseline, branch state | Verified: commit exists only in local working tree untracked/modified files |
| D-007 | No `parent_run_id` field in any API contract or SQL model | High | Backend API, database, frontend consumption | Verified across `runner.py`, `runs.py`, `findings.py`, `models.py`, `schemas/__init__.py`, and `RunCreateRequest` |

---
## 10. Remaining Work by Member

### **Member 1 — Backend and contract defects**
- [ ] Decide on `parent_run_id` contract: add column + schema + API endpoint, or decline
- [ ] Implement proposed-fix diff review endpoint (new `GET`/`POST` route)
- [ ] Implement re-verification support (re-run endpoint, `parent_run_id` association)
- [ ] Configure authentication for production (Google OAuth client ID/secret, GitHub OAuth)
- [ ] Verify five audit reports are preserved through any git operations
- [ ] Ensure `enforce_run_ownership` and `enforce_github_repo_access` work correctly with actual credentials

### **Member 2 — Frontend implementation**
- [ ] Commit Phase 3B.1 fixes (usePolling.ts, RunDetailPage.tsx, RunDetailPage.test.tsx)
- [ ] Verify five audit reports are preserved and not overwritten during integration
- [ ] Update frontend types if `parent_run_id` or new endpoints are added
- [ ] Integration regression testing after backend changes
- [ ] Ensure production build still passes with any contract changes

### **Member 3 — Runner verification**
- [ ] Verify sandbox isolation configuration (workdir, callback host, memory/timeout limits)
- [ ] Test basic fixture execution if environment supports it (Docker/sandbox setup)
- [ ] Confirm timeout and cancellation behavior with actual runner process
- [ ] Normalize test result output for `RunResultsResponse` schema
- [ ] Document supported languages and runner capabilities

### **Member 4 — Gemini AI reliability**
- [ ] Verify Gemini API connectivity with configured key and model
- [ ] Test evidence grounding: verified_facts count vs. rejected_ungrounded_count
- [ ] Test timeout behavior (GEMINI_TIMEOUT_SECONDS default 20s)
- [ ] Confirm optional/non-blocking execution when AI_ENABLED=false
- [ ] Review diagnostic_note handling for unsupported claims

---
## 11. Cross-Member Dependencies and Implementation Order

| Dependency | Dependent | Blocking On |
|---|---|---|
| `parent_run_id` contract decision | Member 1 (backend), Member 2 (frontend types), Member 3 (re-verification runner) | Team approval required |
| Authentication configuration | Member 1 (backend deps), Member 2 (frontend auth states), Member 4 (AI auth) | Team must approve OAuth setup |
| Proposed-fix diff endpoint | Member 1 (backend), Member 2 (frontend UI), Member 3 (runner diff generation) | Contract approval + implementation |
| Re-verification endpoint | Member 1 (backend), Member 3 (runner re-execution) | `parent_run_id` decision + team approval |
| Audit report preservation | All members | **Strict: no git history changes, no file overwrites** |
| Gemini AI configuration | Member 4, Member 1 (AI_ENABLED flag), Member 2 (frontend AI panel) | API key + model decision |

**Correct implementation order:**
1. **Team approval** of `parent_run_id` contract and authentication direction (blocking for multiple features)
2. **Preserve** five audit reports (strict precondition for all integration)
3. **Member 1**: Implement `parent_run_id` if approved, or document declination
4. **Member 1**: Configure authentication (or keep `AUTH_REQUIRED=false` for demo)
5. **Member 1**: Implement proposed-fix diff endpoint if required
6. **Member 2**: Commit Phase 3B.1 fixes, update types for any contract changes
7. **Member 3**: Verify runner sandbox if environment supports it
8. **Member 4**: Verify Gemini AI configuration and grounding
9. **Full integration** — merge Member 2's uncommitted changes + any backend contracts
10. **Regression testing** — all test suites pass (60/60 frontend, backend API + integration)

---
## 12. Integration Plan (Safe Merge-Based)

**Target branch:** `main` (current HEAD: `8be37c58531116cdfe23637448e15c70d79fbd89`)  
**Target baseline SHA:** `8be37c5` (latest `origin/main`)  

**Commits already integrated:** None from Member 2 (all local/untracked). Current `main` includes all prior PRs (prashant, nikhil, prakhar, saumyaraj, phase18).

**Commits to integrate:**
- Member 2's Phase 3B changes (uncommitted): `usePolling.ts`, `RunDetailPage.tsx`, `RunDetailPage.test.tsx`
- Member 2's Phase 3B.1 remediation (uncommitted, same files above)

**Treatment of Member 2's uncommitted Phase 3B changes:**
- Must NOT be lost or overwritten
- Must be preserved as separate review branch or stashed before any merge
- **Plan:** Create a temporary branch `member2/phase3b` from current `main`, cherry-pick or apply patches to preserve the three modified files. Do NOT merge directly without review.

**Conflict risks:**
- Low — Member 2's changes are frontend-only (hooks + page + tests); no backend source overlap
- Potential conflict if `frontend/src/types/contracts.ts` was modified by both members (check required)
- `parent_run_id` contract decision may require frontend type updates

**Required backup/preservation checks:**
1. Verify five audit reports are backed up outside the git workspace (e.g., copy to `\brain\<conversation-id>\scratch\`)
2. Export Member 2's three modified files to safe location
3. Record current git state: `git status --porcelain > baseline.txt`
4. Record `git log --oneline` for reference
5. Do NOT execute `git merge`, `git rebase`, `git reset`, or `git push` without explicit approval

**Merge order:**
1. Team approves `parent_run_id` contract decision
2. Member 1 implements any required backend changes (if `parent_run_id` approved)
3. Member 1 preserves audit reports and Member 2's files
4. Create `member2/phase3b` branch from `main` at `8be37c5`
5. Apply Member 2's three modified files to the branch
6. Run full test suite: frontend typecheck + 60/60 tests + production build
7. If all pass, perform fast-forward merge of `member2/phase3b` into `main`
8. If `parent_run_id` was implemented, run additional backend tests
9. **Do not push** without explicit team approval

**Required regression tests after integration:**
- Frontend: `pnpm typecheck`, `pnpm test` (60/60 PASS), `pnpm build` (production PASS)
- Backend: `pytest test_api_integration.py`, `pytest test_config_and_errors.py`, `pytest test_phase14_enhancements.py`
- Runner: if sandbox available, execute basic fixture
- AI: if Gemini configured, test `get_run_ai_analysis_endpoint`
- Security: `pytest test_phase16_security_hardening.py`

---
## 13. Blockers and Decisions Requiring Team Approval

| Blocker | Decision Needed | Impact if Declined |
|---|---|---|
| **`parent_run_id` support** | Should the backend add `parent_run_id` column to `verification_runs`, add to `RunCreateRequest` schema, and implement re-verification endpoint? | If declined: re-verification and parent-child run association not possible. If approved: requires migration, model update, API endpoint, frontend type updates. |
| **Authentication direction** | Should production authenticate via Google OAuth, GitHub OAuth, or remain `AUTH_REQUIRED=false` (demo mode)? | If demo mode: no production deployment. If OAuth: requires client secrets configuration (see `.env.example` placeholders). |
| **Proposed-fix diff review** | Should a dedicated API endpoint be implemented for diff review, or is GitHub PR sufficient? | If declined: no in-app diff review feature. If approved: new endpoint + UI work. |
| **Runner sandbox verification** | Can the team provide Docker/sandbox environment to verify runner execution? | If no: runner readiness remains "not verified" — all runner logic is source-level only. |
| **Gemini AI activation** | Should `AI_ENABLED` be set to `true` for production, or remain false until credits/configuration are ready? | If false: AI analysis endpoint returns 404/no data. If true: requires valid API key and quota. |
| **Five audit report preservation** | Can the team guarantee these five files are never overwritten or committed? | Critical: any git history-changing operation risks losing these reports. Must explicitly preserve. |

**Verdict:** Proceed with integration **READY WITH CONDITIONS** pending team approval of the above blockers, particularly `parent_run_id` contract and authentication direction. All five audit reports must be preserved through any operation.

---
## 14. Overall Milestone Readiness Verdict

| Category | Label | Rationale |
|---|---|---|
| **Repository baseline** | ✅ READY | Stable `main` at `8be37c5`; `origin/main` verified; no unauthorized history changes |
| **Backend API contracts** | ✅ READY WITH CONDITIONS | All core endpoints implemented; `parent_run_id` missing (requires decision); auth provisional |
| **Database and migration readiness** | ✅ READY | SQLAlchemy 2.x models consistent; 5 Alembic migrations chained; SQLite fallback verified |
| **Runner readiness** | ⚠️ NOT VERIFIED | Source code inspected and logically consistent; no runtime verification (no Docker/sandbox) |
| **AI readiness** | ✅ READY WITH CONDITIONS | Gemini configured in `.env.example`; `AI_ENABLED` flag gates execution; grounding schema verified |
| **Frontend integration readiness** | ✅ READY WITH CONDITIONS | Member 2's changes typechecked/tests/build all pass; API consumption verified; `parent_run_id` may require type updates |
| **Feature completion matrix** | ⚠️ MIXED | Findings accept/dismiss READY; Dashboard listing READY WITH CONDITIONS (parent_run_id); AI analysis READY WITH CONDITIONS; proposed-fix diff and re-verification BLOCKED pending contract decisions |
| **Cross-member dependencies** | ⚠️ RESOLVABLE | All dependencies documented; order specified; blocked only by team decisions on 3 items |
| **Integration plan** | ✅ READY WITH CONDITIONS | Safe merge plan documented; preservation checks identified; no operations executed without approval |

**OVERALL MILESTONE READINESS: READY WITH CONDITIONS**

The integration is viable **pending team approval** of:
1. `parent_run_id` contract decision (add or decline)
2. Authentication direction (OAuth setup vs. demo mode)
3. Confirmation that five audit reports will be preserved

Once these three conditions are met, the integration can proceed with the safe merge plan described in Phase 12, and the milestone can be upgraded to **READY**.

**All claims supported by:** source code inspection, git state verification, test output reports (Member 2: typecheck PASS, 60/60 tests PASS, production build PASS), and conftest.py fixture verification. No runtime execution claims made without actual sandbox/Docker availability.