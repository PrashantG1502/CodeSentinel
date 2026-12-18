"""Regression tests for deterministic runner findings extraction and worker submission."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from codesentinel_contracts import FindingSeverity
from codesentinel_contracts.limits import MAX_FINDINGS_PER_RUN

from codesentinel_runner.api_client import RunnerApiClient
from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.findings_parser import extract_findings_from_results
from codesentinel_runner.sandbox import DockerSandboxExecutor, SandboxExecutionResult
from codesentinel_runner.worker import RunnerWorker
from codesentinel_runner.workspace import GitWorkspaceManager

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def _res(
    check_name: str,
    logs: str,
    *,
    exit_code: int | None = 1,
    timed_out: bool = False,
    cancelled: bool = False,
) -> SandboxExecutionResult:
    return SandboxExecutionResult(
        check_name=check_name,
        exit_code=exit_code,
        duration_ms=42,
        logs_excerpt=logs,
        logs_truncated=False,
        timed_out=timed_out,
        cancelled=cancelled,
    )


def test_extract_ruff_text_and_json() -> None:
    text_logs = (
        "/workspace/src/app.py:12:5: F401 `os` imported but unused\n"
        "./src/auth.py:44:1: S105 Possible hardcoded password\n"
        "/workspace/src/app.py:12:5: F401 `os` imported but unused\n"
    )
    findings = extract_findings_from_results([_res("ruff", text_logs)])
    assert len(findings) == 2
    assert findings[0].rule_id == "F401"
    assert findings[0].file_path == "src/app.py"
    assert findings[0].line == 12
    assert findings[0].column == 5
    assert findings[0].severity is FindingSeverity.MEDIUM

    assert findings[1].rule_id == "S105"
    assert findings[1].file_path == "src/auth.py"
    assert findings[1].severity is FindingSeverity.HIGH

    json_logs = json.dumps(
        [
            {
                "code": "E711",
                "message": "Comparison to `None` should be `cond is None`",
                "filename": "/workspace/pkg/mod.py",
                "location": {"row": 9, "column": 8},
            }
        ]
    )
    json_findings = extract_findings_from_results([_res("ruff", json_logs)])
    assert len(json_findings) == 1
    assert json_findings[0].rule_id == "E711"
    assert json_findings[0].file_path == "pkg/mod.py"
    assert json_findings[0].line == 9
    assert json_findings[0].column == 8
    assert json_findings[0].severity is FindingSeverity.LOW


def test_extract_pytest_tsc_and_go_test_findings() -> None:
    pytest_logs = (
        "tests/test_math.py:18: AssertionError: assert 1 == 2\n"
        "FAILED tests/test_math.py::test_add - AssertionError: assert 1 == 2\n"
    )
    tsc_logs = "src/api.ts(22,14): error TS2322: Type 'string' is not assignable to type 'number'.\n"
    go_logs = "    pkg/calc_test.go:31: expected 4, got 5\n"

    findings = extract_findings_from_results(
        [
            _res("pytest", pytest_logs),
            _res("tsc", tsc_logs),
            _res("go_test", go_logs),
        ]
    )
    assert len(findings) == 3
    assert findings[0].rule_id == "pytest.test-failure"
    assert findings[0].file_path == "tests/test_math.py"
    assert findings[0].line == 18

    assert findings[1].rule_id == "TS2322"
    assert findings[1].file_path == "src/api.ts"
    assert findings[1].line == 22
    assert findings[1].column == 14

    assert findings[2].rule_id == "go_test.failure"
    assert findings[2].file_path == "pkg/calc_test.go"
    assert findings[2].line == 31


def test_no_fabrication_and_bounds() -> None:
    # Passing check or arbitrary logs must produce []
    assert extract_findings_from_results([_res("ruff", "src/a.py:1:1: F401 unused", exit_code=0)]) == []
    assert extract_findings_from_results([_res("pytest", "random unstructured output")]) == []
    assert extract_findings_from_results([_res("ruff", "src/a.py:1:1: F401 unused", timed_out=True)]) == []

    # Bound to MAX_FINDINGS_PER_RUN
    many_lines = "\n".join(f"src/f{i}.py:{i + 1}:1: F401 unused" for i in range(MAX_FINDINGS_PER_RUN + 25))
    bounded = extract_findings_from_results([_res("ruff", many_lines)])
    assert len(bounded) == MAX_FINDINGS_PER_RUN


def test_worker_submits_extracted_findings_and_matching_count(tmp_path: Path) -> None:
    run_id = str(uuid4())
    submitted: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/runner/claim":
            now = datetime.now(timezone.utc)
            return httpx.Response(
                200,
                json={
                    "claimed": True,
                    "run": {
                        "run_id": run_id,
                        "repo_url": "https://github.com/example-org/repo",
                        "commit_sha": SHA,
                        "branch": "main",
                        "checks_requested": ["ruff", "pytest"],
                        "timeout_seconds": 30,
                        "claimed_at": now.isoformat(),
                        "lease_expires_at": (now + timedelta(seconds=60)).isoformat(),
                    },
                },
            )
        if path.endswith("/source-auth"):
            return httpx.Response(200, json={"authenticated": False})
        if path.endswith("/heartbeat"):
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": "running",
                    "cancel_requested": False,
                },
            )
        if path.endswith("/results"):
            body = json.loads(request.content.decode("utf-8"))
            submitted.append(body)
            return httpx.Response(
                200,
                json={
                    "run_id": run_id,
                    "commit_sha": SHA,
                    "job_status": body["job_status"],
                    "test_outcome": body["test_outcome"],
                    "accepted": True,
                    "duplicate": False,
                    "received_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        raise AssertionError(path)

    settings = RunnerSettings(
        RUNNER_API_BASE_URL="http://localhost:8000",
        RUNNER_AUTH_TOKEN="test-runner-token-1234567890",
        RUNNER_ID="test-runner-findings",
        RUNNER_WORKDIR=tmp_path / "work",
        RUNNER_POLL_INTERVAL_SECONDS=0.5,
        RUNNER_HEARTBEAT_INTERVAL_SECONDS=1.0,
        RUNNER_TIMEOUT_SECONDS=30,
        _env_file=None,
    )
    settings.workdir.mkdir(parents=True, exist_ok=True)
    api_client = RunnerApiClient(settings, transport=httpx.MockTransport(handler))

    class FakeWorkspace(GitWorkspaceManager):
        def clone_and_checkout(self, *, repo_url, commit_sha, repo_dir, empty_hooks_dir, git_auth=None) -> str:
            repo_dir.mkdir(parents=True, exist_ok=True)
            (repo_dir / "app.py").write_text("import os\n", encoding="utf-8")
            return commit_sha

    class FakeSandbox(DockerSandboxExecutor):
        def execute_check(self, **kwargs) -> SandboxExecutionResult:
            spec = kwargs["check"]
            if spec.name == "ruff":
                return _res("ruff", "/workspace/app.py:1:8: F401 `os` imported but unused", exit_code=1)
            return _res(
                "pytest",
                "tests/test_app.py:4: AssertionError\nFAILED tests/test_app.py::test_ok - AssertionError",
                exit_code=1,
            )

    worker = RunnerWorker(
        settings,
        api_client=api_client,
        workspace_manager=FakeWorkspace(settings.workdir),
        sandbox_executor=FakeSandbox(settings),
    )
    assert worker.run_once() is True
    worker.close()

    assert len(submitted) == 1
    payload = submitted[0]
    assert len(payload["findings"]) == 2
    assert payload["metrics"]["findings_count"] == len(payload["findings"]) == 2
    assert {f["rule_id"] for f in payload["findings"]} == {"F401", "pytest.test-failure"}
