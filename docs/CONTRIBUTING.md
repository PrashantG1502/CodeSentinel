# CodeSentinel — CONTRIBUTING.md

> **Status:** Draft — Collaboration rules for the four-member team. See [docs/DECISIONS.md](DECISIONS.md) and [docs/DEVELOPMENT.md](DEVELOPMENT.md).

---

## 1. How to Contribute

### 1.1 For Team Members
1. **Pick an issue** from the board (GitHub Issues / Linear / Notion — TBD)
2. **Create a branch** using the naming convention (see [DEVELOPMENT.md](DEVELOPMENT.md))
3. **Implement** with tests and documentation updates
4. **Open a PR** linking the issue
5. **Request review** from the designated reviewer
6. **Merge** after approval and CI passes

### 1.2 For External Contributors (Post-MVP)
- Fork the repository
- Follow the same branch/PR process
- Sign the CLA (if required — TBD)

---

## 2. Branch & Commit Conventions

### 2.1 Branch Naming
```
<type>/<short-description>
```
| Type | Use For |
|---|---|
| `feat/` | New user-facing feature |
| `fix/` | Bug fix |
| `docs/` | Documentation only |
| `refactor/` | Code restructuring without behavior change |
| `test/` | Test additions or fixes |
| `chore/` | Maintenance, dependencies, config |
| `security/` | Security-related changes |

**Examples:** `feat/dashboard-theme-toggle`, `fix/runner-timeout-handling`, `docs/api-contract-update`

### 2.2 Commit Messages (Conventional Commits)
```
<type>(<scope>): <imperative subject>

<body>

<footer>
```
**Example:**
```
feat(runner): add process isolation for Option A

- Spawn runner as separate unprivileged process
- Restrict filesystem to working directory
- Enforce 60s timeout per run

Closes #42
```

---

## 3. Pull Request Process

### 3.1 PR Requirements
| Requirement | Description |
|---|---|
| **Linked issue** | Every PR references an issue |
| **Clear title** | Conventional commit format |
| **Description** | What, why, how to test |
| **Tests** | Unit + integration for new behavior |
| **Docs updated** | README, relevant docs, API.md if endpoints change |
| **No secrets** | Verified by secret scanner |
| **CI passes** | Lint, typecheck, tests, build |

### 3.2 Review Checklist
- [ ] Matches agreed architecture (Option A runner, etc.)
- [ ] No hardcoded secrets or credentials
- [ ] Tests added for new behavior
- [ ] Documentation updated
- [ ] No MVP scope creep
- [ ] Security review for auth/runner/secrets changes
- [ ] Design matches Stitch spec (if UI)

### 3.3 Approval Rules
| Change Type | Approvals Required |
|---|---|
| **Documentation only** | 1 (any member) |
| **Feature / Fix** | 1 (code owner + 1 other) |
| **Security / Auth / Runner** | 2 (including security owner) |
| **Architecture / Stack** | All members (consensus) |
| **MVP scope change** | All members (explicit approval) |

### 3.4 Merge Strategy
- **Squash and merge** — clean history
- **Delete branch** after merge
- **Update issue** with merge commit

---

## 4. Code Style & Quality

### 4.1 Linting & Formatting (Proposed — Stack TBD)
```bash
# Run before commit
npm run lint          # ESLint / Ruff / golangci-lint
npm run format        # Prettier / Black / gofmt
npm run typecheck     # TypeScript / mypy / go vet
```

### 4.2 General Principles
- **Explicit over implicit** — clear variable names, typed signatures
- **Small functions** — single responsibility, < 50 lines
- **Error handling** — no silent failures; use Result types or exceptions
- **Security first** — validate all inputs, never trust user data
- **Testability** — pure functions, dependency injection, no global state

---

## 5. Issue Reporting

### 5.1 Bug Reports
**Template:**
```
**Describe the bug**
Clear description of the issue.

**Steps to reproduce**
1. Go to '...'
2. Click on '...'
3. See error

**Expected behavior**
What should happen.

**Environment**
- OS: [e.g., macOS 14, Windows 11, Ubuntu 22.04]
- Browser: [e.g., Chrome 120, Firefox 121]
- Node/Python/Go version:

**Logs / Screenshots**
Paste relevant logs or screenshots.

**Severity**
Critical / High / Medium / Low
```

### 5.2 Feature Requests
**Template:**
```
**Problem**
What problem does this solve?

**Proposed solution**
Describe the feature.

**Alternatives considered**
Other approaches.

**MVP impact**
Does this affect the 2-day demo? [Yes/No]

**Dependencies**
Other issues, decisions, or team members needed.
```

---

## 6. Collaboration Rules

| Rule | Description |
|---|---|
| **No silent conflicts** | If you see a conflict with DECISIONS.md or another PR, comment immediately |
| **Ask before deciding** | Use the Ask-Before-Deciding rules from AGENTS.md |
| **Pair on integrations** | API contract, runner protocol, data model — work together |
| **Escalate blockers** | > 2 hours → escalate per TEAM.md |
| **Keep docs in sync** | Update docs in the same PR as code |
| **Respect MVP scope** | No scope creep without team approval |
| **Share knowledge** | Document tricky decisions, trade-offs, and learnings |

---

## 7. Development Workflow Summary

```mermaid
flowchart LR
    A[Pick Issue] --> B[Create Branch]
    B --> C[Implement + Test]
    C --> D[Update Docs]
    D --> E[Open PR]
    E --> F[CI Checks]
    F --> G[Code Review]
    G --> H{Approved?}
    H -->|No| C
    H -->|Yes| I[Squash Merge]
    I --> J[Delete Branch]
    J --> K[Close Issue]
```

---

## 8. Getting Help

| Need | Contact |
|---|---|
| **Architecture / Stack** | Member 2 / 3 |
| **Design / Stitch** | Member 1 |
| **Security / Runner** | Member 3 |
| **Testing / CI** | Member 4 |
| **Process / Blockers** | Daily standup / Shared channel |

---

## 9. Related Documents

- [README.md](../README.md)
- [AGENTS.md](../AGENTS.md) — Agent instructions, Ask-Before-Deciding
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Workflow, integration order
- [docs/TEAM.md](TEAM.md) — Ownership, escalation
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Architecture boundaries
- [docs/SECURITY.md](SECURITY.md) — Security rules

---

*Last updated: Phase 0 documentation. Update as team processes evolve.*
