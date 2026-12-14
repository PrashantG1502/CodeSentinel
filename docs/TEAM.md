# CodeSentinel — TEAM.md

> **Status:** Draft — Ownership matrix uses **Member 1–4 placeholders** pending team confirmation. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Team Structure

| Member | Placeholder | Focus Areas (Proposed) | Notes |
|---|---|---|---|
| **Member 1** | `[Name TBD]` | Auth, Dashboard, Settings, Design integration | Design handoff from Stitch |
| **Member 2** | `[Name TBD]` | Code Submission, Verification API, Runner Integration | API ↔ Runner contract |
| **Member 3** | `[Name TBD]` | Local Runner (Option A), Isolation, Callbacks | Security ownership |
| **Member 4** | `[Name TBD]` | Findings UI, Actions, Testing, CI/CD | QA / Demo coordination |

> [!IMPORTANT]
> **Exact member names and ownership are not yet confirmed.** Update this file once the team agrees. Do not reassign without approval.

---

## 2. Ownership Matrix (Proposed)

| Area | Owner | Reviewer | Deliverables | Dependencies |
|---|---|---|---|---|
| **Authentication** | Member 1 | Member 3 | Sign-in flow, session mgmt, MFA UI | IdP config, Stitch designs |
| **Dashboard** | Member 1 | Member 2 | Dashboard layout, theme toggle, recent runs | Stitch designs, Auth |
| **Code Submission** | Member 2 | Member 1 | Repo connect, snippet paste, validation | Dashboard, API contract |
| **Verification API** | Member 2 | Member 3 | Request queue, result ingestion, runner dispatch | Runner protocol, Data store |
| **Local Runner (Option A)** | Member 3 | Member 2 | Process isolation, execution, timeout, callback | API contract, Security review |
| **Findings UI** | Member 4 | Member 1 | List, filter, detail, actions (fix/dismiss) | Stitch designs, API |
| **Testing & CI** | Member 4 | All | Unit/integration tests, smoke test, CI pipeline | All components |
| **Documentation** | Shared | All | Keep docs in sync with code | All |
| **Security Review** | Member 3 | All | Threat model, secrets, isolation audit | All security-related PRs |

---

## 3. Interfaces & Handoff Points

```mermaid
flowchart LR
    M1[Member 1\nAuth + Dashboard] -->|Auth tokens\nUser session| M2[Member 2\nCode Submit + API]
    M2 -->|Run request\nRunner protocol| M3[Member 3\nLocal Runner]
    M3 -->|Findings callback| M2
    M2 -->|Findings API| M4[Member 4\nFindings UI]
    M1 -.->|Theme, Design tokens| M4
    M4 -.->|Test results| M2
    M4 -.->|Test results| M3
```

| Interface | Producer | Consumer | Format |
|---|---|---|---|
| **Auth tokens** | Member 1 | Member 2, 4 | JWT / Session cookie |
| **Run request** | Member 2 | Member 3 | JSON over HTTP/gRPC/WS |
| **Runner callback** | Member 3 | Member 2 | Signed JSON payload |
| **Findings API** | Member 2 | Member 4 | REST / GraphQL |
| **Design tokens** | Member 1 (Stitch) | Member 4 | CSS variables / JSON |

---

## 4. Shared Integration Responsibilities

| Responsibility | Owners | Notes |
|---|---|---|
| **API Contract** | Member 2 + Member 3 + Member 4 | Defined in [docs/API.md](API.md) — review together |
| **Runner Protocol** | Member 2 + Member 3 | Auth, timeout, payload format — security critical |
| **Data Model** | Member 2 + Member 4 | Defined in [docs/DATA_MODEL.md](DATA_MODEL.md) |
| **E2E Test** | Member 4 + All | Smoke test owns integration verification |
| **Demo Script** | Member 4 + All | Coordinated run-through before demo |

---

## 5. Daily Check-in Process (Proposed)

| Aspect | Detail |
|---|---|
| **Frequency** | Daily (during 2-day MVP sprint) |
| **Format** | 15 min standup (sync) or async update in shared channel |
| **Template** | 1. What did I complete? 2. What's next? 3. Blockers? 4. Need help from? |
| **Owner** | Rotating or Member 4 (demo coordinator) |
| **Artifact** | Brief written summary in shared doc / channel |

---

## 6. Workload Distribution Principles (Agreed)

- **Parallelize** on clear boundaries (Auth ↔ Runner ↔ UI)
- **Pair** on integration points (API contract, Runner protocol)
- **Share** documentation and testing burden
- **Escalate** blockers immediately — don't wait for standup
- **Respect** agreed MVP scope — no scope creep without team approval

---

## 7. Escalation Path

| Issue | Escalate To |
|---|---|
| Technical blocker > 2 hours | Relevant owner + Member 4 |
| Scope / priority conflict | Full team (quick call) |
| Security concern | Member 3 (security owner) + Full team |
| Design deviation from Stitch | Member 1 + Stitch source |
| Stack / architecture decision | Full team (requires approval) |

---

## 8. Related Documents

- [README.md](../README.md)
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Workflow, integration order
- [docs/CONTRIBUTING.md](CONTRIBUTING.md) — Collaboration rules
- [docs/ROADMAP.md](ROADMAP.md) — Phased plan
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/API.md](API.md) — Contract proposals

---

*Last updated: Phase 0 documentation. Member names and exact ownership require team confirmation.*
