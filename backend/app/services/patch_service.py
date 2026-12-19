"""Candidate patch lifecycle, human approval gate, and baseline-vs-candidate comparison."""

from __future__ import annotations

import hashlib
from typing import Optional
from uuid import UUID

from codesentinel_contracts import JobStatus, RunCreateRequest, TestOutcome
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.errors import ApiError, ConflictError, NotFoundError
from app.db.models import (
    CandidatePatch,
    FindingRecord,
    RunResult,
    VerificationRun,
    utc_now,
)
from app.schemas import (
    CandidatePatchCreateRequest,
    CandidatePatchDecisionRequest,
    CandidatePatchListResponse,
    CandidatePatchResponse,
    PatchCheckDelta,
    PatchComparisonResponse,
    PatchFindingDelta,
)
from app.services import runs_service


def compute_diff_digest(unified_diff: str) -> str:
    """Compute a stable SHA-256 hex digest for a unified diff."""
    normalized = unified_diff.replace("\r\n", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _unquote_diff_path(tok: str) -> str:
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        return tok[1:-1]
    return tok


def _validate_diff_safety(unified_diff: str) -> None:
    if "\x00" in unified_diff:
        raise ApiError(
            status_code=422,
            code="INVALID_PATCH_DIFF",
            message="Candidate patch diff cannot contain null bytes.",
        )
    has_header = False
    for raw_line in unified_diff.splitlines():
        if raw_line.startswith("GIT binary patch") or (
            "120000" in raw_line
            and raw_line.startswith(("new file mode ", "deleted file mode ", "old mode ", "new mode "))
        ):
            raise ApiError(
                status_code=422,
                code="INVALID_PATCH_DIFF",
                message="Binary patches and symlink mode changes are not permitted.",
            )
        if raw_line.startswith("diff --git "):
            parts = raw_line.split()
            if len(parts) >= 4:
                for tok in (parts[2], parts[3]):
                    unq = _unquote_diff_path(tok)
                    clean = unq[2:] if unq.startswith(("a/", "b/")) else unq
                    _check_safe_path(clean)
                has_header = True
        elif raw_line.startswith(("--- ", "+++ ")):
            raw_path = _unquote_diff_path(raw_line[4:].split("\t", 1)[0].strip())
            if raw_path != "/dev/null":
                candidate = raw_path[2:] if raw_path.startswith(("a/", "b/")) else raw_path
                _check_safe_path(candidate)
                has_header = True
        elif raw_line.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            raw_path = _unquote_diff_path(raw_line.split(" ", 2)[2].strip())
            clean = raw_path[2:] if raw_path.startswith(("a/", "b/")) else raw_path
            _check_safe_path(clean)
            has_header = True
    if not has_header:
        raise ApiError(
            status_code=422,
            code="INVALID_PATCH_DIFF",
            message="Candidate patch diff must contain valid unified diff file headers.",
        )


def _check_safe_path(raw_path: str) -> None:
    norm = _unquote_diff_path(raw_path).replace("\\", "/")
    if (
        not norm
        or norm.startswith("/")
        or (len(norm) >= 2 and norm[1] == ":")
        or norm.startswith("..")
        or "/../" in norm
        or norm == ".git"
        or norm.startswith(".git/")
        or "/.git/" in norm
    ):
        raise ApiError(
            status_code=422,
            code="UNSAFE_PATCH_PATH",
            message=f"Unsafe patch target path rejected: {raw_path}",
        )


def _to_patch_response(row: CandidatePatch) -> CandidatePatchResponse:
    return CandidatePatchResponse(
        patch_id=row.id,
        baseline_run_id=row.baseline_run_id,
        finding_id=row.finding_id,
        baseline_commit_sha=row.baseline_commit_sha,
        title=row.title,
        unified_diff=row.unified_diff,
        diff_digest=row.diff_digest,
        status=row.status,  # type: ignore[arg-type]
        decision_note=row.decision_note,
        decided_by_user_id=row.decided_by_user_id,
        decided_at=row.decided_at,
        candidate_run_id=row.candidate_run_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def get_patch_or_404(
    db: Session, patch_id: UUID, *, for_update: bool = False
) -> CandidatePatch:
    stmt = select(CandidatePatch).where(CandidatePatch.id == patch_id)
    if for_update:
        stmt = stmt.with_for_update()
    row = db.execute(stmt).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Candidate patch {patch_id} was not found.")
    return row


def list_patches_for_run(
    db: Session,
    *,
    run_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> CandidatePatchListResponse:
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(run, principal, auth_required=auth_required)
    rows = (
        db.execute(
            select(CandidatePatch)
            .where(CandidatePatch.baseline_run_id == run_id)
            .order_by(CandidatePatch.created_at.desc())
        )
        .scalars()
        .all()
    )
    items = [_to_patch_response(r) for r in rows]
    return CandidatePatchListResponse(run_id=run_id, items=items, total=len(items))


def create_candidate_patch(
    db: Session,
    *,
    run_id: UUID,
    payload: CandidatePatchCreateRequest,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> CandidatePatchResponse:
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(run, principal, auth_required=auth_required)
    _validate_diff_safety(payload.unified_diff)

    if payload.finding_id is not None:
        finding = db.execute(
            select(FindingRecord).where(
                FindingRecord.id == payload.finding_id,
                FindingRecord.run_id == run_id,
            )
        ).scalar_one_or_none()
        if finding is None:
            raise NotFoundError(
                f"Finding {payload.finding_id} was not found on baseline run {run_id}."
            )

    normalized_diff = payload.unified_diff.replace("\r\n", "\n")
    row = CandidatePatch(
        baseline_run_id=run.id,
        finding_id=payload.finding_id,
        owner_user_id=principal.user_id if principal is not None else run.owner_user_id,
        baseline_commit_sha=run.commit_sha,
        title=payload.title,
        unified_diff=normalized_diff,
        diff_digest=compute_diff_digest(normalized_diff),
        status="proposed",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_patch_response(row)


def decide_candidate_patch(
    db: Session,
    *,
    patch_id: UUID,
    payload: CandidatePatchDecisionRequest,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> CandidatePatchResponse:
    patch = get_patch_or_404(db, patch_id, for_update=True)
    baseline_run = runs_service.get_run_or_404(db, patch.baseline_run_id)
    runs_service.enforce_run_ownership(
        baseline_run, principal, auth_required=auth_required
    )

    if patch.status != "proposed":
        raise ConflictError(
            f"Cannot record decision when patch is in '{patch.status}' state.",
            code="PATCH_DECISION_STALE",
        )
    if payload.diff_digest != patch.diff_digest:
        raise ConflictError(
            "Submitted diff_digest does not match the stored candidate patch.",
            code="PATCH_DIGEST_MISMATCH",
        )

    patch.status = "approved" if payload.decision == "approve" else "rejected"
    patch.decision_note = (
        payload.decision_note.strip() if payload.decision_note else None
    )
    patch.decided_by_user_id = principal.user_id if principal is not None else None
    patch.decided_at = utc_now()
    patch.updated_at = utc_now()
    db.commit()
    db.refresh(patch)
    return _to_patch_response(patch)


def verify_candidate_patch(
    db: Session,
    *,
    patch_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
) -> CandidatePatchResponse:
    patch = get_patch_or_404(db, patch_id, for_update=True)
    baseline_run = runs_service.get_run_or_404(db, patch.baseline_run_id)
    runs_service.enforce_run_ownership(
        baseline_run, principal, auth_required=settings.effective_auth_required
    )

    if patch.status != "approved":
        raise ConflictError(
            f"Candidate patch must be 'approved' before verification (current status: '{patch.status}').",
            code="PATCH_NOT_APPROVED",
        )
    if patch.candidate_run_id is not None:
        raise ConflictError(
            "Candidate verification has already been queued for this patch.",
            code="PATCH_ALREADY_VERIFIED",
        )

    run_req = RunCreateRequest(
        repo_url=baseline_run.repo_url,
        commit_sha=baseline_run.commit_sha,
        branch=baseline_run.branch,
        checks_requested=list(baseline_run.checks_requested or []),
        timeout_seconds=baseline_run.timeout_seconds,
        workspace_id=baseline_run.workspace_id,
        idempotency_key=f"patch-verify-{patch.id}",
    )
    created, _replayed = runs_service.create_run(
        db,
        run_req,
        owner=principal,
        settings=settings,
    )

    patch.candidate_run_id = created.run_id
    patch.status = "verifying"
    patch.updated_at = utc_now()
    db.commit()
    db.refresh(patch)
    return _to_patch_response(patch)


def get_patch_comparison(
    db: Session,
    *,
    patch_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> PatchComparisonResponse:
    patch = get_patch_or_404(db, patch_id, for_update=True)
    baseline_run = runs_service.get_run_or_404(db, patch.baseline_run_id)
    runs_service.enforce_run_ownership(
        baseline_run, principal, auth_required=auth_required
    )

    baseline_result = db.execute(
        select(RunResult).where(RunResult.run_id == baseline_run.id)
    ).scalar_one_or_none()
    baseline_findings = (
        db.execute(
            select(FindingRecord).where(FindingRecord.run_id == baseline_run.id)
        )
        .scalars()
        .all()
    )

    baseline_checks = {
        str(c["name"]): str(c.get("outcome", "not_run"))
        for c in (list(baseline_result.checks or []) if baseline_result else [])
        if isinstance(c, dict) and c.get("name")
    }

    limitations: list[str] = []
    if patch.candidate_run_id is None:
        return PatchComparisonResponse(
            patch=_to_patch_response(patch),
            overall_verdict="unverified",
            baseline_job_status=JobStatus(baseline_run.job_status),
            baseline_test_outcome=TestOutcome(baseline_run.test_outcome),
            candidate_job_status=None,
            candidate_test_outcome=None,
            check_deltas=[
                PatchCheckDelta(
                    name=name,
                    baseline_outcome=outcome,
                    candidate_outcome=None,
                    delta="unverified",
                )
                for name, outcome in sorted(baseline_checks.items())
            ],
            finding_deltas=[
                PatchFindingDelta(
                    rule_id=f.rule_id,
                    file_path=f.file_path,
                    line=f.line,
                    severity=f.severity,
                    baseline_present=True,
                    candidate_present=None,
                    classification="unverified",
                )
                for f in baseline_findings
            ],
            summary="Candidate verification has not been queued yet.",
            limitations=["Approve and launch candidate verification to compare results."],
        )

    cand_run = runs_service.get_run_or_404(db, patch.candidate_run_id)
    cand_result = db.execute(
        select(RunResult).where(RunResult.run_id == cand_run.id)
    ).scalar_one_or_none()
    cand_findings = (
        db.execute(
            select(FindingRecord).where(FindingRecord.run_id == cand_run.id)
        )
        .scalars()
        .all()
    )
    cand_checks = {
        str(c["name"]): str(c.get("outcome", "not_run"))
        for c in (list(cand_result.checks or []) if cand_result else [])
        if isinstance(c, dict) and c.get("name")
    }

    cand_valid_terminal = (
        cand_run.job_status == JobStatus.COMPLETED.value
        and cand_run.test_outcome in (TestOutcome.PASSED.value, TestOutcome.FAILED.value)
    )

    if not cand_valid_terminal:
        if cand_run.error_code == "SANDBOX_UNAVAILABLE":
            patch.status = "blocked"
            limitations.append(
                "Candidate verification was blocked because Docker isolation was unavailable."
            )
        elif cand_run.job_status in (
            JobStatus.FAILED.value,
            JobStatus.CANCELLED.value,
            JobStatus.TIMED_OUT.value,
        ):
            patch.status = "verification_failed"
            limitations.append(
                f"Candidate run ended with job_status={cand_run.job_status} ({cand_run.error_code or 'execution incomplete'})."
            )
        else:
            limitations.append(
                f"Candidate verification is still in progress (job_status={cand_run.job_status})."
            )
        db.commit()
        db.refresh(patch)

        return PatchComparisonResponse(
            patch=_to_patch_response(patch),
            overall_verdict="unverified",
            baseline_job_status=JobStatus(baseline_run.job_status),
            baseline_test_outcome=TestOutcome(baseline_run.test_outcome),
            candidate_job_status=JobStatus(cand_run.job_status),
            candidate_test_outcome=TestOutcome(cand_run.test_outcome),
            check_deltas=[
                PatchCheckDelta(
                    name=name,
                    baseline_outcome=outcome,
                    candidate_outcome=cand_checks.get(name),
                    delta="unverified",
                )
                for name, outcome in sorted(baseline_checks.items())
            ],
            finding_deltas=[
                PatchFindingDelta(
                    rule_id=f.rule_id,
                    file_path=f.file_path,
                    line=f.line,
                    severity=f.severity,
                    baseline_present=True,
                    candidate_present=None,
                    classification="unverified",
                )
                for f in baseline_findings
            ],
            summary="Candidate verification did not complete validly; baseline findings remain unverified.",
            limitations=limitations,
        )

    # Valid terminal candidate run -> compute deterministic deltas
    all_check_names = sorted(set(baseline_checks.keys()) | set(cand_checks.keys()))
    check_deltas: list[PatchCheckDelta] = []
    any_check_fixed = False
    any_check_regressed = False
    any_check_incomplete = False
    for name in all_check_names:
        b_out = baseline_checks.get(name, "not_run")
        c_out = cand_checks.get(name, "not_run")
        if b_out in ("failed", "error") and c_out == "passed":
            delta = "fixed"
            any_check_fixed = True
        elif b_out == "passed" and c_out in ("failed", "error"):
            delta = "regressed"
            any_check_regressed = True
        elif c_out in ("not_run", "unverified", "error"):
            delta = "unverified"
            any_check_incomplete = True
        else:
            delta = "unchanged"
        check_deltas.append(
            PatchCheckDelta(
                name=name,
                baseline_outcome=b_out,
                candidate_outcome=c_out,
                delta=delta,  # type: ignore[arg-type]
            )
        )

    def _fkey(f: FindingRecord) -> tuple[str, str, Optional[int]]:
        return (f.rule_id, f.file_path, f.line)

    b_map = {_fkey(f): f for f in baseline_findings}
    c_map = {_fkey(f): f for f in cand_findings}
    finding_deltas: list[PatchFindingDelta] = []
    any_finding_fixed = False
    any_finding_regressed = False

    for k in sorted(set(b_map.keys()) | set(c_map.keys()), key=lambda x: (x[1], x[0], x[2] or 0)):
        bf = b_map.get(k)
        cf = c_map.get(k)
        if bf is not None and cf is None:
            if any_check_incomplete:
                cls = "unverified"
            else:
                cls = "fixed"
                any_finding_fixed = True
        elif bf is None and cf is not None:
            cls = "regressed"
            any_finding_regressed = True
        else:
            cls = "unchanged"
        ref = bf or cf
        assert ref is not None
        finding_deltas.append(
            PatchFindingDelta(
                rule_id=ref.rule_id,
                file_path=ref.file_path,
                line=ref.line,
                severity=ref.severity,
                baseline_present=bf is not None,
                candidate_present=cf is not None if not any_check_incomplete else None,
                classification=cls,  # type: ignore[arg-type]
            )
        )

    if any_check_regressed or any_finding_regressed:
        overall = "regressed"
        patch.status = "verification_failed"
    elif any_check_incomplete:
        overall = "unverified"
        patch.status = "verification_failed"
        limitations.append(
            "One or more expected checks did not complete in the candidate run; absent findings cannot be marked fixed."
        )
    elif (
        cand_run.test_outcome == TestOutcome.PASSED.value
        and baseline_run.test_outcome in (TestOutcome.FAILED.value, TestOutcome.ERROR.value)
    ) or (any_check_fixed or any_finding_fixed):
        overall = "fixed"
        patch.status = "verified"
    else:
        overall = "unchanged"
        patch.status = (
            "verified"
            if cand_run.test_outcome == TestOutcome.PASSED.value
            else "verification_failed"
        )

    db.commit()
    db.refresh(patch)

    return PatchComparisonResponse(
        patch=_to_patch_response(patch),
        overall_verdict=overall,  # type: ignore[arg-type]
        baseline_job_status=JobStatus(baseline_run.job_status),
        baseline_test_outcome=TestOutcome(baseline_run.test_outcome),
        candidate_job_status=JobStatus(cand_run.job_status),
        candidate_test_outcome=TestOutcome(cand_run.test_outcome),
        check_deltas=check_deltas,
        finding_deltas=finding_deltas,
        summary=(
            f"Candidate verification finished ({cand_run.test_outcome}): "
            f"verdict={overall} across {len(check_deltas)} check(s) and {len(finding_deltas)} finding(s)."
        ),
        limitations=limitations,
    )
