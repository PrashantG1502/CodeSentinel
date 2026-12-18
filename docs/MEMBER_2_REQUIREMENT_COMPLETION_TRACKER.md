# CodeSentinel 2.0 — Member 2: Original Requirement-by-Requirement Completion Tracker

**Date:** 2026-12-16  
**Repository:** `C:\Code Sentinel 2.0\CodeSentinel`  
**Active Local Branch / HEAD:** `nikhil` @ `9fdae55772f5c59800f0c7dcc2d584d60ec763ea` (+ 13 modified tracked files, 11 untracked files from Phase 1 work & audits)  
**Comparison Integration Baseline (Not Checked Out Locally):** `origin/main` @ `af1b4f2`  
**Scope:** Read-only inspection and requirement completion mapping. No source files, contracts, configs, or Git state were modified.

---

## 1. Executive Summary

This tracker maps every original requirement from `PRD.md` (`FR-1`–`FR-26`, all `29` `NFR`s, `A-1`–`A-7`), `docs/ROADMAP.md`, `docs/DESIGN.md`, and `docs/TESTING.md` against verified frontend code and test execution on the local `nikhil` working tree, while explicitly recording where `origin/main` (`af1b4f2`) has diverged or unverified implementations.

### Working Ownership Model Used
Based on current team alignment (`origin/main:TEAM_INTEGRATION_PLAN.md`, `origin/main:frontend/README.md`, and active Phase 1 instructions), replacing the stale Phase 0 split in `docs/TEAM.md`:
- **Member 1 (Backend & API):** FastAPI, PostgreSQL, Alembic, REST routes, DB persistence, auth endpoints, finding triage APIs.
- **Member 2 (Frontend & UI/UX — Nikhil, shared with Prashant on `origin/main`):** React, TypeScript, Vite, React Router, reusable components, dashboard, verification screens, polling, responsive design, frontend tests.
- **Member 3 (Verification Runner):** Local isolated Docker runner, workspace/commit pinning, test execution, heartbeats, result callbacks.
- **Member 4 (AI Analysis):** Server-side Gemini analysis service and grounded explanation payload.

### Primary PRD Requirement Totals (`62` Mapped Core Requirements)

| Category | Total | Completed | Partially Completed | Not Started | Blocked | Needs Verification |
|---|---:|---:|---:|---:|---:|---:|
| **Functional (`FR-1`–`FR-26`)** | 26 | 1 | 13 | 10 | 0 | 2 |
| **Non-Functional (`NFR-1`–`8`, `S1`–`S8`, `U1`–`U5`, `P1`–`P3`, `A1`–`A5`)** | 29 | 5 | 10 | 1 | 5 | 8 |
| **Acceptance (`A-1`–`A-7`)** | 7 | 0 | 4 | 2 | 1 | 0 |
| **Total Primary PRD Requirements** | **62** | **6** | **27** | **13** | **6** | **10** |

### Key Verified State on `nikhil`
- **Typecheck (`npm.cmd run typecheck`):** PASS (`tsc -b --noEmit`, exit `0`).
- **Vitest (`npm.cmd test`):** `8/11` files PASS, `3/11` uncommitted Phase 1 files have failures (`42/47` tests PASS, `5/47` FAIL).
  - **Milestone 1–3 Foundation (37/37 PASS):** `App.test.tsx` (`2/2`), `http.test.ts` (`9/9`), `domain/verification.test.ts` (`2/2`), `safeText.test.ts` (`3/3`), `useVerificationRunPolling.test.tsx` (`3/3`), `StatusBadges.test.tsx` (`3/3`), `States.test.tsx` (`5/5`), `VerificationComponents.test.tsx` (`10/10`).
  - **Uncommitted Phase 1 Integration Pages (5/10 PASS, 5/10 FAIL):** `DashboardPage.test.tsx` (`2/3`), `NewRunPage.test.tsx` (`2/3`), `RunDetailPage.test.tsx` (`1/4`).
- **Production Build (`npm.cmd run build`):** Last passed at `9fdae55`; **not re-run** after the 13 modified and 11 untracked Phase 1 files.
- **Local Runtime Environment:** Python `>=3.11`, PostgreSQL (`psql`), and Docker Engine are unavailable on this Windows host, blocking live E2E browser testing and backend/runner/contract pytest execution.
- **Unverified Remote Divergence:** `origin/main` (`af1b4f2`) includes `GET /api/v1/runs`, `/findings`, `/ai-analysis`, `/auth/*`, `DashboardPage`, `NewRunPage`, `RunDetailPage`, `FindingsPanel`, `FindingDetailModal`, `AiAnalysisPanel`, `SignInNoticePage`, `SettingsPage` (`useTheme`), and 5 test files, **none of which are checked out or verified locally on `nikhil`**.

---

## 2. Complete Functional Requirements Mapping (`FR-1` through `FR-26`)

| Requirement ID | Original Requirement | Source | Member Ownership | Frontend Implementation | Test Evidence | Status | Remaining Work | Dependency |
|---|---|---|---|---|---|---|---|---|
| `FR-1` | Support Google OAuth 2.0 sign-in | `PRD.md` §4.1 | Shared (Member 1 backend + Member 2 UI) | None on `nikhil`; `origin/main` has `SignInNoticePage.tsx` + `api/auth.ts` (not checked out) | None executed | **Not started** | Reconcile auth UI with `origin/main` or build real Google OAuth trigger & callback handling | Member 1 OAuth config & `/api/v1/auth/google` |
| `FR-2` | Support GitHub OAuth sign-in | `PRD.md` §4.1 | Shared (Member 1 backend + Member 2 UI) | None on `nikhil`; `origin/main` has `SignInNoticePage.tsx` + `api/auth.ts` | None executed | **Not started** | Integrate GitHub OAuth sign-in flow and route guard once agreed | Member 1 OAuth config & `/api/v1/auth/github` |
| `FR-3` | Support user sign-out | `PRD.md` §4.1 | Shared (Member 1 + Member 2) | None on `nikhil`; `origin/main` has `logout` in `api/auth.ts` | None executed | **Not started** | Wire sign-out action in shell/header and clear client session state | Member 1 `/api/v1/auth/logout` |
| `FR-4` | MFA: support passkeys and/or authenticator-app codes | `PRD.md` §4.1 | Shared (Member 1 + Member 2) | None on `nikhil` or `origin/main` | None | **Not started** | Design and implement Passkey/TOTP challenge & enrollment UI if kept in scope | Member 1 MFA backend (`D-001` / `O-002` resolution) |
| `FR-5` | Support secure account recovery | `PRD.md` §4.1 | Shared (Member 1 + Member 2) | None on `nikhil` or `origin/main` | None | **Not started** | Implement recovery flow UI if auth recovery is confirmed | Member 1 auth recovery endpoints |
| `FR-6` | Dashboard is the first authenticated screen | `PRD.md` §4.2 | Member 2 | `frontend/src/App.tsx` routes `/` -> `DashboardPage.tsx` (uncommitted); no auth gate on `nikhil` | `App.test.tsx` (`2/2` PASS); `DashboardPage.test.tsx` (`2/3` PASS, `1` FAIL) | **Partially completed** | Fix failing dashboard test, verify live backend load, add auth guard if `FR-1`–`FR-3` stay active | Branch reconciliation + optional Member 1 auth |
| `FR-7` | Display recent verification runs | `PRD.md` §4.2 | Member 2 (+ Member 1 list API) | `frontend/src/pages/DashboardPage.tsx`, `frontend/src/hooks/useRecentRuns.ts` (uncommitted, per-ID hydration); `origin/main` uses `GET /api/v1/runs` | `DashboardPage.test.tsx` (`2/3` PASS; `hydrates tracked runs...` FAIL) | **Partially completed** | Fix `useRecentRuns` hydration test failure, switch to `GET /api/v1/runs` after reconciling with `origin/main`, test live | Member 1 `GET /api/v1/runs` (absent on `nikhil`, present on `origin/main`) |
| `FR-8` | Create new verification run from dashboard | `PRD.md` §4.2 | Member 2 | `AppShell.tsx` + `DashboardPage.tsx` navigate to `/run/new` -> `NewRunPage.tsx` (uncommitted) | `App.test.tsx` (`2/2` PASS); `NewRunPage.test.tsx` (`2/3` PASS, `1` FAIL) | **Partially completed** | Fix failing duplicate-submit/post-submit test in `NewRunPage.test.tsx` and verify live dashboard -> `/run/new` -> submit flow | Live backend `POST /api/v1/runs` |
| `FR-9` | Theme toggle (light/dark/system) | `PRD.md` §4.2 | Member 2 | `styles/tokens.css` defines hybrid CSS variables on `nikhil`; `SettingsPage.tsx` is a placeholder. `origin/main` adds `useTheme.ts` + `[data-theme]` + toggle | No toggle tests on `nikhil`; `origin/main` `dashboard.test.tsx` unverified locally | **Partially completed** | Port/reconcile `useTheme.ts`, add light/dark/system toggle UI in `SettingsPage`/`AppShell`, persist & unit-test | Branch reconciliation (`origin/main` vs `nikhil`) |
| `FR-10` | Submit a code snippet | `PRD.md` §4.3 | Shared (Member 2 UI + Member 1 API + Member 3 runner) | Not implemented (`NewRunPage.tsx` accepts `repo_url` + 40-char `commit_sha` only) | None | **Not started** | Confirm whether inline snippet submission replaces or supplements `repo_url` + `commit_sha`; build UI if approved | Member 1/3 contract change (`contracts/runs.py` lacks snippet field) |
| `FR-11` | Connect a GitHub repository (MVP optional) | `PRD.md` §4.3 | Shared (Member 1 OAuth + Member 2 UI) | `frontend/src/pages/RepositoriesPage.tsx` is placeholder only on `nikhil` and `origin/main` | Placeholder navigation checked in `App.test.tsx` | **Not started** | Build repository & demo-fixture selector in `RepositoriesPage.tsx` if kept in MVP scope | Member 1 repository/fixture catalog API (none exists yet) |
| `FR-12` | Validate submitted input (size, format) | `PRD.md` §4.3 | Shared (Member 2 client validation + Member 1 API) | `frontend/src/pages/NewRunPage.tsx` validates `http(s)://` URL, 40-hex `commit_sha`, `timeout_seconds`, displays 422 errors via `api/errors.ts` | `NewRunPage.test.tsx` (`client validation` PASS, `422 backend details` PASS; `1/3` FAIL) | **Partially completed** | Fix remaining `NewRunPage.test.tsx` assertion, test 422 field formatting live, add snippet size validation only if `FR-10` is added | Member 1 backend Pydantic validation parity |
| `FR-13` | Create a verification run from a submission | `PRD.md` §4.4 | Shared (Member 2 + Member 1) | `frontend/src/api/runs.ts` (`createRun`), `frontend/src/pages/NewRunPage.tsx` (uncommitted) | `NewRunPage.test.tsx` (`2/3` PASS, `1` FAIL); `http.test.ts` (`9/9` PASS) | **Partially completed** | Fix duplicate-submission test, verify live `POST /api/v1/runs` request/response & redirect to `/run/:runId` | Running Member 1 FastAPI + PostgreSQL |
| `FR-14` | Run execution must use local isolated runner (Option A) | `PRD.md` §4.4 | Member 3 (verification runner) | Out of Member 2 ownership (consumed indirectly via status/results) | Runner pytest suite **BLOCKED** locally (no Python/Docker) | **Needs verification** | Verify end-to-end execution with Member 3 runner when Python + Docker host is available | Member 3 runner + Docker Engine |
| `FR-15` | Runner execution limits: timeout (default 60s) & memory cap (512 MB) | `PRD.md` §4.4 | Shared (Member 3 runner + Member 1 API + Member 2 timeout UI) | `NewRunPage.tsx` exposes `timeout_seconds` input; memory cap is server/runner-configured | `NewRunPage.test.tsx` uses form defaults; backend/runner caps untested locally | **Partially completed** | Verify frontend `timeout_seconds` submission reaches backend/runner accurately | Member 1 `timeout_seconds` + Member 3 Docker limits |
| `FR-16` | Runner returns findings (severity, message, file, line, suggestion) | `PRD.md` §4.4 | Shared (Member 3 + Member 1 + Member 2 display) | `domain/verification.ts` + `FindingsList.tsx` on `nikhil`; `origin/main` has `FindingsPanel.tsx` | `VerificationComponents.test.tsx` (`2/2` PASS for `FindingsList`) | **Partially completed** | Wire findings panel into `RunDetailPage.tsx` on `nikhil` (Phase 2 / reconciliation) and verify real runner findings | Member 3 runner findings output + Member 1 persistence |
| `FR-17` | API receives runner callback and updates run status | `PRD.md` §4.4 | Member 1 & Member 3 | Out of Member 2 direct code; frontend polls updated status | `http.test.ts` (`9/9` PASS); backend/runner callback tests **BLOCKED** locally | **Needs verification** | Observe real runner status transitions (`queued` -> `claimed` -> `running` -> terminal) from frontend | Member 1 & Member 3 live integration |
| `FR-18` | Display run status to user (`pending`/queued, running, completed, error, timeout, cancelled) | `PRD.md` §4.4 | Member 2 | `JobStatusBadge.tsx`, `TestOutcomeBadge.tsx`, `RunDetailPage.tsx` (uncommitted), `useVerificationRunPolling.ts` | `StatusBadges.test.tsx` (`3/3` PASS), `useVerificationRunPolling.test.tsx` (`3/3` PASS), `RunDetailPage.test.tsx` (`1/4` PASS, `3` FAIL) | **Partially completed** | Fix 3 failing assertions in `RunDetailPage.test.tsx`, verify live polling & terminal stop in browser | Running Member 1 backend + runner |
| `FR-19` | List findings for a run | `PRD.md` §4.5 | Shared (Member 1 list API + Member 2 UI) | `FindingsList.tsx` implemented on `nikhil` (not yet rendered in `RunDetailPage.tsx`); `origin/main` integrates `FindingsPanel.tsx` | `VerificationComponents.test.tsx` (`FindingsList` `2/2` PASS); `origin/main` suite unverified locally | **Partially completed** | Wire findings list + severity/status filtering into `RunDetailPage.tsx` and test with backend data | Member 1 `GET /api/v1/runs/{id}/findings` (or `results.findings`) |
| `FR-20` | View finding detail (code snippet, explanation, suggestion) | `PRD.md` §4.5 | Shared (Member 2 UI + Member 4/1 payload) | Not implemented on `nikhil` (`FindingsList.tsx` is inline summary); `origin/main` has `FindingDetailModal.tsx` | None executed locally (`origin/main` test suite not run locally) | **Not started** | Reconcile/implement `FindingDetailModal`, including code snippet, AI/runner explanation, and suggestion | Member 1/4 finding detail & explanation fields |
| `FR-21` | Action on findings: accept, dismiss, fix | `PRD.md` §4.5 | Shared (Member 2 UI + Member 1/4 fix & triage APIs) | Not implemented on `nikhil`; `origin/main` implements `PATCH /api/v1/findings/{id}` (`accept`/`dismiss`) only, no `fix`/patch apply | None executed locally | **Not started** | Implement accept/dismiss triage UI + patch diff review & re-verify workflow if backend patch endpoint is added | Member 1 triage endpoint (`PATCH /findings/{id}`) + Member 1/4 patch-apply design |
| `FR-22` | Findings display file path, line, column where available | `PRD.md` §4.5 | Member 2 (+ Member 3/1 payload) | `FindingsList.tsx` renders file path & line; `column` field not wired on `RunDetailPage.tsx` on `nikhil` | `VerificationComponents.test.tsx` (`FindingsList` renders file & line PASS) | **Partially completed** | Confirm `column` field in `contracts/` and render `file:line:column` when present | Shared contract `Finding` schema parity |
| `FR-23` | Hybrid visual theme (light/dark/system) | `PRD.md` §4.6 | Member 2 | `styles/tokens.css` & `AppShell.css` hybrid theme (dark sidebar + light surface); missing light/dark/system toggle on `nikhil` | `App.test.tsx` renders shell (`2/2` PASS); no theme switcher test on `nikhil` | **Partially completed** | Add runtime light/dark/system toggle + `localStorage` persistence matching `origin/main` `useTheme.ts` | None (pure frontend) |
| `FR-24` | Balanced information density | `PRD.md` §4.6 | Member 2 | `AppShell.css`, `ui.css`, `DashboardPage.tsx`, `RunDetailPage.tsx` | Component & shell tests PASS; visual review pending | **Partially completed** | Review spacing/density across populated Dashboard, Run Details, Findings & Patch Review screens | Approved Stitch specs (for final parity) |
| `FR-25` | Dashboard-first navigation model | `PRD.md` §4.6 | Member 2 | `App.tsx` routes `/` -> Dashboard, sidebar nav (`Dashboard`, `Repositories`, `Settings`) + mobile drawer | `App.test.tsx` (`2/2` PASS — route nav + drawer + Escape close) | **Completed** | Preserve `/` navigation after branch reconciliation (`origin/main` `/signin` optional) | None |
| `FR-26` | Designs explored in Stitch; implementation from Stitch specs | `PRD.md` §4.6 | Shared (Team / Member 2 per active assignment) | No Stitch designs exist (`docs/DESIGN.md` §12 all `[TBD]`); UI built directly from `DESIGN.md` tokens & wireframes | None | **Not started** | Produce or obtain approved Stitch screens & design tokens, then reconcile UI components | Team Stitch design exploration & sign-off |

---

## 3. Complete Non-Functional Requirements Mapping (`NFR`)

| Requirement ID | Original Requirement | Source | Member Ownership | Frontend Implementation | Test Evidence | Status | Remaining Work | Dependency |
|---|---|---|---|---|---|---|---|---|
| `NFR-1` | Initial budget ₹0 / free-tier-first | `PRD.md` §4.7 | Shared (Team) | Uses OSS React, TS, Vite, React Router, Vitest, CSS variables | `package.json` verified (zero paid client SDKs) | **Completed** | Keep free-tier OSS stack only | None |
| `NFR-2` | Timeline ~2 days for functional MVP/demo | `PRD.md` §4.7 | Shared (Team) | Phase 1 pages exist uncommitted on `nikhil`; `origin/main` merged PRs #8–#10 | Uncommitted Phase 1 tests `5/10` PASS; live demo not run | **Partially completed** | Reconcile `nikhil` and `origin/main`, fix 5 failing tests, run live demo | Team coordination & local Python/Docker env |
| `NFR-3` | Team of 4 members with clear roles | `PRD.md` §4.7 | Shared (Team) | `docs/TEAM.md` conflicts with `origin/main:frontend/README.md` (Member 2 vs Member 1/4 frontend overlap) | Audit docs `PROJECT_INSPECTION.md`, `MILESTONE_4_2_RECONCILIATION_AUDIT.md` | **Partially completed** | Update stale `docs/TEAM.md` only if team approves; coordinate `nikhil` vs Prashant frontend merge | Team sign-off |
| `NFR-4` | Source of truth hierarchy (repo + brief + team decisions) | `PRD.md` §4.7 | Shared (Team) | `AGENTS.md`, `PRD.md`, `docs/DECISIONS.md` exist; `docs/API.md` & `ENVIRONMENT.md` drifted | Verified across repository docs | **Partially completed** | Reconcile stale docs (`docs/API.md`, `ENVIRONMENT.md`, `DECISIONS.md` open questions) with team | Team approval |
| `NFR-5` | No unapproved stack/provider/db/integration changes | `PRD.md` §4.7 | Member 2 / Team | `nikhil` frontend avoids Tailwind, Redux, Zustand, Axios, Auth libs | `package.json` & `vite.config.ts` inspected | **Completed** | Avoid introducing unapproved libraries during reconciliation | None |
| `NFR-6` | Local isolated runner (Option A) + online API | `PRD.md` §4.7 | Member 1 & Member 3 | Frontend consumes HTTP API via `VITE_API_BASE_URL` | `http.test.ts` (`9/9` PASS); runner/API runtime **BLOCKED** locally | **Needs verification** | Run full local Option A demo against running API & Docker runner | Member 1 API + Member 3 Docker runner |
| `NFR-7` | Submitted code & runner inputs treated as untrusted | `PRD.md` §4.7 | Shared (Member 2 XSS/logs + Member 1/3) | `SafeLogViewer.tsx` + `safeText.ts` render plain text (`<script>`/`<img>` neutral); note `origin/main` `LogsViewer.tsx` lacks `sanitizeLogText` | `safeText.test.ts` (`3/3` PASS), `VerificationComponents.test.tsx` (`SafeLogViewer` `3/3` PASS) | **Partially completed** | Ensure `SafeLogViewer` + `sanitizeLogText` are preserved when merging with `origin/main`; keep runner sandboxed | Branch reconciliation + Member 3 runner |
| `NFR-8` | Phase 0 documentation-only restriction | `PRD.md` §4.7 | Shared (Team) | Phase 0 baseline completed in earlier commits | Verified in docs history | **Completed** | N/A (Phase 0 complete) | None |
| `NFR-S1` | Secrets in env vars only (never committed or in browser) | `PRD.md` §5.1 | Shared (Member 2 browser + Team) | `api/config.ts` uses `VITE_API_BASE_URL` & `VITE_DEMO_MODE` only; zero Gemini keys | Code inspection on `nikhil` (`api/config.ts`); bundle scan post-Phase 1 pending | **Partially completed** | Run `npm.cmd run build` & inspect bundle + verify `origin/main` has no leaked secrets | None for frontend |
| `NFR-S2` | Runner no host FS access beyond workdir | `PRD.md` §5.1 | Member 3 | N/A (runner-side) | Docker unavailable locally (`MILESTONE_4_READINESS_AUDIT.md`) | **Needs verification** | Verify Docker mount & `--read-only`/workdir constraints on Docker host | Member 3 + Docker Engine |
| `NFR-S3` | Runner no network egress except callback | `PRD.md` §5.1 | Member 3 | N/A (runner-side) | Docker unavailable locally | **Needs verification** | Verify `--network` isolation and callback reachability on Docker host | Member 3 + Docker Engine |
| `NFR-S4` | Short-lived one-time runner callback tokens | `PRD.md` §5.1 | Member 1 & Member 3 | N/A (runner/API-side) | Backend/runner pytest suites **BLOCKED** locally | **Needs verification** | Verify token scoping/expiry/single-use in live backend & runner tests | Member 1 & Member 3 |
| `NFR-S5` | Short-lived auth tokens / sessions | `PRD.md` §5.1 | Member 1 & Member 2 | Not implemented on `nikhil`; `origin/main` `api/client.ts` uses bearer/credentials | None executed locally | **Not started** | Integrate session expiry handling & `401` redirect/re-auth prompt if auth ships | Member 1 auth endpoints |
| `NFR-S6` | Input validation at API boundary (+ client guard) | `PRD.md` §5.1 | Shared (Member 1 API + Member 2 guard) | `NewRunPage.tsx` validates inputs + renders 422 details (`errors.ts`) | `NewRunPage.test.tsx` (`2/3` PASS); backend contract tests **BLOCKED** locally | **Partially completed** | Verify 422 error shape parity between `api/errors.ts` and FastAPI live | Member 1 live FastAPI |
| `NFR-S7` | No high/critical dependency vulnerabilities | `PRD.md` §5.1 | Shared (Member 2 npm + Team pip) | Prior `npm.cmd audit` reported `3 vulnerabilities (1 moderate, 2 critical)` in `frontend` | Prior `npm.cmd audit` check (see readiness context); `pip-audit` not run | **Partially completed** | Review and remediate the 2 critical / 1 moderate npm vulnerabilities (with approval) and audit Python deps | User approval to update/fix npm dependencies + Python env |
| `NFR-S8` | Security docs distinguish requirements vs implemented controls | `PRD.md` §5.1 | Shared (Team) | `docs/SECURITY.md` & `docs/MILESTONE_4_READINESS_AUDIT.md` separate proposed vs verified | Inspected in docs | **Completed** | Keep separation accurate as features merge | None |
| `NFR-U1` | Complete verification flow < 2 minutes | `PRD.md` §5.2 | Shared (Team E2E) | Submission + RunDetail polling UI drafted on `nikhil` | Live timing **BLOCKED** locally (no Python/PostgreSQL/Docker) | **Blocked** | Time complete Submit -> Run -> Results -> Findings flow in live browser | Live Backend + Docker Runner |
| `NFR-U2` | Dashboard understandable & documented (`README`) | `PRD.md` §5.2 | Member 2 | `DashboardPage.tsx` exists uncommitted on `nikhil`; `frontend/README.md` exists only on `origin/main` (absent on `nikhil` disk) | `DashboardPage.test.tsx` (`2/3` PASS, `1` FAIL) | **Partially completed** | Add/reconcile `frontend/README.md` with start commands & `VITE_*` env vars on `nikhil` | Branch reconciliation |
| `NFR-U3` | Responsive behavior across mobile/tablet/desktop | `PRD.md` §5.2 | Member 2 | `AppShell.css` & `ui.css` implement responsive layout & drawer | `App.test.tsx` (`2/2` PASS for drawer toggle & Escape) | **Partially completed** | Test responsive layouts at `<640px`, `640–1024px`, `>=1024px`, `>=1440px` across all pages | None |
| `NFR-U4` | WCAG 2.1 AA accessibility target | `PRD.md` §5.2 | Member 2 | Semantic landmarks, `<h1-h2>`, `aria-live`, `aria-label`, Escape close in `AppShell`, state & badge components | Unit tests verify ARIA roles/labels & Escape (`App.test.tsx`, `States.test.tsx`); full AA audit unrun | **Needs verification** | Run axe-core / Lighthouse accessibility check, contrast verification (`>=4.5:1`), 200% zoom check | None |
| `NFR-U5` | Explicit states (loading, empty, error, success, disconnected, unverified) | `PRD.md` §5.2 | Member 2 | `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState` wired into `DashboardPage`/`RunDetailPage` | `States.test.tsx` (`5/5` PASS); page tests partially failing (`3` uncommitted files) | **Partially completed** | Fix failing page integration tests & verify states on Findings/AI/Patch panels | Live backend error scenarios |
| `NFR-P1` | Dashboard loads < 2s (local dev) | `PRD.md` §5.3 | Member 2 | `DashboardPage.tsx` + Vite bundle | Not measured in browser/Lighthouse | **Needs verification** | Measure local Vite dev/preview load time against live API | Running local API |
| `NFR-P2` | API responds < 500ms (p95) | `PRD.md` §5.3 | Member 1 | Out of Member 2 scope | **BLOCKED** locally (no Python/PostgreSQL) | **Blocked** | Benchmark FastAPI response latency locally | Member 1 backend runtime |
| `NFR-P3` | Runner spawn time < 500ms | `PRD.md` §5.3 | Member 3 | Out of Member 2 scope | **BLOCKED** locally (no Python/Docker) | **Blocked** | Benchmark runner container/process startup | Member 3 runner runtime |
| `NFR-A1` | No secrets in code, git history, logs, browser, `.env.example` | `PRD.md` §7.2 | Shared (Team) | Frontend `api/config.ts` exposes no secrets | Manual inspection on `nikhil`; post-Phase-1 build & secret scan not run | **Needs verification** | Run secret scan + inspect `dist/` production bundle after final Phase 1/2 edits | None |
| `NFR-A2` | Runner cannot access outside workdir or unauthorized network | `PRD.md` §7.2 | Member 3 | N/A (runner-side) | **BLOCKED** locally (no Docker) | **Blocked** | Execute runner isolation negative tests | Member 3 + Docker Engine |
| `NFR-A3` | No broken relative markdown links or unsupported claims | `PRD.md` §7.2 | Shared (Team) | Docs audited manually | Automated markdown link check not run | **Needs verification** | Run relative markdown link verification across all `docs/*.md` & `README.md` | None |
| `NFR-A4` | Unapproved/TBD items visibly marked `[TBD]` / `Provisional` | `PRD.md` §7.2 | Shared (Team) | `docs/DESIGN.md`, `docs/DECISIONS.md`, `docs/API.md`, audits mark `[TBD]`/`Provisional` | Inspected in repository docs | **Completed** | Maintain clear labels as items resolve | None |
| `NFR-A5` | All 14 MVP smoke tests pass (`docs/TESTING.md` §2) | `PRD.md` §7.2 | Shared (Team) | Partial frontend coverage only (`42/47` unit tests pass) | 0/14 E2E smoke tests executed locally | **Blocked** | Complete integration & run all 14 smoke tests against live Backend + Runner | Branch sync + live Python/PostgreSQL/Docker |

---

## 4. Complete Acceptance Criteria Mapping (`A-1` through `A-7`)

| Requirement ID | Original Acceptance Criterion | Source | Member Ownership | Frontend Implementation | Test Evidence | Status | Remaining Work | Dependency |
|---|---|---|---|---|---|---|---|---|
| `A-1` | Developer can sign in with Google or GitHub and remain authenticated across page reload | `PRD.md` §7.1 | Shared (Member 1 + Member 2) | None on `nikhil`; `origin/main` has `SignInNoticePage.tsx` + `api/auth.ts` (unverified locally) | None executed | **Not started** | Implement/reconcile OAuth flow & verify reload persistence | Member 1 OAuth configuration |
| `A-2` | Dashboard loads as the first screen and lists recent verification runs | `PRD.md` §7.1 | Member 2 (+ Member 1) | `App.tsx` (`/`) + `DashboardPage.tsx` (uncommitted on `nikhil`); `origin/main` `DashboardPage.tsx` | `App.test.tsx` (`2/2` PASS); `DashboardPage.test.tsx` (`2/3` PASS, `1` FAIL) | **Partially completed** | Fix `DashboardPage.test.tsx` hydration test, adopt `GET /api/v1/runs`, verify in browser | Member 1 `GET /api/v1/runs` |
| `A-3` | Developer can submit a code snippet and see a new verification run appear | `PRD.md` §7.1 | Shared (Member 2 + Member 1) | `NewRunPage.tsx` submits `repo_url` + `commit_sha` (no inline snippet UI or backend support) | `NewRunPage.test.tsx` (`2/3` PASS, `1` FAIL); live API `NOT TESTED` | **Partially completed** | Fix failing `NewRunPage.test.tsx` assertion, clarify `FR-10` snippet vs Repo+SHA scope, test live | Member 1 `POST /api/v1/runs` (+ snippet contract decision) |
| `A-4` | Verification run progresses from `pending` -> `running` -> terminal state within 60s timeout | `PRD.md` §7.1 | Shared (Member 3 + Member 1 + Member 2 polling) | `useVerificationRunPolling.ts` + `RunDetailPage.tsx` (uncommitted) | `useVerificationRunPolling.test.tsx` (`3/3` PASS); live execution **BLOCKED** locally | **Blocked** | Run real job end-to-end with live Backend + Docker Runner and verify polling stops on terminal state | Member 1 Backend + Member 3 Runner + Docker/PostgreSQL |
| `A-5` | Findings appear in dashboard/run details with severity, file path, line number, and message | `PRD.md` §7.1 | Shared (Member 3 + Member 1 + Member 2) | `FindingsList.tsx` (`nikhil` unused by `RunDetailPage`); `origin/main` has `FindingsPanel.tsx` | `VerificationComponents.test.tsx` (`FindingsList` `2/2` PASS); live/page flow unverified | **Partially completed** | Wire Findings panel into `RunDetailPage.tsx` (Phase 2) and test against real findings | Member 1 findings API + Member 3 runner output |
| `A-6` | Developer can view finding detail and take action (`accept` / `dismiss`) | `PRD.md` §7.1 | Shared (Member 2 + Member 1) | Not implemented on `nikhil`; `origin/main` has `FindingDetailModal.tsx` + `PATCH /api/v1/findings/{id}` | None executed locally | **Not started** | Implement/reconcile `FindingDetailModal` + `accept`/`dismiss` actions and test state updates | Member 1 `PATCH /api/v1/findings/{id}` |
| `A-7` | Runner timeout or crash is handled gracefully (`timeout` / `error` status) without breaking the UI | `PRD.md` §7.1 | Shared (Member 3 + Member 1 + Member 2) | `JobStatusBadge` (`timed_out`, `failed`), `TestOutcomeBadge` (`error`, `unverified`), `UnverifiedState`, `ErrorState`, `RunDetailPage.tsx` | `StatusBadges.test.tsx` (`3/3`), `States.test.tsx` (`5/5`); `RunDetailPage.test.tsx` (`1/4` PASS, `3` FAIL); live timeout/crash untested | **Partially completed** | Fix `RunDetailPage.test.tsx` error/404 assertions and verify real timeout/crash payloads from Backend+Runner | Member 1 & Member 3 error/timeout payloads |

---

## 5. Frontend Milestones Mapping

### A. Original Plan (`docs/ROADMAP.md`)

| Milestone | Scope | Source | Ownership | Current Evidence | Status | Remaining Work |
|---|---|---|---|---|---|---|
| **Phase 0** | Docs baseline + `DECISIONS.md` gate before code | `ROADMAP.md` §1 | Shared (Team) | All docs committed prior to scaffolding | **Completed** | Keep docs synced when team resolves conflicts |
| **Day 1 AM** | Resolve `O-001`, Stitch screens, `/signin`, Dashboard shell, Theme toggle | `ROADMAP.md` §2 | Member 2 (per active role) + Team | Shell implemented & tested (`App.test.tsx` `2/2`); Stack chosen in code; Auth/Theme only on `origin/main`; Stitch absent | **Partially completed** | Create/import Stitch designs, add Theme toggle on `nikhil`, reconcile Auth decision |
| **Day 1 PM** | Recent Runs list on Dashboard + Submission UI (`/run/new`) wired to API | `ROADMAP.md` §3 | Member 2 + Member 1 | Uncommitted `DashboardPage.tsx` & `NewRunPage.tsx` on `nikhil` (`4/6` tests pass); `origin/main` has both unverified locally | **Partially completed** | Fix `2` failing tests (`DashboardPage`, `NewRunPage`), reconcile `GET /api/v1/runs`, test live |
| **Day 2 AM** | Option A local runner execution & result callback persistence | `ROADMAP.md` §4 | Member 1 & Member 3 | Backend/Runner exist in repo; no Python/PostgreSQL/Docker locally | **Blocked** | Execute backend + runner tests in configured Python/Docker environment |
| **Day 2 PM** | Findings list, filters, detail modal, accept/dismiss, 14 MVP smoke tests | `ROADMAP.md` §5 | Member 2 + Member 1/3/4 | `FindingsList.tsx` (`2/2` unit tests PASS); `FindingDetailModal` only on `origin/main`; 0/14 smoke tests run | **Partially completed** | Integrate Findings panel, Detail modal, AI panel, Patch review/re-verify, run smoke tests |
| **Post-MVP** | WCAG 2.1 AA audit, Stitch visual regression, Analytics/Trends, Custom rules, AI fix suggestions (`P3`) | `ROADMAP.md` §6 | Shared (Team) | Not implemented (except partial AI explanation service on `origin/main`) | **Not started** | Schedule after MVP E2E demo passes |

### B. Member 2 Incremental Frontend Milestones (1–4)

| Milestone | Scope | Implementation Files | Test Evidence | Status | Remaining Work |
|---|---|---|---|---|---|
| **Milestone 1** | Frontend toolchain setup (React, TS, Vite, Vitest) | `frontend/package.json`, `vite.config.ts`, `tsconfig*.json`, `src/main.tsx` | `tsc -b --noEmit` exits `0` | **Completed** | Add `lint` script (`QA-4`) and re-run `npm.cmd run build` |
| **Milestone 2** | Independent domain types, error taxonomy, HTTP wrapper, polling hooks | `domain/verification.ts`, `api/http.ts`, `errors.ts`, `config.ts`, `utils/safeText.ts`, `hooks/usePolling.ts`, `useVerificationRunPolling.ts` | `17/17` tests PASS (`verification` 2, `http` 9, `safeText` 3, `useVerificationRunPolling` 3) | **Completed** | Reconcile `api/runs.ts` / `contracts.ts` with `origin/main` without duplicating transport |
| **Milestone 3** | App shell + 11 reusable status, verification & state components | `AppShell.tsx`, `JobStatusBadge`, `TestOutcomeBadge`, `TestCounts`, `SafeLogViewer`, `FindingsList`, `AiExplanationPanel`, 5 state components | `20/20` tests PASS (`App` 2, `StatusBadges` 3, `States` 5, `VerificationComponents` 10) | **Completed** | Preserve Milestone 3 components when integrating `origin/main` |
| **Milestone 4 (4.1, 4.2 & Phase 1)** | Post-merge & reconciliation audits + Phase 1 New Run -> Dashboard -> Run Details | `MILESTONE_4_READINESS_AUDIT.md`, `MILESTONE_4_2_RECONCILIATION_AUDIT.md`, uncommitted `DashboardPage`, `NewRunPage`, `RunDetailPage` | Phase 1 tests `5/10` PASS (`5` FAIL); live browser `NOT TESTED` | **Partially completed** | Fix 5 failing unit assertions, reconcile `nikhil` with `origin/main`, test live, then build Phase 2 (Findings/AI) & Phase 3 (Patch/Re-verify) |

---

## 6. Stitch Design Requirements Completion Mapping

| ID | Design / Stitch Requirement | Source | Implementation Status | Test / Inspection Evidence | Status | Remaining Work |
|---|---|---|---|---|---|---|
| `SD-1` | Hybrid theme palette & semantic CSS variables (`--bg-primary`, `--accent-primary`, etc.) | `docs/DESIGN.md` §7.1, `DECISIONS.md` `D-008`, `D-009` | `styles/tokens.css` defines hybrid tokens; dark sidebar + light panel applied on `nikhil`; runtime toggle only on `origin/main` (`useTheme.ts`) | Visually verified CSS vars; no theme-toggle test on `nikhil` | **Partially completed** | Reconcile `useTheme.ts` and light/dark/system switcher UI |
| `SD-2` | Layout structure & breakpoints (`<640px`, `640–1024px`, `>=1024px`, `>=1440px`) | `docs/DESIGN.md` §3 | `AppShell.tsx` + `AppShell.css` (collapsible/drawer mobile nav, header, sidebar, main area) | `App.test.tsx` mobile drawer & Escape close PASS | **Partially completed** | Test tablet, desktop & `1440px` layouts visually across all pages |
| `SD-3` | Route architecture (`/`, `/signin`, `/run/new`, `/run/:id`, `/settings`, `/settings/theme`) | `docs/DESIGN.md` §4 | `nikhil` has `/`, `/run/new`, `/run/:runId`, `/repositories`, `/settings`; `/signin` & `/settings/theme` absent (`origin/main` adds `/signin` + theme setting) | `App.test.tsx` tests `/` -> `/repositories` -> `/settings` | **Partially completed** | Add `/run/:id` + `/settings` theme controls and decide `/signin` vs `/repositories` route set |
| `SD-4` | Component states (loading, empty, error, success, disabled, focus, reduced-motion) | `docs/DESIGN.md` §§5–6 | `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState`, `JobStatusBadge`, `TestOutcomeBadge` | `States.test.tsx` (`5/5` PASS), `StatusBadges.test.tsx` (`3/3` PASS) | **Completed** | Wire any remaining states into Findings/AI/Patch views |
| `SD-5` | Stitch exploration & link: Dashboard (`[TBD]`) | `docs/DESIGN.md` §11–12 | No Stitch URL, screenshot, or export in repo | Inspected `docs/DESIGN.md` §12 (`[TBD]`) | **Not started** | Design/export Dashboard in Stitch or explicitly waive/defer via team decision |
| `SD-6` | Stitch exploration & link: Sign-in (`[TBD]`) | `docs/DESIGN.md` §12 | No Stitch URL or export in repo | Inspected `docs/DESIGN.md` §12 (`[TBD]`) | **Not started** | Design in Stitch if auth remains in MVP |
| `SD-7` | Stitch exploration & link: New Run (`[TBD]`) | `docs/DESIGN.md` §12 | No Stitch URL or export in repo | Inspected `docs/DESIGN.md` §12 (`[TBD]`) | **Not started** | Design/export New Run screen in Stitch |
| `SD-8` | Stitch exploration & link: Findings List (`[TBD]`) | `docs/DESIGN.md` §12 | No Stitch URL or export in repo | Inspected `docs/DESIGN.md` §12 (`[TBD]`) | **Not started** | Design/export Findings List screen in Stitch |
| `SD-9` | Stitch exploration & link: Finding Detail (`[TBD]`) | `docs/DESIGN.md` §12 | No Stitch URL or export in repo | Inspected `docs/DESIGN.md` §12 (`[TBD]`) | **Not started** | Design/export Finding Detail modal/view in Stitch |
| `SD-10` | Stitch exploration & link: Settings (`[TBD]`) + Visual Regression gate | `docs/DESIGN.md` §§11–12, `TESTING.md` §1 | No Stitch URL or export; no visual regression check executed | Inspected `docs/DESIGN.md` §12 (`[TBD]`) & `TESTING.md` §1 | **Not started** | Design Settings in Stitch & compare implemented UI vs Stitch specs |

**Stitch Summary (`10` items):** `1` Completed (`SD-4`), `3` Partially completed (`SD-1`–`SD-3`), `6` Not started (`SD-5`–`SD-10`). Note: Figma was explicitly rejected under `docs/DECISIONS.md` `R-006`.

---

## 7. Testing and Accessibility Mapping

### A. 14 MVP Smoke Tests (`docs/TESTING.md` §2)

| Smoke Test | Scenario | Ownership | Status | Evidence / Reason |
|---|---|---|---|---|
| **#1** | Sign in with Google | Member 1 + 2 | **Not started** | No OAuth on `nikhil`; `origin/main` unverified locally |
| **#2** | Sign in with GitHub | Member 1 + 2 | **Not started** | No OAuth on `nikhil`; `origin/main` unverified locally |
| **#3** | Theme toggle persists across reload | Member 2 | **Not started** | No theme switcher on `nikhil`; `origin/main` `useTheme` unverified locally |
| **#4** | Submit code snippet -> run appears | Member 1 + 2 | **Not started** | Snippet input unsupported (`FR-10` uses Repo+SHA); `NewRunPage.test.tsx` (`2/3` PASS) |
| **#5** | Connect GitHub repo (optional) -> runs | Member 1 + 2 | **Not started** | `RepositoriesPage.tsx` is a placeholder |
| **#6** | Runner executes & updates status (`running` -> `completed`) | Member 3 + 1 + 2 | **Blocked** | No local Python/PostgreSQL/Docker |
| **#7** | Findings appear with severity, file, line | Member 3 + 1 + 2 | **Blocked** | Live runner blocked locally; unit `FindingsList` (`2/2` PASS) |
| **#8** | Finding detail modal shows code, explanation, suggestion | Member 2 + 4 + 1 | **Not started** | Absent on `nikhil`; `origin/main` `FindingDetailModal` unverified locally |
| **#9** | Accept finding fix marks resolved | Member 2 + 1 | **Not started** | No fix-apply workflow; `origin/main` PATCH accept unverified locally |
| **#10** | Dismiss finding hides it / persists state | Member 2 + 1 | **Not started** | Absent on `nikhil`; `origin/main` PATCH dismiss unverified locally |
| **#11** | Runner timeout (`>60s`) shows `timeout` + retry | Member 3 + 1 + 2 | **Blocked** | Live runner blocked locally; `RunDetailPage.test.tsx` assertions fail |
| **#12** | Runner crash shows `error` + log link | Member 3 + 1 + 2 | **Blocked** | Live runner blocked locally; `RunDetailPage.test.tsx` assertions fail |
| **#13** | Sign out clears session & redirects | Member 1 + 2 | **Not started** | No auth flow on `nikhil` |
| **#14** | Session persists across reload | Member 1 + 2 | **Not started** | No auth flow on `nikhil` |

### B. Quality, Build & WCAG 2.1 AA Gates (`docs/TESTING.md` §4, `docs/DEVELOPMENT.md` §4, `docs/DESIGN.md` §10)

| Gate ID | Requirement | Command / Evidence Observed | Status | Remaining Work |
|---|---|---|---|---|
| `QA-1` | TypeScript strict check (`npm.cmd run typecheck`) | `tsc -b --noEmit` exit `0` on current `nikhil` working tree | **Completed** | Re-run after future test/integration fixes |
| `QA-2` | Frontend unit & integration tests (`npm.cmd test`) | `vitest run`: `8/11` files PASS (`42/47` PASS, `5/47` FAIL in uncommitted Phase 1 tests) | **Partially completed** | Fix `5` failures across `DashboardPage.test.tsx`, `NewRunPage.test.tsx`, `RunDetailPage.test.tsx`; run `origin/main` suite after merge |
| `QA-3` | Vite production build (`npm.cmd run build`) | Last passed at `9fdae55`; **not re-run** after 13 modified + 11 untracked Phase 1 files | **Needs verification** | Run `npm.cmd run build` on working tree after fixing test issues |
| `QA-4` | ESLint / Lint check (`npm run lint`) | No `lint` script in `frontend/package.json` | **Not started** | Add ESLint script & config (if approved by team) |
| `QA-5` | WCAG 2.1 AA (keyboard nav, focus rings, `>=4.5:1` contrast, 200% zoom, `0` console errors) | Semantic HTML, `Escape` drawer close & ARIA live labels tested in `App.test.tsx`/`States.test.tsx`; automated a11y/zoom unaudited | **Needs verification** | Run axe-core/Lighthouse audit, verify contrast & 200% zoom manually |

---

## 8. Member Ownership and Dependencies

### Ownership Matrix (Working Team Assignment)

| Domain | Owner | Owned Modules / Tasks | Coordination Required With |
|---|---|---|---|
| **Backend, DB & Auth API** | **Member 1** | FastAPI app, PostgreSQL/Alembic, `/api/v1/runs`, `GET /api/v1/runs` list, `/findings`, `/ai-analysis`, `/auth/*`, runner callbacks | **Member 2** (API response parity & CORS), **Member 3** (claim/heartbeat/results), **Member 4** (AI payload) |
| **Frontend & UI/UX** | **Member 2** *(Nikhil, shared with Prashant on `origin/main`)* | React + TS + Vite UI, routing, Dashboard, New Run, Run Details, Findings & Modal, AI display, Patch review, Re-verification UI, Settings, Theme toggle, Vitest suite, `frontend/README.md` | **Member 1** (confirmed endpoints & `FR-10` snippet vs Repo+SHA), **Member 4** (AI response & patch diff schema), **Team** (Stitch designs & `nikhil` <-> `origin/main` reconciliation) |
| **Verification Runner** | **Member 3** | Option A local Docker runner, workspace/commit pinning, FS/network isolation, resource caps, timeout enforcement, test/finding/log emission | **Member 1** (callback/heartbeat contracts), **Member 2** (realistic logs, checks, findings & failure payloads) |
| **Gemini AI Analysis** | **Member 4** | Server-side Gemini integration (no key in browser), structured failure explanation, optional proposed fix/patch generation | **Member 1** (persistence & `/ai-analysis` exposure), **Member 2** (`AiExplanationPanel` & future patch diff fields) |

### Critical Cross-Member Dependencies Blocking Member 2
1. **Branch Reconciliation (`nikhil` vs `origin/main`):** `nikhil` backend lacks `GET /api/v1/runs`, `/findings`, `/ai-analysis`, and `/auth/*` that already exist on `origin/main` (`af1b4f2`), while `origin/main` also carries Prashant's duplicate frontend components alongside Nikhil's Milestone 1–3 components.
2. **Backend Contract Decisions for Missing Core Product Loops:**
   - **Repository / Fixture Catalog API:** Needed if `RepositoriesPage.tsx` is to list real repositories/fixtures (`demo-fixtures/basic_pytest`) instead of manual URL entry.
   - **Snippet vs. Repo+SHA (`FR-10` vs `contracts/runs.py`):** Must confirm whether inline snippet submission is dropped or added to `RunCreateRequest`.
   - **Patch Proposal & Re-Verification (`parent_run_id`) Contract:** Neither `nikhil` nor `origin/main` backend provides a structured diff/patch endpoint or `parent_run_id` link to prove "whether the fix worked" across two runs.
3. **Host Runtime Dependencies:** Python `>=3.11`, PostgreSQL, and Docker Engine must be installed/available (or hosted remotely) before Member 2 can run real browser E2E verification.

---

## 9. Confirmed Completed Work

Verified directly by tool execution and code inspection on local `nikhil` (`9fdae55` working tree):
1. **TypeScript & Vite Frontend Toolchain (`Milestone 1`, `QA-1`, `NFR-1`, `NFR-5`):** `tsc -b --noEmit` exits `0` with strict TS enabled and zero unapproved dependencies (`package.json`, `vite.config.ts`).
2. **Independent Frontend Architecture (`Milestone 2`, `17/17` PASS):**
   - Domain separation (`job_status` vs `test_outcome`, terminal status checks) in `domain/verification.ts` (`verification.test.ts`: `2/2` PASS).
   - Safe text sanitization & formatters in `utils/safeText.ts` & `utils/formatters.ts` (`safeText.test.ts`: `3/3` PASS).
   - Typed HTTP transport, runtime config & error classification in `api/http.ts`, `api/errors.ts`, `api/config.ts` (`http.test.ts`: `9/9` PASS).
   - Cancel-safe polling hooks stopping at terminal states in `hooks/usePolling.ts` & `useVerificationRunPolling.ts` (`useVerificationRunPolling.test.tsx`: `3/3` PASS).
3. **App Shell & Reusable UI Components (`Milestone 3`, `FR-25`, `SD-4`, `20/20` PASS):**
   - Responsive `AppShell.tsx` with dark sidebar, Dashboard-first `/` route, and Escape-closable mobile drawer (`App.test.tsx`: `2/2` PASS).
   - `JobStatusBadge` & `TestOutcomeBadge` (`StatusBadges.test.tsx`: `3/3` PASS).
   - `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState` (`States.test.tsx`: `5/5` PASS).
   - `TestCounts`, plain-text XSS-safe `SafeLogViewer`, `FindingsList`, `AiExplanationPanel` (`VerificationComponents.test.tsx`: `10/10` PASS).
4. **Documentation & Transparency Standards (`NFR-8`, `NFR-A4`, `Phase 0`):** Security, API, Design, and Audit docs explicitly distinguish implemented controls from `[TBD]`/`Provisional` requirements.

---

## 10. Partially Completed Work

1. **Uncommitted Phase 1 Core Workflow Pages (`FR-6`–`FR-8`, `FR-12`–`FR-13`, `FR-18`, `A-2`, `A-3`, `A-7`, `QA-2`):**
   - `NewRunPage.tsx` (`2/3` PASS, `1` FAIL: duplicate submission guard assertion).
   - `DashboardPage.tsx` (`2/3` PASS, `1` FAIL: `hydrates tracked runs` timing out; also relies on per-ID hydration rather than `GET /api/v1/runs`).
   - `RunDetailPage.tsx` (`1/4` PASS, `3` FAIL: duplicate `Tests: Failed` text selector + 404 assertion; polling/cancellation wired in code, untested against real backend).
2. **Findings Integration (`FR-16`, `FR-19`, `FR-22`, `A-5`):** `FindingsList.tsx` exists and passes unit tests on `nikhil`, but is not wired into `RunDetailPage.tsx` (nor is `FindingDetailModal` present on `nikhil`). `origin/main` has `FindingsPanel.tsx` + `FindingDetailModal.tsx` unverified locally.
3. **Hybrid Theme, Breakpoints & Routes (`FR-9`, `FR-23`, `FR-24`, `NFR-U3`, `SD-1`–`SD-3`):** Hybrid CSS tokens (`styles/tokens.css`) and mobile drawer work on `nikhil`, but light/dark/system runtime switcher (`useTheme.ts`) and `/signin` exist only unverified on `origin/main`.
4. **Frontend Security Hygiene & Documentation (`NFR-7`, `NFR-S1`, `NFR-S6`, `NFR-S7`, `NFR-U2`, `NFR-U5`):** `SafeLogViewer` protects against HTML execution on `nikhil` (`origin/main` `LogsViewer.tsx` lacks `sanitizeLogText`); `frontend/README.md` is missing from `nikhil` disk; `npm.cmd audit` previously flagged 2 critical + 1 moderate vulnerabilities.
5. **Reconciliation & Team Alignment (`NFR-2`–`NFR-4`):** Audits exist, but `nikhil` and `origin/main` have not yet been reconciled into one clean frontend architecture.

---

## 11. Not-Started Work

1. **Google / GitHub OAuth, Sign-Out, MFA & Account Recovery (`FR-1`–`FR-5`, `NFR-S5`, `A-1`, Smoke `#1`, `#2`, `#13`, `#14`):** Completely absent on `nikhil` (MFA & recovery absent on all branches).
2. **Inline Code Snippet Submission (`FR-10`, Smoke `#4`):** Neither `NewRunPage.tsx` nor `contracts/runs.py` supports pasted code snippets.
3. **Repositories / Demo-Fixture Workspace (`FR-11`, Smoke `#5`):** `RepositoriesPage.tsx` is a placeholder on both `nikhil` and `origin/main`.
4. **Finding Detail Modal & Triage Actions on `nikhil` (`FR-20`, `FR-21`, `A-6`, Smoke `#8`–`#10`):** Not started on `nikhil` (`origin/main` has unverified `FindingDetailModal.tsx` with accept/dismiss only, no fix/patch-apply flow).
5. **Proposed Fix Diff Review & Re-Verification Comparison:** Neither `nikhil` nor `origin/main` implements structured patch diff review or a before/after re-verification comparison workflow.
6. **All 6 Stitch Screen Explorations & Visual Regression (`FR-26`, `SD-5`–`SD-10`):** All 6 links in `docs/DESIGN.md` §12 remain `[TBD]`; 0 Stitch artifacts exist in repo.
7. **ESLint / `npm run lint` (`QA-4`) & Post-MVP Items (`ROADMAP.md` §6):** No ESLint setup in `frontend/package.json`; analytics/custom rules not started.

---

## 12. Blocked Work

| Item(s) | Reason for Block | Required to Unblock |
|---|---|---|
| **Live End-to-End Verification Flow (`A-4`, `NFR-U1`, `NFR-A5`, Smoke `#6`, `#7`, `#11`, `#12`)** | Local Windows host lacks Python `>=3.11`, PostgreSQL (`psql`), and Docker Engine (`docker`). | Run Backend + PostgreSQL + Docker Runner locally on a configured host or connect frontend to deployed integration API/runner. |
| **Backend & Runner Performance/Security Gates (`NFR-P2`, `NFR-P3`, `NFR-A2`)** | Backend and Docker runner cannot be started or benchmarked on this host. | Provision Python `>=3.11`, PostgreSQL, and Docker Engine to execute `backend`, `contracts`, and `runner` pytest suites. |

*(Note: On local `nikhil` specifically, `DashboardPage` run-list pagination and Findings/AI integration are also structurally blocked until `nikhil` reconciles with Member 1's endpoints on `origin/main`.)*

---

## 13. Work Requiring Verification

1. **Member 1 & 3 Backend/Runner Behavior (`FR-14`, `FR-17`, `NFR-6`, `NFR-S2`–`NFR-S4`):** Claiming, callback token security, Option A container FS/network isolation, and status updates exist in code/audit reports but have zero local runtime execution evidence.
2. **Production Build After Phase 1 Edits (`QA-3`, `NFR-S1`, `NFR-A1`):** `npm.cmd run build` was not re-run after uncommitted edits across 13 modified + 11 untracked Phase 1 files; bundle cleanliness and secret-free output need re-verification.
3. **Accessibility, Performance & Link Integrity (`NFR-U4`, `NFR-P1`, `NFR-A3`, `QA-5`):** WCAG 2.1 AA contrast (`>=4.5:1`), 200% zoom reflow, `<2s` dashboard load time, zero runtime console errors, and markdown relative link validation have not been executed.
4. **Entire `origin/main` (`af1b4f2`) Frontend Codebase:** Contains 5 test files (`dashboard`, `runSubmission`, `runDetail`, `api`, `phase15Integration`) plus `FindingsPanel`, `FindingDetailModal`, `AiAnalysisPanel`, `useTheme`, and `SignInNoticePage`, **all unverified locally** (`@testing-library/user-event` is not installed on `nikhil`).

---

## 14. Conflicting or Missing Requirements

1. **Member 2 Responsibility Conflict (`docs/TEAM.md` vs Active Assignment & `origin/main:frontend/README.md`):**
   - `docs/TEAM.md` §2 & `docs/ROADMAP.md` §3 assign Member 2 to Code Submission, Verification API & Runner Integration (with Member 1 owning Dashboard/Stitch and Member 4 owning Findings UI).
   - Active instructions & `origin/main:frontend/README.md` assign Member 2 (`nikhil`) as **Frontend & UI/UX owner**, Member 1 as Backend, Member 4 as Gemini AI.
2. **Code Snippet vs. Repo + Commit SHA Input (`PRD.md` `FR-10`, `A-3`, `TESTING.md` #4 vs `contracts/runs.py`):**
   - Original PRD specifies submitting/pasting a **code snippet** (`FR-10`, `FR-12` size check), whereas `contracts/runs.py` (`RunCreateRequest`) requires an HTTP/HTTPS `repo_url` + 40-char `commit_sha` with no snippet field.
3. **API Contract Drift (`docs/API.md` vs `backend/` & `contracts/`):**
   - `docs/API.md` proposes `/api/runs`, cursor pagination, `DELETE /api/runs/:id`, and `PATCH /api/findings/:id`.
   - Implemented backend uses `/api/v1/runs`, `POST /api/v1/runs/{id}/cancel`, offset/limit pagination (`origin/main`), and `/api/v1/findings/{id}` (`origin/main`).
4. **Missing Original Documents & Design Artifacts:**
   - `PIG.md` was requested in discovery checks but does not exist on any branch or commit.
   - All 6 Stitch design links in `docs/DESIGN.md` §12 remain `[TBD]`; no Stitch screenshots/specs exist.
5. **Stack, Env Prefix & AI Module Drift:**
   - `docs/DECISIONS.md` on `nikhil` still lists `O-001`–`O-003` (`TBD`), `docs/ENVIRONMENT.md` specifies `NEXT_PUBLIC_*`, whereas code uses React + Vite (`VITE_*`) and Python FastAPI + PostgreSQL.
   - `origin/main` contains two AI module references (`ai/codesentinel_ai` vs `backend/failure_analysis/` in `origin/main:docs/DECISIONS.md` `D-013`/`D-014`).

---

## 15. Consolidated List of All Remaining Member 2 Tasks

Ordered dependency-first (without generating implementation prompts or roadmaps):

1. **Stabilize Local Phase 1 Tests & Verify Build (`nikhil`):**
   - Fix the 5 failing assertions in uncommitted `DashboardPage.test.tsx` (`1`), `NewRunPage.test.tsx` (`1`), and `RunDetailPage.test.tsx` (`3`).
   - Re-run `npm.cmd run typecheck`, `npm.cmd test`, and `npm.cmd run build` cleanly.
2. **Reconcile `nikhil` Frontend with `origin/main` (`af1b4f2`):**
   - Preserve Member 2's tested Milestone 2–3 foundation (`api/http.ts`, `errors.ts`, `useVerificationRunPolling.ts`, `JobStatusBadge`, `TestOutcomeBadge`, `TestCounts`, `SafeLogViewer` + `sanitizeLogText`, 5 state components, `AppShell`).
   - Adopt `GET /api/v1/runs`, `FindingsPanel` / `FindingDetailModal` / triage (`accept`/`dismiss`), `AiAnalysisPanel`, `useTheme` light/dark/system toggle, and `frontend/README.md` without duplicating components or HTTP clients.
   - Resolve `@testing-library/user-event` dependency alignment and verify the merged Vitest suite passes (`0` failures).
3. **Complete Core Product Workflow Gaps (Coordinated with Members 1, 3 & 4):**
   - Wire `FindingsList`/`FindingsPanel` + `FindingDetailModal` (with `file:line:column`, severity, message, snippet, suggestion, and `accept`/`dismiss`) into `RunDetailPage.tsx`.
   - Wire `AiExplanationPanel`/`AiAnalysisPanel` to `GET /api/v1/runs/{id}/ai-analysis` keeping AI analysis visually distinct from verified test results (`UnverifiedState` / honest error handling).
   - Clarify & implement `RepositoriesPage.tsx` (supported repos / `demo-fixtures/basic_pytest` selector) pending Member 1's repository/fixture list endpoint or approved fixture list.
   - Build **Patch Diff Review & Re-Verification** UI (proposed fix diff viewer + "Re-verify fix" run launch & before/after result comparison) once Member 1/4 define the patch/re-run contract.
   - Confirm team scope on `FR-1`–`FR-5` (`/signin`, Google/GitHub OAuth, logout, MFA) and `FR-10` (snippet vs Repo+SHA).
4. **Complete Stitch Design, README, Quality & Security Gates:**
   - Reconcile/execute Stitch design specs once team provides exports (or obtain explicit waiver for `SD-5`–`SD-10`).
   - Ensure `frontend/README.md` documents exact start commands and `VITE_*` variables (`NFR-U2`).
   - Address `npm.cmd audit` vulnerabilities (`NFR-S7`) and optionally add ESLint `lint` script (`QA-4`) with approval.
   - Run WCAG 2.1 AA / contrast / 200% zoom / `<2s` load verification (`NFR-U4`, `NFR-P1`, `QA-5`).
5. **Execute Live Browser E2E Verification (`A-1`–`A-7`, `NFR-A5`):**
   - Test New Run -> Dashboard -> Run Details -> Logs/Findings -> AI Explanation -> Triage/Re-verify against live FastAPI + PostgreSQL + Docker Runner and execute applicable smoke tests (`docs/TESTING.md` §2).
