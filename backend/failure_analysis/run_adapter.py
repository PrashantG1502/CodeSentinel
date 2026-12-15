"""Isolated adapter converting CodeSentinel run/result records into FailureAnalysisRequest.

This module is intentionally independent of SQLAlchemy sessions, FastAPI,
database queries, and Gemini network calls. Callers may pass ORM objects
(`VerificationRun`, `RunResult`), shared contract Pydantic models
(`RunStatusResponse`, `RunResultsResponse`), or plain mappings.

Malformed collection policy (strict rejection):
- `checks` and `findings`, when provided (non-None), must be sequences of
  mappings or structured check/finding objects. Non-sequence containers or
  primitive/null elements (`None`, `int`, `str`, etc.) raise `RunAdapterError`
  with `code="MALFORMED_RESULT_DATA"` rather than being coerced into synthetic
  diagnostics.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Mapping, Sequence
from uuid import UUID

from .schemas import FailureAnalysisRequest, RequestValidationError

_DISALLOWED_JOB_STATUSES = frozenset({"queued", "claimed", "running", "cancelled"})
_ELIGIBLE_JOB_STATUSES = frozenset({"completed", "failed", "timed_out"})
_FAILED_CHECK_OUTCOMES = frozenset({"failed", "error", "unverified"})
_ELIGIBLE_TEST_OUTCOMES = frozenset({"failed", "error", "unverified"})

_SEVERITY_RANK: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


class RunAdapterError(RequestValidationError):
    """Structured validation error raised when run data cannot be analyzed."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict[str, str]:
        """Return a JSON-serializable error payload."""
        return {"code": self.code, "message": self.message}


class RunIneligibleError(RunAdapterError):
    """Raised when a run's lifecycle status or test outcome is ineligible for analysis."""

    def __init__(self, message: str, *, code: str = "RUN_NOT_ELIGIBLE") -> None:
        super().__init__(code=code, message=message)


class InsufficientDiagnosticEvidenceError(RunAdapterError):
    """Raised when a run lacks enough observed failure data for analysis."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "INSUFFICIENT_DIAGNOSTIC_EVIDENCE",
    ) -> None:
        super().__init__(code=code, message=message)


def _is_structured_record(obj: Any, expected_fields: Sequence[str]) -> bool:
    if obj is None:
        return False
    if isinstance(obj, Mapping):
        return True
    if isinstance(obj, (str, bytes, bytearray, int, float, bool, Sequence, set, frozenset)):
        return False
    return any(hasattr(obj, field) for field in expected_fields)


def _get_field(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _as_optional_str(value: Any, *, field_name: str, error_code: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    raise RunAdapterError(error_code, f"Field '{field_name}' must be a string or null.")


def _as_optional_lower_str(value: Any, *, field_name: str, error_code: str) -> str | None:
    text = _as_optional_str(value, field_name=field_name, error_code=error_code)
    return text.lower() if text is not None else None


def _as_optional_line(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise RunAdapterError(
            "MALFORMED_RESULT_DATA",
            "Finding field 'line' must be a positive integer or null.",
        )
    return value


def _parse_run_id(
    source: Any,
    keys: tuple[str, ...],
    *,
    required: bool,
    label: str,
) -> str | None:
    if source is None:
        if required:
            raise RunAdapterError("INVALID_RUN_ID", f"{label} must include a valid run ID.")
        return None

    raw_val: Any = None
    for key in keys:
        candidate = _get_field(source, key)
        if candidate is not None:
            raw_val = candidate
            break

    if raw_val is None:
        if required:
            raise RunAdapterError("INVALID_RUN_ID", f"{label} is missing a run ID.")
        return None

    if isinstance(raw_val, UUID):
        return str(raw_val)
    if isinstance(raw_val, str):
        if "\x00" in raw_val:
            raise RunAdapterError(
                "INVALID_RUN_ID",
                f"{label} run ID must not contain null bytes.",
            )
        stripped = raw_val.strip()
        if not stripped:
            raise RunAdapterError("INVALID_RUN_ID", f"{label} run ID must not be empty.")
        return stripped

    raise RunAdapterError("INVALID_RUN_ID", f"{label} run ID must be a string or UUID.")


def _validate_finding_id(finding_id: str | UUID | None) -> str | None:
    if finding_id is None:
        return None
    if isinstance(finding_id, UUID):
        return str(finding_id)
    if isinstance(finding_id, str):
        if "\x00" in finding_id:
            raise RunAdapterError(
                "INVALID_INPUT",
                "Field 'finding_id' must not contain null bytes.",
            )
        stripped = finding_id.strip()
        if not stripped:
            raise RunAdapterError(
                "INVALID_INPUT",
                "Field 'finding_id' must be a non-empty string or UUID.",
            )
        return stripped
    raise RunAdapterError(
        "INVALID_INPUT",
        "Field 'finding_id' must be a string, UUID, or null.",
    )


def _validate_consistency_and_eligibility(
    run: Any, run_result: Any
) -> tuple[str, str, str]:
    run_id = _parse_run_id(run, ("id", "run_id"), required=True, label="Run")
    assert run_id is not None

    if run_result is not None:
        result_run_id = _parse_run_id(
            run_result, ("run_id", "id"), required=False, label="RunResult"
        )
        if result_run_id is not None and result_run_id != run_id:
            raise RunAdapterError(
                "RUN_RESULT_MISMATCH",
                f"RunResult run_id '{result_run_id}' does not match Run id '{run_id}'.",
            )

    run_job = _as_optional_lower_str(
        _get_field(run, "job_status"),
        field_name="job_status",
        error_code="MALFORMED_RESULT_DATA",
    )
    res_job = _as_optional_lower_str(
        _get_field(run_result, "job_status"),
        field_name="run_result.job_status",
        error_code="MALFORMED_RESULT_DATA",
    )
    run_outcome = _as_optional_lower_str(
        _get_field(run, "test_outcome"),
        field_name="test_outcome",
        error_code="MALFORMED_RESULT_DATA",
    )
    res_outcome = _as_optional_lower_str(
        _get_field(run_result, "test_outcome"),
        field_name="run_result.test_outcome",
        error_code="MALFORMED_RESULT_DATA",
    )

    if run_job is not None and res_job is not None and run_job != res_job:
        raise RunAdapterError(
            "RUN_RESULT_MISMATCH",
            f"Run job_status '{run_job}' conflicts with RunResult job_status '{res_job}'.",
        )
    if run_outcome is not None and res_outcome is not None and run_outcome != res_outcome:
        raise RunAdapterError(
            "RUN_RESULT_MISMATCH",
            f"Run test_outcome '{run_outcome}' conflicts with RunResult test_outcome '{res_outcome}'.",
        )

    job_status = run_job or res_job
    if job_status in _DISALLOWED_JOB_STATUSES:
        raise RunIneligibleError(f"Cannot analyze run in '{job_status}' job_status.")
    if job_status not in _ELIGIBLE_JOB_STATUSES:
        raise RunIneligibleError(
            f"Run has unsupported or missing job_status '{job_status}'."
        )

    test_outcome = run_outcome or res_outcome
    if test_outcome == "passed":
        raise RunIneligibleError("Cannot analyze a run whose test_outcome is 'passed'.")

    if test_outcome in _ELIGIBLE_TEST_OUTCOMES:
        return run_id, job_status, test_outcome

    if test_outcome == "not_run" and job_status in {"failed", "timed_out"}:
        return run_id, job_status, test_outcome

    raise RunIneligibleError(
        f"Run with job_status='{job_status}' and test_outcome='{test_outcome}' "
        "is not eligible for failure analysis."
    )


def _select_failed_checks(raw_checks: Any) -> list[tuple[str, str, str | None]]:
    if raw_checks is None:
        return []
    if not isinstance(raw_checks, Sequence) or isinstance(
        raw_checks, (str, bytes, bytearray, Mapping)
    ):
        raise RunAdapterError(
            "MALFORMED_RESULT_DATA",
            "Field 'checks' must be a sequence of check records.",
        )

    failed: list[tuple[str, str, str | None]] = []
    for check in raw_checks:
        if not _is_structured_record(check, ("name", "outcome", "message")):
            raise RunAdapterError(
                "MALFORMED_RESULT_DATA",
                "Each check entry must be a mapping or check object.",
            )
        outcome = _as_optional_lower_str(
            _get_field(check, "outcome"),
            field_name="check.outcome",
            error_code="MALFORMED_RESULT_DATA",
        )
        name = _as_optional_str(
            _get_field(check, "name"),
            field_name="check.name",
            error_code="MALFORMED_RESULT_DATA",
        )
        message = _as_optional_str(
            _get_field(check, "message"),
            field_name="check.message",
            error_code="MALFORMED_RESULT_DATA",
        )
        if outcome in _FAILED_CHECK_OUTCOMES:
            failed.append((name or "unnamed_check", outcome, message))
    return failed


def _select_finding(
    raw_findings: Any,
    target_finding_id: str | None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if raw_findings is None:
        if target_finding_id is not None:
            raise RunAdapterError(
                "FINDING_NOT_FOUND",
                f"Finding '{target_finding_id}' was not found on this run.",
            )
        return None, []

    if not isinstance(raw_findings, Sequence) or isinstance(
        raw_findings, (str, bytes, bytearray, Mapping)
    ):
        raise RunAdapterError(
            "MALFORMED_RESULT_DATA",
            "Field 'findings' must be a sequence of finding records.",
        )

    normalized: list[dict[str, Any]] = []
    for item in raw_findings:
        if not _is_structured_record(
            item,
            ("finding_id", "rule_id", "severity", "title", "message", "file_path", "snippet", "line"),
        ):
            raise RunAdapterError(
                "MALFORMED_RESULT_DATA",
                "Each finding entry must be a mapping or finding object.",
            )
        normalized.append(
            {
                "finding_id": _as_optional_str(
                    _get_field(item, "finding_id"),
                    field_name="finding.finding_id",
                    error_code="MALFORMED_RESULT_DATA",
                ),
                "rule_id": _as_optional_str(
                    _get_field(item, "rule_id"),
                    field_name="finding.rule_id",
                    error_code="MALFORMED_RESULT_DATA",
                ),
                "severity": _as_optional_lower_str(
                    _get_field(item, "severity"),
                    field_name="finding.severity",
                    error_code="MALFORMED_RESULT_DATA",
                )
                or "info",
                "title": _as_optional_str(
                    _get_field(item, "title"),
                    field_name="finding.title",
                    error_code="MALFORMED_RESULT_DATA",
                ),
                "message": _as_optional_str(
                    _get_field(item, "message"),
                    field_name="finding.message",
                    error_code="MALFORMED_RESULT_DATA",
                ),
                "file_path": _as_optional_str(
                    _get_field(item, "file_path"),
                    field_name="finding.file_path",
                    error_code="MALFORMED_RESULT_DATA",
                ),
                "line": _as_optional_line(_get_field(item, "line")),
                "snippet": _as_optional_str(
                    _get_field(item, "snippet"),
                    field_name="finding.snippet",
                    error_code="MALFORMED_RESULT_DATA",
                ),
            }
        )

    if target_finding_id is not None:
        for entry in normalized:
            if entry["finding_id"] == target_finding_id:
                return entry, normalized
        raise RunAdapterError(
            "FINDING_NOT_FOUND",
            f"Finding '{target_finding_id}' was not found on this run.",
        )

    if not normalized:
        return None, []

    ranked = sorted(
        enumerate(normalized),
        key=lambda pair: (_SEVERITY_RANK.get(pair[1]["severity"] or "info", 99), pair[0]),
    )
    return ranked[0][1], normalized


def _append_unique(lines: list[str], candidate: str | None) -> None:
    if candidate and candidate not in lines:
        lines.append(candidate)


def _format_finding_line(finding: dict[str, Any]) -> str | None:
    rule_id = finding["rule_id"]
    title = finding["title"]
    message = finding["message"]
    file_path = finding["file_path"]
    line = finding["line"]

    location: str | None = None
    if file_path and line is not None:
        location = f"{file_path}:{line}"
    elif file_path:
        location = file_path

    prefix = f"[{rule_id}] " if rule_id else ""
    loc_suffix = f" ({location})" if location else ""

    if title and message:
        return f"{prefix}{title}{loc_suffix}: {message}"
    if message:
        return f"{prefix}{location + ': ' if location else ''}{message}"
    if title and location:
        return f"{prefix}{title} ({location})"
    return None


def _derive_test_name(
    *,
    selected_finding: dict[str, Any] | None,
    failed_checks: list[tuple[str, str, str | None]],
    error_code: str | None,
    job_status: str,
) -> str:
    """Return an explicit, provenance-tagged label for FailureAnalysisRequest.test_name."""
    if selected_finding is not None:
        label = selected_finding["title"] or selected_finding["rule_id"] or "unnamed"
        return f"finding: {label}"
    if failed_checks:
        names = [name for name, _, _ in failed_checks]
        summary_names = (
            ", ".join(names)
            if len(names) <= 3
            else ", ".join(names[:3]) + f" (+{len(names) - 3} more)"
        )
        return f"check: {summary_names}"
    if error_code:
        return f"run_error: {error_code}"
    return f"run_status: {job_status}"


def build_failure_analysis_request(
    run: Any,
    run_result: Any | None = None,
    *,
    finding_id: str | UUID | None = None,
    language: str | None = None,
    code_diff: str = "",
) -> FailureAnalysisRequest:
    """Convert CodeSentinel run and optional result data into FailureAnalysisRequest.

    Raises:
        RunIneligibleError: If the run is queued, claimed, running, cancelled,
            passed, or completed with ``test_outcome='not_run'``.
        RunAdapterError: If ``run``/``run_result`` identifiers or statuses conflict,
            ``run_id`` is missing/invalid, ``checks``/``findings`` are malformed,
            ``finding_id`` is invalid or missing, or ``language``/``code_diff`` are invalid.
        InsufficientDiagnosticEvidenceError: If the run has no observed error
            message, check/finding failure text, logs, code snippet, or diff.
    """
    if not _is_structured_record(run, ("id", "run_id", "job_status", "test_outcome")):
        raise RunAdapterError(
            "INVALID_RUN",
            "Run must be a mapping or VerificationRun-like object.",
        )

    if run_result is not None and not _is_structured_record(
        run_result,
        ("run_id", "job_status", "test_outcome", "checks", "findings", "summary", "logs_excerpt"),
    ):
        raise RunAdapterError(
            "MALFORMED_RESULT_DATA",
            "RunResult must be a mapping, RunResult-like object, or null.",
        )

    target_finding_id = _validate_finding_id(finding_id)

    if language is not None:
        if not isinstance(language, str):
            raise RunAdapterError(
                "INVALID_INPUT",
                "Field 'language' must be a string or null.",
            )
        if "\x00" in language:
            raise RunAdapterError(
                "INVALID_INPUT",
                "Field 'language' must not contain null bytes.",
            )
        normalized_language: str | None = language.strip() or None
    else:
        normalized_language = None

    if not isinstance(code_diff, str):
        raise RunAdapterError("INVALID_INPUT", "Field 'code_diff' must be a string.")

    run_id, job_status, _ = _validate_consistency_and_eligibility(run, run_result)

    # error_code and error_message live exclusively on VerificationRun / RunStatusResponse.
    error_code = _as_optional_str(
        _get_field(run, "error_code"),
        field_name="error_code",
        error_code="MALFORMED_RESULT_DATA",
    )
    error_message = _as_optional_str(
        _get_field(run, "error_message"),
        field_name="error_message",
        error_code="MALFORMED_RESULT_DATA",
    )

    summary = _as_optional_str(
        _get_field(run_result, "summary"),
        field_name="run_result.summary",
        error_code="MALFORMED_RESULT_DATA",
    )
    logs_excerpt = (
        _as_optional_str(
            _get_field(run_result, "logs_excerpt"),
            field_name="run_result.logs_excerpt",
            error_code="MALFORMED_RESULT_DATA",
        )
        or ""
    )

    failed_checks = _select_failed_checks(_get_field(run_result, "checks"))
    selected_finding, all_findings = _select_finding(
        _get_field(run_result, "findings"),
        target_finding_id,
    )

    message_parts: list[str] = []
    if selected_finding is not None:
        _append_unique(message_parts, _format_finding_line(selected_finding))
        if target_finding_id is None and len(all_findings) > 1:
            for extra in all_findings:
                if extra is selected_finding:
                    continue
                _append_unique(message_parts, _format_finding_line(extra))

    if target_finding_id is None:
        for check_name, check_outcome, check_message in failed_checks:
            if check_message:
                _append_unique(
                    message_parts, f"{check_name} ({check_outcome}): {check_message}"
                )

        if error_message:
            if error_code:
                _append_unique(message_parts, f"{error_code}: {error_message}")
            else:
                _append_unique(message_parts, error_message)

        if summary:
            _append_unique(message_parts, summary)

    failure_message = "\n".join(message_parts)

    code_snippet = ""
    file_path: str | None = None
    if selected_finding is not None:
        code_snippet = selected_finding["snippet"] or ""
        file_path = selected_finding["file_path"]
    if not code_snippet and target_finding_id is None:
        for finding in all_findings:
            if finding["snippet"]:
                code_snippet = finding["snippet"]
                if file_path is None:
                    file_path = finding["file_path"]
                break

    if not (
        failure_message.strip()
        or logs_excerpt.strip()
        or code_snippet.strip()
        or code_diff.strip()
    ):
        raise InsufficientDiagnosticEvidenceError(
            "Run does not contain enough observed diagnostic evidence "
            "(missing failure message, logs, code snippet, and diff)."
        )

    test_name = _derive_test_name(
        selected_finding=selected_finding,
        failed_checks=failed_checks,
        error_code=error_code,
        job_status=job_status,
    )

    try:
        return FailureAnalysisRequest(
            test_name=test_name,
            failure_message=failure_message,
            logs=logs_excerpt,
            code_snippet=code_snippet,
            code_diff=code_diff,
            file_path=file_path,
            language=normalized_language,
            exit_code=None,
            run_id=run_id,
        )
    except RequestValidationError as exc:
        raise RunAdapterError("INVALID_INPUT", str(exc)) from exc
