"""Safe logging configuration with secret redaction."""

from __future__ import annotations

import logging
import re

_BEARER_RE = re.compile(r"(Bearer\s+)[^\s,;\"']+", re.IGNORECASE)
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^:\s/@]+:)[^@\s/]+(@)")


def sanitize_log_text(text: str) -> str:
    """Redact bearer tokens and URL passwords from log text."""
    redacted = _BEARER_RE.sub(r"\1[REDACTED]", text)
    return _URL_CREDS_RE.sub(r"\1[REDACTED]\2", redacted)


class SensitiveDataFilter(logging.Filter):
    """Logging filter that strips secrets from formatted log records."""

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
