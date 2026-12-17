"""Authenticated HTTP client for CodeSentinel backend runner endpoints."""

from __future__ import annotations

import base64
import json
import logging
import time
from typing import Any, Optional
from uuid import UUID

import httpx
from codesentinel_contracts import (
    JobStatus,
    RunnerClaimRequest,
    RunnerClaimResponse,
    RunnerHeartbeatRequest,
    RunnerHeartbeatResponse,
    RunnerResultSubmissionRequest,
    RunnerResultSubmissionResponse,
)

from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.logging import register_redacted_secret, sanitize_log_text

logger = logging.getLogger(__name__)


class RunnerApiError(RuntimeError):
    """Base error raised when communicating with the CodeSentinel backend."""

    def __init__(self, message: str, *, status_code: Optional[int] = None) -> None:
        super().__init__(sanitize_log_text(message))
        self.status_code = status_code


class RunnerAuthError(RunnerApiError):
    """Raised when runner authentication fails (401/403)."""


class RunnerConflictError(RunnerApiError):
    """Raised when the backend rejects an operation due to state/lease conflict (409)."""


class RunnerApiClient:
    """Thin contract-validated client for /api/v1/runner endpoints."""

    def __init__(
        self,
        settings: RunnerSettings,
        *,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._settings = settings
        self._token = settings.require_auth_token()
        register_redacted_secret(self._token)
        self._client = httpx.Client(
            base_url=settings.api_base_url,
            timeout=settings.http_timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        """Close the underlying HTTPX client."""
        self._client.close()

    def __enter__(self) -> RunnerApiClient:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _auth_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _raise_for_status(self, response: httpx.Response, operation: str) -> None:
        if response.is_success:
            return
        code = response.status_code
        detail = self._extract_error_message(response)
        if code in (401, 403):
            raise RunnerAuthError(
                f"{operation} failed authentication ({code}): {detail}",
                status_code=code,
            )
        if code == 409:
            raise RunnerConflictError(
                f"{operation} conflict ({code}): {detail}",
                status_code=code,
            )
        raise RunnerApiError(
            f"{operation} failed ({code}): {detail}",
            status_code=code,
        )

    @staticmethod
    def _extract_error_message(response: httpx.Response) -> str:
        try:
            payload: dict[str, Any] = response.json()
            err = payload.get("error")
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                return sanitize_log_text(err["message"])
        except Exception:
            pass
        return sanitize_log_text(response.text[:300] or response.reason_phrase)

    def claim_next_run(self, capabilities: list[str]) -> RunnerClaimResponse:
        """Poll POST /api/v1/runner/claim for the next queued verification run."""
        req = RunnerClaimRequest(
            runner_id=self._settings.runner_id,
            capabilities=capabilities,
        )
        try:
            response = self._client.post(
                "/api/v1/runner/claim",
                content=req.model_dump_json(),
                headers=self._auth_headers(),
            )
        except httpx.HTTPError as exc:
            raise RunnerApiError(
                f"Failed to contact backend during claim: {type(exc).__name__}"
            ) from exc

        self._raise_for_status(response, "claim")
        return RunnerClaimResponse.model_validate(response.json())

    def fetch_source_auth(self, run_id: UUID) -> Optional[tuple[str, str]]:
        """Fetch ephemeral source clone credentials for an active run, if authorized."""
        body = json.dumps({"runner_id": self._settings.runner_id})
        try:
            response = self._client.post(
                f"/api/v1/runner/runs/{run_id}/source-auth",
                content=body,
                headers=self._auth_headers(),
            )
        except httpx.HTTPError as exc:
            raise RunnerApiError(
                f"Failed to fetch source auth for run {run_id}: {type(exc).__name__}"
            ) from exc

        if response.status_code == 404:
            return None

        self._raise_for_status(response, "source_auth")
        payload = response.json()
        if not isinstance(payload, dict) or not payload.get("authenticated"):
            return None

        username = str(payload.get("username") or "x-access-token").strip()
        token = str(payload.get("access_token") or "").strip()
        if not token:
            return None

        register_redacted_secret(token)
        encoded_basic = base64.b64encode(f"{username}:{token}".encode("utf-8")).decode("ascii")
        register_redacted_secret(encoded_basic)
        return username, token

    def send_heartbeat(
        self,
        run_id: UUID,
        *,
        job_status: JobStatus,
        timestamp: Any,
        progress_message: Optional[str] = None,
    ) -> RunnerHeartbeatResponse:
        """Send POST /api/v1/runner/runs/{run_id}/heartbeat."""
        req = RunnerHeartbeatRequest(
            runner_id=self._settings.runner_id,
            job_status=job_status,
            timestamp=timestamp,
            progress_message=progress_message,
        )
        try:
            response = self._client.post(
                f"/api/v1/runner/runs/{run_id}/heartbeat",
                content=req.model_dump_json(),
                headers=self._auth_headers(),
            )
        except httpx.HTTPError as exc:
            raise RunnerApiError(
                f"Failed to send heartbeat for run {run_id}: {type(exc).__name__}"
            ) from exc

        self._raise_for_status(response, "heartbeat")
        return RunnerHeartbeatResponse.model_validate(response.json())

    def submit_results(
        self,
        run_id: UUID,
        payload: RunnerResultSubmissionRequest,
        *,
        max_attempts: int = 3,
        retry_backoff_seconds: float = 0.5,
    ) -> RunnerResultSubmissionResponse:
        """Submit terminal results idempotently with bounded retry on transient 5xx/network errors."""
        last_error: Optional[Exception] = None
        for attempt in range(1, max_attempts + 1):
            try:
                response = self._client.post(
                    f"/api/v1/runner/runs/{run_id}/results",
                    content=payload.model_dump_json(),
                    headers=self._auth_headers(),
                )
            except httpx.HTTPError as exc:
                last_error = RunnerApiError(
                    f"Transport error submitting results for run {run_id}: {type(exc).__name__}"
                )
                if attempt < max_attempts:
                    time.sleep(retry_backoff_seconds * attempt)
                    continue
                raise last_error from exc

            if response.status_code >= 500 and attempt < max_attempts:
                logger.warning(
                    "Backend returned %s submitting results for run %s (attempt %s/%s); retrying",
                    response.status_code,
                    run_id,
                    attempt,
                    max_attempts,
                )
                time.sleep(retry_backoff_seconds * attempt)
                continue

            self._raise_for_status(response, "submit_results")
            return RunnerResultSubmissionResponse.model_validate(response.json())

        assert last_error is not None
        raise last_error
