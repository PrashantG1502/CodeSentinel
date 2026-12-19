"""Configuration settings for the CodeSentinel AI analyzer."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_AI_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _AI_DIR.parent
DEFAULT_AI_ENV_FILES: tuple[Path, ...] = (
    _REPO_ROOT / ".env",
    _REPO_ROOT / ".env.local",
    _REPO_ROOT / "backend" / ".env",
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_MODEL_ID_RE = re.compile(r"^[a-zA-Z0-9._:/-]+$")
_GEMINI_MODEL_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
_MAX_BASE_URL_LENGTH = 512


def validate_ai_base_url(value: str) -> str:
    """Validate that AI_BASE_URL is a clean HTTP/HTTPS URL without credentials."""
    stripped = value.strip()
    if not stripped or len(stripped) > _MAX_BASE_URL_LENGTH:
        raise ValueError(f"AI_BASE_URL must be 1..{_MAX_BASE_URL_LENGTH} characters")
    if _CONTROL_CHARS_RE.search(stripped) or any(ch.isspace() for ch in stripped):
        raise ValueError("AI_BASE_URL must not contain whitespace or control characters")
    parsed = urlsplit(stripped)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("AI_BASE_URL must use http or https scheme")
    if not parsed.netloc or not parsed.hostname:
        raise ValueError("AI_BASE_URL must include a valid host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("AI_BASE_URL must not contain embedded credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("AI_BASE_URL must not contain query parameters or fragments")
    return stripped.rstrip("/")


class AiSettings(BaseSettings):
    """Environment-driven settings for the AI findings analyzer."""

    model_config = SettingsConfigDict(
        env_file=DEFAULT_AI_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    provider: Literal["openai", "gemini", "noop"] = Field(
        default="noop",
        validation_alias="AI_PROVIDER",
    )
    api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="AI_API_KEY",
    )
    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GEMINI_API_KEY",
        exclude=True,
    )
    model: str = Field(
        default="gpt-4o-mini",
        min_length=1,
        max_length=128,
        validation_alias="AI_MODEL",
    )
    base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias="AI_BASE_URL",
    )
    timeout_seconds: float = Field(
        default=15.0,
        ge=1.0,
        le=120.0,
        validation_alias="AI_TIMEOUT_SECONDS",
    )
    max_findings: int = Field(
        default=20,
        ge=1,
        le=100,
        validation_alias="AI_MAX_FINDINGS",
    )
    max_log_chars_for_prompt: int = Field(
        default=16_000,
        ge=500,
        le=65_536,
        validation_alias="AI_MAX_LOG_CHARS",
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        return validate_ai_base_url(value)

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped or ".." in stripped or not _MODEL_ID_RE.match(stripped):
            raise ValueError("AI_MODEL contains invalid or unsafe characters")
        return stripped

    @model_validator(mode="after")
    def _apply_provider_defaults_and_checks(self) -> AiSettings:
        if self.provider == "gemini":
            if not self.api_key.get_secret_value().strip():
                fallback_key = self.gemini_api_key.get_secret_value().strip()
                if fallback_key:
                    self.api_key = SecretStr(fallback_key)
            if "model" not in self.model_fields_set:
                self.model = "gemini-3.1-flash-lite"
            if "base_url" not in self.model_fields_set:
                self.base_url = "https://generativelanguage.googleapis.com/v1beta"
            if not _GEMINI_MODEL_ID_RE.match(self.model) or ".." in self.model:
                raise ValueError(
                    "Gemini AI_MODEL may only contain letters, digits, '.', '_', and '-'"
                )
        return self
