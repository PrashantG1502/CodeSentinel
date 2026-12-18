"""Comprehensive tests for GitHub OAuth authorization, permissions, source retrieval, and runner auth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.core.config import (
    ConfigurationError,
    Settings,
    describe_github_token_encryption,
    run_config_diagnostic,
)
from app.core.errors import ServiceUnavailableError, UnauthorizedError
from app.core.logging import sanitize_log_text
from app.core.security import (
    _b64url_encode,
    _derive_legacy_v1_keys,
    _legacy_v1_ctr_keystream,
    create_access_token,
    decrypt_provider_token,
    encrypt_provider_token,
)
from app.db.models import GitHubConnection, User, VerificationRun
from app.main import create_app
from app.services import github_service
from backend.tests.conftest import BACKEND_ROOT, JWT_TEST_SECRET, RUNNER_TEST_TOKEN

pytestmark = pytest.mark.usefixtures("clean_tables")

SHA_MAIN = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
SHA_FEATURE = "1234567890abcdef1234567890abcdef12345678"
_ORIG_ASYNC_CLIENT = httpx.AsyncClient
_ORIG_SYNC_CLIENT = httpx.Client


def _install_mock_github_clients(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    transport = httpx.MockTransport(handler)

    def _async_client(*args, **kwargs):
        kwargs.pop("transport", None)
        return _ORIG_ASYNC_CLIENT(*args, transport=transport, **kwargs)

    def _sync_client(*args, **kwargs):
        kwargs.pop("transport", None)
        return _ORIG_SYNC_CLIENT(*args, transport=transport, **kwargs)

    monkeypatch.setattr("app.api.v1.auth.httpx.AsyncClient", _async_client)
    monkeypatch.setattr(github_service.httpx, "Client", _sync_client)


def _make_legacy_v1_blob(*, plaintext: str, secret: str) -> str:
    raw = plaintext.encode("utf-8")
    enc_key, mac_key = _derive_legacy_v1_keys(secret)
    nonce = secrets.token_bytes(16)
    stream = _legacy_v1_ctr_keystream(enc_key, nonce, len(raw))
    ciphertext = bytes(b ^ k for b, k in zip(raw, stream))
    tag = hmac.new(mac_key, b"v1:" + nonce + ciphertext, hashlib.sha256).digest()
    return f"v1.{_b64url_encode(nonce)}.{_b64url_encode(ciphertext)}.{_b64url_encode(tag)}"


def test_provider_token_encryption_roundtrip_and_tamper_rejection() -> None:
    """GitHub OAuth tokens use vetted AES-256-GCM (v2), reject tampering, wrong keys, and malformed blobs."""
    raw_token = "gho_exampleSuperSecretToken123456"
    blob_a = encrypt_provider_token(plaintext=raw_token, secret=JWT_TEST_SECRET)
    blob_b = encrypt_provider_token(plaintext=raw_token, secret=JWT_TEST_SECRET)
    assert raw_token not in blob_a
    assert blob_a.startswith("v2.")
    assert blob_b.startswith("v2.")
    assert blob_a != blob_b  # Unique 96-bit nonces
    assert decrypt_provider_token(token_blob=blob_a, secret=JWT_TEST_SECRET) == raw_token

    parts = blob_a.split(".")
    assert len(parts) == 3

    # Tampered ciphertext/GCM tag
    tampered_ct = parts[2][:-2] + ("AA" if not parts[2].endswith("AA") else "BB")
    with pytest.raises(UnauthorizedError):
        decrypt_provider_token(
            token_blob=f"{parts[0]}.{parts[1]}.{tampered_ct}",
            secret=JWT_TEST_SECRET,
        )

    # Tampered nonce
    tampered_nonce = parts[1][:-2] + ("AA" if not parts[1].endswith("AA") else "BB")
    with pytest.raises(UnauthorizedError):
        decrypt_provider_token(
            token_blob=f"{parts[0]}.{tampered_nonce}.{parts[2]}",
            secret=JWT_TEST_SECRET,
        )

    # Wrong decryption key
    with pytest.raises(UnauthorizedError):
        decrypt_provider_token(
            token_blob=blob_a,
            secret="different-wrong-secret-0123456789abcdef",
        )

    # Malformed / truncated / unsupported version blobs
    for bad_blob in (
        "",
        "v2.onlytwo",
        "v2.not!base64.also!bad",
        f"v2.{_b64url_encode(b'short')}.{parts[2]}",
        f"v2.{parts[1]}.{_b64url_encode(b'tiny')}",
        f"v99.{parts[1]}.{parts[2]}",
    ):
        with pytest.raises(UnauthorizedError):
            decrypt_provider_token(token_blob=bad_blob, secret=JWT_TEST_SECRET)

    with pytest.raises(ServiceUnavailableError):
        encrypt_provider_token(plaintext=raw_token, secret="short")


def test_legacy_v1_token_compatibility_and_deliberate_migration(
    app_factory, db_engine
) -> None:
    """Existing v1 blobs remain readable untouched until explicitly migrated to v2 AES-GCM."""
    legacy_secret = "legacy-dev-secret-0123456789abcdef"
    new_dedicated_key = "dedicated-prod-aesgcm-key-0123456789abcdef"
    legacy_token = "gho_legacyExistingUserToken999999"
    v1_blob = _make_legacy_v1_blob(plaintext=legacy_token, secret=legacy_secret)
    assert v1_blob.startswith("v1.")

    user_id = uuid4()
    with Session(db_engine) as session:
        session.add(
            User(id=user_id, email="legacy@example.com", display_name="Legacy User")
        )
        session.flush()
        session.add(
            GitHubConnection(
                user_id=user_id,
                github_user_id="7777",
                github_login="legacy-gh",
                scopes="read:user repo",
                encrypted_access_token=v1_blob,
                token_type="bearer",
            )
        )
        session.commit()

    legacy_settings = Settings(
        ENVIRONMENT="development",
        DATABASE_URL="postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused",
        RUNNER_AUTH_TOKEN=RUNNER_TEST_TOKEN,
        GITHUB_TOKEN_ENCRYPTION_KEY=legacy_secret,
    )
    with Session(db_engine) as session:
        # Reading legacy v1 token succeeds AND never silently mutates the stored row.
        assert (
            github_service.get_decrypted_github_token(
                session, user_id=user_id, settings=legacy_settings
            )
            == legacy_token
        )
        stored = session.execute(
            select(GitHubConnection).where(GitHubConnection.user_id == user_id)
        ).scalar_one()
        assert stored.encrypted_access_token == v1_blob

        # Deliberate migration upgrades v1 -> v2 AES-GCM under the new dedicated key.
        prod_settings = Settings(
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused",
            RUNNER_AUTH_TOKEN=RUNNER_TEST_TOKEN,
            JWT_SECRET=JWT_TEST_SECRET,
            GITHUB_TOKEN_ENCRYPTION_KEY=new_dedicated_key,
        )
        stats = github_service.migrate_legacy_github_tokens(
            session, settings=prod_settings, legacy_secret=legacy_secret
        )
        assert stats == {"scanned": 1, "migrated": 1, "already_v2": 0}

        session.refresh(stored)
        assert stored.encrypted_access_token.startswith("v2.")
        assert legacy_token not in stored.encrypted_access_token
        assert (
            github_service.get_decrypted_github_token(
                session, user_id=user_id, settings=prod_settings
            )
            == legacy_token
        )

        # Rerunning migration is idempotent.
        rerun = github_service.migrate_legacy_github_tokens(
            session, settings=prod_settings, legacy_secret=legacy_secret
        )
        assert rerun == {"scanned": 1, "migrated": 0, "already_v2": 1}


def test_github_token_encryption_key_policy_production_vs_development() -> None:
    """Production requires a distinct dedicated >=32-char key; non-prod allows safe fallback."""
    base_kwargs = {
        "DATABASE_URL": "postgresql+psycopg://postgres:unused@127.0.0.1:5432/unused",
        "RUNNER_AUTH_TOKEN": RUNNER_TEST_TOKEN,
        "JWT_SECRET": JWT_TEST_SECRET,
        "FRONTEND_BASE_URL": "https://app.codesentinel.example",
        "OAUTH_REDIRECT_BASE_URL": "https://api.codesentinel.example",
    }

    # 1. Production WITHOUT GITHUB_TOKEN_ENCRYPTION_KEY must fail closed (no JWT fallback).
    prod_missing = Settings(ENVIRONMENT="production", GITHUB_TOKEN_ENCRYPTION_KEY="", **base_kwargs)
    with pytest.raises(ServiceUnavailableError):
        prod_missing.get_github_token_encryption_secret()
    with pytest.raises(ConfigurationError, match="GITHUB_TOKEN_ENCRYPTION_KEY"):
        create_app(prod_missing)

    # 2. Production with short, placeholder, or JWT-identical key must also fail closed.
    for bad_key in (
        "too-short-secret-20chars",
        "your-github-token-encryption-key-min-32-chars",
        JWT_TEST_SECRET,
    ):
        prod_bad = Settings(
            ENVIRONMENT="production", GITHUB_TOKEN_ENCRYPTION_KEY=bad_key, **base_kwargs
        )
        with pytest.raises(ServiceUnavailableError):
            prod_bad.get_github_token_encryption_secret()
        with pytest.raises(ConfigurationError):
            create_app(prod_bad)

    # 3. Valid dedicated production key starts cleanly and exposes no secret in diagnostics.
    dedicated_prod_key = "prod-dedicated-gh-token-key-0123456789abcdef"
    prod_ok = Settings(
        ENVIRONMENT="production",
        GITHUB_TOKEN_ENCRYPTION_KEY=dedicated_prod_key,
        **base_kwargs,
    )
    app = create_app(prod_ok)
    assert app is not None
    assert prod_ok.get_github_token_encryption_secret() == dedicated_prod_key
    _code, diag = run_config_diagnostic(check_db=False, settings=prod_ok)
    assert diag["github_token_encryption"]["configured"] is True
    assert diag["github_token_encryption"]["dedicated"] is True
    assert diag["github_token_encryption"]["source"] == "github_token_encryption_key"
    assert dedicated_prod_key not in json.dumps(diag)
    assert JWT_TEST_SECRET not in json.dumps(diag)

    # 4. Non-production safely falls back to JWT_SECRET when dedicated key unset,
    #    but fails closed if an explicit weak/placeholder dedicated key is supplied.
    dev_fallback = Settings(ENVIRONMENT="development", GITHUB_TOKEN_ENCRYPTION_KEY="", **base_kwargs)
    assert dev_fallback.get_github_token_encryption_secret() == JWT_TEST_SECRET
    meta = describe_github_token_encryption(dev_fallback)
    assert meta["configured"] is True
    assert meta["dedicated"] is False
    assert meta["source"] == "jwt_secret_fallback"

    dev_explicit_weak = Settings(
        ENVIRONMENT="development", GITHUB_TOKEN_ENCRYPTION_KEY="short", **base_kwargs
    )
    with pytest.raises(ServiceUnavailableError):
        dev_explicit_weak.get_github_token_encryption_secret()


def test_github_oauth_full_flow_private_repo_source_and_runner_auth(
    app_factory,
    db_engine,
    runner_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    caplog,
) -> None:
    """Verify full flow: GitHub OAuth -> encrypted token -> repo/branch/source -> run -> runner clone auth."""
    raw_gh_token = "gho_liveAuthorizedToken9876543210"
    source_code_text = "def verify_me():\n    return 'ok'\n"
    encoded_source = base64.b64encode(source_code_text.encode("utf-8")).decode("ascii")

    def _gh_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        auth_header = request.headers.get("Authorization", "")

        if request.url.host == "github.com" and path == "/login/oauth/access_token":
            return httpx.Response(
                200,
                json={
                    "access_token": raw_gh_token,
                    "token_type": "bearer",
                    "scope": "read:user,user:email,repo",
                },
            )

        if auth_header != f"Bearer {raw_gh_token}":
            return httpx.Response(401, json={"message": "Bad credentials"})

        if path == "/user":
            return httpx.Response(
                200,
                json={"id": 424242, "login": "octo-dev", "name": "Octo Dev", "email": None},
            )
        if path == "/user/emails":
            return httpx.Response(
                200,
                json=[{"email": "octo-dev@example.com", "primary": True, "verified": True}],
            )
        if path == "/user/repos":
            vis = request.url.params.get("visibility", "all")
            all_repos = [
                {
                    "id": 1001,
                    "name": "private-sentinel",
                    "full_name": "octo-org/private-sentinel",
                    "private": True,
                    "default_branch": "main",
                    "html_url": "https://github.com/octo-org/private-sentinel",
                    "clone_url": "https://github.com/octo-org/private-sentinel.git",
                    "description": "Private verification target",
                    "updated_at": "2026-12-16T10:00:00Z",
                    "owner": {"login": "octo-org"},
                    "permissions": {"pull": True, "push": True, "admin": False},
                },
                {
                    "id": 1002,
                    "name": "public-demo",
                    "full_name": "octo-dev/public-demo",
                    "private": False,
                    "default_branch": "main",
                    "html_url": "https://github.com/octo-dev/public-demo",
                    "clone_url": "https://github.com/octo-dev/public-demo.git",
                    "description": "Public repository",
                    "owner": {"login": "octo-dev"},
                    "permissions": {"pull": True, "push": False, "admin": False},
                },
            ]
            if vis == "private":
                all_repos = [r for r in all_repos if r["private"]]
            elif vis == "public":
                all_repos = [r for r in all_repos if not r["private"]]
            return httpx.Response(200, json=all_repos)
        if path == "/repos/octo-org/private-sentinel":
            return httpx.Response(
                200,
                json={
                    "id": 1001,
                    "name": "private-sentinel",
                    "full_name": "octo-org/private-sentinel",
                    "private": True,
                    "default_branch": "main",
                    "html_url": "https://github.com/octo-org/private-sentinel",
                    "clone_url": "https://github.com/octo-org/private-sentinel.git",
                    "owner": {"login": "octo-org"},
                    "permissions": {"pull": True, "push": True, "admin": False},
                },
            )
        if path == "/repos/octo-org/private-sentinel/branches":
            return httpx.Response(
                200,
                json=[
                    {"name": "main", "commit": {"sha": SHA_MAIN}, "protected": True},
                    {"name": "feat/auth", "commit": {"sha": SHA_FEATURE}, "protected": False},
                ],
            )
        if path == "/repos/octo-org/private-sentinel/contents":
            return httpx.Response(
                200,
                json=[
                    {"name": "src", "path": "src", "type": "dir", "size": 0, "sha": "dir1"},
                    {
                        "name": "README.md",
                        "path": "README.md",
                        "type": "file",
                        "size": 120,
                        "sha": "file1",
                    },
                ],
            )
        if path == "/repos/octo-org/private-sentinel/contents/src/app.py":
            return httpx.Response(
                200,
                json={
                    "name": "app.py",
                    "path": "src/app.py",
                    "type": "file",
                    "size": len(source_code_text),
                    "sha": "blob1",
                    "encoding": "base64",
                    "content": encoded_source,
                },
            )
        if path == f"/repos/octo-org/private-sentinel/commits/{SHA_MAIN}":
            return httpx.Response(200, json={"sha": SHA_MAIN})
        return httpx.Response(404, json={"message": f"Unhandled path {path}"})

    _install_mock_github_clients(monkeypatch, _gh_handler)

    app = app_factory(
        auth_required=True,
        github_client_id="gh-client-123",
        github_client_secret="gh-secret-xyz",
    )
    with TestClient(app) as client:
        with caplog.at_level("INFO"):
            start_resp = client.get("/api/v1/auth/github", follow_redirects=False)
            assert start_resp.status_code == 302
            parsed_loc = urlsplit(start_resp.headers["location"])
            qs = parse_qs(parsed_loc.query)
            assert "repo" in qs["scope"][0]
            state_val = qs["state"][0]

            cb_resp = client.get(
                f"/api/v1/auth/github/callback?code=auth-code-ok&state={state_val}",
                follow_redirects=False,
            )
            assert cb_resp.status_code == 302
            assert "cs_session" in client.cookies

        # Token must be encrypted at rest in DB and absent from status/logs.
        with Session(db_engine) as session:
            conn_row = session.execute(select(GitHubConnection)).scalar_one()
            assert conn_row.github_login == "octo-dev"
            assert conn_row.github_user_id == "424242"
            assert conn_row.encrypted_access_token.startswith("v2.")
            assert raw_gh_token not in conn_row.encrypted_access_token

        status_resp = client.get("/api/v1/github/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["connected"] is True
        assert status_data["github_login"] == "octo-dev"
        assert "repo" in status_data["scopes"]
        assert raw_gh_token not in json.dumps(status_data)

        # List repositories and inspect private repo branches & source files.
        repos_resp = client.get("/api/v1/github/repositories?visibility=private")
        assert repos_resp.status_code == 200
        assert [r["full_name"] for r in repos_resp.json()["items"]] == [
            "octo-org/private-sentinel"
        ]

        branches_resp = client.get(
            "/api/v1/github/repositories/octo-org/private-sentinel/branches"
        )
        assert branches_resp.status_code == 200
        assert branches_resp.json()["default_branch"] == "main"
        assert branches_resp.json()["items"][0]["commit_sha"] == SHA_MAIN

        tree_resp = client.get(
            "/api/v1/github/repositories/octo-org/private-sentinel/source?ref=main"
        )
        assert tree_resp.status_code == 200
        assert tree_resp.json()["kind"] == "tree"
        assert [e["name"] for e in tree_resp.json()["entries"]] == ["src", "README.md"]

        file_resp = client.get(
            f"/api/v1/github/repositories/octo-org/private-sentinel/source?ref={SHA_MAIN}&path=src/app.py"
        )
        assert file_resp.status_code == 200
        assert file_resp.json()["kind"] == "file"
        assert file_resp.json()["content"] == source_code_text

        # Submit verification run for authorized private repository.
        run_resp = client.post(
            "/api/v1/github/runs",
            json={
                "owner": "octo-org",
                "repo": "private-sentinel",
                "branch": "main",
                "commit_sha": SHA_MAIN,
                "checks_requested": ["pytest"],
            },
        )
        assert run_resp.status_code == 201
        run_id = run_resp.json()["run_id"]

        # Runner claims the job and requests ephemeral source clone auth.
        claim_resp = client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-gh-1", "capabilities": ["pytest"]},
            headers=runner_headers,
        )
        assert claim_resp.status_code == 200
        assert claim_resp.json()["run"]["run_id"] == run_id

        source_auth_resp = client.post(
            f"/api/v1/runner/runs/{run_id}/source-auth",
            json={"runner_id": "runner-gh-1"},
            headers=runner_headers,
        )
        assert source_auth_resp.status_code == 200
        assert source_auth_resp.json() == {
            "authenticated": True,
            "provider": "github",
            "username": "x-access-token",
            "access_token": raw_gh_token,
        }

        # Disconnect clears stored token and disables further GitHub repo queries.
        del_resp = client.delete("/api/v1/github/connection")
        assert del_resp.status_code == 204
        assert client.get("/api/v1/github/status").json()["connected"] is False
        assert client.get("/api/v1/github/repositories").status_code == 403

        logs_joined = "\n".join(rec.getMessage() for rec in caplog.records)
        assert raw_gh_token not in logs_joined


def test_authenticated_user_can_link_github_to_existing_account(
    app_factory, db_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An authenticated Google/JWT user can link GitHub access onto their own account."""
    user_id = uuid4()
    with Session(db_engine) as session:
        session.add(
            User(
                id=user_id,
                email="primary@example.com",
                display_name="Primary User",
                auth_provider="google",
            )
        )
        session.commit()
    token = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=user_id,
        email="primary@example.com",
        display_name="Primary User",
    )
    headers = {"Authorization": f"Bearer {token}"}

    def _gh_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            return httpx.Response(
                200,
                json={"access_token": "gho_linkedAccountToken1234", "scope": "repo"},
            )
        if request.url.path == "/user":
            return httpx.Response(
                200,
                json={"id": 9901, "login": "linked-gh", "email": "gh@example.com"},
            )
        return httpx.Response(404, json={})

    _install_mock_github_clients(monkeypatch, _gh_handler)
    app = app_factory(
        auth_required=True,
        github_client_id="gh-client-123",
        github_client_secret="gh-secret-xyz",
    )
    with TestClient(app) as client:
        auth_resp = client.post("/api/v1/github/authorize", headers=headers)
        assert auth_resp.status_code == 200
        state_val = parse_qs(urlsplit(auth_resp.json()["authorize_url"]).query)["state"][0]

        cb_resp = client.get(
            f"/api/v1/auth/github/callback?code=ok&state={state_val}",
            follow_redirects=False,
        )
        assert cb_resp.status_code == 302
        assert cb_resp.headers["location"].endswith("/repositories")

        status_resp = client.get("/api/v1/github/status", headers=headers)
        assert status_resp.status_code == 200
        assert status_resp.json()["connected"] is True
        assert status_resp.json()["github_login"] == "linked-gh"

        with Session(db_engine) as session:
            user = session.get(User, user_id)
            assert user is not None
            assert user.email == "primary@example.com"


def test_github_unauthorized_private_repo_denied_and_revoked_tokens_handled(
    app_factory, db_engine, runner_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Enforce 401/403 on unauthorized users, forbidden private repos, and invalid GitHub tokens."""
    app = app_factory(
        auth_required=True,
        github_client_id="gh-client-123",
        github_client_secret="gh-secret-xyz",
    )
    user_id = uuid4()
    jwt_token = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=user_id,
        email="tester@example.com",
        display_name="Tester",
    )
    user_headers = {"Authorization": f"Bearer {jwt_token}"}

    with TestClient(app) as client:
        # Anonymous requests blocked cleanly.
        assert client.get("/api/v1/github/status").status_code == 401
        assert client.post("/api/v1/github/authorize").status_code == 401
        assert client.get("/api/v1/github/repositories").status_code == 401
        assert client.get("/api/v1/github/repositories/org/private/branches").status_code == 401
        assert client.get("/api/v1/github/repositories/org/private/source").status_code == 401
        assert (
            client.post(
                "/api/v1/github/runs",
                json={"owner": "org", "repo": "private", "commit_sha": SHA_MAIN},
            ).status_code
            == 401
        )
        assert client.delete("/api/v1/github/connection").status_code == 401

        # Authenticated user without GitHub authorization gets 403 GITHUB_NOT_CONNECTED.
        not_conn = client.get("/api/v1/github/repositories", headers=user_headers)
        assert not_conn.status_code == 403
        assert not_conn.json()["error"]["code"] == "GITHUB_NOT_CONNECTED"

        # Seed a user + GitHub connection directly to test repo permissions & upstream failures.
        with Session(db_engine) as session:
            user = User(id=user_id, email="tester@example.com", display_name="Tester")
            session.add(user)
            session.flush()
            github_service.upsert_github_connection(
                session,
                user=user,
                github_user_id="555",
                github_login="tester-gh",
                scopes="read:user repo",
                access_token="gho_validButLimited123456",
                token_type="bearer",
                settings=app.state.settings,
            )

        # Case A: Repo exists on GitHub with pull=False or 403/404 -> access denied.
        def _forbidden_handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/repos/secret-org/no-pull":
                return httpx.Response(
                    200,
                    json={
                        "id": 900,
                        "name": "no-pull",
                        "full_name": "secret-org/no-pull",
                        "private": True,
                        "default_branch": "main",
                        "owner": {"login": "secret-org"},
                        "permissions": {"pull": False, "push": False, "admin": False},
                    },
                )
            if request.url.path == "/repos/secret-org/hidden":
                return httpx.Response(404, json={"message": "Not Found"})
            return httpx.Response(403, json={"message": "Forbidden"})

        _install_mock_github_clients(monkeypatch, _forbidden_handler)

        r_no_pull = client.get(
            "/api/v1/github/repositories/secret-org/no-pull/branches", headers=user_headers
        )
        assert r_no_pull.status_code == 403
        assert r_no_pull.json()["error"]["code"] == "GITHUB_FORBIDDEN"

        r_hidden = client.get(
            "/api/v1/github/repositories/secret-org/hidden/source", headers=user_headers
        )
        assert r_hidden.status_code == 404

        r_run_denied = client.post(
            "/api/v1/github/runs",
            json={"owner": "secret-org", "repo": "no-pull", "commit_sha": SHA_MAIN},
            headers=user_headers,
        )
        assert r_run_denied.status_code == 403

        # Direct /api/v1/runs also rejects forbidden private GitHub repos when GitHub-connected.
        r_direct_denied = client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/secret-org/no-pull",
                "commit_sha": SHA_MAIN,
            },
            headers=user_headers,
        )
        assert r_direct_denied.status_code == 403

        # Traversal in owner/repo/path is rejected cleanly (422).
        assert (
            client.get(
                "/api/v1/github/repositories/secret-org/no-pull/source?path=../etc/passwd",
                headers=user_headers,
            ).status_code
            == 422
        )

        # Case B: Revoked/invalid GitHub token -> 401 GITHUB_TOKEN_INVALID without secret leak.
        def _revoked_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"message": "Bad credentials"})

        _install_mock_github_clients(monkeypatch, _revoked_handler)
        revoked_resp = client.get("/api/v1/github/repositories", headers=user_headers)
        assert revoked_resp.status_code == 401
        assert revoked_resp.json()["error"]["code"] == "GITHUB_TOKEN_INVALID"
        assert "gho_validButLimited123456" not in revoked_resp.text

        # Case C: GitHub network failure -> 503 GITHUB_UNAVAILABLE; rate limit -> 429.
        def _network_error_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Connection timed out", request=request)

        _install_mock_github_clients(monkeypatch, _network_error_handler)
        net_err = client.get("/api/v1/github/repositories", headers=user_headers)
        assert net_err.status_code == 503
        assert net_err.json()["error"]["code"] == "GITHUB_UNAVAILABLE"

        def _rate_limit_handler(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                403,
                headers={"X-RateLimit-Remaining": "0"},
                json={"message": "API rate limit exceeded"},
            )

        _install_mock_github_clients(monkeypatch, _rate_limit_handler)
        rate_err = client.get("/api/v1/github/repositories", headers=user_headers)
        assert rate_err.status_code == 429

        # Case D: Runner source-auth rejects missing runner token and wrong runner ID.
        unowned_run = VerificationRun(
            repo_url="https://github.com/secret-org/no-pull",
            commit_sha=SHA_MAIN,
            request_fingerprint="a" * 64,
            job_status="claimed",
            runner_id="runner-a",
        )
        with Session(db_engine) as session:
            session.add(unowned_run)
            session.commit()
            seeded_id = unowned_run.id

        assert client.post(f"/api/v1/runner/runs/{seeded_id}/source-auth", json={"runner_id": "runner-a"}).status_code == 401
        assert (
            client.post(
                f"/api/v1/runner/runs/{seeded_id}/source-auth",
                json={"runner_id": "runner-wrong"},
                headers=runner_headers,
            ).status_code
            == 409
        )
        no_auth_public = client.post(
            f"/api/v1/runner/runs/{seeded_id}/source-auth",
            json={"runner_id": "runner-a"},
            headers=runner_headers,
        )
        assert no_auth_public.status_code == 200
        assert no_auth_public.json()["authenticated"] is False

        # OAuth callback error / denied authorization returns 401 cleanly.
        denied_cb = client.get("/api/v1/auth/github/callback?error=access_denied")
        assert denied_cb.status_code == 401

        # ?link=true while unauthenticated must fail closed (401), never silently log in.
        assert client.get("/api/v1/auth/github?link=true", follow_redirects=False).status_code == 401

        # GitHub repo URLs with extra path segments/query are rejected cleanly (422).
        bad_url_resp = client.post(
            "/api/v1/runs",
            json={
                "repo_url": "https://github.com/secret-org/no-pull/extra/path",
                "commit_sha": SHA_MAIN,
            },
            headers=user_headers,
        )
        assert bad_url_resp.status_code == 422

        # Fine-grained GitHub PATs (github_pat_...) and Basic auth headers scrub cleanly.
        scrubbed = sanitize_log_text(
            "header Basic dXNlcjpzZWNyZXQ= pat=github_pat_11ABCDEFGH_0123456789"
        )
        assert "dXNlcjpzZWNyZXQ=" not in scrubbed
        assert "github_pat_11ABCDEFGH_0123456789" not in scrubbed


def test_github_disconnect_cors_preflight_allows_delete(app, client: TestClient) -> None:
    """CORS preflight for DELETE /api/v1/github/connection permits configured origin and DELETE."""
    origin = app.state.settings.cors_origins_list[0]
    resp = client.options(
        "/api/v1/github/connection",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == origin
    allowed_methods = {
        method.strip().upper()
        for method in resp.headers.get("access-control-allow-methods", "").split(",")
        if method.strip()
    }
    assert "DELETE" in allowed_methods


def test_github_run_resolves_omitted_sha_pins_across_claim_and_handles_idempotency_and_missing_commit(
    app_factory,
    db_engine,
    runner_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When commit_sha is omitted, POST /api/v1/github/runs resolves and pins branch head SHA."""
    app = app_factory(
        auth_required=True,
        github_client_id="gh-client-123",
        github_client_secret="gh-secret-xyz",
    )
    user_id = uuid4()
    with Session(db_engine) as session:
        user = User(id=user_id, email="pinner@example.com", display_name="Pinner")
        session.add(user)
        session.flush()
        github_service.upsert_github_connection(
            session,
            user=user,
            github_user_id="888",
            github_login="pinner-gh",
            scopes="read:user repo",
            access_token="gho_pinningTestToken123456",
            token_type="bearer",
            settings=app.state.settings,
        )

    token = create_access_token(
        secret=JWT_TEST_SECRET,
        user_id=user_id,
        email="pinner@example.com",
        display_name="Pinner",
    )
    headers = {"Authorization": f"Bearer {token}"}

    branch_head = SHA_FEATURE

    def _gh_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/repos/octo-org/pinned-repo":
            return httpx.Response(
                200,
                json={
                    "id": 2001,
                    "name": "pinned-repo",
                    "full_name": "octo-org/pinned-repo",
                    "private": True,
                    "default_branch": "main",
                    "html_url": "https://github.com/octo-org/pinned-repo",
                    "clone_url": "https://github.com/octo-org/pinned-repo.git",
                    "owner": {"login": "octo-org"},
                    "permissions": {"pull": True, "push": False, "admin": False},
                },
            )
        if request.url.raw_path == b"/repos/octo-org/pinned-repo/commits/feat%2Fpin":
            return httpx.Response(200, json={"sha": branch_head})
        if path == f"/repos/octo-org/pinned-repo/commits/{'f' * 40}":
            return httpx.Response(404, json={"message": "No commit found for SHA"})
        return httpx.Response(404, json={"message": f"Unhandled path {path}"})

    _install_mock_github_clients(monkeypatch, _gh_handler)

    with TestClient(app) as client:
        # 1. Omitted commit_sha resolves branch head before persistence & runner claim.
        create_resp = client.post(
            "/api/v1/github/runs",
            json={
                "owner": "octo-org",
                "repo": "pinned-repo",
                "branch": "feat/pin",
                "idempotency_key": "gh-pin-key-1",
            },
            headers=headers,
        )
        assert create_resp.status_code == 201
        created = create_resp.json()
        assert created["commit_sha"] == SHA_FEATURE
        run_id = created["run_id"]

        # 2. Idempotent replay while branch head is unchanged returns 200 with same pinned SHA.
        replay_resp = client.post(
            "/api/v1/github/runs",
            json={
                "owner": "octo-org",
                "repo": "pinned-repo",
                "branch": "feat/pin",
                "idempotency_key": "gh-pin-key-1",
            },
            headers=headers,
        )
        assert replay_resp.status_code == 200
        assert replay_resp.json()["run_id"] == run_id
        assert replay_resp.json()["commit_sha"] == SHA_FEATURE

        # 3. Even if the branch moves on GitHub, replaying the key cannot mutate the pinned SHA.
        branch_head = SHA_MAIN
        moved_replay = client.post(
            "/api/v1/github/runs",
            json={
                "owner": "octo-org",
                "repo": "pinned-repo",
                "branch": "feat/pin",
                "idempotency_key": "gh-pin-key-1",
            },
            headers=headers,
        )
        assert moved_replay.status_code == 409
        assert moved_replay.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

        # 4. Runner claim receives the original pinned SHA_FEATURE, not the moved branch head.
        claim_resp = client.post(
            "/api/v1/runner/claim",
            json={"runner_id": "runner-pin-1", "capabilities": ["pytest"]},
            headers=runner_headers,
        )
        assert claim_resp.status_code == 200
        assert claim_resp.json()["claimed"] is True
        assert claim_resp.json()["run"]["run_id"] == run_id
        assert claim_resp.json()["run"]["commit_sha"] == SHA_FEATURE
        assert claim_resp.json()["run"]["branch"] == "feat/pin"

        # 5. Unavailable commit SHA fails safely with 404 and does not create a run.
        missing_resp = client.post(
            "/api/v1/github/runs",
            json={
                "owner": "octo-org",
                "repo": "pinned-repo",
                "branch": "feat/pin",
                "commit_sha": "f" * 40,
            },
            headers=headers,
        )
        assert missing_resp.status_code == 404


@pytest.mark.postgres
def test_live_postgres_github_connections_migration_0005(
    live_postgres_url: str, clean_tables: None
) -> None:
    """Verify migration 0005 creates and drops github_connections cleanly on PostgreSQL."""
    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", live_postgres_url.replace("%", "%%"))

    command.downgrade(alembic_cfg, "20261215_0004")
    eng = create_engine(live_postgres_url)
    try:
        with eng.connect() as conn:
            assert "github_connections" not in inspect(conn).get_table_names()

        command.upgrade(alembic_cfg, "head")
        with eng.connect() as conn:
            assert "github_connections" in inspect(conn).get_table_names()
    finally:
        command.upgrade(alembic_cfg, "head")
        eng.dispose()
