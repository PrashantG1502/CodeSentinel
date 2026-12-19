"""Pytest fixtures supporting live PostgreSQL (TEST_DATABASE_URL) or SQLite fallback."""

from __future__ import annotations

import getpass
import os
import shutil
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, inspect, text

from app.core.config import (
    REPO_ROOT,
    ConfigurationError,
    Settings,
    database_identity,
    normalize_postgres_url,
    redact_database_url,
)
from app.db.models import Base
from app.db.session import build_session_factory
from app.main import create_app

BACKEND_ROOT = Path(__file__).resolve().parent.parent
TEST_ENV_FILES: tuple[Path, ...] = (
    REPO_ROOT / ".env",
    REPO_ROOT / ".env.local",
    REPO_ROOT / ".env.test.local",
    BACKEND_ROOT / ".env",
)
RUNNER_TEST_TOKEN = "test-runner-secret-token-0123456789"
JWT_TEST_SECRET = "test-jwt-signing-secret-0123456789abcdef"
PG_CONNECT_TIMEOUT_SECONDS = 5
_MANAGED_BASETEMP: Path | None = None


def _default_pytest_root_is_usable() -> bool:
    """Return True if pytest's default %TEMP%/pytest-of-<user> root is accessible."""
    temproot = Path(os.environ.get("PYTEST_DEBUG_TEMPROOT") or tempfile.gettempdir()).resolve()
    try:
        user = getpass.getuser() or "unknown"
    except (ImportError, OSError, KeyError):
        user = "unknown"
    default_root = temproot / f"pytest-of-{user}"
    try:
        if default_root.exists():
            with os.scandir(default_root) as entries:
                next(entries, None)
            probe_dir = tempfile.mkdtemp(prefix="cs-probe-", dir=default_root)
            shutil.rmtree(probe_dir, ignore_errors=True)
            return True
        probe_dir = tempfile.mkdtemp(prefix="cs-probe-", dir=temproot)
        shutil.rmtree(probe_dir, ignore_errors=True)
        return True
    except OSError:
        return False


def pytest_configure(config: pytest.Config) -> None:
    """Fall back to a unique system temp basetemp when pytest-of-<user> is ACL-blocked."""
    global _MANAGED_BASETEMP
    if getattr(config.option, "basetemp", None):
        return
    if _default_pytest_root_is_usable():
        return
    fallback_dir = Path(tempfile.mkdtemp(prefix="codesentinel_pytest_")).resolve()
    _MANAGED_BASETEMP = fallback_dir
    config.option.basetemp = str(fallback_dir)


def pytest_unconfigure(config: pytest.Config) -> None:
    """Clean up any managed fallback basetemp created for this session."""
    global _MANAGED_BASETEMP
    if _MANAGED_BASETEMP is not None:
        shutil.rmtree(_MANAGED_BASETEMP, ignore_errors=True)
        _MANAGED_BASETEMP = None


def _resolve_test_database_url() -> tuple[str, str]:
    """Resolve TEST_DATABASE_URL from os.environ first, then documented env files."""
    env_val = os.environ.get("TEST_DATABASE_URL", "").strip()
    if env_val:
        return env_val, "os.environ"
    resolved_val = ""
    resolved_src = "unset"
    for path in TEST_ENV_FILES:
        if path.is_file():
            raw = dotenv_values(path).get("TEST_DATABASE_URL")
            if isinstance(raw, str) and raw.strip():
                resolved_val = raw.strip()
                try:
                    resolved_src = path.resolve().relative_to(REPO_ROOT).as_posix()
                except ValueError:
                    resolved_src = str(path)
    return resolved_val, resolved_src


def _assert_distinct_test_database(test_url: str, app_url: str) -> None:
    """Refuse to run destructive test fixtures against the configured application database."""
    test_id = database_identity(test_url)
    app_id = database_identity(app_url)
    if test_id is not None and app_id is not None and test_id == app_id:
        host, port, db_name = test_id
        raise pytest.UsageError(
            f"TEST_DATABASE_URL targets the same PostgreSQL database as the application "
            f"DATABASE_URL ({host}:{port}/{db_name}). Refusing to run destructive test "
            "fixtures (TRUNCATE / Alembic downgrade). Point TEST_DATABASE_URL to a "
            "dedicated test database."
        )


def pytest_report_header(config: pytest.Config) -> list[str]:
    """Report the active test database backend clearly without exposing credentials."""
    configured, source = _resolve_test_database_url()
    if not configured:
        return [
            "CodeSentinel test DB: sqlite fallback "
            "(TEST_DATABASE_URL unset; @pytest.mark.postgres tests will skip; "
            "app DATABASE_URL untouched)"
        ]
    try:
        normalized = normalize_postgres_url(configured)
        parsed = urlsplit(normalized)
        host = parsed.hostname or "unknown"
        port = parsed.port or 5432
        db_name = parsed.path.lstrip("/") or "unknown"
        return [
            f"CodeSentinel test DB: postgresql+psycopg target {host}:{port}/{db_name} "
            f"(from {source})"
        ]
    except ConfigurationError as exc:
        return [f"CodeSentinel test DB: invalid TEST_DATABASE_URL from {source} ({exc})"]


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
    configured, _source = _resolve_test_database_url()
    if configured:
        app_db_url = Settings().database_url.get_secret_value().strip()
        _assert_distinct_test_database(configured, app_db_url)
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
            "TEST_DATABASE_URL is not set (missing test DB config, unrelated to app "
            "DATABASE_URL); skipping PostgreSQL-only tests and using SQLite fallback."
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


_TEST_TABLES_ORDER = (
    "test_case_observations",
    "generated_tests",
    "candidate_patches",
    "run_ai_analyses",
    "findings",
    "run_results",
    "verification_runs",
    "workspaces",
    "github_connections",
    "users",
)


def _clear_test_tables(engine: Engine, mode: str) -> None:
    """Delete/truncate existing test tables in dependency order without failing on missing tables."""
    with engine.begin() as conn:
        existing = set(inspect(conn).get_table_names())
        present = [t for t in _TEST_TABLES_ORDER if t in existing]
        if not present:
            return
        if mode == "postgres":
            joined = ", ".join(present)
            conn.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))
        else:
            for table in present:
                conn.execute(text(f"DELETE FROM {table}"))


@pytest.fixture
def clean_tables(test_db_context: dict[str, Any]) -> Generator[None, None, None]:
    """Reset database tables before and after integration tests."""
    engine: Engine = test_db_context["engine"]
    mode: str = test_db_context["mode"]
    _clear_test_tables(engine, mode)
    try:
        yield
    finally:
        _clear_test_tables(engine, mode)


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
