# CodeSentinel — Member 3: Verification Runner Specification

> **Status:** Draft — Awaiting Member 1 API endpoint agreement and team approval. 
> This specification covers the local runner process that polls the backend and executes 
> approved Python/pytest verification jobs in a disposable restricted environment. 
> No application code is implemented; only runner process specifications and job schemas are defined.

---

## 1. Runner Process Overview

The Member 3 verification runner is a long-running daemon that:

- **Polls** the API `POST /api/runner/dispatch` endpoint at a configured interval
- **Claims** pending jobs with authenticated tokens
- **Executes** approved Python/pytest verification jobs in a restricted environment
- **Reports** results via `POST /api/runner/callback`
- **Cleans up** temporary workspaces after completion (including failures/timeouts)

**Key constraints (per SECURITY.md §5):**
- Runner runs as a **non-root, unprivileged user**
- **No access** to Docker socket, host home directory, SSH keys, cloud credentials, or API secrets
- **Resource limits**: CPU time, memory, disk, and per-run timeout enforced by host
- **Network egress** restricted to the API callback endpoint only
- **No arbitrary commands** — only pre-approved verification invocations

---

## 2. Configuration

| Setting | Description | Example / Default |
|---|---|---|
| `API_BASE_URL` | Base URL of the Online API (e.g., `http://localhost:3001`) | Required |
| `RUNNER_CREDENTIAL` | Shared secret or JWT for authenticating `POST /api/runner/dispatch` | Required — generated per runner instance |
| `POLL_INTERVAL_SECONDS` | How often the runner checks for new jobs | `30` |
| `WORKSPACE_BASE_DIR` | Base directory for per-run workspaces (will be `chroot`-restricted) | `./runner-work` |
| `MAX_RUNNERS` | Maximum concurrent runner processes | `4` |
| `DEFAULT_TIMEOUT_SECONDS` | Default timeout if not specified in job config | `60` |
| `ALLOWED_LANGUAGES` | Languages the runner can execute | `["python"]` |
| `DEMO_FIXTURE_DIR` | Path to bundled demo fixture for MVP | `./demo-fixtures` |

---

## 3. Job Lifecycle

### 3.1 Polling & Claiming

```http
POST /api/runner/dispatch
Authorization: Bearer <RUNNER_CREDENTIAL>

{
  "run_id": "run_abc123",
  "token": "short-lived-callback-token",  // from API, one-time use
  "payload": {
    "code_ref": {
      "type": "demo_fixture",  // or: "github_pr", "snippet"
      "fixture": "basic_pytest",  // name of bundled fixture
      "commit_sha": "a1b2c3d4e5f6...",  // pinned exact SHA
      "branch": "main"  // rejected if not pinned SHA
    },
    "config": {
      "language": "python",
      "pytest_markers": [],
      "timeout_seconds": 60,
      "memory_mb": 512
    },
    "limits": {
      "timeout_seconds": 60,
      "memory_mb": 512,
      "max_output_chars": 65536
    }
  }
}
```

**Claiming rules:**
- Runner must validate `run_id` and `token` against API before proceeding
- `commit_sha` **must** be an exact 40-character SHA; `branch` references (e.g., `main`) are **rejected**
- `code_ref.type` must be one of: `demo_fixture`, `github_pr`, `snippet`
- If `code_ref.type` is `github_pr`, additional GitHub OAuth verification is required (post-MVP; MVP uses `demo_fixture` only)

### 3.2 Disposable Workspace

Each claimed job gets a **fresh, isolated workspace**:

```
WORKSPACE_BASE_DIR/
  └── run_<run_id>/
      ├── working/          # chroot-restricted directory (no host FS traversal)
      ├── dependencies/     # pip install -r requirements.txt in constrained phase
      ├── fixture/          # Bundled demo fixture files
      ├── output/           # Bounded stdout/stderr captured here
      ├── timeout.job     # Timeout marker if applicable
      └── ERROR/            # Error marker if execution fails
```

**Workspace isolation rules (SECURITY.md §5.2):**
- Runner process chroots into `working/` — **no host filesystem access** beyond
- **No network** during test execution (only callback endpoint is allowlisted)
- Dependencies install in a **separate constrained phase** with restricted network
- After execution, **entire workspace is recursively removed** (including on failures/timeouts)

---

## 4. Execution

### 4.1 Allowed Commands (MVP)

Only **one** verification command is permitted for the demo:

```bash
python -m pytest fixture_demo/ -v --tb=short 2>&1
```

Or equivalently, via a `Makefile` target or shell script that wraps the above — but the **invocation must be fixed**; no arbitrary command construction from job payload.

### 4.2 Execution Environment

- **Python interpreter**: System Python (3.11+) or a pinned version in `dependencies/`
- **Test framework**: `pytest` only — no `unittest`, `nose`, or other runners
- **No internet** during test execution (dependencies must be pre-installed in `dependencies/`)
- **Non-root user**: Runner process drops privileges before executing tests
- **Resource limits**: Set via `resource` module or OS-level `ulimit`:
  - CPU time: `DEFAULT_TIMEOUT_SECONDS * 1.2` (hard limit)
  - Memory: `memory_mb * 1024 * 1024` bytes (soft limit with hard limit)
  - Disk: working directory size limited to `500MB`
  - Number of processes/threads: limited to `10`

### 4.3 Output Capture

- `stdout` and `stderr` are **captured** and bounded at `max_output_chars` (default 65536)
- Output is **truncated** with `...` if exceeding the limit
- **Secrets are redacted** from output using a configurable pattern list before capture
- Output is included in the callback result under `stdout` and `stderr` fields

### 4.4 Timeout & Error Handling

- If runner exceeds `timeout_seconds`, the process is **killed** and status is reported as `timeout`
- If the process crashes (non-zero exit code other than test failures), status is `error`
- If pytest reports test failures, status is `completed` with `failed: true`
- If pytest reports all tests pass, status is `completed` with `failed: false`

---

## 5. Result Callback

```http
POST /api/runner/callback
Authorization: Bearer <short-lived-callback-token>

{
  "run_id": "run_abc123",
  "status": "completed|timeout|error",  // required
  "exit_code": 0,  // integer; 0 = passed (no failing tests), non-zero = failed/error
  "duration_ms": 4250,  // wall-clock time for execution
  "stdout": "....",  // bounded, redacted captured output
  "stderr": "....",  // bounded, redacted captured output
  "test_counts": {
    "run": 5,
    "passed": 4,
    "failed": 1,
    "skipped": 0
  }  // where reliably parseable; may be null for timeouts/errors
  "artifacts": {
    "changed_files": ["src/main.py", "tests/test_utils.py"]  // optional heuristic summary
  },
  "metrics": {
    "timeout_seconds": 60,
    "memory_mb": 512,
    "output_chars": 2134
  },
  "error": "pytest unknown error" or null  // present only for status=error
}
```

**Status distinctions (critical for demo acceptance):**
- `completed` — Job ran to completion; test results reported
- `timeout` — Runner exceeded `timeout_seconds`; **not** reported as passed
- `error` — Runner process crashed or unexpected failure; **not** reported as passed

**Required:** Tests and setup instructions must distinguish these three states clearly.

---

## 6. Demo Fixture

### 6.1 Basic Fixture (MUST EXIST for MVP)

A bundled fixture that demonstrates the full runner flow:

```
./demo-fixtures/
  basic_pytest/
    ├── pytest.ini
    ├── conftest.py
    ├── test_demo.py          # ← Contains a deterministic failing test
    └── requirements.txt      # minimal deps (pytest only)
```

### 6.2 test_demo.py — Deterministic Failing Test + Known-Good Fix

```python
import pytest

def test_sample():
    """Demo test that fails by design; fix is to remove the 'x = 1 / 0''""
    x = 1 / 0  # deliberately fails → ZeroDivisionError
    assert x > 0
```

**Known-good fix** (what the runner should report after the fix is applied):

```python
def test_sample():
    """After fix: test passes without error."""
    result = 1 + 1
    assert result == 2
```

### 6.3 pytest.ini

```ini
[tool:pytest]
markers =
addopts = -v
testpaths = tests
```

### 6.4 requirements.txt

```
pytest>=7.4.0
```

---

## 7. Risk Score Heuristic (Optional — Label as Heuristic)

If the core runner works, add a **simple explainable risk score** based on explicit signals **only**. Do not claim predictive certainty.

| Signal | Contribution |
|---|---|
| `failed` test count > 0 | +30 points |
| `timeout` status | +50 points |
| `error` status | +50 points |
| `changed_files` count > 0 | +10 points |
| `test_counts.run` > 10 | +10 points |
| `memory_mb` > 256 | +5 points |
| `output_chars` > 10000 | +5 points |

**Risk score = sum of contributing signals** (range 0–160, higher = riskier).

**Display:** Presented as `Risk: X/Y (heuristic)` — e.g., `Risk: 45/160 (heuristic)`.

**Must not** be presented as predictive certainty or model-based assessment.

---

## 5. Security Checklist (Per Runner Instance)

Before claiming each job, the runner must verify:

- [ ] Runner credential validates against API authentication
- [ ] `commit_sha` is exactly 40 characters (SHA-1); branch references rejected
- [ ] `code_ref.type` is an allowed value (`demo_fixture`, `github_pr`, `snippet`)
- [ ] `config.timeout_seconds` ≤ `DEFAULT_TIMEOUT_SECONDS`
- [ ] `config.memory_mb` ≤ configured maximum
- [ ] Workspace directory exists and is writable; will be chroot-restricted
- [ ] No secret values in job payload (only placeholder references)
- [ ] Callback endpoint URL is allowlisted (same host as API, no external egress)
- [ ] Resource limits are within acceptable ranges
- [ ] Dependency installation phase uses restricted network (normally disabled during test execution)

---

## 6. Cleanup Procedure (Mandatory)

After job completion (success, failure, timeout, or error):

1. **Terminate** any remaining subprocess
2. **Recursively remove** the entire workspace directory: `rm -rf WORKSPACE_BASE_DIR/run_<run_id>/`
3. **Verify** workspace removal (log failure if removal fails)
4. **Log** the cleanup completion (no secrets in log messages)
5. **Report** cleanup status in next heartbeat if required

**Never** leave temporary workspaces after runner shutdown or restart.

---

## 7. Member 1 API Coordination

The runner relies on Member 1 to finalize these API details:

| Item | Member 1 Responsibility | Runner Expectation |
|---|---|---|
| `POST /api/runner/dispatch` payload schema | Define exact JSON structure | Runner validates against schema |
| `POST /api/runner/callback` response format | Confirm fields and types | Runner deserializes correctly |
| Runners credential generation | Create shared secret / JWT per runner instance | Runner stores and uses for auth |
| Token lifetime and renewal | Define refresh / rotation procedure | Runner handles expiry gracefully |
| Demo fixture location and path | Confirm `./demo-fixtures/basic_pytest/` path | Runner references correctly |

**Ask Member 1** to connect API endpoints if blocked. The runner cannot proceed without agreed endpoint contracts.

---

## 8. Related Documents

- [README.md](../README.md) — Project overview and status
- [AGENTS.md](../AGENTS.md) — Agent instructions, Ask-Before-Deciding
- [docs/ARCHITECTURE.md](ARCHITECTURE.md) — Component boundaries, trust diagrams
- [docs/SECURITY.md](SECURITY.md) — Isolation assumptions, threat model, security checklist
- [docs/API.md](API.md) — Runner communication endpoints (proposals)
- [docs/DATA_MODEL.md](DATA_MODEL.md) — Entity definitions (run, finding)
- [docs/DECISIONS.md](DECISIONS.md) — Decision log, open items O-001–O-011
- [docs/DEVELOPMENT.md](DEVELOPMENT.md) — Integration order, Definition of Done
- [docs/TESTING.md](TESTING.md) — Smoke-test checklist, acceptance criteria
- [docs/ROADMAP.md](ROADMAP.md) — Phased implementation plan

---

*Last updated: Phase 0 documentation. Runner specification is draft — Member 1 API agreement and team approval required before implementation sprint.*
