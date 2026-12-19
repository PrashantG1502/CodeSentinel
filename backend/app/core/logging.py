"""Safe logging configuration with secret redaction and CRLF neutralization."""

from __future__ import annotations

import logging
import re

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_BASIC_AUTH_RE = re.compile(r"(Basic\s+)[A-Za-z0-9+/=]+", re.IGNORECASE)
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:\s/@]+:)[^@\s/]+(@)")
_KEY_VALUE_SECRET_RE = re.compile(
    r"(\b(?:token|access_token|client_secret|api_key|jwt_secret|session_secret|github_token_encryption_key)\s*[=:]\s*)[^\s&\"';]+",
    re.IGNORECASE,
)
_KNOWN_TOKEN_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{10,}|gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})\b"
)


def sanitize_log_text(text: str) -> str:
    """Redact credentials/tokens and neutralize CRLF characters in log text."""
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", text)
    redacted = _BASIC_AUTH_RE.sub(r"\1[REDACTED]", redacted)
    redacted = _URL_CREDS_RE.sub(r"\1[REDACTED]\2", redacted)
    redacted = _KEY_VALUE_SECRET_RE.sub(r"\1[REDACTED]", redacted)
    redacted = _KNOWN_TOKEN_RE.sub("[REDACTED]", redacted)
    return redacted.replace("\r", " ").replace("\n", " ")


class SensitiveDataFilter(logging.Filter):
    """Logging filter that strips secrets and line breaks from formatted log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        sanitized = sanitize_log_text(message)
        if sanitized != message:
            record.msg = sanitized
            record.args = ()
        return True


def configure_logging(level_name: str = "INFO") -> None:
    """Configure root application logger with secret-redacting filter."""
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
