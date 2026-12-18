"""Explicit request and response schemas for Member 4's failure analysis service.

This module defines the backend contract shared with Member 1's API and
Member 2's verification/findings pipeline using only Python standard-library
types so callers can integrate with FastAPI, Pydantic, or plain JSON dicts.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Mapping

AnalysisStatus = Literal["ok", "unavailable", "error"]
ConfidenceLevel = Literal["high", "medium", "low", "none"]
ErrorCode = Literal[
    "MISSING_API_KEY",
    "QUOTA_EXCEEDED",
    "TIMEOUT",
    "PROVIDER_AUTH_ERROR",
    "PROVIDER_ERROR",
    "NETWORK_ERROR",
    "MALFORMED_MODEL_OUTPUT",
    "INVALID_REQUEST",
]

VALID_CONFIDENCE_LEVELS = frozenset({"high", "medium", "low"})

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class RequestValidationError(ValueError):
    """Raised when an incoming failure-analysis payload fails validation."""


def validate_relative_patch_path(raw_path: str, *, allow_dev_null: bool = False) -> str:
    """Validate that a suggested patch path is a safe relative repository path."""
    if not isinstance(raw_path, str):
        raise ValueError("Patch target path must be a string.")
    cleaned = raw_path.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1].strip()
    if not cleaned or "\x00" in cleaned or '"' in cleaned or "'" in cleaned:
        raise ValueError("Patch target path must be a non-empty string without quotes or null bytes.")
    if allow_dev_null and cleaned == "/dev/null":
        return cleaned
    if (
        cleaned.startswith("/")
        or cleaned.startswith("\\")
        or cleaned.startswith("~")
        or _WINDOWS_DRIVE_RE.match(cleaned)
    ):
        raise ValueError(f"Patch target path must be relative, got '{cleaned}'.")

    normalized = cleaned.replace("\\", "/")
    parts = [segment for segment in normalized.split("/") if segment and segment != "."]
    if not parts or any(segment == ".." for segment in parts):
        raise ValueError(f"Patch target path must not traverse parent directories: '{cleaned}'.")
    if any(
        segment == ".git" or segment == ".env" or segment.startswith(".env.")
        for segment in parts
    ):
        raise ValueError(f"Patch target path must not target sensitive files: '{cleaned}'.")
    return "/".join(parts)


def _require_optional_str(data: Mapping[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise RequestValidationError(f"Field '{key}' must be a string or null.")
    stripped = value.strip()
    return stripped or None


def _require_str(data: Mapping[str, Any], key: str, *, default: str = "") -> str:
    if key not in data or data[key] is None:
        return default
    value = data[key]
    if not isinstance(value, str):
        raise RequestValidationError(f"Field '{key}' must be a string.")
    return value


@dataclass(frozen=True)
class FailureAnalysisRequest:
    """Bounded test-failure input passed from Member 1's API."""

    test_name: str
    failure_message: str = ""
    logs: str = ""
    code_snippet: str = ""
    code_diff: str = ""
    file_path: str | None = None
    language: str | None = None
    exit_code: int | None = None
    run_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.test_name, str) or not self.test_name.strip():
            raise RequestValidationError("Field 'test_name' must be a non-empty string.")
        object.__setattr__(self, "test_name", self.test_name.strip())

        for text_field in ("failure_message", "logs", "code_snippet", "code_diff"):
            value = getattr(self, text_field)
            if not isinstance(value, str):
                raise RequestValidationError(f"Field '{text_field}' must be a string.")

        for opt_field in ("file_path", "language", "run_id"):
            value = getattr(self, opt_field)
            if value is not None:
                if not isinstance(value, str):
                    raise RequestValidationError(
                        f"Field '{opt_field}' must be a string or null."
                    )
                if opt_field == "run_id" and "\x00" in value:
                    raise RequestValidationError("Field 'run_id' must not contain null bytes.")
                object.__setattr__(self, opt_field, value.strip() or None)

        if self.exit_code is not None and (
            isinstance(self.exit_code, bool) or not isinstance(self.exit_code, int)
        ):
            raise RequestValidationError("Field 'exit_code' must be an integer or null.")

        if not (
            self.failure_message.strip()
            or self.logs.strip()
            or self.code_snippet.strip()
            or self.code_diff.strip()
        ):
            raise RequestValidationError(
                "At least one of 'failure_message', 'logs', 'code_snippet', or "
                "'code_diff' must be non-empty."
            )

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> FailureAnalysisRequest:
        """Validate and construct a request from a JSON-compatible mapping."""
        if not isinstance(payload, Mapping):
            raise RequestValidationError("Request payload must be a JSON object.")

        allowed_keys = {
            "test_name",
            "failure_message",
            "logs",
            "code_snippet",
            "code_diff",
            "file_path",
            "language",
            "exit_code",
            "run_id",
        }
        unknown_keys = set(payload.keys()) - allowed_keys
        if unknown_keys:
            raise RequestValidationError(
                f"Unexpected fields in request payload: {', '.join(sorted(unknown_keys))}"
            )

        raw_test_name = payload.get("test_name")
        if not isinstance(raw_test_name, str):
            raise RequestValidationError("Field 'test_name' must be a string.")

        exit_code = payload.get("exit_code")
        if exit_code is not None and (
            isinstance(exit_code, bool) or not isinstance(exit_code, int)
        ):
            raise RequestValidationError("Field 'exit_code' must be an integer or null.")

        return cls(
            test_name=raw_test_name,
            failure_message=_require_str(payload, "failure_message"),
            logs=_require_str(payload, "logs"),
            code_snippet=_require_str(payload, "code_snippet"),
            code_diff=_require_str(payload, "code_diff"),
            file_path=_require_optional_str(payload, "file_path"),
            language=_require_optional_str(payload, "language"),
            exit_code=exit_code,
            run_id=_require_optional_str(payload, "run_id"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize request to a JSON-compatible dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class EvidenceItem:
    """Single observed fact grounded in provided logs, message, or code."""

    fact: str
    source: str


@dataclass(frozen=True)
class SuggestedFix:
    """Optional proposed fix and unified diff for human/runner review only."""

    explanation: str
    patch_diff: str | None = None
    target_files: list[str] = field(default_factory=list)
    requires_retest: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "requires_retest", True)

    def to_proposed_fix(self) -> dict[str, Any]:
        """
        Transform SuggestedFix to frontend-compatible ProposedFix.

        Frontend contract (from frontend/src/domain/verification.ts):
        - summary?: string
        - diffText: string
        - affectedFiles: string[]
        """
        return {
            "summary": self.explanation,
            "diffText": self.patch_diff or "",
            "affectedFiles": list(self.target_files),
        }


@dataclass(frozen=True)
class AnalysisError:
    """Structured error details when analysis cannot complete."""

    code: ErrorCode
    message: str
    retryable: bool


@dataclass(frozen=True)
class AnalysisMeta:
    """Operational metadata attached to every analysis response."""

    provider: str = "gemini"
    model: str | None = None
    truncated_fields: list[str] = field(default_factory=list)
    secrets_redacted: bool = False
    latency_ms: int | None = None


@dataclass(frozen=True)
class FailureAnalysisResponse:
    """Structured response returned to Member 1's API and the frontend."""

    status: AnalysisStatus
    summary: str
    observed_evidence: list[EvidenceItem]
    likely_cause: str
    confidence: ConfidenceLevel
    suggested_fix: SuggestedFix | None
    limitations: list[str]
    alternative_causes: list[str] = field(default_factory=list)
    run_id: str | None = None
    error: AnalysisError | None = None
    meta: AnalysisMeta = field(default_factory=AnalysisMeta)

    def to_dict(self) -> dict[str, Any]:
        """Serialize response to a JSON-compatible dictionary."""
        return asdict(self)

    def to_ai_explanation(self) -> dict[str, Any]:
        """
        Transform FailureAnalysisResponse to frontend-compatible AiExplanation.

        Frontend contract (from frontend/src/domain/verification.ts):
        - summary: string
        - rootCause?: string
        - riskNotes?: string
        - generatedAt?: string (ISO 8601)
        """
        from datetime import datetime, timezone

        explanation: dict[str, Any] = {
            "summary": self.summary,
        }
        if self.likely_cause:
            explanation["rootCause"] = self.likely_cause
        if self.limitations:
            # Combine limitations into risk notes; frontend expects a single string
            explanation["riskNotes"] = "; ".join(self.limitations)
        # Add generation timestamp in ISO 8601 format
        explanation["generatedAt"] = datetime.now(timezone.utc).isoformat()
        return explanation

    def to_proposed_fix(self) -> dict[str, Any] | None:
        """
        Transform FailureAnalysisResponse to frontend-compatible ProposedFix.

        Frontend contract (from frontend/src/domain/verification.ts):
        - summary?: string
        - diffText: string
        - affectedFiles: string[]
        """
        if self.suggested_fix is None:
            return None
        return self.suggested_fix.to_proposed_fix()
