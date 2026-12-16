# CodeSentinel Backend (`FastAPI` + `PostgreSQL`)

FastAPI verification orchestration API and PostgreSQL persistence layer for CodeSentinel.
All request/response schemas and enums are imported directly from `codesentinel_contracts` (`../contracts`).

---

## 1. Prerequisites

- Python `>= 3.11`
- PostgreSQL `>= 14` (local or managed)
- Local shared contracts package at `../contracts`

---

## 2. Setup & Installation

From `CodeSentinel/backend/`:

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -e ../contracts
pip install --no-deps -e ../ai
pip install -e ".[dev]"
```

Configure environment variables (copy from repository root `.env.example` into `.env`, never commit `.env`):

```bash
# Required for backend startup & migrations:
DATABASE_URL=postgresql+psycopg://postgres:your-password@localhost:5432/codesentinel
RUNNER_AUTH_TOKEN=replace-with-random-secret
```

---

## 3. Database Migrations (Alembic)

Apply schema migrations to PostgreSQL:

```bash
cd CodeSentinel/backend
alembic upgrade head
```

Rollback one revision if needed:

```bash
alembic downgrade -1
```

Schema tables created:
- `users` (user identity & OAuth provider subject)
- `workspaces` (multi-tenant workspace scoping)
- `verification_runs` (pinned `commit_sha`, `owner_user_id`, `job_status`, `test_outcome`, runner lease & timestamps)
- `run_results` (structured `checks`, `findings`, `metrics`, bounded `logs_excerpt`, submission digest)
- `findings` (normalized persistent findings separating `runner` verified facts from `ai` suggestions and triage status `open | accepted | dismissed | fixed`)
- `run_ai_analyses` (persisted post-run AI summaries, `verified_facts`, and degraded/skipped status diagnostics)

---

## 4. Configuration Diagnostics & Running the API Server

Environment loading is CWD-independent with precedence:
1. Shell / process environment variables (`$env:DATABASE_URL`, etc.)
2. `backend\.env`
3. Repository root `.env.local`
4. Repository root `.env`

Safe non-secret configuration and database check (Windows PowerShell, from repo root or `backend\`):

```powershell
# From repo root:
.\.venv\Scripts\python.exe -m app.core.config --check-db
```

Run the API server from repo root or `backend\`:

```powershell
# From repo root:
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 3001

# Or from backend\:
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 3001
```

Interactive OpenAPI docs: `http://localhost:3001/docs`

---

## 5. Implemented Endpoints

### Public / Frontend (Member 2) & AI (Member 4)
- `GET /health` — Service & PostgreSQL readiness check (`200` when ready, `503` when DB unavailable)
- `GET /api/v1/runs` — Paginated, filtered run list (`limit`, `offset`, `job_status`, `test_outcome`, `repo_url`, `commit_sha`, `workspace_id`) scoped to the caller
- `POST /api/v1/runs` — Validate run request, pin `commit_sha`, create `queued` run (`201`, or `200` on idempotent replay)
- `GET /api/v1/runs/{run_id}` — Retrieve `job_status`, `test_outcome`, runner & lifecycle timestamps
- `GET /api/v1/runs/{run_id}/results` — Retrieve structured checks, runner findings, metrics, and bounded logs
- `GET /api/v1/runs/{run_id}/findings` — Retrieve persistent findings and triage status (`status`, `severity`, `include_ai`)
- `GET /api/v1/runs/{run_id}/ai-analysis` — Retrieve grounded AI summary, separate `verified_facts`, and AI suggestions
- `POST /api/v1/runs/{run_id}/cancel` — Cancel `queued`, `claimed`, or `running` run (`409` if already completed/failed/timed out)
- `PATCH /api/v1/findings/{finding_id}` — Update finding triage status (`open | accepted | dismissed | fixed`) and resolution note

### Authentication & OAuth (`/api/v1/auth`)
- `GET /api/v1/auth/providers` — Reports `auth_required` and whether Google/GitHub OAuth credentials are configured
- `GET /api/v1/auth/me` — Returns authenticated user profile via Bearer JWT or HttpOnly `cs_session` cookie
- `POST /api/v1/auth/logout` — Clears session cookie
- `GET /api/v1/auth/google` / `/callback` — Real Google OAuth 2.0 flow (`503 OAUTH_NOT_CONFIGURED` until `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET` are set)
- `GET /api/v1/auth/github` / `/callback` — Real GitHub OAuth flow (`503 OAUTH_NOT_CONFIGURED` until `GITHUB_CLIENT_ID` & `GITHUB_CLIENT_SECRET` are set)

### Runner-Only (Member 3, `Authorization: Bearer <RUNNER_AUTH_TOKEN>`)
- `POST /api/v1/runner/claim` — Atomically claim next `queued` job via `FOR UPDATE SKIP LOCKED`
- `POST /api/v1/runner/runs/{run_id}/heartbeat` — Validate runner ownership & lease, transition `claimed -> running`, detect cancellation, extend lease
- `POST /api/v1/runner/runs/{run_id}/results` — Idempotent terminal result submission (`completed` / `failed` / `timed_out`) with pinned `commit_sha` check and bounded logs

---

## 6. Running Tests (Windows PowerShell)

**Ordinary backend test suite (uses isolated SQLite fallback when `TEST_DATABASE_URL` is unset):**

```powershell
# From repo root (or inside backend\ using ..\.venv\Scripts\python.exe -m pytest tests -v):
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

**PostgreSQL integration tests (must point `TEST_DATABASE_URL` to a dedicated test database — never the application database):**

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:your-test-password@localhost:5432/codesentinel_test"
.\.venv\Scripts\python.exe -m pytest backend\tests -v
Remove-Item Env:TEST_DATABASE_URL
```

- If `TEST_DATABASE_URL` is set and distinct from the application `DATABASE_URL`, Alembic migrations and live `FOR UPDATE SKIP LOCKED` / PostgreSQL integration tests run against that test database.
- If `TEST_DATABASE_URL` matches the application database, `conftest.py` refuses to run destructive fixtures (`TRUNCATE` / Alembic downgrade).
- Otherwise, PostgreSQL-only live tests (`@pytest.mark.postgres`) skip with the exact diagnostic reason, offline Alembic PostgreSQL DDL and `FOR UPDATE SKIP LOCKED` SQL compilation tests run via mocks/dialect compilation, and API/lifecycle/auth/idempotency tests execute against an isolated SQLite fallback.
