"""Tests for configuration validation, safe logging, and database error paths."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from app.core.config import (
    ConfigurationError,
    Settings,
    normalize_postgres_url,
    redact_database_url,
)
from app.core.logging import sanitize_log_text
from app.main import create_app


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
