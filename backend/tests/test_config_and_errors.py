"""Tests for configuration validation, safe logging, and database error paths."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import (
    BACKEND_DIR,
    DEFAULT_ENV_FILES,
    REPO_ROOT,
    ConfigurationError,
    Settings,
    describe_database_configuration,
    normalize_postgres_url,
    redact_database_url,
    resolve_root_env_file,
    validate_startup_configuration,
)
from app.core.logging import sanitize_log_text
from app.main import create_app
from backend.tests.conftest import _assert_distinct_test_database


def test_normalize_postgres_url_and_errors() -> None:
    assert (
        normalize_postgres_url("postgresql://user:pass@localhost:5432/cs")
        == "postgresql+psycopg://user:pass@localhost:5432/cs"
    )
    assert (
        normalize_postgres_url("postgres://user:pass@localhost:5432/cs")
        == "postgresql+psycopg://user:pass@localhost:5432/cs"
    )
    assert (
        normalize_postgres_url("postgresql+psycopg://user:pass@localhost:5432/cs")
        == "postgresql+psycopg://user:pass@localhost:5432/cs"
    )

    with pytest.raises(ConfigurationError, match="not configured"):
        normalize_postgres_url("")

    with pytest.raises(ConfigurationError, match="requires PostgreSQL"):
        normalize_postgres_url("sqlite:///./dev.db")

    with pytest.raises(ConfigurationError, match="requires PostgreSQL"):
        normalize_postgres_url("file:./dev.db")

    with pytest.raises(ConfigurationError, match="host and database"):
        normalize_postgres_url("postgresql://localhost")


def test_secret_redaction_in_urls_and_logs() -> None:
    redacted = redact_database_url("postgresql+psycopg://admin:supersecret@db.host:5432/prod")
    assert "supersecret" not in redacted
    assert "admin:***@db.host:5432/prod" in redacted

    log_line = sanitize_log_text(
        "Authorization: Bearer top-secret-token connecting to postgresql://u:pw123@host/db"
    )
    assert "top-secret-token" not in log_line
    assert "pw123" not in log_line
    assert "[REDACTED]" in log_line


def test_health_and_runs_return_503_when_database_unconfigured() -> None:
    bad_settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL="",
        RUNNER_AUTH_TOKEN="token-123",
    )
    app = create_app(bad_settings)
    with TestClient(app) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 503
        assert health_resp.json()["error"]["code"] == "DATABASE_UNAVAILABLE"

        runs_resp = client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/example-org/repo",
                "commit_sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            },
        )
        assert runs_resp.status_code == 503
        assert runs_resp.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_health_returns_503_without_leaking_credentials_when_db_unreachable() -> None:
    secret_pw = "very-secret-db-password-999"
    unreachable_settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=f"postgresql+psycopg://postgres:{secret_pw}@127.0.0.1:1/nonexistent",
        DATABASE_CONNECT_TIMEOUT_SECONDS=1,
        RUNNER_AUTH_TOKEN="token-123",
    )
    app = create_app(unreachable_settings)
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 503
        body = resp.text
        assert secret_pw not in body
        assert resp.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        engine.dispose()


def test_settings_resolves_root_env_file_across_working_directories(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    expected_root_env = Path(__file__).resolve().parents[2] / ".env"

    monkeypatch.chdir(expected_root_env.parent)
    from_root = resolve_root_env_file()

    monkeypatch.chdir(expected_root_env.parent / "backend")
    from_backend = resolve_root_env_file()

    monkeypatch.chdir(tmp_path)
    from_other_dir = resolve_root_env_file()

    assert from_root == expected_root_env
    assert from_backend == expected_root_env
    assert from_other_dir == expected_root_env


def test_settings_loads_gemini_config_from_env_file_and_masks_secret(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_TIMEOUT_SECONDS", raising=False)

    synthetic_key = "AIzaSharedSettingsDotenvKey1234"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                f"GEMINI_API_KEY={synthetic_key}",
                "GEMINI_MODEL=gemini-2.5-flash",
                "GEMINI_TIMEOUT_SECONDS=25",
            ]
        ),
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)
    assert synthetic_key not in repr(settings)

    gemini_cfg = settings.get_gemini_config()
    assert gemini_cfg.is_configured is True
    assert gemini_cfg.api_key == synthetic_key
    assert gemini_cfg.model == "gemini-2.5-flash"
    assert gemini_cfg.timeout_seconds == 25.0
    assert synthetic_key not in repr(gemini_cfg)

    missing_cfg = Settings(_env_file=None).get_gemini_config()
    assert missing_cfg.is_configured is False
    assert missing_cfg.api_key is None

    if (Path(__file__).resolve().parents[2] / ".env").is_file():
        monkeypatch.chdir(tmp_path)
        root_cfg = Settings().get_gemini_config()
        assert isinstance(root_cfg.is_configured, bool)
        if root_cfg.api_key is not None:
            assert root_cfg.api_key not in repr(root_cfg)


def test_default_env_files_are_absolute_and_cwd_independent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings loads canonical absolute env files regardless of current working directory."""
    assert DEFAULT_ENV_FILES == (
        REPO_ROOT / ".env",
        REPO_ROOT / ".env.local",
        BACKEND_DIR / ".env",
    )
    assert all(path.is_absolute() for path in DEFAULT_ENV_FILES)

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.chdir(REPO_ROOT)
    from_root = Settings().database_url.get_secret_value()
    monkeypatch.chdir(BACKEND_DIR)
    from_backend = Settings().database_url.get_secret_value()
    monkeypatch.chdir(tmp_path)
    from_other = Settings().database_url.get_secret_value()
    assert from_root == from_backend == from_other


def test_env_file_and_process_env_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Process environment overrides backend/.env, which overrides .env.local and .env."""
    env_base = tmp_path / ".env"
    env_local = tmp_path / ".env.local"
    env_backend = tmp_path / "backend.env"
    other_cwd = tmp_path / "subdir"
    other_cwd.mkdir()

    env_base.write_text(
        "DATABASE_URL=postgresql://u:p@base-host:5432/db_base\n"
        "RUNNER_AUTH_TOKEN=tok-base\n"
        "JWT_SECRET=jwt-base-0123456789\n",
        encoding="utf-8",
    )
    env_local.write_text(
        "DATABASE_URL=postgresql://u:p@local-host:5432/db_local\n"
        "RUNNER_AUTH_TOKEN=tok-local\n",
        encoding="utf-8",
    )
    env_backend.write_text(
        "DATABASE_URL=postgresql://u:p@backend-host:5432/db_backend\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("RUNNER_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.chdir(other_cwd)

    layered = Settings(_env_file=(env_base, env_local, env_backend))
    assert layered.get_normalized_database_url() == (
        "postgresql+psycopg://u:p@backend-host:5432/db_backend"
    )
    assert layered.runner_auth_token.get_secret_value() == "tok-local"
    assert layered.jwt_secret.get_secret_value() == "jwt-base-0123456789"

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@env-host:5432/db_override")
    overridden = Settings(_env_file=(env_base, env_local, env_backend))
    assert overridden.get_normalized_database_url() == (
        "postgresql+psycopg://u:p@env-host:5432/db_override"
    )


def test_config_diagnostic_reports_metadata_without_secrets() -> None:
    """Configuration diagnostics expose dialect, driver, host, port, and db without secrets."""
    secret_pw = "super-secret-password-value"
    settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=f"postgresql://secretuser:{secret_pw}@db.example.com:5432/codesentinel",
        RUNNER_AUTH_TOKEN="tok-diag",
    )
    diag = describe_database_configuration(settings)
    serialized = json.dumps(diag)
    assert diag["configured"] is True
    assert diag["dialect"] == "postgresql"
    assert diag["driver"] == "psycopg"
    assert diag["host"] == "db.example.com"
    assert diag["port"] == 5432
    assert diag["database"] == "codesentinel"
    assert secret_pw not in serialized
    assert "secretuser" not in serialized

    missing = describe_database_configuration(
        Settings(ENVIRONMENT="test", DATABASE_URL="", RUNNER_AUTH_TOKEN="tok-diag")
    )
    assert missing["configured"] is False
    assert missing["dialect"] == "unset"
    assert missing["error"] is not None


def test_distinct_test_database_guard_blocks_application_database() -> None:
    """Destructive test fixtures must never target the configured application database."""
    app_url = "postgresql://postgres:app_pw@db.example.com:5432/postgres"
    same_target_diff_driver = "postgresql+psycopg://other:other_pw@db.example.com:5432/postgres"
    with pytest.raises(pytest.UsageError, match="same PostgreSQL database"):
        _assert_distinct_test_database(same_target_diff_driver, app_url)

    local_app_url = "postgresql://postgres:app_pw@localhost:5432/codesentinel"
    local_loopback_url = "postgresql+psycopg://postgres:app_pw@127.0.0.1:5432/codesentinel"
    with pytest.raises(pytest.UsageError, match="same PostgreSQL database"):
        _assert_distinct_test_database(local_loopback_url, local_app_url)

    dedicated_test_url = "postgresql+psycopg://postgres:test_pw@localhost:5432/codesentinel_test"
    _assert_distinct_test_database(dedicated_test_url, app_url)


def test_postgres_only_suite_does_not_claim_postgres_on_sqlite(test_db_context) -> None:
    """When TEST_DATABASE_URL is absent, backend test mode must explicitly stay sqlite."""
    if test_db_context["mode"] == "sqlite":
        assert test_db_context["url"].startswith("sqlite+pysqlite:///")
        assert test_db_context["skip_reason"]
    else:
        assert test_db_context["mode"] == "postgres"
        assert test_db_context["url"].startswith("postgresql+psycopg://")


def _valid_prod_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql+psycopg://prod_user:prod_pw@db.example.com:5432/codesentinel",
        "JWT_SECRET": "prod-jwt-signing-secret-with-32-plus-chars",
        "RUNNER_AUTH_TOKEN": "prod-runner-auth-token-with-32-plus-chars",
        "GITHUB_TOKEN_ENCRYPTION_KEY": "prod-github-encryption-key-with-32-plus-chars",
        "CORS_ORIGINS": "https://app.codesentinel.example",
        "FRONTEND_BASE_URL": "https://app.codesentinel.example",
        "OAUTH_REDIRECT_BASE_URL": "https://api.codesentinel.example",
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_production_startup_validation_passes_with_valid_settings() -> None:
    validate_startup_configuration(_valid_prod_settings())


def test_development_startup_allows_optional_authentication() -> None:
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        AUTH_REQUIRED=False,
    )

    validate_startup_configuration(settings)
    assert settings.effective_auth_required is False


@pytest.mark.parametrize(
    ("overrides", "expected_match"),
    [
        ({"AUTH_REQUIRED": False}, "AUTH_REQUIRED"),
        ({"DATABASE_URL": ""}, "DATABASE_URL"),
        ({"JWT_SECRET": "short", "SESSION_SECRET": ""}, "JWT_SECRET / SESSION_SECRET"),
        ({"JWT_SECRET": "changeme-replace-with-a-real-secret-value"}, "placeholder"),
        ({"RUNNER_AUTH_TOKEN": "short"}, "RUNNER_AUTH_TOKEN"),
        ({"GITHUB_TOKEN_ENCRYPTION_KEY": ""}, "GITHUB_TOKEN_ENCRYPTION_KEY"),
        ({"CORS_ORIGINS": "*"}, "CORS_ORIGINS"),
        ({"FRONTEND_BASE_URL": "http://app.codesentinel.example"}, "FRONTEND_BASE_URL"),
        ({"OAUTH_REDIRECT_BASE_URL": "http://api.codesentinel.example"}, "OAUTH_REDIRECT_BASE_URL"),
    ],
)
def test_production_startup_validation_fails_fast(
    overrides: dict[str, object],
    expected_match: str,
) -> None:
    settings = _valid_prod_settings(**overrides)
    with pytest.raises(ConfigurationError, match=expected_match):
        validate_startup_configuration(settings)