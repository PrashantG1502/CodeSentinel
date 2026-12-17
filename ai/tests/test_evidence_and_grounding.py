"""Tests for deterministic evidence extraction and anti-fabrication grounding."""

from __future__ import annotations

import json
from uuid import uuid4

from codesentinel_contracts import (
    Finding,
    FindingSeverity,
    JobStatus,
    RunResultsResponse,
    TestCheck,
    TestOutcome,
)

from codesentinel_ai import AiProvider, AiSettings, ResultsAnalyzer
from codesentinel_ai.evidence import build_grounded_context

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


class _StubProvider(AiProvider):
    def __init__(self, raw_json: str) -> None:
        self._raw = raw_json

    @property
    def provider_name(self) -> str:
        return "stub"

    @property
    def model_name(self) -> str:
        return "stub-1"

    def generate_findings_json(self, **_kwargs) -> str:
        return self._raw


def test_evidence_extractor_collects_paths_lines_and_ignores_system_paths() -> None:
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[
            TestCheck(
                name="pytest",
                outcome=TestOutcome.FAILED,
                message="1 test failed in tests/test_auth.py::test_expired",
            )
        ],
        logs_excerpt=(
            '  File "/usr/lib/python3.12/unittest.py", line 99, in run\n'
            '  File "/workspace/src/auth/tokens.py", line 42, in verify\n'
            "    raise ValueError('token expired')\n"
            "FAILED tests/test_auth.py::test_expired - ValueError: token expired\n"
            "src/utils/helper.py:12:5: E501 line too long"
        ),
    )

    ctx = build_grounded_context(results)
    assert "src/auth/tokens.py" in ctx.observed_paths
    assert "tests/test_auth.py" in ctx.observed_paths
    assert "src/utils/helper.py" in ctx.observed_paths
    assert "/usr/lib/python3.12/unittest.py" not in ctx.observed_paths
    assert 42 in ctx.observed_lines_by_path["src/auth/tokens.py"]
    assert 12 in ctx.observed_lines_by_path["src/utils/helper.py"]
    assert len(ctx.verified_facts) >= 3


def test_analyzer_rejects_hallucinated_paths_and_fabricated_evidence() -> None:
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt=(
            '  File "src/auth/tokens.py", line 42, in verify\n'
            "    assert exp > now\n"
            "FAILED tests/test_auth.py::test_expired - AssertionError: assert 100 > 200"
        ),
    )

    stub_output = json.dumps(
        {
            "summary": "Token expiration assertion failed in tokens.py.",
            "findings": [
                {
                    # Grounded finding (real path, real line, real verbatim evidence)
                    "rule_id": "expired-token-check",
                    "severity": "high",
                    "title": "Token expiration comparison failed",
                    "description": "The expiration assertion failed during test_expired.",
                    "file_path": "src/auth/tokens.py",
                    "line": 42,
                    "column": None,
                    "evidence": "assert exp > now",
                    "suggestion": "Compare token exp against UTC epoch seconds.",
                    "category": "auth",
                },
                {
                    # Hallucinated file path NOT in logs
                    "rule_id": "fake-path",
                    "severity": "critical",
                    "title": "Imaginary SQL injection",
                    "description": "Fabricated issue.",
                    "file_path": "src/db/imaginary.py",
                    "line": 10,
                    "column": None,
                    "evidence": "assert exp > now",
                    "suggestion": "Ignore",
                },
                {
                    # Fabricated evidence quote NOT in logs
                    "rule_id": "fake-evidence",
                    "severity": "medium",
                    "title": "Fabricated quote",
                    "description": "Made up log line.",
                    "file_path": "src/auth/tokens.py",
                    "line": 42,
                    "column": None,
                    "evidence": "ZeroDivisionError: division by zero",
                    "suggestion": "Ignore",
                },
            ],
        }
    )

    analyzer = ResultsAnalyzer(AiSettings(), provider=_StubProvider(stub_output))
    report = analyzer.analyze(results)

    assert report.analysis_status == "completed"
    assert report.rejected_ungrounded_count == 2
    assert len(report.findings) == 1

    finding = Finding.model_validate(report.findings[0])
    assert finding.severity is FindingSeverity.HIGH
    assert finding.file_path == "src/auth/tokens.py"
    assert finding.line == 42
    assert finding.message.startswith("Verified fact:")
    assert finding.snippet == "assert exp > now"
    assert finding.suggestion is not None
    assert finding.suggestion.startswith("[AI Suggestion]")


def test_rejects_trivial_and_wrong_file_evidence() -> None:
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt=(
            '  File "src/auth/tokens.py", line 42, in verify\n'
            "    assert exp > now\n"
            "FAILED tests/test_auth.py::test_expired - AssertionError: assert 100 > 200"
        ),
    )

    stub_output = json.dumps(
        {
            "summary": "Mixed grounding test.",
            "findings": [
                {
                    # Single-character trivial evidence
                    "rule_id": "single-char",
                    "severity": "low",
                    "title": "Single char bypass",
                    "description": "Should be rejected.",
                    "file_path": "src/auth/tokens.py",
                    "evidence": "e",
                    "suggestion": "Ignore",
                },
                {
                    # Short generic word
                    "rule_id": "generic-word",
                    "severity": "low",
                    "title": "Generic error word",
                    "description": "Should be rejected.",
                    "file_path": "tests/test_auth.py",
                    "evidence": "error",
                    "suggestion": "Ignore",
                },
                {
                    # Generic word "verify" exists verbatim in logs_excerpt, yet lacks meaningful evidence
                    "rule_id": "generic-present-word",
                    "severity": "low",
                    "title": "Generic log word",
                    "description": "Should be rejected even though 'verify' appears in the file traceback.",
                    "file_path": "src/auth/tokens.py",
                    "evidence": "verify",
                    "suggestion": "Ignore",
                },
                {
                    # Valid quote from src/auth/tokens.py wrongly attributed to tests/test_auth.py
                    "rule_id": "wrong-file",
                    "severity": "medium",
                    "title": "Cross-file misattribution",
                    "description": "Evidence belongs to tokens.py, not test_auth.py.",
                    "file_path": "tests/test_auth.py",
                    "evidence": "assert exp > now",
                    "suggestion": "Ignore",
                },
            ],
        }
    )

    report = ResultsAnalyzer(AiSettings(), provider=_StubProvider(stub_output)).analyze(
        results
    )
    assert report.analysis_status == "completed"
    assert report.findings == []
    assert report.rejected_ungrounded_count == 4


def test_windows_paths_dotted_pytest_ids_and_summary_fallback() -> None:
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        summary="Failure traced to src\\core\\runner.py:19: RuntimeError",
        checks=[
            TestCheck(
                name="pytest",
                outcome=TestOutcome.FAILED,
                message="FAILED tests\\test_win.py::test_path - ValueError",
            )
        ],
        logs_excerpt=(
            '  File "C:\\Python312\\Lib\\unittest.py", line 10, in run\n'
            '  File "C:\\workspace\\src\\auth\\tokens.py", line 42, in verify\n'
            "    raise ValueError('bad')\n"
            "FAILED tests/test_app.py::test_v1.2 - AssertionError\n"
            "FAILED C:\\workspace\\tests\\test_drive.py::test_v2.0 - RuntimeError\n"
            "src\\utils\\helper.py:12:5: E501 line too long"
        ),
    )

    ctx = build_grounded_context(results)
    assert "src/core/runner.py" in ctx.observed_paths
    assert 19 in ctx.observed_lines_by_path["src/core/runner.py"]
    assert "tests/test_win.py" in ctx.observed_paths
    assert "tests/test_app.py" in ctx.observed_paths
    assert "tests/test_app.py::test_v1.2" not in ctx.observed_paths
    assert "tests/test_drive.py" in ctx.observed_paths
    assert "src/auth/tokens.py" in ctx.observed_paths
    assert 42 in ctx.observed_lines_by_path["src/auth/tokens.py"]
    assert "src/utils/helper.py" in ctx.observed_paths
    assert 12 in ctx.observed_lines_by_path["src/utils/helper.py"]
    assert "C:/Python312/Lib/unittest.py" not in ctx.observed_paths

    # Pathless summary attaches ONLY when a single observed file exists in the run
    single_file_results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        summary="Database timeout during login check",
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt="FAILED tests/test_db.py::test_timeout - TimeoutError",
    )
    single_ctx = build_grounded_context(single_file_results)
    assert single_ctx.observed_paths == {"tests/test_db.py"}
    assert (
        "Database timeout during login check"
        in single_ctx.file_evidence_by_path["tests/test_db.py"]
    )

    multi_file_results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        summary="Database timeout during login check",
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="2 failed")],
        logs_excerpt=(
            "FAILED tests/test_db.py::test_timeout - TimeoutError\n"
            "FAILED tests/test_auth.py::test_login - AssertionError"
        ),
    )
    multi_ctx = build_grounded_context(multi_file_results)
    assert multi_ctx.observed_paths == {"tests/test_db.py", "tests/test_auth.py"}
    assert (
        "Database timeout during login check"
        not in multi_ctx.file_evidence_by_path["tests/test_db.py"]
    )
