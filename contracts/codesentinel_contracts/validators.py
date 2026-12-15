"""Shared Pydantic v2 base model and field validators for CodeSentinel."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
)

from codesentinel_contracts.limits import (
    MAX_BRANCH_LENGTH,
    MAX_CATEGORY_LENGTH,
    MAX_CHECK_NAME_LENGTH,
    MAX_CHECKS_TOTAL,
    MAX_COLUMN_NUMBER,
    MAX_DURATION_MS,
    MAX_ERROR_CODE_LENGTH,
    MAX_FILE_PATH_LENGTH,
    MAX_FINDINGS_PER_RUN,
    MAX_IDEMPOTENCY_KEY_LENGTH,
    MAX_LINE_NUMBER,
    MAX_LOG_EXCERPT_LENGTH,
    MAX_MESSAGE_LENGTH,
    MAX_PROGRESS_MESSAGE_LENGTH,
    MAX_REPO_URL_LENGTH,
    MAX_RULE_ID_LENGTH,
    MAX_RUNNER_ID_LENGTH,
    MAX_SNIPPET_LENGTH,
    MAX_SUGGESTION_LENGTH,
    MAX_SUMMARY_LENGTH,
    MAX_TIMEOUT_SECONDS,
    MAX_TITLE_LENGTH,
    MIN_TIMEOUT_SECONDS,
)

_CANONICAL_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_COMMIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_IDENTIFIER_RE = re.compile(r"^[a-zA-Z0-9._:/-]+$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_WINDOWS_DRIVE_RE = re.compile(r"^[a-zA-Z]:")


class StrictContractModel(BaseModel):
    """Base contract model forbidding unexpected fields and trimming strings."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_default=True,
    )


def validate_uuid(value: Any) -> UUID:
    """Validate a canonical hyphenated UUID string or UUID instance."""
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ValueError("must be a canonical UUID string")
    stripped = value.strip()
    if not _CANONICAL_UUID_RE.match(stripped):
        raise ValueError("must be a canonical hyphenated UUID string")
    return UUID(stripped)


def validate_commit_sha(value: Any) -> str:
    """Validate and lowercase a full 40-character hexadecimal Git commit SHA."""
    if not isinstance(value, str):
        raise ValueError("commit_sha must be a 40-character hex string")
    stripped = value.strip()
    if not _COMMIT_SHA_RE.match(stripped):
        raise ValueError(
            "commit_sha must be a full 40-character hexadecimal Git SHA-1"
        )
    return stripped.lower()


def validate_repo_url(value: Any) -> str:
    """Validate an HTTP/HTTPS repository URL without embedded credentials."""
    if not isinstance(value, str):
        raise ValueError("repo_url must be a string")
    stripped = value.strip()
    if not stripped or len(stripped) > MAX_REPO_URL_LENGTH:
        raise ValueError(f"repo_url must be 1..{MAX_REPO_URL_LENGTH} characters")
    if _CONTROL_CHARS_RE.search(stripped) or any(ch.isspace() for ch in stripped):
        raise ValueError("repo_url must not contain whitespace or control characters")
    parsed = urlsplit(stripped)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("repo_url must use http or https scheme")
    if not parsed.netloc or not parsed.hostname:
        raise ValueError("repo_url must include a valid host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("repo_url must not contain embedded credentials")
    return stripped


def validate_safe_ref_name(value: Any) -> str:
    """Validate a Git branch/ref label against traversal and option injection."""
    if not isinstance(value, str):
        raise ValueError("branch must be a string")
    stripped = value.strip()
    if not stripped or len(stripped) > MAX_BRANCH_LENGTH:
        raise ValueError(f"branch must be 1..{MAX_BRANCH_LENGTH} characters")
    if _CONTROL_CHARS_RE.search(stripped) or any(ch.isspace() for ch in stripped):
        raise ValueError("branch must not contain whitespace or control characters")
    if stripped.startswith("-") or stripped.startswith("/") or stripped.endswith("/"):
        raise ValueError("branch has an invalid prefix or suffix")
    if ".." in stripped or "\\" in stripped:
        raise ValueError("branch must not contain '..' or backslashes")
    return stripped


def validate_relative_file_path(value: Any) -> str:
    """Validate a repository-relative file path without traversal segments."""
    if not isinstance(value, str):
        raise ValueError("file_path must be a string")
    stripped = value.strip()
    if not stripped or len(stripped) > MAX_FILE_PATH_LENGTH:
        raise ValueError(f"file_path must be 1..{MAX_FILE_PATH_LENGTH} characters")
    if _CONTROL_CHARS_RE.search(stripped):
        raise ValueError("file_path must not contain control characters")
    if stripped.startswith(("/", "\\")) or _WINDOWS_DRIVE_RE.match(stripped):
        raise ValueError("file_path must be relative to the repository root")
    normalized = stripped.replace("\\", "/")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("file_path must not contain empty, '.', or '..' segments")
    return normalized


def _validate_identifier(value: Any, *, field_name: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    stripped = value.strip()
    if not stripped or len(stripped) > max_length:
        raise ValueError(f"{field_name} must be 1..{max_length} characters")
    if not _IDENTIFIER_RE.match(stripped):
        raise ValueError(
            f"{field_name} may only contain letters, digits, '.', '_', ':', '/', and '-'"
        )
    return stripped


def validate_runner_id(value: Any) -> str:
    """Validate a runner identifier."""
    return _validate_identifier(
        value, field_name="runner_id", max_length=MAX_RUNNER_ID_LENGTH
    )


def validate_rule_id(value: Any) -> str:
    """Validate a finding rule identifier."""
    return _validate_identifier(
        value, field_name="rule_id", max_length=MAX_RULE_ID_LENGTH
    )


def validate_error_code(value: Any) -> str:
    """Validate a structured error code."""
    return _validate_identifier(
        value, field_name="error_code", max_length=MAX_ERROR_CODE_LENGTH
    )


def validate_idempotency_key(value: Any) -> str:
    """Validate an idempotency key."""
    return _validate_identifier(
        value, field_name="idempotency_key", max_length=MAX_IDEMPOTENCY_KEY_LENGTH
    )


def validate_aware_datetime(value: Any) -> datetime:
    """Validate a timezone-aware datetime or ISO-8601 datetime string."""
    if isinstance(value, bool) or isinstance(value, (int, float)):
        raise ValueError("timestamp must be an ISO-8601 string or datetime")
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValueError("timestamp must not be empty")
        try:
            parsed = datetime.fromisoformat(stripped)
        except ValueError as exc:
            raise ValueError("timestamp must be a valid ISO-8601 datetime") from exc
    else:
        raise ValueError("timestamp must be an ISO-8601 string or datetime")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a timezone offset (e.g. Z or +00:00)")
    return parsed


def _reject_null_bytes(value: str) -> str:
    if "\x00" in value:
        raise ValueError("text must not contain null bytes")
    return value


StrictUUID = Annotated[UUID, BeforeValidator(validate_uuid)]
CommitSha = Annotated[str, BeforeValidator(validate_commit_sha)]
SafeRepoUrl = Annotated[str, BeforeValidator(validate_repo_url)]
SafeRefName = Annotated[str, BeforeValidator(validate_safe_ref_name)]
RelativeFilePath = Annotated[str, BeforeValidator(validate_relative_file_path)]
RunnerId = Annotated[str, BeforeValidator(validate_runner_id)]
RuleId = Annotated[str, BeforeValidator(validate_rule_id)]
ErrorCodeStr = Annotated[str, BeforeValidator(validate_error_code)]
IdempotencyKey = Annotated[str, BeforeValidator(validate_idempotency_key)]
AwareDatetime = Annotated[datetime, BeforeValidator(validate_aware_datetime)]

CheckName = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_CHECK_NAME_LENGTH),
    AfterValidator(_reject_null_bytes),
]
TitleStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_TITLE_LENGTH),
    AfterValidator(_reject_null_bytes),
]
MessageStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_MESSAGE_LENGTH),
    AfterValidator(_reject_null_bytes),
]
SummaryStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_SUMMARY_LENGTH),
    AfterValidator(_reject_null_bytes),
]
SnippetStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_SNIPPET_LENGTH),
    AfterValidator(_reject_null_bytes),
]
SuggestionStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_SUGGESTION_LENGTH),
    AfterValidator(_reject_null_bytes),
]
CategoryStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_CATEGORY_LENGTH),
    AfterValidator(_reject_null_bytes),
]
ProgressMessageStr = Annotated[
    StrictStr,
    Field(min_length=1, max_length=MAX_PROGRESS_MESSAGE_LENGTH),
    AfterValidator(_reject_null_bytes),
]
LogExcerptStr = Annotated[
    StrictStr,
    Field(max_length=MAX_LOG_EXCERPT_LENGTH),
    AfterValidator(_reject_null_bytes),
]

TimeoutSecondsInt = Annotated[
    StrictInt, Field(ge=MIN_TIMEOUT_SECONDS, le=MAX_TIMEOUT_SECONDS)
]
DurationMsInt = Annotated[StrictInt, Field(ge=0, le=MAX_DURATION_MS)]
PositiveLineInt = Annotated[StrictInt, Field(ge=1, le=MAX_LINE_NUMBER)]
PositiveColumnInt = Annotated[StrictInt, Field(ge=1, le=MAX_COLUMN_NUMBER)]
NonNegativeCount = Annotated[StrictInt, Field(ge=0, le=MAX_CHECKS_TOTAL)]
FindingsCountInt = Annotated[StrictInt, Field(ge=0, le=MAX_FINDINGS_PER_RUN)]
StrictBoolean = StrictBool
