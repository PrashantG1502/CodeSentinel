"""Authenticated GitHub authorization, repository discovery, and source routes (/api/v1/github)."""

from __future__ import annotations

from typing import Annotated, Literal, Optional
from urllib.parse import urlencode

from codesentinel_contracts import RunCreateRequest, RunCreateResponse
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthenticatedPrincipal,
    enforce_rate_limit,
    get_app_settings,
    require_authenticated_principal,
)
from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.core.security import sign_oauth_state
from app.db.session import get_db
from app.schemas import (
    GitHubAuthorizeResponse,
    GitHubBranchListResponse,
    GitHubConnectionStatusResponse,
    GitHubRepositoryListResponse,
    GitHubRunCreateRequest,
    GitHubSourceRetrievalResponse,
)
from app.services import github_service, runs_service

router = APIRouter(
    prefix="/api/v1/github",
    tags=["github"],
    dependencies=[Depends(enforce_rate_limit)],
)


@router.get("/status", response_model=GitHubConnectionStatusResponse)
def github_status_endpoint(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> GitHubConnectionStatusResponse:
    """Return whether the current user has an active GitHub authorization."""
    return github_service.get_github_connection_status(
        db,
        user_id=principal.user_id,
        settings=settings,
    )


@router.post("/authorize", response_model=GitHubAuthorizeResponse)
def github_authorize_endpoint(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> GitHubAuthorizeResponse:
    """Generate a CSRF-signed GitHub OAuth URL linking GitHub access to the signed-in user."""
    client_id = settings.github_client_id.strip()
    client_secret = settings.github_client_secret.get_secret_value().strip()
    if not client_id or not client_secret:
        raise ServiceUnavailableError(
            "GitHub OAuth credentials are not configured. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET.",
            code="OAUTH_NOT_CONFIGURED",
        )
    secret = settings.get_signing_secret()
    if not secret or len(secret.strip()) < 16:
        raise ServiceUnavailableError(
            "Session signing secret is not configured cleanly.",
            code="AUTH_UNCONFIGURED",
        )
    callback_uri = f"{settings.oauth_redirect_base_url.rstrip('/')}/api/v1/auth/github/callback"
    authorize_base = f"{settings.github_oauth_base_url.rstrip('/')}/login/oauth/authorize"
    params = {
        "client_id": client_id,
        "redirect_uri": callback_uri,
        "scope": settings.github_oauth_scope.strip() or "read:user user:email repo",
        "state": sign_oauth_state(
            secret=secret,
            provider="github",
            link_user_id=principal.user_id,
        ),
    }
    return GitHubAuthorizeResponse(authorize_url=f"{authorize_base}?{urlencode(params)}")


@router.delete("/connection", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_github_endpoint(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Revoke/remove stored GitHub authorization from the current user session."""
    github_service.delete_github_connection(db, user_id=principal.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/repositories", response_model=GitHubRepositoryListResponse)
def list_github_repositories_endpoint(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    q: Optional[str] = Query(default=None, max_length=200),
    visibility: Literal["all", "public", "private"] = "all",
    page: Annotated[int, Query(ge=1, le=100)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 30,
) -> GitHubRepositoryListResponse:
    """List public and private GitHub repositories authorized for the current user."""
    return github_service.list_authorized_repositories(
        db,
        principal=principal,
        settings=settings,
        query=q,
        visibility=visibility,
        page=page,
        per_page=per_page,
    )


@router.get(
    "/repositories/{owner}/{repo}/branches",
    response_model=GitHubBranchListResponse,
)
def list_github_branches_endpoint(
    owner: str,
    repo: str,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    per_page: Annotated[int, Query(ge=1, le=100)] = 50,
) -> GitHubBranchListResponse:
    """List branches and head commit SHAs after verifying GitHub repo access."""
    return github_service.list_repository_branches(
        db,
        principal=principal,
        settings=settings,
        owner=owner,
        repo=repo,
        per_page=per_page,
    )


@router.get(
    "/repositories/{owner}/{repo}/source",
    response_model=GitHubSourceRetrievalResponse,
)
def retrieve_github_source_endpoint(
    owner: str,
    repo: str,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    ref: Optional[str] = Query(default=None, max_length=256),
    path: str = Query(default="", max_length=512),
) -> GitHubSourceRetrievalResponse:
    """Retrieve directory tree or source file contents from an authorized repository."""
    return github_service.retrieve_repository_source(
        db,
        principal=principal,
        settings=settings,
        owner=owner,
        repo=repo,
        ref=ref,
        path=path,
    )


@router.post(
    "/runs",
    response_model=RunCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_github_run_endpoint(
    payload: GitHubRunCreateRequest,
    response: Response,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_principal)
    ],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> RunCreateResponse:
    """Verify GitHub authorization on {owner}/{repo} and create a pinned verification run."""
    repo_summary, resolved_sha, effective_branch = github_service.resolve_commit_sha_for_repo(
        db,
        principal=principal,
        settings=settings,
        owner=payload.owner,
        repo=payload.repo,
        commit_sha=payload.commit_sha,
        branch=payload.branch,
    )
    run_payload = RunCreateRequest(
        repo_url=repo_summary.html_url,
        commit_sha=resolved_sha,
        branch=effective_branch,
        checks_requested=payload.checks_requested,
        timeout_seconds=payload.timeout_seconds,
        workspace_id=payload.workspace_id,
        idempotency_key=payload.idempotency_key,
    )
    created, replayed = runs_service.create_run(db, run_payload, owner=principal)
    if replayed:
        response.status_code = status.HTTP_200_OK
    return created
