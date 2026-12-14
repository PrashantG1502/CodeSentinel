# AGENTS.md — Instructions for AI Coding Agents

> This file provides project-specific instructions for AI coding agents (primarily **Antigravity**) working on **CodeSentinel**.

---

## 1. Project Context

**CodeSentinel** is a developer-facing **code verification / review workflow product**. A developer connects or submits code, automated checks run in a **local isolated runner** (Option A), and results return to the web app for review. The project is an **approximately 2-day MVP/demo** planned by a **four-member team** with a **₹0 / free-tier-first** budget constraint.

---

## 2. Source-of-Truth Hierarchy

When resolving conflicts, follow this priority order:

1. **The team's latest explicit decisions** (as communicated by the user).
2. **docs/DECISIONS.md** — the formal decision log.
3. **docs/PRODUCT.md** — product requirements and boundaries.
4. **docs/ARCHITECTURE.md** — system design and component responsibilities.
5. **This file (AGENTS.md)** — agent behavior rules.
6. **All other docs** — for context and guidance.

> [!CAUTION]
> If older notes or generated files conflict with the decision log, **do not silently choose one**. Record the conflict in `docs/DECISIONS.md` and ask the team to resolve it.

---

## 3. Coding Principles

- **Do not invent** product requirements, stack choices, providers, endpoints, database technology, credentials, or security guarantees.
- **Do not claim** a security control is implemented merely because it is documented.
- **Clearly label** every assumption and unresolved decision as `Accepted`, `Provisional`, `Proposed`, or `TBD`.
- **Keep the two-day demo scope** as the priority. Do not add breadth at the expense of depth.
- **Write readable, testable code** with clear ownership and documented boundaries.

---

## 4. Architecture Boundaries

- **Web application** — frontend UI, dashboard-first, hybrid visual theme. Designed via Stitch.
- **Online API** — handles auth, request routing, and result delivery.
- **local isolated runner** — executes untrusted code checks; isolated from host. Connected to the online API.
- **Data store** — *TBD* — do not select a database technology without team approval.

> [!WARNING]
> Treat all submitted code and runner inputs as **untrusted**. Document isolation assumptions and limitations — do not imply that a basic local process is a hardened sandbox. See [docs/SECURITY.md](docs/SECURITY.md).

---

## 5. Security Rules

- **Never commit secrets** — environment secrets, API keys, private keys, or tokens. Use `.env` files excluded by `.gitignore`.
- **Never expose secrets** to the browser, logs, or error messages.
- **Authentication direction:** Google and GitHub sign-in (Provisional).
- **MFA direction:** Passkeys and/or authenticator-app codes (Provisional).
- Document authentication and MFA as **requirements**, not as implemented features.
- See [docs/SECURITY.md](docs/SECURITY.md) for the full threat model.

---

## 6. Testing Expectations

- Write tests before the demo: unit, integration, and MVP smoke tests.
- Prioritize the **smoke-test checklist** from [docs/TESTING.md](docs/TESTING.md).
- Test both success and failure paths for verification runs.
- Runner isolation must be verified — see [docs/SECURITY.md](docs/SECURITY.md).

---

## 7. File Ownership Guidance

| File / Folder | Owner |
|---|---|
| `README.md` | Shared — documentation entry point |
| `AGENTS.md` | Shared — agent instructions |
| `.gitignore`, `.env.example` | Shared — configuration |
| `docs/` | Shared — each member may own specific docs |
| Application code | TBD — see [docs/TEAM.md](docs/TEAM.md) for ownership matrix |

---

## 8. Commands

> Only run commands when verified against the actual repository stack. Do not assume a package manager, test runner, or build tool.

**No commands defined yet** — the stack is TBD. This section will be updated once the technology stack is approved.

---

## 9. Prohibited Shortcuts

- ❌ Do not scaffold features that exceed MVP scope.
- ❌ Do not install packages without confirming they fit the stack decision.
- ❌ Do not configure cloud services or external APIs without team approval.
- ❌ Do not implement authentication, the runner, or the UI without the design/approval in place.
- ❌ Do not hardcode secrets, API keys, or credentials in any file.
- ❌ Do not restructure the repository without explaining and justifying the change.

---

## 10. How to Update Documentation

- Update `docs/DECISIONS.md` whenever a new decision is made or changed.
- Update `README.md` when the project status, setup, or prerequisites change.
- Cross-reference related docs rather than duplicating large sections.
- Use relative links and verify they work before committing.

---

## 11. Ask-Before-Deciding Rules

Before making any of the following, **ask the team**:

| Decision | Ask Required |
|---|---|
| Selecting a programming language or framework | ✅ Yes |
| Choosing a database technology | ✅ Yes |
| Selecting a hosting provider or deployment target | ✅ Yes |
| Adding a third-party integration or API | ✅ Yes |
| Changing the runner architecture (away from Option A) | ✅ Yes |
| Changing the authentication direction | ✅ Yes |
| Expanding MVP scope | ✅ Yes |
| Changing the visual theme or UI direction | ✅ Yes |
| Selecting a project license | ✅ Yes |
| Reassigning team ownership areas | ✅ Yes |

---

*Last updated: Phase 0 documentation.*
