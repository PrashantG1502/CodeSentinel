# CodeSentinel — DECISIONS.md

> **Status:** Living decision log. **Accepted** = agreed by team; **Provisional** = direction agreed but details TBD; **Proposed** = suggested, not yet agreed; **TBD** = open; **Rejected** = considered but not chosen.

---

## 1. Accepted Decisions (Team Agreed)

| ID | Decision | Date | Context / Rationale | Impact |
|---|---|---|---|---|
| D-001 | **Project name: CodeSentinel** | 2026-12-13 | Team consensus | All docs, branding |
| D-002 | **Four-member team** | 2026-12-13 | Staffing plan | Ownership matrix, workload |
| D-003 | **~2-day MVP/demo timeline** | 2026-12-13 | Time-constrained delivery | Scope prioritization, roadmap |
| D-004 | **₹0 / free-tier-first budget** | 2026-12-13 | No paid infrastructure for demo | Provider selection, deployment |
| D-005 | **Verification runner: Option A — local isolated runner connected to online API** | 2026-12-13 | Trust boundary control, demo feasibility | Architecture, security, deployment |
| D-006 | **Authentication direction: Google + GitHub sign-in** | 2026-12-13 | Developer familiarity, free tiers | Auth implementation, UI |
| D-007 | **MFA direction: Passkeys + TOTP (Provisional)** | 2026-12-13 | Modern auth, recovery options | Auth implementation, settings UI |
| D-008 | **UI direction: Hybrid theme, balanced density, dashboard-first** | 2026-12-13 | Developer UX, flexibility | Design system, Stitch workflow |
| D-009 | **Design tool: Stitch** | 2026-12-13 | Team agreement | Design handoff, implementation |
| D-010 | **Implementation agent: Antigravity** | 2026-12-13 | Project setup | AGENTS.md, workflow |
| D-011 | **Phase 0: Documentation before implementation** | 2026-12-13 | Risk reduction, alignment | This repo, all docs |
| D-012 | **Project license: MIT** | 2026-12-14 | LICENSE file created with standard MIT text; copyright line contains a `[Copyright Holder]` placeholder pending the team confirming the legal holder name. | LICENSE |
| D-013 | **Backend language/runtime: Python (in-process backend modules)** | 2026-12-14 | Team confirmed Python backend (FastAPI / standard library) with Member 4's service exposed as an in-process module callable by Member 1's API. | `backend/failure_analysis/`, `docs/API.md` |
| D-014 | **Member 4 scope: Gemini-powered failure analysis and patch proposals** | 2026-12-14 | Narrowly scoped backend service configured via `GEMINI_API_KEY` and `GEMINI_MODEL`. Treats all code/logs/output as untrusted data; model is never source of truth for test pass/fail; proposed diffs are never auto-applied. | `backend/failure_analysis/`, `docs/ENVIRONMENT.md`, `.env.example` |
| D-015 | **Canonical AI runtime: `ai/codesentinel_ai/` (`backend/failure_analysis/` standalone)** | 2026-12-18 | `ai/codesentinel_ai/` (`ResultsAnalyzer`, `AiSettings`) is the single canonical runtime pipeline wired into `backend/app/services/ai_service.py` and `/api/v1/runs/{run_id}/ai-analysis`. `backend/failure_analysis/` is intentionally standalone (not wired into FastAPI routes) and retained only for its unit/adapter tests. | `ai/codesentinel_ai/`, `backend/app/services/ai_service.py`, `backend/failure_analysis/` |
| D-016 | **Single-process backend worker topology** | 2026-12-18 | Under ₹0 / zero-extra-infra constraints, `InMemoryRateLimiter` and single-use `_CONSUMED_OAUTH_STATES` use thread-safe in-memory state. `validate_startup_configuration` fails fast if `WEB_CONCURRENCY > 1` or `UVICORN_WORKERS > 1`. Multi-worker scaling requires adding a shared Redis/DB store first. | `backend/app/core/config.py`, `backend/app/core/rate_limit.py`, `backend/app/core/security.py`, `docs/DEPLOYMENT.md` |
| D-017 | **Production Content Security Policy (CSP)** | 2026-12-18 | FastAPI attaches `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'` on `/api/` and `/health`. Vite production builds inject a restrictive `<meta http-equiv="Content-Security-Policy">` (no `unsafe-eval`, no wildcards) while keeping dev HMR intact; static hosts/proxies should also send HTTP `frame-ancestors 'none'`. | `backend/app/main.py`, `frontend/vite.config.ts`, `frontend/src/utils/csp.ts`, `docs/DEPLOYMENT.md` |
| D-018 | **Production authentication is mandatory** | 2026-12-19 | Local demo may use `AUTH_REQUIRED=false`; production startup must reject disabled authentication. When unset, `effective_auth_required` already defaults to true in production. | `backend/app/core/config.py`, `README.md` |

---

## 2. Provisional Decisions (Direction Agreed, Details TBD)

| ID | Decision | Date | Open Details | Owner |
|---|---|---|---|---|
| P-001 | **MFA organization policy: Either passkey OR TOTP satisfies MFA; encourage backup** | 2026-12-13 | Exact enforcement logic, recovery flow | Member 1 / 3 |
| P-002 | **MVP data store: SQLite (local file) or in-memory** | 2026-12-13 | Final choice, schema migrations | Member 2 |
| P-003 | **Runner isolation: Process-level (unprivileged user, restricted FS, no network egress)** | 2026-12-13 | Exact mechanism (chroot, namespaces, Docker) | Member 3 |
| P-004 | **API protocol: REST (OpenAPI) for MVP** | 2026-12-13 | GraphQL/gRPC evaluation post-MVP | Member 2 |
| P-005 | **Runner communication: HTTP with signed JWT callbacks** | 2026-12-13 | WebSocket/gRPC for streaming results | Member 2 / 3 |
| P-006 | **Frontend framework: TBD (must support Stitch designs)** | 2026-12-13 | React/Next.js vs Vue vs Svelte | Member 1 |
| P-007 | **Backend language: Python (Accepted via D-013 for failure-analysis module)** | 2026-12-14 | Framework details (e.g., FastAPI) for Member 1/2 API endpoints | Member 1 / 2 / 4 |
| P-008 | **Hosting: Vercel/Netlify/Cloudflare Pages (web) + Fly.io/Render/local (API)** | 2026-12-13 | Final provider selection | Member 2 / 4 |

---

## 3. Proposed Decisions (Suggested, Not Yet Agreed)

| ID | Proposal | Rationale | Status |
|---|---|---|---|
| PR-001 | **MVP scope: 14 smoke-test scenarios (see TESTING.md)** | Concrete demo readiness criteria | ⏳ Awaiting team |
| PR-002 | **Team ownership matrix (TEAM.md) with Member 1–4 placeholders** | Parallel work, clear handoffs | ⏳ Awaiting names |
| PR-003 | **two-day coordination plan (DEVELOPMENT.md)** | Day 1: Auth+Dashboard+Submit; Day 2: Runner+Findings+Integration | ⏳ Awaiting team |
| PR-004 | **Security checklist (SECURITY.md) as MVP gate** | No demo without security basics | ⏳ Awaiting team |
| PR-005 | **Decision log format (this file) as source of truth** | Traceability, conflict resolution | ✅ Implicit |

---

## 4. Rejected Options (Considered But Not Chosen)

| ID | Option | Reason | Date |
|---|---|---|---|
| R-001 | **Verification runner: Option B — Cloud-hosted runner** | Cost, latency, less control over isolation | 2026-12-13 |
| R-002 | **Verification runner: Option C — Browser-based (WASM)** | Limited language support, sandbox escape risk | 2026-12-13 |
| R-003 | **Authentication: Email/password + magic links** | More complexity, less secure than OAuth | 2026-12-13 |
| R-004 | **Authentication: SAML/OIDC enterprise** | Out of scope for 2-day demo | 2026-12-13 |
| R-005 | **UI: Dark-only or Light-only theme** | Hybrid preferred for developer flexibility | 2026-12-13 |
| R-006 | **Design tool: Figma (instead of Stitch)** | Team agreed on Stitch | 2026-12-13 |
| R-007 | **Database: MongoDB / Redis-only** | Relational better for runs/findings; SQL preferred | 2026-12-13 |

---

## 5. Open Decisions (Require Team Resolution)

| ID | Decision Needed | Options | Blocker | Target Date |
|---|---|---|---|---|
| O-001 | **Frontend framework** | Next.js (React), Nuxt (Vue), SvelteKit, Astro | Stitch export format, team familiarity | Before Day 1 |
| O-002 | **Backend language/runtime** | Python (confirmed via D-013 for Member 1/4 integration) | Resolved for Python; framework setup pending Member 1/2 | Resolved 2026-12-14 |
| O-003 | **Data store for MVP** | SQLite (file), In-memory, Supabase (PostgreSQL) | Persistence needs, demo reset | Before Day 1 |
| O-004 | **Runner isolation mechanism** | Node `child_process` + restrictions, Python `subprocess`, Docker, gVisor | Security vs. simplicity | Before Day 1 |
| O-005 | **API hosting for demo** | Local only, Fly.io free, Render free, Vercel Functions | Network access for runner callback | Before Day 1 |
| O-006 | **Project license** | MIT chosen — placeholder `[Copyright Holder]` in LICENSE must be replaced with confirmed legal entity name before publication. | Team/IP policy | Before public demo |
| O-007 | **Exact team member names & ownership** | Member 1–4 → real names | Staffing confirmation | ASAP |
| O-008 | **MVP language target for runner** | TypeScript only, Python only, Both | Runner implementation effort | Before Day 1 |
| O-009 | **Real-time updates for findings** | Polling, SSE, WebSocket | Complexity vs. UX | Post-MVP |
| O-010 | **Webhook support (GitHub PR events)** | MVP, Post-MVP, Never | Scope creep risk | Post-MVP |

---

## 6. Conflict Log (Repository vs. Brief)

| Conflict | Source | Resolution | Status |
|---|---|---|---|
| Member 4 ownership & AI scope (`docs/TEAM.md` listed Findings UI/Testing; `docs/PRODUCT.md` listed AI-assisted fix suggestions as Post-MVP) | User brief (2026-12-14) vs. Phase 0 docs | Resolved via D-014: Member 4 is narrowly scoped to Gemini-powered failure analysis and optional unverified patch proposals callable by Member 1's API. | **Accepted (D-014)** |

> **Process:** If a conflict is found between repo evidence and this brief, record it here and in the final Antigravity report. Ask the team to resolve.

---

## 7. Decision-Making Process

1. **Propose** — Any member adds a row to Proposed (PR-XXX) with rationale.
2. **Discuss** — Async in shared channel or 15-min sync call.
3. **Decide** — Move to Accepted (D-XXX) or Provisional (P-XXX) with date and owner.
4. **Document** — Update relevant docs (ARCHITECTURE.md, SECURITY.md, etc.) to reflect decision.
5. **Communicate** — Notify all members; update this log.

**Escalation:** If no consensus in 2 hours → full team call → majority vote → document dissent.

---

## 8. Review Checklist (Phase 0 Gate)

- [ ] All **Accepted** decisions reflected in docs
- [ ] All **Provisional** decisions marked correctly (not presented as implemented)
- [ ] All **Open** decisions have owners and target dates
- [ ] No **Rejected** options presented as viable
- [ ] Member names filled in TEAM.md (O-007)
- [ ] License decision made (O-006) — **MIT selected (D-012)**; replace `[Copyright Holder]` placeholder in `LICENSE` before publication.
- [ ] Stack decisions made (O-001, O-002, O-003, O-004, O-005)
- [ ] Security checklist (SECURITY.md) acknowledged by all

---

## 9. Related Documents

- [README.md](../README.md)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Stack decisions
- [docs/SECURITY.md](SECURITY.md) — Security decisions
- [docs/DESIGN.md](DESIGN.md) — Design decisions
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Workflow decisions
- [docs/TEAM.md](TEAM.md) — Ownership decisions
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment decisions
- [docs/ROADMAP.md](ROADMAP.md) — Sequencing decisions

---

*Last updated: Phase 0 documentation. This log is the **source of truth** for all architectural and product decisions.*
