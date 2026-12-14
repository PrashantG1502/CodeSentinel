"""Safe logging utilities redacting AI API keys and bearer tokens."""

from __future__ import annotations

from collections import OrderedDict
import logging
import re
from threading import Lock

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_API_KEY_PATTERNS = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{10,}|x-goog-api-key:\s*[^\s,;]+|gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})",
    re.IGNORECASE,
)
_URL_CREDENTIALS_RE = re.compile(r"(https?://)[^\s/@:]+:[^\s/@]+@", re.IGNORECASE)
_CRLF_AND_CONTROL_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]+")
_NON_NEWLINE_CONTROL_RE = re.compile(r"[\r\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+")
_MAX_REGISTERED_SECRETS = 64
_SECRET_LOCK = Lock()
_REGISTERED_SECRETS: OrderedDict[str, None] = OrderedDict()


def register_ai_secret(secret: str) -> None:
    """Register an AI provider key for redaction using a bounded LRU cache."""
    cleaned = secret.strip()
    if len(cleaned) >= 4:
        with _SECRET_LOCK:
            if cleaned in _REGISTERED_SECRETS:
                _REGISTERED_SECRETS.move_to_end(cleaned)
            else:
                _REGISTERED_SECRETS[cleaned] = None
                while len(_REGISTERED_SECRETS) > _MAX_REGISTERED_SECRETS:
                    _REGISTERED_SECRETS.popitem(last=False)


def unregister_ai_secret(secret: str) -> None:
    """Remove a previously registered secret from the redaction cache."""
    cleaned = secret.strip()
    if not cleaned:
        return
    with _SECRET_LOCK:
        _REGISTERED_SECRETS.pop(cleaned, None)


def clear_ai_secrets() -> None:
    """Clear registered secrets (for isolated tests)."""
    with _SECRET_LOCK:
        _REGISTERED_SECRETS.clear()


def sanitize_ai_text(
    text: str,
    *,
    preserve_newlines: bool = False,
    extra_secrets: tuple[str, ...] = (),
) -> str:
    """Scrub API keys, bearer tokens, URL creds, and CRLF/control chars from text."""
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", text)
    redacted = _API_KEY_PATTERNS.sub("[REDACTED]", redacted)
    redacted = _URL_CREDENTIALS_RE.sub(r"\1[REDACTED]@", redacted)
    with _SECRET_LOCK:
        secrets_snapshot = tuple(_REGISTERED_SECRETS.keys())
    combined_secrets = (*secrets_snapshot, *(s.strip() for s in extra_secrets if s and s.strip()))
    for secret in sorted(set(combined_secrets), key=len, reverse=True):
        if len(secret) >= 4 and secret in redacted:
            redacted = redacted.replace(secret, "[REDACTED]")
    if preserve_newlines:
        redacted = _NON_NEWLINE_CONTROL_RE.sub("", redacted)
    else:
        redacted = _CRLF_AND_CONTROL_RE.sub(" ", redacted).strip()
    return redacted


class AiSensitiveDataFilter(logging.Filter):
    """Logging filter removing AI secrets from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        sanitized = sanitize_ai_text(message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True
