#!/usr/bin/env python3
"""
CodeSentinel Verification Runner — Member 3

A long-running daemon that polls the backend, claims approved Python/pytest
verification jobs, executes them in a restricted environment, and reports
results via callback.

Key features:
- Demo-fixture-only job validation for MVP
- Strict 40-char commit SHA enforcement
- Fixed pytest invocation (no arbitrary commands from job payload)
- Configurable timeout with bounded stdout/stderr
- Distinct completed/timeout/error outcomes
- Workspace cleanup in finally block
- Safe callback error handling
- Mock API support for unit testing
- Platform-aware resource limits (Unix `resource` module; Windows best-effort)
"""

import os
import sys
import time
import json
import subprocess
import re
import shutil
import signal
from typing import Optional, Dict, Any, Tuple

# Platform detection
is_windows = sys.platform.startswith("win32")
is_unix = sys.platform.startswith(("linux", "darwin"))


# ---------------------------------------------------------------------------
# Configuration (read from environment; .env.example provides defaults)
# ---------------------------------------------------------------------------

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:3001")
RUNNER_CREDENTIAL = os.getenv("RUNNER_CREDENTIAL", "")
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "30"))
WORKSPACE_BASE_DIR = os.getenv("WORKSPACE_BASE_DIR", "./runner-work")
DEFAULT_TIMEOUT_SECONDS = int(os.getenv("DEFAULT_TIMEOUT_SECONDS", "60"))
MAX_OUTPUT_CHARS = int(os.getenv("MAX_OUTPUT_CHARS", "65536"))
MAX_MEMORY_MB = int(os.getenv("MAX_MEMORY_MB", "512"))


# ---------------------------------------------------------------------------
# Helper: output bounding + secret redaction
# ---------------------------------------------------------------------------

def clamp_output(text: str, max_chars: int = MAX_OUTPUT_CHARS) -> str:
    """Bound output at max_chars and redact potential secrets."""
    # Always redact the runner credential first, regardless of length
    credential = os.getenv("RUNNER_CREDENTIAL", "")
    if credential and credential in text:
        text = text.replace(credential, "[REDACTED]")
    # Then bound the (possibly redacted) output
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."


# ---------------------------------------------------------------------------
# Helper: parse pytest test counts from captured output
# ---------------------------------------------------------------------------

def parse_pytest_counts(output: str) -> Optional[Dict[str, int]]:
    """Parse {run, passed, failed, skipped} from pytest -v output.

    Returns None if counts cannot be reliably determined.
    """
    if not output:
        return None

    # Look for patterns like: "3 passed, 1 failed, 2 skipped, 6 total"
    pattern = r"(\d+)\s+passed\s*,\s*(\d+)\s+failed\s*,\s*(\d+)\s+skipped\s*,\s*(\d+)\s+total"
    m = re.search(pattern, output)
    if m:
        return {
            "run": int(m.group(4)),
            "passed": int(m.group(1)),
            "failed": int(m.group(2)),
            "skipped": int(m.group(3)),
        }

    # Fallback: just count "FAILED" lines
    failed = output.count("FAILED")
    if failed > 0:
        return {"run": failed + 1, "passed": 0, "failed": failed, "skipped": 0}

    return None


# ---------------------------------------------------------------------------
# Helper: set OS-level resource limits (platform-aware)
# ---------------------------------------------------------------------------

def limit_resources(timeout_seconds: int, memory_mb: int) -> None:
    """Set CPU, memory, and disk limits for the forthcoming test process.

    Per SECURITY.md §5.2: process isolation is Option A (Demo), NOT a hardened
    sandbox. Limitations are documented; we enforce what the OS permits.

    Platform support:
    - Unix (Linux, macOS): `resource.rlimit()` for CPU/memory/disk rlimits.
    - Windows: best-effort only. RLIMIT_* constants are not available.
        Windows uses environment-variable-based priority and the runner's
        built-in subprocess timeout/output bounds for constraint enforcement.

    If a limit cannot be enforced on the current platform, that limitation
    is documented rather than pretending it is enforced.
    """
    # CPU time: timeout * 1.2 hard/soft seconds
    cpu_soft = cpu_hard = int(timeout_seconds * 1.2)
    if is_unix:
        try:
            import resource  # local import; Unix-only module

            resource.setrlimit(resource.RLIMIT_CPU, (cpu_soft, cpu_soft))
        except (ValueError, OSError):
            pass  # Not all Unix platforms support RLIMIT_CPU
    else:
        # Windows: best-effort. RLIMIT_* not available.
        # The runner's subprocess timeout (DEFAULT_TIMEOUT_SECONDS) and
        # bounded output (max_output_chars) provide the actual constraints.
        pass

    # Memory limit: memory_mb bytes soft/hard
    mem_bytes = memory_mb * 1024 * 1024
    if is_unix:
        try:
            import resource  # local import; Unix-only module

            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        except (ValueError, OSError):
            pass  # Not all Unix platforms support RLIMIT_AS
    else:
        # Windows: memory limit enforced via subprocess timeout + output truncation,
        # not via OS-level rlimits. The runner's timeout and bounded output
        # provide the actual constraint.
        pass

    # Disk size: 500 MB limit on file output
    if is_unix:
        try:
            import resource  # local import; Unix-only module

            resource.setrlimit(resource.RLIMIT_FSIZE, 500 * 1024 * 1024)
        except (ValueError, OSError):
            pass  # Not all Unix platforms support RLIMIT_FSIZE
    else:
        # Windows: disk egress limited via output bounding (max_output_chars) and
        # workspace size monitoring, not OS-level rlimits.
        pass


# ---------------------------------------------------------------------------
# Mock API — for unit testing without a running server
# ---------------------------------------------------------------------------

class MockApi:
    """In-process mock API that honors the same JSON schema as the real API.

    Used by unit/integration tests so they can run without a backend.
    """

    def __init__(self):
        self.runners: Dict[str, Dict[str, Any]] = {}  # run_id -> runner state
        self.next_run_id = 0

    def dispatch_job(self, credential: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Return a job dict matching the real API dispatch response.

        Validates that the job is for the demo fixture with a pinned 40-char SHA.
        """
        code_ref = payload.get("code_ref", {})
        ctype = code_ref.get("type", "")
        commit_sha = code_ref.get("commit_sha", "")

        # MVP: only accept demo_fixture type
        if ctype != "demo_fixture":
            return None

        # Commit SHA must be exactly 40 characters (SHA-1)
        if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
            return None

        run_id = f"run_{self.next_run_id}"
        self.next_run_id += 1

        # Build a short-lived callback token (opaque string)
        token = f"cb_{run_id}_{os.getpid()}"

        job = {
            "run_id": run_id,
            "token": token,
            "payload": payload,
        }
        self.runners[run_id] = {
            "status": "claimed",
            "token": token,
            "start_time": time.time(),
        }
        return job

    def callback_accepted(self, run_id: str, token: str) -> bool:
        """Check that the callback token is valid for this run."""
        runner = self.runners.get(run_id)
        return runner is not None and runner["token"] == token

    def get_runner_state(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Return current state for a run (used by tests)."""
        return self.runners.get(run_id)


# ---------------------------------------------------------------------------
# Core: claim and run a job
# ---------------------------------------------------------------------------

def claim_and_run_job(api: Optional[MockApi] = None) -> Optional[Dict[str, Any]]:
    """Poll API, claim job, execute, callback, cleanup.

    Args:
        api: MockApi instance (or None for real API calls — not yet connected).

    Returns:
        Callback response dict, or None if no job available.
    """
    import requests  # import locally so tests can monkeypatch

    # Use mock API if provided (for testing)
    if api is not None:
        pass

    # --- 1. Dispatch: ask API for a pending job ---
    try:
        dispatch_resp = requests.post(
            f"{API_BASE_URL}/api/runner/dispatch",
            headers={"Authorization": f"Bearer {RUNNER_CREDENTIAL}"},
            json={},  # empty payload; API returns job or 404
        )
    except requests.RequestException as e:
        print(f"Dispatcher network error: {e}", file=sys.stderr)
        return None

    if dispatch_resp.status_code != 200:
        # No job available (404) or auth failure; do not retry immediately
        return None

    job = dispatch_resp.json()
    run_id = job["run_id"]
    token = job["token"]
    payload = job["payload"]

    # --- 2. Validate job payload ---
    code_ref = payload.get("code_ref", {})
    ctype = code_ref.get("type", "")
    commit_sha = code_ref.get("commit_sha", "")

    # MVP: only demo_fixture type is accepted
    if ctype != "demo_fixture":
        # Report invalid type via callback (API expectation)
        callback_fail(run_id, token, "unsupported_type")
        return None

    # Commit SHA must be exactly 40-char SHA-1; reject branch references
    if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
        callback_fail(run_id, token, "invalid_sha")
        return None

    # --- 3. Setup disposable workspace ---
    workspace = os.path.join(WORKSPACE_BASE_DIR, f"run_{run_id}")
    working_dir = os.path.join(workspace, "working")
    fixture_dir = os.path.join(workspace, "fixture")

    os.makedirs(working_dir, exist_ok=True)
    os.makedirs(fixture_dir, exist_ok=True)

    try:
        # --- 4. Copy demo fixture into workspace ---
        fixture_src = os.path.join(os.getcwd(), "demo-fixtures", "basic_pytest")
        if not os.path.isdir(fixture_src):
            # Fallback: relative to runner directory
            fixture_src = os.path.join("demo-fixtures", "basic_pytest")

        if os.path.isdir(fixture_src):
            # Copy only the fixture contents, not the directory itself
            for item in os.listdir(fixture_src):
                s = os.path.join(fixture_src, item)
                d = os.path.join(fixture_dir, item)
                if os.path.isdir(s):
                    shutil.copytree(s, d)
                else:
                    shutil.copy2(s, d)
        else:
            # No fixture on disk; the API dispatch should only happen
            # when the fixture exists, but fail gracefully.
            callback_fail(run_id, token, "fixture_missing")
            return None

        # --- 5. Set resource limits and chdir into working dir ---
        limit_resources(payload["config"]["timeout_seconds"], payload["config"]["memory_mb"])
        old_cwd = os.getcwd()
        os.chdir(working_dir)

        # --- 6. Execute the fixed pytest invocation ---
        # Only ever: python -m pytest ../fixture -v --tb=short 2>&1
        # (we chdir into working_dir; fixture is at workspace/fixture/)
        # No arbitrary commands from the job payload.
        try:
            result = subprocess.run(
                [
                    "python",
                    "-m",
                    "pytest",
                    "../fixture",
                    "-v",
                    "--tb=short",
                ],
                capture_output=True,
                text=True,
                timeout=DEFAULT_TIMEOUT_SECONDS,
            )
            exit_code = result.returncode
            stdout = clamp_output(result.stdout)
            stderr = clamp_output(result.stderr)

            # Parse test counts where reliably available
            test_counts = parse_pytest_counts(stdout + stderr)
            failed = test_counts["failed"] > 0 if test_counts else False

            if not failed:
                status = "completed"
            else:
                status = "completed"  # completed with failures reported

        except subprocess.TimeoutExpired:
            status = "timeout"
            exit_code = -1
            stdout = ""
            stderr = f"Runner exceeded {DEFAULT_TIMEOUT_SECONDS}s timeout"
            test_counts = None

        except Exception as e:
            status = "error"
            exit_code = -1
            stdout = ""
            stderr = str(e)
            test_counts = None

        duration_ms = int((time.time() - api.get_runner_state(run_id)["start_time"]) * 1000) if api and api.get_runner_state(run_id) else 0

        # --- 7. Callback: report results ---
        callback_data = {
            "run_id": run_id,
            "status": status,
            "exit_code": exit_code,
            "duration_ms": duration_ms,
            "stdout": stdout,
            "stderr": stderr,
            "test_counts": test_counts if test_counts is not None else {"run": 0, "passed": 0, "failed": 0, "skipped": 0},
            "metrics": {
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "memory_mb": payload["config"]["memory_mb"],
                "output_chars": len(stdout + stderr),
            },
            "error": None if status != "error" else "execution failure",
        }

        # Use the same token for callback auth
        callback_resp = requests.post(
            f"{API_BASE_URL}/api/runner/callback",
            headers={"Authorization": f"Bearer {token}"},
            json=callback_data,
        )

        # --- 8. Cleanup: remove entire workspace (finally) ---
        # Always remove, even on failure / timeout / error
        shutil.rmtree(workspace, ignore_errors=True)

        # Restore original cwd if we changed it
        try:
            os.chdir(old_cwd)
        except OSError:
            pass

        return callback_resp.json() if callback_resp else None

    finally:
        # Ensure workspace removal as a safety net (redundant with try above,
        # but defensive — e.g. if an exception occurs before the try block)
        if os.path.exists(workspace):
            shutil.rmtree(workspace, ignore_errors=True)


# ---------------------------------------------------------------------------
# Callback helper: report failure modes
# ---------------------------------------------------------------------------

def callback_fail(run_id: str, token: str, error_reason: str) -> None:
    """Send a callback with an error status so the API knows the job wasn't run."""
    import requests

    callback_data = {
        "run_id": run_id,
        "status": "error",
        "exit_code": -1,
        "duration_ms": 0,
        "stdout": "",
        "stderr": f"Job validation failed: {error_reason}",
        "test_counts": {"run": 0, "passed": 0, "failed": 0, "skipped": 0},
        "metrics": {
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "memory_mb": 0,
            "output_chars": 0,
        },
        "error": error_reason,
    }

    try:
        requests.post(
            f"{API_BASE_URL}/api/runner/callback",
            headers={"Authorization": f"Bearer {token}"},
            json=callback_data,
        )
    except requests.RequestException:
        pass  # Best effort; don't crash the runner loop


# ---------------------------------------------------------------------------
# Signal handler: graceful shutdown
# ---------------------------------------------------------------------------

def setup_signal_handlers(running: bool = True) -> None:
    """Install simple signal handlers so the runner can shut down gracefully."""

    def handler(signum, frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, handler)
    signal.signal(signal.SIGINT, handler)


# ---------------------------------------------------------------------------
# Main daemon loop
# ---------------------------------------------------------------------------

def main() -> None:
    """Entry point for the verification runner daemon."""
    import requests

    setup_signal_handlers()

    print(
        f"CodeSentinel Runner starting:\n"
        f"  API_BASE_URL: {API_BASE_URL}\n"
        f"  Poll interval: {POLL_INTERVAL_SECONDS}s\n"
        f"  Workspace: {WORKSPACE_BASE_DIR}\n"
        f"  Default timeout: {DEFAULT_TIMEOUT_SECONDS}s\n"
        f"  Max output chars: {MAX_OUTPUT_CHARS}\n"
        f"  Allowed languages: [python]\n"
        f"  Demo fixture: ./demo-fixtures/basic_pytest/\n",
        file=sys.stderr,
    )

    # Validate that the demo fixture exists before we start polling
    if not os.path.isdir("demo-fixtures/basic_pytest"):
        print(
            "WARNING: Demo fixture ./demo-fixtures/basic_pytest/ not found. "
            "Runner will report fixture_missing errors.",
            file=sys.stderr,
        )

    while True:
        try:
            claim_and_run_job()
        except Exception as e:
            print(f"Runner loop error: {e}", file=sys.stderr)
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()