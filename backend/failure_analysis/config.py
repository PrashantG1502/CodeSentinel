"""Configuration loader and validators for Gemini-powered failure analysis."""

from __future__ import annotations

import math
import os
import urllib.parse
from dataclasses import dataclass, field
from typing import Mapping

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_TIMEOUT_SECONDS = 20.0
MAX_TIMEOUT_SECONDS = 120.0
DEFAULT_MAX_OUTPUT_TOKENS = 2048
MAX_ALLOWED_OUTPUT_TOKENS = 8192

_LOCAL_DEV_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

_PLACEHOLDER_PREFIXES = (
    "your-",
    "replace-",
    "changeme",
    "placeholder",
    "<",
)


def _is_placeholder_or_empty(value: str | None) -> bool:
    if value is None:
        return True
    normalized = value.strip()
    if not normalized:
        return True
    lowered = normalized.lower()
    return any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES)


def _parse_timeout(raw: str | None, default: float = DEFAULT_TIMEOUT_SECONDS) -> float:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = float(raw)
    except ValueError:
        return default
    if math.isfinite(parsed) and 0 < parsed <= MAX_TIMEOUT_SECONDS:
        return parsed
    return default


def _parse_max_output_tokens(
    raw: str | None,
    default: int = DEFAULT_MAX_OUTPUT_TOKENS,
) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw)
    except ValueError:
        return default
    if 1 <= parsed <= MAX_ALLOWED_OUTPUT_TOKENS:
        return parsed
    return default


def normalize_model_name(model: str) -> str:
    """Normalize a Gemini model identifier, stripping an optional `models/` prefix."""
    stripped = model.strip()
    if stripped.startswith("models/"):
        stripped = stripped[len("models/") :].strip()
    return stripped or DEFAULT_GEMINI_MODEL


def validate_base_url(base_url: str) -> str:
    """Require HTTPS for remote Gemini endpoints; allow HTTP only for local dev."""
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        raise ValueError("Gemini API base URL must not be empty.")

    parsed = urllib.parse.urlparse(cleaned)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Gemini API base URL must not contain embedded credentials.")

    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError("Gemini API base URL must include a valid hostname.")

    if scheme == "https":
        return cleaned
    if scheme == "http" and host in _LOCAL_DEV_HOSTS:
        return cleaned

    raise ValueError(
        "Gemini API base URL must use HTTPS (HTTP is permitted only for "
        "localhost, 127.0.0.1, or ::1)."
    )


def _resolve_default_environ() -> Mapping[str, str]:
    """Read Gemini config via shared Pydantic Settings (root `.env` + `os.environ`).

    Falls back to `os.environ` when `app.core.config` is unavailable so
    `failure_analysis` retains zero required third-party runtime dependencies.
    """
    try:
        from app.core.config import Settings
    except ImportError:
        try:
            from backend.app.core.config import Settings
        except ImportError:
            return os.environ
    return Settings().gemini_environ()


@dataclass(frozen=True)
class GeminiConfig:
    """Server-side configuration for calling the Gemini API.

    Secrets are read strictly from environment variables (`GEMINI_API_KEY`)
    and hidden from `repr` output to prevent accidental log exposure.
    """

    api_key: str | None = field(repr=False, default=None)
    model: str = DEFAULT_GEMINI_MODEL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    base_url: str = DEFAULT_GEMINI_BASE_URL
    max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS

    def __post_init__(self) -> None:
        if not isinstance(self.model, str):
            raise ValueError("Gemini model must be a string.")
        object.__setattr__(self, "model", normalize_model_name(self.model))

        if not isinstance(self.base_url, str):
            raise ValueError("Gemini API base URL must be a string.")
        object.__setattr__(self, "base_url", validate_base_url(self.base_url))

        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or not math.isfinite(self.timeout_seconds)
            or not (0 < self.timeout_seconds <= MAX_TIMEOUT_SECONDS)
        ):
            raise ValueError(
                f"Gemini timeout_seconds must be a finite number in (0, {MAX_TIMEOUT_SECONDS}]."
            )

        if (
            isinstance(self.max_output_tokens, bool)
            or not isinstance(self.max_output_tokens, int)
            or not (1 <= self.max_output_tokens <= MAX_ALLOWED_OUTPUT_TOKENS)
        ):
            raise ValueError(
                f"Gemini max_output_tokens must be between 1 and {MAX_ALLOWED_OUTPUT_TOKENS}."
            )

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> GeminiConfig:
        """Build configuration from `GEMINI_API_KEY` and `GEMINI_MODEL` env vars."""
        env = _resolve_default_environ() if environ is None else environ

        raw_key = env.get("GEMINI_API_KEY")
        api_key = None if _is_placeholder_or_empty(raw_key) else raw_key.strip()

        raw_model = env.get("GEMINI_MODEL", "")
        model = normalize_model_name(raw_model)

        timeout_seconds = _parse_timeout(env.get("GEMINI_TIMEOUT_SECONDS"))
        max_output_tokens = _parse_max_output_tokens(env.get("GEMINI_MAX_OUTPUT_TOKENS"))
        raw_base_url = env.get("GEMINI_API_BASE_URL", "").strip()
        base_url = validate_base_url(raw_base_url) if raw_base_url else DEFAULT_GEMINI_BASE_URL

        return cls(
            api_key=api_key,
            model=model,
            timeout_seconds=timeout_seconds,
            base_url=base_url,
            max_output_tokens=max_output_tokens,
        )

    @property
    def is_configured(self) -> bool:
        """Return True when a non-placeholder Gemini API key is available."""
        return self.api_key is not None
