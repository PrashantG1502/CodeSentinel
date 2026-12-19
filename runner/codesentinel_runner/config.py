"""Configuration settings for the CodeSentinel local isolated runner."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlsplit

from codesentinel_contracts.limits import MAX_LOG_EXCERPT_LENGTH
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_RUNNER_DIR = Path(__file__).resolve().parents[1]
_REPO_ROOT = _RUNNER_DIR.parent
DEFAULT_RUNNER_ENV_FILES: tuple[Path, ...] = (
    _REPO_ROOT / ".env",
    _REPO_ROOT / ".env.local",
    _RUNNER_DIR / ".env",
)

_RUNNER_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
_DOCKER_IMAGE_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._:/@-]{0,254}$")


class RunnerConfigurationError(RuntimeError):
    """Raised when required runner configuration is missing or invalid."""


class RunnerSettings(BaseSettings):
    """Environment-driven settings for the CodeSentinel execution runner."""

    model_config = SettingsConfigDict(
        env_file=DEFAULT_RUNNER_ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    runner_id: str = Field(
        default="local-runner-01",
        min_length=1,
        max_length=128,
        validation_alias="RUNNER_ID",
    )
    api_base_url: str = Field(
        default="http://localhost:3001",
        validation_alias="RUNNER_API_BASE_URL",
    )
    runner_auth_token: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="RUNNER_AUTH_TOKEN",
    )

    workdir: Path = Field(
        default=Path("./runner-work"),
        validation_alias="RUNNER_WORKDIR",
    )
    docker_binary: str = Field(
        default="docker",
        min_length=1,
        max_length=256,
        validation_alias="RUNNER_DOCKER_BIN",
    )
    python_image: str = Field(
        default="python:3.12-slim",
        validation_alias="RUNNER_PYTHON_IMAGE",
    )
    node_image: str = Field(
        default="node:20-slim",
        validation_alias="RUNNER_NODE_IMAGE",
    )
    go_image: str = Field(
        default="golang:1.22-alpine",
        validation_alias="RUNNER_GO_IMAGE",
    )

    memory_mb: int = Field(
        default=512, ge=64, le=4096, validation_alias="RUNNER_MEMORY_MB"
    )
    cpu_limit: float = Field(
        default=1.0, ge=0.25, le=8.0, validation_alias="RUNNER_CPU_LIMIT"
    )
    pids_limit: int = Field(
        default=64, ge=16, le=512, validation_alias="RUNNER_PIDS_LIMIT"
    )
    timeout_seconds: int = Field(
        default=60, ge=5, le=600, validation_alias="RUNNER_TIMEOUT_SECONDS"
    )
    clone_timeout_seconds: int = Field(
        default=60, ge=10, le=300, validation_alias="RUNNER_CLONE_TIMEOUT_SECONDS"
    )
    poll_interval_seconds: float = Field(
        default=3.0, ge=0.2, le=60.0, validation_alias="RUNNER_POLL_INTERVAL_SECONDS"
    )
    heartbeat_interval_seconds: float = Field(
        default=15.0,
        ge=1.0,
        le=60.0,
        validation_alias="RUNNER_HEARTBEAT_INTERVAL_SECONDS",
    )
    http_timeout_seconds: float = Field(
        default=10.0, ge=1.0, le=30.0, validation_alias="RUNNER_HTTP_TIMEOUT_SECONDS"
    )
    max_log_bytes: int = Field(
        default=MAX_LOG_EXCERPT_LENGTH,
        ge=1024,
        le=MAX_LOG_EXCERPT_LENGTH,
        validation_alias="MAX_LOG_BYTES",
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("python_image", "node_image", "go_image")
    @classmethod
    def validate_docker_image(cls, value: str) -> str:
        cleaned = value.strip()
        if not _DOCKER_IMAGE_RE.match(cleaned):
            raise ValueError(
                "Container image reference contains invalid or unsafe characters"
            )
        return cleaned

    @field_validator("runner_id")
    @classmethod
    def validate_runner_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not _RUNNER_ID_RE.match(cleaned):
            raise ValueError(
                "runner_id may only contain letters, digits, '.', '_', and '-'"
            )
        return cleaned

    @field_validator("api_base_url")
    @classmethod
    def validate_api_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        parsed = urlsplit(cleaned)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise ValueError("RUNNER_API_BASE_URL must be an http or https URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError(
                "RUNNER_API_BASE_URL must not contain embedded credentials"
            )
        return cleaned

    def require_auth_token(self) -> str:
        """Return configured runner bearer token or fail closed."""
        token = self.runner_auth_token.get_secret_value().strip()
        if not token:
            raise RunnerConfigurationError(
                "RUNNER_AUTH_TOKEN is not configured. Set RUNNER_AUTH_TOKEN before starting the runner."
            )
        return token
