"""Validate every JSON integration example against its Pydantic contract schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from codesentinel_contracts import (
    Finding,
    JobStatus,
    RunCreateRequest,
    RunCreateResponse,
    RunResultsResponse,
    RunStatusResponse,
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerHeartbeatRequest,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionRequest,
    RunnerResultSubmissionResponse,
    TestOutcome,
)

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"

EXAMPLE_SCHEMA_MAP = [
    ("frontend/run_create_request.json", RunCreateRequest),
    ("frontend/run_create_response.json", RunCreateResponse),
    ("frontend/run_status_response.json", RunStatusResponse),
    ("frontend/run_results_completed_failed_tests.json", RunResultsResponse),
    ("runner_integration/runner_claim_request.json", RunnerClaimRequest),
    ("runner_integration/runner_claim_response.json", RunnerClaimResponse),
    ("runner_integration/runner_heartbeat_request.json", RunnerHeartbeatRequest),
    ("runner_integration/runner_heartbeat_response.json", RunnerHeartbeatResponse),
    ("runner_integration/runner_result_submission_request.json", RunnerResultSubmissionRequest),
    ("runner_integration/runner_result_submission_response.json", RunnerResultSubmissionResponse),
    ("ai/finding_example.json", Finding),
    ("ai/run_results_with_findings.json", RunResultsResponse),
]


@pytest.mark.parametrize("relative_path,schema_cls", EXAMPLE_SCHEMA_MAP)
def test_json_example_matches_schema(relative_path: str, schema_cls: type) -> None:
    example_path = EXAMPLES_DIR / relative_path
    assert example_path.is_file(), f"Missing example file: {example_path}"

    raw_text = example_path.read_text(encoding="utf-8")
    parsed_json = json.loads(raw_text)

    validated_from_dict = schema_cls.model_validate(parsed_json)
    validated_from_json = schema_cls.model_validate_json(raw_text)
    assert validated_from_dict == validated_from_json


def test_all_example_files_are_covered() -> None:
    discovered = {
        path.relative_to(EXAMPLES_DIR).as_posix()
        for path in EXAMPLES_DIR.rglob("*.json")
    }
    covered = {relative_path for relative_path, _ in EXAMPLE_SCHEMA_MAP}
    assert discovered == covered


def test_completed_failed_tests_example_distinguishes_status_and_outcome() -> None:
    raw = (EXAMPLES_DIR / "frontend/run_results_completed_failed_tests.json").read_text(
        encoding="utf-8"
    )
    model = RunResultsResponse.model_validate_json(raw)
    assert model.job_status is JobStatus.COMPLETED
    assert model.test_outcome is TestOutcome.FAILED
