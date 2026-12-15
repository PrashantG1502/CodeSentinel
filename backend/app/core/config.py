"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Union
from urllib.parse import urlsplit, urlunsplit

from codesentinel_contracts.limits import MAX_LOG_EXCERPT_LENGTH
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from failure_analysis.config import GeminiConfig

_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_root_env_file() -> Path:
    """Resolve the repository root `.env` file regardless of working directory."""
    repo_candidate = _PROJECT_ROOT / ".env"
    if repo_candidate.is_file():
        return repo_candidate
    for parent in (Path.cwd(), *Path.cwd().parents):
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
    return repo_candidate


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
        env_file=resolve_root_env_file(),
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

    gemini_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GEMINI_API_KEY",
    )
    gemini_model: str = Field(
        default="",
        validation_alias="GEMINI_MODEL",
    )
    gemini_timeout_seconds: Union[str, int, float] = Field(
        default="",
        validation_alias="GEMINI_TIMEOUT_SECONDS",
    )
    gemini_max_output_tokens: Union[str, int] = Field(
        default="",
        validation_alias="GEMINI_MAX_OUTPUT_TOKENS",
    )
    gemini_api_base_url: str = Field(
        default="",
        validation_alias="GEMINI_API_BASE_URL",
    )

    def get_normalized_database_url(self) -> str:
        """Return the validated SQLAlchemy PostgreSQL connection URL."""
        return normalize_postgres_url(self.database_url.get_secret_value())

    def gemini_environ(self) -> dict[str, str]:
        """Return Gemini environment variables resolved by Settings without mutating os.environ."""
        return {
            "GEMINI_API_KEY": self.gemini_api_key.get_secret_value(),
            "GEMINI_MODEL": self.gemini_model,
            "GEMINI_TIMEOUT_SECONDS": str(self.gemini_timeout_seconds),
            "GEMINI_MAX_OUTPUT_TOKENS": str(self.gemini_max_output_tokens),
            "GEMINI_API_BASE_URL": self.gemini_api_base_url,
        }

    def get_gemini_config(self) -> GeminiConfig:
        """Build a validated GeminiConfig from loaded application settings."""
        from failure_analysis.config import GeminiConfig

        return GeminiConfig.from_env(self.gemini_environ())

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
