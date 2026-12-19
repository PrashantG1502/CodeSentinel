"""Security hardening regression tests for Phase 16 audit findings."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.v1.auth import _safe_redirect_target
from app.core.config import ConfigurationError, Settings, validate_startup_configuration
from app.core.errors import ServiceUnavailableError, UnauthorizedError
from app.core.logging import sanitize_log_text
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    sign_oauth_state,
    verify_oauth_state,
)
from backend.tests.conftest import JWT_TEST_SECRET


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def test_jwt_rejects_boolean_non_finite_exp_and_bad_typ() -> None:
    """Reject boolean/NaN expiration values and unsupported JWT typ headers."""
    exp_future = int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp())

    # Invalid typ header
    header_bad_typ = _b64(b'{"alg":"HS256","typ":"at+jwt"}')
    payload_ok = _b64(
        json.dumps(
            {"sub": str(uuid4()), "email": "u@example.com", "exp": exp_future}
        ).encode("utf-8")
    )
    sig = _b64(
        hmac.new(
            JWT_TEST_SECRET.encode("utf-8"),
            f"{header_bad_typ}.{payload_ok}".encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    with pytest.raises(UnauthorizedError):
        decode_access_token(
            f"{header_bad_typ}.{payload_ok}.{sig}", secret=JWT_TEST_SECRET
        )

    # Boolean exp or NaN exp
    header_ok = _b64(b'{"alg":"HS256","typ":"JWT"}')
    for bad_payload_raw in (
        f'{{"sub":"{uuid4()}","email":"u@example.com","exp":true}}'.encode("utf-8"),
        f'{{"sub":"{uuid4()}","email":"u@example.com","exp":NaN}}'.encode("utf-8"),
    ):
        payload_seg = _b64(bad_payload_raw)
        bad_sig = _b64(
            hmac.new(
                JWT_TEST_SECRET.encode("utf-8"),
                f"{header_ok}.{payload_seg}".encode("ascii"),
                hashlib.sha256,
            ).digest()
        )
        with pytest.raises(UnauthorizedError):
            decode_access_token(
                f"{header_ok}.{payload_seg}.{bad_sig}", secret=JWT_TEST_SECRET
            )


def test_oauth_state_is_single_use_and_redirect_target_validated() -> None:
    """Consuming an OAuth state twice fails cleanly and unsafe redirect targets fail closed."""
    state = sign_oauth_state(secret=JWT_TEST_SECRET, provider="google")
    verify_oauth_state(secret=JWT_TEST_SECRET, state=state, provider="google")

    with pytest.raises(UnauthorizedError, match="already been used"):
        verify_oauth_state(secret=JWT_TEST_SECRET, state=state, provider="google")

    assert _safe_redirect_target("http://localhost:3000/") == "http://localhost:3000"
    assert _safe_redirect_target("/dashboard") == "/dashboard"
    for bad_url in ("javascript:alert(1)", "//evil.example/redirect", "data:text/html,hi"):
        with pytest.raises(ServiceUnavailableError):
            _safe_redirect_target(bad_url)


def test_email_identity_conflict_across_distinct_user_ids(app_factory) -> None:
    """Two distinct JWT user_ids claiming the same email cannot hijack ownership."""
    app = app_factory(auth_required=True)
    token_1 = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=uuid4(),
        email="shared@example.com",
        display_name="User One",
    )
    token_2 = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=uuid4(),
        email="shared@example.com",
        display_name="User Two",
    )
    payload = {
        "repo_url": "https://github.com/org/repo",
        "commit_sha": "c" * 40,
        "branch": "main",
        "checks_requested": ["pytest"],
        "timeout_seconds": 60,
    }
    with TestClient(app) as client:
        resp1 = client.post(
            "/api/v1/runs",
            json=payload,
            headers={"Authorization": f"Bearer {token_1}"},
        )
        assert resp1.status_code == 201

        resp2 = client.post(
            "/api/v1/runs",
            json=payload,
            headers={"Authorization": f"Bearer {token_2}"},
        )
        assert resp2.status_code == 409
        assert resp2.json()["error"]["code"] == "ACCOUNT_CONFLICT"


def test_rate_limiter_bounds_tracked_keys_and_security_headers_attached(client: TestClient) -> None:
    """Rate limiter evicts keys cleanly under IP spray and API responses carry hardening headers."""
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=60, max_tracked_keys=5)
    for i in range(25):
        decision = limiter.check(f"ip:10.0.0.{i}", now=100.0 + i * 0.01)
        assert decision.allowed is True
    assert len(limiter._buckets) <= 5

    resp = client.get("/api/v1/runs")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Cache-Control") == "no-store"
    csp = resp.headers.get("Content-Security-Policy", "")
    assert "default-src 'none'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-eval" not in csp


def test_log_sanitization_strips_tokens_and_crlf() -> None:
    """Log sanitizer scrubs API/OAuth tokens and removes CRLF log injection characters."""
    raw = (
        "oauth access_token=ghp_1234567890abcdef and key=sk-secretvalue12345 "
        "and google=AIzaSyDummyKeyValue123\r\nFAKE_LOG_LINE"
    )
    cleaned = sanitize_log_text(raw)
    assert "ghp_1234567890abcdef" not in cleaned
    assert "sk-secretvalue12345" not in cleaned
    assert "AIzaSyDummyKeyValue123" not in cleaned
    assert "\r" not in cleaned
    assert "\n" not in cleaned
    assert "[REDACTED]" in cleaned


def test_rate_limiter_threshold_window_reset_and_key_isolation() -> None:
    """Rate limiter enforces thresholds, resets after window, and isolates keys."""
    limiter = InMemoryRateLimiter(max_requests=2, window_seconds=10)

    d1 = limiter.check("ip:1.1.1.1", now=100.0)
    d2 = limiter.check("ip:1.1.1.1", now=101.0)
    d3 = limiter.check("ip:1.1.1.1", now=102.0)
    assert d1.allowed is True and d1.remaining == 1
    assert d2.allowed is True and d2.remaining == 0
    assert d3.allowed is False and d3.retry_after_seconds >= 1

    # Key isolation: another key still has full quota
    other = limiter.check("ip:2.2.2.2", now=102.0)
    assert other.allowed is True and other.remaining == 1

    # Window reset after 10s
    after_reset = limiter.check("ip:1.1.1.1", now=111.5)
    assert after_reset.allowed is True


def test_oauth_state_expiry_and_concurrent_single_use_consumption() -> None:
    """Expired OAuth states are rejected and concurrent consumption succeeds at most once."""
    expired_payload = _b64(
        json.dumps(
            {
                "provider": "google",
                "nonce": "expired-nonce-1",
                "exp": int((datetime.now(timezone.utc) - timedelta(seconds=10)).timestamp()),
            }
        ).encode("utf-8")
    )
    sig = _b64(
        hmac.new(
            JWT_TEST_SECRET.encode("utf-8"),
            expired_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    with pytest.raises(UnauthorizedError, match="expired"):
        verify_oauth_state(
            secret=JWT_TEST_SECRET,
            state=f"{expired_payload}.{sig}",
            provider="google",
        )

    state = sign_oauth_state(secret=JWT_TEST_SECRET, provider="github")

    def _consume() -> str:
        try:
            verify_oauth_state(secret=JWT_TEST_SECRET, state=state, provider="github")
            return "ok"
        except UnauthorizedError:
            return "rejected"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: _consume(), range(8)))

    assert outcomes.count("ok") == 1
    assert outcomes.count("rejected") == 7


def test_single_worker_guard_rejects_multi_worker_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Multi-worker env settings fail fast because rate limit & OAuth state are in-memory."""
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DATABASE_URL="postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused",
        RUNNER_AUTH_TOKEN="test-runner-token-0123456789",
    )
    with pytest.raises(ConfigurationError, match="WEB_CONCURRENCY=2 is unsupported"):
        validate_startup_configuration(settings)
