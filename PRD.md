# CodeSentinel — PRD (Product Requirements Document)

> **Status:** Draft — awaiting team confirmation. This is the **primary product-requirements reference**. See [docs/PRODUCT.md](docs/PRODUCT.md) for the detailed product analysis summary, and [docs/DECISIONS.md](docs/DECISIONS.md) for decision status.

---

## 1. Product Vision

CodeSentinel is a developer-facing **code verification / review workflow product**. The vision is to give developers and teams a lightweight, transparent way to submit code, run automated verification checks in an isolated local runner, review the resulting findings, and act on them — without adopting heavy enterprise CI/CD tooling or complex cloud infrastructure.

The initial target is a **~2-day MVP/demo** delivered by a **four-member team** on a **₹0 / free-tier-first** budget, while preserving the agreed core idea: connect/submit code → run checks in an isolated runner → review findings → act on them.

**Constraints from the brief:** This is a **documentation-only phase** for Phase 0; no application code, dependencies, or scaffolding may be created before the team approves the documentation and resolves open decisions. Application development must not start before team approval.

---

## 2. User Personas (Proposed)

| Persona | Description | Goals | Pain Points | Priority |
|---|---|---|---|---|
| **Developer (Primary)** | Submits code (snippet, GitHub repo/PR) and reviews findings. | Fast feedback on code quality; clear action steps for each finding; trust that code runs in isolation. | Manual review of all issues; no safe way to execute untrusted code locally; no integrated review loop. | MVP |
| **Team Lead / Reviewer (Secondary)** | Oversees verification runs, approves or requests changes based on findings. | See which code passed/failed; drive remediation; confidence that checks ran in isolation. | Tracking many runs manually; unclear status. | Post-MVP |
| **Security Engineer (Tertiary)** | Configures verification rules, reviews runner isolation, audits findings. | Ensure untrusted code cannot harm the host; secrets handled correctly. | Hard to audit isolation; unclear threat model. | Post-MVP |
| **End User (Stakeholder)** | Views the demo and decides if it delivers value. | A credible end-to-end demo within 2 days. | Nothing to evaluate until MVP complete. | MVP (demo only) |

> [!NOTE]
> Personas are **Proposed** — not yet confirmed by the team.

---

## 3. User Journeys

### 3.1 Primary Journey (End-to-End Demo)

```mermaid
flowchart LR
    A[Developer signs in<br/>Google / GitHub] --> B[Dashboard<br/>(first screen)]
    B --> C[Submits code snippet<br/>or connects GitHub repo]
    C --> D[Verification request created]
    D --> E[Online API queues run]
    E --> F[Local isolated runner<br/>executes checks]
    F --> G[Runner returns findings]
    G --> H[Web app displays findings]
    H --> I{Developer acts}
    I -->|Fix code| C
    I -->|Accept finding| H
    I -->|Dismiss finding| H
```

**Journeys defined as required elements in the brief:**
- **Developer entry** → authentication/authorization (as applicable)
- **Code/project submission or connection**
- **Verification request**
- **Runner execution**
- **Result delivery**
- **Findings review/action**

Steps not confirmed by the brief are marked *unknown/proposed*.

### 3.2 Secondary Journeys (Proposed)

| Journey | Steps | Status |
|---|---|---|
| **Sign out / account deletion** | Sign out → profile deletion request | Proposed |
| **Theme switching** | Dashboard → settings → toggle light/dark | Proposed (design direction agreed) |
| **Finding detail** | Click finding → modal with code snippet, suggestion, actions | Proposed |
| **Runner failure handling** | Runner timeout/crash → run marked `timeout`/`error` → UI shows error | Proposed (behavior specified in ARCHITECTURE.md) |

---

## 4. Functional Requirements

> All functional requirements below are **Proposed** unless marked **Accepted** or **Agreed**.

### 4.1 Auth (Provisional Direction)

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-1 | Support Google OAuth 2.0 sign-in | **Agreed (Provisional)** | Redirect URI config; session cookies. |
| FR-2 | Support GitHub OAuth sign-in | **Agreed (Provisional)** | Redirect URI config; session cookies. |
| FR-3 | Support user sign-out | **Proposed** | Ends session, clears auth cookies. |
| FR-4 | MFA: support passkeys and/or authenticator-app codes | **Agreed (Provisional, policy TBD)** | Either may satisfy MFA per organization policy; recovery encouraged. |
| FR-5 | Secure account recovery | **Proposed** | Recovery method TBD; do not invent a specific flow. |

### 4.2 Dashboard (First Screen)

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-6 | Dashboard is the first authenticated screen | **Agreed** | UI direction agreed: dashboard-first. |
| FR-7 | Display recent verification runs | **Proposed** | List with status, time, one-click to findings. |
| FR-8 | Create new verification run from dashboard | **Proposed** | CTA above fold. |
| FR-9 | Theme toggle (light/dark/system) | **Agreed (direction)** | Hybrid visual theme. |

### 4.3 Code Submission

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-10 | Submit a code snippet | **Proposed** | Text area with language selection (TBD language list). |
| FR-11 | Connect a GitHub repository (MVP optional) | **Proposed** | Requires GitHub OAuth; list repos; select repo/PR. |
| FR-12 | Validate submitted input (size, format) | **Proposed** | Size limits TBD (e.g., 1 MB max for snippet). |

### 4.4 Verification Runs

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-13 | Create a verification run from a submission | **Proposed** | Run record with status `pending`. |
| FR-14 | Run execution must use the local isolated runner (Option A) | **Accepted** | Direction agreed. |
| FR-15 | Runner execution limits: timeout (default 60s) and memory cap (default 512 MB) | **Proposed** | Limits defined in SECURITY.md. |
| FR-16 | Runner returns findings (severity, message, file, line, suggestion) | **Proposed** | Finding schema TBD (see DATA_MODEL.md). |
| FR-17 | API receives runner callback and updates run status | **Proposed** | Callback uses short-lived signed token. |
| FR-18 | Display run status to user (pending, running, completed, error, timeout, cancelled) | **Proposed** | Status vocabulary TBD. |

### 4.5 Findings Review & Action

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-19 | List findings for a run | **Proposed** | Filter by severity/status; sort TBD. |
| FR-20 | View finding detail (code snippet, explanation, suggestion) | **Proposed** | Modal layout from DESIGN.md. |
| FR-21 | Action on findings: accept, dismiss, fix | **Proposed** | Status transitions TBD. |
| FR-22 | Findings display file path, line, column where available | **Proposed** | Schema TBD. |

### 4.6 UI / Design (Agreed Direction)

| ID | Requirement | Status | Details |
|---|---|---|---|
| FR-23 | Hybrid visual theme (light/dark/system) | **Agreed** | Design direction. |
| FR-24 | Balanced information density | **Agreed** | Design direction. |
| FR-25 | Dashboard-first navigation model | **Agreed** | Design direction. |
| FR-26 | Designs explored in Stitch; implementation from Stitch specs | **Agreed (workflow)** | Design workflow direction. |

### 4.7 Constraints (Non-Functional, Agreed)

| ID | Constraint | Status | Details |
|---|---|---|---|
| NFR-1 | Initial budget ₹0 / free-tier-first | **Accepted** | No paid infrastructure for demo. |
| NFR-2 | Timeline ~2 days for MVP/demo | **Accepted** | Prioritize working demo; minimize breadth. |
| NFR-3 | Team of four members | **Accepted** | Parallel work; ownership matrix (Team.md placeholders). |
| NFR-4 | Source of truth: repo + brief + latest team decisions | **Accepted** | Conflicts recorded in DECISIONS.md. |
| NFR-5 | No stack, provider, database, or integration may be selected without team approval | **Accepted** | See Open Decisions. |
| NFR-6 | Local runner (Option A) connected to online API | **Accepted** | Documented trust boundaries. |
| NFR-7 | Submitted code and runner inputs are untrusted | **Accepted** | Security requirements (SECURITY.md). |
| NFR-8 | This phase is documentation-only; no application code, no dependency installation, no scaffolding | **Accepted** | Phase 0 restriction. |

---

## 5. Non-Functional Requirements

### 5.1 Security (Requirements, not implemented)

| ID | Requirement | Status | Details |
|---|---|---|---|
| NFR-S1 | All secrets stored in environment variables; never in code or git | **Proposed** | Enforced by .gitignore and .env.example. |
| NFR-S2 | Runner must not access host filesystem beyond working directory | **Accepted** | Process isolation assumption; limitations documented. |
| NFR-S3 | Runner must not have network egress except to API callback | **Accepted** | Egress restriction. |
| NFR-S4 | Runner callback tokens must be short-lived and one-time | **Proposed** | Signed token design in ARCHITECTURE.md. |
| NFR-S5 | Auth tokens must be short-lived; session handling per security requirements | **Proposed** | Session design TBD. |
| NFR-S6 | Input validation at API boundary for all requests | **Proposed** | Validation strategy TBD. |
| NFR-S7 | No high/critical dependency vulnerabilities for demo | **Proposed** | Audit in CI (post-MVP). |
| NFR-S8 | Security documentation must distinguish requirements from implemented controls | **Accepted** | SECURITY.md rule. |

### 5.2 Usability / UX (Direction Agreed, Specs TBD)

| ID | Requirement | Status | Details |
|---|---|---|---|
| NFR-U1 | Full flow completable in under 2 minutes (demo) | **Proposed** | Demo success criterion. |
| NFR-U2 | Dashboard accessible and understandable for new teammate | **Proposed** | README role. |
| NFR-U3 | Responsive behavior planned (mobile/tablet/desktop) | **Proposed** | Breakpoints TBD. |
| NFR-U4 | WCAG 2.1 AA target | **Proposed** | DESIGN.md accessibility section. |
| NFR-U5 | States (loading, empty, error, success) for all components | **Proposed** | DESIGN.md. |

### 5.3 Performance (Post-MVP)

| ID | Requirement | Status | Details |
|---|---|---|---|
| NFR-P1 | Dashboard loads < 2s (local dev) | **Proposed** | Target. |
| NFR-P2 | API responds < 500ms (p95) | **Proposed** | Target. |
| NFR-P3 | Runner spawn < 500ms | **Proposed** | Target. |

---

## 6. MVP Scope

### 6.1 MVP Must-Haves

| # | Capability | Requirement IDs |
|---|---|---|
| 1 | Sign in with Google / GitHub | FR-1, FR-2 |
| 2 | Dashboard (first screen) with theme toggle | FR-6, FR-8, FR-23, FR-24, FR-25 |
| 3 | Submit code snippet | FR-10 |
| 4 | Create verification run | FR-13 |
| 5 | Local isolated runner executes checks (Option A) | FR-14, FR-15 |
| 6 | Runner returns findings | FR-16 |
| 7 | Results displayed in web app | FR-18 |
| 8 | Findings list, detail, and actions (accept/dismiss) | FR-19, FR-20, FR-21, FR-22 |
| 9 | Runner failure handling (timeout/crash) | FR-17, FR-18 |
| 10 | 14 smoke tests pass | TESTING.md checklist |

### 6.2 MVP Non-Goals (Explicitly Out of Scope)

- ❌ Full CI/CD pipeline integration
- ❌ Organization / team management (beyond single-user demo)
- ❌ Custom rule authoring / policy-as-code
- ❌ Historical trends / analytics
- ❌ MFA enforcement (provisional direction only)
- ❌ Database schema finalization
- ❌ Multi-language runner support (one target for demo)
- ❌ Webhooks / external notifications
- ❌ Production deployment (free-tier demo only)

---

## 7. Acceptance Criteria

### 7.1 Functional Acceptance

| Criterion | Pass Criteria |
|---|---|
| A-1 | Sign-in with Google and/or GitHub works; session persists across reload |
| A-2 | Dashboard loads as first screen after sign-in |
| A-3 | User can submit a code snippet and see the run appear |
| A-4 | Run reaches a terminal state within timeout (60s default) |
| A-5 | Findings appear with severity, file, line, message |
| A-6 | User can view finding detail and take accept/dismiss actions |
| A-7 | Runner timeout/crash is handled gracefully (run marked `timeout`/`error`) |

### 7.2 Non-Functional Acceptance

| Criterion | Pass Criteria |
|---|---|
| NFR-A1 | All secrets absent from code, git, logs, browser, .env.example |
| NFR-A2 | Runner cannot access host filesystem beyond workdir; no network egress except callback |
| NFR-A3 | No broken relative links in all markdown; no unsupported claims |
| NFR-A4 | All TBD/Provisional decisions visibly marked; no silent finalization |
| NFR-A5 | All 14 smoke tests pass |

---

## 8. Constraints Summary

| Constraint | Detail |
|---|---|
| Budget | ₹0 / free-tier-first — no paid infra for demo |
| Timeline | ~2 days for MVP/demo |
| Team | Four members (ownership matrix in TEAM.md, names TBD) |
| Direction | Local isolated runner (Option A) + online API; Google/GitHub sign-in; hybrid UI, dashboard-first; Stitch design workflow |
| Source of truth | Repo + brief + latest team decisions; conflicts in DECISIONS.md |
| Phase 0 restriction | Documentation only — no code, no dependency install, no scaffolding |

---

## 9. Unresolved Decisions

See [docs/DECISIONS.md](docs/DECISIONS.md) for the full decision log. Key open items:

| ID | Decision Needed | Options |
|---|---|---|
| O-001 | Frontend framework | Next.js / Vue / Svelte / other |
| O-002 | Backend language | Node/TS, Python, Go |
| O-003 | MVP data store | SQLite / in-memory / PostgreSQL (free tier) |
| O-004 | Runner isolation mechanism | Process spawn, Docker, gVisor |
| O-005 | API protocol | REST (MVP) vs GraphQL/gRPC |
| O-006 | Project license | MIT, Apache-2.0, BSD-3, GPL-3.0, Proprietary |
| O-007 | Exact team member names & ownership | TBD |
| O-008 | MVP runner language target | TypeScript, Python, or both |
| O-009 | Real-time updates for findings | Polling, SSE, WebSocket |
| O-010 | Webhook support (GitHub/GitLab PR events) | MVP, Post-MVP, Never |

---

## 10. Traceability

- **Product analysis (detailed):** [docs/PRODUCT.md](docs/PRODUCT.md)
- **Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Security requirements:** [docs/SECURITY.md](docs/SECURITY.md)
- **Design direction:** [docs/DESIGN.md](docs/DESIGN.md)
- **Decision status:** [docs/DECISIONS.md](docs/DECISIONS.md)
- **Roadmap:** [docs/ROADMAP.md](docs/ROADMAP.md)
- **Testing strategy:** [docs/TESTING.md](docs/TESTING.md)

---

*Last updated: Phase 0 documentation. This PRD is the primary product-requirements reference; all sections marked Proposed require team confirmation.*