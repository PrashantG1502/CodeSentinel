"""Tests for repository-derived impact analysis, risk scoring, and /impact endpoint."""

from __future__ import annotations

import base64
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token, encrypt_provider_token
from app.db.models import FindingRecord, GitHubConnection, RunResult, User, VerificationRun, utc_now
from app.services import github_service, impact_service


def _make_run(
    *,
    repo_url: str = "https://github.com/acme/payment-service",
    test_outcome: str = "failed",
) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        repo_url=repo_url,
        commit_sha="a" * 40,
        test_outcome=test_outcome,
    )


def _make_finding(
    file_path: str,
    *,
    severity: str = "high",
    status: str = "open",
) -> SimpleNamespace:
    return SimpleNamespace(
        file_path=file_path,
        severity=severity,
        status=status,
    )


def test_python_ast_imports_and_direct_vs_inferred_tests() -> None:
    run = _make_run()
    findings = [_make_finding("app/payments/webhook.py", severity="high")]
    repo_tree = [
        "app/payments/__init__.py",
        "app/payments/webhook.py",
        "app/payments/ledger.py",
        "tests/test_webhook.py",
        "tests/test_ledger.py",
    ]
    source_files = {
        "app/payments/webhook.py": (
            "import json\n"
            "from .ledger import record_entry\n"
            "def handle():\n"
            "    return record_entry()\n"
        ),
        "tests/test_webhook.py": (
            "from app.payments.webhook import handle\n"
            "def test_handle():\n"
            "    assert handle() is None\n"
        ),
    }

    report = impact_service.analyze_impact_and_risk(
        run=run,  # type: ignore[arg-type]
        findings=findings,  # type: ignore[arg-type]
        checks=[{"name": "pytest", "outcome": "failed"}],
        source_files=source_files,
        repo_tree_paths=repo_tree,
        source_access_available=True,
    )

    assert report.analysis_status == "complete"
    assert report.source_access_available is True
    assert "app/payments/webhook.py" in report.parsed_files
    assert "tests/test_webhook.py" in report.associated_tests

    direct_imports = [e for e in report.edges if e.relationship_type == "direct_import"]
    assert len(direct_imports) == 1
    assert direct_imports[0].source == "app/payments/webhook.py"
    assert direct_imports[0].target == "app/payments/ledger.py"
    assert direct_imports[0].confidence == "high"
    assert direct_imports[0].line == 2

    direct_tests = [e for e in report.edges if e.relationship_type == "direct_test_import"]
    assert len(direct_tests) == 1
    assert direct_tests[0].source == "tests/test_webhook.py"
    assert direct_tests[0].target == "app/payments/webhook.py"

    # Security-sensitive path ("payment" + "webhook") + failed check + high finding
    assert report.risk.is_estimate is True
    assert report.risk.score >= 30
    assert report.risk.confidence == "high"


def test_typescript_imports_ignore_comments_and_resolve_extensions() -> None:
    run = _make_run()
    findings = [_make_finding("src/auth/session.ts", severity="medium")]
    repo_tree = [
        "src/auth/session.ts",
        "src/auth/token.ts",
        "src/auth/helper.js",
        "src/auth/__tests__/session.test.tsx",
    ]
    source_files = {
        "src/auth/session.ts": (
            "// import { fake } from './ignored';\n"
            "/* require('./also_ignored'); */\n"
            "import { verifyToken } from './token.js';\n"
            "const helper = require('./helper');\n"
        ),
    }

    report = impact_service.analyze_impact_and_risk(
        run=run,  # type: ignore[arg-type]
        findings=findings,  # type: ignore[arg-type]
        checks=[{"name": "tsc", "outcome": "passed"}],
        source_files=source_files,
        repo_tree_paths=repo_tree,
        source_access_available=True,
    )

    targets = {e.target for e in report.edges if e.relationship_type == "direct_import"}
    assert targets == {"src/auth/token.ts", "src/auth/helper.js"}

    inferred_tests = [e for e in report.edges if e.relationship_type == "inferred_test_naming"]
    assert len(inferred_tests) == 1
    assert inferred_tests[0].source == "src/auth/__tests__/session.test.tsx"
    assert inferred_tests[0].confidence == "medium"


def test_unsupported_language_and_malformed_python_reported_honestly() -> None:
    run = _make_run(test_outcome="unverified")
    findings = [
        _make_finding("cmd/server/main.go", severity="low"),
        _make_finding("app/broken.py", severity="medium"),
    ]
    source_files = {
        "app/broken.py": "def broken(:\n    pass\n",
    }

    report = impact_service.analyze_impact_and_risk(
        run=run,  # type: ignore[arg-type]
        findings=findings,  # type: ignore[arg-type]
        checks=[],
        source_files=source_files,
        repo_tree_paths=["cmd/server/main.go", "app/broken.py"],
        source_access_available=True,
    )

    assert report.analysis_status == "partial"
    assert set(report.unsupported_files) == {"app/broken.py", "cmd/server/main.go"}
    assert report.edges == []
    assert any("syntax error" in item.lower() for item in report.limitations)
    assert any("unsupported" in item.lower() for item in report.limitations)
    assert report.risk.confidence == "low"
    assert report.risk.missing_evidence


def test_impact_endpoint_end_to_end_and_ownership(
    app_factory,
    db_engine,
    monkeypatch,
) -> None:
    app = app_factory(auth_required=True)
    settings = app.state.settings

    with Session(db_engine) as db_session:
        owner = User(email="owner@example.com", display_name="Owner", auth_provider="github")
        other = User(email="other@example.com", display_name="Other", auth_provider="github")
        db_session.add_all([owner, other])
        db_session.flush()

        conn = GitHubConnection(
            user_id=owner.id,
            github_user_id="12345",
            github_login="owner",
            encrypted_access_token=encrypt_provider_token(
                plaintext="ghp_test_token_value",
                secret=settings.get_github_token_encryption_secret(),
            ),
            scopes=["repo"],
        )
        db_session.add(conn)

        run = VerificationRun(
            owner_user_id=owner.id,
            repo_url="https://github.com/acme/payment-service",
            commit_sha="b" * 40,
            branch="main",
            checks_requested=["pytest"],
            request_fingerprint="test-fp-owner-1",
            job_status="completed",
            test_outcome="failed",
        )
        db_session.add(run)
        db_session.flush()

        db_session.add(
            FindingRecord(
                run_id=run.id,
                rule_id="PYTEST-FAIL",
                severity="high",
                title="Webhook failure",
                message="Missing signature check",
                file_path="app/webhook.py",
                line=3,
                status="open",
                source="runner",
            )
        )
        db_session.add(
            RunResult(
                run_id=run.id,
                runner_id="test-runner-1",
                commit_sha=run.commit_sha,
                job_status="completed",
                test_outcome="failed",
                summary="1 failed",
                checks=[{"name": "pytest", "outcome": "failed", "duration_ms": 120, "message": "failed"}],
                findings=[],
                logs_excerpt="FAILED",
                logs_truncated=False,
                submission_idempotency_key="sub-key-1",
                submission_digest="sub-digest-1",
                started_at=utc_now(),
                completed_at=utc_now(),
            )
        )
        db_session.commit()
        owner_id, owner_email, owner_name = owner.id, owner.email, owner.display_name
        other_id, other_email, other_name = other.id, other.email, other.display_name
        run_id = run.id

    def _fake_github_get_json(path: str, *, token: str, settings):
        assert token == "ghp_test_token_value"
        if "/git/trees/" in path:
            return {
                "truncated": False,
                "tree": [
                    {"type": "blob", "path": "app/webhook.py"},
                    {"type": "blob", "path": "app/ledger.py"},
                    {"type": "blob", "path": "tests/test_webhook.py"},
                ],
            }
        if "/contents/app/webhook.py" in path:
            raw = base64.b64encode(b"from app import ledger\n").decode("ascii")
            return {"type": "file", "size": 24, "encoding": "base64", "content": raw}
        if "/contents/tests/test_webhook.py" in path:
            raw = base64.b64encode(b"from app import webhook\n").decode("ascii")
            return {"type": "file", "size": 25, "encoding": "base64", "content": raw}
        return {"type": "file", "size": 0, "encoding": "base64", "content": ""}

    monkeypatch.setattr(github_service, "_github_get_json", _fake_github_get_json)

    with TestClient(app) as client:
        unauth = client.get(f"/api/v1/runs/{run_id}/impact")
        assert unauth.status_code == 401

        jwt_secret = settings.jwt_secret.get_secret_value()
        other_token = create_access_token(
            secret=jwt_secret,
            user_id=other_id,
            email=other_email,
            display_name=other_name,
        )
        forbidden = client.get(
            f"/api/v1/runs/{run_id}/impact",
            headers={"Authorization": f"Bearer {other_token}"},
        )
        assert forbidden.status_code == 403

        owner_token = create_access_token(
            secret=jwt_secret,
            user_id=owner_id,
            email=owner_email,
            display_name=owner_name,
        )
        resp = client.get(
            f"/api/v1/runs/{run_id}/impact",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["analysis_status"] == "complete"
        assert body["source_access_available"] is True
        assert body["associated_tests"] == ["tests/test_webhook.py"]
        assert any(
            e["source"] == "app/webhook.py"
            and e["target"] == "app/ledger.py"
            and e["relationship_type"] == "direct_import"
            for e in body["edges"]
        )
        assert body["risk"]["is_estimate"] is True
        assert body["risk"]["score"] > 0

        missing = client.get(
            f"/api/v1/runs/{uuid4()}/impact",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert missing.status_code == 404


def test_impact_endpoint_metadata_only_when_no_github_token(
    client: TestClient,
    db_engine,
) -> None:
    with Session(db_engine) as db_session:
        run = VerificationRun(
            repo_url="https://github.com/acme/sample",
            commit_sha="c" * 40,
            branch="main",
            checks_requested=["pytest"],
            request_fingerprint="test-fp-anon-1",
            job_status="completed",
            test_outcome="passed",
        )
        db_session.add(run)
        db_session.flush()
        run_id = run.id
        db_session.commit()

    resp = client.get(f"/api/v1/runs/{run_id}/impact")
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis_status"] == "metadata_only"
    assert body["source_access_available"] is False
    assert body["edges"] == []
    assert body["risk"]["is_estimate"] is True
    assert body["limitations"]
