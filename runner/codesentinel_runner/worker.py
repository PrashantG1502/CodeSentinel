"""Runner worker orchestration: claim, heartbeat, isolated execution, submit, cleanup."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from threading import Event, Thread
from typing import Optional
from uuid import UUID

from codesentinel_contracts import (
    ClaimedRunPayload,
    JobStatus,
    RunMetrics,
    RunnerResultSubmissionRequest,
    TestCheck,
    TestOutcome,
)
from codesentinel_contracts.limits import MAX_LOG_EXCERPT_LENGTH

from codesentinel_runner.api_client import (
    RunnerApiClient,
    RunnerApiError,
    RunnerAuthError,
    RunnerConflictError,
)
from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.detector import (
    SUPPORTED_CHECKS,
    UnsupportedCheckError,
    resolve_check_plan,
)
from codesentinel_runner.findings_parser import extract_findings_from_results
from codesentinel_runner.logging import sanitize_log_text
from codesentinel_runner.sandbox import (
    DockerSandboxExecutor,
    SandboxExecutionResult,
    SandboxUnavailableError,
)
from codesentinel_runner.workspace import GitWorkspaceManager, WorkspaceError

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class _HeartbeatManager:
    """Background heartbeat sender that detects server-side cancellation or lease loss."""

    def __init__(
        self,
        *,
        api_client: RunnerApiClient,
        run_id: UUID,
        interval_seconds: float,
        cancel_event: Event,
    ) -> None:
        self._api_client = api_client
        self._run_id = run_id
        self._interval_seconds = interval_seconds
        self._cancel_event = cancel_event
        self._stop_event = Event()
        self._thread: Optional[Thread] = None
        self.fatal_error: Optional[Exception] = None

    def send_once(self, progress_message: str) -> bool:
        """Send a synchronous heartbeat; return False if run was cancelled."""
        response = self._api_client.send_heartbeat(
            self._run_id,
            job_status=JobStatus.RUNNING,
            timestamp=_utc_now(),
            progress_message=progress_message,
        )
        if response.cancel_requested or response.job_status == JobStatus.CANCELLED:
            self._cancel_event.set()
            return False
        return True

    def start(self) -> None:
        """Start periodic background heartbeats."""
        self._thread = Thread(
            target=self._loop,
            name=f"heartbeat-{self._run_id.hex[:8]}",
            daemon=True,
        )
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop_event.wait(self._interval_seconds):
            try:
                active = self.send_once("Executing verification checks in sandbox")
                if not active:
                    return
            except (RunnerAuthError, RunnerConflictError) as exc:
                self.fatal_error = exc
                self._cancel_event.set()
                return
            except RunnerApiError as exc:
                logger.warning(
                    "Transient heartbeat failure for run %s: %s",
                    self._run_id,
                    exc,
                )

    def stop(self) -> None:
        """Stop the background heartbeat thread cleanly."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


def _combine_logs(
    results: list[SandboxExecutionResult], max_bytes: int
) -> tuple[Optional[str], bool]:
    if not results:
        return None, False
    sections = []
    any_truncated = False
    for res in results:
        any_truncated = any_truncated or res.logs_truncated
        header = f"=== {res.check_name} ==="
        body = res.logs_excerpt.strip()
        sections.append(f"{header}\n{body}" if body else header)
    combined = sanitize_log_text("\n\n".join(sections))
    encoded = combined.encode("utf-8", errors="replace")
    limit = min(max_bytes, MAX_LOG_EXCERPT_LENGTH)
    if len(encoded) <= limit:
        return combined, any_truncated
    truncated_text = encoded[:limit].decode("utf-8", errors="ignore")
    return truncated_text, True


class RunnerWorker:
    """Polls backend for queued runs and executes them inside isolated Docker containers."""

    def __init__(
        self,
        settings: RunnerSettings,
        *,
        api_client: Optional[RunnerApiClient] = None,
        workspace_manager: Optional[GitWorkspaceManager] = None,
        sandbox_executor: Optional[DockerSandboxExecutor] = None,
    ) -> None:
        self._settings = settings
        self._owns_client = api_client is None
        self._api_client = api_client or RunnerApiClient(settings)
        self._workspace = workspace_manager or GitWorkspaceManager(
            settings.workdir,
            clone_timeout_seconds=settings.clone_timeout_seconds,
        )
        self._sandbox = sandbox_executor or DockerSandboxExecutor(settings)

    def close(self) -> None:
        """Release owned resources."""
        if self._owns_client:
            self._api_client.close()

    def run_once(self) -> bool:
        """Poll once, execute any claimed run, and return True if a job was processed."""
        claim_response = self._api_client.claim_next_run(
            capabilities=sorted(SUPPORTED_CHECKS.keys())
        )
        if not claim_response.claimed or claim_response.run is None:
            return False

        self.execute_run(claim_response.run)
        return True

    def run_forever(self, *, stop_event: Optional[Event] = None) -> None:
        """Continuously poll for verification runs until stop_event is set."""
        stopper = stop_event or Event()
        while not stopper.is_set():
            try:
                processed = self.run_once()
                if not processed:
                    stopper.wait(self._settings.poll_interval_seconds)
            except RunnerAuthError as exc:
                logger.error("Runner authentication failed: %s", exc)
                raise
            except RunnerApiError as exc:
                logger.warning("Runner polling error: %s", exc)
                stopper.wait(self._settings.poll_interval_seconds)

    def execute_run(self, run: ClaimedRunPayload) -> None:
        """Execute a single claimed run end-to-end with guaranteed workspace cleanup."""
        started_at = _utc_now()
        run_root, repo_dir, empty_hooks_dir = self._workspace.prepare_run_workspace(
            run.run_id
        )
        cancel_event = Event()
        heartbeat = _HeartbeatManager(
            api_client=self._api_client,
            run_id=run.run_id,
            interval_seconds=self._settings.heartbeat_interval_seconds,
            cancel_event=cancel_event,
        )

        try:
            try:
                active = heartbeat.send_once("Starting isolated workspace setup")
            except (RunnerAuthError, RunnerConflictError) as exc:
                logger.warning(
                    "Initial heartbeat failed for run %s; aborting: %s",
                    run.run_id,
                    exc,
                )
                return

            if not active:
                logger.info("Run %s was cancelled before execution began.", run.run_id)
                return

            heartbeat.start()

            source_auth: Optional[tuple[str, str]] = None
            fetch_auth_fn = getattr(self._api_client, "fetch_source_auth", None)
            if callable(fetch_auth_fn):
                try:
                    source_auth = fetch_auth_fn(run.run_id)
                except RunnerApiError as exc:
                    self._submit_failure(
                        run=run,
                        started_at=started_at,
                        job_status=JobStatus.FAILED,
                        test_outcome=TestOutcome.ERROR,
                        error_code="SOURCE_AUTH_FAILED",
                        error_message=str(exc),
                    )
                    return

            try:
                if source_auth is not None:
                    self._workspace.clone_and_checkout(
                        repo_url=run.repo_url,
                        commit_sha=run.commit_sha,
                        repo_dir=repo_dir,
                        empty_hooks_dir=empty_hooks_dir,
                        git_auth=source_auth,
                    )
                else:
                    self._workspace.clone_and_checkout(
                        repo_url=run.repo_url,
                        commit_sha=run.commit_sha,
                        repo_dir=repo_dir,
                        empty_hooks_dir=empty_hooks_dir,
                    )
                if run.candidate_patch_diff:
                    self._workspace.apply_candidate_patch(
                        repo_dir=repo_dir,
                        empty_hooks_dir=empty_hooks_dir,
                        unified_diff=run.candidate_patch_diff,
                        patch_file_path=run_root / "candidate.patch",
                    )
            except WorkspaceError as exc:
                self._submit_failure(
                    run=run,
                    started_at=started_at,
                    job_status=JobStatus.FAILED,
                    test_outcome=TestOutcome.ERROR,
                    error_code=exc.error_code,
                    error_message=str(exc),
                )
                return

            if cancel_event.is_set():
                logger.info("Run %s cancelled during checkout; skipping execution.", run.run_id)
                return

            try:
                check_plan = resolve_check_plan(repo_dir, run.checks_requested)
            except UnsupportedCheckError as exc:
                self._submit_failure(
                    run=run,
                    started_at=started_at,
                    job_status=JobStatus.FAILED,
                    test_outcome=TestOutcome.ERROR,
                    error_code="UNSUPPORTED_CHECK",
                    error_message=str(exc),
                )
                return

            if not check_plan:
                completed_at = _utc_now()
                duration_ms = max(0, int((completed_at - started_at).total_seconds() * 1000))
                self._submit_payload(
                    run.run_id,
                    RunnerResultSubmissionRequest(
                        runner_id=self._settings.runner_id,
                        commit_sha=run.commit_sha,
                        job_status=JobStatus.COMPLETED,
                        test_outcome=TestOutcome.NOT_RUN,
                        summary="No supported checks detected for repository.",
                        checks=[],
                        findings=[],
                        metrics=RunMetrics(
                            duration_ms=duration_ms,
                            checks_total=0,
                            checks_passed=0,
                            checks_failed=0,
                            checks_error=0,
                            findings_count=0,
                        ),
                        started_at=started_at,
                        completed_at=completed_at,
                        idempotency_key=f"runner-{run.run_id}-final",
                    ),
                )
                return

            effective_timeout = min(run.timeout_seconds, self._settings.timeout_seconds)
            deadline = time.monotonic() + effective_timeout
            exec_results: list[SandboxExecutionResult] = []
            test_checks: list[TestCheck] = []

            for spec in check_plan:
                remaining = max(1, int(deadline - time.monotonic()))
                if time.monotonic() >= deadline:
                    exec_results.append(
                        SandboxExecutionResult(
                            check_name=spec.name,
                            exit_code=None,
                            duration_ms=0,
                            logs_excerpt="Execution deadline reached before check started.",
                            logs_truncated=False,
                            timed_out=True,
                        )
                    )
                    test_checks.append(
                        TestCheck(
                            name=spec.name,
                            outcome=TestOutcome.ERROR,
                            duration_ms=0,
                            message="Timed out before execution.",
                        )
                    )
                    break

                try:
                    res = self._sandbox.execute_check(
                        run_id=run.run_id,
                        repo_dir=repo_dir,
                        check=spec,
                        timeout_seconds=remaining,
                        cancel_event=cancel_event,
                    )
                except SandboxUnavailableError as exc:
                    self._submit_failure(
                        run=run,
                        started_at=started_at,
                        job_status=JobStatus.FAILED,
                        test_outcome=TestOutcome.UNVERIFIED,
                        error_code="SANDBOX_UNAVAILABLE",
                        error_message=str(exc),
                    )
                    return

                exec_results.append(res)
                if res.cancelled or cancel_event.is_set():
                    logger.info("Run %s cancelled during sandbox execution.", run.run_id)
                    return
                if res.timed_out:
                    test_checks.append(
                        TestCheck(
                            name=spec.name,
                            outcome=TestOutcome.ERROR,
                            duration_ms=res.duration_ms,
                            message=f"Check timed out after {effective_timeout}s.",
                        )
                    )
                    break

                outcome = (
                    TestOutcome.PASSED if res.exit_code == 0 else TestOutcome.FAILED
                )
                test_checks.append(
                    TestCheck(
                        name=spec.name,
                        outcome=outcome,
                        duration_ms=res.duration_ms,
                        message=(
                            "Passed"
                            if outcome == TestOutcome.PASSED
                            else f"Exited with code {res.exit_code}"
                        ),
                    )
                )

            if heartbeat.fatal_error is not None or cancel_event.is_set():
                logger.warning(
                    "Skipping result submission for run %s due to cancellation or heartbeat failure.",
                    run.run_id,
                )
                return

            completed_at = _utc_now()
            logs_excerpt, logs_truncated = _combine_logs(
                exec_results, self._settings.max_log_bytes
            )
            passed_count = sum(1 for c in test_checks if c.outcome == TestOutcome.PASSED)
            failed_count = sum(1 for c in test_checks if c.outcome == TestOutcome.FAILED)
            error_count = sum(1 for c in test_checks if c.outcome == TestOutcome.ERROR)
            total_duration = sum(r.duration_ms for r in exec_results)

            timed_out = any(r.timed_out for r in exec_results)
            if timed_out:
                job_status = JobStatus.TIMED_OUT
                test_outcome = TestOutcome.ERROR
                summary = f"Execution timed out after {effective_timeout}s."
                error_code = "EXECUTION_TIMEOUT"
                error_message = summary
            else:
                job_status = JobStatus.COMPLETED
                test_outcome = (
                    TestOutcome.FAILED if failed_count > 0 else TestOutcome.PASSED
                )
                summary = (
                    f"Executed {len(test_checks)} check(s): "
                    f"{passed_count} passed, {failed_count} failed."
                )
                error_code = None
                error_message = None

            extracted_findings = extract_findings_from_results(exec_results)

            self._submit_payload(
                run.run_id,
                RunnerResultSubmissionRequest(
                    runner_id=self._settings.runner_id,
                    commit_sha=run.commit_sha,
                    job_status=job_status,
                    test_outcome=test_outcome,
                    summary=summary,
                    checks=test_checks,
                    findings=extracted_findings,
                    logs_excerpt=logs_excerpt,
                    logs_truncated=logs_truncated,
                    metrics=RunMetrics(
                        duration_ms=total_duration,
                        checks_total=len(test_checks),
                        checks_passed=passed_count,
                        checks_failed=failed_count,
                        checks_error=error_count,
                        findings_count=len(extracted_findings),
                    ),
                    error_code=error_code,
                    error_message=error_message,
                    started_at=started_at,
                    completed_at=completed_at,
                    idempotency_key=f"runner-{run.run_id}-final",
                ),
            )
        finally:
            heartbeat.stop()
            self._workspace.cleanup_workspace(run_root)

    def _submit_failure(
        self,
        *,
        run: ClaimedRunPayload,
        started_at: datetime,
        job_status: JobStatus,
        test_outcome: TestOutcome,
        error_code: str,
        error_message: str,
    ) -> None:
        completed_at = _utc_now()
        safe_message = sanitize_log_text(error_message)[:1000]
        self._submit_payload(
            run.run_id,
            RunnerResultSubmissionRequest(
                runner_id=self._settings.runner_id,
                commit_sha=run.commit_sha,
                job_status=job_status,
                test_outcome=test_outcome,
                summary=safe_message,
                checks=[],
                findings=[],
                error_code=error_code,
                error_message=safe_message,
                started_at=started_at,
                completed_at=completed_at,
                idempotency_key=f"runner-{run.run_id}-final",
            ),
        )

    def _submit_payload(
        self, run_id: UUID, payload: RunnerResultSubmissionRequest
    ) -> None:
        try:
            self._api_client.submit_results(run_id, payload)
        except RunnerConflictError as exc:
            logger.warning(
                "Backend rejected result submission for run %s: %s", run_id, exc
            )
        except RunnerApiError as exc:
            logger.error(
                "Failed to submit results for run %s: %s", run_id, exc
            )
