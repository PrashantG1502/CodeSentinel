"""Typed models separating verified execution facts from AI suggestions."""

from __future__ import annotations

from typing import Literal, Optional
from uuid import UUID

from codesentinel_contracts import Finding, FindingSeverity, JobStatus, TestOutcome
from codesentinel_contracts.limits import MAX_SUMMARY_LENGTH
from pydantic import BaseModel, ConfigDict, Field


class VerifiedFact(BaseModel):
    """Deterministic fact extracted directly from RunResultsResponse without AI."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["check", "finding", "log"]
    summary: str
    evidence: str
    file_path: Optional[str] = None
    line: Optional[int] = None


class AiFindingDraft(BaseModel):
    """Strict schema expected from an AI provider before grounding into Finding."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rule_id: str = Field(min_length=1, max_length=100)
    severity: FindingSeverity
    title: str = Field(min_length=1, max_length=256)
    description: str = Field(min_length=1, max_length=600)
    file_path: str = Field(min_length=1, max_length=512)
    line: Optional[int] = Field(default=None, ge=1, le=10_000_000)
    column: Optional[int] = Field(default=None, ge=1, le=100_000)
    evidence: str = Field(min_length=6, max_length=2000)
    suggestion: str = Field(min_length=1, max_length=1800)
    category: Optional[str] = Field(default="ai-analysis", max_length=64)


class AiAnalysisReport(BaseModel):
    """Complete AI triage output clearly separating verified facts and AI suggestions."""

    model_config = ConfigDict(extra="forbid")

    run_id: UUID
    commit_sha: str
    job_status: JobStatus
    test_outcome: TestOutcome
    analysis_status: Literal["completed", "skipped", "degraded"]
    provider: str
    model: str
    summary: str = Field(min_length=1, max_length=MAX_SUMMARY_LENGTH)
    verified_facts: list[VerifiedFact] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    rejected_ungrounded_count: int = Field(default=0, ge=0)
    diagnostic_note: Optional[str] = None
