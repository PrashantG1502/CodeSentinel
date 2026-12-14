# CodeSentinel — ARCHITECTURE.md

> **Status:** Draft — Awaiting team confirmation. Stack choices marked **TBD** require approval. See [docs/DECISIONS.md](DECISIONS.md).

---

## 1. System Context Diagram

```mermaid
flowchart TB
    subgraph UserEnv["User Environment"]
        Dev["👨‍💻 Developer\n(Browser)"]
    end

    subgraph Online["Online Service (Free Tier)"]
        WebApp["🌐 Web Application\n(Dashboard, Auth, UI)"]
        API["⚙️ Online API\n(Auth, Queue, Results)"]
        DataStore[("Data Store\nTBD")]
    end

    subgraph RunnerHost["Runner Host (Local)"]
        Runner["🏃 local isolated runner\n(Option A)"]
        UntrustedCode["⚠️ Untrusted Code\n(Submitted for verification)"]
    end

    subgraph IdPs["External Identity Providers"]
        Google["Google OAuth"]
        GitHub["GitHub OAuth"]
    end

    Dev <-- "HTTPS" --> WebApp
    WebApp <-- "Auth redirect" --> Google
    WebApp <-- "Auth redirect" --> GitHub
    WebApp <--> API
    API <--> DataStore
    API <-- "Runner protocol\n(TBD: gRPC/WS/HTTP)" --> Runner
    Runner -.-> UntrustedCode
    Runner -.->|"No access"| DataStore
    Runner -.->|"No access"| API["(except result callback)"]
```

**Key:** Solid lines = trusted communication; Dashed lines = untrusted/isolation boundary.

---

## 2. Major Components

| Component | Responsibility | Status |
|---|---|---|
| **Web Application** | Dashboard-first UI, authentication flow, findings display, user actions | Proposed |
| **Online API** | Auth token validation, verification request queue, result ingestion, webhook to runner | Proposed |
| **local isolated runner (Option A)** | Execute verification checks on untrusted code; return results; no host access | **Accepted Direction** |
| **Data Store** | Persist users, projects, verification runs, findings | **TBD — Not Selected** |
| **Identity Providers** | Google OAuth 2.0, GitHub OAuth 2.0 | **Accepted Direction (Provisional)** |

---

## 3. Frontend / Backend / Runner Boundaries

```mermaid
flowchart LR
    subgraph FE["Frontend (Web App)"]
        UI["Dashboard, Forms, Findings View"]
        AuthUI["Sign-in Buttons, Session UI"]
    end

    subgraph BE["Backend (Online API)"]
        Auth["Auth Validation, Session Mgmt"]
        Queue["Request Queue"]
        Results["Result Ingestion API"]
        RunnerAPI["Runner Communication"]
    end

    subgraph RN["Runner (Local)"]
        Sandbox["Isolation Boundary"]
        Executor["Check Executor"]
        Callback["Result Callback to API"]
    end

    UI --> Auth
    AuthUI --> Auth
    Auth --> Queue
    Queue --> RunnerAPI
    RunnerAPI -.->|"Trusted channel"| Sandbox
    Sandbox --> Executor
    Executor --> UntrustedCode["(Untrusted)"]
    Executor --> Callback
    Callback --> Results
    Results --> UI
```

---

## 4. Request & Result Flow (Sequence Diagram)

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Web as Web App
    participant API as Online API
    participant Runner as Local Runner
    participant Code as Untrusted Code

    Dev->>Web: Opens dashboard (signed in)
    Dev->>Web: Submits code / connects repo
    Web->>API: POST /verification-runs {code_ref, config}
    API->>API: Validate auth, create run record (pending)
    API->>Runner: Dispatch run (via runner protocol)
    Runner->>Runner: Prepare isolation (Option A)
    Runner->>Code: Execute verification checks
    Code-->>Runner: Findings (stdout/structured)
    Runner->>API: Callback POST /runner/results {run_id, findings}
    API->>API: Persist findings, update run status
    API->>Web: Push / poll update
    Web->>Dev: Display findings
    Dev->>Web: Action (fix / accept / dismiss)
```

**Failure path:** Runner crash → API marks run `error`, surfaces to UI. Timeout → API marks run `timeout`.

---

## 5. Trust Boundaries

```mermaid
flowchart TB
    subgraph Trusted["Trusted Zone (Online Service)"]
        WebApp["Web App"]
        API["Online API"]
        DB[("Data Store")]
        Secrets["Secrets: OAuth tokens,\nAPI keys, Signing keys"]
    end

    subgraph SemiTrusted["Semi-Trusted (Runner Host)"]
        RunnerProcess["Runner Process"]
        RunnerConfig["Runner Config\n(non-secret)"]
    end

    subgraph Untrusted["Untrusted Zone"]
        SubmittedCode["Submitted Code\n(Arbitrary)"]
        UserInput["User-provided Config"]
    end

    WebApp --> API
    API --> DB
    API --> Secrets
    API -.->|"Signed token\nshort-lived"| RunnerProcess
    RunnerProcess --> RunnerConfig
    RunnerProcess -.->|"NO ACCESS"| Secrets
    RunnerProcess -.->|"NO ACCESS"| DB
    RunnerProcess -.->|"NO ACCESS"| API["(except callback)"]
    RunnerProcess --> SubmittedCode
    RunnerProcess -.-> UserInput
```

**Critical isolation assumptions (Option A):**
- Runner runs as a **separate process** with restricted permissions.
- Runner **cannot** read host filesystem beyond its working directory.
- Runner **cannot** make outbound network calls except to the Online API callback endpoint.
- Runner **does not** have access to database credentials, OAuth secrets, or signing keys.
- Runner communicates via a **short-lived, signed token** (one-time use per run).

> [!WARNING]
> A basic local process is **not a hardened sandbox**. Document limitations clearly. See [docs/SECURITY.md](SECURITY.md) for threat model.

---

## 6. Data Flow Summary

| Flow | Direction | Trust Level | Notes |
|---|---|---|---|
| Auth tokens (OAuth) | IdP → Web App → API | Trusted | Short-lived, stored securely |
| Verification request | Web App → API | Trusted | Authenticated user |
| Run dispatch | API → Runner | Trusted → Semi-Trusted | Signed token, one-time |
| Code execution | Runner → Untrusted Code | Semi-Trusted → Untrusted | Isolated |
| Results | Runner → API | Semi-Trusted → Trusted | Callback with signed token |
| Findings display | API → Web App | Trusted | Authenticated session |

---

## 7. Failure Modes

| Scenario | Detection | Mitigation |
|---|---|---|
| Runner crashes mid-run | Callback timeout / error status | Mark run `error`, surface to UI, allow retry |
| Runner hangs / exceeds timeout | API-side deadline | Mark run `timeout`, kill runner process |
| Runner compromised (escape) | N/A (assumption violation) | Process isolation, no secrets, no network egress |
| API unavailable | Runner callback fails | Retry with backoff; local queue if implemented |
| Auth token expired | API validation fails | Redirect to sign-in; refresh token flow |
| Malicious submitted code | Runner execution | Process isolation, resource limits, no host access |

---

## 8. Scaling Considerations (Post-MVP)

- **Runner fleet:** Multiple runners, registration, health checks.
- **Queue:** Durable queue (Redis, RabbitMQ, cloud pub/sub) — currently in-memory.
- **Data store:** PostgreSQL / managed DB — currently TBD.
- **API:** Horizontal scaling, stateless, session affinity not required.
- **Web app:** Static hosting + CDN, SSR/SSG for dashboard.

---

## 9. Architecture Decisions & Trade-offs (TBD Stack)

| Decision | Options | Status | Rationale |
|---|---|---|---|
| **Frontend framework** | React, Vue, Svelte, Next.js, etc. | **TBD** | Must support Stitch designs |
| **Backend language** | TypeScript/Node, Python, Go, Rust | **TBD** | Team familiarity, free-tier hosting |
| **API protocol** | REST, GraphQL, gRPC | **TBD** | Simplicity vs. type safety |
| **Runner communication** | HTTP/WebSocket/gRPC | **TBD** | Firewall-friendly, streaming results |
| **Data store** | SQLite (local), PostgreSQL, Supabase, PlanetScale | **TBD** | Free tier, migration path |
| **Auth library** | NextAuth, Clerk, Supabase Auth, custom | **TBD** | Google/GitHub OAuth, Provisional MFA |
| **Hosting (API + Web)** | Vercel, Netlify, Fly.io, Railway, Render | **TBD** | Free tier, custom domains |

> [!IMPORTANT]
> **No stack choice is approved.** All above are **TBD** — see [docs/DECISIONS.md](DECISIONS.md).

---

## 10. Related Documents

- [README.md](../README.md)
- [docs/PRODUCT.md](PRODUCT.md) — Product requirements
- [docs/SECURITY.md](SECURITY.md) — Threat model & isolation details
- [docs/DESIGN.md](DESIGN.md) — UI direction
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment constraints
- [docs/API.md](API.md) — API contract proposals

---

*Last updated: Phase 0 documentation. Stack choices require team approval before implementation.*
