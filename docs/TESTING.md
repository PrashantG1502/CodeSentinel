# CodeSentinel — TESTING.md

> **Status:** Draft — Strategy proposals. Exact tools TBD with stack. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. Quality & Verification Strategy

| Layer | Goal | Scope | Tools (Proposed) |
|---|---|---|---|
| **Unit** | Fast, isolated logic tests | Pure functions, utilities, mappers | Vitest / Jest / pytest |
| **Integration** | Component interactions | API ↔ DB, API ↔ Runner, Auth flow | Testcontainers / MSW / httpx |
| **End-to-End** | Critical user journeys | Sign-in → Dashboard → Run → Findings | Playwright / Cypress |
| **Security** | Vulnerability detection | Dependencies, secrets, runner isolation | npm audit / pip-audit / Trivy |
| **Runner** | Isolation verification | Process limits, FS restriction, network | Custom test harness |
| **Accessibility** | WCAG 2.1 AA | Color contrast, focus, semantics | axe-core / Lighthouse |
| **Visual Regression** | Design fidelity | Stitch → Implementation match | Chromatic / Playwright snapshots |

---

## 2. MVP Smoke-Test Checklist (Must Pass Before Demo)

| # | Scenario | Expected Result |
|---|---|---|
| 1 | **Sign in with Google** | Redirects to Google, returns to dashboard signed in |
| 2 | **Sign in with GitHub** | Redirects to GitHub, returns to dashboard signed in |
| 3 | **Theme toggle** | Switches light/dark, persists on reload |
| 4 | **Submit code snippet** | Accepts input, creates run, shows pending |
| 5 | **Connect GitHub repo (optional)** | OAuth install, lists repos, selects one |
| 6 | **Runner executes** | Runner process spawns, runs checks, returns findings |
| 7 | **Findings appear** | List shows severity, file, line, message |
| 8 | **Finding detail** | Click → modal with code snippet, suggestion |
| 9 | **Action: Accept fix** | Finding status → accepted, UI updates |
| 10 | **Action: Dismiss** | Finding status → dismissed, UI updates |
| 11 | **Runner timeout** | Run marked timeout after limit, UI shows error |
| 12 | **Runner crash** | Run marked error, UI shows error |
| 13 | **Sign out** | Session ends, redirects to landing |
| 14 | **Session persist** | Refresh page → still signed in |

> [!IMPORTANT]
> All 14 smoke tests **must pass** for a credible demo. Automate where possible.

---

## 3. Test Data Guidance

### 3.1 Test Code Snippets (For Runner)
| Language | Snippet | Expected Findings |
|---|---|---|
| TypeScript | `const x = 1; console.log(y);` | Unused `x`, undefined `y` |
| Python | `import os; eval(input())` | Unused import, dangerous `eval` |
| JavaScript | `function foo() { var x = 1; }` | `var` instead of `const/let` |

### 3.2 Test Repositories (Optional)
- **Minimal:** Single file with known issues
- **Standard:** Small open-source repo (e.g., `eslint/eslint` subset)
- **Malformed:** Syntax errors, missing deps — test runner resilience

### 3.3 Test Users
| User | Purpose |
|---|---|
| `demo-user-1` | Primary demo flow |
| `demo-user-2` | Multi-user test (post-MVP) |

---

## 4. Acceptance Criteria (Proposed)

### 4.1 Functional
- ✅ All MVP smoke tests pass
- ✅ No console errors in browser during demo flow
- ✅ Runner completes within timeout for standard snippets
- ✅ Findings match expected rules for test snippets

### 4.2 Non-Functional
- ✅ Dashboard loads < 2s (local dev)
- ✅ Runner spawns < 500ms
- ✅ API responds < 500ms (p95)
- ✅ No high/critical vulnerabilities in dependencies

### 4.3 Security
- ✅ Runner process runs as unprivileged user
- ✅ Runner cannot read `../../etc/passwd` (or Windows equivalent)
- ✅ Runner cannot make outbound HTTP to non-callback URLs
- ✅ Secrets not in logs, browser, or git history

### 4.4 Accessibility
- ✅ All interactive elements keyboard reachable
- ✅ Focus visible on all elements
- ✅ Color contrast ≥ 4.5:1
- ✅ No axe-core violations (critical/serious)

---

## 5. Failure-Path Testing (Required)

| Failure Scenario | Test Approach |
|---|---|
| **Runner OOM** | Submit code allocating > memory limit |
| **Runner timeout** | Submit infinite loop / heavy computation |
| **Runner crash** | Submit code causing segfault / panic |
| **API unavailable** | Stop API, trigger run → graceful error |
| **Auth expired** | Wait for token expiry, attempt action |
| **Malformed callback** | Send invalid JSON / wrong token → rejected |
| **Network partition** | Block runner → API callback → retry logic |

---

## 6. What Must Be Tested Before Demo

| Category | Minimum |
|---|---|
| **Auth** | Google + GitHub sign-in, logout, session persist |
| **Dashboard** | Theme toggle, recent runs list, new run CTA |
| **Code Submit** | Snippet paste, validation, run creation |
| **Runner** | Spawn, execute, timeout, crash, callback |
| **Findings** | List, filter, detail, accept, dismiss |
| **Integration** | Full flow: sign-in → snippet → run → findings → action |
| **Security** | Runner isolation, no secrets exposed |
| **Accessibility** | Keyboard nav, focus, contrast on key screens |

---

## 7. Testing in CI (Proposed Pipeline)

```yaml
# .github/workflows/ci.yml (proposed)
jobs:
  lint-and-typecheck:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci  # or pnpm / pip
      - run: npm run lint
      - run: npm run typecheck

  unit-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run test:unit -- --coverage

  integration-tests:
    runs-on: ubuntu-latest
    services:
      postgres:  # or sqlite for MVP
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run test:integration

  security-audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm audit --audit-level=high
      - run: pip-audit  # if Python

  e2e-smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run build
      - run: npm run preview &  # start preview server
      - run: npm run test:e2e:smoke
```

---

## 8. Open Testing Decisions (Require Approval)

| Decision | Options | Status |
|---|---|---|
| **Test runner** | Vitest, Jest, Playwright, pytest | **TBD** |
| **E2E framework** | Playwright, Cypress, WebdriverIO | **TBD** |
| **Coverage target** | 80% unit, 50% integration | **Proposed** |
| **Contract testing** | Pact, Schemathesis, manual | **TBD** |
| **Runner test harness** | Custom, Docker, gVisor test mode | **TBD** |
| **Visual regression** | Chromatic, Percy, Playwright snapshots | **TBD** |

---

## 9. Related Documents

- [README.md](../README.md)
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Integration order, Definition of Done
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component boundaries
- [docs/SECURITY.md](SECURITY.md) — Security test cases
- [docs/API.md](API.md) — Contract testing
- [docs/ROADMAP.md](ROADMAP.md) — Test milestones

---

*Last updated: Phase 0 documentation. Tools and exact commands TBD with stack selection.*
