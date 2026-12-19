# CodeSentinel — DEPLOYMENT.md

> **Status:** Draft — ₹0 / free-tier-first constraints. **No providers selected.** See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Deployment Constraints (Agreed)

| Constraint | Detail |
|---|---|
| **Budget** | ₹0 / free-tier-first — no paid infrastructure for demo |
| **Model** | Local runner (Option A) + Online API |
| **Environment separation** | Demo only — no staging/prod distinction needed for MVP |
| **Secrets** | Environment variables only; never in code or git |
| **Data store** | TBD — ephemeral acceptable for demo |

---

## 2. Deployment Model (Option A — Accepted Direction)

```mermaid
flowchart TB
    subgraph Demo["Demo Environment (Local Machine)"]
        Browser["🌐 Browser"]
        WebApp["🌐 Web App\n(Static hosting or local dev server)"]
        API["⚙️ Online API\n(Local process or free cloud)"]
        Runner["🏃 Local Runner\n(Same machine, isolated process)"]
        DataStore[("Data Store\nTBD: SQLite / Memory / Free DB")]
    end

    Browser --> WebApp
    Browser --> API
    WebApp --> API
    API --> DataStore
    API -.->|"Dispatch + Callback"| Runner
```

**Key:** API and Runner run on the **same machine** for demo. Web App served locally or via free static hosting (Vercel, Netlify, GitHub Pages, Cloudflare Pages).

---

## 3. free-tier-first Provider Options (Not Selected)

### 3.1 Web App Hosting (Static / SSR)
| Provider | Free Tier | Notes |
|---|---|---|
| **Vercel** | Hobby: 100 GB bandwidth, unlimited personal | Best for Next.js, React |
| **Netlify** | Free: 100 GB bandwidth, 300 build mins | Good for any static/SSR |
| **Cloudflare Pages** | Free: Unlimited bandwidth, 500 builds/mo | Fast, global CDN |
| **GitHub Pages** | Free: 1 GB storage, 100 GB bandwidth | Static only, custom domain |
| **Firebase Hosting** | Free: 10 GB storage, 360 MB/day | Google integration |

### 3.2 API Hosting
| Provider | Free Tier | Notes |
|---|---|---|
| **Fly.io** | Free allowance: 3 shared-cpu-1x VMs, 160 GB out | Good for containers |
| **Railway** | $5 trial credit, then paid | Simple, but not free long-term |
| **Render** | Free: 750 hrs/mo web service, sleeps after inactivity | Easy, but cold starts |
| **Vercel/Netlify Functions** | Included in hosting free tier | Serverless, 10s timeout (Hobby) |
| **Local only** | Free | For demo — run API locally |

### 3.3 Data Store
| Provider | Free Tier | Notes |
|---|---|---|
| **SQLite (local file)** | Free | Zero config, demo-friendly |
| **Supabase (PostgreSQL)** | Free: 500 MB DB, 1 GB file storage | Auth built-in, generous |
| **Neon (PostgreSQL)** | Free: 0.5 GB storage, branching | Serverless, branching |
| **PlanetScale (MySQL)** | Free: 5 GB storage, 1 billion reads | Vitess-backed |
| **Turso (libSQL)** | Free: 9 GB total, 500 locations | SQLite-compatible, edge |
| **Redis (Upstash)** | Free: 10k commands/day, 256 MB | Serverless Redis |

### 3.4 Runner Hosting (Local for Demo)
| Option | Notes |
|---|---|
| **Same machine** | Simplest for demo; process isolation |
| **Docker Desktop** | If container isolation needed |
| **WSL2 (Windows)** | Linux environment for runner |

---

## 4. Environment Separation (Proposed for Post-MVP)

| Environment | Purpose | URL Pattern |
|---|---|---|
| **Demo** | 2-day MVP demo | `localhost:3000` / `CodeSentinel-demo.vercel.app` |
| **Development** | Daily development | `localhost:3000` / `dev.CodeSentinel.example.com` |
| **Staging** | Pre-production testing | `staging.CodeSentinel.example.com` |
| **Production** | Live users | `app.CodeSentinel.example.com` |

> **MVP:** Only **Demo** environment needed. All others are post-MVP.

---

## 5. Secrets Management (Required)

| Secret | Where Stored | Demo Value |
|---|---|---|
| `GOOGLE_CLIENT_ID` | `.env` / Platform env vars | From Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | `.env` / Platform env vars | From Google Cloud Console |
| `GITHUB_CLIENT_ID` | `.env` / Platform env vars | From GitHub OAuth App |
| `GITHUB_CLIENT_SECRET` | `.env` / Platform env vars | From GitHub OAuth App |
| `SESSION_SECRET` | `.env` / Platform env vars | `openssl rand -hex 32` |
| `API_SIGNING_KEY` | `.env` / Platform env vars | `openssl rand -hex 32` |
| `RUNNER_CALLBACK_SECRET` | `.env` / Platform env vars | `openssl rand -hex 32` |
| `DATABASE_URL` | `.env` / Platform env vars | `file:./dev.db` (SQLite) |

**Rules:**
- ✅ All secrets in `.env` (gitignored)
- ✅ Platform env vars for deployed environments
- ❌ Never in code, docker images, or git history
- ❌ Never in `.env.example` (placeholders only)

---

## 6. Deployment Checklist (Demo)

| Step | Description | Done? |
|---|---|---|
| 1 | `.env` created from `.env.example` with demo values | ⬜ |
| 2 | Google OAuth app configured (redirect: `http://localhost:3000/auth/google/callback`) | ⬜ |
| 3 | GitHub OAuth app configured (redirect: `http://localhost:3000/auth/github/callback`) | ⬜ |
| 4 | Dependencies installed (`npm ci` / `pnpm install` / `pip install`) | ⬜ |
| 5 | Database initialized (`npx prisma migrate deploy` / `sqlite3 dev.db < schema.sql`) | ⬜ |
| 6 | Build passes (`npm run build` / `go build` / `cargo build --release`) | ⬜ |
| 7 | Web app starts (`npm run start` / `python -m uvicorn`) | ⬜ |
| 8 | API starts (`npm run start:api` / separate process) | ⬜ |
| 9 | Runner starts (`npm run runner` / `python -m runner`) | ⬜ |
| 10 | Smoke test passes (see [docs/TESTING.md](TESTING.md)) | ⬜ |

---

## 7. Health Checks (Proposed)

| Component | Check | Interval |
|---|---|---|
| **Web App** | `GET /health` → 200 | 30s |
| **API** | `GET /api/health` → 200 + DB ping | 30s |
| **Runner** | Process alive, can accept dispatch | 10s (during runs) |
| **Data Store** | Connection pool healthy | 30s |

---

## 8. Rollback & Demo Recovery Plan

| Scenario | Recovery |
|---|---|
| **Web app build fails** | Revert to last working commit; `git revert` or redeploy previous Vercel/Netlify deploy |
| **API crashes** | Restart process (PM2 / systemd / `npm run start:api`); check logs |
| **Runner hangs** | Kill process (`pkill -f runner`); restart; API marks run `timeout` |
| **Database corrupted** | Demo: delete `dev.db`, re-run migrations; data is ephemeral |
| **OAuth misconfigured** | Verify redirect URIs in Google/GitHub console; match `.env` |
| **Port conflict** | Change ports in `.env`; restart services |
| **Secrets rotated** | Update `.env` / platform env vars; restart services |

**Demo recovery time target:** < 5 minutes for any single component failure.

---

## 9. Open Deployment Decisions (Require Approval)

| Decision | Options | Status |
|---|---|---|
| **Web app hosting** | Vercel, Netlify, Cloudflare Pages, GitHub Pages | **TBD** |
| **API hosting** | Fly.io, Render, Vercel Functions, Local only | **TBD** |
| **Data store** | SQLite, Supabase, Neon, Turso, PlanetScale | **TBD** |
| **Process manager** | PM2, systemd, Docker Compose, bare `node`/`python` | **TBD** |
| **Reverse proxy** | Nginx, Caddy, Cloudflare Tunnel, none (local) | **TBD** |
| **SSL/TLS for demo** | `localhost` (no TLS), mkcert, Cloudflare Tunnel | **TBD** |

---

## 10. Related Documents

- [README.md](../README.md)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Deployment model
- [docs/SECURITY.md](SECURITY.md) — Secrets, runner isolation
- [docs/ENVIRONMENT.md](ENVIRONMENT.md) — Variable inventory
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/ROADMAP.md](ROADMAP.md) — Deployment milestones

---

## 11. Runtime Security & Worker Constraints

- **Single-worker backend process:** Run FastAPI with a single worker (`uvicorn app.main:app --host 127.0.0.1 --port 3001`, `--workers 1`). Rate limiting (`InMemoryRateLimiter`) and single-use OAuth state tracking (`_CONSUMED_OAUTH_STATES`) are process-local in-memory stores; startup validation fails fast if `WEB_CONCURRENCY > 1` or `UVICORN_WORKERS > 1`.
- **Content Security Policy (CSP):**
  - FastAPI attaches `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'` on `/api/` and `/health` responses.
  - Production frontend builds (`npm run build`) inject a restrictive `<meta http-equiv="Content-Security-Policy">` tag (`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' [<VITE_API_BASE_URL origin>]; object-src 'none'; base-uri 'self'; form-action 'self' https://github.com https://accounts.google.com`).
  - When serving `frontend/dist` behind a reverse proxy or static host, also emit the equivalent `Content-Security-Policy` HTTP header with `frame-ancestors 'none'` (since `<meta>` tags do not enforce `frame-ancestors`).

---

*Last updated: 2026-12-18.*
