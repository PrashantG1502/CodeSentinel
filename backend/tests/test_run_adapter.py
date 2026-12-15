"""Unit tests for the isolated run-result-to-FailureAnalysisRequest adapter."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from codesentinel_contracts import (
    Finding,
    FindingSeverity,
    JobStatus,
    RunResultsResponse,
    RunStatusResponse,
    TestCheck,
    TestOutcome,
)

from app.db.models import RunResult, VerificationRun
from failure_analysis import (
    FailureAnalysisRequest,
    FailureAnalysisService,
    GeminiConfig,
    InsufficientDiagnosticEvidenceError,
    RequestValidationError,
    RunAdapterError,
    RunIneligibleError,
    build_failure_analysis_request,
)

COMMIT_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
T0 = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 15, 12, 1, 0, tzinfo=timezone.utc)


def _make_orm_run(
    *,
    job_status: str = "completed",
    test_outcome: str = "failed",
    error_code: str | None = None,
    error_message: str | None = None,
) -> VerificationRun:
    return VerificationRun(
        id=uuid4(),
        repo_url="https://github.com/example-org/codesentinel-demo",
        commit_sha=COMMIT_SHA,
        branch="main",
        checks_requested=["pytest", "ruff"],
        timeout_seconds=60,
        request_fingerprint="0" * 64,
        job_status=job_status,
        test_outcome=test_outcome,
        error_code=error_code,
        error_message=error_message,
        created_at=T0,
        updated_at=T1,
    )


def _make_orm_result(
    run: VerificationRun,
    *,
    summary: str | None = None,
    checks: list[dict] | None = None,
    findings: list[dict] | None = None,
    logs_excerpt: str | None = None,
) -> RunResult:
    return RunResult(
        id=uuid4(),
        run_id=run.id,
        runner_id="runner-local-1",
        commit_sha=run.commit_sha,
        job_status=run.job_status,
        test_outcome=run.test_outcome,
        summary=summary,
        checks=checks or [],
        findings=findings or [],
        logs_excerpt=logs_excerpt,
        logs_truncated=False,
        submission_digest="1" * 64,
        started_at=T0,
        completed_at=T1,
        received_at=T1,
        created_at=T1,
        updated_at=T1,
    )


def test_failed_run_with_failed_check_using_orm_models() -> None:
    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(
        run,
        summary="1 of 2 checks failed.",
        checks=[
            {"name": "ruff", "outcome": "passed", "duration_ms": 100, "message": "OK"},
            {
                "name": "pytest",
                "outcome": "failed",
                "duration_ms": 850,
                "message": "1 test failed in tests/test_auth.py",
            },
        ],
        logs_excerpt="FAILED tests/test_auth.py::test_expiry - AssertionError: 200 != 401",
    )

    req = build_failure_analysis_request(run, result)

    assert isinstance(req, FailureAnalysisRequest)
    assert req.run_id == str(run.id)
    assert req.test_name == "check: pytest"
    assert "pytest (failed): 1 test failed in tests/test_auth.py" in req.failure_message
    assert "1 of 2 checks failed." in req.failure_message
    assert "AssertionError: 200 != 401" in req.logs
    assert req.code_snippet == ""
    assert req.file_path is None
    assert req.exit_code is None


def test_error_run_with_error_message_and_timeout() -> None:
    run = _make_orm_run(
        job_status="failed",
        test_outcome="error",
        error_code="SANDBOX_UNAVAILABLE",
        error_message="Docker daemon is not running.",
    )
    result = _make_orm_result(
        run,
        summary="Docker daemon is not running.",
        logs_excerpt=None,
    )

    req = build_failure_analysis_request(run, result)

    assert req.run_id == str(run.id)
    assert req.test_name == "run_error: SANDBOX_UNAVAILABLE"
    assert "SANDBOX_UNAVAILABLE: Docker daemon is not running." in req.failure_message
    assert req.logs == ""

    timed_out_run = _make_orm_run(
        job_status="timed_out",
        test_outcome="not_run",
        error_code="EXECUTION_TIMEOUT",
        error_message="Execution exceeded 60s limit.",
    )
    req_timeout = build_failure_analysis_request(timed_out_run)
    assert req_timeout.test_name == "run_error: EXECUTION_TIMEOUT"
    assert "Execution exceeded 60s limit." in req_timeout.failure_message


def test_logs_only_fallback_test_name_distinguishes_run_status_metadata() -> None:
    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(run, logs_excerpt="Traceback: AssertionError")

    req = build_failure_analysis_request(run, result)
    assert req.test_name == "run_status: completed"
    assert req.logs == "Traceback: AssertionError"


def test_failed_run_with_findings_line_context_and_isolation() -> None:
    run_id = uuid4()
    finding_low_id = uuid4()
    finding_high_id = uuid4()

    run_status = RunStatusResponse(
        run_id=run_id,
        repo_url="https://github.com/example-org/repo",
        commit_sha=COMMIT_SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        created_at=T0,
        updated_at=T1,
    )
    run_results = RunResultsResponse(
        run_id=run_id,
        commit_sha=COMMIT_SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        summary="Security and test failures found.",
        checks=[
            TestCheck(
                name="pytest",
                outcome=TestOutcome.FAILED,
                duration_ms=420,
                message="Assertion failed",
            )
        ],
        findings=[
            Finding(
                finding_id=finding_low_id,
                rule_id="ruff/F401",
                severity=FindingSeverity.LOW,
                title="Unused import",
                message="Module 'os' imported but unused.",
                file_path="src/utils.py",
                line=1,
                snippet=None,
            ),
            Finding(
                finding_id=finding_high_id,
                rule_id="pytest/assertion-failure",
                severity=FindingSeverity.HIGH,
                title="Expired token check failed",
                message="Expected 401 status code when token is expired, got 200.",
                file_path="tests/test_auth.py",
                line=28,
                snippet="assert response.status_code == 401",
            ),
        ],
        logs_excerpt="FAILED tests/test_auth.py::test_rejects_expired_token",
        started_at=T0,
        completed_at=T1,
    )

    # Default selection prefers highest-severity finding and includes line context.
    req = build_failure_analysis_request(run_status, run_results, language=" python ")
    assert req.run_id == str(run_id)
    assert req.test_name == "finding: Expired token check failed"
    assert req.file_path == "tests/test_auth.py"
    assert req.code_snippet == "assert response.status_code == 401"
    assert req.language == "python"
    assert "(tests/test_auth.py:28)" in req.failure_message
    assert "pytest (failed): Assertion failed" in req.failure_message

    # Explicit finding_id isolates only that finding: no snippet/location/message bleed.
    req_specific = build_failure_analysis_request(
        run_status, run_results, finding_id=finding_low_id
    )
    assert req_specific.test_name == "finding: Unused import"
    assert req_specific.file_path == "src/utils.py"
    assert req_specific.code_snippet == ""
    assert "(src/utils.py:1)" in req_specific.failure_message
    assert "tests/test_auth.py" not in req_specific.failure_message
    assert "Expected 401" not in req_specific.failure_message
    assert "Assertion failed" not in req_specific.failure_message

    with pytest.raises(RunAdapterError) as exc_info:
        build_failure_analysis_request(run_status, run_results, finding_id=uuid4())
    assert exc_info.value.code == "FINDING_NOT_FOUND"


@pytest.mark.parametrize("bad_finding_id", ["", "   ", 123, True, "id\x00bad"])
def test_invalid_finding_id_rejected_and_never_matches_none(bad_finding_id: object) -> None:
    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(
        run,
        findings=[
            {
                "rule_id": "ruff/F401",
                "severity": "low",
                "title": "Unidentified finding",
                "message": "No finding_id present",
                "file_path": "src/a.py",
                "snippet": "import os",
            }
        ],
    )

    with pytest.raises(RunAdapterError) as exc_info:
        build_failure_analysis_request(run, result, finding_id=bad_finding_id)  # type: ignore[arg-type]
    assert exc_info.value.code == "INVALID_INPUT"
    assert isinstance(exc_info.value, RequestValidationError)


def test_failed_run_without_run_result() -> None:
    run = _make_orm_run(
        job_status="failed",
        test_outcome="error",
        error_code="GIT_CLONE_FAILED",
        error_message="Repository checkout failed at pinned commit SHA.",
    )

    req = build_failure_analysis_request(run, None)

    assert req.run_id == str(run.id)
    assert req.test_name == "run_error: GIT_CLONE_FAILED"
    assert "Repository checkout failed at pinned commit SHA." in req.failure_message
    assert req.logs == ""
    assert req.code_snippet == ""


def test_run_result_matching_and_conflicting_ids_and_statuses() -> None:
    run_id = uuid4()
    other_id = uuid4()

    run_dict = {
        "id": str(run_id),
        "job_status": "completed",
        "test_outcome": "failed",
    }
    # Partial RunResult without job_status/test_outcome matches when IDs align.
    partial_result = {
        "run_id": str(run_id),
        "logs_excerpt": "AssertionError: partial result match",
    }
    req = build_failure_analysis_request(run_dict, partial_result)
    assert req.run_id == str(run_id)
    assert req.logs == "AssertionError: partial result match"

    # Mismatched run IDs rejected.
    with pytest.raises(RunAdapterError) as exc_id:
        build_failure_analysis_request(
            run_dict,
            {
                "run_id": str(other_id),
                "job_status": "completed",
                "test_outcome": "failed",
                "logs_excerpt": "trace",
            },
        )
    assert exc_id.value.code == "RUN_RESULT_MISMATCH"

    # Conflicting job_status rejected.
    with pytest.raises(RunAdapterError) as exc_job:
        build_failure_analysis_request(
            run_dict,
            {
                "run_id": str(run_id),
                "job_status": "failed",
                "test_outcome": "failed",
                "logs_excerpt": "trace",
            },
        )
    assert exc_job.value.code == "RUN_RESULT_MISMATCH"

    # Conflicting test_outcome rejected.
    with pytest.raises(RunAdapterError) as exc_outcome:
        build_failure_analysis_request(
            run_dict,
            {
                "run_id": str(run_id),
                "job_status": "completed",
                "test_outcome": "passed",
                "logs_excerpt": "trace",
            },
        )
    assert exc_outcome.value.code == "RUN_RESULT_MISMATCH"


def test_run_result_error_fields_not_assumed_on_run_result() -> None:
    run = {
        "id": str(uuid4()),
        "job_status": "failed",
        "test_outcome": "error",
    }
    # Even if a dict caller puts error_message on run_result instead of VerificationRun,
    # the adapter does not read VerificationRun-only fields from RunResult.
    result_with_foreign_fields = {
        "run_id": run["id"],
        "error_code": "FOREIGN_CODE",
        "error_message": "Foreign message",
    }
    with pytest.raises(InsufficientDiagnosticEvidenceError):
        build_failure_analysis_request(run, result_with_foreign_fields)


@pytest.mark.parametrize("bad_id", [None, "", "   ", 123, "run\x00bad"])
def test_missing_or_invalid_run_id_rejected(bad_id: object) -> None:
    run = {
        "id": bad_id,
        "job_status": "failed",
        "test_outcome": "error",
        "error_message": "Clone failed",
    }
    with pytest.raises(RunAdapterError) as exc_info:
        build_failure_analysis_request(run)
    assert exc_info.value.code == "INVALID_RUN_ID"
    assert isinstance(exc_info.value, RequestValidationError)


@pytest.mark.parametrize(
    "bad_checks,bad_findings",
    [
        ("not-a-list", []),
        ({"pytest": "failed"}, []),
        ([None], []),
        ([42], []),
        ([{"name": "pytest", "outcome": 123}], []),
        ([], "not-a-list"),
        ([], {"rule_id": "x"}),
        ([], [None]),
        ([], [42]),
        ([], [{"rule_id": "ruff/F401", "line": "ten"}]),
        ([], [{"rule_id": "ruff/F401", "line": True}]),
        ([], [{"rule_id": "ruff/F401", "line": 0}]),
    ],
)
def test_malformed_checks_and_findings_rejected(
    bad_checks: object, bad_findings: object
) -> None:
    run = {
        "id": str(uuid4()),
        "job_status": "completed",
        "test_outcome": "failed",
    }
    result = {
        "run_id": run["id"],
        "checks": bad_checks,
        "findings": bad_findings,
        "logs_excerpt": "Some logs",
    }
    with pytest.raises(RunAdapterError) as exc_info:
        build_failure_analysis_request(run, result)
    assert exc_info.value.code == "MALFORMED_RESULT_DATA"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"language": 123},
        {"language": "py\x00thon"},
        {"code_diff": 456},
        {"code_diff": ["not", "a", "str"]},
    ],
)
def test_invalid_language_and_code_diff_raise_structured_errors(kwargs: dict) -> None:
    run = _make_orm_run(
        job_status="failed",
        test_outcome="error",
        error_message="Boom",
    )
    with pytest.raises(RunAdapterError) as exc_info:
        build_failure_analysis_request(run, **kwargs)
    assert exc_info.value.code == "INVALID_INPUT"
    assert isinstance(exc_info.value, RequestValidationError)
    assert exc_info.value.to_dict()["code"] == "INVALID_INPUT"


@pytest.mark.parametrize(
    "job_status,test_outcome",
    [
        ("completed", "passed"),
        ("queued", "not_run"),
        ("claimed", "not_run"),
        ("running", "not_run"),
        ("cancelled", "not_run"),
        ("cancelled", "failed"),
        ("completed", "not_run"),
    ],
)
def test_ineligible_runs_rejected(job_status: str, test_outcome: str) -> None:
    run = _make_orm_run(
        job_status=job_status,
        test_outcome=test_outcome,
        error_message="Some message",
    )
    result = _make_orm_result(run, logs_excerpt="Some log")

    with pytest.raises(RunIneligibleError) as exc_info:
        build_failure_analysis_request(run, result)
    assert exc_info.value.code == "RUN_NOT_ELIGIBLE"


@pytest.mark.parametrize("outcome", ["failed", "error", "unverified"])
def test_eligible_failure_and_unverified_outcomes_accepted(outcome: str) -> None:
    run = _make_orm_run(job_status="completed", test_outcome=outcome)
    result = _make_orm_result(
        run,
        checks=[{"name": "pytest", "outcome": outcome, "message": f"Outcome was {outcome}"}],
    )
    req = build_failure_analysis_request(run, result)
    assert req.test_name == "check: pytest"
    assert f"pytest ({outcome}): Outcome was {outcome}" in req.failure_message


def test_passed_result_rejected_even_if_findings_present() -> None:
    run = _make_orm_run(job_status="completed", test_outcome="passed")
    result = _make_orm_result(
        run,
        findings=[
            {
                "rule_id": "ruff/F401",
                "severity": "low",
                "title": "Unused import",
                "message": "Unused import os",
                "file_path": "src/a.py",
                "snippet": "import os",
            }
        ],
        logs_excerpt="12 passed",
    )

    with pytest.raises(RunIneligibleError) as exc_info:
        build_failure_analysis_request(run, result)
    assert exc_info.value.code == "RUN_NOT_ELIGIBLE"


def test_insufficient_evidence_returns_structured_validation_error() -> None:
    bare_run = _make_orm_run(
        job_status="failed",
        test_outcome="error",
        error_code="EXECUTION_ERROR",
        error_message=None,
    )
    with pytest.raises(InsufficientDiagnosticEvidenceError) as exc1:
        build_failure_analysis_request(bare_run, None)
    assert exc1.value.code == "INSUFFICIENT_DIAGNOSTIC_EVIDENCE"
    assert exc1.value.to_dict()["code"] == "INSUFFICIENT_DIAGNOSTIC_EVIDENCE"

    run_empty_result = _make_orm_run(job_status="completed", test_outcome="failed")
    empty_result = _make_orm_result(
        run_empty_result,
        summary=None,
        checks=[{"name": "pytest", "outcome": "failed", "message": None}],
        findings=[],
        logs_excerpt="   ",
    )
    with pytest.raises(InsufficientDiagnosticEvidenceError) as exc2:
        build_failure_analysis_request(run_empty_result, empty_result)
    assert exc2.value.code == "INSUFFICIENT_DIAGNOSTIC_EVIDENCE"


def test_missing_logs_succeeds_when_other_diagnostic_evidence_exists() -> None:
    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(
        run,
        checks=[
            {
                "name": "pytest",
                "outcome": "failed",
                "message": "AssertionError in test_login",
            }
        ],
        logs_excerpt=None,
    )

    req = build_failure_analysis_request(run, result)
    assert req.logs == ""
    assert "AssertionError in test_login" in req.failure_message


def test_multiple_failed_checks_and_duplicate_messages_deduplicated() -> None:
    run = _make_orm_run(
        job_status="completed",
        test_outcome="failed",
        error_message="2 checks failed",
    )
    result = _make_orm_result(
        run,
        summary="2 checks failed",
        checks=[
            {"name": "ruff", "outcome": "failed", "message": "F401 unused import"},
            {"name": "mypy", "outcome": "error", "message": "Incompatible return type"},
            {"name": "pytest", "outcome": "failed", "message": "2 tests failed"},
            {"name": "bandit", "outcome": "failed", "message": "B307 eval() detected"},
        ],
        findings=[
            {
                "rule_id": "ruff/F401",
                "severity": "medium",
                "message": "Duplicate message",
                "file_path": "src/a.py",
                "line": 4,
            },
            {
                "rule_id": "ruff/F401",
                "severity": "medium",
                "message": "Duplicate message",
                "file_path": "src/a.py",
                "line": 4,
            },
        ],
        logs_excerpt="Combined check logs",
    )

    req = build_failure_analysis_request(run, result)

    assert req.test_name == "finding: ruff/F401"
    lines = req.failure_message.splitlines()
    assert lines.count("2 checks failed") == 1
    assert lines.count("[ruff/F401] src/a.py:4: Duplicate message") == 1
    assert "ruff (failed): F401 unused import" in req.failure_message
    assert "mypy (error): Incompatible return type" in req.failure_message
    assert "pytest (failed): 2 tests failed" in req.failure_message
    assert "bandit (failed): B307 eval() detected" in req.failure_message


def test_multiple_failed_checks_without_findings_formats_check_summary() -> None:
    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(
        run,
        checks=[
            {"name": "ruff", "outcome": "failed", "message": "F401"},
            {"name": "mypy", "outcome": "error", "message": "type error"},
            {"name": "pytest", "outcome": "failed", "message": "1 failed"},
            {"name": "bandit", "outcome": "failed", "message": "B307"},
        ],
    )
    req = build_failure_analysis_request(run, result)
    assert req.test_name == "check: ruff, mypy, pytest (+1 more)"


def test_adapter_output_feeds_failure_analysis_service_with_mocked_client() -> None:
    class _StubClient:
        def generate_analysis(self, user_prompt: str) -> str:
            assert "AssertionError: 200 != 401" in user_prompt
            return (
                '{"summary": "Auth check returned 200 instead of 401.",'
                '"observed_evidence": [{"fact": "200 != 401", "source": "logs"}],'
                '"likely_cause": "Hypothesis: expired token check is skipped.",'
                '"alternative_causes": [],'
                '"confidence": "medium",'
                '"suggested_fix": null,'
                '"limitations": ["Limited log excerpt."]}'
            )

    run = _make_orm_run(job_status="completed", test_outcome="failed")
    result = _make_orm_result(
        run,
        checks=[{"name": "pytest", "outcome": "failed", "message": "1 test failed"}],
        logs_excerpt="AssertionError: 200 != 401",
    )

    req = build_failure_analysis_request(run, result)
    resp = FailureAnalysisService(
        config=GeminiConfig(api_key="AIzaAdapterStubTestKey1234567890"),
        client=_StubClient(),
    ).analyze(req)

    assert resp.status == "ok"
    assert resp.run_id == str(run.id)
    assert resp.confidence == "medium"
