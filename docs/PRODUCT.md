# CodeSentinel — PRODUCT.md

> **Status:** Draft — Awaiting team confirmation. Sections marked **Proposed** require team approval. See [docs/DECISIONS.md](DECISIONS.md) for decision status. The primary product-requirements reference is [../PRD.md](../PRD.md).

---

## 1. Problem Statement

Developers and teams need a **lightweight, transparent workflow** to submit code, run automated verification checks, and review actionable findings — without adopting heavy enterprise tooling or complex CI/CD pipelines.

**Current gap:** Existing solutions are either too heavyweight (full CI/CD), lack integrated review workflows, or don't isolate untrusted code execution safely for local demos.

---

## 2. Target Users (Proposed)

| User Role | Description | Priority |
|---|---|---|
| **Developer (Primary)** | Connects or submits code (repository, PR, snippet); reviews verification findings; acts on results. | MVP |
| **Team Lead / Reviewer (Secondary)** | Oversees verification runs across the team; approves or requests changes based on findings. | Post-MVP |
| **Security Engineer (Tertiary)** | Configures verification rules, reviews runner isolation, audits findings. | Post-MVP |

> [!NOTE]
> User roles are **Proposed** — not yet confirmed by the team. See [docs/DECISIONS.md](DECISIONS.md).

---

## 3. Primary User Journey (Agreed Direction)

```mermaid
flowchart TD
    A[Developer opens web app] --> B[Sign in: Google / GitHub]
    B --> C[Dashboard - first screen]
    C --> D[Connect or submit code]
    D --> E[Create verification request]
    E --> F[Online API queues request]
    F --> G[Local isolated runner executes checks]
    G --> H[Results sent to online API]
    H --> I[Developer reviews findings]
    I --> J{Action?}
    J -->|Fix code| D
    J -->|Accept| K[Mark resolved / dismiss]
    J -->|Configure| L[Adjust rules / settings]
```

---

## 4. MVP Must-Haves (Scoped for ~2-Day Demo)

| # | Capability | Notes |
|---|---|---|
| 1 | **Sign-in** (Google + GitHub) | Provisional direction — see [docs/SECURITY.md](SECURITY.md) |
| 2 | **Dashboard** (first screen) | Hybrid theme, balanced density — see [docs/DESIGN.md](DESIGN.md) |
| 3 | **Code submission** (connect repo / paste snippet) | Minimal viable input path |
| 4 | **Verification request creation** | Single-click or form |
| 5 | **Local isolated runner execution** | Option A — isolated process, connected to API |
| 6 | **Result delivery** | Findings returned to web app |
| 7 | **Findings review UI** | List, filter, detail view |
| 8 | **Action on findings** (accept / fix / dismiss) | Minimal workflow |

> [!IMPORTANT]
> This list is the **minimum** for a credible demo. Do not add items without team approval.

---

## 5. Explicit Out-of-Scope (MVP)

- ❌ Full CI/CD pipeline integration
- ❌ Organization / team management beyond single-user demo
- ❌ Custom rule authoring / DSL
- ❌ Historical trends / analytics dashboards
- ❌ Self-hosted runner management UI
- ❌ Advanced MFA enforcement (provisional only)
- ❌ Audit logging / compliance reports
- ❌ Multi-language runner support (pick one for demo)
- ❌ Webhook / external notification integrations
- ❌ Database selection / schema finalization
- ❌ Deployment to production infrastructure

---

## 6. Demo Success Criteria (Proposed)

| Criterion | Definition |
|---|---|
| **End-to-end run** | Developer signs in → submits code → runner executes → findings appear → developer acts |
| **Isolation demo** | Runner visibly executes untrusted code without host access |
| **Dashboard first** | Dashboard is the authenticated landing screen |
| **Sign-in works** | Google and/or GitHub OAuth completes |
| **< 2 minutes** | Full demo flow completes in under 2 minutes |
| **No paid services** | Runs entirely on free tiers / local |

---

## 7. Assumptions (Proposed — Require Confirmation)

| # | Assumption | Impact if Wrong |
|---|---|---|
| A1 | Single developer demo (no multi-user coordination) | Team workflow not demoed |
| A2 | One language/target for runner (e.g., JavaScript/TypeScript) | Limits demo realism |
| A3 | Local runner runs on same machine as demo | Isolation is process-level, not VM/container |
| A4 | In-memory or file-based result storage for demo | No persistent data store needed |
| A5 | Stitch designs can be implemented with chosen frontend stack | Stack may constrain design fidelity |

---

## 8. Future Ideas (Post-MVP — Clearly Separated)

| Idea | Category |
|---|---|
| Organization / team workspaces | Collaboration |
| Custom verification rules / policy-as-code | Extensibility |
| Historical findings timeline & trends | Analytics |
| Self-hosted runner fleet management | Operations |
| SAML / OIDC enterprise auth | Auth |
| Compliance reporting (SOC2, etc.) | Compliance |
| IDE plugin / CLI companion | Developer Experience |
| AI-assisted fix suggestions | Intelligence |

---

## 9. Related Documents

- [README.md](../README.md) — Project overview
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — System design
- [docs/SECURITY.md](SECURITY.md) — Threat model & runner isolation
- [docs/DESIGN.md](DESIGN.md) — Visual & interaction direction
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/ROADMAP.md](ROADMAP.md) — Implementation sequence

---

*Last updated: Phase 0 documentation. All **Proposed** items require team confirmation before implementation.*
