"""Context bounding and secret redaction for untrusted failure inputs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from .schemas import FailureAnalysisRequest

_SENSITIVE_KEY_NAME = (
    r"(?:GEMINI_API_KEY|GOOGLE_CLIENT_SECRET|GITHUB_CLIENT_SECRET|"
    r"SESSION_SECRET|JWT_SECRET|API_SIGNING_KEY|RUNNER_DISPATCH_TOKEN|"
    r"RUNNER_CALLBACK_SECRET|DATABASE_URL|REDIS_URL|SENTRY_DSN|POSTHOG_KEY|"
    r"AWS_SECRET_ACCESS_KEY|PRIVATE_KEY|"
    r"[A-Za-z0-9_]*(?:API_KEY|CLIENT_SECRET|AUTH_TOKEN|ACCESS_TOKEN|"
    r"PRIVATE_KEY|PASSWORD|PASSWD|SECRET))"
)

_SECRET_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Multiline and truncated PEM private key blocks.
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?"
            r"-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        "[REDACTED]",
    ),
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----\s*[A-Za-z0-9+/=\r\n]{16,}"
        ),
        "[REDACTED]",
    ),
    # Connection strings and URLs containing embedded user:password@host credentials.
    (
        re.compile(
            r"(?i)\b((?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|"
            r"rediss?|amqps?|https?)://[^:\s/@]+:)([^@\s]+)(@)"
        ),
        r"\1[REDACTED]\3",
    ),
    # Common provider API keys, tokens, and JWTs.
    (re.compile(r"AIza[0-9A-Za-z_-]{20,}"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}"), "[REDACTED]"),
    (re.compile(r"\bgithub_pat_[0-9A-Za-z_]{20,}"), "[REDACTED]"),
    (re.compile(r"\bGOCSPX-[0-9A-Za-z_-]{12,}"), "[REDACTED]"),
    (re.compile(r"\bsk-[0-9A-Za-z_-]{20,}"), "[REDACTED]"),
    (re.compile(r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{16,}"), "[REDACTED]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}"), "[REDACTED]"),
    (
        re.compile(
            r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
        ),
        "[REDACTED]",
    ),
    # Sensitive HTTP headers and auth schemes.
    (re.compile(r"(?i)(x-goog-api-key\s*:\s*)(?!\[REDACTED\])\S+"), r"\1[REDACTED]"),
    (
        re.compile(
            r"(?i)(authorization\s*:\s*(?:bearer|basic)\s+)(?!\[REDACTED\])\S+"
        ),
        r"\1[REDACTED]",
    ),
    (re.compile(r"\b(?:Bearer|Basic)\s+[0-9A-Za-z._+/=-]{16,}"), "[REDACTED]"),
    # Quoted, unclosed-quoted, and unquoted env / config secret assignments.
    (
        re.compile(
            rf"(?i)\b({_SENSITIVE_KEY_NAME})\s*=\s*(['\"])(?!\[REDACTED\])(?:\\.|(?!\2).)+\2"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(
            rf"(?i)\b({_SENSITIVE_KEY_NAME})\s*=\s*['\"](?!\[REDACTED\])[^\r\n]+"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(
            rf"(?i)\b({_SENSITIVE_KEY_NAME})\s*=\s*(?!\[REDACTED\])[^\s'\"`;,]+"
        ),
        r"\1=[REDACTED]",
    ),
    (
        re.compile(
            rf"(?i)([\"']?)({_SENSITIVE_KEY_NAME})\1\s*:\s*([\"'])(?!\[REDACTED\])(?:\\.|(?!\3).)+\3"
        ),
        r"\1\2\1: [REDACTED]",
    ),
    (
        re.compile(
            rf"(?i)([\"']?)({_SENSITIVE_KEY_NAME})\1\s*:\s*['\"](?!\[REDACTED\])[^\r\n]+"
        ),
        r"\1\2\1: [REDACTED]",
    ),
    (
        re.compile(
            rf"(?i)([\"']?)({_SENSITIVE_KEY_NAME})\1\s*:[ \t]*(?!\[REDACTED\])(?![\"'])(?![{{\[\r\n#])[^\s'\"`,}}\]#]+"
        ),
        r"\1\2\1: [REDACTED]",
    ),
)


@dataclass(frozen=True)
class ContextBounds:
    """Character limits ensuring only minimal relevant failure context is sent."""

    max_test_name_chars: int = 300
    max_message_chars: int = 2_000
    max_log_chars: int = 6_000
    max_snippet_chars: int = 4_000
    max_diff_chars: int = 4_000
    max_file_path_chars: int = 300
    max_language_chars: int = 64
    max_run_id_chars: int = 128


@dataclass(frozen=True)
class BoundedContext:
    """Sanitized and bounded failure context ready for prompt assembly."""

    test_name: str
    failure_message: str
    logs: str
    code_snippet: str
    code_diff: str
    file_path: str | None
    language: str | None
    exit_code: int | None
    run_id: str | None
    truncated_fields: list[str]
    secrets_redacted: bool


def redact_secrets(text: str, extra_secrets: Sequence[str] = ()) -> tuple[str, bool]:
    """Scrub likely API keys, tokens, credentials, and known secrets from text."""
    if not text:
        return text, False

    redacted = text
    changed = False

    for secret in extra_secrets:
        if secret and len(secret) >= 6 and secret in redacted:
            redacted = redacted.replace(secret, "[REDACTED]")
            changed = True

    for pattern, replacement in _SECRET_REPLACEMENTS:
        new_text, count = pattern.subn(replacement, redacted)
        if count > 0 and new_text != redacted:
            redacted = new_text
            changed = True

    return redacted, changed


def bound_text(text: str, max_chars: int, *, keep_tail: bool = False) -> tuple[str, bool]:
    """Truncate text deterministically to at most `max_chars` characters."""
    if max_chars <= 0:
        return "", bool(text)
    if len(text) <= max_chars:
        return text, False

    if keep_tail:
        marker = f"[... truncated {len(text) - max_chars} earlier chars ...]\n"
        if max_chars <= len(marker):
            if max_chars <= 3:
                return text[-max_chars:], True
            return "..." + text[-(max_chars - 3):], True
        budget = max_chars - len(marker)
        return marker + text[-budget:], True

    marker = f"\n[... truncated {len(text) - max_chars} trailing chars ...]"
    if max_chars <= len(marker):
        if max_chars <= 3:
            return text[:max_chars], True
        return text[: max_chars - 3] + "...", True
    budget = max_chars - len(marker)
    return text[:budget] + marker, True


def prepare_bounded_context(
    request: FailureAnalysisRequest,
    *,
    bounds: ContextBounds | None = None,
    extra_secrets: Sequence[str] = (),
) -> BoundedContext:
    """Redact secrets and enforce size caps on all untrusted input fields."""
    cfg = bounds or ContextBounds()
    truncated_fields: list[str] = []
    any_redacted = False

    def _clean_and_bound(
        name: str,
        value: str,
        limit: int,
        *,
        keep_tail: bool = False,
    ) -> str:
        nonlocal any_redacted
        cleaned, redacted = redact_secrets(value, extra_secrets)
        any_redacted = any_redacted or redacted
        bounded, truncated = bound_text(cleaned, limit, keep_tail=keep_tail)
        if truncated:
            truncated_fields.append(name)
        return bounded

    test_name = _clean_and_bound("test_name", request.test_name.strip(), cfg.max_test_name_chars)
    failure_message = _clean_and_bound(
        "failure_message", request.failure_message, cfg.max_message_chars
    )
    logs = _clean_and_bound("logs", request.logs, cfg.max_log_chars, keep_tail=True)
    code_snippet = _clean_and_bound(
        "code_snippet", request.code_snippet, cfg.max_snippet_chars
    )
    code_diff = _clean_and_bound("code_diff", request.code_diff, cfg.max_diff_chars)

    file_path: str | None = None
    if request.file_path is not None:
        cleaned_fp = _clean_and_bound("file_path", request.file_path, cfg.max_file_path_chars)
        file_path = cleaned_fp or None

    language: str | None = None
    if request.language is not None:
        cleaned_lang = _clean_and_bound("language", request.language, cfg.max_language_chars)
        language = cleaned_lang or None

    run_id: str | None = None
    if request.run_id is not None:
        cleaned_run_id = _clean_and_bound("run_id", request.run_id, cfg.max_run_id_chars)
        run_id = cleaned_run_id or None

    return BoundedContext(
        test_name=test_name,
        failure_message=failure_message,
        logs=logs,
        code_snippet=code_snippet,
        code_diff=code_diff,
        file_path=file_path,
        language=language,
        exit_code=request.exit_code,
        run_id=run_id,
        truncated_fields=truncated_fields,
        secrets_redacted=any_redacted,
    )
