"""Tests for allowlisted security scanners, parsers, and fail-closed sandbox behavior."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest
from codesentinel_contracts import FindingSeverity

from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.detector import UnsupportedCheckError, resolve_check_plan
from codesentinel_runner.findings_parser import extract_findings_from_results
from codesentinel_runner.sandbox import (
    DockerSandboxExecutor,
    SandboxExecutionResult,
    SandboxUnavailableError,
)


def test_resolve_check_plan_allows_security_scanners_and_rejects_injection(tmp_path: Path) -> None:
    plan = resolve_check_plan(tmp_path, ["ruff_security", "secret_scan", "npm_audit"])
    assert [spec.name for spec in plan] == ["ruff_security", "secret_scan", "npm_audit"]

    with pytest.raises(UnsupportedCheckError):
        resolve_check_plan(tmp_path, ["ruff_security; rm -rf /"])


def test_parse_ruff_security_json_output() -> None:
    payload = json.dumps(
        [
            {
                "code": "S603",
                "filename": "/workspace/app/exec.py",
                "location": {"row": 14, "column": 5},
                "message": "subprocess call: check for execution of untrusted input",
            }
        ]
    )
    findings = extract_findings_from_results(
        [
            SandboxExecutionResult(
                check_name="ruff_security",
                exit_code=1,
                duration_ms=120,
                logs_excerpt=payload,
                logs_truncated=False,
            )
        ]
    )
    assert len(findings) == 1
    assert findings[0].rule_id == "ruff/S603"
    assert findings[0].severity == FindingSeverity.HIGH
    assert findings[0].category == "security"
    assert findings[0].file_path == "app/exec.py"
    assert findings[0].line == 14


def test_parse_npm_audit_json_and_handle_error_or_malformed() -> None:
    valid_audit = json.dumps(
        {
            "vulnerabilities": {
                "lodash": {
                    "severity": "high",
                    "via": [
                        {
                            "source": 1094511,
                            "title": "Prototype Pollution in lodash",
                            "cwe": ["CWE-1321"],
                        }
                    ],
                    "fixAvailable": True,
                }
            }
        }
    )
    findings = extract_findings_from_results(
        [
            SandboxExecutionResult(
                check_name="npm_audit",
                exit_code=1,
                duration_ms=300,
                logs_excerpt=valid_audit,
                logs_truncated=False,
            )
        ]
    )
    assert len(findings) == 1
    assert findings[0].rule_id == "CWE-1321"
    assert findings[0].severity == FindingSeverity.HIGH
    assert findings[0].category == "security-sca"
    assert findings[0].file_path == "package-lock.json"

    # Error JSON (e.g. offline network failure in --network=none sandbox) and malformed JSON
    for bad in ('{"error": {"code": "ENOTFOUND"}}', "{broken json"):
        empty = extract_findings_from_results(
            [
                SandboxExecutionResult(
                    check_name="npm_audit",
                    exit_code=1,
                    duration_ms=50,
                    logs_excerpt=bad,
                    logs_truncated=False,
                )
            ]
        )
        assert empty == []


def test_parse_secret_scan_redacts_and_ignores_timeout_or_cancelled() -> None:
    payload = json.dumps(
        {
            "scanner": "secret_scan",
            "version": "1.0",
            "findings": [
                {
                    "rule_id": "CS-SEC-GH",
                    "title": "GitHub Token",
                    "file_path": "config/settings.py",
                    "line": 7,
                    "snippet": "TOKEN = '[REDACTED]'",
                }
            ],
        }
    )
    findings = extract_findings_from_results(
        [
            SandboxExecutionResult(
                check_name="secret_scan",
                exit_code=1,
                duration_ms=90,
                logs_excerpt=payload,
                logs_truncated=False,
            ),
            SandboxExecutionResult(
                check_name="ruff_security",
                exit_code=None,
                duration_ms=5000,
                logs_excerpt='[{"code":"S105","filename":"a.py","location":{"row":1},"message":"x"}]',
                logs_truncated=False,
                timed_out=True,
            ),
        ]
    )
    assert len(findings) == 1
    assert findings[0].rule_id == "CS-SEC-GH"
    assert findings[0].severity == FindingSeverity.CRITICAL
    assert findings[0].category == "secret"
    assert "[REDACTED]" in (findings[0].snippet or "")


def test_docker_unavailable_fails_closed_for_security_scan(monkeypatch, tmp_path: Path) -> None:
    settings = RunnerSettings(
        api_base_url="http://127.0.0.1:8000",
        runner_auth_token="test-token",
        runner_id="test-runner",
    )
    executor = DockerSandboxExecutor(settings)

    def _raise_missing(*args, **kwargs):
        raise FileNotFoundError("docker not found")

    monkeypatch.setattr(subprocess, "run", _raise_missing)
    with pytest.raises(SandboxUnavailableError):
        executor.check_docker_available()

    spec = resolve_check_plan(tmp_path, ["ruff_security"])[0]
    cmd = executor.build_docker_command(
        run_id=uuid4(),
        repo_dir=tmp_path,
        check=spec,
        container_name="cs-sec-test",
    )
    assert "--network=none" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--read-only" in cmd
