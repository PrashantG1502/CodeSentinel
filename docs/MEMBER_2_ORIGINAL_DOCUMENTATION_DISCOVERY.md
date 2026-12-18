# CodeSentinel 2.0 — Member 2 Original Documentation Discovery Report

**Discovery Date:** 2026-12-16  
**Scope:** Documentation discovery and implementation-evidence inventory only (no code modified, no branch changes)

---

## 1. Repository and Git Baseline

Observed directly on disk before any report creation:

- **Absolute Repository Path:** `C:\Code Sentinel 2.0\CodeSentinel`
- **Current Git Branch:** `nikhil`
- **Current HEAD Commit:** `9fdae55772f5c59800f0c7dcc2d584d60ec763ea` (`feat(frontend): complete milestone 3 app shell and UI components`)
- **Git Working-Tree Status (`git status --porcelain=v1 -uall`):** Dirty working tree (23 entries total):
  - **Modified Tracked Files (13):**
    - `frontend/src/App.test.tsx`
    - `frontend/src/App.tsx`
    - `frontend/src/api/errors.ts`
    - `frontend/src/api/http.test.ts`
    - `frontend/src/api/http.ts`
    - `frontend/src/components/layout/AppShell.tsx`
    - `frontend/src/components/states/ErrorState.tsx`
    - `frontend/src/components/ui.css`
    - `frontend/src/components/verification/TestCounts.tsx`
    - `frontend/src/domain/verification.ts`
    - `frontend/src/pages/DashboardPage.tsx`
    - `frontend/src/test/setup.ts`
    - `frontend/vite.config.ts`
  - **Untracked Files (10):**
    - `docs/MILESTONE_4_2_RECONCILIATION_AUDIT.md`
    - `docs/MILESTONE_4_READINESS_AUDIT.md`
    - `frontend/src/api/contracts.ts`
    - `frontend/src/api/runs.ts`
    - `frontend/src/hooks/useRecentRuns.ts`
    - `frontend/src/pages/DashboardPage.test.tsx`
    - `frontend/src/pages/NewRunPage.test.tsx`
    - `frontend/src/pages/NewRunPage.tsx`
    - `frontend/src/pages/RunDetailPage.test.tsx`
    - `frontend/src/pages/RunDetailPage.tsx`
- **Other Branch Context (Read-Only):** Local `main` points to `af8c53e` (Phase 0 docs), while `origin/main` is at `af1b4f2` and `origin/integration/full-project` is at `79173f8`.

---

## 2. Complete Inventory & Index of Relevant Documents

### 2.1 Search Results for Special Documents
- **`PIG.md`:** **NOT FOUND** in the current working tree or across any commit/branch in Git history (`git log --all --name-only`).
- **Stitch Design Exports / Screenshots / Links:** **NOT FOUND** as actual files or populated URLs. All Stitch screen links in `docs/DESIGN.md` (lines 225–235) remain `[TBD]` / `⏳ Not started`.

### 2.2 Document Index

| Exact File Path | Location / Branch | Document Purpose | Relevant Sections | Requirements Supported |
|---|---|---|---|---|
| `AGENTS.md` | Root (`nikhil` / `main`) | Rules for AI coding agents & source-of-truth hierarchy | §§1–11 (Source hierarchy, Architecture boundaries, Security, Ownership, Ask-Before-Deciding) | Phase 0 doc-first gate, no invented architecture/secrets, Stitch UI direction |
| `PRD.md` | Root (`nikhil` / `main`) | Primary product-requirements reference | §§1–10 (Vision, Personas, Journeys, `FR-1`–`FR-26`, `NFR-S1`–`S8`, `NFR-U1`–`U5`, MVP scope, Acceptance `A-1`–`A-7`) | Auth (`FR-1`–`FR-5`), Dashboard (`FR-6`–`FR-9`), Submission (`FR-10`–`FR-12`), Runs (`FR-13`–`FR-18`), Findings (`FR-19`–`FR-22`), Stitch/Theme (`FR-23`–`FR-26`) |
| `README.md` | Root (`nikhil`, Phase 0; updated on `origin/main`) | Project entry point & setup index | On `nikhil`: Phase 0 status; on `origin/main`: Architecture, Prerequisites, Setup, Startup, Demo Script | End-to-end demo workflow, component boundaries, startup commands |
| `docs/PRODUCT.md` | `docs/` (`nikhil` / `main`) | Product analysis summary | §§1–8 (Users, Journey, 8 MVP Must-Haves, Out-of-scope, Demo Criteria, Assumptions, Post-MVP) | Dashboard first screen, <2-min demo flow, post-MVP separation |
| `docs/DESIGN.md` | `docs/` (`nikhil` / `main`) | Visual & UX design direction (Stitch workflow) | §§1–12 (Hybrid theme, Layout, Breakpoints, Routes, Component states, Tokens §7.1, Dashboard §8, Findings §9, WCAG 2.1 AA §10, Stitch §11–12) | Hybrid light/dark tokens, responsive layout, routes, component states, Stitch handoff rules |
| `docs/TEAM.md` | `docs/` (`nikhil` / `main`) | Team structure & ownership matrix | §§1–7 (Member 1–4 focus, Ownership Matrix, Interfaces, Escalation) | Original Member 1–4 role split and cross-member handoffs |
| `docs/ROADMAP.md` | `docs/` (`nikhil` / `main`) | Phased MVP & post-MVP implementation plan | §§1–7 (Phase 0, Day 1 AM/PM, Day 2 AM/PM, Critical Path, Post-MVP, Scope Guardrails) | Sequencing, Day 1/Day 2 milestones, visual regression & accessibility polish |
| `docs/DEVELOPMENT.md` | `docs/` (`nikhil` / `main`) | Git workflow, commands & Definition of Done | §§1–8 (Branching, Conventional commits, Local setup, Lint/Typecheck/Test/Build, Integration order, DoD) | PR criteria, `lint`/`typecheck`/`test`/`build`, Stitch match gate |
| `docs/TESTING.md` | `docs/` (`nikhil` / `main`) | QA strategy & 14 MVP smoke tests | §§1–8 (Test layers, 14 Smoke Tests, Test snippets, Acceptance, Failure paths, Accessibility) | 14 smoke-test checklist, failure paths, WCAG 2.1 AA, no console errors |
| `docs/API.md` | `docs/` (`nikhil`, Phase 0; `origin/main` adds §11) | Proposed REST API conventions & contracts | §§1–9 (Auth, Runs, Runner, Findings, Error envelope, Versioning, Pagination) | `{error: {code, message, details, request_id}}` format, `/api/v1/` prefix |
| `docs/ARCHITECTURE.md` | `docs/` (`nikhil` / `main`) | System context, boundaries & trust zones | §§1–9 (Context, FE/BE/Runner boundaries, Sequence diagram, Trust boundaries, Failure modes) | Browser <-> Online API <-> Option A local runner boundaries, timeout/error handling |
| `docs/DATA_MODEL.md` | `docs/` (`nikhil` / `main`) | Proposed core entities & sensitivity | §§1–8 (User, Project, Verification Run, Finding, Sensitive fields) | Run status vocabulary, finding fields, secret redaction rules |
| `docs/SECURITY.md` | `docs/` (`nikhil` / `main`) | Threat model & security checklist | §§1–15 (Assets, STRIDE, Auth/MFA, Runner isolation, Secrets, Logging, MVP Gate) | No browser secrets (`VITE_*` / `NEXT_PUBLIC_`), input validation, unverified isolation disclaimers |
| `docs/ENVIRONMENT.md` | `docs/` (`nikhil`; updated on `origin/main`) | Environment variable inventory | §§1–5 (Variables, Public vs Secret classification, Validation) | Public vs secret variable rules, non-secret frontend bundle rules |
| `docs/DEPLOYMENT.md` | `docs/` (`nikhil` / `main`) | Free-tier demo deployment plan | §§1–9 (Demo layout, Ports `3000`/`3001`, Health checks) | Local `localhost:3000` web + `localhost:3001` API + `/health` check |
| `docs/CONTRIBUTING.md` | `docs/` (`nikhil` / `main`) | Collaboration & PR review rules | §§1–8 (Branch naming, PR checklist, Code style, Escalation) | Stitch match review gate, <50-line small functions, no secrets |
| `docs/DECISIONS.md` | `docs/` (`nikhil`; updated on `origin/main`) | Formal decision log (Source of truth #2) | §§1–8 (`D-001`–`D-014`, `P-001`–`P-008`, `R-001`–`R-007`, `O-001`–`O-010`, Conflict Log) | Hybrid theme (`D-008`), Stitch (`D-009`), Option A (`D-005`), OAuth (`D-006`) |
| `.env.example` | Root (`nikhil`; updated on `origin/main`) | Placeholder environment template | All lines | Ports (`3000`/`3001`), `CORS_ORIGINS=http://localhost:3000`, `RUNNER_AUTH_TOKEN` |
| `contracts/README.md` | `contracts/` (`nikhil` / `origin/main`) | Authoritative shared Pydantic v2 contract guide | §§1–7 (Enums, Schemas, `examples/`, Validation rules) | Strict `JobStatus` vs `TestOutcome` separation, 40-char SHA, payload bounds |
| `backend/README.md` | `backend/` (`nikhil` / `origin/main`) | FastAPI + PostgreSQL setup & endpoints | §§1–6 (Setup, Alembic, Uvicorn `:3001`, Endpoints, Tests) | Implemented endpoints & PostgreSQL schema |
| `runner/README.md` | `runner/` (`nikhil` / `origin/main`) | Option A Docker runner setup & limitations | §§1–7 (Env vars, Docker `--network=none`, Supported checks, Limitations) | Allowlisted checks (`pytest`, `ruff`, `unittest`, `npm_test`, `tsc`, `go_test`), `SANDBOX_UNAVAILABLE` |
| `docs/PROJECT_INSPECTION.md` | `docs/` (local `nikhil`) | Milestone 3 pre-build audit report | §§1–12 | Early frontend audit, contract gaps, `retestResult` polling note |
| `docs/MILESTONE_4_READINESS_AUDIT.md` | `docs/` (untracked local) | Post-merge readiness inspection | §§A–K | Module status, runtime blockers (`Python`, `PG`, `Docker` absent locally) |
| `docs/MILESTONE_4_2_RECONCILIATION_AUDIT.md` | `docs/` (untracked local) | Branch reconciliation audit (`nikhil` vs `origin/main`) | §§1–11 | Duplicate file evidence, `origin/main` superset status, consolidation plan |
| `TEAM_INTEGRATION_PLAN.md` | Root (`origin/main` only) | Multi-member Phase 14–17 integration plan | §§1–14 | Authoritative integrated endpoint table, ownership split (`Nikhil` & `Prashant`), demo checklist |
| `frontend/README.md` | `frontend/` (`origin/main` only) | Integrated frontend setup, routes & ownership | §§1–5 | `npm run dev/build/test`, routes (`/`, `/run/new`, `/run/:id`, `/settings`, `/signin`), Nikhil/Prashant split |
| `docs/MEMBER3_RUNNER_SPEC.md` | `docs/` (`origin/main` only) | Runner specification | Full doc | Runner isolation & integration expectations |

---

## 3. Original Project Vision and Frontend Requirements

- **Core Vision (`PRD.md` §1, `docs/PRODUCT.md` §1):** Give developers a lightweight, transparent workflow to submit or connect code, run automated verification checks inside an isolated local runner (Option A), inspect actionable findings, and act on them—within a ~2-day MVP/demo and ₹0 / free-tier-first budget (`D-003`, `D-004`).
- **Original Functional Requirements (`PRD.md` §4):**
  - **Authentication (`FR-1`–`FR-5`, Provisional):** Google OAuth 2.0, GitHub OAuth 2.0, sign-out, provisional MFA UI (Passkeys / TOTP), secure recovery.
  - **Dashboard (`FR-6`–`FR-9`):** First authenticated screen (`FR-6`), recent verification runs list (`FR-7`), prominent create-new-run CTA (`FR-8`), light/dark/system theme toggle (`FR-9`).
  - **Code Submission (`FR-10`–`FR-12`):** Paste code snippet with language selection (`FR-10`), optional GitHub repository/PR connection (`FR-11`), input size/format validation (`FR-12`).
  - **Verification Runs (`FR-13`–`FR-18`):** Create run, show lifecycle statuses (`pending`/`queued`, `running`, `completed`, `error`/`failed`, `timeout`, `cancelled`), display findings (`severity`, `file`, `line`, `message`, `suggestion`).
  - **Findings Review & Actions (`FR-19`–`FR-22`):** Filterable findings list, detail modal (code snippet, explanation, suggestion), actions (`accept`, `dismiss`, `fix`).
  - **UI & Non-Functional (`FR-23`–`FR-26`, `NFR-S*`, `NFR-U*`):** Hybrid light/dark theme, balanced density, dashboard-first navigation, Stitch specs, full flow `< 2 minutes`, WCAG 2.1 AA accessibility, all 4 core states (`loading`, `empty`, `error`, `success`), and zero secrets in the browser.
- **Explicit Original Out-of-Scope Items (`PRD.md` §6.2, `docs/PRODUCT.md` §5, `docs/ROADMAP.md` §7):** Full CI/CD, multi-user orgs/teams, custom rule DSL, historical analytics/trends, auto-fix PR comments, and **AI-assisted fix suggestions were originally marked Post-MVP** (`docs/PRODUCT.md` line 118, `docs/ROADMAP.md` line 146) before later decisions (`D-013`, `D-014` on `origin/main`) added grounded AI failure analysis.

---

## 4. Original Member 2 Task Allocation (and Role Evolution Conflict)

### 4.1 Original Phase 0 Allocation (`docs/TEAM.md`, `docs/ROADMAP.md`, `docs/DEVELOPMENT.md`, `docs/CONTRIBUTING.md`)
In the original Phase 0 documentation, **Member 2 was NOT the primary frontend/Stitch owner**:
- **Original Member 2 (`docs/TEAM.md` lines 12, 27–28, 39–67):** Owned **Code Submission** (repo connect, snippet paste, validation), **Verification API** (request queue, result ingestion, runner dispatch), **API ↔ Runner protocol** (with Member 3), and **Data Model** (with Member 4).
- **Original Member 1 (`docs/TEAM.md` lines 11, 25–26, `docs/ROADMAP.md` lines 65–68):** Owned **Authentication** (Google/GitHub OAuth), **Dashboard** (layout, theme toggle, recent runs), **Settings**, and **Stitch design handoff** (`docs/DESIGN.md` tokens + Stitch visual regression).
- **Original Member 3 (`docs/TEAM.md` lines 13, 29, 33):** Owned **Local Runner (Option A)**, isolation, timeouts, callbacks, and **Security Review**.
- **Original Member 4 (`docs/TEAM.md` lines 14, 30–31):** Owned **Findings UI** (list, filter, detail modal, accept/dismiss), **Testing & CI**, and **Demo Coordination**.

### 4.2 Reassigned Team Allocation (Session Directives & `origin/main` Docs)
- **Member 1 (`Saumya Raj` / Backend):** FastAPI, PostgreSQL, Alembic, endpoints, contracts, job lifecycle.
- **Member 2 (`Nikhil` / You — Frontend & UI/UX):** React + TypeScript + Vite app, routing, reusable components, Dashboard, Verification Details / Run Submission, frontend state/polling, responsive design, frontend tests. *(On `origin/main` `frontend/README.md` §4, frontend work is split between `Nikhil` — API client, run submission, polling, Dashboard, NewRunPage — and `Prashant` — Findings UX, theme, shell, Settings, SignInNotice).*
- **Member 3 (`Saumya Raj` / Runner):** Local isolated Docker runner (`Option A`).
- **Member 4 (`Prakhar` / AI Analysis):** Grounded Gemini/server-side failure analysis (`D-014`).
- **Explicitly Outside Member 2 Scope:** Backend FastAPI implementation, PostgreSQL schema/migrations, local runner execution, and server-side Gemini/AI calls or keys.
- **Cross-Member Dependencies:** Frontend depends on Member 1 for `/api/v1/runs*`, `/health`, `/api/v1/findings/*`, and `/api/v1/auth/*`; on Member 3 for real execution logs, check outcomes, and runner findings; and on Member 4 (via Member 1's API) for grounded AI analysis.

---

## 5. Original Frontend Milestones and Implementation Sequence

From `docs/ROADMAP.md` (§3, lines 58–116) and `docs/DEVELOPMENT.md` (§6 & §8, lines 126–175):

1. **Phase 0 (Complete):** Documentation baseline + `DECISIONS.md` gate before scaffolding.
2. **Day 1 AM — Stack + Stitch + Auth + Shell:** Finalize open stack decision `O-001`, complete Stitch screen designs (`docs/DESIGN.md` §11), implement Google/GitHub sign-in (`/signin`), and build Dashboard shell + Light/Dark/System theme toggle.
3. **Day 1 PM — Submission + Runs List:** Build Recent Runs list on Dashboard and Code Submission UI (`/run/new`) wired to Verification Request API (`create` + `list`).
4. **Day 2 AM — Runner Execution:** Member 3 builds Option A runner + callback; Member 1 persists results/findings.
5. **Day 2 PM — Findings Review & E2E Demo:** Build Findings List, Severity/Status Filters, Finding Detail Modal, and Accept/Dismiss actions (`/run/:id`), then execute all 14 MVP smoke tests (`docs/TESTING.md` §2).
6. **Post-MVP (Deferred):** Accessibility audit (WCAG 2.1 AA), Visual Regression testing (`Stitch <-> implementation`), analytics/trends, custom rules.

---

## 6. Stitch Design Requirements

Documented across `docs/DESIGN.md`, `PRD.md` (`FR-23`–`FR-26`), `docs/DECISIONS.md` (`D-008`, `D-009`, `R-006`), and `AGENTS.md`:

- **Agreed Direction (`D-008`, `D-009`):** Hybrid light/dark theme (system preference + manual toggle persisted in `localStorage` with 150ms transition), balanced information density, dashboard-first entry screen, designed in **Stitch** (Figma rejected under `R-006`).
- **Layout & Breakpoints (`docs/DESIGN.md` §3):**
  - Structure: Header (`Logo | User Menu | Theme Toggle`), Collapsible Sidebar (`Navigation | Recent Runs`), Main Content, Footer.
  - Mobile `< 640px` (sidebar → drawer, stacked cards), Tablet `640–1024px` (collapsible sidebar, 2-col grid), Desktop `>= 1024px` (full sidebar, 3-col grid), Wide `>= 1440px` (centered max-width container).
- **Proposed Routes (`docs/DESIGN.md` §4):** `/` (Landing/Dashboard), `/signin`, `/run/new`, `/run/:id`, `/settings`, `/settings/theme`.
- **Proposed Semantic Color Tokens (`docs/DESIGN.md` §7.1):**
  - `--bg-primary` (`#ffffff` / `#0f1115`), `--bg-secondary` (`#f6f7f9` / `#181a1f`), `--bg-tertiary` (`#edeff3` / `#23262d`), `--text-primary` (`#111315` / `#eaeef4`), `--text-secondary` (`#4b5159` / `#9aa3ad`), `--border-subtle` (`#dfe2e8` / `#2d3139`), `--border-focus` (`#3b82f6` / `#60a5fa`), `--accent-primary` (`#2563eb` / `#3b82f6`), `--accent-success` (`#059669` / `#10b981`), `--accent-warning` (`#d97706` / `#f59e0b`), `--accent-error` (`#dc2626` / `#ef4444`), `--accent-info` (`#0891b2` / `#06b6d4`).
- **Required Component States (`docs/DESIGN.md` §5–6):** Loading (skeleton/spinner), Empty (illustration + copy + CTA), Error (inline/toast + retry), Success, Disabled, Focus (WCAG 2.1 AA visible ring, `prefers-reduced-motion`).
- **Stitch Implementation Sequence & Current Gap (`docs/DESIGN.md` §11–12):** Explore in Stitch → Prototype → Team Review → Export specs/tokens → Antigravity implements → Visual regression check. **None of the 6 Stitch links in §12 (`Dashboard`, `Sign-in`, `New Run`, `Findings List`, `Finding Detail`, `Settings`) have been populated (`[TBD]`).**

---

## 7. Backend Integration Requirements

### 7.1 Original Phase 0 Proposals (`docs/API.md` — Unapproved)
- Proposed `/auth/google`, `/auth/github`, `/auth/logout`, `/auth/me`, `POST /api/runs`, `GET /api/runs` (cursor pagination), `GET /api/runs/:id`, `DELETE /api/runs/:id`, `GET /api/runs/:id/findings`, `PATCH /api/findings/:id`, `{error: {code, message, details, request_id}}`.

### 7.2 Actual Backend Contract on `nikhil` (`9fdae55` — `contracts/` + `backend/`)
- `GET /health` (`backend/app/api/health.py`) → `{"status": "ok", "database": "ok"}` or `503`.
- `POST /api/v1/runs` (`RunCreateRequest` → `RunCreateResponse`, `201`/`200` idempotent replay). Requires `repo_url` (`http://`/`https://`, no creds) + 40-char `commit_sha`.
- `GET /api/v1/runs/{run_id}` (`RunStatusResponse` — `job_status` separate from `test_outcome`, timestamps, `runner_id`, `error_code`, `error_message`).
- `GET /api/v1/runs/{run_id}/results` (`RunResultsResponse` — `summary`, `checks`, `findings`, `logs_excerpt` <= 65,536 chars, `logs_truncated`, `metrics`).
- `POST /api/v1/runs/{run_id}/cancel` (`RunCancelResponse` — `409` on terminal runs).
- **Absent on `nikhil`:** `GET /api/v1/runs` (list runs), findings triage endpoints, AI analysis endpoint, and auth endpoints.

### 7.3 Actual Backend Contract on `origin/main` (`af1b4f2` — `TEAM_INTEGRATION_PLAN.md` + `backend/`)
- Adds `GET /api/v1/runs` (offset/limit + filters), `GET /api/v1/runs/{run_id}/findings`, `GET /api/v1/runs/{run_id}/ai-analysis`, `PATCH /api/v1/findings/{finding_id}`, and `/api/v1/auth/*` (`providers`, `me`, `logout`, `google`, `github`).
- **Still absent on all branches:** Repository/fixture catalog API, proposed patch-diff apply API, and explicit re-verification (`parent_run_id`) backend link.

---

## 8. Testing and Acceptance Criteria

- **Functional Acceptance (`PRD.md` §7.1):** Sign-in persists across reload (`A-1`), Dashboard first (`A-2`), submit code & see run (`A-3`), terminal state within timeout (`A-4`), findings display severity/file/line/message (`A-5`), detail + accept/dismiss (`A-6`), graceful timeout/crash handling (`A-7`).
- **14 MVP Smoke Tests (`docs/TESTING.md` §2):**
  1. Sign in with Google (`#1`), 2. Sign in with GitHub (`#2`), 3. Theme toggle + persist (`#3`), 4. Submit code (`#4`), 5. Connect GitHub repo optional (`#5`), 6. Runner executes (`#6`), 7. Findings appear (`#7`), 8. Finding detail modal (`#8`), 9. Accept fix (`#9`), 10. Dismiss (`#10`), 11. Runner timeout (`#11`), 12. Runner crash (`#12`), 13. Sign out (`#13`), 14. Session persist (`#14`).
- **Quality & Security Gates (`docs/TESTING.md` §4, `docs/DEVELOPMENT.md` §§4 & 7):**
  - Typecheck (`tsc -b --noEmit`), unit/integration tests, production build (`vite build`), lint (`npm run lint` — not yet configured), zero browser console errors, dashboard `< 2s` local load, WCAG 2.1 AA / keyboard & focus / >=4.5:1 contrast, no secrets in bundle or logs.

---

## 9. Existing Implementation Inventory & Feature Verification Matrix

*Note: Local `nikhil` working tree contains committed Milestones 1–3 (`9fdae55`) plus uncommitted Phase 1 work (`M`/`??` files). `origin/main` (`af1b4f2`) separately contains PR #8/#9/#10 integrated frontend pages.*

| Feature Area | Documented Requirement | Existing Implementation (Local `nikhil` Working Tree) | Implementation on `origin/main` (`af1b4f2`) | Actual Test Evidence (Observed Now on `nikhil`) | Verification Status |
|---|---|---|---|---|---|
| **App Shell & Routing** | Header, dark/collapsible sidebar, mobile drawer, routes (`DESIGN.md` §§3–4) | `AppShell.tsx` + `AppShell.css` (dark sidebar, mobile drawer, Escape close); `App.tsx` (`/`, `/run/new`, `/run/:runId`, `/repositories`, `/settings`) | `AppShell.tsx` (uses `global.css`, adds `/health` badge, theme button, `/signin`, `/run/new`, `/run/:id`, footer) | `App.test.tsx`: **2/2 PASS** on `nikhil` (navigates all 4 nav links + mobile drawer toggle/Escape) | **VERIFIED** (on `nikhil` unit tests); `origin/main` suite **NOT VERIFIED** locally |
| **Hybrid Theme & Tokens** | Light/dark/system toggle + persistence + §7.1 tokens (`DESIGN.md` §7, `FR-9`) | `styles/tokens.css` (hybrid light surface + dark sidebar CSS vars), no runtime light/dark toggle | `hooks/useTheme.ts` + `[data-theme="light"\|"dark"]` in `tokens.css` + `SettingsPage.tsx` | No toggle test on `nikhil`; `dashboard.test.tsx` exists on `origin/main` (**NOT VERIFIED** locally) | **PARTIALLY VERIFIED** (tokens exist; toggle only on `origin/main`) |
| **API Client & Polling** | Typed REST client, errors, polling stopping on terminal state | `api/http.ts`, `api/errors.ts`, `api/config.ts`, `api/contracts.ts`, `api/runs.ts`, `hooks/usePolling.ts`, `useVerificationRunPolling.ts` | `api/client.ts` (bearer + credentials), `api/runs.ts`, `api/auth.ts`; `RunDetailPage` uses `setInterval` | `http.test.ts` (**9/9 PASS**), `useVerificationRunPolling.test.tsx` (**3/3 PASS**) | **VERIFIED** (unit tests on `nikhil`) |
| **Dashboard (`/`)** | Recent runs, status badges, New Run CTA, loading/empty/error (`FR-6`–`FR-8`) | Uncommitted `DashboardPage.tsx` (`/health`, `useRecentRuns`, `GET /api/v1/runs/{id}`, UUID lookup, empty/disconnected/error) | `DashboardPage.tsx` (`GET /api/v1/runs` paginated/filtered, stats, UUID lookup) | `DashboardPage.test.tsx`: **2/3 PASS, 1 FAIL** (uncommitted test failed waiting on `runs` hydration due to Node `localStorage` handling) | **PARTIALLY VERIFIED** (mocked tests only; real backend `NOT TESTED`) |
| **New Run (`/run/new`)** | Submit code/repo, validation, create run (`FR-10`–`FR-13`) | Uncommitted `NewRunPage.tsx` (URL/40-char SHA/branch/timeout/checks validation, duplicate submit guard, `POST /api/v1/runs`) | `NewRunPage.tsx` + `RunSubmissionForm.tsx` | `NewRunPage.test.tsx`: **2/3 PASS, 1 FAIL** (uncommitted test failed locating `Job: Queued` after mock submit) | **PARTIALLY VERIFIED** (no snippet paste; real backend `NOT TESTED`) |
| **Run Details (`/run/:id`)** | Live polling, separated `job_status` vs `test_outcome`, counts, duration, bounded logs, cancel | Uncommitted `RunDetailPage.tsx` (`usePolling`, `JobStatusBadge`, `TestOutcomeBadge`, `TestCounts`, `Checks`, `SafeLogViewer`, `Cancel Run`, `UnverifiedState`) | `RunDetailPage.tsx` (`setInterval`, `StatusBadge`, `ChecksTable`, `LogsViewer`, `Cancel Run`) | `RunDetailPage.test.tsx`: **1/4 PASS, 3 FAIL** (`Tests: Failed` matched both badge & check row; 404 test assertion failure) | **PARTIALLY VERIFIED** (badge/log units pass; page integration tests need fixes + live backend) |
| **Safe Logs & Status Badges** | Plain-text logs (no HTML exec), separate job status vs test outcome | `SafeLogViewer.tsx`, `safeText.ts`, `JobStatusBadge.tsx`, `TestOutcomeBadge.tsx`, `TestCounts.tsx` | `LogsViewer.tsx` (no `sanitizeLogText`), `common/StatusBadge.tsx` | `VerificationComponents.test.tsx` (**10/10 PASS**), `StatusBadges.test.tsx` (**3/3 PASS**), `safeText.test.ts` (**3/3 PASS**), `verification.test.ts` (**2/2 PASS**) | **VERIFIED** (unit tests on `nikhil`) |
| **State Components** | Loading, empty, error, disconnected, unverified states | `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState` | `common/EmptyState`, `ErrorBanner`, `LoadingSkeleton` | `States.test.tsx`: **5/5 PASS** | **VERIFIED** (unit tests on `nikhil`) |
| **Findings List, Detail & Actions** | Filter findings, modal with snippet/suggestion, accept/dismiss/fix (`FR-19`–`FR-22`) | Read-only `FindingsList.tsx` (unused by pages; Findings excluded from Phase 1) | `FindingsPanel.tsx` + `FindingDetailModal.tsx` (`PATCH /api/v1/findings/{id}`) | `FindingsList` tested in `VerificationComponents.test.tsx`; `origin/main` `phase15Integration.test.tsx` **NOT VERIFIED** locally | **UNVERIFIED** (not integrated on `nikhil`; `origin/main` tests not run locally) |
| **AI Analysis Display** | Grounded AI explanation kept separate from verified facts | `AiExplanationPanel.tsx` (unused by pages; AI excluded from Phase 1) | `AiAnalysisPanel.tsx` (`GET /api/v1/runs/{id}/ai-analysis`) | `AiExplanationPanel` tested in `VerificationComponents.test.tsx`; `origin/main` AI integration **NOT VERIFIED** locally | **UNVERIFIED** (absent on `nikhil` backend; `origin/main` untested locally) |
| **Auth (`/signin`)** | Google/GitHub OAuth + session persist + logout (`FR-1`–`FR-5`) | **Not implemented** on `nikhil` | `SignInNoticePage.tsx` + `api/auth.ts` + `AppShell` account link | **No tests** executed locally | **NOT VERIFIED / NOT IMPLEMENTED** on `nikhil` |
| **Repositories / Fixtures** | Connect repo (`FR-11`) / select fixture | Placeholder `RepositoriesPage.tsx` only | Placeholder `RepositoriesPage.tsx` only (even though `demo-fixtures/basic_pytest` exists on `origin/main`) | Placeholder render checked in `App.test.tsx` | **NOT STARTED** |
| **Patch Review & Re-verification** | Proposed fix diff review & re-run after fix | **Not implemented** | **Not implemented** (`Finding` only has text `suggestion`) | None | **NOT STARTED** |
| **Settings (`/settings`)** | Account, MFA, theme preference (`DESIGN.md` §4) | Placeholder `SettingsPage.tsx` only | Theme selector + `VITE_API_BASE_URL` readout (`SettingsPage.tsx`) | Placeholder / theme test on `origin/main` not run locally | **PARTIAL** (no account/MFA UI) |

---

## 10. Completed Work Supported by Evidence

On local `nikhil` (`npm.cmd run typecheck` **PASS**, 0 errors; `npm.cmd test` **8/11 files, 42/47 tests PASS**):
1. **TypeScript & Vite Build Toolchain:** `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig*.json`, `frontend/src/main.tsx` (`tsc -b --noEmit` exits `0`).
2. **Domain & Safe Utilities:** `frontend/src/domain/verification.ts` (`verification.test.ts` 2/2 PASS), `frontend/src/utils/safeText.ts` & `formatters.ts` (`safeText.test.ts` 3/3 PASS).
3. **API Transport & Polling Hooks:** `frontend/src/api/http.ts`, `errors.ts`, `config.ts` (`http.test.ts` 9/9 PASS) and `frontend/src/hooks/usePolling.ts`, `useVerificationRunPolling.ts` (`useVerificationRunPolling.test.tsx` 3/3 PASS).
4. **App Shell & Reusable UI Components:** `AppShell.tsx` (`App.test.tsx` 2/2 PASS), `JobStatusBadge` & `TestOutcomeBadge` (`StatusBadges.test.tsx` 3/3 PASS), `TestCounts`, `SafeLogViewer`, `FindingsList`, `AiExplanationPanel` (`VerificationComponents.test.tsx` 10/10 PASS), and `LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState` (`States.test.tsx` 5/5 PASS).

---

## 11. Partially Completed Work

1. **Uncommitted Phase 1 Integration Pages (`nikhil` working tree):** `NewRunPage.tsx` (2/3 tests pass), `DashboardPage.tsx` (2/3 tests pass), and `RunDetailPage.tsx` (1/4 tests pass) exist uncommitted, pass `tsc -b --noEmit`, have 5 failing mocked unit-test assertions, and have **never been tested against a live backend**.
2. **Design System Tokens vs. Stitch Specs:** `styles/tokens.css` implements the `docs/DESIGN.md` §7.1 palette, but the light/dark runtime toggle exists only on `origin/main` (`useTheme.ts`), and Stitch visual alignment is unverified because no Stitch exports exist.
3. **Merged `origin/main` Frontend (`af1b4f2`):** Contains `DashboardPage`, `NewRunPage`, `RunDetailPage`, `FindingsPanel`, `FindingDetailModal`, `AiAnalysisPanel`, `SignInNoticePage`, and `SettingsPage`, **but** has duplicate Milestone 2/3 files, raw `setInterval` polling, and has not been verified locally (`@testing-library/user-event` not installed locally).

---

## 12. Work Not Started

1. **Stitch Screen Designs & Visual Regression (`docs/DESIGN.md` §§11–12, `docs/TESTING.md` §1):** All 6 Stitch links remain `[TBD]`; no Stitch screenshots or visual regression checks exist.
2. **Repositories / Demo-Fixture Workspace (`RepositoriesPage.tsx`):** Placeholder on both `nikhil` and `origin/main`.
3. **Proposed Patch Diff Review & Re-verification Workflow:** No unified diff viewer, patch approval UI, or "Re-verify fix" run-comparison flow exists on any branch.
4. **Snippet Submission UI (`PRD.md` `FR-10`) & GitHub Repo Picker (`FR-11`):** Neither branch implements inline code snippet pasting or GitHub repository listing.
5. **MFA Enrollment UI (`PRD.md` `FR-4`) & Linting (`npm run lint`):** No Passkey/TOTP UI and no ESLint configuration in `frontend/package.json`.

---

## 13. Work Blocked by Other Members or Dependencies

1. **Live End-to-End Frontend ↔ Backend ↔ Runner Verification (`BLOCKED` locally):** Local Windows host has no Python `>=3.11` interpreter (`py.exe`/`python.exe` fail with Windows Store stub OS error 1920), no PostgreSQL (`psql`), and no Docker Engine (`docker`).
2. **Dashboard Run Listing, Findings Triage & AI Analysis on `nikhil` (`BLOCKED` on `nikhil` branch):** `nikhil`'s `backend/app/api/v1/runs.py` lacks `GET /api/v1/runs`, `/findings`, `/ai-analysis`, and `/auth/*` (these exist on `origin/main`, awaiting branch reconciliation).
3. **Stitch Design Fidelity Gate (`BLOCKED`):** Cannot verify "Design matches Stitch spec" (`docs/DEVELOPMENT.md` §7, `docs/CONTRIBUTING.md` §3.2) without exported Stitch designs from the team.

---

## 14. Requirements That Need Further Verification

- **All 14 MVP Smoke Tests (`docs/TESTING.md` §2):** None verified end-to-end against live FastAPI + PostgreSQL + Docker Runner.
- **Uncommitted Phase 1 Page Tests (`NewRunPage.test.tsx`, `DashboardPage.test.tsx`, `RunDetailPage.test.tsx`):** 5 test assertions currently fail in Vitest (alongside Node 26 `--localstorage-file` warning).
- **`origin/main` Frontend Integration Suite (`phase15Integration.test.tsx`, `runDetail.test.tsx`, `runSubmission.test.tsx`, `dashboard.test.tsx`, `api.test.ts`):** Not yet run on this machine.
- **WCAG 2.1 AA Audit & 200% Zoom / `<2s` Load Time (`PRD.md` `NFR-U4`, `NFR-P1`, `docs/DESIGN.md` §10):** Not yet measured with axe-core or Lighthouse.

---

## 15. Conflicting or Missing Documentation

| Conflict / Gap | Source A | Source B | Impact |
|---|---|---|---|
| **Member 2 Role Conflict** | `docs/TEAM.md` (lines 12, 27–28) & `docs/ROADMAP.md` (lines 69–71): Member 2 owns *Code Submission, Verification API & Runner Integration*; Member 1 owns Dashboard/Stitch; Member 4 owns Findings UI | Active team assignment & `origin/main` `frontend/README.md` §4: Member 2 (`nikhil`) owns **Frontend React UI**; Member 1 owns Backend; Member 4 owns AI | Causes confusion over who owns Dashboard, Findings UI, and Stitch handoff |
| **Missing `PIG.md`** | Requested in discovery checklist | Absent from all branches & Git history | Any instructions expected from `PIG.md` are unavailable in repo |
| **Missing Stitch Artifacts** | `docs/DESIGN.md` §11–12 & `docs/DEVELOPMENT.md` §7 require approved Stitch specs | `docs/DESIGN.md` §12 has `[TBD]` for all 6 screens; 0 Stitch files in repo | Only §7.1 tokens & ASCII wireframes exist |
| **Code Snippet vs. Repo+SHA Input** | `PRD.md` `FR-10` & `docs/TESTING.md` §2 #4 specify pasting a code snippet | `contracts/runs.py` (`RunCreateRequest`) requires HTTP/HTTPS `repo_url` + 40-char `commit_sha` (no snippet field) | Frontend cannot submit raw snippets without backend contract changes |
| **API Contract Drift (`docs/API.md` vs Code)** | `docs/API.md` §§2–8 proposes `/api/runs`, `DELETE /api/runs/:id`, cursor pagination | `backend/` implements `/api/v1/runs`, `POST /cancel`, offset pagination, plus `findings` & `ai-analysis` on `origin/main` | `docs/API.md` does not match actual FastAPI routes |
| **Stack & Env Prefix Drift** | `docs/DECISIONS.md` (`O-001`–`O-003` `TBD`), `docs/ENVIRONMENT.md` (`NEXT_PUBLIC_`), `nikhil` `README.md` (Phase 0) | `frontend/` uses React + Vite (`VITE_*`), `backend/` uses FastAPI + PostgreSQL | Stale docs contradict actual codebase |
| **Two AI Implementations on `origin/main`** | `origin/main` `README.md` & `findings_service.py` use `ai/codesentinel_ai` | `origin/main` `docs/DECISIONS.md` (`D-013`, `D-014`) documents `backend/failure_analysis/` | Unclear which AI package is canonical if patch proposals are added |
