"""Safe background AI analysis execution integrating codesentinel_ai."""

from __future__ import annotations

import logging
from typing import Any, Optional
from uuid import UUID

from codesentinel_ai import AiAnalysisReport, AiSettings, ResultsAnalyzer, VerifiedFact
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import sanitize_log_text
from app.db.models import RunResult
from app.services import findings_service, runs_service

logger = logging.getLogger(__name__)


def run_ai_analysis_on_session(
    db: Session,
    *,
    run_id: UUID,
    analyzer: Optional[ResultsAnalyzer] = None,
) -> Optional[AiAnalysisReport]:
    """Analyze persisted results for run_id without affecting run completion status."""
    result_row = db.execute(
        select(RunResult).where(RunResult.run_id == run_id)
    ).scalar_one_or_none()
    if result_row is None:
        return None

    run = runs_service.get_run_or_404(db, run_id)
    results_payload = runs_service.build_run_results_response(db, run)
    active_analyzer = analyzer or ResultsAnalyzer(settings=AiSettings())

    try:
        report = active_analyzer.analyze(results_payload)
    except Exception as exc:
        logger.warning(
            "AI analysis degraded cleanly for run %s (%s)",
            run_id,
            type(exc).__name__,
        )
        report = AiAnalysisReport(
            run_id=run_id,
            commit_sha=results_payload.commit_sha,
            job_status=results_payload.job_status,
            test_outcome=results_payload.test_outcome,
            analysis_status="degraded",
            provider=active_analyzer.settings.provider,
            model=active_analyzer.settings.model,
            summary="AI analysis failed cleanly; verified test execution results remain intact.",
            verified_facts=[
                VerifiedFact(
                    source="log",
                    summary=f"Run finished with job_status={results_payload.job_status.value}",
                    evidence=f"test_outcome={results_payload.test_outcome.value}",
                )
            ],
            findings=[],
            rejected_ungrounded_count=0,
            diagnostic_note=f"AI analyzer error ({type(exc).__name__}).",
        )

    try:
        findings_service.persist_ai_analysis(db, run_id=run_id, report=report)
        return report
    except Exception as exc:
        db.rollback()
        safe_detail = sanitize_log_text(str(exc))[:300]
        logger.warning(
            "AI analysis report persistence failed for run %s (%s): %s",
            run_id,
            type(exc).__name__,
            safe_detail,
        )
        try:
            findings_service.persist_ai_analysis_failure(
                db,
                run_id=run_id,
                provider=report.provider,
                model=report.model,
                verified_facts=report.verified_facts,
                diagnostic_note=f"AI analysis persistence failed ({type(exc).__name__}).",
            )
        except Exception as fallback_exc:
            db.rollback()
            logger.warning(
                "AI analysis failure marker could not be persisted for run %s (%s)",
                run_id,
                type(fallback_exc).__name__,
            )
        return None


def analyze_run_in_background(
    session_factory: sessionmaker[Session],
    run_id: UUID,
    analyzer: Any = None,
) -> None:
    """FastAPI background task wrapper opening an isolated database session."""
    if session_factory is None:
        return
    session = session_factory()
    try:
        run_ai_analysis_on_session(session, run_id=run_id, analyzer=analyzer)
    except Exception as exc:
        session.rollback()
        logger.warning(
            "Background AI analysis failed before persistence for run %s (%s): %s",
            run_id,
            type(exc).__name__,
            sanitize_log_text(str(exc))[:300],
        )
    finally:
        session.close()
