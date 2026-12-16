"""User authentication and honest OAuth integration routes (/api/v1/auth)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal, Optional
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthenticatedPrincipal,
    enforce_rate_limit,
    get_app_settings,
    get_optional_principal,
    get_session_principal_if_present,
    require_authenticated_principal,
)
from app.core.config import Settings
from app.core.errors import ConflictError, ServiceUnavailableError, UnauthorizedError
from app.core.security import (
    create_access_token,
    sign_oauth_state,
    verify_oauth_state,
    verify_oauth_state_claims,
)
from app.db.models import User, utc_now
from app.db.session import get_db
from app.schemas import (
    AuthenticatedUserResponse,
    AuthProvidersStatusResponse,
)
from app.services import github_service

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["auth"],
    dependencies=[Depends(enforce_rate_limit)],
)


@dataclass(frozen=True)
class _OAuthProviderSpec:
    name: Literal["google", "github"]
    authorize_url: str
    token_url: str
    scope: str
    client_id: str
    client_secret: str


@dataclass(frozen=True)
class _OAuthIdentity:
    subject: str
    email: str
    display_name: str
    login: str
    access_token: str
    token_type: str
    scope: str


def _get_provider_spec(
    provider: Literal["google", "github"], settings: Settings
) -> _OAuthProviderSpec:
    if provider == "google":
        client_id = settings.google_client_id.strip()
        client_secret = settings.google_client_secret.get_secret_value().strip()
        spec = _OAuthProviderSpec(
            name="google",
            authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
            token_url="https://oauth2.googleapis.com/token",
            scope="openid email profile",
            client_id=client_id,
            client_secret=client_secret,
        )
    else:
        client_id = settings.github_client_id.strip()
        client_secret = settings.github_client_secret.get_secret_value().strip()
        gh_base = settings.github_oauth_base_url.rstrip("/")
        gh_scope = settings.github_oauth_scope.strip() or "read:user user:email repo"
        spec = _OAuthProviderSpec(
            name="github",
            authorize_url=f"{gh_base}/login/oauth/authorize",
            token_url=f"{gh_base}/login/oauth/access_token",
            scope=gh_scope,
            client_id=client_id,
            client_secret=client_secret,
        )

    if not spec.client_id or not spec.client_secret:
        raise ServiceUnavailableError(
            f"{provider.title()} OAuth credentials are not configured. "
            f"Set {provider.upper()}_CLIENT_ID and {provider.upper()}_CLIENT_SECRET.",
            code="OAUTH_NOT_CONFIGURED",
        )
    return spec


def _callback_uri(settings: Settings, provider: str) -> str:
    return f"{settings.oauth_redirect_base_url.rstrip('/')}/api/v1/auth/{provider}/callback"


async def _fetch_oauth_identity(
    spec: _OAuthProviderSpec,
    *,
    code: str,
    redirect_uri: str,
    settings: Optional[Settings] = None,
) -> _OAuthIdentity:
    """Exchange authorization code with the real OAuth provider for identity and token."""
    gh_api_base = (
        settings.github_api_base_url.rstrip("/")
        if settings is not None
        else "https://api.github.com"
    )
    timeout = settings.github_api_timeout_seconds if settings is not None else 10.0
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        token_resp = await client.post(
            spec.token_url,
            data={
                "client_id": spec.client_id,
                "client_secret": spec.client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
        if token_resp.status_code >= 400:
            raise UnauthorizedError(
                f"{spec.name.title()} OAuth token exchange was rejected."
            )
        token_data: dict[str, Any] = token_resp.json()
        access_token = str(token_data.get("access_token", "")).strip()
        if not access_token:
            raise UnauthorizedError(
                f"{spec.name.title()} OAuth response did not include an access token."
            )
        token_type = str(token_data.get("token_type", "bearer")).strip() or "bearer"
        granted_scope = str(token_data.get("scope", spec.scope)).strip()

        auth_headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if spec.name == "google":
            profile_resp = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers=auth_headers,
            )
            if profile_resp.status_code >= 400:
                raise UnauthorizedError("Failed to fetch Google user profile.")
            profile = profile_resp.json()
            subject = str(profile.get("sub", "")).strip()
            email = str(profile.get("email", "")).strip().lower()
            name = str(profile.get("name", email)).strip() or email
            login = email
        else:
            gh_headers = {
                **auth_headers,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "CodeSentinel-Verification-Platform",
            }
            user_resp = await client.get(
                f"{gh_api_base}/user", headers=gh_headers
            )
            if user_resp.status_code >= 400:
                raise UnauthorizedError("Failed to fetch GitHub user profile.")
            user_data = user_resp.json()
            subject = str(user_data.get("id", "")).strip()
            login = str(user_data.get("login") or "").strip()
            name = str(
                user_data.get("name") or login or "GitHub User"
            ).strip()
            email = str(user_data.get("email") or "").strip().lower()
            if not email:
                emails_resp = await client.get(
                    f"{gh_api_base}/user/emails", headers=gh_headers
                )
                if emails_resp.status_code < 400:
                    emails = emails_resp.json()
                    if isinstance(emails, list):
                        primary = next(
                            (
                                item
                                for item in emails
                                if isinstance(item, dict)
                                and item.get("primary")
                                and item.get("verified")
                            ),
                            None,
                        )
                        fallback_verified = next(
                            (
                                item
                                for item in emails
                                if isinstance(item, dict) and item.get("verified")
                            ),
                            None,
                        )
                        selected = primary or fallback_verified
                        if selected is not None:
                            email = str(selected.get("email", "")).strip().lower()

    if not subject or not email:
        raise UnauthorizedError(
            f"{spec.name.title()} profile did not return a verified identity."
        )
    return _OAuthIdentity(
        subject=subject,
        email=email,
        display_name=name,
        login=login or name,
        access_token=access_token,
        token_type=token_type,
        scope=granted_scope,
    )


def _upsert_oauth_user(
    db: Session,
    *,
    provider: str,
    subject: str,
    email: str,
    display_name: str,
) -> User:
    now = utc_now()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            display_name=display_name,
            auth_provider=provider,
            provider_subject=subject,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
    else:
        user.display_name = display_name
        user.auth_provider = provider
        user.provider_subject = subject
        user.updated_at = now
    db.commit()
    db.refresh(user)
    return user


def _safe_redirect_target(raw_url: str) -> str:
    cleaned = raw_url.strip().rstrip("/") or "/"
    if cleaned.startswith("/") and not cleaned.startswith("//"):
        return cleaned
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return cleaned
    raise ServiceUnavailableError(
        "Configured FRONTEND_BASE_URL is invalid for session redirects.",
        code="AUTH_MISCONFIGURED",
    )


def _issue_session_redirect(
    *,
    user: User,
    settings: Settings,
    next_path: str = "",
) -> RedirectResponse:
    secret = settings.get_signing_secret()
    token = create_access_token(
        secret=secret,
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        expires_minutes=settings.jwt_expire_minutes,
        algorithm=settings.jwt_algorithm,
    )
    base_target = _safe_redirect_target(settings.frontend_base_url)
    suffix = next_path if next_path.startswith("/") else ""
    redirect = RedirectResponse(
        url=f"{base_target}{suffix}",
        status_code=status.HTTP_302_FOUND,
    )
    redirect.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )
    return redirect


@router.get("/providers", response_model=AuthProvidersStatusResponse)
def auth_providers_status(
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_session_principal_if_present)
    ],
) -> AuthProvidersStatusResponse:
    """Report which real OAuth providers are configured and current session state."""
    return AuthProvidersStatusResponse(
        auth_required=settings.effective_auth_required,
        providers={
            "google": bool(
                settings.google_client_id.strip()
                and settings.google_client_secret.get_secret_value().strip()
            ),
            "github": bool(
                settings.github_client_id.strip()
                and settings.github_client_secret.get_secret_value().strip()
            ),
        },
        session_authenticated=principal is not None,
    )


@router.get("/me", response_model=AuthenticatedUserResponse)
def get_current_user_endpoint(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
) -> AuthenticatedUserResponse:
    """Return profile details for the authenticated user session."""
    user = db.execute(select(User).where(User.id == principal.user_id)).scalar_one_or_none()
    return AuthenticatedUserResponse(
        user_id=principal.user_id,
        email=user.email if user else principal.email,
        display_name=user.display_name if user else principal.display_name,
        auth_provider=user.auth_provider if user else principal.auth_provider,
        workspace_id=principal.workspace_id,
        expires_at=principal.expires_at,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Response:
    """Clear the HttpOnly user session cookie."""
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/google")
def google_oauth_start(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RedirectResponse:
    """Start real Google OAuth 2.0 authorization redirect if configured."""
    spec = _get_provider_spec("google", settings)
    secret = settings.get_signing_secret()
    if not secret or len(secret.strip()) < 16:
        raise ServiceUnavailableError(
            "Session signing secret is not configured cleanly.",
            code="AUTH_UNCONFIGURED",
        )
    params = {
        "client_id": spec.client_id,
        "redirect_uri": _callback_uri(settings, "google"),
        "response_type": "code",
        "scope": spec.scope,
        "state": sign_oauth_state(secret=secret, provider="google"),
        "access_type": "online",
    }
    return RedirectResponse(
        url=f"{spec.authorize_url}?{urlencode(params)}",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/google/callback")
async def google_oauth_callback(
    code: Annotated[str, Query(min_length=1)],
    state: Annotated[str, Query(min_length=1)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RedirectResponse:
    """Handle Google OAuth callback and issue signed HttpOnly session cookie."""
    spec = _get_provider_spec("google", settings)
    verify_oauth_state(
        secret=settings.get_signing_secret(), state=state, provider="google"
    )
    identity = await _fetch_oauth_identity(
        spec, code=code, redirect_uri=_callback_uri(settings, "google"), settings=settings
    )
    user = _upsert_oauth_user(
        db,
        provider="google",
        subject=identity.subject,
        email=identity.email,
        display_name=identity.display_name,
    )
    return _issue_session_redirect(user=user, settings=settings)


@router.get("/github")
def github_oauth_start(
    settings: Annotated[Settings, Depends(get_app_settings)],
    principal: Annotated[
        Optional[AuthenticatedPrincipal], Depends(get_session_principal_if_present)
    ] = None,
    link: bool = False,
) -> RedirectResponse:
    """Start real GitHub OAuth authorization redirect if configured."""
    spec = _get_provider_spec("github", settings)
    secret = settings.get_signing_secret()
    if not secret or len(secret.strip()) < 16:
        raise ServiceUnavailableError(
            "Session signing secret is not configured cleanly.",
            code="AUTH_UNCONFIGURED",
        )
    if link and principal is None:
        raise UnauthorizedError("Authentication is required to link a GitHub account.")
    link_user_id = principal.user_id if (link and principal is not None) else None
    params = {
        "client_id": spec.client_id,
        "redirect_uri": _callback_uri(settings, "github"),
        "scope": spec.scope,
        "state": sign_oauth_state(
            secret=secret,
            provider="github",
            link_user_id=link_user_id,
        ),
    }
    return RedirectResponse(
        url=f"{spec.authorize_url}?{urlencode(params)}",
        status_code=status.HTTP_302_FOUND,
    )


@router.get("/github/callback")
async def github_oauth_callback(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    code: Annotated[Optional[str], Query(min_length=1)] = None,
    state: Annotated[Optional[str], Query(min_length=1)] = None,
    error: Optional[str] = None,
) -> RedirectResponse:
    """Handle GitHub OAuth callback, persist encrypted authorization, and set session."""
    spec = _get_provider_spec("github", settings)
    if error:
        raise UnauthorizedError("GitHub authorization was denied or cancelled.")
    if not code or not state:
        raise UnauthorizedError("Missing GitHub authorization code or state.")

    link_user_id = verify_oauth_state_claims(
        secret=settings.get_signing_secret(), state=state, provider="github"
    )
    identity = await _fetch_oauth_identity(
        spec, code=code, redirect_uri=_callback_uri(settings, "github"), settings=settings
    )
    if link_user_id is not None:
        user = db.execute(select(User).where(User.id == link_user_id)).scalar_one_or_none()
        if user is None:
            existing_email_user = db.execute(
                select(User).where(User.email == identity.email)
            ).scalar_one_or_none()
            if existing_email_user is not None:
                raise ConflictError(
                    "Account email is already bound to a different user identity.",
                    code="ACCOUNT_CONFLICT",
                )
            user = User(
                id=link_user_id,
                email=identity.email,
                display_name=identity.display_name,
                auth_provider="github",
                provider_subject=identity.subject,
                created_at=utc_now(),
                updated_at=utc_now(),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
    else:
        user = _upsert_oauth_user(
            db,
            provider="github",
            subject=identity.subject,
            email=identity.email,
            display_name=identity.display_name,
        )

    github_service.upsert_github_connection(
        db,
        user=user,
        github_user_id=identity.subject,
        github_login=identity.login,
        scopes=identity.scope,
        access_token=identity.access_token,
        token_type=identity.token_type,
        settings=settings,
    )
    return _issue_session_redirect(
        user=user,
        settings=settings,
        next_path="/repositories" if link_user_id is not None else "",
    )
