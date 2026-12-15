# CodeSentinel Frontend (`React` + `TypeScript` + `Vite`)

Web dashboard and verification workflow client for CodeSentinel, following [docs/DESIGN.md](../docs/DESIGN.md) and consuming the FastAPI `/api/v1` endpoints defined in `codesentinel_contracts`.

---

## 1. Prerequisites

- Node.js `>= 20` and `npm`
- Running CodeSentinel FastAPI backend (`http://localhost:3001` by default)

---

## 2. Setup & Environment

From `CodeSentinel/frontend/`:

```bash
npm install
```

Configure backend URL (copy `frontend/.env.example` to `frontend/.env.local`; never commit secrets):

```bash
VITE_API_BASE_URL=http://localhost:3001
```

Ensure the backend's `CORS_ORIGINS` includes the frontend dev URL (default `http://localhost:3000`, also `http://127.0.0.1:3000` and `http://localhost:5173`).

---

## 3. Commands

Start dev server (`http://localhost:3000` configured in `vite.config.ts`):

```bash
cd CodeSentinel/frontend
npm run dev
```

Run TypeScript check & production bundle build:

```bash
npm run build
```

Run Vitest component & API tests:

```bash
npm test
```

---

## 4. Implemented Routes & Ownership Layout

| Route | Purpose | Primary Component(s) |
|---|---|---|
| `/` | Dashboard, quick stats, run ID lookup, recent runs | `pages/DashboardPage.tsx`, `components/runs/RecentRunsTable.tsx` |
| `/run/new` | Submit pinned `repo_url` + 40-char `commit_sha` | `pages/NewRunPage.tsx`, `components/runs/RunSubmissionForm.tsx` |
| `/run/:id` | Live status polling, cancel action, checks, findings, bounded logs | `pages/RunDetailPage.tsx`, `components/findings/`, `components/runs/` |
| `/settings`, `/settings/theme` | Hybrid light/dark/system theme preference & API URL view | `pages/SettingsPage.tsx`, `hooks/useTheme.ts` |
| `/signin` | Honest MVP auth status notice (OAuth/MFA planned) | `pages/SignInNoticePage.tsx` |

### Ownership Split (Nikhil & Prashant)
- **API Client, Run Submission & Live Polling (`Nikhil`):** `src/api/`, `src/hooks/useRecentRuns.ts`, `src/pages/DashboardPage.tsx`, `src/pages/NewRunPage.tsx`, `src/components/runs/`.
- **Findings UX, Theme & Shell (`Prashant`):** `src/components/findings/`, `src/components/layout/`, `src/pages/SettingsPage.tsx`, `src/pages/SignInNoticePage.tsx`, `src/styles/`.

---

## 5. Integrated Backend Capabilities (Phase 15)

- **Server-Side Run History (`/`):** Dashboard fetches paginated and filtered verification runs directly from `GET /api/v1/runs`.
- **Persistent Findings & Triage (`/run/:id`):** Retrieves normalized runner findings and AI suggestions from `GET /api/v1/runs/{run_id}/findings` and persists `Accept Fix`, `Mark Fixed`, `Dismiss`, and `Reopen` transitions via `PATCH /api/v1/findings/{finding_id}`.
- **Grounded AI Analysis (`/run/:id`):** Displays `GET /api/v1/runs/{run_id}/ai-analysis`, visually separating deterministic `Verified Execution Facts` from `AI Suggestion` summaries and findings.
- **Honest Auth UX (`/signin`):** Queries `GET /api/v1/auth/providers`, `/api/v1/auth/me`, and `/api/v1/auth/logout`. Enables real Google/GitHub OAuth redirect buttons only when server OAuth client credentials are configured; also supports optional session Bearer JWT testing without fake logins.
