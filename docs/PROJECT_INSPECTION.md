# CodeSentinel 2.0 — Honest Project Inspection & Direction Audit

**Inspection Date:** 2026-12-15  
**Scope:** Repository-wide Phase 0 docs + `frontend/` implementation after Milestones 1 and 2  
**Auditor:** Member 2 (Frontend Owner)

---

## 1. Executive Summary

CodeSentinel 2.0 has a **sound, focused frontend technical foundation** (React 19 + TypeScript 5.8 + Vite 6 + React Router 7 + Vitest) with strict typing, honest error boundaries, terminal-state polling, and plain-text log sanitization. The frontend is **avoiding generic SaaS bloat** and stays aligned with the core promise: *"Know what broke, understand what is risky, and prove whether the fix worked."*

However, **the overall multi-member project has a major integration gap**: committed git history (`af8c53e` across all branches) contains only Phase 0 documentation, and **no backend (Member 1), local runner (Member 3), or Gemini analysis service (Member 4) code or finalized API contract exists in this repository yet**. In addition, several Phase 0 docs (`docs/TEAM.md`, `docs/DECISIONS.md`, `docs/API.md`, `PRD.md`) contradict the active team ownership, stack choices, and MVP workflow.

**Verdict:** The frontend foundation is **suitable to continue** into Milestone 3 (App Shell & Reusable UI Components), provided the backend contract blocker and documentation drift are resolved before Milestone 4/5 integration.

---

## 2. Current Project Status

| Area | Classification | Evidence & Notes |
|---|---|---|
| Frontend build & tooling foundation | **PASS** | `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.app.json`, `frontend/src/main.tsx`, `frontend/src/App.tsx`; `tsc -b --noEmit`, `vitest run` (17/17), and `vite build` all pass. |
| Domain model & status separation | **PASS** | `frontend/src/domain/verification.ts` strictly separates `JobStatus` from `TestOutcome` and enforces both for `isVerificationPassing()`. |
| HTTP transport & error handling | **PASS** | `frontend/src/api/http.ts`, `frontend/src/api/errors.ts`, `frontend/src/api/verificationGateway.ts`; tested in `frontend/src/api/http.test.ts` (8 tests). |
| Polling & cancellation architecture | **PARTIAL** | `frontend/src/hooks/usePolling.ts` and `frontend/src/hooks/useVerificationRunPolling.ts` pass 3 hook tests, but `shouldStop` only checks `detail.jobStatus` and would not continue polling if an active `retestResult.jobStatus` is embedded inside a `completed` parent run. |
| Safe plain-text log utilities | **PASS** | `frontend/src/utils/safeText.ts` strips ANSI/control chars and bounds output while keeping HTML tags as literal strings; tested in `frontend/src/utils/safeText.test.ts`. |
| Application shell & reusable UI | **NOT IMPLEMENTED** | Milestone 3 target; currently `frontend/src/App.tsx` is a minimal single-heading placeholder. |
| Dashboard & Verification Details screens | **NOT IMPLEMENTED** | Planned for Milestones 4–5 after Member 1 contract & Milestone 3 components. |
| Concrete HTTP backend integration | **BLOCKED** | `PendingContractVerificationGateway` in `frontend/src/api/verificationGateway.ts` intentionally rejects with `CONTRACT_PENDING_MEMBER_1` until Member 1 provides FastAPI endpoints and schemas. |
| Stitch visual design specs | **NOT IMPLEMENTED** | All Stitch links in `docs/DESIGN.md` (lines 225–235) remain `[TBD]`; design exploration is deferred per plan. |
| Backend / Runner / AI services in repo | **NOT IMPLEMENTED** | `git log --all` shows only `af8c53e` (Phase 0 docs) across `main`, `nikhil`, `prakhar`, `prashant`, and `saumyaraj`. |
| Documentation alignment with active work | **FAIL** | `docs/TEAM.md`, `docs/DECISIONS.md`, `docs/API.md`, and `docs/ENVIRONMENT.md` conflict with current team ownership, React+Vite/FastAPI/PostgreSQL stack, and `VITE_*` env vars. |

---

## 3. What Is Implemented and Verified

- **Toolchain & Build (`frontend/`):** React `^19.1.0`, React DOM `^19.1.0`, React Router `^7.6.0`, `lucide-react` `^0.511.0`, Vite `^6.3.5`, TypeScript `~5.8.3`, Vitest `^3.1.3`, Testing Library + `jsdom`. `npm.cmd run typecheck`, `npm.cmd test`, and `npm.cmd run build` verified passing (5 test files, 17 tests).
- **Domain Types (`frontend/src/domain/verification.ts`):**
  - `JobStatus`: `queued | claimed | running | completed | failed | cancelled | timed_out`.
  - `TestOutcome`: `passed | failed | error | not_run | unverified`.
  - `isTerminalJobStatus()` and `isVerificationPassing()` verified in `frontend/src/domain/verification.test.ts`.
  - Provisional structures defined for `RepositoryTarget`, `VerificationRunSummary`, `VerificationRunDetail`, `TestCounts`, `VerificationFinding`, `BoundedLogOutput`, `AiExplanation`, `ProposedFix`, `RetestResult`, and `BackendHealthStatus`.
- **API Abstraction & Errors (`frontend/src/api/`):**
  - `getRuntimeConfig()` (`config.ts`) reads non-secret `VITE_*` env vars with a 1000 ms poll floor and `demoModeEnabled` defaulting to `false`.
  - `requestJson()` (`http.ts`) handles timeouts, `AbortSignal` forwarding, JSON parsing errors (`invalid_response`), HTTP error envelopes (`http_error`), and offline failures (`network_unavailable`).
  - `PendingContractVerificationGateway` (`verificationGateway.ts`) prevents fabricated successes while Member 1's contract is pending.
- **Polling (`frontend/src/hooks/`):**
  - `usePolling()` uses sequential `setTimeout` scheduling (preventing overlapping requests), aborts on unmount or `pollKey` change, and exposes `viewState`, `isPolling`, `errorMessage`, and `refresh()`.
- **Safe Text & Formatters (`frontend/src/utils/`):**
  - `sanitizeLogText()` / `boundLogOutput()` (`safeText.ts`) preserve literal `<script>` / `<img>` strings without HTML interpretation and cap trailing lines/characters.
  - `shortCommitSha()`, `formatDurationMs()`, `formatRunTimestamp()` (`formatters.ts`).

---

## 4. What Is Incomplete

- **UI Layer:** App shell, dark sidebar + light content panel CSS variables, Dashboard, Verification Details, Repositories/Workspaces, Patch Review, Impact, and Settings screens.
- **Interactive Actions in `VerificationGateway`:** No methods yet for re-running verification (`retest`), accepting/dismissing findings, or approving/rejecting a proposed patch (intentionally deferred until Member 1 defines the endpoints).
- **Explicit Demo/Mock Adapter:** `VITE_DEMO_MODE` config flag exists in `frontend/.env.example` and `config.ts`, but no demo/mock `VerificationGateway` implementation or persistent demo-mode banner exists yet.
- **Linting:** No `eslint` script exists in `frontend/package.json` despite `docs/DEVELOPMENT.md` (line 98) expecting `npm run lint`.
- **Frontend README:** Root `README.md` still states *"No implementation exists yet"* (line 75).

---

## 5. Architecture Assessment

- **Strengths:** Clean separation between `domain/` (pure types & status rules), `api/` (config, transport, errors, gateway port), `hooks/` (polling state machine), and `utils/` (log bounding & formatting). Zero heavy state libraries or premature abstractions.
- **Port/Adapter Readiness:** `VerificationGateway` allows swapping `PendingContractVerificationGateway` for a Member 1 `HttpVerificationGateway` + DTO mapper without rewriting hooks or UI components.
- **Gap Identified:** `useVerificationRunPolling` stops polling as soon as `detail.jobStatus` is terminal. If Member 1 models re-test execution as an embedded `retestResult.jobStatus` on the same run rather than a new `runId`, polling would stop prematurely.

---

## 6. Product Direction Assessment

- **Alignment:** Strongly aligned with the core CodeSentinel workflow (select repo/fixture -> start run -> track job status separately from test outcome -> inspect bounded logs & findings -> view AI explanation -> review proposed fix -> re-test).
- **Discipline:** No SaaS vanity charts, marketing fluff, or premature OAuth/MFA gates have been introduced.
- **Scope Risk:** `PRD.md` and `docs/DESIGN.md` include Google/GitHub OAuth, MFA enrollment, and `/signin` flows, whereas the 2-day MVP workflow focuses on repository/fixture verification first. Keeping OAuth out of the critical path is the right call for the deadline, but the team should explicitly confirm this in `docs/DECISIONS.md`.

---

## 7. Security and Reliability Concerns

1. **Log & Diff XSS Prevention (`PASS` in utils, must maintain in UI):** `sanitizeLogText` intentionally leaves HTML characters intact as plain text. UI components (`SafeLogViewer`, `FindingsList`, `SafePatchViewer`) **must** render strings as React text children inside `<pre>`/`<code>` and never use `dangerouslySetInnerHTML`.
2. **Secret Exposure (`PASS`):** `frontend/.env.example` and `frontend/src/api/config.ts` contain only non-secret `VITE_*` variables (`VITE_API_BASE_URL`, `VITE_API_PROXY_TARGET`, `VITE_POLL_INTERVAL_MS`, `VITE_DEMO_MODE`). No Gemini keys or runner tokens exist in frontend code.
3. **Dependency Vulnerabilities (`PARTIAL`):** `npm.cmd install` reported `3 vulnerabilities (1 moderate, 2 critical)` in transitive/dev dependencies and an `esbuild@0.25.12` `allowScripts` warning. Needs `npm.cmd audit` review before final demo freeze.
4. **Windows Dev Ergonomics (`PARTIAL`):** PowerShell blocks `npm.ps1` (`PSSecurityException`), requiring `npm.cmd`. Also, `frontend/vite.config.ts` defaults `/api` proxy to `http://localhost:3001`, while FastAPI commonly runs on `:8000` (must match Member 1's server port).
5. **Local Dev Probe Caveat:** During Milestone 1, Vite started on `http://localhost:3000/`, while a sandboxed PowerShell `Invoke-WebRequest` failed to connect over loopback (sandbox/IPv6-vs-IPv4 resolution issue); live browser verification outside the sandbox has not yet been performed.

---

## 8. Testing Assessment

- **Current Coverage (`PASS` for Milestone 2 scope):** 5 test files, 17 tests passing (`App.test.tsx`, `verification.test.ts`, `http.test.ts`, `useVerificationRunPolling.test.tsx`, `safeText.test.ts`). Tests verify real behaviors: terminal-state polling stop when `jobStatus === 'completed'` and `testOutcome === 'failed'`, abort on unmount, honest `network_unavailable` and `unconfigured_endpoint` errors, timeout aborting, and literal HTML preservation in log text.
- **Missing Tests (Expected in Milestones 3–5):**
  - Component rendering & accessibility tests for badges, test counts, safe log viewer, findings list, AI explanation panel, and empty/loading/error/disconnected/unverified states.
  - Navigation and responsive drawer tests in the App Shell.
  - Contract mapping / integration tests once Member 1 delivers FastAPI schemas.

---

## 9. Technical Debt and Unnecessary Complexity

- **Minimal code debt:** No dead code, duplicated components, or over-engineered state libraries exist in `frontend/src/`.
- **Documentation debt (Significant):**
  - `docs/TEAM.md` (lines 9–34) and `docs/ROADMAP.md` (lines 60–90) assign Member 2 to backend/API instead of frontend.
  - `docs/DECISIONS.md` (lines 67–81) lists stack decisions `O-001`–`O-003` as `TBD` despite team agreement on React+Vite, FastAPI, and PostgreSQL.
  - `docs/ENVIRONMENT.md` (line 50) still mentions `NEXT_PUBLIC_`.
  - `docs/API.md` proposes `/api/runs` schemas that do not reflect `job_status` vs `test_outcome`, AI explanation, proposed patch, or re-test results.

---

## 10. Missing Critical Functionality

1. **Member 1 Backend API & Shared Contract (`BLOCKED`):** No FastAPI endpoints, OpenAPI schema, or port confirmation exists in the repo.
2. **Application Shell & Reusable UI Components (`NOT IMPLEMENTED` — Milestone 3).**
3. **Dashboard & Verification Details Screens (`NOT IMPLEMENTED` — Milestones 4–5).**
4. **Explicit Demo/Mock Mode Banner & Fixture Dataset (`NOT IMPLEMENTED`):** Needed only if Member 1's backend lags behind UI screens, and must be clearly badged as non-live mock data.
5. **Member 3 Runner & Member 4 Gemini Analysis Integration (`BLOCKED` / Backend-owned):** End-to-end demo cannot pass until Members 1, 3, and 4 land working services.

---

## 11. Risks That Could Affect the Final Demo

| Severity | Risk | Impact |
|---|---|---|
| **Critical** | Member 1 API contract and backend service are not yet in the repo | Frontend cannot perform real runs or view real findings/AI output; demo stays disconnected without it. |
| **High** | Schema mismatch on `retestResult`, `logs`, `findings`, or `job_status`/`test_outcome` | Late breaking changes during integration if Member 1 and Member 2 schemas diverge. |
| **High** | Port/CORS mismatch between Vite (`:3000`, proxy `:3001`) and FastAPI (often `:8000`) | Local demo requests fail with 502/network errors. |
| **Medium** | `npm audit` critical dev vulnerabilities & missing ESLint setup | CI/security checklist failure if not triaged. |
| **Medium** | Stale Phase 0 docs (`TEAM.md`, `DECISIONS.md`, `README.md`) | Confuses contributors/reviewers about ownership and setup commands. |

---

## 12. Recommended Corrections (Prioritized by Severity)

1. **[Critical] Align & lock the FastAPI contract with Member 1** covering: target list (`repository`/`fixture`), create run, run detail (`job_status`, `test_outcome`, `counts`, `duration_ms`, `pinned_commit_sha`, `created_at`, `logs`, `findings`, `ai_explanation`, `proposed_fix`, `retest_result`), trigger re-test, and runner/API health + backend port.
2. **[High] Build Milestone 3 (App Shell + Reusable Components)** now using existing `frontend/src/domain/verification.ts` types and CSS variables matching the hybrid dark-sidebar / light-panel / restrained-blue direction.
3. **[High] Update `useVerificationRunPolling` stopping condition** before Milestone 5 so polling also continues if `retestResult?.jobStatus` is non-terminal.
4. **[Medium] Reconcile `docs/TEAM.md`, `docs/DECISIONS.md`, `docs/API.md`, and `README.md`** (with team sign-off) so docs match actual roles, React+Vite/FastAPI/PostgreSQL stack, and MVP scope.
5. **[Low] Triage `npm.cmd audit` in `frontend/` and add ESLint/lint script** before demo freeze.
