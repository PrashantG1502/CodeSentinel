"""Application configuration loaded from environment variables."""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlsplit, urlunsplit
from functools import lru_cache
from pathlib import Path
from typing import Any, TYPE_CHECKING, Literal, Optional, Union

from codesentinel_contracts.limits import MAX_LOG_EXCERPT_LENGTH
from dotenv import dotenv_values
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from failure_analysis.config import GeminiConfig

_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def resolve_root_env_file() -> Path:
    """Resolve the repository root `.env` file regardless of working directory."""
    repo_candidate = _PROJECT_ROOT / ".env"
    if _PROJECT_ROOT.is_dir():
        return repo_candidate
    for parent in (Path.cwd(), *Path.cwd().parents):
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
    return repo_candidate

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILES: tuple[Path, ...] = (
    REPO_ROOT / ".env",
    REPO_ROOT / ".env.local",
    BACKEND_DIR / ".env",
)


class ConfigurationError(RuntimeError):
    """Raised when required backend configuration is missing or invalid."""


_PLACEHOLDER_PREFIXES = ("your-", "<", "changeme", "replace-me")


def _is_placeholder_secret(value: str) -> bool:
    lowered = value.strip().lower()
    if not lowered:
        return True
    return any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES)


def _validate_github_encryption_secret(settings: Settings) -> tuple[Optional[str], dict[str, Any]]:
    """Validate and resolve GitHub token encryption key without exposing secret values."""
    dedicated = settings.github_token_encryption_key.get_secret_value().strip()
    signing = settings.get_signing_secret()
    is_prod = settings.environment == "production"
    min_len = 32 if is_prod else 16

    if dedicated:
        if _is_placeholder_secret(dedicated):
            return None, {
                "source": "github_token_encryption_key",
                "configured": False,
                "dedicated": True,
                "min_length": min_len,
                "error": "GITHUB_TOKEN_ENCRYPTION_KEY appears to be a placeholder value.",
            }
        if len(dedicated) < min_len:
            return None, {
                "source": "github_token_encryption_key",
                "configured": False,
                "dedicated": True,
                "min_length": min_len,
                "error": (
                    f"GITHUB_TOKEN_ENCRYPTION_KEY must be at least {min_len} characters "
                    f"in environment '{settings.environment}'."
                ),
            }
        if is_prod and signing and dedicated == signing:
            return None, {
                "source": "github_token_encryption_key",
                "configured": False,
                "dedicated": True,
                "min_length": min_len,
                "error": (
                    "GITHUB_TOKEN_ENCRYPTION_KEY in production must be dedicated and "
                    "distinct from JWT_SECRET/SESSION_SECRET."
                ),
            }
        return dedicated, {
            "source": "github_token_encryption_key",
            "configured": True,
            "dedicated": True,
            "min_length": min_len,
            "error": None,
        }

    if is_prod:
        return None, {
            "source": "unset",
            "configured": False,
            "dedicated": False,
            "min_length": min_len,
            "error": (
                "GITHUB_TOKEN_ENCRYPTION_KEY is required in production (at least 32 characters); "
                "silent fallback to JWT_SECRET/SESSION_SECRET is disabled in production."
            ),
    }

    if signing and not _is_placeholder_secret(signing) and len(signing) >= 16:
        return signing, {
            "source": "jwt_secret_fallback",
            "configured": True,
            "dedicated": False,
            "min_length": min_len,
            "error": None,
        }

    return None, {
        "source": "unset",
        "configured": False,
        "dedicated": False,
        "min_length": min_len,
        "error": (
            "GitHub token encryption key is not configured. Set GITHUB_TOKEN_ENCRYPTION_KEY "
            "(or JWT_SECRET >= 16 chars for non-production development)."
        ),
    }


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
        env_file=DEFAULT_ENV_FILES,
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
        default="http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173",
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

    jwt_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="JWT_SECRET",
    )
    session_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="SESSION_SECRET",
    )
    jwt_algorithm: str = Field(
        default="HS256",
        validation_alias="JWT_ALGORITHM",
    )
    jwt_expire_minutes: int = Field(
        default=1440,
        ge=5,
        le=43200,
        validation_alias="JWT_EXPIRE_MINUTES",
    )
    session_cookie_name: str = Field(
        default="cs_session",
        validation_alias="SESSION_COOKIE_NAME",
    )
    auth_required: Optional[bool] = Field(
        default=None,
        validation_alias="AUTH_REQUIRED",
    )

    google_client_id: str = Field(
        default="",
        validation_alias="GOOGLE_CLIENT_ID",
    )
    google_client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GOOGLE_CLIENT_SECRET",
    )
    github_client_id: str = Field(
        default="",
        validation_alias="GITHUB_CLIENT_ID",
    )
    github_client_secret: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GITHUB_CLIENT_SECRET",
    )
    github_oauth_scope: str = Field(
        default="read:user user:email repo",
        validation_alias="GITHUB_OAUTH_SCOPE",
    )
    github_token_encryption_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias="GITHUB_TOKEN_ENCRYPTION_KEY",
    )
    github_api_base_url: str = Field(
        default="https://api.github.com",
        validation_alias="GITHUB_API_BASE_URL",
    )
    github_oauth_base_url: str = Field(
        default="https://github.com",
        validation_alias="GITHUB_OAUTH_BASE_URL",
    )
    github_api_timeout_seconds: float = Field(
        default=10.0,
        ge=1.0,
        le=60.0,
        validation_alias="GITHUB_API_TIMEOUT_SECONDS",
    )
    oauth_redirect_base_url: str = Field(
        default="http://localhost:3001",
        validation_alias="OAUTH_REDIRECT_BASE_URL",
    )
    frontend_base_url: str = Field(
        default="http://localhost:3000",
        validation_alias="FRONTEND_BASE_URL",
    )

    ai_enabled: bool = Field(
        default=True,
        validation_alias="AI_ENABLED",
    )
    rate_limit_enabled: bool = Field(
        default=True,
        validation_alias="RATE_LIMIT_ENABLED",
    )
    rate_limit_requests: int = Field(
        default=120,
        ge=1,
        le=100000,
        validation_alias="RATE_LIMIT_REQUESTS",
    )
    rate_limit_window_seconds: int = Field(
        default=60,
        ge=1,
        le=3600,
        validation_alias="RATE_LIMIT_WINDOW_SECONDS",
    )
    stale_lease_sweep_enabled: bool = Field(
        default=True,
        validation_alias="STALE_LEASE_SWEEP_ENABLED",
    )
    stale_lease_sweep_interval_seconds: int = Field(
        default=15,
        ge=1,
        le=3600,
        validation_alias="STALE_LEASE_SWEEP_INTERVAL_SECONDS",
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

    @property
    def effective_auth_required(self) -> bool:
        """Whether user authentication is mandatory for protected user endpoints."""
        if self.auth_required is not None:
            return self.auth_required
        return self.environment == "production"

    def get_signing_secret(self) -> str:
        """Return the configured JWT or session signing secret without exposing it."""
        jwt_val = self.jwt_secret.get_secret_value().strip()
        if jwt_val:
            return jwt_val
        return self.session_secret.get_secret_value().strip()

    def get_github_token_encryption_secret(self) -> str:
        """Return the configured encryption secret for stored GitHub OAuth tokens."""
        secret, meta = _validate_github_encryption_secret(self)
        if secret is None:
            from app.core.errors import ServiceUnavailableError

            raise ServiceUnavailableError(
                meta["error"] or "GitHub token encryption key is not configured.",
                code="AUTH_UNCONFIGURED",
            )
        return secret


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()


def _display_env_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def database_identity(raw_url: str) -> Optional[tuple[str, int, str]]:
    """Return canonical (host, port, database) tuple without credentials for safe comparison."""
    cleaned = raw_url.strip()
    if not cleaned:
        return None
    try:
        normalized = normalize_postgres_url(cleaned)
    except ConfigurationError:
        return None
    parsed = urlsplit(normalized)
    host = (parsed.hostname or "").lower()
    if host in {"127.0.0.1", "::1"}:
        host = "localhost"
    port = parsed.port or 5432
    db_name = parsed.path.lstrip("/")
    return (host, port, db_name)


def detect_env_variable_source(
    var_name: str,
    env_files: tuple[Path, ...] = DEFAULT_ENV_FILES,
) -> str:
    """Identify whether a variable comes from os.environ or a specific .env file."""
    import os

    if os.environ.get(var_name, "").strip():
        return "os.environ"

    source = "unset"
    for path in env_files:
        if path.is_file():
            values = dotenv_values(path)
            raw = values.get(var_name)
            if isinstance(raw, str) and raw.strip():
                source = _display_env_path(path)
    return source


def describe_database_configuration(
    settings: Optional[Settings] = None,
    *,
    env_files: tuple[Path, ...] = DEFAULT_ENV_FILES,
) -> dict[str, Any]:
    """Return non-secret configuration diagnostics for DATABASE_URL and env loading."""
    resolved = settings or Settings()
    raw_url = resolved.database_url.get_secret_value().strip()

    env_source = detect_env_variable_source("DATABASE_URL", env_files=env_files)
    if settings is not None:
        default_url = Settings(_env_file=env_files).database_url.get_secret_value().strip()
        if raw_url != default_url:
            env_source = "explicit" if raw_url else "unset (explicit)"

    present_files = [_display_env_path(p) for p in env_files if p.is_file()]
    checked_files = [_display_env_path(p) for p in env_files]

    info: dict[str, Any] = {
        "env_files_checked": checked_files,
        "env_files_present": present_files,
        "database_url_source": env_source,
        "configured": False,
        "dialect": "unset" if not raw_url else "invalid",
        "driver": None,
        "host": None,
        "port": None,
        "database": None,
        "error": None,
    }

    if not raw_url:
        info["error"] = (
            "DATABASE_URL is not configured in environment or "
            f"{', '.join(checked_files)}."
        )
        return info

    try:
        normalized = normalize_postgres_url(raw_url)
    except ConfigurationError as exc:
        info["error"] = str(exc)
        return info

    parsed = urlsplit(normalized)
    info.update(
        {
            "configured": True,
            "dialect": "postgresql",
            "driver": "psycopg",
            "host": parsed.hostname,
            "port": parsed.port or 5432,
            "database": parsed.path.lstrip("/"),
            "error": None,
        }
    )
    return info


def describe_github_token_encryption(settings: Optional[Settings] = None) -> dict[str, Any]:
    """Return non-secret diagnostic status for GitHub token encryption configuration."""
    resolved = settings or Settings()
    _secret, meta = _validate_github_encryption_secret(resolved)
    return {
        "environment": resolved.environment,
        **meta,
    }


def _validate_production_secret(value: str, *, name: str, min_length: int = 32) -> None:
    cleaned = value.strip()
    if not cleaned:
        raise ConfigurationError(f"{name} must be configured in production.")
    if _is_placeholder_secret(cleaned):
        raise ConfigurationError(f"{name} appears to be a placeholder value.")
    if len(cleaned) < min_length:
        raise ConfigurationError(
            f"{name} must be at least {min_length} characters in production."
        )


def validate_startup_configuration(
    settings: Settings,
    *,
    log: Optional[Any] = None,
) -> None:
    """Validate security-critical startup settings without leaking secret values."""
    import os

    for worker_var in ("WEB_CONCURRENCY", "UVICORN_WORKERS"):
        raw_workers = os.environ.get(worker_var, "").strip()
        if raw_workers:
            try:
                worker_count = int(raw_workers)
            except ValueError as exc:
                raise ConfigurationError(
                    f"{worker_var} must be an integer (single-process worker_count=1 only)."
                ) from exc
            if worker_count > 1:
                message = (
                    f"{worker_var}={worker_count} is unsupported: CodeSentinel uses in-memory "
                    "rate limiting and single-use OAuth state tracking and requires a single worker process (1)."
                )
                if log is not None:
                    log.error("Startup configuration validation failed: %s", message)
                raise ConfigurationError(message)

    enc_meta = describe_github_token_encryption(settings)
    if settings.environment == "production":
        try:
            if not settings.effective_auth_required:
                raise ConfigurationError(
                    "AUTH_REQUIRED must be true in production."
                )
            normalize_postgres_url(settings.database_url.get_secret_value())
            _validate_production_secret(
                settings.get_signing_secret(),
                name="JWT_SECRET / SESSION_SECRET",
            )
            _validate_production_secret(
                settings.runner_auth_token.get_secret_value(),
                name="RUNNER_AUTH_TOKEN",
            )
            if not enc_meta["configured"]:
                raise ConfigurationError(
                    str(enc_meta["error"] or "Invalid production encryption configuration.")
                )
            origins = settings.cors_origins_list
            if not origins or any(origin.strip() == "*" for origin in origins):
                raise ConfigurationError(
                    "CORS_ORIGINS must specify explicit origins and cannot contain '*' in production."
                )
            for label, raw_url in (
                ("FRONTEND_BASE_URL", settings.frontend_base_url),
                ("OAUTH_REDIRECT_BASE_URL", settings.oauth_redirect_base_url),
            ):
                parsed = urlsplit(raw_url.strip())
                if parsed.scheme.lower() != "https" or not parsed.netloc:
                    raise ConfigurationError(
                        f"{label} must be a valid https:// URL in production."
                    )
        except ConfigurationError as exc:
            if log is not None:
                log.error("Startup configuration validation failed: %s", exc)
            raise

    if log is not None:
        if enc_meta["source"] == "jwt_secret_fallback":
            log.info(
                "GitHub token encryption using non-production JWT_SECRET fallback (env=%s).",
                settings.environment,
            )
        elif not enc_meta["configured"]:
            log.warning(
                "GitHub token encryption unconfigured (env=%s): %s",
                settings.environment,
                enc_meta["error"],
            )


def run_config_diagnostic(
    *,
    check_db: bool = False,
    settings: Optional[Settings] = None,
) -> tuple[int, dict[str, Any]]:
    """Run a non-secret configuration (and optional SELECT 1 DB) check."""
    resolved = settings or Settings()
    report: dict[str, Any] = {
        "database": describe_database_configuration(resolved),
        "github_token_encryption": describe_github_token_encryption(resolved),
        "api_port": resolved.api_port,
        "environment": resolved.environment,
        "auth_required": resolved.effective_auth_required,
    }
    if not check_db:
        return (0 if report["database"]["configured"] else 1), report

    if not report["database"]["configured"]:
        report["db_connectivity"] = {"ok": False, "error": report["database"]["error"]}
        return 1, report

    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import SQLAlchemyError

    engine = None
    try:
        engine = create_engine(
            resolved.get_normalized_database_url(),
            pool_pre_ping=True,
            connect_args={"connect_timeout": resolved.database_connect_timeout_seconds},
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version = conn.execute(text("SHOW server_version")).scalar()
        report["db_connectivity"] = {
            "ok": True,
            "select_1": 1,
            "server_version": str(version) if version is not None else None,
        }
        return 0, report
    except SQLAlchemyError as exc:
        report["db_connectivity"] = {
            "ok": False,
            "error": f"{type(exc).__name__}: PostgreSQL connection failed.",
        }
        return 1, report
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Safe non-secret CodeSentinel backend configuration diagnostic."
    )
    parser.add_argument(
        "--check-db",
        action="store_true",
        help="Attempt a read-only SELECT 1 check against the configured PostgreSQL database.",
    )
    args = parser.parse_args()
    exit_code, payload = run_config_diagnostic(check_db=args.check_db)
    print(json.dumps(payload, indent=2))
    sys.exit(exit_code)