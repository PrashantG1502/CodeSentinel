"""Services for grounded AI test generation and deterministic flaky test detection."""

from __future__ import annotations

import hashlib
from typing import Optional
from uuid import UUID

from codesentinel_ai import (
    AiProvider,
    AiProviderError,
    AiSettings,
    AiTestGenerationError,
    build_provider,
    generate_grounded_test_proposal,
)
from codesentinel_contracts import JobStatus, RunCreateRequest, TestOutcome
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.errors import ApiError, ConflictError, NotFoundError, ServiceUnavailableError, UnauthorizedError
from app.db.models import (
    FindingRecord,
    GeneratedTest,
    TestCaseObservation,
    VerificationRun,
    utc_now,
)
from app.schemas import (
    FlakyTestListResponse,
    FlakyTestSummary,
    GeneratedTestCreateRequest,
    GeneratedTestDecisionRequest,
    GeneratedTestListResponse,
    GeneratedTestResponse,
    TestObservationHistoryItem,
)
from app.services import impact_service, runs_service


def compute_content_digest(test_code: str) -> str:
    """Compute SHA-256 hex digest of normalized generated test code."""
    normalized = test_code.replace("\r\n", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def build_new_file_unified_diff(test_file_path: str, test_code: str) -> str:
    """Format a new-file unified diff for safe application inside disposable runner workspace."""
    lines = test_code.replace("\r\n", "\n").splitlines()
    body = "\n".join(f"+{line}" for line in lines)
    return (
        f"diff --git a/{test_file_path} b/{test_file_path}\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/{test_file_path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
        f"{body}\n"
    )


def _to_generated_test_response(row: GeneratedTest) -> GeneratedTestResponse:
    return GeneratedTestResponse(
        test_id=row.id,
        baseline_run_id=row.baseline_run_id,
        baseline_commit_sha=row.baseline_commit_sha,
        framework=row.framework,
        target_file_path=row.target_file_path,
        test_file_path=row.test_file_path,
        target_behavior=row.target_behavior,
        rationale=row.rationale,
        test_code=row.test_code,
        content_digest=row.content_digest,
        source_references=list(row.source_references or []),
        limitations=list(row.limitations or []),
        provider=row.provider,
        model=row.model,
        status=row.status,  # type: ignore[arg-type]
        decision_note=row.decision_note,
        decided_by_user_id=row.decided_by_user_id,
        decided_at=row.decided_at,
        candidate_run_id=row.candidate_run_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _sync_generated_test_status(db: Session, row: GeneratedTest) -> None:
    if row.candidate_run_id is None or row.status != "verifying":
        return
    cand_run = db.get(VerificationRun, row.candidate_run_id)
    if cand_run is None:
        return
    if cand_run.error_code == "SANDBOX_UNAVAILABLE":
        row.status = "blocked"
        db.commit()
        db.refresh(row)
    elif cand_run.job_status == JobStatus.COMPLETED.value:
        row.status = (
            "verified"
            if cand_run.test_outcome == TestOutcome.PASSED.value
            else "verification_failed"
        )
        db.commit()
        db.refresh(row)
    elif cand_run.job_status in (
        JobStatus.FAILED.value,
        JobStatus.CANCELLED.value,
        JobStatus.TIMED_OUT.value,
    ):
        row.status = "verification_failed"
        db.commit()
        db.refresh(row)


def list_generated_tests_for_run(
    db: Session,
    *,
    run_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> GeneratedTestListResponse:
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(run, principal, auth_required=auth_required)
    rows = (
        db.execute(
            select(GeneratedTest)
            .where(GeneratedTest.baseline_run_id == run_id)
            .order_by(GeneratedTest.created_at.desc())
        )
        .scalars()
        .all()
    )
    for row in rows:
        _sync_generated_test_status(db, row)
    items = [_to_generated_test_response(r) for r in rows]
    return GeneratedTestListResponse(run_id=run_id, items=items, total=len(items))


def generate_test_for_run(
    db: Session,
    *,
    run_id: UUID,
    payload: GeneratedTestCreateRequest,
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
    provider_override: Optional[AiProvider] = None,
) -> GeneratedTestResponse:
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(
        run, principal, auth_required=settings.effective_auth_required
    )

    findings = (
        db.execute(select(FindingRecord).where(FindingRecord.run_id == run_id))
        .scalars()
        .all()
    )
    affected_files = sorted(
        {f.file_path for f in findings if f.file_path}
        | ({payload.target_file_hint} if payload.target_file_hint else set())
    )
    try:
        source_files, repo_tree, _src_ok, _lims = impact_service._fetch_github_source_for_run(
            db,
            run=run,
            affected_files=affected_files,
            principal=principal,
            settings=settings,
        )
    except ApiError as exc:
        if exc.code == "GITHUB_NOT_CONNECTED":
            source_files, repo_tree = {}, []
        else:
            raise
    existing_tests = [p for p in repo_tree if impact_service.is_test_file_path(p)]
    findings_summary = [
        {
            "rule_id": f.rule_id,
            "severity": f.severity,
            "file_path": f.file_path,
            "line": f.line,
            "message": f.message,
        }
        for f in findings[:10]
    ]

    owns_provider = provider_override is None
    try:
        active_provider = provider_override or build_provider(AiSettings())
    except AiProviderError as exc:
        raise ServiceUnavailableError(str(exc), code="AI_PROVIDER_UNAVAILABLE") from exc

    try:
        proposal = generate_grounded_test_proposal(
            active_provider,
            repo_url=run.repo_url,
            commit_sha=run.commit_sha,
            source_files=source_files,
            existing_test_paths=existing_tests,
            findings_summary=findings_summary,
            target_file_hint=payload.target_file_hint,
        )
    except AiProviderError as exc:
        raise ServiceUnavailableError(str(exc), code="AI_PROVIDER_ERROR") from exc
    except AiTestGenerationError as exc:
        raise ApiError(
            status_code=422,
            code="INVALID_GENERATED_TEST",
            message=str(exc),
        ) from exc
    finally:
        if owns_provider:
            active_provider.close()

    normalized_code = proposal.test_code.replace("\r\n", "\n")
    row = GeneratedTest(
        baseline_run_id=run.id,
        owner_user_id=principal.user_id if principal is not None else run.owner_user_id,
        baseline_commit_sha=run.commit_sha,
        framework=proposal.framework,
        target_file_path=proposal.target_file_path,
        test_file_path=proposal.test_file_path,
        target_behavior=proposal.target_behavior,
        rationale=proposal.rationale,
        test_code=normalized_code,
        unified_diff=build_new_file_unified_diff(proposal.test_file_path, normalized_code),
        content_digest=compute_content_digest(normalized_code),
        source_references=list(proposal.source_references),
        limitations=list(proposal.limitations),
        provider=active_provider.provider_name,
        model=active_provider.model_name,
        status="proposed",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_generated_test_response(row)


def decide_generated_test(
    db: Session,
    *,
    test_id: UUID,
    payload: GeneratedTestDecisionRequest,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> GeneratedTestResponse:
    row = db.execute(
        select(GeneratedTest).where(GeneratedTest.id == test_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Generated test {test_id} was not found.")
    run = runs_service.get_run_or_404(db, row.baseline_run_id)
    runs_service.enforce_run_ownership(run, principal, auth_required=auth_required)

    if row.status != "proposed":
        raise ConflictError(
            f"Cannot decide generated test in '{row.status}' state.",
            code="GENERATED_TEST_DECISION_STALE",
        )
    if payload.content_digest != row.content_digest:
        raise ConflictError(
            "Submitted content_digest does not match the stored generated test.",
            code="GENERATED_TEST_DIGEST_MISMATCH",
        )

    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.decision_note = payload.decision_note.strip() if payload.decision_note else None
    row.decided_by_user_id = principal.user_id if principal is not None else None
    row.decided_at = utc_now()
    row.updated_at = utc_now()
    db.commit()
    db.refresh(row)
    return _to_generated_test_response(row)


def verify_generated_test(
    db: Session,
    *,
    test_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
) -> GeneratedTestResponse:
    row = db.execute(
        select(GeneratedTest).where(GeneratedTest.id == test_id).with_for_update()
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Generated test {test_id} was not found.")
    baseline_run = runs_service.get_run_or_404(db, row.baseline_run_id)
    runs_service.enforce_run_ownership(
        baseline_run, principal, auth_required=settings.effective_auth_required
    )

    if row.status != "approved":
        raise ConflictError(
            f"Generated test must be 'approved' before execution (current status: '{row.status}').",
            code="GENERATED_TEST_NOT_APPROVED",
        )
    if row.candidate_run_id is not None:
        raise ConflictError(
            "Verification has already been queued for this generated test.",
            code="GENERATED_TEST_ALREADY_VERIFIED",
        )

    checks = ["pytest"] if row.framework in ("pytest", "unittest") else ["npm_test"]
    run_req = RunCreateRequest(
        repo_url=baseline_run.repo_url,
        commit_sha=baseline_run.commit_sha,
        branch=baseline_run.branch,
        checks_requested=checks,
        timeout_seconds=baseline_run.timeout_seconds,
        workspace_id=baseline_run.workspace_id,
        idempotency_key=f"gentest-verify-{row.id}",
    )
    created, _ = runs_service.create_run(
        db, run_req, owner=principal, settings=settings
    )
    row.candidate_run_id = created.run_id
    row.status = "verifying"
    row.updated_at = utc_now()
    db.commit()
    db.refresh(row)
    return _to_generated_test_response(row)


def record_test_observations_for_run(
    db: Session,
    *,
    run: VerificationRun,
    checks: list[dict],
    findings: list[dict],
) -> None:
    """Persist comparable per-check / per-test observations, skipping infra-blocked runs."""
    if run.error_code == "SANDBOX_UNAVAILABLE" or run.job_status == JobStatus.CANCELLED.value:
        return
    env_key = ",".join(sorted(run.checks_requested or [])) or "auto"
    now = utc_now()

    for chk in checks:
        name = chk.get("name")
        outcome = chk.get("outcome")
        if name and outcome in ("passed", "failed", "error"):
            test_nodeid = f"check:{name}"
            try:
                db.add(
                    TestCaseObservation(
                        run_id=run.id,
                        owner_user_id=run.owner_user_id,
                        repo_url=run.repo_url,
                        commit_sha=run.commit_sha,
                        environment_key=env_key,
                        test_nodeid=test_nodeid,
                        outcome=outcome,
                        observed_at=now,
                    )
                )
            except IntegrityError:
                db.rollback()

    for finding in findings:
        if finding.get("category") == "test" and finding.get("title"):
            test_nodeid = str(finding["title"])[:500]
            try:
                db.add(
                    TestCaseObservation(
                        run_id=run.id,
                        owner_user_id=run.owner_user_id,
                        repo_url=run.repo_url,
                        commit_sha=run.commit_sha,
                        environment_key=env_key,
                        test_nodeid=test_nodeid,
                        outcome="failed",
                        observed_at=now,
                    )
                )
            except IntegrityError:
                db.rollback()


def detect_flaky_tests(
    db: Session,
    *,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
    repo_url: Optional[str] = None,
    commit_sha: Optional[str] = None,
) -> FlakyTestListResponse:
    """Deterministically classify test stability across comparable runs."""
    stmt = select(TestCaseObservation).order_by(TestCaseObservation.observed_at.desc())
    if auth_required:
        if principal is None:
            raise UnauthorizedError("Authentication is required to view flaky test history.")
        stmt = stmt.where(TestCaseObservation.owner_user_id == principal.user_id)
    elif principal is not None:
        stmt = stmt.where(TestCaseObservation.owner_user_id == principal.user_id)

    if repo_url:
        stmt = stmt.where(TestCaseObservation.repo_url == repo_url.strip())
    if commit_sha:
        stmt = stmt.where(TestCaseObservation.commit_sha == commit_sha.strip().lower())

    rows = db.execute(stmt.limit(500)).scalars().all()
    grouped: dict[tuple[str, str], list[TestCaseObservation]] = {}
    for row in rows:
        grouped.setdefault((row.repo_url, row.test_nodeid), []).append(row)

    items: list[FlakyTestSummary] = []
    for (r_url, nodeid), obs in sorted(grouped.items()):
        sample_size = len(obs)
        passed = sum(1 for o in obs if o.outcome == "passed")
        failed = sum(1 for o in obs if o.outcome == "failed")
        errors = sum(1 for o in obs if o.outcome == "error")
        envs = {o.environment_key for o in obs}
        commits = {o.commit_sha for o in obs}
        limitations: list[str] = []

        if len(envs) > 1:
            limitations.append(
                f"Observations span {len(envs)} different check environments; comparability is reduced."
            )
        if len(commits) > 1:
            limitations.append(
                f"Observations span {len(commits)} commits; outcome shifts may reflect code changes."
            )

        if sample_size < 2:
            classification = "insufficient_sample"
            limitations.append("At least 2 comparable runs are required to classify flakiness.")
        elif errors > 0 and passed == 0 and failed == 0:
            classification = "infrastructure_error"
            limitations.append("Failures reflect execution errors rather than intermittent test assertions.")
        elif passed > 0 and failed > 0:
            classification = "suspected_flaky"
        elif failed > 0 and passed == 0:
            classification = "consistently_failing"
        else:
            classification = "stable_passing"

        if sample_size >= 5 and len(envs) == 1 and len(commits) == 1:
            confidence = "high"
        elif sample_size >= 3 and len(envs) == 1:
            confidence = "medium"
        else:
            confidence = "low"

        items.append(
            FlakyTestSummary(
                repo_url=r_url,
                test_nodeid=nodeid,
                classification=classification,  # type: ignore[arg-type]
                sample_size=sample_size,
                passed_count=passed,
                failed_count=failed,
                error_count=errors,
                failure_rate=round(failed / sample_size, 3),
                confidence=confidence,  # type: ignore[arg-type]
                comparable_environments=len(envs),
                comparable_commits=len(commits),
                limitations=limitations,
                history=[
                    TestObservationHistoryItem(
                        run_id=o.run_id,
                        commit_sha=o.commit_sha,
                        environment_key=o.environment_key,
                        outcome=o.outcome,
                        observed_at=o.observed_at,
                    )
                    for o in obs[:10]
                ],
            )
        )

    return FlakyTestListResponse(items=items, total=len(items))
