"""Grounded AI results analyzer with strict anti-fabrication and failure isolation."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from codesentinel_contracts import Finding, JobStatus, RunResultsResponse, TestOutcome
from codesentinel_contracts.limits import (
    MAX_CATEGORY_LENGTH,
    MAX_MESSAGE_LENGTH,
    MAX_RULE_ID_LENGTH,
    MAX_SNIPPET_LENGTH,
    MAX_SUGGESTION_LENGTH,
    MAX_SUMMARY_LENGTH,
    MAX_TITLE_LENGTH,
)
from codesentinel_contracts.validators import validate_relative_file_path, validate_rule_id
from pydantic import ValidationError

from codesentinel_ai.config import AiSettings
from codesentinel_ai.evidence import GroundedContext, build_grounded_context
from codesentinel_ai.logging import sanitize_ai_text
from codesentinel_ai.models import AiAnalysisReport, AiFindingDraft
from codesentinel_ai.providers import AiProvider, AiProviderError, build_provider

logger = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")
_MIN_EVIDENCE_LENGTH = 6
_MIN_ALNUM_ONLY_EVIDENCE_LENGTH = 16


def _normalize_ws(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip().lower()


def _strip_markdown_fences(raw_text: str) -> str:
    return _FENCE_RE.sub("", raw_text).strip()


def _safe_rule_id(raw_rule_id: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._:/-]+", "-", raw_rule_id.strip()).strip("-._:/")
    if not cleaned or cleaned in {"ai", "ai/"}:
        cleaned = "ai/triage"
    if not cleaned.startswith("ai/"):
        cleaned = f"ai/{cleaned}"
    return validate_rule_id(cleaned[:MAX_RULE_ID_LENGTH])


def _is_evidence_grounded(
    evidence: str,
    file_path: str,
    context: GroundedContext,
) -> bool:
    norm_evidence = _normalize_ws(evidence)
    if len(norm_evidence) < _MIN_EVIDENCE_LENGTH:
        return False
    if norm_evidence.isalnum() and len(norm_evidence) < _MIN_ALNUM_ONLY_EVIDENCE_LENGTH:
        return False

    file_parts = context.file_evidence_by_path.get(file_path)
    if not file_parts:
        return False
    norm_file_corpus = _normalize_ws("\n".join(file_parts))
    if norm_evidence not in norm_file_corpus:
        return False

    norm_corpus = _normalize_ws(context.evidence_corpus)
    return norm_evidence in norm_corpus


def _ground_drafts(
    raw_findings: list[Any],
    context: GroundedContext,
    max_findings: int,
    *,
    extra_secrets: tuple[str, ...] = (),
) -> tuple[list[Finding], int]:
    grounded: list[Finding] = []
    rejected = 0

    for raw_item in raw_findings:
        if len(grounded) >= max_findings:
            break
        try:
            draft = AiFindingDraft.model_validate(raw_item)
            normalized_path = validate_relative_file_path(draft.file_path)
        except (ValidationError, ValueError):
            rejected += 1
            continue

        # Anti-fabrication guard: path and quoted evidence must belong to observed file output
        if normalized_path not in context.observed_paths:
            rejected += 1
            continue
        if not _is_evidence_grounded(draft.evidence, normalized_path, context):
            rejected += 1
            continue

        observed_lines = context.observed_lines_by_path.get(normalized_path, set())
        verified_line = (
            draft.line
            if (draft.line is not None and draft.line in observed_lines)
            else None
        )

        safe_title = sanitize_ai_text(draft.title, extra_secrets=extra_secrets)
        safe_evidence_inline = sanitize_ai_text(
            draft.evidence, extra_secrets=extra_secrets
        )
        safe_snippet = sanitize_ai_text(
            draft.evidence, preserve_newlines=True, extra_secrets=extra_secrets
        )
        safe_desc = sanitize_ai_text(draft.description, extra_secrets=extra_secrets)
        safe_suggestion = sanitize_ai_text(
            draft.suggestion, extra_secrets=extra_secrets
        )
        safe_category = (
            sanitize_ai_text(
                draft.category or "ai-analysis", extra_secrets=extra_secrets
            )[:MAX_CATEGORY_LENGTH]
            or "ai-analysis"
        )

        message_text = f"Verified fact: {safe_evidence_inline} — {safe_desc}"
        suggestion_text = f"[AI Suggestion] {safe_suggestion}"

        try:
            finding = Finding(
                rule_id=_safe_rule_id(draft.rule_id),
                severity=draft.severity,
                title=safe_title[:MAX_TITLE_LENGTH],
                message=message_text[:MAX_MESSAGE_LENGTH],
                file_path=normalized_path,
                line=verified_line,
                column=draft.column if verified_line is not None else None,
                snippet=safe_snippet[:MAX_SNIPPET_LENGTH] or None,
                suggestion=suggestion_text[:MAX_SUGGESTION_LENGTH],
                category=safe_category,
            )
            grounded.append(finding)
        except ValidationError:
            rejected += 1

    return grounded, rejected


class ResultsAnalyzer:
    """Analyzes RunResultsResponse safely without fabricating findings or crashing."""

    def __init__(
        self,
        settings: Optional[AiSettings] = None,
        *,
        provider: Optional[AiProvider] = None,
    ) -> None:
        self._settings = settings or AiSettings()
        self._provider = provider

    @property
    def settings(self) -> AiSettings:
        """Expose analyzer settings for callers and fallback reporting."""
        return self._settings

    def _get_provider(self) -> tuple[AiProvider, bool]:
        if self._provider is not None:
            return self._provider, False
        return build_provider(self._settings), True

    def analyze(self, results: RunResultsResponse) -> AiAnalysisReport:
        """Analyze run results safely, isolating AI errors from execution status."""
        context = build_grounded_context(results)
        raw_key = self._settings.api_key.get_secret_value().strip()
        extra_secrets = (raw_key,) if raw_key else ()

        has_failures = any(
            c.outcome in {TestOutcome.FAILED, TestOutcome.ERROR} for c in results.checks
        )
        has_actionable_input = (
            has_failures
            or len(results.findings) > 0
            or results.test_outcome in {TestOutcome.FAILED, TestOutcome.ERROR}
            or results.job_status in {JobStatus.FAILED, JobStatus.TIMED_OUT}
        )

        if not has_actionable_input:
            return AiAnalysisReport(
                run_id=results.run_id,
                commit_sha=results.commit_sha,
                job_status=results.job_status,
                test_outcome=results.test_outcome,
                analysis_status="skipped",
                provider=self._settings.provider,
                model=self._settings.model,
                summary=(
                    "Verified: no failures, findings, or errors require AI triage."
                ),
                verified_facts=context.verified_facts,
                findings=[],
            )

        provider: Optional[AiProvider] = None
        owns_provider = False
        try:
            provider, owns_provider = self._get_provider()
            raw_json = provider.generate_findings_json(
                results=results,
                context=context,
                max_findings=self._settings.max_findings,
                max_log_chars=self._settings.max_log_chars_for_prompt,
            )
        except AiProviderError as exc:
            return AiAnalysisReport(
                run_id=results.run_id,
                commit_sha=results.commit_sha,
                job_status=results.job_status,
                test_outcome=results.test_outcome,
                analysis_status="degraded",
                provider=provider.provider_name if provider is not None else self._settings.provider,
                model=provider.model_name if provider is not None else self._settings.model,
                summary=(
                    f"Verified: {len(context.verified_facts)} fact(s) observed; "
                    "AI analysis unavailable (execution status unaffected)."
                ),
                verified_facts=context.verified_facts,
                findings=[],
                diagnostic_note=sanitize_ai_text(
                    str(exc), extra_secrets=extra_secrets
                )[:500],
            )
        except Exception as exc:
            logger.warning(
                "Unexpected AI provider failure (%s)",
                type(exc).__name__,
            )
            return AiAnalysisReport(
                run_id=results.run_id,
                commit_sha=results.commit_sha,
                job_status=results.job_status,
                test_outcome=results.test_outcome,
                analysis_status="degraded",
                provider=provider.provider_name if provider is not None else self._settings.provider,
                model=provider.model_name if provider is not None else self._settings.model,
                summary=(
                    f"Verified: {len(context.verified_facts)} fact(s) observed; "
                    "AI analysis unavailable (execution status unaffected)."
                ),
                verified_facts=context.verified_facts,
                findings=[],
                diagnostic_note=f"Unexpected AI provider error ({type(exc).__name__}).",
            )
        finally:
            if owns_provider and provider is not None:
                try:
                    provider.close()
                except Exception:
                    pass

        try:
            parsed = json.loads(_strip_markdown_fences(raw_json))
            if not isinstance(parsed, dict):
                raise ValueError("AI output JSON root must be an object.")
            raw_findings = parsed.get("findings", [])
            if not isinstance(raw_findings, list):
                raise ValueError("AI output 'findings' must be a list.")
            ai_summary = parsed.get("summary")
            if ai_summary is not None and not isinstance(ai_summary, str):
                raise ValueError("AI output 'summary' must be a string.")
        except (json.JSONDecodeError, ValueError) as exc:
            return AiAnalysisReport(
                run_id=results.run_id,
                commit_sha=results.commit_sha,
                job_status=results.job_status,
                test_outcome=results.test_outcome,
                analysis_status="degraded",
                provider=provider.provider_name,
                model=provider.model_name,
                summary=(
                    f"Verified: {len(context.verified_facts)} fact(s) observed; "
                    "AI response was malformed and discarded."
                ),
                verified_facts=context.verified_facts,
                findings=[],
                diagnostic_note=sanitize_ai_text(
                    f"Malformed AI response: {exc}",
                    extra_secrets=extra_secrets,
                )[:500],
            )

        findings, rejected = _ground_drafts(
            raw_findings,
            context,
            self._settings.max_findings,
            extra_secrets=extra_secrets,
        )
        clean_summary = (
            sanitize_ai_text(ai_summary, extra_secrets=extra_secrets)
            if ai_summary
            else ""
        )
        summary_body = (
            f"[AI Summary] {clean_summary}"
            if clean_summary
            else f"[AI Summary] Grounded {len(findings)} finding(s)."
        )
        summary_text = (
            f"Verified facts: {len(context.verified_facts)}. {summary_body}"
        )[:MAX_SUMMARY_LENGTH]

        return AiAnalysisReport(
            run_id=results.run_id,
            commit_sha=results.commit_sha,
            job_status=results.job_status,
            test_outcome=results.test_outcome,
            analysis_status="completed",
            provider=provider.provider_name,
            model=provider.model_name,
            summary=summary_text,
            verified_facts=context.verified_facts,
            findings=findings,
            rejected_ungrounded_count=rejected,
        )
