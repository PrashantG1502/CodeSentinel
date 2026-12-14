# CodeSentinel Shared API Contracts (`codesentinel_contracts`)

Shared Pydantic v2 request/response schemas, enums, validation rules, and machine-readable JSON integration examples for CodeSentinel.

---

## 1. Installation

From the repository root (`CodeSentinel/`), install in editable mode into a Python `>=3.11` environment:

```bash
pip install -e ./contracts
```

To include test dependencies (`pytest`):

```bash
pip install -e "./contracts[dev]"
```

With `uv` (using the local `contracts/.venv`):

```bash
uv pip install --python contracts/.venv/Scripts/python.exe --no-deps -e ./contracts
```

---

## 2. Package Imports

All enums and schemas are exported from `codesentinel_contracts`:

```python
from codesentinel_contracts import (
    ClaimedRunPayload,
    Finding,
    FindingSeverity,
    JobStatus,
    RunCancelResponse,
    RunCreateRequest,
    RunCreateResponse,
    RunMetrics,
    RunResultsResponse,
    RunStatusResponse,
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerHeartbeatRequest,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionRequest,
    RunnerResultSubmissionResponse,
    TestCheck,
    TestOutcome,
)
```

---

## 3. Core Enums & Status Separation

`JobStatus` (execution lifecycle) and `TestOutcome` (verification result) are strictly separate:

- **`JobStatus`**: `queued`, `claimed`, `running`, `completed`, `failed`, `cancelled`, `timed_out`
- **`TestOutcome`**: `passed`, `failed`, `error`, `not_run`, `unverified`
- **`FindingSeverity`**: `info`, `low`, `medium`, `high`, `critical`

A run with `job_status = "completed"` can have `test_outcome = "failed"` when the runner finished executing checks and tests failed.

---

## 4. Schema Usage

| Flow | Request Schema | Response Schema |
|---|---|---|
| Create run | `RunCreateRequest` | `RunCreateResponse` |
| Poll run status | — | `RunStatusResponse` |
| Fetch run results | — | `RunResultsResponse` |
| Cancel run | — | `RunCancelResponse` |
| Runner claim/poll | `RunnerClaimRequest` | `RunnerClaimResponse` (wraps `ClaimedRunPayload`) |
| Runner heartbeat | `RunnerHeartbeatRequest` | `RunnerHeartbeatResponse` |
| Runner result submit | `RunnerResultSubmissionRequest` | `RunnerResultSubmissionResponse` |

Sub-models: `Finding`, `TestCheck`, `RunMetrics`.

---

## 5. JSON Examples

Machine-readable payloads validated directly against the Pydantic schemas live under `contracts/examples/`:

- **Frontend (Member 2):** `examples/frontend/`
  - `run_create_request.json`
  - `run_create_response.json`
  - `run_status_response.json`
  - `run_results_completed_failed_tests.json`
- **Runner (Member 3):** `examples/runner_integration/`
  - `runner_claim_request.json`
  - `runner_claim_response.json`
  - `runner_heartbeat_request.json`
  - `runner_heartbeat_response.json`
  - `runner_result_submission_request.json`
  - `runner_result_submission_response.json`
- **AI (Member 4):** `examples/ai/`
  - `finding_example.json`
  - `run_results_with_findings.json`

---

## 6. Validation & Security Rules

- **Strict models (`extra="forbid"`):** Unexpected fields are rejected across all schemas.
- **UUIDs:** Canonical hyphenated UUID strings (`8-4-4-4-12`) or `uuid.UUID` instances only.
- **Pinned `commit_sha`:** Full 40-character hexadecimal Git SHA-1 (normalized to lowercase); short SHAs and branch names are rejected.
- **Repository URLs:** `http://` or `https://` up to 512 chars; embedded credentials (`user:pass@host`) and whitespace are rejected.
- **Paths & refs:** `file_path` must be relative (no leading `/`, Windows drive letters, or `..` traversal); `branch` rejects `..`, whitespace, and leading `-`.
- **Timestamps:** All datetimes must be timezone-aware (ISO-8601 with `Z` or UTC offset).
- **Bounded payloads:** `checks_requested` ≤ 20, `checks` ≤ 200, `findings` ≤ 100, `logs_excerpt` ≤ 65,536 chars, `timeout_seconds` in `5..600`.
- **No secrets:** Authentication tokens, passwords, and secrets are excluded from all shared contract schemas.

---

## 7. Running Tests

```bash
cd contracts
pytest -v
```
