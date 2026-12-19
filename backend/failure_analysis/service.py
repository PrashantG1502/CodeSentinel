"""Backend service for Gemini-powered failure analysis and patch proposals."""

from __future__ import annotations

import json
import re
import shlex
import time
from typing import Any, Mapping, Protocol

from .client import (
    GeminiAuthError,
    GeminiClient,
    GeminiMissingKeyError,
    GeminiNetworkError,
    GeminiProviderError,
    GeminiQuotaError,
    GeminiTimeoutError,
)
from .config import GeminiConfig
from .prompting import build_user_prompt
from .sanitizer import (
    BoundedContext,
    ContextBounds,
    contains_patch_secret,
    prepare_bounded_context,
    redact_secrets,
)
from .schemas import (
    VALID_CONFIDENCE_LEVELS,
    AnalysisError,
    AnalysisMeta,
    AnalysisStatus,
    ConfidenceLevel,
    ErrorCode,
    EvidenceItem,
    FailureAnalysisRequest,
    FailureAnalysisResponse,
    RequestValidationError,
    SuggestedFix,
    validate_relative_patch_path,
)

UNVERIFIED_LIMITATION = (
    "Proposed explanation and patch are unverified until independently re-tested "
    "in the local isolated runner."
)
NO_EVIDENCE_LIMITATION = (
    "Model returned no usable observed_evidence items; confidence cannot exceed 'low'."
)


class AnalysisModelClient(Protocol):
    """Protocol satisfied by GeminiClient and test doubles."""

    def generate_analysis(self, user_prompt: str) -> str: ...


class MalformedModelOutputError(ValueError):
    """Raised when the model response cannot be parsed or fails schema checks."""


_FENCE_OPEN_RE = re.compile(r"^```(?:json)?\s*", re.IGNORECASE)
_HUNK_HEADER_RE = re.compile(
    r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(?:\s.*)?$"
)

# Recognized code-fence language labels. Only these are stripped from the
# opening fence; arbitrary first words (e.g. JSON keys such as "summary")
# are never removed, which would corrupt the extracted content.
_LANGUAGE_LABELS = frozenset(
    {
        "json",
        "javascript",
        "js",
        "python",
        "py",
        "ts",
        "tsx",
        "jsx",
        "diff",
        "patch",
        "text",
        "markdown",
        "yaml",
        "toml",
        "ini",
        "cfg",
        "sh",
        "bash",
        "sql",
        "html",
        "css",
        "xml",
    }
)
_NO_NEWLINE_MARKER = "\\ No newline at end of file"
_GIT_METADATA_PREFIXES = (
    "index ",
    "old mode ",
    "new mode ",
    "deleted file mode ",
    "new file mode ",
    "similarity index ",
    "dissimilarity index ",
)
_GIT_RENAME_COPY_PREFIXES = (
    "rename from ",
    "rename to ",
    "copy from ",
    "copy to ",
)


def _strip_code_fence(raw_text: str) -> str:
    """Strip leading prose and return the content of a fenced code block.

    If explanatory prose appears before the opening ```, the function
    locates the first fence marker and returns everything from that point
    onward, excluding the opening fence and any recognized language specifier.
    Trailing prose after the closing fence is also discarded.

    Only recognized language labels (e.g. ``json``, ``python``) are removed
    from the opening fence. An arbitrary first word such as a JSON key
    (e.g. ``summary``) is never stripped, so unlabeled fenced JSON is
    preserved intact.
    """
    import re

    stripped = raw_text.strip()
    fence_idx = stripped.find("```")
    if fence_idx >= 0:
        inner = stripped[fence_idx:]
        # Remove the opening fence marker (```).
        after_open = inner[3:].lstrip()
        # Strip only a recognized language label (case-insensitive).
        label_match = re.match(r"^([a-zA-Z][a-zA-Z0-9_+-]*)\s*", after_open)
        if label_match and label_match.group(1).lower() in _LANGUAGE_LABELS:
            after_open = after_open[label_match.end() :].lstrip()
        # Strip trailing closing fence and any explanatory text after it.
        close_idx = after_open.find("```")
        if close_idx >= 0:
            return after_open[:close_idx].strip()
        return after_open.strip()
    # No fence found; return original (preserving existing fallback)
    return stripped


def _scrub_text(value: str, extra_secrets: tuple[str, ...]) -> str:
    cleaned, _ = redact_secrets(value, extra_secrets)
    return cleaned


def _parse_string_list(value: Any, field_name: str, extra_secrets: tuple[str, ...]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise MalformedModelOutputError(f"Field '{field_name}' must be a list of strings.")
    return [_scrub_text(item.strip(), extra_secrets) for item in value if item.strip()]


def _parse_evidence(value: Any, extra_secrets: tuple[str, ...]) -> list[EvidenceItem]:
    if not isinstance(value, list):
        raise MalformedModelOutputError("Field 'observed_evidence' must be a list.")
    items: list[EvidenceItem] = []
    for entry in value:
        if not isinstance(entry, Mapping):
            raise MalformedModelOutputError("Each item in 'observed_evidence' must be an object.")
        fact = entry.get("fact")
        source = entry.get("source")
        if not isinstance(fact, str) or not fact.strip():
            raise MalformedModelOutputError("Each evidence item requires a non-empty 'fact'.")
        if not isinstance(source, str) or not source.strip():
            raise MalformedModelOutputError("Each evidence item requires a non-empty 'source'.")
        items.append(
            EvidenceItem(
                fact=_scrub_text(fact.strip(), extra_secrets),
                source=_scrub_text(source.strip(), extra_secrets),
            )
        )
    return items


def _unquote_diff_token(token: str) -> str:
    cleaned = token.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        return cleaned[1:-1].strip()
    return cleaned


def _strip_diff_prefix(raw_target: str, expected_prefix: str) -> str:
    stripped = _unquote_diff_token(raw_target.split("\t", 1)[0])
    if stripped.startswith(expected_prefix):
        return stripped[len(expected_prefix) :]
    return stripped


def _validate_diff_git_header(line: str) -> tuple[str, str]:
    rest = line[len("diff --git") :].strip()
    if not rest:
        raise MalformedModelOutputError("Malformed diff --git header: expected two paths.")
    try:
        tokens = shlex.split(rest)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Malformed diff --git header: {exc}") from exc

    if len(tokens) != 2:
        raise MalformedModelOutputError("Malformed diff --git header: expected two paths.")

    old_path = _strip_diff_prefix(tokens[0], "a/")
    new_path = _strip_diff_prefix(tokens[1], "b/")
    try:
        validated_old = validate_relative_patch_path(old_path, allow_dev_null=False)
        validated_new = validate_relative_patch_path(new_path, allow_dev_null=False)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Unsafe path in suggested patch_diff: {exc}") from exc
    return validated_old, validated_new


def _parse_hunk_counts(line: str) -> tuple[int, int]:
    """Parse and validate declared old/new line counts from a unified-diff `@@` header."""
    match = _HUNK_HEADER_RE.match(line)
    if match is None:
        raise MalformedModelOutputError("Malformed unified-diff hunk header.")
    old_start = int(match.group(1))
    old_count = int(match.group(2)) if match.group(2) is not None else 1
    new_start = int(match.group(3))
    new_count = int(match.group(4)) if match.group(4) is not None else 1
    if old_count == 0 and new_count == 0:
        raise MalformedModelOutputError(
            "Malformed unified-diff hunk header: line counts cannot both be zero."
        )
    if (old_count > 0 and old_start == 0) or (new_count > 0 and new_start == 0):
        raise MalformedModelOutputError(
            "Malformed unified-diff hunk header: start line must be positive for non-empty counts."
        )
    return old_count, new_count


def _validate_header_path(raw_target: str, expected_prefix: str) -> str | None:
    path = _strip_diff_prefix(raw_target, expected_prefix)
    try:
        validated = validate_relative_patch_path(path, allow_dev_null=True)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Unsafe path in suggested patch_diff: {exc}") from exc
    return None if validated == "/dev/null" else validated


def _consume_hunk_line(
    line: str,
    remaining_old: int,
    remaining_new: int,
    can_expect_no_newline: bool,
) -> tuple[int, int, bool, bool]:
    """Validate one hunk-body line and return (remaining_old, remaining_new, in_hunk, can_expect_no_newline)."""
    if line == _NO_NEWLINE_MARKER:
        if not can_expect_no_newline:
            raise MalformedModelOutputError(
                "Malformed unified-diff hunk: misplaced or repeated no-newline marker."
            )
        return remaining_old, remaining_new, True, False
    if line.startswith("-"):
        if remaining_old <= 0:
            raise MalformedModelOutputError(
                "Malformed unified-diff hunk: deletion line exceeds declared old line count."
            )
        remaining_old -= 1
    elif line.startswith("+"):
        if remaining_new <= 0:
            raise MalformedModelOutputError(
                "Malformed unified-diff hunk: addition line exceeds declared new line count."
            )
        remaining_new -= 1
    elif line.startswith(" "):
        if remaining_old <= 0 or remaining_new <= 0:
            raise MalformedModelOutputError(
                "Malformed unified-diff hunk: context line exceeds declared line counts."
            )
        remaining_old -= 1
        remaining_new -= 1
    else:
        raise MalformedModelOutputError(
            "Malformed unified-diff hunk: unexpected line inside hunk body."
        )
    return remaining_old, remaining_new, (remaining_old > 0 or remaining_new > 0), True


def _validate_patch_diff_paths(patch_diff: str) -> list[str]:
    """Validate unified-diff structure, hunk counts, and header paths."""
    in_hunk = False
    remaining_old = 0
    remaining_new = 0
    pending_old_header = False
    old_is_dev_null = False
    saw_plus_minus = False
    file_section_needs_hunk = False
    has_file_context = False
    hunk_count = 0
    can_expect_no_newline = False
    expected_git_paths: tuple[str, str] | None = None
    observed_paths: list[str] = []

    def _record(path: str | None) -> None:
        if path and path not in observed_paths:
            observed_paths.append(path)

    for line in patch_diff.splitlines():
        if in_hunk:
            remaining_old, remaining_new, in_hunk, can_expect_no_newline = _consume_hunk_line(
                line, remaining_old, remaining_new, can_expect_no_newline
            )
            continue

        if can_expect_no_newline and line == _NO_NEWLINE_MARKER:
            can_expect_no_newline = False
            continue
        can_expect_no_newline = False

        if not line.strip():
            continue

        if line == "diff --git" or line.startswith("diff --git "):
            if pending_old_header or file_section_needs_hunk:
                raise MalformedModelOutputError(
                    "Malformed unified diff: previous file section is incomplete."
                )
            git_old, git_new = _validate_diff_git_header(line)
            _record(git_old)
            _record(git_new)
            expected_git_paths = (git_old, git_new)
            old_is_dev_null = False
            saw_plus_minus = False
            file_section_needs_hunk = True
            has_file_context = True
            continue

        if line.startswith(_GIT_METADATA_PREFIXES):
            if not has_file_context or pending_old_header:
                raise MalformedModelOutputError(
                    "Malformed unified diff: unexpected git metadata outside file header."
                )
            continue

        rename_matched = False
        for rename_prefix in _GIT_RENAME_COPY_PREFIXES:
            if line.startswith(rename_prefix):
                if not has_file_context or pending_old_header:
                    raise MalformedModelOutputError(
                        "Malformed unified diff: unexpected rename or copy header."
                    )
                raw_path = _strip_diff_prefix(line[len(rename_prefix) :], "")
                try:
                    validated_meta_path = validate_relative_patch_path(raw_path)
                except ValueError as exc:
                    raise MalformedModelOutputError(
                        f"Unsafe path in suggested patch_diff: {exc}"
                    ) from exc
                if expected_git_paths is not None:
                    expected_meta = (
                        expected_git_paths[0]
                        if rename_prefix.endswith("from ")
                        else expected_git_paths[1]
                    )
                    if validated_meta_path != expected_meta:
                        raise MalformedModelOutputError(
                            "Malformed unified diff: rename/copy header does not match diff --git paths."
                        )
                _record(validated_meta_path)
                rename_matched = True
                break
        if rename_matched:
            continue

        if line == "---" or line.startswith("--- "):
            if pending_old_header or (file_section_needs_hunk and saw_plus_minus):
                raise MalformedModelOutputError(
                    "Malformed unified diff: previous file header is incomplete."
                )
            if not file_section_needs_hunk:
                expected_git_paths = None
            old_target = _validate_header_path(line[4:] if len(line) >= 4 else "", "a/")
            if expected_git_paths is not None and old_target is not None:
                if old_target != expected_git_paths[0]:
                    raise MalformedModelOutputError(
                        "Malformed unified diff: '---' header path does not match diff --git header."
                    )
            _record(old_target)
            pending_old_header = True
            old_is_dev_null = old_target is None
            file_section_needs_hunk = True
            has_file_context = True
            continue

        if line == "+++" or line.startswith("+++ "):
            if not pending_old_header:
                raise MalformedModelOutputError(
                    "Malformed unified diff: '+++' header missing preceding '---' header."
                )
            new_target = _validate_header_path(line[4:] if len(line) >= 4 else "", "b/")
            if old_is_dev_null and new_target is None:
                raise MalformedModelOutputError(
                    "Malformed unified diff: both old and new file paths cannot be /dev/null."
                )
            if expected_git_paths is not None:
                if (old_is_dev_null or new_target is None) and (
                    expected_git_paths[0] != expected_git_paths[1]
                ):
                    raise MalformedModelOutputError(
                        "Malformed unified diff: /dev/null header conflicts with diff --git paths."
                    )
                if new_target is not None and new_target != expected_git_paths[1]:
                    raise MalformedModelOutputError(
                        "Malformed unified diff: '+++' header path does not match diff --git header."
                    )
            _record(new_target)
            pending_old_header = False
            saw_plus_minus = True
            file_section_needs_hunk = True
            continue

        if line.startswith("@@"):
            if not has_file_context or pending_old_header:
                raise MalformedModelOutputError(
                    "Malformed unified diff: hunk header without valid file headers."
                )
            remaining_old, remaining_new = _parse_hunk_counts(line)
            in_hunk = True
            can_expect_no_newline = False
            file_section_needs_hunk = False
            saw_plus_minus = False
            hunk_count += 1
            continue

        raise MalformedModelOutputError(
            "Malformed unified diff: unexpected content outside hunk."
        )

    if in_hunk:
        raise MalformedModelOutputError(
            "Malformed unified-diff hunk: truncated hunk ended before declared line counts were consumed."
        )
    if pending_old_header or file_section_needs_hunk or hunk_count == 0:
        raise MalformedModelOutputError(
            "Malformed unified diff: incomplete diff structure."
        )

    return observed_paths


def _parse_suggested_fix(
    value: Any, extra_secrets: tuple[str, ...]
) -> tuple[SuggestedFix | None, list[str]]:
    if value is None:
        return None, []
    if not isinstance(value, Mapping):
        raise MalformedModelOutputError("Field 'suggested_fix' must be an object or null.")

    explanation = value.get("explanation")
    if not isinstance(explanation, str) or not explanation.strip():
        raise MalformedModelOutputError("Field 'suggested_fix.explanation' must be non-empty.")

    patch_diff = value.get("patch_diff")
    if patch_diff is not None and not isinstance(patch_diff, str):
        raise MalformedModelOutputError("Field 'suggested_fix.patch_diff' must be a string or null.")
    cleaned_diff = (
        patch_diff.strip("\r\n")
        if isinstance(patch_diff, str) and patch_diff.strip()
        else None
    )
    if cleaned_diff is not None and "\x00" in cleaned_diff:
        raise MalformedModelOutputError(
            "Patch diff contains null bytes, which are not allowed."
        )
    if cleaned_diff is not None and contains_patch_secret(cleaned_diff, extra_secrets):
        raise MalformedModelOutputError(
            "Suggested patch_diff contained a detected secret or credential and was rejected."
        )
    diff_paths = _validate_patch_diff_paths(cleaned_diff) if cleaned_diff is not None else []

    raw_target_files = _parse_string_list(
        value.get("target_files", []), "suggested_fix.target_files", extra_secrets
    )
    target_files: list[str] = []
    for path in raw_target_files:
        try:
            target_files.append(validate_relative_patch_path(path))
        except ValueError as exc:
            raise MalformedModelOutputError(
                f"Unsafe path in suggested_fix.target_files: {exc}"
            ) from exc

    candidate_paths: list[str] = []
    for path in [*target_files, *diff_paths]:
        if path not in candidate_paths:
            candidate_paths.append(path)

    return (
        SuggestedFix(
            explanation=_scrub_text(explanation.strip(), extra_secrets),
            patch_diff=cleaned_diff,
            target_files=target_files,
            requires_retest=True,
        ),
        candidate_paths,
    )


def _find_unsupported_target_files(
    candidate_paths: list[str],
    request: FailureAnalysisRequest,
) -> list[str]:
    """Return suggested file paths not directly observed in the supplied request context."""
    if not candidate_paths:
        return []

    haystack = "\n".join(
        part.replace("\\", "/")
        for part in (
            request.file_path,
            request.test_name,
            request.failure_message,
            request.logs,
            request.code_snippet,
            request.code_diff,
        )
        if part
    )
    if not haystack:
        return list(candidate_paths)

    unsupported: list[str] = []
    for target in candidate_paths:
        escaped = re.escape(target)
        pattern = re.compile(
            rf"(?:^|[\s\"'`(\[{{,;:=<>]|(?:\./|a/|b/)"
            rf"|(?:^|[\s\"'`(\[{{,;:=<>])(?:[A-Za-z]:)?/(?:[^\s\"'`)\]}},;:<>\r\n]*/)?)"
            rf"{escaped}"
            rf"(?:$|[\s\"'`)\]}},;:<>\r\n])"
        )
        if pattern.search(haystack) is None:
            unsupported.append(target)
    return unsupported


def _parse_model_output(
    raw_output: str,
    *,
    extra_secrets: tuple[str, ...],
) -> tuple[
    str,
    list[EvidenceItem],
    str,
    list[str],
    ConfidenceLevel,
    SuggestedFix | None,
    list[str],
    list[str],
]:
    cleaned_json = _strip_code_fence(raw_output)
    try:
        parsed = json.loads(cleaned_json)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Model output was not valid JSON: {exc}") from exc

    if not isinstance(parsed, Mapping):
        raise MalformedModelOutputError("Model output JSON must be an object.")

    summary = parsed.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise MalformedModelOutputError("Field 'summary' must be a non-empty string.")

    likely_cause = parsed.get("likely_cause")
    if not isinstance(likely_cause, str) or not likely_cause.strip():
        raise MalformedModelOutputError("Field 'likely_cause' must be a non-empty string.")

    confidence_raw = parsed.get("confidence")
    if not isinstance(confidence_raw, str) or confidence_raw not in VALID_CONFIDENCE_LEVELS:
        raise MalformedModelOutputError(
            "Field 'confidence' must be one of 'high', 'medium', or 'low'."
        )
    confidence: ConfidenceLevel = confidence_raw  # type: ignore[assignment]

    observed_evidence = _parse_evidence(parsed.get("observed_evidence"), extra_secrets)
    alternative_causes = _parse_string_list(
        parsed.get("alternative_causes", []), "alternative_causes", extra_secrets
    )
    suggested_fix, candidate_paths = _parse_suggested_fix(
        parsed.get("suggested_fix"), extra_secrets
    )
    limitations = _parse_string_list(parsed.get("limitations", []), "limitations", extra_secrets)

    return (
        _scrub_text(summary.strip(), extra_secrets),
        observed_evidence,
        _scrub_text(likely_cause.strip(), extra_secrets),
        alternative_causes,
        confidence,
        suggested_fix,
        limitations,
        candidate_paths,
    )


def _error_response(
    *,
    status: AnalysisStatus,
    code: ErrorCode,
    message: str,
    retryable: bool,
    run_id: str | None,
    model: str | None,
    truncated_fields: list[str] | None = None,
    secrets_redacted: bool = False,
    latency_ms: int | None = None,
) -> FailureAnalysisResponse:
    return FailureAnalysisResponse(
        status=status,
        run_id=run_id,
        summary=message,
        observed_evidence=[],
        likely_cause="",
        alternative_causes=[],
        confidence="none",
        suggested_fix=None,
        limitations=[message],
        error=AnalysisError(code=code, message=message, retryable=retryable),
        meta=AnalysisMeta(
            provider="gemini",
            model=model,
            truncated_fields=truncated_fields or [],
            secrets_redacted=secrets_redacted,
            latency_ms=latency_ms,
        ),
    )


class FailureAnalysisService:
    """Backend service callable by Member 1's API to analyze test failures."""

    def __init__(
        self,
        *,
        config: GeminiConfig | None = None,
        client: AnalysisModelClient | None = None,
        bounds: ContextBounds | None = None,
    ) -> None:
        self._config = config or GeminiConfig.from_env()
        self._client = client or GeminiClient(self._config)
        self._bounds = bounds or ContextBounds()

    def analyze(
        self,
        request_or_payload: FailureAnalysisRequest | Mapping[str, Any],
    ) -> FailureAnalysisResponse:
        """Analyze a bounded test failure and return a structured response or error state."""
        extra_secrets = (self._config.api_key,) if self._config.api_key else ()
        raw_run_id = (
            request_or_payload.run_id
            if isinstance(request_or_payload, FailureAnalysisRequest)
            else request_or_payload.get("run_id")
            if isinstance(request_or_payload, Mapping)
            and isinstance(request_or_payload.get("run_id"), str)
            else None
        )
        safe_raw_run_id = (
            _scrub_text(raw_run_id.replace("\x00", "").strip(), extra_secrets)[
                : self._bounds.max_run_id_chars
            ]
            or None
            if raw_run_id is not None
            else None
        )

        try:
            request = (
                request_or_payload
                if isinstance(request_or_payload, FailureAnalysisRequest)
                else FailureAnalysisRequest.from_dict(request_or_payload)
            )
        except RequestValidationError as exc:
            return _error_response(
                status="error",
                code="INVALID_REQUEST",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=False,
                run_id=safe_raw_run_id,
                model=self._config.model,
            )

        context: BoundedContext = prepare_bounded_context(
            request,
            bounds=self._bounds,
            extra_secrets=extra_secrets,
        )

        if not self._config.is_configured:
            return _error_response(
                status="unavailable",
                code="MISSING_API_KEY",
                message="Failure analysis is unavailable because GEMINI_API_KEY is not configured.",
                retryable=False,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
            )

        user_prompt = build_user_prompt(context)
        started = time.monotonic()

        try:
            raw_output = self._client.generate_analysis(user_prompt)
            latency_ms = int((time.monotonic() - started) * 1000)
        except GeminiMissingKeyError as exc:
            return _error_response(
                status="unavailable",
                code="MISSING_API_KEY",
                message=str(exc),
                retryable=False,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
            )
        except GeminiQuotaError as exc:
            return _error_response(
                status="unavailable",
                code="QUOTA_EXCEEDED",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=True,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except GeminiTimeoutError as exc:
            return _error_response(
                status="unavailable",
                code="TIMEOUT",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=True,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except GeminiAuthError as exc:
            return _error_response(
                status="error",
                code="PROVIDER_AUTH_ERROR",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=False,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except GeminiNetworkError as exc:
            return _error_response(
                status="unavailable",
                code="NETWORK_ERROR",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=True,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=int((time.monotonic() - started) * 1000),
            )
        except GeminiProviderError as exc:
            return _error_response(
                status="unavailable" if exc.retryable else "error",
                code="PROVIDER_ERROR",
                message=_scrub_text(str(exc), extra_secrets),
                retryable=exc.retryable,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=int((time.monotonic() - started) * 1000),
            )

        try:
            (
                summary,
                observed_evidence,
                likely_cause,
                alternative_causes,
                confidence,
                suggested_fix,
                limitations,
                candidate_target_paths,
            ) = _parse_model_output(raw_output, extra_secrets=extra_secrets)
        except MalformedModelOutputError as exc:
            return _error_response(
                status="error",
                code="MALFORMED_MODEL_OUTPUT",
                message=_scrub_text(
                    f"Gemini returned malformed analysis output: {exc}",
                    extra_secrets,
                ),
                retryable=True,
                run_id=context.run_id,
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=latency_ms,
            )

        if not observed_evidence:
            if confidence in ("high", "medium"):
                confidence = "low"
            if NO_EVIDENCE_LIMITATION not in limitations:
                limitations.append(NO_EVIDENCE_LIMITATION)

        unsupported_targets = _find_unsupported_target_files(candidate_target_paths, request)
        if unsupported_targets:
            limitations.append(
                "Suggested target file(s) were not directly observed in the supplied "
                "failure context (verify repository paths before applying changes): "
                + ", ".join(unsupported_targets)
                + "."
            )

        if context.truncated_fields:
            limitations.append(
                "Input context was bounded; truncated fields: "
                + ", ".join(context.truncated_fields)
                + "."
            )
        if context.secrets_redacted:
            limitations.append(
                "Potential secrets detected in input were redacted before analysis."
            )
        if UNVERIFIED_LIMITATION not in limitations:
            limitations.append(UNVERIFIED_LIMITATION)

        return FailureAnalysisResponse(
            status="ok",
            run_id=context.run_id,
            summary=summary,
            observed_evidence=observed_evidence,
            likely_cause=likely_cause,
            alternative_causes=alternative_causes,
            confidence=confidence,
            suggested_fix=suggested_fix,
            limitations=limitations,
            error=None,
            meta=AnalysisMeta(
                provider="gemini",
                model=self._config.model,
                truncated_fields=context.truncated_fields,
                secrets_redacted=context.secrets_redacted,
                latency_ms=latency_ms,
            ),
        )


def analyze_failure(
    request_or_payload: FailureAnalysisRequest | Mapping[str, Any],
    *,
    config: GeminiConfig | None = None,
    client: AnalysisModelClient | None = None,
    bounds: ContextBounds | None = None,
) -> FailureAnalysisResponse:
    """Analyze a single test failure using environment-configured Gemini settings."""
    service = FailureAnalysisService(config=config, client=client, bounds=bounds)
    return service.analyze(request_or_payload)


def analyze_failure_dict(
    request_or_payload: FailureAnalysisRequest | Mapping[str, Any],
    *,
    config: GeminiConfig | None = None,
    client: AnalysisModelClient | None = None,
    bounds: ContextBounds | None = None,
) -> dict[str, Any]:
    """Convenience entrypoint returning a JSON-serializable dictionary for Member 1's API."""
    return analyze_failure(
        request_or_payload,
        config=config,
        client=client,
        bounds=bounds,
    ).to_dict()
