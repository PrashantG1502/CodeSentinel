"""FastAPI dependencies for runner authentication and settings access."""

from __future__ import annotations

import hmac
from typing import Annotated, Optional

from fastapi import Header, Request

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError, UnauthorizedError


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
        raise UnauthorizedError("Missing runner Authorization header.")

    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError("Authorization header must use 'Bearer <token>' format.")

    provided_token = parts[1].strip()
    if not hmac.compare_digest(
        provided_token.encode("utf-8"), expected_token.encode("utf-8")
    ):
        raise UnauthorizedError("Invalid runner bearer token.")
