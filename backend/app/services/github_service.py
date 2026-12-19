"""GitHub OAuth token custody, repository authorization, and source retrieval."""

from __future__ import annotations

import base64
import re
from datetime import datetime
from typing import Any, Literal, Optional
from urllib.parse import quote, urlsplit
from uuid import UUID

import httpx
from codesentinel_contracts.validators import (
    validate_commit_sha,
    validate_relative_file_path,
    validate_safe_ref_name,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.errors import (
    ApiError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
)
from app.core.security import (
    decrypt_provider_token,
    encrypt_provider_token,
    is_legacy_provider_token_blob,
)
from app.db.models import GitHubConnection, User, utc_now
from app.schemas import (
    GitHubBranchListResponse,
    GitHubBranchSummary,
    GitHubConnectionStatusResponse,
    GitHubRepoPermissions,
    GitHubRepositoryListResponse,
    GitHubRepositorySummary,
    GitHubSourceEntry,
    GitHubSourceRetrievalResponse,
)

_GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_MAX_SOURCE_PREVIEW_BYTES = 262_144


def validate_github_segment(value: str, label: str) -> str:
    """Validate a GitHub repository owner or repository name segment."""
    cleaned = value.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or ".." in cleaned
        or not _GITHUB_SEGMENT_RE.match(cleaned)
    ):
        raise ApiError(
            status_code=422,
            code="VALIDATION_ERROR",
            message=f"Invalid GitHub {label} identifier.",
        )
    return cleaned


def validate_github_source_path(path: str) -> str:
    """Validate an optional repository-relative path for GitHub contents retrieval."""
    cleaned = path.strip()
    if not cleaned:
        return ""
    try:
        return validate_relative_file_path(cleaned)
    except ValueError as exc:
        raise ApiError(
            status_code=422,
            code="VALIDATION_ERROR",
            message=str(exc),
        ) from exc


def parse_github_repo_full_name(
    repo_url: str,
    *,
    settings: Optional[Settings] = None,
) -> Optional[tuple[str, str]]:
    """Extract (owner, repo) from a GitHub HTTPS URL, or return None for non-GitHub URLs."""
    parsed = urlsplit(repo_url.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return None
    allowed_hosts = {"github.com"}
    if settings is not None:
        oauth_host = urlsplit(settings.github_oauth_base_url).hostname
        if oauth_host:
            allowed_hosts.add(oauth_host.lower())
    if parsed.hostname.lower() not in allowed_hosts:
        return None
    parts = [segment for segment in parsed.path.split("/") if segment]
    if len(parts) < 2:
        return None
    if len(parts) != 2 or parsed.query or parsed.fragment:
        raise ApiError(
            status_code=422,
            code="VALIDATION_ERROR",
            message="GitHub repository URL must reference exactly https://github.com/<owner>/<repo> without extra paths or parameters.",
        )
    owner_raw = parts[0]
    repo_raw = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    if not owner_raw or not repo_raw:
        return None
    return (
        validate_github_segment(owner_raw, "owner"),
        validate_github_segment(repo_raw, "repository"),
    )


def _parse_github_scopes(raw_scope: str) -> list[str]:
    return [part.strip() for part in raw_scope.replace(",", " ").split() if part.strip()]


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CodeSentinel-Verification-Platform",
    }


def _raise_for_github_response(
    response: httpx.Response,
    *,
    owner: Optional[str] = None,
    repo: Optional[str] = None,
) -> None:
    if response.is_success:
        return
    status_code = response.status_code
    if status_code == 401:
        raise ApiError(
            status_code=401,
            code="GITHUB_TOKEN_INVALID",
            message="GitHub authorization token is invalid, expired, or revoked. Please reconnect GitHub.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if status_code == 403:
        if response.headers.get("X-RateLimit-Remaining") == "0":
            raise RateLimitError(
                retry_after_seconds=60,
                message="GitHub API rate limit exceeded. Please retry later.",
            )
        target = f" '{owner}/{repo}'" if owner and repo else ""
        raise ForbiddenError(
            f"GitHub authorization does not grant access to repository{target}.",
            code="GITHUB_FORBIDDEN",
        )
    if status_code == 404:
        target = f" '{owner}/{repo}'" if owner and repo else ""
        raise NotFoundError(
            f"GitHub resource{target} was not found or is not accessible with your authorization."
        )
    if status_code == 422:
        raise ApiError(
            status_code=422,
            code="GITHUB_UNPROCESSABLE",
            message="GitHub rejected the repository reference or commit.",
        )
    if status_code == 429:
        raise RateLimitError(
            retry_after_seconds=60,
            message="GitHub API rate limit exceeded. Please retry later.",
        )
    raise ServiceUnavailableError(
        f"GitHub API request failed with upstream status {status_code}.",
        code="GITHUB_UNAVAILABLE",
    )


def _github_get_json(
    path: str,
    *,
    token: str,
    settings: Settings,
    params: Optional[dict[str, Any]] = None,
    owner: Optional[str] = None,
    repo: Optional[str] = None,
) -> Any:
    base_url = settings.github_api_base_url.rstrip("/")
    try:
        with httpx.Client(
            base_url=base_url,
            timeout=settings.github_api_timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = client.get(path, headers=_github_headers(token), params=params)
    except httpx.HTTPError as exc:
        raise ServiceUnavailableError(
            f"Unable to reach GitHub API ({type(exc).__name__}).",
            code="GITHUB_UNAVAILABLE",
        ) from exc

    _raise_for_github_response(response, owner=owner, repo=repo)
    try:
        return response.json()
    except ValueError as exc:
        raise ServiceUnavailableError(
            "GitHub API returned malformed JSON.",
            code="GITHUB_UNAVAILABLE",
        ) from exc


def upsert_github_connection(
    db: Session,
    *,
    user: User,
    github_user_id: str,
    github_login: str,
    scopes: str,
    access_token: str,
    token_type: str,
    settings: Settings,
) -> GitHubConnection:
    """Encrypt and store the user's GitHub OAuth connection."""
    encrypted = encrypt_provider_token(
        plaintext=access_token,
        secret=settings.get_github_token_encryption_secret(),
    )
    now = utc_now()
    existing = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user.id)
    ).scalar_one_or_none()
    if existing is None:
        conn = GitHubConnection(
            user_id=user.id,
            github_user_id=github_user_id,
            github_login=github_login,
            scopes=scopes,
            encrypted_access_token=encrypted,
            token_type=token_type or "bearer",
            created_at=now,
            updated_at=now,
        )
        db.add(conn)
    else:
        existing.github_user_id = github_user_id
        existing.github_login = github_login
        existing.scopes = scopes
        existing.encrypted_access_token = encrypted
        existing.token_type = token_type or "bearer"
        existing.updated_at = now
        conn = existing
    db.commit()
    db.refresh(conn)
    return conn


def get_github_connection_status(
    db: Session,
    *,
    user_id: UUID,
    settings: Settings,
) -> GitHubConnectionStatusResponse:
    """Return non-secret GitHub authorization metadata for the authenticated user."""
    oauth_configured = bool(
        settings.github_client_id.strip()
        and settings.github_client_secret.get_secret_value().strip()
    )
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        return GitHubConnectionStatusResponse(
            oauth_configured=oauth_configured,
            connected=False,
        )
    return GitHubConnectionStatusResponse(
        oauth_configured=oauth_configured,
        connected=True,
        github_login=conn.github_login,
        github_user_id=conn.github_user_id,
        scopes=_parse_github_scopes(conn.scopes),
        updated_at=conn.updated_at,
    )


def delete_github_connection(db: Session, *, user_id: UUID) -> None:
    """Remove any stored GitHub OAuth authorization for the authenticated user."""
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is not None:
        db.delete(conn)
        db.commit()


def get_decrypted_github_token(
    db: Session,
    *,
    user_id: UUID,
    settings: Settings,
) -> str:
    """Load and decrypt the authenticated user's GitHub OAuth access token."""
    conn = db.execute(
        select(GitHubConnection).where(GitHubConnection.user_id == user_id)
    ).scalar_one_or_none()
    if conn is None:
        raise ForbiddenError(
            "GitHub account is not authorized for this session. Connect GitHub first.",
            code="GITHUB_NOT_CONNECTED",
        )
    return decrypt_provider_token(
        token_blob=conn.encrypted_access_token,
        secret=settings.get_github_token_encryption_secret(),
    )


def migrate_legacy_github_tokens(
    db: Session,
    *,
    settings: Settings,
    legacy_secret: Optional[str] = None,
) -> dict[str, int]:
    """Explicitly re-encrypt any legacy v1 token blobs to v2 AES-256-GCM in place."""
    target_secret = settings.get_github_token_encryption_secret()
    read_secret = legacy_secret if legacy_secret is not None else target_secret
    connections = db.execute(select(GitHubConnection)).scalars().all()
    migrated = 0
    already_current = 0
    for conn in connections:
        if is_legacy_provider_token_blob(conn.encrypted_access_token):
            plaintext = decrypt_provider_token(
                token_blob=conn.encrypted_access_token,
                secret=read_secret,
            )
            conn.encrypted_access_token = encrypt_provider_token(
                plaintext=plaintext,
                secret=target_secret,
            )
            conn.updated_at = utc_now()
            migrated += 1
        else:
            already_current += 1
    if migrated > 0:
        db.commit()
    return {
        "scanned": len(connections),
        "migrated": migrated,
        "already_v2": already_current,
    }


def _to_repo_summary(raw: dict[str, Any]) -> GitHubRepositorySummary:
    owner_obj = raw.get("owner") if isinstance(raw.get("owner"), dict) else {}
    perms_obj = raw.get("permissions") if isinstance(raw.get("permissions"), dict) else {}
    full_name = str(raw.get("full_name") or "").strip()
    owner_login = str(owner_obj.get("login") or (full_name.split("/")[0] if "/" in full_name else ""))
    repo_name = str(raw.get("name") or (full_name.split("/")[1] if "/" in full_name else ""))
    updated_raw = raw.get("updated_at")
    updated_at: Optional[datetime] = None
    if isinstance(updated_raw, str) and updated_raw.strip():
        try:
            updated_at = datetime.fromisoformat(updated_raw.replace("Z", "+00:00"))
        except ValueError:
            updated_at = None

    return GitHubRepositorySummary(
        id=int(raw["id"]),
        owner=owner_login,
        name=repo_name,
        full_name=full_name or f"{owner_login}/{repo_name}",
        private=bool(raw.get("private", False)),
        default_branch=str(raw.get("default_branch") or "main"),
        html_url=str(raw.get("html_url") or f"https://github.com/{owner_login}/{repo_name}"),
        clone_url=str(
            raw.get("clone_url") or f"https://github.com/{owner_login}/{repo_name}.git"
        ),
        description=raw.get("description") if isinstance(raw.get("description"), str) else None,
        updated_at=updated_at,
        permissions=GitHubRepoPermissions(
            pull=bool(perms_obj.get("pull", not bool(raw.get("private", False)))),
            push=bool(perms_obj.get("push", False)),
            admin=bool(perms_obj.get("admin", False)),
            maintain=bool(perms_obj.get("maintain", False)),
            triage=bool(perms_obj.get("triage", False)),
        ),
    )


def verify_repository_access(
    *,
    token: str,
    owner: str,
    repo: str,
    settings: Settings,
) -> GitHubRepositorySummary:
    """Verify the authorized user holds read (pull) access on the target GitHub repo."""
    safe_owner = validate_github_segment(owner, "owner")
    safe_repo = validate_github_segment(repo, "repository")
    raw = _github_get_json(
        f"/repos/{quote(safe_owner, safe='')}/{quote(safe_repo, safe='')}",
        token=token,
        settings=settings,
        owner=safe_owner,
        repo=safe_repo,
    )
    if not isinstance(raw, dict) or "id" not in raw:
        raise ServiceUnavailableError(
            "GitHub repository response was invalid.",
            code="GITHUB_UNAVAILABLE",
        )
    summary = _to_repo_summary(raw)
    if not summary.permissions.pull:
        raise ForbiddenError(
            f"GitHub authorization lacks read (pull) access on '{summary.full_name}'.",
            code="GITHUB_FORBIDDEN",
        )
    return summary


def list_authorized_repositories(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    settings: Settings,
    query: Optional[str] = None,
    visibility: Literal["all", "public", "private"] = "all",
    page: int = 1,
    per_page: int = 30,
) -> GitHubRepositoryListResponse:
    """List GitHub repositories accessible with the user's OAuth authorization."""
    token = get_decrypted_github_token(db, user_id=principal.user_id, settings=settings)
    raw_items = _github_get_json(
        "/user/repos",
        token=token,
        settings=settings,
        params={
            "sort": "updated",
            "direction": "desc",
            "affiliation": "owner,collaborator,organization_member",
            "visibility": visibility,
            "page": page,
            "per_page": per_page,
        },
    )
    if not isinstance(raw_items, list):
        raise ServiceUnavailableError(
            "GitHub repository list response was invalid.",
            code="GITHUB_UNAVAILABLE",
        )

    needle = query.strip().lower() if query and query.strip() else ""
    items: list[GitHubRepositorySummary] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        summary = _to_repo_summary(raw)
        if not summary.permissions.pull:
            continue
        if needle and needle not in summary.full_name.lower():
            desc = (summary.description or "").lower()
            if needle not in desc:
                continue
        items.append(summary)

    return GitHubRepositoryListResponse(
        items=items,
        page=page,
        per_page=per_page,
        has_more=len(raw_items) >= per_page,
    )


def list_repository_branches(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    settings: Settings,
    owner: str,
    repo: str,
    per_page: int = 50,
) -> GitHubBranchListResponse:
    """Verify repository permission and list branches with head commit SHAs."""
    token = get_decrypted_github_token(db, user_id=principal.user_id, settings=settings)
    repo_summary = verify_repository_access(
        token=token, owner=owner, repo=repo, settings=settings
    )
    raw_branches = _github_get_json(
        f"/repos/{quote(repo_summary.owner, safe='')}/{quote(repo_summary.name, safe='')}/branches",
        token=token,
        settings=settings,
        params={"per_page": per_page},
        owner=repo_summary.owner,
        repo=repo_summary.name,
    )
    if not isinstance(raw_branches, list):
        raise ServiceUnavailableError(
            "GitHub branch list response was invalid.",
            code="GITHUB_UNAVAILABLE",
        )

    branches: list[GitHubBranchSummary] = []
    for entry in raw_branches:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        commit_obj = entry.get("commit") if isinstance(entry.get("commit"), dict) else {}
        sha_raw = str(commit_obj.get("sha") or "").strip()
        if not name or not sha_raw:
            continue
        try:
            sha = validate_commit_sha(sha_raw)
        except ValueError:
            continue
        branches.append(
            GitHubBranchSummary(
                name=name,
                commit_sha=sha,
                protected=bool(entry.get("protected", False)),
            )
        )

    return GitHubBranchListResponse(
        repository=repo_summary.full_name,
        default_branch=repo_summary.default_branch,
        items=branches,
    )


def resolve_commit_sha_for_repo(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    settings: Settings,
    owner: str,
    repo: str,
    commit_sha: Optional[str] = None,
    branch: Optional[str] = None,
) -> tuple[GitHubRepositorySummary, str, Optional[str]]:
    """Verify repo access and validate or resolve the pinned 40-char commit SHA."""
    token = get_decrypted_github_token(db, user_id=principal.user_id, settings=settings)
    repo_summary = verify_repository_access(
        token=token, owner=owner, repo=repo, settings=settings
    )
    effective_branch = branch or repo_summary.default_branch
    ref_to_query = commit_sha or effective_branch
    raw_commit = _github_get_json(
        f"/repos/{quote(repo_summary.owner, safe='')}/{quote(repo_summary.name, safe='')}/commits/{quote(ref_to_query, safe='')}",
        token=token,
        settings=settings,
        owner=repo_summary.owner,
        repo=repo_summary.name,
    )
    if not isinstance(raw_commit, dict) or not raw_commit.get("sha"):
        raise NotFoundError(
            f"Commit or ref '{ref_to_query}' was not found in '{repo_summary.full_name}'."
        )
    resolved_sha = validate_commit_sha(str(raw_commit["sha"]))
    return repo_summary, resolved_sha, effective_branch


def retrieve_repository_source(
    db: Session,
    *,
    principal: AuthenticatedPrincipal,
    settings: Settings,
    owner: str,
    repo: str,
    ref: Optional[str] = None,
    path: str = "",
) -> GitHubSourceRetrievalResponse:
    """Verify repo permission and retrieve directory tree or bounded source file content."""
    safe_owner = validate_github_segment(owner, "owner")
    safe_repo = validate_github_segment(repo, "repository")
    safe_path = validate_github_source_path(path)
    explicit_ref: Optional[str] = None
    if ref and ref.strip():
        try:
            explicit_ref = validate_safe_ref_name(ref)
        except ValueError as exc:
            raise ApiError(
                status_code=422,
                code="VALIDATION_ERROR",
                message=str(exc),
            ) from exc

    token = get_decrypted_github_token(db, user_id=principal.user_id, settings=settings)
    repo_summary = verify_repository_access(
        token=token, owner=safe_owner, repo=safe_repo, settings=settings
    )

    resolved_ref = explicit_ref or repo_summary.default_branch
    encoded_path = "/".join(quote(part, safe="") for part in safe_path.split("/")) if safe_path else ""
    api_path = f"/repos/{quote(repo_summary.owner, safe='')}/{quote(repo_summary.name, safe='')}/contents"
    if encoded_path:
        api_path = f"{api_path}/{encoded_path}"

    raw = _github_get_json(
        api_path,
        token=token,
        settings=settings,
        params={"ref": resolved_ref},
        owner=repo_summary.owner,
        repo=repo_summary.name,
    )

    if isinstance(raw, list):
        entries: list[GitHubSourceEntry] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("type") or "file")
            if item_type not in {"file", "dir", "symlink", "submodule"}:
                item_type = "file"
            entries.append(
                GitHubSourceEntry(
                    name=str(item.get("name") or ""),
                    path=str(item.get("path") or ""),
                    type=item_type,  # type: ignore[arg-type]
                    size=max(0, int(item.get("size") or 0)),
                    sha=str(item.get("sha") or ""),
                )
            )
        entries.sort(key=lambda e: (0 if e.type == "dir" else 1, e.name.lower()))
        return GitHubSourceRetrievalResponse(
            repository=repo_summary.full_name,
            ref=resolved_ref,
            path=safe_path,
            kind="tree",
            entries=entries,
        )

    if isinstance(raw, dict):
        entry_type = str(raw.get("type") or "file")
        if entry_type in {"symlink", "submodule"}:
            return GitHubSourceRetrievalResponse(
                repository=repo_summary.full_name,
                ref=resolved_ref,
                path=str(raw.get("path") or safe_path),
                kind="file",
                sha=str(raw.get("sha") or ""),
                size=max(0, int(raw.get("size") or 0)),
                encoding=entry_type,
                content=f"[{entry_type} preview omitted for security]",
                truncated=False,
            )

        size = max(0, int(raw.get("size") or 0))
        encoding = str(raw.get("encoding") or "")
        raw_content = raw.get("content")
        decoded_text = ""
        truncated = size > _MAX_SOURCE_PREVIEW_BYTES
        if encoding == "base64" and isinstance(raw_content, str):
            raw_bytes = base64.b64decode(raw_content.encode("ascii"), validate=False)
            if len(raw_bytes) > _MAX_SOURCE_PREVIEW_BYTES:
                raw_bytes = raw_bytes[:_MAX_SOURCE_PREVIEW_BYTES]
                truncated = True
            decoded_text = raw_bytes.decode("utf-8", errors="replace")
        elif isinstance(raw_content, str):
            raw_bytes = raw_content.encode("utf-8")
            if len(raw_bytes) > _MAX_SOURCE_PREVIEW_BYTES:
                raw_bytes = raw_bytes[:_MAX_SOURCE_PREVIEW_BYTES]
                truncated = True
            decoded_text = raw_bytes.decode("utf-8", errors="replace")

        return GitHubSourceRetrievalResponse(
            repository=repo_summary.full_name,
            ref=resolved_ref,
            path=str(raw.get("path") or safe_path),
            kind="file",
            sha=str(raw.get("sha") or ""),
            size=size,
            encoding="utf-8",
            content=decoded_text,
            truncated=truncated,
        )

    raise ServiceUnavailableError(
        "GitHub source contents response was invalid.",
        code="GITHUB_UNAVAILABLE",
    )
