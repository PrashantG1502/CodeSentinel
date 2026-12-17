"""Safe logging utilities that redact runner tokens and embedded URL credentials."""

from __future__ import annotations

import logging
import re
from threading import Lock

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_BASIC_RE = re.compile(r"(Basic\s+)[A-Za-z0-9+/=]+", re.IGNORECASE)
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:\s/@]+:)[^@\s/]+(@)")
_KNOWN_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})\b"
)
_SECRET_LOCK = Lock()
_REGISTERED_SECRETS: set[str] = set()


def register_redacted_secret(secret: str) -> None:
    """Register a runtime secret string so it is scrubbed from all logs."""
    cleaned = secret.strip()
    if len(cleaned) >= 4:
        with _SECRET_LOCK:
            _REGISTERED_SECRETS.add(cleaned)


def clear_redacted_secrets() -> None:
    """Clear registered secrets (intended for unit test isolation)."""
    with _SECRET_LOCK:
        _REGISTERED_SECRETS.clear()


def sanitize_log_text(text: str) -> str:
    """Scrub bearer tokens, URL credentials, and registered secrets from text."""
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", text)
    redacted = _BASIC_RE.sub(r"\1[REDACTED]", redacted)
    redacted = _URL_CREDS_RE.sub(r"\1[REDACTED]\2", redacted)
    redacted = _KNOWN_TOKEN_RE.sub("[REDACTED]", redacted)
    with _SECRET_LOCK:
        secrets_snapshot = tuple(_REGISTERED_SECRETS)
    for secret in secrets_snapshot:
        if secret in redacted:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


class SensitiveDataFilter(logging.Filter):
    """Logging filter preventing secret exposure in log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        sanitized = sanitize_log_text(message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True


def configure_logging(level_name: str = "INFO") -> None:
    """Configure runner logging with the secret-redacting filter."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        root_logger.addHandler(handler)

    for handler in root_logger.handlers:
        if not any(isinstance(f, SensitiveDataFilter) for f in handler.filters):
            handler.addFilter(SensitiveDataFilter())
