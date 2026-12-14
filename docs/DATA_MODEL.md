# CodeSentinel — DATA_MODEL.md

> **Status:** Draft — Core entities only where supported by product understanding. **No database or final schema committed.** See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Core Entities (Proposed)

### 1.1 User
| Field | Type | Notes |
|---|---|---|
| `id` | UUID / ULID | Primary key |
| `email` | String | Unique, from IdP |
| `name` | String | Display name |
| `avatar_url` | String (nullable) | From IdP |
| `auth_provider` | Enum | `google` \| `github` |
| `provider_id` | String | IdP subject claim |
| `mfa_enabled` | Boolean | Provisional |
| `mfa_methods` | JSON | `[{type: "passkey", credential_id: "..."}, {type: "totp"}]` |
| `theme_preference` | Enum | `system` \| `light` \| `dark` |
| `created_at` | Timestamp | |
| `updated_at` | Timestamp | |

### 1.2 Project
| Field | Type | Notes |
|---|---|---|
| `id` | UUID / ULID | Primary key |
| `owner_id` | UUID | → User.id |
| `name` | String | |
| `repo_url` | String (nullable) | GitHub/GitLab URL if connected |
| `default_branch` | String | `main` / `master` |
| `settings` | JSON | Runner config, rule overrides |
| `created_at` | Timestamp | |
| `updated_at` | Timestamp | |

### 1.3 Verification Run
| Field | Type | Notes |
|---|---|---|
| `id` | UUID / ULID | Primary key |
| `project_id` | UUID | → Project.id |
| `triggered_by` | UUID | → User.id |
| `trigger_type` | Enum | `manual` \| `webhook` \| `scheduled` |
| `code_ref` | JSON | `{type: "pr", pr: 42, sha: "abc"}` or `{type: "snippet", content: "..."}` |
| `config` | JSON | Runner config snapshot |
| `status` | Enum | `pending` \| `queued` \| `running` \| `completed` \| `error` \| `timeout` \| `cancelled` |
| `runner_id` | String (nullable) | Runner instance identifier |
| `started_at` | Timestamp (nullable) | |
| `completed_at` | Timestamp (nullable) | |
| `error_message` | String (nullable) | If status = error |
| `metrics` | JSON | `{duration_ms, checks_run, findings_count}` |
| `created_at` | Timestamp | |

### 1.4 Finding
| Field | Type | Notes |
|---|---|---|
| `id` | UUID / ULID | Primary key |
| `run_id` | UUID | → VerificationRun.id |
| `rule_id` | String | e.g., `eslint/no-unused-vars` |
| `severity` | Enum | `error` \| `warning` \| `info` |
| `message` | String | Human-readable |
| `file_path` | String | Relative to repo root |
| `line` | Integer (nullable) | |
| `column` | Integer (nullable) | |
| `snippet` | String (nullable) | Context code (truncated) |
| `suggestion` | String (nullable) | Fix hint |
| `status` | Enum | `open` \| `Accepted` \| `dismissed` \| `fixed` |
| `metadata` | JSON | Rule-specific data |
| `created_at` | Timestamp | |
| `updated_at` | Timestamp | |

---

## 2. Entity Relationships

```mermaid
erDiagram
    USER ||--o{ PROJECT : owns
    USER ||--o{ VERIFICATION_RUN : triggers
    PROJECT ||--o{ VERIFICATION_RUN : has
    VERIFICATION_RUN ||--o{ FINDING : produces
    USER ||--o{ FINDING : acts_on (via status)
```

---

## 3. Data Classification

| Entity | Classification | Retention (Proposed) | Notes |
|---|---|---|---|
| **User** | PII (email, name) | Account lifetime + 30 days | GDPR deletion on request |
| **Project** | Internal | Project lifetime + 90 days | Soft delete |
| **Verification Run** | Operational | 90 days (MVP: 7 days) | Metrics aggregated |
| **Finding** | Operational + Code | 90 days (MVP: 7 days) | May contain code snippets |
| **Runner Metrics** | Operational | 30 days | No PII |

---

## 4. Ownership & Access

| Entity | Owner | Read Access | Write Access |
|---|---|---|---|
| **User** | Self | Self, Admin (post-MVP) | Self (profile), System (auth) |
| **Project** | Owner | Owner, Collaborators (post-MVP) | Owner |
| **Verification Run** | Triggering User | Project members | System (runner callback) |
| **Finding** | System | Project members | System, User (status only) |

---

## 5. Sensitive Fields (Require Protection)

| Entity | Field | Protection |
|---|---|---|
| **User** | `email`, `provider_id`, `mfa_methods` | Encrypt at rest; never log |
| **Project** | `repo_url` (may contain tokens) | Never store tokens; use OAuth |
| **Verification Run** | `code_ref.content` (snippets) | Redact secrets; truncate |
| **Finding** | `snippet` | Redact secrets; truncate |

> [!CAUTION]
> **Never log** sensitive fields. Redact secrets in findings before persistence.

---

## 6. Retention & Deletion Questions (Open)

| Question | Status |
|---|---|
| How long to keep runs/findings for demo? | **TBD** — Propose 7 days for MVP |
| User account deletion → cascade to projects/runs? | **TBD** — Soft delete + anonymize |
| GDPR/CCPA compliance scope for demo? | **TBD** — Document intent only |
| Backup strategy for data store? | **TBD** — Depends on data store choice |

---

## 7. Data Store Decision (TBD)

| Option | Pros | Cons | Status |
|---|---|---|---|
| **SQLite (local file)** | Zero config, free, portable | Not scalable, single-writer | **Proposed for MVP** |
| **PostgreSQL (Supabase/Neon/PlanetScale)** | Free tier, scalable, SQL | External dependency | **Proposed for Post-MVP** |
| **MongoDB (Atlas)** | Free tier, flexible schema | No SQL, vendor lock-in | **TBD** |
| **Redis + JSON** | Fast, simple | Not durable, limited query | **TBD** |

> [!IMPORTANT]
> **No data store is selected.** This document captures entity concepts only. Final schema depends on approved technology.

---

## 8. MVP Data Simplifications (Proposed)

- **In-memory storage** for demo (reset on restart) — acceptable for 2-day demo
- **No migrations** — schema evolves with code
- **File-based JSON** as fallback if no DB selected
- **Ephemeral findings** — not persisted across restarts

---

## 9. Related Documents

- [README.md](../README.md)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Data flow
- [docs/SECURITY.md](SECURITY.md) — Data protection
- [docs/API.md](API.md) — API contracts
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Data store deployment

---

*Last updated: Phase 0 documentation. Entities are **Proposed** — no database schema committed.*
