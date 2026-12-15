"""FastAPI dependencies for auth, ownership, rate limiting, and runner tokens."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from fastapi import Depends, Header, Request

from app.core.config import Settings
from app.core.errors import (
    ForbiddenError,
    RateLimitError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.rate_limit import InMemoryRateLimiter
from app.core.security import decode_access_token
from app.db.models import VerificationRun


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Verified user identity resolved from a Bearer JWT or session cookie."""

    user_id: UUID
    email: str
    display_name: str
    workspace_id: Optional[UUID] = None
    auth_provider: Optional[str] = None
    expires_at: Optional[datetime] = None


def get_app_settings(request: Request) -> Settings:
    """Return Settings attached to app.state."""
    return request.app.state.settings


def require_runner_auth(
    request: Request,
    authorization: Annotated[Optional[str], Header()] = None,
) -> None:
    """Verify Bearer token for runner-only endpoints using constant-time comparison."""
    settings = get_app_settings(request)
    expected_token = settings.runner_auth_token.get_secret_value().strip()
    if not expected_token:
        raise ServiceUnavailableError(
            "Runner authentication is not configured on the server.",
            code="RUNNER_AUTH_UNCONFIGURED",
        )

    if not authorization:
        raise UnauthorizedError("Missing Authorization header.")

    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthorizedError("Authorization header must use Bearer token scheme.")

    if not hmac.compare_digest(token.strip(), expected_token):
        raise UnauthorizedError("Invalid runner bearer token.")


def _extract_user_token(
    request: Request,
    authorization: Optional[str],
    settings: Settings,
) -> Optional[str]:
    """Extract user JWT from Authorization Bearer header or HttpOnly session cookie."""
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise UnauthorizedError(
                "Authorization header must use Bearer token scheme."
            )
        return token.strip()

    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    return None


def get_optional_principal(
    request: Request,
    authorization: Annotated[Optional[str], Header()] = None,
) -> Optional[AuthenticatedPrincipal]:
    """Resolve the current user if credentials are present or auth is required."""
    settings = get_app_settings(request)
    raw_token = _extract_user_token(request, authorization, settings)

    if raw_token is None:
        if settings.effective_auth_required:
            raise UnauthorizedError(
                "Authentication is required to access this endpoint."
            )
        return None

    claims = decode_access_token(
        raw_token,
        secret=settings.get_signing_secret(),
        algorithm=settings.jwt_algorithm,
    )
    return AuthenticatedPrincipal(
        user_id=claims.user_id,
        email=claims.email,
        display_name=claims.display_name,
        workspace_id=claims.workspace_id,
        expires_at=claims.expires_at,
    )


def require_authenticated_principal(
    request: Request,
    authorization: Annotated[Optional[str], Header()] = None,
) -> AuthenticatedPrincipal:
    """Require a valid user JWT or session cookie regardless of AUTH_REQUIRED."""
    settings = get_app_settings(request)
    raw_token = _extract_user_token(request, authorization, settings)
    if raw_token is None:
        raise UnauthorizedError("Authentication credentials are required.")

    claims = decode_access_token(
        raw_token,
        secret=settings.get_signing_secret(),
        algorithm=settings.jwt_algorithm,
    )
    return AuthenticatedPrincipal(
        user_id=claims.user_id,
        email=claims.email,
        display_name=claims.display_name,
        workspace_id=claims.workspace_id,
        expires_at=claims.expires_at,
    )


def enforce_run_ownership(
    run: VerificationRun,
    principal: Optional[AuthenticatedPrincipal],
    *,
    auth_required: bool = False,
) -> None:
    """Verify the caller is allowed to read or mutate the target VerificationRun."""
    if principal is None:
        if (
            auth_required
            or run.owner_user_id is not None
            or run.workspace_id is not None
        ):
            raise UnauthorizedError(
                "Authentication is required to access this verification run."
            )
        return

    if run.owner_user_id is None or run.owner_user_id != principal.user_id:
        raise ForbiddenError(
            "You do not have permission to access this verification run."
        )

    if (
        run.workspace_id is not None
        and principal.workspace_id is not None
        and run.workspace_id != principal.workspace_id
    ):
        raise ForbiddenError(
            "You do not have permission to access runs in this workspace."
        )


def _get_or_create_rate_limiter(request: Request, settings: Settings) -> InMemoryRateLimiter:
    limiter: Optional[InMemoryRateLimiter] = getattr(
        request.app.state, "rate_limiter", None
    )
    if limiter is None:
        limiter = InMemoryRateLimiter(
            max_requests=settings.rate_limit_requests,
            window_seconds=settings.rate_limit_window_seconds,
        )
        request.app.state.rate_limiter = limiter
    return limiter


def get_session_principal_if_present(
    request: Request,
    authorization: Annotated[Optional[str], Header()] = None,
) -> Optional[AuthenticatedPrincipal]:
    """Best-effort principal extraction without raising 401 when unauthenticated."""
    settings = get_app_settings(request)
    try:
        raw_token = _extract_user_token(request, authorization, settings)
        if raw_token is None:
            return None
        claims = decode_access_token(
            raw_token,
            secret=settings.get_signing_secret(),
            algorithm=settings.jwt_algorithm,
        )
    except (UnauthorizedError, ServiceUnavailableError):
        return None
    return AuthenticatedPrincipal(
        user_id=claims.user_id,
        email=claims.email,
        display_name=claims.display_name,
        workspace_id=claims.workspace_id,
        expires_at=claims.expires_at,
    )


def enforce_rate_limit(
    request: Request,
    principal: Annotated[
        Optional[AuthenticatedPrincipal],
        Depends(get_session_principal_if_present),
    ] = None,
) -> None:
    """Enforce configurable per-subject sliding-window rate limits."""
    settings = get_app_settings(request)
    if not settings.rate_limit_enabled:
        return

    limiter = _get_or_create_rate_limiter(request, settings)
    if principal is not None:
        subject_key = f"user:{principal.user_id}"
    else:
        client_host = request.client.host if request.client else "unknown"
        subject_key = f"ip:{client_host}"

    decision = limiter.check(subject_key)
    request.state.rate_limit_decision = decision
    if not decision.allowed:
        raise RateLimitError(retry_after_seconds=decision.retry_after_seconds)
