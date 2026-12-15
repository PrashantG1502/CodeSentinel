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
from .sanitizer import BoundedContext, ContextBounds, prepare_bounded_context, redact_secrets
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


class AnalysisModelClient(Protocol):
    """Protocol satisfied by GeminiClient and test doubles."""

    def generate_analysis(self, user_prompt: str) -> str: ...


class MalformedModelOutputError(ValueError):
    """Raised when the model response cannot be parsed or fails schema checks."""


_FENCE_OPEN_RE = re.compile(r"^```(?:json)?\s*", re.IGNORECASE)
_HUNK_HEADER_RE = re.compile(r"^@@\s+-\d+(?:,(\d+))?\s+\+\d+(?:,(\d+))?\s+@@")


def _strip_code_fence(raw_text: str) -> str:
    stripped = raw_text.strip()
    if not stripped.startswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) == 1:
        inner = _FENCE_OPEN_RE.sub("", stripped, count=1)
        if inner.endswith("```"):
            return inner[:-3].strip()
        return stripped

    for idx in range(1, len(lines)):
        if lines[idx].strip() == "```":
            return "\n".join(lines[1:idx]).strip()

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


def _validate_diff_git_header(line: str) -> None:
    rest = line[len("diff --git ") :].strip()
    if not rest:
        return
    try:
        tokens = shlex.split(rest)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Malformed diff --git header: {exc}") from exc
    if len(tokens) < 2:
        raise MalformedModelOutputError("Malformed diff --git header: expected two paths.")
    old_path = _strip_diff_prefix(tokens[0], "a/")
    new_path = _strip_diff_prefix(tokens[1], "b/")
    try:
        validate_relative_patch_path(old_path, allow_dev_null=True)
        validate_relative_patch_path(new_path, allow_dev_null=True)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Unsafe path in suggested patch_diff: {exc}") from exc


def _parse_hunk_counts(line: str) -> tuple[bool, int, int]:
    match = _HUNK_HEADER_RE.match(line)
    if match is None:
        return False, 0, 0
    old_count = int(match.group(1)) if match.group(1) is not None else 1
    new_count = int(match.group(2)) if match.group(2) is not None else 1
    return True, old_count, new_count


def _validate_header_path(raw_target: str, expected_prefix: str) -> None:
    path = _strip_diff_prefix(raw_target, expected_prefix)
    try:
        validate_relative_patch_path(path, allow_dev_null=True)
    except ValueError as exc:
        raise MalformedModelOutputError(f"Unsafe path in suggested patch_diff: {exc}") from exc


def _validate_patch_diff_paths(patch_diff: str) -> None:
    """Validate file header paths inside a unified diff against unsafe paths."""
    in_hunk = False
    has_counts = False
    remaining_old = 0
    remaining_new = 0

    for line in patch_diff.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
            has_counts = False
            remaining_old = 0
            remaining_new = 0
            _validate_diff_git_header(line)
            continue

        if line.startswith("@@ ") or line == "@@":
            has_counts, remaining_old, remaining_new = _parse_hunk_counts(line)
            in_hunk = (not has_counts) or (remaining_old > 0 or remaining_new > 0)
            continue

        if in_hunk:
            if has_counts:
                if line.startswith("\\"):
                    pass
                elif line.startswith("-"):
                    remaining_old = max(0, remaining_old - 1)
                elif line.startswith("+"):
                    remaining_new = max(0, remaining_new - 1)
                else:
                    remaining_old = max(0, remaining_old - 1)
                    remaining_new = max(0, remaining_new - 1)
                if remaining_old == 0 and remaining_new == 0:
                    in_hunk = False
                    has_counts = False
            continue

        if line.startswith("--- "):
            _validate_header_path(line[4:], "a/")
        elif line.startswith("+++ "):
            _validate_header_path(line[4:], "b/")


def _parse_suggested_fix(value: Any, extra_secrets: tuple[str, ...]) -> SuggestedFix | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise MalformedModelOutputError("Field 'suggested_fix' must be an object or null.")

    explanation = value.get("explanation")
    if not isinstance(explanation, str) or not explanation.strip():
        raise MalformedModelOutputError("Field 'suggested_fix.explanation' must be non-empty.")

    patch_diff = value.get("patch_diff")
    if patch_diff is not None and not isinstance(patch_diff, str):
        raise MalformedModelOutputError("Field 'suggested_fix.patch_diff' must be a string or null.")
    cleaned_diff = (
        _scrub_text(patch_diff.strip(), extra_secrets)
        if isinstance(patch_diff, str) and patch_diff.strip()
        else None
    )
    if cleaned_diff is not None:
        _validate_patch_diff_paths(cleaned_diff)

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

    return SuggestedFix(
        explanation=_scrub_text(explanation.strip(), extra_secrets),
        patch_diff=cleaned_diff,
        target_files=target_files,
        requires_retest=True,
    )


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
    suggested_fix = _parse_suggested_fix(parsed.get("suggested_fix"), extra_secrets)
    limitations = _parse_string_list(parsed.get("limitations", []), "limitations", extra_secrets)

    return (
        _scrub_text(summary.strip(), extra_secrets),
        observed_evidence,
        _scrub_text(likely_cause.strip(), extra_secrets),
        alternative_causes,
        confidence,
        suggested_fix,
        limitations,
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
