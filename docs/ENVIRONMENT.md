# CodeSentinel — ENVIRONMENT.md

> **Status:** Draft — Placeholder inventory. **No real values.** Update when stack and providers are selected. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Environment Variable Inventory

| Variable | Purpose | Required | Secret | Example Placeholder | Notes |
|---|---|---|---|---|---|
| **Application** | | | | | |
| `NODE_ENV` / `ENVIRONMENT` | Runtime environment | ✅ | ❌ | `development` \| `demo` \| `production` | |
| `PORT` | Web app port | ✅ | ❌ | `3000` | |
| `API_PORT` | API server port | ✅ | ❌ | `3001` | |
| `RUNNER_PORT` | Runner callback port | ✅ | ❌ | `3002` | If HTTP callback |
| `LOG_LEVEL` | Logging verbosity | ❌ | ❌ | `info` \| `debug` \| `warn` | |
| **Authentication (Provisional)** | | | | | |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID | ✅ | ✅ | `xxx.apps.googleusercontent.com` | From Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret | ✅ | ✅ | `GOCSPX-xxxxxxxxxxxx` | From Google Cloud Console |
| `GITHUB_CLIENT_ID` | GitHub OAuth client ID | ✅ | ✅ | `Ov23lixxxxxxxxxxxx` | From GitHub OAuth App |
| `GITHUB_CLIENT_SECRET` | GitHub OAuth client secret | ✅ | ✅ | `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx` | From GitHub OAuth App |
| `SESSION_SECRET` | Session cookie signing | ✅ | ✅ | `openssl rand -hex 32` | Rotate periodically |
| `JWT_SECRET` / `API_SIGNING_KEY` | JWT / token signing | ✅ | ✅ | `openssl rand -hex 32` | RS256: use key pair |
| `JWT_PUBLIC_KEY` | JWT verification (if RS256) | ✅ | ❌ | `-----BEGIN PUBLIC KEY-----...` | |
| **Runner (Option A)** | | | | | |
| `RUNNER_DISPATCH_TOKEN` | API → Runner auth | ✅ | ✅ | `openssl rand -hex 32` | Shared secret or JWT |
| `RUNNER_CALLBACK_SECRET` | Runner → API callback verify | ✅ | ✅ | `openssl rand -hex 32` | HMAC or JWT secret |
| `RUNNER_TIMEOUT_SECONDS` | Max run duration | ✅ | ❌ | `60` | Demo: 60s |
| `RUNNER_MEMORY_MB` | Memory limit per run | ✅ | ❌ | `512` | Demo: 512MB |
| `RUNNER_WORKDIR` | Runner working directory | ✅ | ❌ | `./runner-work` | Must be restricted |
| `RUNNER_ALLOWED_CALLBACK_HOST` | Allowlist for callback | ✅ | ❌ | `localhost:3001` | Security: no egress |
| **Data Store (TBD)** | | | | | |
| `DATABASE_URL` | Primary database connection | ✅ | ✅ | `file:./dev.db` (SQLite) \| `postgresql://...` | Depends on selection |
| `DATABASE_POOL_SIZE` | Connection pool size | ❌ | ❌ | `5` | |
| `REDIS_URL` | Redis for cache/queue | ❌ | ✅ | `redis://localhost:6379` | If used |
| **Failure Analysis (Member 4 — Gemini)** | | | | | |
| `GEMINI_API_KEY` | Gemini API key for failure analysis | ✅ | ✅ | `your-gemini-api-key` | Server-only; never in browser |
| `GEMINI_MODEL` | Gemini model identifier | ❌ | ❌ | `gemini-2.5-flash` | Defaults to `gemini-2.5-flash` |
| `GEMINI_TIMEOUT_SECONDS` | Gemini request timeout (seconds) | ❌ | ❌ | `20` | Defaults to `20` |
| **External Services (Post-MVP)** | | | | | |
| `SENTRY_DSN` | Error tracking | ❌ | ✅ | `https://xxx@sentry.io/xxx` | |
| `POSTHOG_KEY` | Analytics | ❌ | ✅ | `phc_xxxxxxxxxxxx` | Opt-in only |
| **Feature Flags (Proposed)** | | | | | |
| `ENABLE_MFA` | Enable MFA flow | ❌ | ❌ | `false` | Provisional |
| `ENABLE_GITHUB_REPO_CONNECT` | GitHub repo integration | ❌ | ❌ | `false` | Post-MVP |
| `ENABLE_WEBHOOKS` | Incoming webhooks | ❌ | ❌ | `false` | Post-MVP |

---

## 2. Variable Classification

| Classification | Variables | Handling |
|---|---|---|
| **Public / Non-Secret** | `NODE_ENV`, `PORT`, `LOG_LEVEL`, `RUNNER_TIMEOUT_SECONDS`, feature flags | Safe in client bundles if prefixed correctly (e.g., `NEXT_PUBLIC_`) |
| **Secret — Auth** | `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_SECRET`, `SESSION_SECRET`, `JWT_SECRET` | Server-only; never in browser |
| **Secret — Runner** | `RUNNER_DISPATCH_TOKEN`, `RUNNER_CALLBACK_SECRET` | Server + Runner only; rotate per deploy |
| **Secret — Data** | `DATABASE_URL`, `REDIS_URL` | Server only; may contain credentials |
| **Secret — AI Analysis** | `GEMINI_API_KEY` | Backend only (`backend/failure_analysis`); never expose to browser |
| **Secret — External** | `SENTRY_DSN`, `POSTHOG_KEY` | Server only (DSN can be public but treat as secret) |

---

## 3. Environment-Specific Values (Proposed)

### 3.1 Development (Local)
```bash
NODE_ENV=development
PORT=3000
API_PORT=3001
RUNNER_PORT=3002
LOG_LEVEL=debug
DATABASE_URL=file:./dev.db
RUNNER_WORKDIR=./runner-work
# OAuth secrets from local .env (not shared)
```

### 3.2 Demo (2-day MVP)
```bash
NODE_ENV=demo
PORT=3000
API_PORT=3001
LOG_LEVEL=info
DATABASE_URL=file:./demo.db
RUNNER_WORKDIR=./demo-runner-work
# OAuth secrets from demo .env
```

### 3.3 Production (Post-MVP — Not Configured)
```bash
NODE_ENV=production
PORT=3000
LOG_LEVEL=warn
DATABASE_URL=postgresql://... (managed)
# All secrets from platform env vars / secret manager
```

---

## 4. .env.example Template

See [.env.example](../.env.example) at repository root — contains **only placeholders**, no real values.

---

## 5. Validation (Proposed)

- **Startup:** Fail fast if required variables missing
- **Type/Format:** Validate URLs, ports, secrets length
- **Secrets:** Warn if using default/placeholder values in non-development

```typescript
// Example: env validation (Zod)
const envSchema = z.object({
  NODE_ENV: z.enum(['development', 'demo', 'production']),
  PORT: z.coerce.number().default(3000),
  GOOGLE_CLIENT_ID: z.string().min(1),
  GOOGLE_CLIENT_SECRET: z.string().min(1),
  GITHUB_CLIENT_ID: z.string().min(1),
  GITHUB_CLIENT_SECRET: z.string().min(1),
  SESSION_SECRET: z.string().min(32),
  DATABASE_URL: z.string().url().or(z.string().startsWith('file:')),
  // ...
});
```

---

## 6. Related Documents

- [README.md](../README.md)
- [.env.example](../.env.example) — Placeholder template
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment secrets
- [docs/SECURITY.md](SECURITY.md) — Secrets handling rules
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component configuration

---

*Last updated: Phase 0 documentation. Inventory is **provisional** — final list depends on approved stack and providers.*
