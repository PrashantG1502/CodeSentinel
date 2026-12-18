# CodeSentinel

**CodeSentinel** is a full-stack code verification and AI-assisted triage platform. Developers submit a repository URL and pinned 40-character commit SHA, an isolated worker verifies checks in container isolation (`--network=none`, `--read-only`, `--cap-drop=ALL`), PostgreSQL persists structured runs and findings, and an anti-fabrication AI analyzer separates verified execution facts from AI suggestions.

---

## Architecture Overview

| Component | Path | Stack | Responsibility |
|---|---|---|---|
| **Shared Contracts** | [contracts/](contracts/) | Python, Pydantic v2 | Shared enums (`JobStatus`, `TestOutcome`, `FindingSeverity`) & strict request/response models |
| **Backend API** | [backend/](backend/) | FastAPI, SQLAlchemy 2.x, Alembic, PostgreSQL | Run orchestration, atomic `FOR UPDATE SKIP LOCKED` job claiming, JWT/session auth, findings triage, rate limiting, stale lease recovery |
| **Isolated Runner** | [runner/](runner/) | Python, Git CLI, Docker CLI | Hardened `git clone --no-checkout`, pinned commit verification, fail-closed Docker sandbox execution |
| **AI Analyzer** | [ai/](ai/) | Python, Pydantic, HTTPX | Deterministic fact extraction + grounded AI suggestions (`NoOpProvider`, `OpenAICompatibleProvider`, `GeminiProvider`) |
| **Frontend UI** | [frontend/](frontend/) | React 19, TypeScript, Vite | Hybrid light/dark UI matching [docs/DESIGN.md](docs/DESIGN.md) routes (`/`, `/run/new`, `/run/:id`, `/settings`, `/signin`) |

Detailed integration status: [TEAM_INTEGRATION_PLAN.md](TEAM_INTEGRATION_PLAN.md).

---

## Prerequisites

- **Python** `>= 3.11` (verified with `3.13.17`)
- **PostgreSQL** `>= 14` (verified with `PostgreSQL 17.12`)
- **Node.js** `>= 20` & `npm`
- **Git CLI**
- **Docker Engine / Docker Desktop** *(required on the runner host for live container execution; without Docker, the runner fails closed with `SANDBOX_UNAVAILABLE` and never runs untrusted code on the host)*

---

## Windows PowerShell Setup

### 1. Environment Configuration
Never commit `.env`, `.env.local`, or `backend\.env`. The backend loads environment files deterministically using absolute paths (independent of working directory) with explicit precedence:

1. Process/shell environment variables (`$env:...`) — highest precedence
2. `backend\.env`
3. `.env.local` (repository root)
4. `.env` (repository root)

Copy placeholders cleanly if setting up from scratch:

```powershell
Copy-Item .env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

Verify configuration and PostgreSQL connectivity safely (prints dialect, driver, host, port, and database name without exposing credentials):

```powershell
.\.venv\Scripts\python.exe -m app.core.config --check-db
```

Minimum required variables in `.env` for local backend/runner execution:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:your-postgres-password@localhost:5432/codesentinel
RUNNER_AUTH_TOKEN=replace-with-strong-32-char-runner-secret
JWT_SECRET=replace-with-strong-32-char-jwt-secret
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173
AUTH_REQUIRED=false
AI_ENABLED=true
AI_PROVIDER=noop
```

`AUTH_REQUIRED=false` is for local demo use only. Set `ENVIRONMENT=production` and `AUTH_REQUIRED=true` for deployed production; startup rejects production configuration that disables authentication.

Optional external integrations (leave blank if unused; the backend reports unconfigured OAuth honestly as `503 OAUTH_NOT_CONFIGURED`):
- OAuth: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`
- External AI: `AI_PROVIDER=openai` (or `gemini`), `AI_API_KEY`, `AI_MODEL`

### 2. Install Python Packages (`contracts`, `ai`, `backend`, `runner`)

```powershell
# Shared contracts
python -m venv contracts\.venv
.\contracts\.venv\Scripts\python.exe -m pip install -e "contracts[dev]"

# AI analyzer
python -m venv ai\.venv
.\ai\.venv\Scripts\python.exe -m pip install -e contracts
.\ai\.venv\Scripts\python.exe -m pip install -e "ai[dev]"

# Backend
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -e contracts
.\backend\.venv\Scripts\python.exe -m pip install --no-deps -e ai
.\backend\.venv\Scripts\python.exe -m pip install -e "backend[dev]"

# Runner
python -m venv runner\.venv
.\runner\.venv\Scripts\python.exe -m pip install -e contracts
.\runner\.venv\Scripts\python.exe -m pip install -e "runner[dev]"

# Deprecated Phase 0 draft runner test suite (tests/ + member3_runner/; use runner/ for backend integration)
python -m venv member3_runner\.venv
.\member3_runner\.venv\Scripts\python.exe -m pip install -r tests\requirements.txt
```

### 3. Install Frontend Dependencies

```powershell
npm --prefix frontend install
```

### 4. Create Database & Run Alembic Migrations

```powershell
createdb -h localhost -p 5432 -U postgres codesentinel
cd backend
.\.venv\Scripts\alembic.exe upgrade head
cd ..
```

*(To seed demo data locally, submit a run via `POST /api/v1/runs` or the UI at `http://localhost:3000/run/new` — no fake static rows are inserted.)*

---

## Startup Commands (Three Terminals)

**Terminal 1 — FastAPI Backend (`http://localhost:3001`):**
```powershell
# From repository root (or inside backend\ without --app-dir):
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001
```

**Terminal 2 — Frontend UI (`http://localhost:3000`):**
```powershell
cd frontend
npm run dev
```

**Terminal 3 — Isolated Runner Worker (on a Docker-enabled host):**
```powershell
cd runner
$env:RUNNER_AUTH_TOKEN = "your-matching-runner-secret"
..\.venv\Scripts\python.exe -m codesentinel_runner
```

---

## Testing Commands (Windows PowerShell)

**Ordinary Backend Tests (SQLite fallback when `TEST_DATABASE_URL` is unset; PostgreSQL-only tests skip cleanly):**
```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

**PostgreSQL Integration Tests (Requires a dedicated test database, distinct from `backend\.env` `DATABASE_URL`; can also be placed in `.env.test.local`):**
```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:your-test-password@localhost:5432/codesentinel_test"
.\.venv\Scripts\python.exe -m pytest backend\tests -v
Remove-Item Env:TEST_DATABASE_URL
```

---

## Demo Workflow & Judge Presentation Script (~3 Minutes)

1. **Architecture & Readiness (0:00–0:30):** Open `http://localhost:3000`. Point out `api: ready` backed by live PostgreSQL `/health`, theme switcher (`light`/`dark`/`system`), and clean separation between `contracts`, `backend`, `runner`, `ai`, and `frontend`.
2. **Submit Verification Run (0:30–1:15):** Click **New Verification Run** (`/run/new`), enter a valid `https://...` repository URL and full 40-char `commit_sha`, and select allowlisted checks (`pytest`). Explain why embedded credentials in repo URLs and partial commit hashes are rejected client- and server-side (`422`).
3. **Live Runner Claim & Fail-Closed Security (1:15–2:00):** Explain how the runner claims jobs atomically via PostgreSQL `FOR UPDATE SKIP LOCKED`, checks out the exact pinned commit with Git hooks & symlinks disabled, and runs only allowlisted commands in `--network=none`, `--read-only`, `--cap-drop=ALL` containers (failing closed with `SANDBOX_UNAVAILABLE` when Docker Engine is absent).
4. **Results, Findings Triage & Honest AI Separation (2:00–2:45):** On `/run/:id`, show `job_status` (`completed`) vs `test_outcome` (`failed`), bounded logs, **AI Triage & Grounded Facts** (verified execution facts kept separate from `[AI Suggestion]` outputs), and click **Inspect → Accept Fix / Dismiss** persisted via `PATCH /api/v1/findings/{finding_id}`.
5. **Security Highlights (2:45–3:00):** Highlight `AUTH_REQUIRED` JWT/HttpOnly cookies, per-user/workspace ownership (`401`/`403`), stale runner lease recovery, rate limiting (`429`), and secret scrubbing across logs.

---

## Known Limitations & Troubleshooting

- **Docker Engine Not Installed:** Live container runs require Docker Engine / Docker Desktop (`docker info` healthy) with `python:3.12-slim`, `node:20-slim`, and `golang:1.22-alpine` pre-pulled. Without Docker, `RunnerWorker` refuses host execution (`SANDBOX_UNAVAILABLE`).
- **OAuth Redirects Return `503 OAUTH_NOT_CONFIGURED`:** Expected when `GOOGLE_CLIENT_ID`/`SECRET` or `GITHUB_CLIENT_ID`/`SECRET` are omitted. Configure valid OAuth app credentials in `.env` to activate real provider login redirects.
- **Database Connection Refused (`503 DATABASE_UNAVAILABLE`):** Verify PostgreSQL is running on `5432` and `DATABASE_URL` in `.env` uses `postgresql+psycopg://...`.

---

## License

**MIT License** — See the [LICENSE](LICENSE) file at the repository root for the full license text.

*Copyright (c) 2026 CodeSentinel Contributors.*
