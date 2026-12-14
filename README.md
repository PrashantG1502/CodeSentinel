# CodeSentinel

> **Status: Documentation Phase (Phase 0)** — This repository currently contains project documentation only. No application code, dependencies, or infrastructure exist yet. See [docs/ROADMAP.md](docs/ROADMAP.md) for the implementation plan.

**CodeSentinel** is a developer-facing **code verification / review workflow product** planned by a four-member team for a **~2-day MVP/demo**. Developers connect or submit code, automated checks run in an isolated local runner, results return to the web app, and the developer reviews findings and acts on them. Full requirements: [PRD.md](PRD.md).

---

## 📖 Documentation Index

| Document | Purpose |
|---|---|
| [PRD.md](PRD.md) | **Primary product-requirements reference** — vision, personas, journeys, functional/non-functional requirements, MVP scope, acceptance criteria |
| [docs/PRODUCT.md](docs/PRODUCT.md) | Product analysis summary (see PRD.md for authoritative requirements) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, component responsibilities, trust boundaries, and data flow |
| [docs/SECURITY.md](docs/SECURITY.md) | Security model, threat-aware requirements, and runner isolation |
| [docs/DESIGN.md](docs/DESIGN.md) | Visual and interaction design direction (hybrid theme, dashboard-first) |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Team development workflow, branching, and integration order |
| [docs/TEAM.md](docs/TEAM.md) | Four-member responsibilities and coordination |
| [docs/API.md](docs/API.md) | API contract planning (proposals — not yet approved) |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Data concepts, classification, and lifecycle questions |
| [docs/TESTING.md](docs/TESTING.md) | Quality/verification strategy and MVP smoke-test checklist |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Deployment and demo operations plan (₹0 / free-tier-first) |
| [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) | Environment variable inventory (placeholders only) |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decision log: Accepted, Provisional, and open decisions |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phased implementation plan with critical path |
| [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | Contribution and collaboration rules |
| [AGENTS.md](AGENTS.md) | Instructions for AI coding agents (Antigravity) |

---

## 🎯 Problem & Intended Users

**Problem:** Developers and teams lack a lightweight, transparent workflow to submit code, run automated verification checks, and review actionable findings without heavy enterprise tooling.

**Intended users (Proposed):**
- **Developer (primary):** Submits or connects code and reviews verification findings.
- **Team lead / reviewer (secondary):** Oversees verification runs and acts on results. *(Role model TBD — see [docs/PRODUCT.md](docs/PRODUCT.md))*.

> [!IMPORTANT]
> Detailed product behavior beyond the core workflow is **Proposed for team confirmation**, not settled. See [docs/PRODUCT.md](docs/PRODUCT.md) for the full list of assumptions.

---

## 🔄 Core Workflow (Proposed)

```mermaid
flowchart LR
    A[Developer connects or submits code] --> B[Sign in Google / GitHub]
    B --> C[Verification request created]
    C --> D[local isolated runner executes checks]
    D --> E[Results returned to online API]
    E --> F[Developer reviews findings]
    F --> G[Developer acts on findings]
```

*This is the agreed direction. Detailed per-step behavior is TBD — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).*

---

## 🏗 High-Level Architecture (Direction)

- **Web application** (browser UI) — dashboard-first, hybrid visual theme
- **Online API** — handles requests, auth, and result delivery
- **local isolated runner** — executes untrusted code checks, isolated from the host (Option A direction)
- **Data store** — *TBD, not selected*

Full detail with Mermaid diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## ⚙️ Prerequisites & Setup

> [!WARNING]
> **No implementation exists yet.** Prerequisites, stack, and run commands are **not yet decided**. Do not run anything from this section.

- **Prerequisites:** TBD after stack decision — see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- **Setup:** Placeholder — no `install` / `run` commands yet. Will be documented once implementation begins.
- **Environment variables:** See [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md) (placeholder template at [.env.example](.env.example)).

---

## 👥 Team & Contribution

- **Four members** — see ownership matrix in [docs/TEAM.md](docs/TEAM.md) *(Member 1–4 placeholders pending confirmation)*.
- Contribution rules: [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).
- Development workflow: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

---

## 📌 Current Project Status

| Item | Status |
|---|---|
| Documentation foundation | ✅ Created (Phase 0) |
| Stack selection | ⏳ TBD — awaiting team approval |
| Application code | ❌ Not started (gated on team approval) |
| Dependencies / scaffolding | ❌ Not installed (per Phase 0 restrictions) |
| Runner implementation | ❌ Not started (direction agreed: Option A) |
| UI/UX design (Stitch) | ⏳ Not started (workflow agreed) |

---

## 🧭 Next Steps

1. **Team review** of all docs in this repo (Phase 0 gate) — see checklist in [docs/DECISIONS.md](docs/DECISIONS.md).
2. Resolve **open decisions** listed in [docs/DECISIONS.md](docs/DECISIONS.md).
3. Lock documentation baseline, then begin **implementation phase** in the order defined by [docs/ROADMAP.md](docs/ROADMAP.md).

---

## 📄 License

**Not yet selected** — the team must choose a license. See note in [docs/DECISIONS.md](docs/DECISIONS.md) (Open Decisions).

---

*Phase 0: Documentation before implementation. This README is the entry point — start here, then follow the links above.*

## 📄 License

**MIT License** — See the [LICENSE](LICENSE) file at the repository root for the full license text.

*Copyright (c) 2026 [Copyright Holder].*",
