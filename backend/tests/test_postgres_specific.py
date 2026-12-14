"""PostgreSQL-specific migration, dialect SQL, and concurrency verification."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from codesentinel_contracts import (
    JobStatus,
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerResultSubmissionResponse,
    TestOutcome,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import RunResult, VerificationRun
from app.main import create_app
from app.services import runner_service
from tests.conftest import BACKEND_ROOT, RUNNER_TEST_TOKEN


def test_alembic_offline_sql_generates_postgres_schema_and_indexes(capsys) -> None:
    """Verify Alembic migration compiles full PostgreSQL DDL without a live server."""
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option(
        "sqlalchemy.url", "postgresql+psycopg://postgres:pass@localhost:5432/codesentinel"
    )

    command.upgrade(alembic_cfg, "head", sql=True)
    ddl = capsys.readouterr().out

    assert "CREATE TABLE users" in ddl
    assert "CREATE TABLE workspaces" in ddl
    assert "CREATE TABLE verification_runs" in ddl
    assert "CREATE TABLE run_results" in ddl
    assert "uq_verification_runs_idempotency_key" in ddl
    assert "WHERE idempotency_key IS NOT NULL" in ddl
    assert "JSONB" in ddl
    assert "UUID" in ddl


def test_probe_postgres_captures_error_and_redacts_password() -> None:
    """Verify PostgreSQL probe fails fast with strict timeout and masked credentials."""
    from tests.conftest import _probe_postgres

    secret_pw = "super-secret-pg-pass"
    url, error = _probe_postgres(
        f"postgresql://postgres:{secret_pw}@127.0.0.1:1/codesentinel"
    )
    assert url is None
    assert error is not None
    assert "PostgreSQL unavailable" in error
    assert "5s" in error
    assert secret_pw not in error


def test_claim_query_compiles_for_update_skip_locked_on_postgres() -> None:
    """Verify the claim query compiles FOR UPDATE SKIP LOCKED under PostgreSQL dialect."""
    stmt = (
        select(VerificationRun)
        .where(VerificationRun.job_status == "queued")
        .order_by(VerificationRun.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    compiled = str(stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE SKIP LOCKED" in compiled


def test_claim_next_run_invokes_skip_locked_query_when_mocked() -> None:
    """Verify runner_service.claim_next_run executes a FOR UPDATE SKIP LOCKED statement."""
    mock_session = MagicMock()
    mock_session.execute.return_value.scalar_one_or_none.return_value = None

    response = runner_service.claim_next_run(
        mock_session,
        RunnerClaimRequest(runner_id="runner-mock-1"),
        lease_seconds=60,
    )

    assert response.claimed is False
    assert response.run is None
    executed_stmt = mock_session.execute.call_args.args[0]
    compiled = str(executed_stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE SKIP LOCKED" in compiled
    mock_session.commit.assert_called_once()


@pytest.mark.postgres
def test_live_alembic_upgrade_downgrade_cycle(live_postgres_url: str) -> None:
    """Execute real Alembic upgrade/downgrade/upgrade cycle against PostgreSQL."""
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", live_postgres_url.replace("%", "%%"))

    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(live_postgres_url)
    with engine.connect() as conn:
        tables = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
                )
            )
        }
        indexes = {
            row[0]
            for row in conn.execute(
                text(
                    "SELECT indexname FROM pg_indexes WHERE schemaname = 'public'"
                )
            )
        }
    engine.dispose()
    assert {"users", "workspaces", "verification_runs", "run_results"}.issubset(tables)
    assert {
        "uq_verification_runs_idempotency_key",
        "ix_verification_runs_status_created",
    }.issubset(indexes)


@pytest.mark.postgres
def test_live_atomic_concurrent_claim_skip_locked(
    live_postgres_url: str,
    clean_tables: None,
) -> None:
    """Verify concurrent runners claim distinct jobs on live PostgreSQL."""
    settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=live_postgres_url,
        RUNNER_AUTH_TOKEN=RUNNER_TEST_TOKEN,
    )
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {RUNNER_TEST_TOKEN}"}

    with TestClient(app) as setup_client:
        run_a = setup_client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/example-org/repo",
                "commit_sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            },
        ).json()["run_id"]
        run_b = setup_client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/example-org/repo",
                "commit_sha": "f9e8d7c6b5a4938271605f4e3d2c1b0a9f8e7d6c",
            },
        ).json()["run_id"]

    def _claim_as(runner_name: str) -> str | None:
        with TestClient(app) as worker_client:
            resp = worker_client.post(
                "/api/v1/runner/claim",
                json={"runner_id": runner_name, "capabilities": ["pytest"]},
                headers=headers,
            )
            assert resp.status_code == 200
            data = RunnerClaimResponse.model_validate(resp.json())
            return str(data.run.run_id) if data.run else None

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_claim_as, "runner-concurrent-1")
        f2 = pool.submit(_claim_as, "runner-concurrent-2")
        claimed_ids = {f1.result(), f2.result()}

    assert claimed_ids == {run_a, run_b}
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        engine.dispose()


@pytest.mark.postgres
def test_live_postgres_transaction_rollback_and_idempotent_submission(
    live_postgres_url: str,
    clean_tables: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify failed commit rolls back cleanly and retry remains idempotent on PostgreSQL."""
    settings = Settings(
        ENVIRONMENT="test",
        DATABASE_URL=live_postgres_url,
        RUNNER_AUTH_TOKEN=RUNNER_TEST_TOKEN,
    )
    app = create_app(settings)
    headers = {"Authorization": f"Bearer {RUNNER_TEST_TOKEN}"}
    commit_sha = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"

    with TestClient(app) as client:
        run_id = client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/example-org/repo",
                "commit_sha": commit_sha,
            },
        ).json()["run_id"]

        claim = client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-rollback-1"},
            headers=headers,
        )
        assert claim.status_code == 200

        hb = client.post(
            f"/api/v1/runner/runs/{run_id}/heartbeat",
            json={
                "runner_id": "runner-rollback-1",
                "job_status": "running",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            headers=headers,
        )
        assert hb.status_code == 200

        submission_payload = {
            "runner_id": "runner-rollback-1",
            "commit_sha": commit_sha,
            "job_status": "completed",
            "test_outcome": "failed",
            "summary": "Rollback recovery verification",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "idempotency_key": "rollback-idem-1",
        }

        original_commit = Session.commit

        def failing_commit(self: Session) -> None:
            raise SQLAlchemyError("simulated PostgreSQL commit failure")

        monkeypatch.setattr(Session, "commit", failing_commit)
        failed_submit = client.post(
            f"/api/v1/runner/runs/{run_id}/results",
            json=submission_payload,
            headers=headers,
        )
        assert failed_submit.status_code == 500
        assert failed_submit.json()["error"]["code"] == "DATABASE_ERROR"

        monkeypatch.setattr(Session, "commit", original_commit)

        # Verify database transaction rolled back cleanly (still running, 0 RunResult rows)
        engine = create_engine(live_postgres_url)
        with Session(engine) as check_db:
            persisted_run = check_db.get(VerificationRun, UUID(run_id))
            assert persisted_run is not None
            assert persisted_run.job_status == JobStatus.RUNNING.value
            assert persisted_run.test_outcome == TestOutcome.NOT_RUN.value
            result_count = check_db.scalar(
                select(func.count()).select_from(RunResult).where(
                    RunResult.run_id == UUID(run_id)
                )
            )
            assert result_count == 0
        engine.dispose()

        # First successful submission after rollback
        ok_submit = client.post(
            f"/api/v1/runner/runs/{run_id}/results",
            json=submission_payload,
            headers=headers,
        )
        assert ok_submit.status_code == 201
        parsed_ok = RunnerResultSubmissionResponse.model_validate(ok_submit.json())
        assert parsed_ok.accepted is True
        assert parsed_ok.duplicate is False
        assert parsed_ok.job_status is JobStatus.COMPLETED
        assert parsed_ok.test_outcome is TestOutcome.FAILED

        # Idempotent retry succeeds without duplicating RunResult rows
        retry_submit = client.post(
            f"/api/v1/runner/runs/{run_id}/results",
            json=submission_payload,
            headers=headers,
        )
        assert retry_submit.status_code == 200
        parsed_retry = RunnerResultSubmissionResponse.model_validate(retry_submit.json())
        assert parsed_retry.duplicate is True

        engine = create_engine(live_postgres_url)
        with Session(engine) as check_db:
            result_count = check_db.scalar(
                select(func.count()).select_from(RunResult).where(
                    RunResult.run_id == UUID(run_id)
                )
            )
            assert result_count == 1
        engine.dispose()

    app_engine = getattr(app.state, "engine", None)
    if app_engine is not None:
        app_engine.dispose()
