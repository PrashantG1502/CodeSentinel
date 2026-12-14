"""HS256 JWT and HMAC OAuth state signing/verification helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import secrets
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from uuid import UUID

from app.core.errors import ServiceUnavailableError, UnauthorizedError

_MAX_CONSUMED_OAUTH_STATES = 5_000
_OAUTH_STATE_LOCK = threading.Lock()
_CONSUMED_OAUTH_STATES: dict[str, float] = {}


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Non-standard JSON numeric constant {value!r} rejected.")


def _strict_json_loads(raw_bytes: bytes) -> Any:
    return json.loads(
        raw_bytes.decode("utf-8"),
        parse_constant=_reject_json_constant,
    )


def _validate_finite_timestamp(raw: Any, label: str) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise UnauthorizedError(f"{label} is missing or malformed.")
    ts = float(raw)
    if not math.isfinite(ts):
        raise UnauthorizedError(f"{label} must be finite.")
    return ts


@dataclass(frozen=True)
class TokenClaims:
    """Validated user JWT claims."""

    user_id: UUID
    email: str
    display_name: str
    workspace_id: Optional[UUID]
    expires_at: datetime


def create_access_token(
    *,
    secret: str,
    user_id: UUID,
    email: str,
    display_name: str,
    workspace_id: Optional[UUID] = None,
    expires_minutes: int = 1440,
    algorithm: str = "HS256",
    now: Optional[datetime] = None,
) -> str:
    """Create a signed HS256 JWT access token for an authenticated user."""
    if algorithm != "HS256":
        raise ServiceUnavailableError(
            f"Unsupported JWT algorithm {algorithm!r}.",
            code="AUTH_MISCONFIGURED",
        )
    if not secret or len(secret.strip()) < 16:
        raise ServiceUnavailableError(
            "User session signing secret is not configured cleanly on the server.",
            code="AUTH_UNCONFIGURED",
        )

    issued_at = now or datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=expires_minutes)
    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "name": display_name,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": secrets.token_hex(12),
    }
    if workspace_id is not None:
        payload["workspace_id"] = str(workspace_id)

    header_segment = _b64url_encode(
        json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    payload_segment = _b64url_encode(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature = hmac.new(
        secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    return f"{header_segment}.{payload_segment}.{_b64url_encode(signature)}"


def decode_access_token(
    token: str,
    *,
    secret: str,
    algorithm: str = "HS256",
    now: Optional[datetime] = None,
) -> TokenClaims:
    """Verify and decode an HS256 JWT access token."""
    if algorithm != "HS256":
        raise ServiceUnavailableError(
            f"Unsupported JWT algorithm {algorithm!r}.",
            code="AUTH_MISCONFIGURED",
        )
    if not secret or len(secret.strip()) < 16:
        raise ServiceUnavailableError(
            "User session authentication is not configured on the server.",
            code="AUTH_UNCONFIGURED",
        )

    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        raise UnauthorizedError("Malformed authentication token.")

    header_segment, payload_segment, signature_segment = parts
    try:
        header = _strict_json_loads(_b64url_decode(header_segment))
        payload = _strict_json_loads(_b64url_decode(payload_segment))
        provided_sig = _b64url_decode(signature_segment)
    except Exception as exc:
        raise UnauthorizedError("Invalid authentication token encoding.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise UnauthorizedError("Unsupported token signature algorithm.")
    typ = header.get("typ")
    if typ is not None and str(typ).upper() != "JWT":
        raise UnauthorizedError("Unsupported authentication token type.")

    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    expected_sig = hmac.new(
        secret.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise UnauthorizedError("Invalid authentication token signature.")

    if not isinstance(payload, dict):
        raise UnauthorizedError("Invalid authentication token claims.")

    exp_ts = _validate_finite_timestamp(
        payload.get("exp"), "Authentication token expiration"
    )
    current_ts = (now or datetime.now(timezone.utc)).timestamp()
    if exp_ts <= current_ts:
        raise UnauthorizedError("Authentication token has expired.")

    try:
        user_id = UUID(str(payload.get("sub", "")))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Authentication token has invalid subject.") from exc

    workspace_raw = payload.get("workspace_id")
    workspace_id: Optional[UUID] = None
    if workspace_raw is not None:
        try:
            workspace_id = UUID(str(workspace_raw))
        except (ValueError, TypeError) as exc:
            raise UnauthorizedError("Authentication token has invalid workspace_id.") from exc

    email = str(payload.get("email", "")).strip()
    display_name = str(payload.get("name", email or "User")).strip()
    if not email:
        raise UnauthorizedError("Authentication token is missing email claim.")

    return TokenClaims(
        user_id=user_id,
        email=email,
        display_name=display_name,
        workspace_id=workspace_id,
        expires_at=datetime.fromtimestamp(exp_ts, tz=timezone.utc),
    )


def sign_oauth_state(*, secret: str, provider: str) -> str:
    """Create a short-lived HMAC-signed OAuth CSRF state parameter."""
    nonce = secrets.token_urlsafe(16)
    exp = int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp())
    body = _b64url_encode(
        json.dumps({"provider": provider, "nonce": nonce, "exp": exp}).encode("utf-8")
    )
    sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    )
    return f"{body}.{sig}"


def verify_oauth_state(*, secret: str, state: str, provider: str) -> None:
    """Validate and consume a single-use OAuth CSRF state parameter."""
    parts = state.split(".")
    if len(parts) != 2 or not all(parts):
        raise UnauthorizedError("Invalid OAuth state parameter.")
    body, sig_part = parts
    try:
        provided_sig = _b64url_decode(sig_part)
        expected_sig = hmac.new(
            secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise UnauthorizedError("OAuth state signature mismatch.")
        data = _strict_json_loads(_b64url_decode(body))
    except UnauthorizedError:
        raise
    except Exception as exc:
        raise UnauthorizedError("Malformed OAuth state parameter.") from exc

    if not isinstance(data, dict) or data.get("provider") != provider:
        raise UnauthorizedError("OAuth state provider mismatch.")
    exp_ts = _validate_finite_timestamp(data.get("exp"), "OAuth state expiration")
    now_ts = datetime.now(timezone.utc).timestamp()
    if exp_ts <= now_ts:
        raise UnauthorizedError("OAuth state parameter has expired.")

    nonce = str(data.get("nonce", "")).strip()
    if not nonce:
        raise UnauthorizedError("OAuth state parameter is missing nonce.")

    with _OAUTH_STATE_LOCK:
        expired_nonces = [k for k, v in _CONSUMED_OAUTH_STATES.items() if v <= now_ts]
        for expired_key in expired_nonces:
            del _CONSUMED_OAUTH_STATES[expired_key]
        if nonce in _CONSUMED_OAUTH_STATES:
            raise UnauthorizedError("OAuth state parameter has already been used.")
        if len(_CONSUMED_OAUTH_STATES) >= _MAX_CONSUMED_OAUTH_STATES:
            oldest_key = min(_CONSUMED_OAUTH_STATES, key=lambda k: _CONSUMED_OAUTH_STATES[k])
            del _CONSUMED_OAUTH_STATES[oldest_key]
        _CONSUMED_OAUTH_STATES[nonce] = exp_ts
