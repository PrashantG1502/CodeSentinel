# CodeSentinel — API.md

> **Status:** **Proposals only** — No endpoint details are approved. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. API Responsibilities (Proposed)

| Area | Responsibility |
|---|---|
| **Auth** | Validate OAuth tokens, manage sessions, issue/refresh tokens |
| **Verification Runs** | Create, list, get status, cancel runs |
| **Runner Communication** | Dispatch runs, receive callbacks, validate runner tokens |
| **Findings** | Store, query, filter, paginate findings |
| **User / Project** | Profile, connected accounts, project CRUD |

---

## 2. Proposed Endpoint Groups (Not Approved)

### 2.1 Auth
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/auth/google` | Initiate Google OAuth |
| `GET` | `/auth/google/callback` | Google OAuth callback |
| `GET` | `/auth/github` | Initiate GitHub OAuth |
| `GET` | `/auth/github/callback` | GitHub OAuth callback |
| `POST` | `/auth/logout` | End session |
| `GET` | `/auth/me` | Current user profile |

### 2.2 Verification Runs
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/runs` | Create verification run |
| `GET` | `/api/runs` | List runs (paginated, filterable) |
| `GET` | `/api/runs/:id` | Get run status + summary |
| `DELETE` | `/api/runs/:id` | Cancel pending run |
| `GET` | `/api/runs/:id/findings` | List findings for run |

### 2.3 Runner Communication
| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/runner/dispatch` | API → Runner: dispatch run (internal) |
| `POST` | `/api/runner/callback` | Runner → API: submit results |

### 2.4 Findings
| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/findings` | Query findings (filter by run, severity, file) |
| `PATCH` | `/api/findings/:id` | Update finding status (accept/dismiss) |

---

## 3. Request / Response Conventions (Proposed)

### 3.1 Common Headers
| Header | Required | Description |
|---|---|---|
| `Authorization` | Yes (authenticated) | `Bearer <token>` |
| `Content-Type` | Yes (mutating) | `application/json` |
| `Idempotency-Key` | Optional | For safe retries on `POST` |

### 3.2 Error Format
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable description",
    "details": [
      { "field": "code_ref", "issue": "required" }
    ],
    "request_id": "req_abc123"
  }
}
```

### 3.3 Success Envelope (Optional)
```json
{
  "data": { ... },
  "meta": { "request_id": "req_abc123" }
}
```

### 3.4 Pagination
```json
{
  "data": [...],
  "pagination": {
    "cursor": "opaque_token",
    "has_more": true,
    "limit": 20
  }
}
```

---

## 4. Auth Expectations (Provisional)

- **Google OAuth 2.0** + **GitHub OAuth 2.0** — Primary methods
- **Session:** HttpOnly Secure cookie or short-lived JWT
- **MFA:** Provisional — Passkey or TOTP (see [SECURITY.md](SECURITY.md))
- **Token refresh:** Silent refresh before expiry
- **Scopes:** `user:email`, `read:user` (GitHub); `openid`, `email`, `profile` (Google)

---

## 5. Runner Communication (Proposed)

### 5.1 Dispatch (API → Runner)
```json
POST /api/runner/dispatch
Authorization: Bearer <runner-dispatch-token>
{
  "run_id": "run_abc123",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", // short-lived callback token
  "payload": {
    "code_ref": { "type": "github_pr", "owner": "user", "repo": "repo", "pr": 42 },
    "config": { "language": "typescript", "rules": ["eslint", "typecheck"] },
    "limits": { "timeout_seconds": 60, "memory_mb": 512 }
  }
}
```

### 5.2 Callback (Runner → API)
```json
POST /api/runner/callback
Authorization: Bearer <short-lived-callback-token>
{
  "run_id": "run_abc123",
  "status": "completed", // completed | error | timeout
  "findings": [
    {
      "rule_id": "no-unused-vars",
      "severity": "warning",
      "message": "'x' is assigned a value but never used",
      "file": "src/main.ts",
      "line": 42,
      "column": 5,
      "suggestion": "Remove unused variable"
    }
  ],
  "metrics": { "duration_ms": 1234, "checks_run": 3 }
}
```

**Token claims:** `run_id`, `exp` (5 min), `aud` (runner-callback), `scope` (results:write)

---

## 6. Validation (Proposed)

- **Request bodies:** JSON Schema / Zod / Pydantic validation at API boundary
- **Size limits:** Code payload ≤ 1 MB (MVP); findings ≤ 100 per run
- **Rate limiting:** Per-user, per-endpoint (see [SECURITY.md](SECURITY.md))
- **Runner token:** Validate signature, expiry, audience, one-time use

---

## 7. Versioning (Proposed)

- **Strategy:** URL prefix `/api/v1/` — no breaking changes within v1
- **Deprecation:** 90-day notice, `Sunset` header, migration guide
- **MVP:** v1 only — no versioning complexity needed

---

## 8. Pagination (Proposed)

- **Cursor-based** for lists (runs, findings)
- Default limit: 20, max: 100
- Sort: `created_at` desc default

---

## 9. Open API Decisions (Require Approval)

| Decision | Options | Status |
|---|---|---|
| **Protocol** | REST (OpenAPI), GraphQL, gRPC | **TBD** |
| **Auth token format** | JWT (RS256), PASETO, Opaque + DB | **TBD** |
| **Runner protocol** | HTTP, WebSocket, gRPC | **TBD** |
| **Real-time updates** | SSE, WebSocket, Polling | **TBD** |
| **Webhooks (Post-MVP)** | HMAC-signed, retry policy | **TBD** |

---

## 10. Related Documents

- [README.md](../README.md)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component boundaries
- [docs/SECURITY.md](SECURITY.md) — Auth, runner tokens, rate limits
- [docs/DATA_MODEL.md](DATA_MODEL.md) — Entity definitions
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment constraints

---

*Last updated: Phase 0 documentation. All endpoint details are **proposals** — not approved.*
