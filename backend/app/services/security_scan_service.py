"""Service logic for repository security scans, coverage reporting, and posture."""

from __future__ import annotations

from typing import Optional
from uuid import UUID

from codesentinel_contracts import (
    FindingSeverity,
    JobStatus,
    RunCreateRequest,
    RunCreateResponse,
    TestOutcome,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.db.models import FindingRecord, RunResult, VerificationRun
from app.schemas import (
    SecurityPostureSummary,
    SecurityScanCreateRequest,
    SecurityScanDetailResponse,
    SecurityScanListResponse,
    SecurityScannerStatus,
    SecurityScanSummary,
    SecuritySeverityCounts,
)
from app.services import findings_service, github_service, runs_service

SECURITY_CHECK_NAMES: tuple[str, ...] = (
    "ruff_security",
    "secret_scan",
    "npm_audit",
)
_SECURITY_CHECK_SET = frozenset(SECURITY_CHECK_NAMES)


def _compute_severity_counts(findings: list[FindingRecord]) -> SecuritySeverityCounts:
    active = [f for f in findings if f.status in ("open", "accepted")]
    counts = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    for item in active:
        if item.severity in counts:
            counts[item.severity] += 1
    return SecuritySeverityCounts(
        critical=counts["critical"],
        high=counts["high"],
        medium=counts["medium"],
        low=counts["low"],
        info=counts["info"],
        total_open=len(active),
    )


def create_security_scan(
    db: Session,
    payload: SecurityScanCreateRequest,
    *,
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
) -> tuple[RunCreateResponse, bool]:
    """Authorize GitHub repo access, pin commit SHA, and queue a security scan run."""
    if principal is None:
        raise UnauthorizedError(
            "Authentication is required to initiate a repository security scan."
        )

    token = github_service.get_decrypted_github_token(
        db,
        user_id=principal.user_id,
        settings=settings,
    )
    if not token:
        raise ForbiddenError(
            "Connect a GitHub account before launching a repository security scan.",
            code="GITHUB_NOT_CONNECTED",
        )

    repo_summary = github_service.verify_repository_access(
        owner=payload.owner,
        repo=payload.repo,
        token=token,
        settings=settings,
    )
    pinned_sha, resolved_branch = github_service.resolve_commit_sha_for_repo(
        owner=repo_summary.owner,
        repo=repo_summary.name,
        commit_sha=payload.commit_sha,
        branch=payload.branch or repo_summary.default_branch,
        token=token,
        settings=settings,
    )

    run_req = RunCreateRequest(
        repo_url=repo_summary.html_url,
        commit_sha=pinned_sha,
        branch=resolved_branch,
        checks_requested=list(payload.checks_requested),
        timeout_seconds=payload.timeout_seconds,
        idempotency_key=payload.idempotency_key,
    )
    return runs_service.create_run(
        db,
        run_req,
        owner=principal,
        settings=settings,
    )


def list_security_scans(
    db: Session,
    *,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
    limit: int = 20,
) -> SecurityScanListResponse:
    """List recent security scans visible to the caller."""
    stmt = select(VerificationRun).order_by(VerificationRun.created_at.desc())
    if auth_required:
        if principal is None:
            raise UnauthorizedError("Authentication is required to view security scans.")
        stmt = stmt.where(VerificationRun.owner_user_id == principal.user_id)
    elif principal is not None:
        stmt = stmt.where(VerificationRun.owner_user_id == principal.user_id)

    runs = db.execute(stmt.limit(100)).scalars().all()
    security_runs = [
        run
        for run in runs
        if any(chk in _SECURITY_CHECK_SET for chk in (run.checks_requested or []))
    ][:limit]

    if not security_runs:
        return SecurityScanListResponse(items=[], total=0)

    run_ids = [r.id for r in security_runs]
    finding_rows = (
        db.execute(
            select(FindingRecord).where(FindingRecord.run_id.in_(run_ids))
        )
        .scalars()
        .all()
    )
    findings_by_run: dict[UUID, list[FindingRecord]] = {}
    for f in finding_rows:
        findings_by_run.setdefault(f.run_id, []).append(f)

    items = [
        SecurityScanSummary(
            run_id=r.id,
            repo_url=r.repo_url,
            commit_sha=r.commit_sha,
            branch=r.branch,
            job_status=JobStatus(r.job_status),
            test_outcome=TestOutcome(r.test_outcome),
            checks_requested=list(r.checks_requested or []),
            severity_counts=_compute_severity_counts(findings_by_run.get(r.id, [])),
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in security_runs
    ]
    return SecurityScanListResponse(items=items, total=len(items))


def get_security_scan_detail(
    db: Session,
    *,
    run_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    auth_required: bool,
) -> SecurityScanDetailResponse:
    """Return scanner coverage, persisted findings, and honest posture for a scan."""
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(
        run,
        principal,
        auth_required=auth_required,
    )

    finding_rows = (
        db.execute(
            select(FindingRecord)
            .where(FindingRecord.run_id == run_id)
            .order_by(FindingRecord.created_at.asc())
        )
        .scalars()
        .all()
    )
    result_row = db.execute(
        select(RunResult).where(RunResult.run_id == run_id)
    ).scalar_one_or_none()
    checks_by_name = {
        str(c.get("name")): c
        for c in (list(result_row.checks or []) if result_row is not None else [])
        if isinstance(c, dict) and c.get("name")
    }

    requested = list(run.checks_requested or [])
    scanners: list[SecurityScannerStatus] = []
    executed_count = 0
    errored_scanners = 0
    limitations: list[str] = []

    for name in requested:
        raw_chk = checks_by_name.get(name)
        if raw_chk is not None:
            outcome = str(raw_chk.get("outcome") or "not_run")
            if outcome in ("passed", "failed"):
                executed_count += 1
            elif outcome == "error":
                errored_scanners += 1
            status_val = (
                outcome
                if outcome in ("passed", "failed", "error", "not_run", "unavailable")
                else "error"
            )
            scanners.append(
                SecurityScannerStatus(
                    name=name,
                    status=status_val,  # type: ignore[arg-type]
                    duration_ms=raw_chk.get("duration_ms"),
                    message=raw_chk.get("message"),
                )
            )
        elif run.error_code == "SANDBOX_UNAVAILABLE":
            scanners.append(
                SecurityScannerStatus(
                    name=name,
                    status="unavailable",
                    duration_ms=None,
                    message="Docker sandbox was unavailable; scanner did not execute.",
                )
            )
        else:
            scanners.append(
                SecurityScannerStatus(
                    name=name,
                    status="not_run",
                    duration_ms=None,
                    message="Scanner has not completed execution yet.",
                )
            )

    if run.error_code == "SANDBOX_UNAVAILABLE":
        limitations.append(
            "Isolated Docker sandbox was unavailable on the runner host; no untrusted code was executed."
        )
    if errored_scanners > 0:
        limitations.append(
            f"{errored_scanners} scanner(s) exited with an error (for example, npm_audit requires registry access while the sandbox runs with --network=none)."
        )
    limitations.append(
        "A clean scan covers only the executed rulesets and does not prove the repository is completely secure."
    )

    counts = _compute_severity_counts(list(finding_rows))
    if executed_count == 0:
        posture = SecurityPostureSummary(
            status="unverified",
            score=None,
            level=None,
            is_estimate=True,
            executed_scanners=0,
            requested_scanners=len(requested),
            explanation=(
                "No security scanner has executed for this run. "
                "An unverified scan does not imply the repository is secure."
            ),
            limitations=limitations,
        )
    else:
        penalty = (
            counts.critical * 25
            + counts.high * 15
            + counts.medium * 7
            + counts.low * 3
            + counts.info * 1
            + errored_scanners * 10
        )
        score = max(0, min(100, 100 - penalty))
        if counts.critical > 0 or score < 35:
            level: str = "critical"
        elif counts.high > 0 or score < 60:
            level = "high"
        elif counts.medium > 0 or score < 85:
            level = "medium"
        else:
            level = "low"

        posture = SecurityPostureSummary(
            status="scored",
            score=score,
            level=level,  # type: ignore[arg-type]
            is_estimate=True,
            executed_scanners=executed_count,
            requested_scanners=len(requested),
            explanation=(
                f"Posture score {score}/100 ({executed_count}/{len(requested)} scanners executed; "
                f"{counts.total_open} open/accepted finding(s))."
            ),
            limitations=limitations,
        )

    return SecurityScanDetailResponse(
        run_id=run.id,
        repo_url=run.repo_url,
        commit_sha=run.commit_sha,
        branch=run.branch,
        job_status=JobStatus(run.job_status),
        test_outcome=TestOutcome(run.test_outcome),
        error_code=run.error_code,
        error_message=run.error_message,
        scanners=scanners,
        findings=[
            findings_service._to_persisted_finding_response(item)
            for item in finding_rows
        ],
        posture=posture,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )
