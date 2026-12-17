# CodeSentinel Frontend (`React` + `TypeScript` + `Vite`)

Web dashboard and verification workflow client for **CodeSentinel 2.0**, built with React 19, TypeScript, React Router, and Vite (`docs/DESIGN.md`, `contracts/`, and FastAPI `/api/v1` endpoints).

---

## 1. Frontend Architecture

```text
frontend/src/
├── api/            # Typed HTTP transport, error normalization, runtime config, API modules
│   ├── client.ts   # Request wrapper (Bearer + sessionStorage helper, cookies, Retry-After)
│   ├── config.ts   # Non-secret VITE_* runtime configuration
│   ├── errors.ts   # CodeSentinelApiError / ApiError guards and user-facing formatters
│   ├── auth.ts     # /api/v1/auth/* client calls
│   ├── github.ts   # /api/v1/github/* repository/branch/run calls
│   └── runs.ts     # /health, /api/v1/runs/*, /findings/*, /ai-analysis calls
├── components/
│   ├── layout/     # AppShell (dark sidebar, responsive drawer, skip link, health/theme/account header)
│   ├── states/     # LoadingState, EmptyState, ErrorState, DisconnectedState, UnverifiedState
│   ├── status/     # JobStatusBadge & TestOutcomeBadge (strictly separated job vs test status)
│   ├── verification/# SafeLogViewer, FindingsList, FindingDetailModal, TestCounts, AiExplanationPanel
│   ├── findings/   # Persisted finding filters + triage modal (PATCH /api/v1/findings/{id})
│   └── runs/       # Grounded AiAnalysisPanel + legacy run display helpers
├── domain/         # Shared frontend status/outcome helpers and mappers
├── hooks/          # usePolling (scope-keyed polling), useRecentRuns, useTheme
├── pages/          # DashboardPage, NewRunPage, RunDetailPage, RepositoriesPage, SettingsPage, SignInNoticePage
├── styles/         # Hybrid light/dark design tokens (tokens.css) and base styles (global.css)
└── utils/          # sanitizeLogText, boundLogOutput, formatDurationMs, formatRunTimestamp
```

---

## 2. Application Routes

| Route | Component | Purpose |
|---|---|---|
| `/` | `DashboardPage` | Verification summary metrics, Run ID lookup, server-side run history (`GET /api/v1/runs`), and session fallback hydration |
| `/run/new` | `NewRunPage` | Submit repository URL, pinned 40-char SHA-1 commit, optional branch/checks/timeout/idempotency key (`POST /api/v1/runs`) |
| `/run/:runId` | `RunDetailPage` | Live status polling, cancel action, execution metrics, checks table, findings + triage, safe bounded logs, and AI analysis |
| `/repositories` | `RepositoriesPage` | Authenticated GitHub repository discovery (`/api/v1/github/*`), branch SHA preview, and branch-pinned run launch |
| `/settings` | `SettingsPage` | Theme mode selector (`system`, `light`, `dark`), live `/health` check, non-secret `VITE_*` config, and auth/GitHub status |
| `/settings/theme` | `SettingsPage` | Direct route alias for theme and workspace configuration |
| `/signin` | `SignInNoticePage` | Server OAuth provider status (`Google` / `GitHub`), authenticated user session info, logout, and optional session JWT helper |
| `*` | Redirect | Redirects unknown paths to `/` |

---

## 3. API Client Architecture

- **Primary Transport (`src/api/client.ts`):** Sends `fetch` requests against `VITE_API_BASE_URL` (avoiding double `/api` or `/health` prefixes in Vite proxy mode), attaches `credentials: "include"` for `cs_session` HttpOnly cookies and optional `Authorization: Bearer` tokens stored in `sessionStorage`, respects `AbortSignal`, and parses structured backend `ApiErrorEnvelope` payloads plus HTTP `429 Retry-After` headers into `CodeSentinelApiError`.
- **Error Formatting (`src/api/errors.ts`):** `formatApiErrorMessage` translates `network_unavailable`, `timeout`, HTTP error envelopes, and `429 Retry-After` values into user-facing messages without leaking stack traces or fabricated success states.
- **Endpoints Consumed:**
  - `GET /health`
  - `GET /api/v1/runs`, `POST /api/v1/runs`, `GET /api/v1/runs/{run_id}`, `GET /api/v1/runs/{run_id}/results`, `POST /api/v1/runs/{run_id}/cancel`
  - `GET /api/v1/runs/{run_id}/findings`, `PATCH /api/v1/findings/{finding_id}`
  - `GET /api/v1/runs/{run_id}/ai-analysis`
  - `GET /api/v1/auth/providers`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/{google|github}`
  - `GET /api/v1/github/status`, `POST /api/v1/github/authorize`, `DELETE /api/v1/github/connection`, `GET /api/v1/github/repositories`, `GET /api/v1/github/repositories/{owner}/{repo}/branches`, `POST /api/v1/github/runs`

---

## 4. Authentication Handling

- Authentication is governed server-side (`AUTH_REQUIRED` in FastAPI). `AppShell`, `SettingsPage`, `RepositoriesPage`, and `SignInNoticePage` query `GET /api/v1/auth/providers`.
- Live OAuth buttons (`Sign in with Google`, `Sign in with GitHub`) are enabled only when backend provider credentials are configured; otherwise buttons render honestly as disabled/not configured.
- Authenticated sessions use server-set HttpOnly cookies (`credentials: "include"`) or an optional client-side Bearer JWT stored in `sessionStorage` on `/signin` for testing protected API routes.
- OAuth secrets, Gemini keys, and runner tokens are never stored in browser code or `VITE_*` env vars.

---

## 5. Dashboard Workflow (`/`)

1. Checks backend + PostgreSQL readiness via `GET /health`.
2. Requests paginated runs via `GET /api/v1/runs` with server-side `job_status` and `test_outcome` filters.
3. If list endpoints return `404`/`405`/`501`, falls back to hydrating session-tracked UUIDs (`useRecentRuns`, max 15 IDs in `localStorage`) via `GET /api/v1/runs/{run_id}`, surfacing partial `404`/`500`/network warnings and per-run retry rather than silently hiding failed IDs.
4. Supports run lookup by canonical UUID, client search (repository, commit SHA, run ID, branch), and confirmation-gated session history clearing in fallback mode.

---

## 6. New Verification Workflow (`/run/new`)

1. Validates client-side before dispatch: HTTP/HTTPS repository URL without embedded credentials (`user:pass@`), full 40-char hexadecimal SHA-1 commit hash, valid Git branch ref syntax, integer timeout (`5..600` seconds), and safe idempotency key format.
2. Uses an in-flight guard (`inFlightRef`) and disables form controls while submitting to prevent duplicate POST requests.
3. Submits `POST /api/v1/runs`, displays field-level `VALIDATION_ERROR` details + `request_id` on HTTP `422` or disconnected state on `503`/network failure, records `run_id`, and navigates to `/run/{run_id}`.

---

## 7. Run Details Workflow (`/run/:runId`)

1. Validates `:runId` against canonical UUID syntax before issuing backend requests.
2. Polls via `usePolling` using scope-keyed state (`run-detail:{runId}`): clears stale data immediately across run switches, cancels prior `AbortController` requests, and stops polling automatically once `job_status` reaches a terminal state (`completed`, `failed`, `cancelled`, `timed_out`).
3. Fetches `GET /api/v1/runs/{run_id}/results` only when `canHaveExecutionResults(job_status)` is true, isolating `/results` errors so valid run status remains visible without fabricating metrics/checks.
4. Keeps `job_status` (`JobStatusBadge`) strictly separated from `test_outcome` (`TestOutcomeBadge`) and marks `unverified` outcomes via `UnverifiedState`.
5. Renders logs exclusively as plain text inside `<pre><code>` via `SafeLogViewer` + `sanitizeLogText` (stripping ANSI/control bytes, preserving literal `<`/`>` text without HTML parsing, and indicating both backend size-limit truncation and client line/char bounds).

---

## 8. Findings & AI Explanation Workflow (`/run/:runId`)

- When persisted findings return from `GET /api/v1/runs/{run_id}/findings`, `FindingsPanel` supports provenance (`all`, `verified`, `ai`), triage status, severity filtering, search, and `Accept Fix` / `Mark Fixed` / `Dismiss` / `Reopen` transitions (`PATCH /api/v1/findings/{id}` with sanitized modal evidence).
- When persisted findings are unavailable, `RunDetailPage` renders runner `results.findings` in `FindingsList` with title/rule/path search, severity filter/sort, and focus-trapped accessible modal (`verification/FindingDetailModal`).
- `AiAnalysisPanel` separates deterministic `Verified Execution Facts` from `AI Suggestion Summary` (`rejected_ungrounded_count`), and `AiExplanationPanel` renders honest `pending` / `unavailable` advisory notices whenever AI analysis has not completed.

---

## 9. Error, Loading & Accessibility Behavior

- Shared state panels (`LoadingState`, `EmptyState`, `ErrorState`, `DisconnectedState`, `UnverifiedState`) announce alerts via `role="alert"` / `role="status"` and support `retryDisabled` pending feedback.
- `AppShell` provides a keyboard `Skip to main content` link targeting `#main-content`, focus management + `Tab` trapping + `Escape` close inside mobile navigation drawer, and single-`<h1>` heading structure per route.

---

## 10. Environment Configuration

Copy `frontend/.env.example` to `frontend/.env.local` (non-secret variables only):

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `/api` (example) / `http://localhost:3001` (`client.ts`) | API origin or `/api` Vite dev proxy prefix |
| `VITE_API_PROXY_TARGET` | `http://localhost:3001` | Vite dev server proxy target for `/api` and `/health` |
| `VITE_POLL_INTERVAL_MS` | `2500` (`min 1000`) | Run polling interval in milliseconds |
| `VITE_DEMO_MODE` | `false` | Explicit demo flag (does not fabricate API results) |

---

## 11. Running Frontend Locally

From `CodeSentinel/frontend/`:

```bash
npm ci
npm run dev
```

Dev server starts at `http://localhost:3000` (configured in `vite.config.ts`) and proxies `/api` and `/health` to `VITE_API_PROXY_TARGET`. Ensure the FastAPI backend's `CORS_ORIGINS` includes `http://localhost:3000`.

Production bundle check:

```bash
npm run build
```

---

## 12. Running Frontend Tests & Checks

From `CodeSentinel/frontend/`:

```bash
npm run typecheck   # tsc -b --noEmit
npm test            # vitest run (mocked fetch & jsdom unit/integration tests)
npm run build       # tsc -b && vite build
```

- All Vitest tests run with mocked `globalThis.fetch` in `jsdom` (with a Node 26 `localStorage` fallback in `src/test/setup.ts`); they do **not** hit a live FastAPI/PostgreSQL/runner process unless separately tested end-to-end.
- Install dev dependencies cleanly via `npm ci` (ensures `@testing-library/user-event` matches `package-lock.json`).
- Note on merged integration tests: two incoming `origin/nikhil` suites (`src/__tests__/runSubmission.test.tsx`, `src/__tests__/runDetail.test.tsx`) contain lowercase badge casing assertions (`"job: completed"`, `"job: cancelled"`) left from the superseded `common/StatusBadge` module, pending team sign-off to align with `JobStatusBadge`/`TestOutcomeBadge`.

---

## 13. Known Backend Dependencies

- **Local Fixture & Non-GitHub Workspace Listing:** `/repositories` consumes `/api/v1/github/*` for authenticated GitHub OAuth users; there is no backend endpoint yet to list generic workspaces or server-hosted `demo-fixtures/`.
- **Proposed Fix Diff Review UI:** Blocked on backend diff/patch generation & review contract fields (`contracts/` + `backend/`).
- **Parent-Run Re-verification (`parent_run_id`):** Blocked on backend run lineage (`parent_run_id` field / re-run API contract support) before before/after verification comparisons can be rendered without fabrication.
- **MFA & Workspace Membership Management:** Planned on `/settings` pending backend MFA and workspace admin routes.
