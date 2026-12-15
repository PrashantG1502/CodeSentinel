"""Pytest fixtures supporting live PostgreSQL (TEST_DATABASE_URL) or SQLite fallback."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, text

from app.core.config import Settings, normalize_postgres_url, redact_database_url
from app.db.models import Base
from app.db.session import build_session_factory
from app.main import create_app

BACKEND_ROOT = Path(__file__).resolve().parent.parent
RUNNER_TEST_TOKEN = "test-runner-secret-token-0123456789"
JWT_TEST_SECRET = "test-jwt-signing-secret-0123456789abcdef"
PG_CONNECT_TIMEOUT_SECONDS = 5


def _probe_postgres(raw_url: str) -> tuple[str | None, str | None]:
    """Validate and probe TEST_DATABASE_URL with a strict 5-second timeout."""
    try:
        normalized = normalize_postgres_url(raw_url)
    except Exception as exc:
        return None, f"Invalid TEST_DATABASE_URL: {exc}"

    psycopg_url = normalized.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(
            psycopg_url, connect_timeout=PG_CONNECT_TIMEOUT_SECONDS
        ) as conn:
            conn.execute("SELECT 1")
        return normalized, None
    except psycopg.Error as exc:
        redacted = redact_database_url(normalized)
        return None, (
            f"PostgreSQL unavailable at {redacted} within "
            f"{PG_CONNECT_TIMEOUT_SECONDS}s: {type(exc).__name__}: {exc}"
        )


@pytest.fixture(scope="session")
def test_db_context() -> Generator[dict[str, Any], None, None]:
    """Configure live PostgreSQL if TEST_DATABASE_URL is reachable, else SQLite."""
    configured = os.environ.get("TEST_DATABASE_URL", "").strip()
    if configured:
        pg_url, pg_error = _probe_postgres(configured)
        if pg_url is not None:
            alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
            alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
            alembic_cfg.set_main_option("sqlalchemy.url", pg_url.replace("%", "%%"))
            command.upgrade(alembic_cfg, "head")
            engine = create_engine(pg_url, pool_pre_ping=True)
            yield {
                "mode": "postgres",
                "url": pg_url,
                "engine": engine,
                "skip_reason": None,
            }
            engine.dispose()
            return
        skip_reason = pg_error or "TEST_DATABASE_URL connection failed."
    else:
        skip_reason = (
            "TEST_DATABASE_URL is not set; using SQLite fallback for compatible tests."
        )

    temp_dir = Path(tempfile.mkdtemp(prefix="cs_sqlite_test_"))
    sqlite_path = temp_dir / "test.db"
    sqlite_url = f"sqlite+pysqlite:///{sqlite_path.as_posix()}"
    engine = create_engine(
        sqlite_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn: Any, _record: Any) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    try:
        yield {
            "mode": "sqlite",
            "url": sqlite_url,
            "engine": engine,
            "skip_reason": skip_reason,
        }
    finally:
        engine.dispose()
        shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture(scope="session")
def live_postgres_url(test_db_context: dict[str, Any]) -> str:
    """Provide a reachable PostgreSQL URL or skip with the captured reason."""
    if test_db_context["mode"] != "postgres":
        pytest.skip(test_db_context["skip_reason"])
    return str(test_db_context["url"])


@pytest.fixture
def db_engine(test_db_context: dict[str, Any]) -> Engine:
    """Return the active test SQLAlchemy Engine."""
    return test_db_context["engine"]


@pytest.fixture
def clean_tables(test_db_context: dict[str, Any]) -> Generator[None, None, None]:
    """Reset database tables between integration tests."""
    engine: Engine = test_db_context["engine"]
    if test_db_context["mode"] == "postgres":
        with engine.begin() as conn:
            conn.execute(
                text(
                    "TRUNCATE TABLE run_ai_analyses, findings, run_results, verification_runs, workspaces, users "
                    "RESTART IDENTITY CASCADE"
                )
            )
    else:
        with engine.begin() as conn:
            for table in (
                "run_ai_analyses",
                "findings",
                "run_results",
                "verification_runs",
                "workspaces",
                "users",
            ):
                conn.execute(text(f"DELETE FROM {table}"))
    yield


def _build_test_app(
    test_db_context: dict[str, Any],
    *,
    runner_auth_token: str = RUNNER_TEST_TOKEN,
    max_log_bytes: int = 65536,
    auth_required: bool = False,
    jwt_secret: str = JWT_TEST_SECRET,
    ai_enabled: bool = True,
    rate_limit_enabled: bool = True,
    rate_limit_requests: int = 120,
    rate_limit_window_seconds: int = 60,
    stale_lease_sweep_enabled: bool = False,
    google_client_id: str = "",
    google_client_secret: str = "",
    github_client_id: str = "",
    github_client_secret: str = "",
):
    settings_db_url = (
        test_db_context["url"]
        if test_db_context["mode"] == "postgres"
        else "postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused"
    )
    settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=settings_db_url,
        RUNNER_AUTH_TOKEN=runner_auth_token,
        RUNNER_LEASE_SECONDS=60,
        MAX_LOG_BYTES=max_log_bytes,
        JWT_SECRET=jwt_secret,
        AUTH_REQUIRED=auth_required,
        AI_ENABLED=ai_enabled,
        RATE_LIMIT_ENABLED=rate_limit_enabled,
        RATE_LIMIT_REQUESTS=rate_limit_requests,
        RATE_LIMIT_WINDOW_SECONDS=rate_limit_window_seconds,
        STALE_LEASE_SWEEP_ENABLED=stale_lease_sweep_enabled,
        GOOGLE_CLIENT_ID=google_client_id,
        GOOGLE_CLIENT_SECRET=google_client_secret,
        GITHUB_CLIENT_ID=github_client_id,
        GITHUB_CLIENT_SECRET=github_client_secret,
        LOG_LEVEL="WARNING",
    )
    application = create_app(settings)
    if test_db_context["mode"] == "sqlite":
        engine: Engine = test_db_context["engine"]
        application.state.engine = engine
        application.state.session_factory = build_session_factory(engine)
    return application


@pytest.fixture
def app_factory(test_db_context: dict[str, Any], clean_tables: None):
    """Factory to build test FastAPI apps with custom runtime settings."""
    created_apps = []

    def _make(
        *,
        runner_auth_token: str = RUNNER_TEST_TOKEN,
        max_log_bytes: int = 65536,
        auth_required: bool = False,
        jwt_secret: str = JWT_TEST_SECRET,
        ai_enabled: bool = True,
        rate_limit_enabled: bool = True,
        rate_limit_requests: int = 120,
        rate_limit_window_seconds: int = 60,
        stale_lease_sweep_enabled: bool = False,
        google_client_id: str = "",
        google_client_secret: str = "",
        github_client_id: str = "",
        github_client_secret: str = "",
    ):
        application = _build_test_app(
            test_db_context,
            runner_auth_token=runner_auth_token,
            max_log_bytes=max_log_bytes,
            auth_required=auth_required,
            jwt_secret=jwt_secret,
            ai_enabled=ai_enabled,
            rate_limit_enabled=rate_limit_enabled,
            rate_limit_requests=rate_limit_requests,
            rate_limit_window_seconds=rate_limit_window_seconds,
            stale_lease_sweep_enabled=stale_lease_sweep_enabled,
            google_client_id=google_client_id,
            google_client_secret=google_client_secret,
            github_client_id=github_client_id,
            github_client_secret=github_client_secret,
        )
        created_apps.append(application)
        return application

    yield _make

    for application in created_apps:
        if test_db_context["mode"] == "postgres":
            engine = getattr(application.state, "engine", None)
            if engine is not None:
                engine.dispose()


@pytest.fixture
def app(app_factory):
    """Default FastAPI application bound to the test database."""
    return app_factory()


@pytest.fixture
def client(app) -> Generator[httpx.Client, None, None]:
    """HTTPX-backed FastAPI TestClient bound directly to the ASGI app."""
    with TestClient(app) as http_client:
        yield http_client


@pytest.fixture
def runner_headers() -> dict[str, str]:
    """Authorization header for authenticated runner endpoints."""
    return {"Authorization": f"Bearer {RUNNER_TEST_TOKEN}"}
