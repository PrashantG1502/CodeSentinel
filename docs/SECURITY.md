# CodeSentinel — SECURITY.md

> **Status:** Draft — Requirements, not implemented controls. See [docs/DECISIONS.md](DECISIONS.md) for decision status.

---

## 1. Assets to Protect

| Asset | Classification | Why It Matters |
|---|---|---|
| **User credentials / OAuth tokens** | Secret | Access to user's GitHub/Google accounts |
| **API signing keys** | Secret | Used for runner callbacks, request auth |
| **Verification findings** | Confidential | May contain code snippets, paths, secrets from scanned code |
| **Runner configuration** | Internal | Controls isolation behavior |
| **Session tokens** | Secret | Authenticated user sessions |
| **Submitted code (untrusted)** | Untrusted | Arbitrary code execution target |

---

## 2. Trust Boundaries (Recap from Architecture)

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
        RunnerConfig["Runner Config"]
    end

    subgraph Untrusted["Untrusted Zone"]
        SubmittedCode["Submitted Code\n(Arbitrary)"]
    end

    API -.->|"Signed token\nshort-lived"| RunnerProcess
    RunnerProcess -.->|"NO ACCESS"| Secrets
    RunnerProcess -.->|"NO ACCESS"| DB
    RunnerProcess --> SubmittedCode
```

---

## 3. Threat Model (STRIDE)

| Threat | Scenario | Mitigation (Planned) | Status |
|---|---|---|---|
| **Spoofing** | Attacker impersonates runner to send fake results | Short-lived signed tokens per run; callback validation | **Proposed** |
| **Spoofing** | Attacker impersonates user via stolen session | Secure session cookies, short expiry, HTTPS only | **Proposed** |
| **Tampering** | Submitted code modifies runner process | Process isolation, no host FS access, no network egress | **Proposed** |
| **Tampering** | Results modified in transit | TLS for all API/runner comms; signed callbacks | **Proposed** |
| **Repudiation** | User denies submitting code for verification | Audit log of verification requests (append-only) | **Proposed** |
| **Info Disclosure** | Runner reads host secrets / env vars | No access to host env; secrets not passed to runner | **Proposed** |
| **Info Disclosure** | Findings leak secrets from scanned code | Redact secrets in findings; configurable patterns | **Proposed** |
| **DoS** | Malicious code hangs runner | Per-run timeout, resource limits (CPU/mem), process kill | **Proposed** |
| **DoS** | Flood verification requests | Rate limiting at API; queue depth limits | **Proposed** |
| **Elevation of Privilege** | Runner escapes isolation | Run as unprivileged user; consider containers/VMs post-MVP | **Proposed** |
| **Elevation of Privilege** | Compromised runner calls internal APIs | No network egress except callback; egress firewall | **Proposed** |

---

## 4. Authentication & Authorization Expectations

### 4.1 Authentication Direction (Provisional)
- **Google OAuth 2.0** — Primary sign-in method
- **GitHub OAuth 2.0** — Secondary sign-in method
- **No password-based auth** for MVP
- Session management: **Proposed** — JWT in HttpOnly Secure cookie or server-side sessions

### 4.2 MFA Direction (Provisional)
| Method | Status | Notes |
|---|---|---|
| **Passkeys (WebAuthn)** | Provisional | Encouraged as primary MFA |
| **Authenticator App (TOTP)** | Provisional | Acceptable alternative |
| **Recovery codes** | Provisional | Generated at MFA enrollment; stored by user |
| **Organization policy** | Provisional | Either passkey OR TOTP may satisfy MFA; backup encouraged |

> [!WARNING]
> MFA is a **requirement**, not an implemented feature. Document the policy; do not claim implementation.

### 4.3 Authorization Model (Proposed)
- **User** — owns their projects and verification runs
- **Organization (Post-MVP)** — groups users, shared projects, policy enforcement
- **Runner** — no authorization; receives signed token for single run only

---

## 5. Runner Isolation (Option A — Accepted Direction)

### 5.1 Isolation Assumptions
| Assumption | Limitation |
|---|---|
| Separate OS process | Not a VM or container; shares kernel |
| Restricted filesystem access | Working directory only; no host FS traversal |
| No outbound network | Except API callback endpoint (allowlisted) |
| Resource limits | CPU time, memory, disk — enforced by host |
| No access to host secrets | Secrets never passed to runner process |

### 5.2 What Isolation Does NOT Guarantee (Must Document)
- ❌ **Not a security boundary** against kernel exploits
- ❌ **Not resistant** to side-channel attacks
- ❌ **Not suitable** for untrusted code in production without additional hardening
- ❌ **Does not prevent** data exfiltration via timing channels

> [!CAUTION]
> **Do not imply** that a basic local process is a hardened sandbox. Clearly label as "Option A — Process Isolation (Demo)" with limitations.

### 5.3 Runner Communication Security
- **Protocol:** TBD (gRPC / WebSocket / HTTP)
- **Authentication:** Short-lived signed token (JWT or PASETO), one-time use per run
- **Encryption:** TLS for all communication
- **Token claims:** `run_id`, `exp` (short, e.g., 5 min), `aud` (runner), `scope` (callback only)

---

## 6. Secrets Handling

| Secret Type | Storage | Rotation | Access |
|---|---|---|---|
| OAuth client secrets | Environment variables (server only) | Per provider policy | Online API only |
| API signing keys | Environment variables / KMS | 90-day rotation | Online API, Runner callback verification |
| Session secrets | Environment variables | 30-day rotation | Online API only |
| Runner callback tokens | Generated per-run, ephemeral | N/A (single-use) | Runner → API callback |

**Rules:**
- ❌ Never commit secrets to git (enforced by `.gitignore`)
- ❌ Never log secrets or tokens
- ❌ Never expose secrets to browser (no `NEXT_PUBLIC_` for secrets)
- ✅ Use environment variables for all secrets
- ✅ Document required secrets in [docs/ENVIRONMENT.md](ENVIRONMENT.md) with placeholders only

---

## 7. Untrusted Code Execution Risks

| Risk | Mitigation |
|---|---|
| Infinite loops / resource exhaustion | Per-run timeout, CPU/memory limits |
| Filesystem access | Chroot / working directory restriction |
| Network access | Egress firewall / no network namespace |
| Process injection | Run as unprivileged user; no ptrace |
| Supply chain (dependencies) | Pin runner dependencies; verify checksums |
| Code injection in config | Validate/sanitize all runner config inputs |

---

## 8. Input Validation

- **All user inputs** — validate at API boundary (schema validation, size limits)
- **Runner config** — strict schema, no arbitrary code execution
- **File uploads** — type validation, size limits, malware scan (post-MVP)
- **Callback payloads** — validate schema, verify signature, size limits

---

## 9. Dependency & Supply-Chain Risks

| Risk | Mitigation (Planned) |
|---|---|
| Compromised npm/PyPI package | Lockfiles, dependabot/renovate, minimal dependencies |
| Transitive vulnerabilities | `npm audit` / `pip-audit` in CI; fail on critical |
| Typosquatting | Exact version pins; private registry proxy (post-MVP) |
| Runner binary tampering | Reproducible builds; checksum verification |

---

## 10. Logging & Privacy

- **Log:** Auth events, verification run lifecycle, errors (no secrets)
- **Do not log:** Submitted code content, OAuth tokens, session IDs, findings detail
- **Privacy:** No analytics tracking without consent; GDPR-ready data deletion (post-MVP)
- **Retention:** Demo — ephemeral; Production — policy TBD

---

## 11. Rate Limits (Proposed)

| Endpoint | Limit | Window |
|---|---|---|
| Sign-in attempts | 5 | 15 min |
| Verification runs | 10 | hour (per user) |
| Runner callbacks | 1 | per run (enforced by token) |
| API requests | 100 | minute (per user) |

---

## 12. Incident Response Notes (Proposed)

| Phase | Action |
|---|---|
| **Detect** | Alert on: repeated auth failures, runner callback failures, rate limit hits |
| **Contain** | Revoke compromised tokens; disable runner registration; block IP |
| **Eradicate** | Rotate all secrets; redeploy API; audit runner hosts |
| **Recover** | Restore from backup (if data store); verify runner integrity |
| **Lessons** | Post-incident review; update threat model; update docs |

---

## 13. Security Checklist (MVP Gate)

| Check | Required for Demo? |
|---|---|
| HTTPS enforced everywhere | ✅ Yes |
| OAuth state parameter validated | ✅ Yes |
| Session cookies: HttpOnly, Secure, SameSite=Lax | ✅ Yes |
| Runner token: signed, short-lived, one-time | ✅ Yes |
| Runner process: unprivileged user | ✅ Yes |
| Runner: no host FS access beyond workdir | ✅ Yes |
| Runner: no network egress except callback | ✅ Yes |
| Runner: timeout enforced | ✅ Yes |
| Secrets in env vars only (no code) | ✅ Yes |
| `.gitignore` excludes `.env*` | ✅ Yes |
| No secrets in logs | ✅ Yes |
| Input validation at API boundary | ✅ Yes |
| Dependency audit in CI | ⏳ Post-MVP |

---

## 14. Open Security Decisions (Require Review Before Public Deployment)

| Decision | Options | Status |
|---|---|---|
| **Production runner isolation** | gVisor, Firecracker, VM, containers | **TBD** |
| **Data store encryption at rest** | Provider-managed / app-level | **TBD** |
| **Secrets management** | Env vars / Vault / Doppler / cloud KMS | **TBD** |
| **Audit logging detail level** | Minimal / structured / full | **TBD** |
| **Vulnerability disclosure policy** | security@ / HackerOne / none | **TBD** |
| **Penetration testing** | Before launch / periodic / none | **TBD** |

---

## 15. Related Documents

- [README.md](../README.md)
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Trust boundary diagrams
- [docs/PRODUCT.md](PRODUCT.md) — Product boundaries
- [docs/DECISIONS.md](DECISIONS.md) — Decision log
- [docs/DEPLOYMENT.md](DEPLOYMENT.md) — Deployment constraints
- [docs/ENVIRONMENT.md](ENVIRONMENT.md) — Secrets inventory

---

*Last updated: Phase 0 documentation. This documents **requirements** — not implemented controls.*
