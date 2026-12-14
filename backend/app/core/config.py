"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from codesentinel_contracts.limits import MAX_LOG_EXCERPT_LENGTH
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigurationError(RuntimeError):
    """Raised when required backend configuration is missing or invalid."""


def normalize_postgres_url(raw_url: str) -> str:
    """Validate and normalize a PostgreSQL connection URL for SQLAlchemy + psycopg."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise ConfigurationError(
            "DATABASE_URL is not configured. Set a PostgreSQL connection URL, e.g. "
            "postgresql+psycopg://postgres:postgres@localhost:5432/codesentinel."
        )

    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme in {"postgres", "postgresql"}:
        target_scheme = "postgresql+psycopg"
    elif scheme == "postgresql+psycopg":
        target_scheme = "postgresql+psycopg"
    else:
        raise ConfigurationError(
            f"Unsupported DATABASE_URL scheme {parsed.scheme!r}. "
            "CodeSentinel backend requires PostgreSQL (postgresql:// or postgresql+psycopg://)."
        )

    if not parsed.hostname or not parsed.path.lstrip("/"):
        raise ConfigurationError(
            "DATABASE_URL must include both a PostgreSQL host and database name."
        )

    return urlunsplit(
        (
            target_scheme,
            parsed.netloc,
            parsed.path,
            parsed.query,
            parsed.fragment,
        )
    )


def redact_database_url(raw_url: str) -> str:
    """Return a database URL with any password masked for safe diagnostics."""
    cleaned = raw_url.strip()
    if not cleaned:
        return "<unconfigured>"
    try:
        parsed = urlsplit(cleaned)
    except ValueError:
        return "<invalid-url>"
    if parsed.password is None:
        return cleaned
    user = parsed.username or ""
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    auth = f"{user}:***@" if user else "***@"
    return urlunsplit((parsed.scheme, f"{auth}{host}{port}", parsed.path, "", ""))


class Settings(BaseSettings):
    """Runtime settings for the CodeSentinel backend service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["development", "demo", "production", "test"] = Field(
        default="development",
        validation_alias="ENVIRONMENT",
    )
    api_port: int = Field(default=3001, ge=1, le=65535, validation_alias="API_PORT")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    database_url: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="DATABASE_URL",
    )
    database_pool_size: int = Field(
        default=5,
        ge=1,
        le=50,
        validation_alias="DATABASE_POOL_SIZE",
    )
    database_connect_timeout_seconds: int = Field(
        default=5,
        ge=1,
        le=60,
        validation_alias="DATABASE_CONNECT_TIMEOUT_SECONDS",
    )

    runner_auth_token: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="RUNNER_AUTH_TOKEN",
    )
    runner_lease_seconds: int = Field(
        default=90,
        ge=10,
        le=3600,
        validation_alias="RUNNER_LEASE_SECONDS",
    )
    max_log_bytes: int = Field(
        default=MAX_LOG_EXCERPT_LENGTH,
        ge=1024,
        le=MAX_LOG_EXCERPT_LENGTH,
        validation_alias="MAX_LOG_BYTES",
    )
    cors_origins: str = Field(
        default="http://localhost:3000",
        validation_alias="CORS_ORIGINS",
    )

    def get_normalized_database_url(self) -> str:
        """Return the validated SQLAlchemy PostgreSQL connection URL."""
        return normalize_postgres_url(self.database_url.get_secret_value())

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
