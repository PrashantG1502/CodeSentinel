"""Service logic for persistent findings storage, AI analysis records, and triage."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from uuid import UUID, uuid4

from codesentinel_ai import AiAnalysisReport, VerifiedFact
from codesentinel_contracts import FindingSeverity
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal, enforce_run_ownership
from app.core.errors import NotFoundError
from app.db.models import FindingRecord, RunAiAnalysis, utc_now
from app.schemas import (
    FindingStatus,
    FindingUpdateRequest,
    PersistedFindingResponse,
    RunAiAnalysisResponse,
    RunFindingsListResponse,
)
from app.services.runs_service import ensure_user_for_principal, get_run_or_404


def _to_persisted_finding_response(record: FindingRecord) -> PersistedFindingResponse:
    return PersistedFindingResponse(
        id=record.id,
        finding_id=record.id,
        run_id=record.run_id,
        rule_id=record.rule_id,
        severity=FindingSeverity(record.severity),
        title=record.title,
        message=record.message,
        file_path=record.file_path,
        line=record.line,
        column=record.column,
        snippet=record.snippet,
        suggestion=record.suggestion,
        category=record.category,
        status=FindingStatus(record.status),
        source=record.source,
        is_ai_generated=record.is_ai_generated,
        verified_fact=record.verified_fact,
        resolution_note=record.resolution_note,
        resolved_by_user_id=record.resolved_by_user_id,
        resolved_at=record.resolved_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def persist_runner_findings(
    db: Session,
    *,
    run_id: UUID,
    findings: list[dict[str, Any]],
    now: Optional[datetime] = None,
) -> list[FindingRecord]:
    """Persist normalized runner-reported findings idempotently within the run transaction."""
    ts = now or utc_now()
    existing_ids = set(
        db.execute(
            select(FindingRecord.id).where(FindingRecord.run_id == run_id)
        ).scalars()
    )

    created_records: list[FindingRecord] = []
    for item in findings:
        raw_id = item.get("finding_id")
        finding_uuid = UUID(str(raw_id)) if raw_id else uuid4()
        if finding_uuid in existing_ids:
            continue
        existing_ids.add(finding_uuid)
        record = FindingRecord(
            id=finding_uuid,
            run_id=run_id,
            rule_id=str(item["rule_id"]),
            severity=str(item["severity"]),
            title=str(item["title"]),
            message=str(item["message"]),
            file_path=str(item["file_path"]),
            line=item.get("line"),
            column=item.get("column"),
            snippet=item.get("snippet"),
            suggestion=item.get("suggestion"),
            category=item.get("category"),
            status=FindingStatus.OPEN.value,
            source="runner",
            is_ai_generated=False,
            verified_fact=True,
            created_at=ts,
            updated_at=ts,
        )
        db.add(record)
        created_records.append(record)
    return created_records


def _build_run_ai_analysis(
    *,
    run_id: UUID,
    analysis_status: str,
    provider: str,
    model: Optional[str],
    summary: str,
    verified_facts: list[dict[str, Any]],
    rejected_ungrounded_count: int,
    diagnostic_note: Optional[str],
    ts: datetime,
) -> RunAiAnalysis:
    return RunAiAnalysis(
        run_id=run_id,
        analysis_status=analysis_status,
        provider=provider[:64],
        model=model[:128] if model is not None else None,
        summary=summary,
        verified_facts=verified_facts,
        rejected_ungrounded_count=rejected_ungrounded_count,
        diagnostic_note=diagnostic_note,
        created_at=ts,
        updated_at=ts,
    )


def _upsert_run_ai_analysis(
    db: Session,
    *,
    run_id: UUID,
    analysis_status: str,
    provider: str,
    model: Optional[str],
    summary: str,
    verified_facts: list[dict[str, Any]],
    rejected_ungrounded_count: int,
    diagnostic_note: Optional[str],
    ts: datetime,
) -> RunAiAnalysis:
    analysis = db.execute(
        select(RunAiAnalysis).where(RunAiAnalysis.run_id == run_id)
    ).scalar_one_or_none()

    if analysis is None:
        analysis = _build_run_ai_analysis(
            run_id=run_id,
            analysis_status=analysis_status,
            provider=provider,
            model=model,
            summary=summary,
            verified_facts=verified_facts,
            rejected_ungrounded_count=rejected_ungrounded_count,
            diagnostic_note=diagnostic_note,
            ts=ts,
        )
        db.add(analysis)
    else:
        analysis.analysis_status = analysis_status
        analysis.provider = provider[:64]
        analysis.model = model[:128] if model is not None else None
        analysis.summary = summary
        analysis.verified_facts = verified_facts
        analysis.rejected_ungrounded_count = rejected_ungrounded_count
        analysis.diagnostic_note = diagnostic_note
        analysis.updated_at = ts

    return analysis


def persist_ai_analysis(
    db: Session,
    *,
    run_id: UUID,
    report: AiAnalysisReport,
    now: Optional[datetime] = None,
) -> RunAiAnalysis:
    """Persist AI analysis metadata and grounded AI suggestions without altering run facts."""
    ts = now or utc_now()
    serialized_facts = [
        fact.model_dump(mode="json") for fact in report.verified_facts
    ]

    analysis = _upsert_run_ai_analysis(
        db,
        run_id=run_id,
        analysis_status=report.analysis_status,
        provider=report.provider,
        model=report.model,
        summary=report.summary,
        verified_facts=serialized_facts,
        rejected_ungrounded_count=report.rejected_ungrounded_count,
        diagnostic_note=report.diagnostic_note,
        ts=ts,
    )

    # Replace any prior AI-generated findings on re-analysis while preserving runner findings.
    prior_ai_findings = db.execute(
        select(FindingRecord).where(
            FindingRecord.run_id == run_id,
            FindingRecord.is_ai_generated.is_(True),
        )
    ).scalars().all()
    for stale in prior_ai_findings:
        db.delete(stale)

    for finding in report.findings:
        finding_uuid = (
            UUID(str(finding.finding_id)) if finding.finding_id else uuid4()
        )
        record = FindingRecord(
            id=finding_uuid,
            run_id=run_id,
            rule_id=finding.rule_id,
            severity=finding.severity.value,
            title=finding.title,
            message=finding.message,
            file_path=finding.file_path,
            line=finding.line,
            column=finding.column,
            snippet=finding.snippet,
            suggestion=finding.suggestion,
            category=finding.category,
            status=FindingStatus.OPEN.value,
            source="ai",
            is_ai_generated=True,
            verified_fact=False,
            created_at=ts,
            updated_at=ts,
        )
        db.add(record)

    db.commit()
    db.refresh(analysis)
    return analysis


def persist_ai_analysis_failure(
    db: Session,
    *,
    run_id: UUID,
    provider: str,
    model: Optional[str],
    diagnostic_note: str,
    verified_facts: Optional[list[VerifiedFact]] = None,
    now: Optional[datetime] = None,
) -> RunAiAnalysis:
    """Record a minimal failed AI analysis status only when no analysis record exists yet."""
    existing = db.execute(
        select(RunAiAnalysis).where(RunAiAnalysis.run_id == run_id)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    ts = now or utc_now()
    serialized_facts = [
        fact.model_dump(mode="json") for fact in (verified_facts or [])
    ]
    analysis = _build_run_ai_analysis(
        run_id=run_id,
        analysis_status="failed",
        provider=provider,
        model=model,
        summary="AI analysis persistence failed; verified test execution results remain intact.",
        verified_facts=serialized_facts,
        rejected_ungrounded_count=0,
        diagnostic_note=diagnostic_note,
        ts=ts,
    )
    db.add(analysis)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raced_existing = db.execute(
            select(RunAiAnalysis).where(RunAiAnalysis.run_id == run_id)
        ).scalar_one_or_none()
        if raced_existing is not None:
            return raced_existing
        raise
    db.refresh(analysis)
    return analysis


def list_findings_for_run(
    db: Session,
    *,
    run_id: UUID,
    status_filter: Optional[FindingStatus] = None,
    severity_filter: Optional[FindingSeverity] = None,
    include_ai: bool = True,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunFindingsListResponse:
    """List persisted findings for an authorized verification run."""
    run = get_run_or_404(db, run_id)
    enforce_run_ownership(run, principal, auth_required=auth_required)

    stmt = select(FindingRecord).where(FindingRecord.run_id == run.id)
    if status_filter is not None:
        stmt = stmt.where(FindingRecord.status == status_filter.value)
    if severity_filter is not None:
        stmt = stmt.where(FindingRecord.severity == severity_filter.value)
    if not include_ai:
        stmt = stmt.where(FindingRecord.is_ai_generated.is_(False))
    stmt = stmt.order_by(FindingRecord.created_at.asc(), FindingRecord.id.asc())

    records = db.execute(stmt).scalars().all()
    items = [_to_persisted_finding_response(record) for record in records]
    return RunFindingsListResponse(
        run_id=run.id,
        items=items,
        total=len(items),
    )


def update_finding_status(
    db: Session,
    *,
    finding_id: UUID,
    payload: FindingUpdateRequest,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> PersistedFindingResponse:
    """Update finding triage status after verifying ownership of the parent run."""
    record = db.execute(
        select(FindingRecord).where(FindingRecord.id == finding_id)
    ).scalar_one_or_none()
    if record is None:
        raise NotFoundError(f"Finding {finding_id} was not found.")

    run = get_run_or_404(db, record.run_id)
    enforce_run_ownership(run, principal, auth_required=auth_required)

    now = utc_now()
    record.status = payload.status.value
    if payload.resolution_note is not None:
        record.resolution_note = payload.resolution_note.strip() or None

    if payload.status == FindingStatus.OPEN:
        record.resolved_at = None
        record.resolved_by_user_id = None
    else:
        record.resolved_at = now
        record.resolved_by_user_id = (
            ensure_user_for_principal(db, principal).id
            if principal is not None
            else None
        )

    record.updated_at = now
    db.commit()
    db.refresh(record)
    return _to_persisted_finding_response(record)


def get_ai_analysis_for_run(
    db: Session,
    *,
    run_id: UUID,
    principal: Optional[AuthenticatedPrincipal] = None,
    auth_required: bool = False,
) -> RunAiAnalysisResponse:
    """Return persisted AI analysis and AI suggestions separately from runner facts."""
    run = get_run_or_404(db, run_id)
    enforce_run_ownership(run, principal, auth_required=auth_required)

    analysis = db.execute(
        select(RunAiAnalysis).where(RunAiAnalysis.run_id == run.id)
    ).scalar_one_or_none()
    if analysis is None:
        raise NotFoundError(
            f"AI analysis is not available yet for verification run {run_id}."
        )

    ai_findings = db.execute(
        select(FindingRecord)
        .where(
            FindingRecord.run_id == run.id,
            FindingRecord.is_ai_generated.is_(True),
        )
        .order_by(FindingRecord.created_at.asc(), FindingRecord.id.asc())
    ).scalars().all()

    return RunAiAnalysisResponse(
        run_id=run.id,
        analysis_status=analysis.analysis_status,
        provider=analysis.provider,
        model=analysis.model,
        summary=analysis.summary,
        verified_facts=[
            VerifiedFact.model_validate(item) for item in analysis.verified_facts
        ],
        ai_findings=[_to_persisted_finding_response(item) for item in ai_findings],
        rejected_ungrounded_count=analysis.rejected_ungrounded_count,
        diagnostic_note=analysis.diagnostic_note,
        created_at=analysis.created_at,
        updated_at=analysis.updated_at,
    )
