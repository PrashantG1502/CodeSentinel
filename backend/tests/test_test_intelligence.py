"""Integration tests for AI test generation lifecycle and deterministic flaky test detection."""

from __future__ import annotations

import json
from uuid import uuid4

from codesentinel_ai import AiProvider, AiProviderError
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models import TestCaseObservation, User, VerificationRun, utc_now
from app.services import test_intelligence_service


class _FakeAiProvider(AiProvider):
    def __init__(self, raw_json: str | None = None, *, fail: bool = False) -> None:
        self._raw_json = raw_json or "{}"
        self._fail = fail

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3.1-flash-lite"

    def generate_findings_json(self, **kwargs) -> str:
        return "{}"

    def generate_json_from_prompt(self, *, system_prompt: str, user_prompt: str) -> str:
        if self._fail:
            raise AiProviderError("Simulated Gemini outage")
        return self._raw_json


def test_generated_test_lifecycle_approval_claim_and_provider_error(
    app_factory,
    db_engine,
    runner_headers,
    monkeypatch,
) -> None:
    app = app_factory(auth_required=True)
    settings = app.state.settings
    jwt_secret = settings.jwt_secret.get_secret_value()

    with Session(db_engine) as db_session:
        owner = User(email="gt-owner@example.com", display_name="Owner", auth_provider="github")
        other = User(email="gt-other@example.com", display_name="Other", auth_provider="github")
        db_session.add_all([owner, other])
        db_session.flush()

        run = VerificationRun(
            owner_user_id=owner.id,
            repo_url="https://github.com/acme/pay",
            commit_sha="f" * 40,
            branch="main",
            checks_requested=["pytest"],
            request_fingerprint=f"fp-{uuid4()}",
            job_status="completed",
            test_outcome="failed",
            completed_at=utc_now(),
        )
        db_session.add(run)
        db_session.commit()
        owner_id, owner_email, owner_name = owner.id, owner.email, owner.display_name
        other_id, other_email, other_name = other.id, other.email, other.display_name
        run_id = run.id

    owner_token = create_access_token(
        secret=jwt_secret, user_id=owner_id, email=owner_email, display_name=owner_name
    )
    other_token = create_access_token(
        secret=jwt_secret, user_id=other_id, email=other_email, display_name=other_name
    )

    valid_ai_json = json.dumps(
        {
            "target_file_path": "app/webhook.py",
            "test_file_path": "tests/test_generated_webhook.py",
            "framework": "pytest",
            "target_behavior": "Ensure unsigned requests fail",
            "rationale": "Guards signature check",
            "test_code": "def test_unsigned_rejected():\n    assert 1 == 1\n",
            "source_references": ["app/webhook.py:1"],
            "limitations": [],
        }
    )

    # Provider failure -> 503
    monkeypatch.setattr(
        test_intelligence_service,
        "build_provider",
        lambda _s: _FakeAiProvider(fail=True),
    )
    with TestClient(app) as client:
        err_resp = client.post(
            f"/api/v1/runs/{run_id}/generated-tests",
            json={},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert err_resp.status_code == 503, err_resp.text

        # Now succeed
        monkeypatch.setattr(
            test_intelligence_service,
            "build_provider",
            lambda _s: _FakeAiProvider(valid_ai_json),
        )
        assert (
            client.post(
                f"/api/v1/runs/{run_id}/generated-tests",
                json={},
                headers={"Authorization": f"Bearer {other_token}"},
            ).status_code
            == 403
        )

        created = client.post(
            f"/api/v1/runs/{run_id}/generated-tests",
            json={},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert created.status_code == 201
        gen = created.json()
        test_id = gen["test_id"]
        assert gen["status"] == "proposed"

        # Cannot verify before approval
        assert (
            client.post(
                f"/api/v1/generated-tests/{test_id}/verify",
                headers={"Authorization": f"Bearer {owner_token}"},
            ).status_code
            == 409
        )

        # Wrong digest rejected
        assert (
            client.post(
                f"/api/v1/generated-tests/{test_id}/decision",
                json={"decision": "approve", "content_digest": "0" * 64},
                headers={"Authorization": f"Bearer {owner_token}"},
            ).status_code
            == 409
        )

        # Approve & verify
        approved = client.post(
            f"/api/v1/generated-tests/{test_id}/decision",
            json={"decision": "approve", "content_digest": gen["content_digest"]},
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"

        ver = client.post(
            f"/api/v1/generated-tests/{test_id}/verify",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert ver.status_code == 200
        assert ver.json()["status"] == "verifying"

        claim = client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "gt-runner", "capabilities": ["pytest"]},
            headers=runner_headers,
        )
        assert claim.status_code == 200
        assert claim.json()["claimed"] is True
        assert "tests/test_generated_webhook.py" in (claim.json()["run"]["candidate_patch_diff"] or "")


def test_flaky_test_detection_classifications_and_comparability(
    app_factory,
    db_engine,
) -> None:
    app = app_factory(auth_required=True)
    settings = app.state.settings
    jwt_secret = settings.jwt_secret.get_secret_value()

    with Session(db_engine) as db_session:
        owner = User(email="flaky@example.com", display_name="Owner", auth_provider="github")
        db_session.add(owner)
        db_session.flush()

        runs = []
        for i in range(3):
            r = VerificationRun(
                owner_user_id=owner.id,
                repo_url="https://github.com/acme/pay",
                commit_sha="a" * 40,
                branch="main",
                checks_requested=["pytest"],
                request_fingerprint=f"fp-flaky-{i}-{uuid4()}",
                job_status="completed",
                test_outcome="passed" if i % 2 == 0 else "failed",
            )
            db_session.add(r)
            runs.append(r)
        db_session.flush()

        # 1. Intermittent pass/fail -> suspected_flaky
        for idx, outcome in enumerate(["passed", "failed", "passed"]):
            db_session.add(
                TestCaseObservation(
                    run_id=runs[idx].id,
                    owner_user_id=owner.id,
                    repo_url="https://github.com/acme/pay",
                    commit_sha="a" * 40,
                    environment_key="pytest",
                    test_nodeid="tests/test_pay.py::test_intermittent",
                    outcome=outcome,
                )
            )
        # 2. Single observation -> insufficient_sample
        db_session.add(
            TestCaseObservation(
                run_id=runs[0].id,
                owner_user_id=owner.id,
                repo_url="https://github.com/acme/pay",
                commit_sha="a" * 40,
                environment_key="pytest",
                test_nodeid="tests/test_pay.py::test_single",
                outcome="failed",
            )
        )
        # 3. Error outcomes -> infrastructure_error
        for idx in range(2):
            db_session.add(
                TestCaseObservation(
                    run_id=runs[idx].id,
                    owner_user_id=owner.id,
                    repo_url="https://github.com/acme/pay",
                    commit_sha="a" * 40,
                    environment_key="pytest" if idx == 0 else "pytest,ruff",
                    test_nodeid="tests/test_pay.py::test_infra",
                    outcome="error",
                )
            )
        db_session.commit()
        owner_id, owner_email, owner_name = owner.id, owner.email, owner.display_name

    token = create_access_token(
        secret=jwt_secret, user_id=owner_id, email=owner_email, display_name=owner_name
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/flaky-tests").status_code == 401
        resp = client.get(
            "/api/v1/flaky-tests",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        by_node = {item["test_nodeid"]: item for item in resp.json()["items"]}

        assert by_node["tests/test_pay.py::test_intermittent"]["classification"] == "suspected_flaky"
        assert by_node["tests/test_pay.py::test_intermittent"]["sample_size"] == 3
        assert by_node["tests/test_pay.py::test_single"]["classification"] == "insufficient_sample"
        assert by_node["tests/test_pay.py::test_infra"]["classification"] == "infrastructure_error"
        assert by_node["tests/test_pay.py::test_infra"]["comparable_environments"] == 2
