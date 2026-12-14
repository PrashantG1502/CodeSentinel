# CodeSentinel — ROADMAP.md

> **Status:** Draft — Phased plan for 2-day MVP and post-MVP. **No scope expansion** for MVP. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Phase Overview

```mermaid
gantt
    title CodeSentinel Roadmap
    dateFormat  YYYY-MM-DD
    axisFormat  %m/%d

    section Phase 0: Documentation (Current)
    Documentation Foundation    :done, doc, 2026-12-13, 1d
    Team Review & Approval      :active, review, 2026-12-14, 1d

    section Phase 1: MVP Build (2 Days)
    Day 1: Auth + Dashboard + Submit   :mvp1, 2026-12-15, 1d
    Day 2: Runner + Findings + Demo    :mvp2, after mvp1, 1d

    section Phase 2: Post-MVP
    Hardening & Polish             :post1, 2026-12-17, 3d
    Multi-user / Org Features      :post2, 2026-12-20, 5d
    Extensibility & Integrations   :post3, 2026-12-25, 10d
```

---

## 2. Phase 0: Documentation (Complete)

| Task | Status | Owner |
|---|---|---|
| Repository inspection | ✅ Done | Antigravity |
| README.md | ✅ Done | Antigravity |
| AGENTS.md | ✅ Done | Antigravity |
| .gitignore | ✅ Done | Antigravity |
| docs/PRODUCT.md | ✅ Done | Antigravity |
| docs/ARCHITECTURE.md | ✅ Done | Antigravity |
| docs/SECURITY.md | ✅ Done | Antigravity |
| docs/DESIGN.md | ✅ Done | Antigravity |
| docs/DEVELOPMENT.md | ✅ Done | Antigravity |
| docs/TEAM.md | ✅ Done | Antigravity |
| docs/API.md | ✅ Done | Antigravity |
| docs/DATA_MODEL.md | ✅ Done | Antigravity |
| docs/TESTING.md | ✅ Done | Antigravity |
| docs/DEPLOYMENT.md | ✅ Done | Antigravity |
| docs/ENVIRONMENT.md | ✅ Done | Antigravity |
| docs/DECISIONS.md | ✅ Done | Antigravity |
| docs/ROADMAP.md | ✅ Done | Antigravity |
| docs/CONTRIBUTING.md | ✅ Done | Antigravity |
| .env.example | ✅ Done | Antigravity |
| **Team review & approval** | ⏳ **Next** | **Team** |

---

## 3. Phase 1: MVP Build (2 Days)

### 3.1 Day 1 — Auth, Dashboard, Code Submission

| Time | Task | Owner | Dependencies |
|---|---|---|---|
| AM | **Stack decisions finalized** (O-001, O-002, O-003, O-004, O-005) | All | DECISIONS.md |
| AM | **Auth: Google OAuth** | Member 1 | Stack, Stitch designs |
| AM | **Auth: GitHub OAuth** | Member 1 | Stack, Stitch designs |
| AM | **Dashboard: Layout + Theme toggle** | Member 1 | Stitch designs, Auth |
| PM | **Dashboard: Recent runs list** | Member 1 | API contract |
| PM | **Code Submission: Snippet paste + validation** | Member 2 | Dashboard, API contract |
| PM | **Code Submission: GitHub repo connect (optional)** | Member 2 | GitHub OAuth, API |
| PM | **Verification API: Create run + List runs** | Member 2 | Data store, Auth |
| EOD | **Integration: Sign-in → Dashboard → Submit → Run created** | Member 1 + 2 | All above |

**Day 1 Gate:** End-to-end: User signs in → sees dashboard → submits snippet → run record created in DB.

---

### 3.2 Day 2 — Runner, Findings, Integration

| Time | Task | Owner | Dependencies |
|---|---|---|---|
| AM | **Runner: Process spawn + isolation (Option A)** | Member 3 | API dispatch contract |
| AM | **Runner: Execute checks (1 language MVP)** | Member 3 | Language target (O-008) |
| AM | **Runner: Timeout + crash handling** | Member 3 | Runner base |
| AM | **Runner: Callback to API with findings** | Member 3 | API callback endpoint |
| PM | **API: Receive callback + Persist findings** | Member 2 | Runner callback, Data store |
| PM | **Findings UI: List + Filter + Detail modal** | Member 4 | Stitch designs, API |
| PM | **Finding Actions: Accept / Dismiss** | Member 4 | Findings UI, API |
| PM | **Integration: Full flow + Smoke tests** | All | All above |
| EOD | **Demo rehearsal + Recording** | All | Full flow working |

**Day 2 Gate:** All 14 smoke tests pass (TESTING.md). Credible demo recorded.

---

### 3.3 MVP Critical Path

```mermaid
flowchart LR
    A[Stack Decisions] --> B[Auth]
    A --> C[Data Store Setup]
    B --> D[Dashboard]
    C --> E[API: Runs]
    D --> F[Code Submit]
    F --> E
    E --> G[Runner Dispatch]
    G --> H[Runner Execution]
    H --> I[Runner Callback]
    I --> J[API: Findings]
    J --> K[Findings UI]
    K --> L[Actions]
    L --> M[Demo]
```

**Critical path items (no slack):** Stack decisions → Auth → API Runs → Runner → Findings UI → Demo.

---

## 4. Phase 2: Post-MVP (Prioritized)

### 4.1 Hardening & Polish (Week 1)
| Priority | Task | Owner |
|---|---|---|
| P1 | Fix demo bugs, edge cases | All |
| P1 | Accessibility audit (WCAG 2.1 AA) | Member 1 + 4 |
| P1 | Security hardening (runner isolation, secrets) | Member 3 |
| P2 | CI/CD pipeline (GitHub Actions) | Member 4 |
| P2 | Error boundaries, logging, monitoring | Member 2 |
| P2 | Visual regression testing (Stitch ↔ impl) | Member 1 |
| P3 | Documentation polish (API docs, runbooks) | All |

### 4.2 Multi-User / Org Features (Week 2-3)
| Priority | Task | Notes |
|---|---|---|
| P1 | Organizations, teams, invitations | Requires data model changes |
| P1 | Shared projects, role-based access | Admin / Member / Viewer |
| P2 | Organization MFA policy enforcement | Provisional → implemented |
| P2 | Audit logging for compliance | Post-MVP |

### 4.3 Extensibility & Integrations (Month 2+)
| Priority | Task | Notes |
|---|---|---|
| P1 | Custom verification rules / policy-as-code | DSL or config |
| P2 | GitHub App / GitLab integration (webhooks) | PR checks |
| P2 | IDE plugin (VS Code) | Findings in editor |
| P3 | AI-assisted fix suggestions | LLM integration |
| P3 | Historical trends, analytics dashboard | Time-series data |

---

## 5. Dependencies & Blockers

| Dependency | Required For | Status | Resolution |
|---|---|---|---|
| **Stack decisions (O-001–O-005)** | All implementation | 🔴 Blocked | Team decision ASAP |
| **Member names (O-007)** | TEAM.md, ownership | 🟡 Pending | Confirm staffing |
| **License (O-006)** | Public repo, demo | 🟡 Pending | Team/IP decision |
| **Stitch designs** | Dashboard, Findings UI | 🟡 Not started | Member 1 to start |
| **Runner language target (O-008)** | Runner implementation | 🟡 Pending | Team decision |
| **OAuth app setup** | Auth implementation | 🟢 Ready | Member 1 to configure |

---

## 6. Milestones

| Milestone | Target | Criteria |
|---|---|---|
| **M0: Docs Approved** | 2026-12-14 | Team signs off on all Phase 0 docs |
| **M1: Stack Decided** | 2026-12-14 (EOD) | O-001–O-005 resolved |
| **M2: Day 1 Complete** | 2026-12-15 (EOD) | Auth + Dashboard + Submit working |
| **M3: Day 2 Complete** | 2026-12-16 (EOD) | Full flow + 14 smoke tests pass |
| **M4: Demo Ready** | 2026-12-16 (EOD) | Recorded demo, no critical bugs |
| **M5: Post-MVP Sprint 1 Done** | 2026-12-19 | Hardening & polish complete |

---

## 7. Scope Guardrails (MVP)

| ✅ In Scope | ❌ Out of Scope |
|---|---|
| Google + GitHub OAuth | SAML, OIDC, Email/password |
| Dashboard (theme, recent runs) | Analytics, trends, history |
| Snippet submit + GitHub repo connect | GitLab, Bitbucket, CLI |
| Single language runner (TypeScript or Python) | Multi-language, custom rules |
| Process isolation (Option A) | Containers, VMs, gVisor |
| Findings list + detail + accept/dismiss | Auto-fix, PR comments |
| SQLite / in-memory data store | Production PostgreSQL |
| Local demo deployment | Staging, production, k8s |
| 14 smoke tests | Full test suite, contract tests |

> **Rule:** Any request to add to MVP scope requires **full team approval** and updates to DECISIONS.md.

---

## 8. Related Documents

- [README.md](../README.md)
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Integration order, Definition of Done
- [docs/TEAM.md](TEAM.md) — Ownership, daily check-in
- [docs/TESTING.md](TESTING.md) — Smoke tests, acceptance criteria
- [docs/DECISIONS.md](DECISIONS.md) — Decision log, open decisions
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment milestones

---

*Last updated: Phase 0 documentation. Roadmap is **realistic for 2-day demo** — no scope expansion without team approval.*
