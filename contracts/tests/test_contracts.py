"""Unit tests for codesentinel_contracts schemas, enums, and validators."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import pytest
from pydantic import ValidationError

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
from codesentinel_contracts.limits import (
    MAX_CHECKS_PER_RUN,
    MAX_CHECKS_REQUESTED,
    MAX_FINDINGS_PER_RUN,
    MAX_LOG_EXCERPT_LENGTH,
    MAX_REPO_URL_LENGTH,
    MAX_TIMEOUT_SECONDS,
    MAX_TITLE_LENGTH,
    MIN_TIMEOUT_SECONDS,
)

VALID_UUID = "550e8400-e29b-41d4-a716-446655440000"
VALID_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
T0 = "2026-12-14T18:00:00Z"
T1 = "2026-12-14T18:00:05Z"
T2 = "2026-12-14T18:01:05Z"


def _base_finding() -> dict:
    return {
        "rule_id": "ruff/F401",
        "severity": "medium",
        "title": "Unused import",
        "message": "Imported module is not used.",
        "file_path": "src/app.py",
        "line": 3,
        "column": 1,
    }


def _base_check() -> dict:
    return {
        "name": "pytest",
        "outcome": "passed",
        "duration_ms": 250,
        "message": "10 passed",
    }


def test_enum_values_match_contract() -> None:
    assert [s.value for s in JobStatus] == [
        "queued",
        "claimed",
        "running",
        "completed",
        "failed",
        "cancelled",
        "timed_out",
    ]
    assert [o.value for o in TestOutcome] == [
        "passed",
        "failed",
        "error",
        "not_run",
        "unverified",
    ]
    assert [sev.value for sev in FindingSeverity] == [
        "info",
        "low",
        "medium",
        "high",
        "critical",
    ]


def test_valid_run_lifecycle_and_runner_payloads() -> None:
    create_req = RunCreateRequest(
        repo_url="https://github.com/example-org/repo",
        commit_sha=VALID_SHA.upper(),
        branch="main",
        checks_requested=["pytest", "ruff"],
        timeout_seconds=60,
        workspace_id=VALID_UUID,
        idempotency_key="req-001",
    )
    assert create_req.commit_sha == VALID_SHA
    assert create_req.workspace_id == UUID(VALID_UUID)

    create_resp = RunCreateResponse(
        run_id=VALID_UUID,
        commit_sha=VALID_SHA,
        job_status=JobStatus.QUEUED,
        test_outcome=TestOutcome.NOT_RUN,
        created_at=T0,
    )
    assert create_resp.job_status is JobStatus.QUEUED

    status_resp = RunStatusResponse(
        run_id=VALID_UUID,
        repo_url="https://github.com/example-org/repo",
        commit_sha=VALID_SHA,
        job_status=JobStatus.RUNNING,
        test_outcome=TestOutcome.NOT_RUN,
        runner_id="runner-01",
        created_at=T0,
        claimed_at=T0,
        started_at=T1,
        last_heartbeat_at=T1,
        updated_at=T1,
    )
    assert status_resp.runner_id == "runner-01"

    cancel_resp = RunCancelResponse(
        run_id=VALID_UUID,
        commit_sha=VALID_SHA,
        job_status=JobStatus.CANCELLED,
        test_outcome=TestOutcome.NOT_RUN,
        cancelled_at=T1,
    )
    assert cancel_resp.job_status is JobStatus.CANCELLED

    claim_req = RunnerClaimRequest(runner_id="runner-01", capabilities=["pytest"])
    assert claim_req.runner_id == "runner-01"

    empty_claim = RunnerClaimResponse(claimed=False, run=None)
    assert empty_claim.run is None

    claimed_resp = RunnerClaimResponse(
        claimed=True,
        run=ClaimedRunPayload(
            run_id=VALID_UUID,
            repo_url="https://github.com/example-org/repo",
            commit_sha=VALID_SHA,
            checks_requested=["pytest"],
            timeout_seconds=60,
            claimed_at=T0,
            lease_expires_at=T2,
        ),
    )
    assert claimed_resp.run is not None

    hb_req = RunnerHeartbeatRequest(
        runner_id="runner-01",
        job_status=JobStatus.RUNNING,
        timestamp=T1,
        progress_message="Running tests",
    )
    assert hb_req.job_status is JobStatus.RUNNING

    hb_resp = RunnerHeartbeatResponse(
        run_id=VALID_UUID,
        commit_sha=VALID_SHA,
        job_status=JobStatus.RUNNING,
        cancel_requested=False,
        lease_expires_at=T2,
    )
    assert hb_resp.cancel_requested is False

    submit_req = RunnerResultSubmissionRequest(
        runner_id="runner-01",
        commit_sha=VALID_SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(**_base_check())],
        findings=[Finding(**_base_finding())],
        logs_excerpt="1 failed",
        logs_truncated=False,
        metrics=RunMetrics(
            duration_ms=500,
            checks_total=1,
            checks_passed=0,
            checks_failed=1,
            checks_error=0,
            findings_count=1,
        ),
        started_at=T0,
        completed_at=T1,
    )
    assert submit_req.job_status is JobStatus.COMPLETED
    assert submit_req.test_outcome is TestOutcome.FAILED

    submit_resp = RunnerResultSubmissionResponse(
        run_id=VALID_UUID,
        commit_sha=VALID_SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        accepted=True,
        duplicate=False,
        received_at=T1,
    )
    assert submit_resp.accepted is True


def test_job_status_and_test_outcome_separation() -> None:
    # A completed job may have failed, error, unverified, or passed test outcomes.
    for outcome in (
        TestOutcome.PASSED,
        TestOutcome.FAILED,
        TestOutcome.ERROR,
        TestOutcome.UNVERIFIED,
    ):
        results = RunResultsResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.COMPLETED,
            test_outcome=outcome,
            started_at=T0,
            completed_at=T1,
        )
        assert results.job_status is JobStatus.COMPLETED
        assert results.test_outcome is outcome

    # TestOutcome values are rejected in job_status and vice versa.
    with pytest.raises(ValidationError):
        RunCreateResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status="passed",  # type: ignore[arg-type]
            test_outcome=TestOutcome.NOT_RUN,
            created_at=T0,
        )
    with pytest.raises(ValidationError):
        RunCreateResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.QUEUED,
            test_outcome="queued",  # type: ignore[arg-type]
            created_at=T0,
        )


@pytest.mark.parametrize(
    "model_cls,payload",
    [
        (RunCreateRequest, {"repo_url": "https://github.com/org/repo"}),
        (RunCreateResponse, {"run_id": VALID_UUID, "commit_sha": VALID_SHA}),
        (RunStatusResponse, {"run_id": VALID_UUID, "commit_sha": VALID_SHA}),
        (RunResultsResponse, {"run_id": VALID_UUID}),
        (Finding, {"rule_id": "r1", "severity": "low"}),
        (TestCheck, {"name": "pytest"}),
        (RunnerClaimRequest, {}),
        (RunnerHeartbeatRequest, {"runner_id": "runner-01"}),
        (RunnerResultSubmissionRequest, {"runner_id": "runner-01", "commit_sha": VALID_SHA}),
    ],
)
def test_missing_required_fields_rejected(model_cls: type, payload: dict) -> None:
    with pytest.raises(ValidationError):
        model_cls.model_validate(payload)


@pytest.mark.parametrize(
    "bad_status",
    ["pending", "error", "timeout", "passed", "", 123, None],
)
def test_invalid_job_status_rejected(bad_status: object) -> None:
    with pytest.raises(ValidationError):
        RunCreateResponse.model_validate(
            {
                "run_id": VALID_UUID,
                "commit_sha": VALID_SHA,
                "job_status": bad_status,
                "test_outcome": "not_run",
                "created_at": T0,
            }
        )


@pytest.mark.parametrize(
    "bad_outcome",
    ["queued", "completed", "skipped", "", 0, None],
)
def test_invalid_test_outcome_rejected(bad_outcome: object) -> None:
    with pytest.raises(ValidationError):
        TestCheck.model_validate({"name": "pytest", "outcome": bad_outcome})


@pytest.mark.parametrize(
    "bad_severity",
    ["warning", "error", "urgent", "", 1, None],
)
def test_invalid_finding_severity_rejected(bad_severity: object) -> None:
    finding = _base_finding()
    finding["severity"] = bad_severity
    with pytest.raises(ValidationError):
        Finding.model_validate(finding)


@pytest.mark.parametrize(
    "bad_uuid",
    [
        "not-a-uuid",
        "550e8400e29b41d4a716446655440000",  # missing hyphens
        "{550e8400-e29b-41d4-a716-446655440000}",
        "550e8400-e29b-41d4-a716-44665544000g",
        12345,
        "",
    ],
)
def test_invalid_uuid_rejected(bad_uuid: object) -> None:
    with pytest.raises(ValidationError):
        RunCreateResponse.model_validate(
            {
                "run_id": bad_uuid,
                "commit_sha": VALID_SHA,
                "job_status": "queued",
                "test_outcome": "not_run",
                "created_at": T0,
            }
        )


@pytest.mark.parametrize(
    "bad_sha",
    [
        "a1b2c3d",  # short SHA
        "main",
        "HEAD",
        "a" * 39,
        "a" * 41,
        "g" * 40,
        f"{VALID_SHA[:39]} ",
        1234567890,
        "",
    ],
)
def test_invalid_commit_sha_rejected(bad_sha: object) -> None:
    with pytest.raises(ValidationError):
        RunCreateRequest.model_validate(
            {
                "repo_url": "https://github.com/example-org/repo",
                "commit_sha": bad_sha,
            }
        )


def test_security_and_payload_size_limits() -> None:
    # Repo URL length & scheme & embedded credentials
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="https://github.com/" + ("a" * MAX_REPO_URL_LENGTH),
            commit_sha=VALID_SHA,
        )
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="ftp://github.com/org/repo",
            commit_sha=VALID_SHA,
        )
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="https://user:ghp_secret@github.com/org/repo",
            commit_sha=VALID_SHA,
        )

    # Branch traversal & option injection
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="https://github.com/org/repo",
            commit_sha=VALID_SHA,
            branch="--upload-pack=evil",
        )
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="https://github.com/org/repo",
            commit_sha=VALID_SHA,
            branch="feature..main",
        )

    # Finding path traversal & absolute paths
    for bad_path in ("../secret.txt", "src/../../etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini"):
        finding = _base_finding()
        finding["file_path"] = bad_path
        with pytest.raises(ValidationError):
            Finding.model_validate(finding)

    # List & log length caps
    with pytest.raises(ValidationError):
        RunCreateRequest(
            repo_url="https://github.com/org/repo",
            commit_sha=VALID_SHA,
            checks_requested=[f"check-{i}" for i in range(MAX_CHECKS_REQUESTED + 1)],
        )

    with pytest.raises(ValidationError):
        RunResultsResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.COMPLETED,
            test_outcome=TestOutcome.FAILED,
            findings=[Finding(**_base_finding()) for _ in range(MAX_FINDINGS_PER_RUN + 1)],
        )

    with pytest.raises(ValidationError):
        RunResultsResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.COMPLETED,
            test_outcome=TestOutcome.PASSED,
            checks=[TestCheck(**_base_check()) for _ in range(MAX_CHECKS_PER_RUN + 1)],
        )

    with pytest.raises(ValidationError):
        RunResultsResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.COMPLETED,
            test_outcome=TestOutcome.PASSED,
            logs_excerpt="x" * (MAX_LOG_EXCERPT_LENGTH + 1),
        )

    # Timeout bounds & strict int check (reject bool/str)
    for bad_timeout in (MIN_TIMEOUT_SECONDS - 1, MAX_TIMEOUT_SECONDS + 1, True, "60"):
        with pytest.raises(ValidationError):
            RunCreateRequest.model_validate(
                {
                    "repo_url": "https://github.com/org/repo",
                    "commit_sha": VALID_SHA,
                    "timeout_seconds": bad_timeout,
                }
            )


def test_unexpected_fields_rejected_across_schemas() -> None:
    with pytest.raises(ValidationError):
        RunCreateRequest.model_validate(
            {
                "repo_url": "https://github.com/org/repo",
                "commit_sha": VALID_SHA,
                "unexpected": "value",
            }
        )

    with pytest.raises(ValidationError):
        Finding.model_validate({**_base_finding(), "auth_token": "secret"})

    with pytest.raises(ValidationError):
        TestCheck.model_validate({**_base_check(), "extra_flag": True})

    with pytest.raises(ValidationError):
        RunnerHeartbeatRequest.model_validate(
            {
                "runner_id": "runner-01",
                "job_status": "running",
                "timestamp": T1,
                "runner_secret": "leak",
            }
        )


def test_state_and_temporal_invariants() -> None:
    # Heartbeat must only use claimed/running
    with pytest.raises(ValidationError):
        RunnerHeartbeatRequest(
            runner_id="runner-01",
            job_status=JobStatus.COMPLETED,
            timestamp=T1,
        )

    # Result submission must use terminal execution status (completed/failed/timed_out)
    with pytest.raises(ValidationError):
        RunnerResultSubmissionRequest(
            runner_id="runner-01",
            commit_sha=VALID_SHA,
            job_status=JobStatus.RUNNING,
            test_outcome=TestOutcome.NOT_RUN,
            completed_at=T1,
        )

    # Claimed response invariant
    with pytest.raises(ValidationError):
        RunnerClaimResponse(claimed=True, run=None)
    with pytest.raises(ValidationError):
        RunnerClaimResponse(
            claimed=False,
            run=ClaimedRunPayload(
                run_id=VALID_UUID,
                repo_url="https://github.com/org/repo",
                commit_sha=VALID_SHA,
                timeout_seconds=60,
                claimed_at=T0,
                lease_expires_at=T2,
            ),
        )

    # Naive timestamps rejected
    with pytest.raises(ValidationError):
        RunCreateResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.QUEUED,
            test_outcome=TestOutcome.NOT_RUN,
            created_at=datetime(2026, 12, 14, 18, 0, 0),  # naive
        )

    # completed_at before started_at rejected
    with pytest.raises(ValidationError):
        RunResultsResponse(
            run_id=VALID_UUID,
            commit_sha=VALID_SHA,
            job_status=JobStatus.COMPLETED,
            test_outcome=TestOutcome.PASSED,
            started_at=datetime(2026, 12, 14, 18, 5, 0, tzinfo=timezone.utc),
            completed_at=datetime(2026, 12, 14, 18, 0, 0, tzinfo=timezone.utc),
        )

    # RunMetrics check sum invariant
    with pytest.raises(ValidationError):
        RunMetrics(
            duration_ms=100,
            checks_total=2,
            checks_passed=2,
            checks_failed=1,
            checks_error=0,
            findings_count=0,
        )


def test_finding_title_length_boundaries() -> None:
    assert MAX_TITLE_LENGTH == 256

    title_200 = "T" * 200
    f200 = Finding.model_validate({**_base_finding(), "title": title_200})
    assert len(f200.title) == 200

    title_256 = "T" * MAX_TITLE_LENGTH
    f256 = Finding.model_validate({**_base_finding(), "title": title_256})
    assert len(f256.title) == MAX_TITLE_LENGTH

    with pytest.raises(ValidationError):
        Finding.model_validate({**_base_finding(), "title": "T" * (MAX_TITLE_LENGTH + 1)})


def test_no_secret_or_token_fields_in_public_schemas() -> None:
    forbidden_substrings = ("token", "secret", "password", "api_key", "authorization")
    schemas = (
        RunCreateRequest,
        RunCreateResponse,
        RunStatusResponse,
        RunCancelResponse,
        RunResultsResponse,
        Finding,
        TestCheck,
        RunMetrics,
        RunnerClaimRequest,
        ClaimedRunPayload,
        RunnerClaimResponse,
        RunnerHeartbeatRequest,
        RunnerHeartbeatResponse,
        RunnerResultSubmissionRequest,
        RunnerResultSubmissionResponse,
    )
    for schema in schemas:
        for field_name in schema.model_fields:
            lowered = field_name.lower()
            assert not any(
                bad in lowered for bad in forbidden_substrings
            ), f"Secret-like field {field_name!r} found on {schema.__name__}"
