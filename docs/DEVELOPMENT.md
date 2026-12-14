# CodeSentinel — DEVELOPMENT.md

> **Status:** Draft — Workflow proposals awaiting team confirmation. Stack not yet selected. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Branching & Commit Conventions (Proposed)

### 1.1 Branch Naming
| Prefix | Purpose | Example |
|---|---|---|
| `feat/` | New feature | `feat/dashboard-run-list` |
| `fix/` | Bug fix | `fix/runner-timeout-handling` |
| `docs/` | Documentation only | `docs/update-api-contract` |
| `refactor/` | Code restructuring | `refactor/auth-service` |
| `test/` | Test additions | `test/integration-runner-callback` |
| `chore/` | Maintenance | `chore/update-dependencies` |

### 1.2 Commit Messages (Conventional Commits)
```
<type>(<scope>): <subject>

<body>

<footer>
```

**Types:** `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`, `security`

**Example:**
```
feat(runner): add process isolation for Option A

- Spawn runner as separate unprivileged process
- Restrict filesystem to working directory
- Enforce 60s timeout per run

Closes #42
```

---

## 2. Pull Request / Review Process (Proposed)

| Step | Description | Owner |
|---|---|---|
| **1. Open PR** | Link to issue, describe changes, add test plan | Author |
| **2. CI Checks** | Lint, typecheck, unit tests, build | Automated |
| **3. Code Review** | At least 1 approval from another member | Reviewer |
| **4. Security Review** | For auth, runner, secrets changes | Security owner |
| **5. Merge** | Squash merge; delete branch | Author (after approval) |

**Review criteria:**
- ✅ Matches agreed architecture (Option A runner, etc.)
- ✅ No hardcoded secrets or credentials
- ✅ Tests added for new behavior
- ✅ Documentation updated (README, relevant docs)
- ✅ No MVP scope creep

---

## 3. Local Development Expectations (Proposed)

### 3.1 Environment Setup (Placeholders — Stack TBD)
```bash
# 1. Clone
git clone <repo-url>
cd CodeSentinel

# 2. Install dependencies (TBD)
# npm install / pnpm install / pip install -e . / etc.

# 3. Copy environment template
cp .env.example .env
# Edit .env with local values (no real secrets)

# 4. Start development servers (TBD)
# npm run dev / python -m uvicorn / etc.
```

### 3.2 Required Tools (Proposed)
- **Git** — version control
- **Node.js 20+** or **Python 3.11+** or **Go 1.22+** — TBD based on stack
- **Docker** (optional) — for local runner isolation testing
- **Stitch** — for design review (web-based)

### 3.3 Editor/IDE (Proposed)
- VS Code with recommended extensions (TBD)
- Format on save enabled
- Lint on save enabled

---

## 4. Lint / Test / Build Expectations (Proposed)

| Check | Command (TBD) | When |
|---|---|---|
| **Lint** | `npm run lint` / `ruff check` | Pre-commit, CI |
| **Typecheck** | `npm run typecheck` / `mypy` | Pre-commit, CI |
| **Unit Tests** | `npm run test:unit` / `pytest` | Pre-push, CI |
| **Integration Tests** | `npm run test:integration` | CI, pre-merge |
| **Build** | `npm run build` / `go build` | CI, release |
| **Security Audit** | `npm audit` / `pip-audit` | CI weekly |

> [!NOTE]
> Commands are **placeholders** — update once stack is selected.

---

## 5. Issue Tracking (Proposed)

| Label | Purpose |
|---|---|
| `MVP` | Required for 2-day demo |
| `post-MVP` | Deferred after demo |
| `security` | Security-related |
| `design` | Stitch/UX related |
| `docs` | Documentation only |
| `good first issue` | Suitable for new contributors |
| `blocked` | Waiting on decision or dependency |

**Issue template:** Title, description, acceptance criteria, related docs, MVP/Post-MVP.

---

## 6. Integration Order (Proposed — Critical Path)

```mermaid
flowchart TB
    A[Auth: Google/GitHub Sign-in] --> B[Dashboard + Theme Toggle]
    B --> C[Code Submission UI]
    C --> D[Verification Request API]
    D --> E[Local Runner (Option A)]
    E --> F[Runner Callback → API]
    F --> G[Findings Persistence]
    G --> H[Findings List UI]
    H --> I[Finding Detail + Actions]
    I --> J[MVP Smoke Test]
```

**Parallelizable:**
- Auth + Dashboard (separate owners)
- Runner + API contract (separate owners)
- UI components from Stitch (separate owners)

---

## 7. Definition of Done (Proposed)

| Criterion | Required for MVP? |
|---|---|
| Code compiles / typechecks | ✅ Yes |
| Unit tests pass (>80% coverage on new code) | ✅ Yes |
| Integration test for happy path | ✅ Yes |
| Lint passes | ✅ Yes |
| No security findings (high/critical) | ✅ Yes |
| Documentation updated (README, relevant docs) | ✅ Yes |
| Reviewed by at least 1 other member | ✅ Yes |
| Deployed to staging / preview | ⏳ Nice-to-have |
| Design matches Stitch spec | ✅ Yes |
| Accessibility check (axe/lighthouse) | ⏳ Post-MVP |

---

## 8. two-day MVP Coordination Approach

| Day | Focus | Owner(s) |
|---|---|---|
| **Day 1 AM** | Auth + Dashboard + Theme | Member 1, 2 |
| **Day 1 PM** | Code Submission + Request API | Member 2, 3 |
| **Day 2 AM** | Local Runner (Option A) + Callback | Member 3, 4 |
| **Day 2 PM** | Findings UI + Actions + Integration Test | Member 1, 4 |
| **End of Day 2** | **Full end-to-end demo run** | **All** |

**Daily check-in:** 15 min standup (async or sync) — see [docs/TEAM.md](TEAM.md).

---

## 9. Related Documents

- [README.md](../README.md)
- [docs/TEAM.md](TEAM.md) — Ownership matrix
- [docs/CONTRIBUTING.md](CONTRIBUTING.md) — Collaboration rules
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component boundaries
- [docs/ROADMAP.md](ROADMAP.md) — Phased plan
- [docs/DECISIONS.md](DECISIONS.md) — Decision log

---

*Last updated: Phase 0 documentation. Stack and exact commands TBD — update once approved.*
