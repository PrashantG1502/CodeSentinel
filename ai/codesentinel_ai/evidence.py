"""Deterministic fact extraction and anti-fabrication grounding context."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from codesentinel_contracts import RunResultsResponse, TestOutcome
from codesentinel_contracts.validators import validate_relative_file_path

from codesentinel_ai.models import VerifiedFact

_PYTEST_FAIL_RE = re.compile(
    r"FAILED\s+((?:[a-zA-Z]:[\\/])?[a-zA-Z0-9_./\\-]+\.[a-zA-Z0-9]+)(?:::[^\s]+)?"
)
_PY_TRACEBACK_RE = re.compile(
    r'File\s+"([^"]+)"\s*,\s*line\s+(\d+)'
)
_COLON_LOC_RE = re.compile(
    r"(?<![a-zA-Z0-9:/\\])((?:[a-zA-Z]:[\\/])?[a-zA-Z0-9_./\\-]+\.[a-zA-Z0-9]+):(\d+)(?::(\d+))?"
)
_WORKSPACE_MARKER_RE = re.compile(r"^(?:[a-zA-Z]:)?/workspace/(.+)$", re.IGNORECASE)
_WINDOWS_DRIVE_PREFIX_RE = re.compile(r"^[a-zA-Z]:/")


def _try_normalize_repo_path(raw_path: str) -> str | None:
    cleaned = raw_path.strip().replace("\\", "/")
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]

    workspace_match = _WORKSPACE_MARKER_RE.match(cleaned)
    if workspace_match:
        cleaned = workspace_match.group(1)
    elif cleaned.startswith(("/usr/", "/tmp/", ".venv/", "venv/")) or "/.venv/" in cleaned or "/venv/" in cleaned or "/site-packages/" in cleaned:
        return None
    elif _WINDOWS_DRIVE_PREFIX_RE.match(cleaned):
        # Reject host-absolute Windows paths outside explicit /workspace/ prefix
        return None

    try:
        return validate_relative_file_path(cleaned)
    except ValueError:
        return None


@dataclass
class GroundedContext:
    """Verified facts, observed paths/lines, and per-file evidence from a run."""

    verified_facts: list[VerifiedFact] = field(default_factory=list)
    observed_paths: set[str] = field(default_factory=set)
    observed_lines_by_path: dict[str, set[int]] = field(default_factory=dict)
    file_evidence_by_path: dict[str, list[str]] = field(default_factory=dict)
    evidence_corpus: str = ""

    def record_location(self, raw_path: str, line: int | None = None) -> str | None:
        """Record an observed repository-relative path and optional line number."""
        normalized = _try_normalize_repo_path(raw_path)
        if normalized is None:
            return None
        self.observed_paths.add(normalized)
        if line is not None and line >= 1:
            self.observed_lines_by_path.setdefault(normalized, set()).add(line)
        return normalized

    def add_file_evidence(self, normalized_path: str, snippet: str) -> None:
        """Associate verbatim execution output with a normalized repository path."""
        cleaned = snippet.strip()
        if cleaned:
            self.file_evidence_by_path.setdefault(normalized_path, []).append(cleaned)


def _scan_text_block(
    ctx: GroundedContext,
    text: str,
    *,
    fact_source: Literal["check", "log"] = "log",
    emit_facts: bool = True,
) -> tuple[str | None, int | None]:
    """Extract observed paths, line numbers, file-scoped evidence, and verified facts."""
    first_path: str | None = None
    first_line: int | None = None
    active_tb_path: str | None = None

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            active_tb_path = None
            continue
        if stripped.startswith(("====", "----", "____")):
            active_tb_path = None
            continue

        line_paths: list[str] = []
        primary_path: str | None = None
        primary_line: int | None = None
        saw_system_traceback = False

        m_pytest = _PYTEST_FAIL_RE.search(stripped)
        if m_pytest:
            path = ctx.record_location(m_pytest.group(1))
            if path is not None:
                line_paths.append(path)
                primary_path = path

        m_tb = _PY_TRACEBACK_RE.search(stripped)
        if m_tb:
            line_num = int(m_tb.group(2))
            path = ctx.record_location(m_tb.group(1), line_num)
            if path is not None:
                if path not in line_paths:
                    line_paths.append(path)
                primary_path = path
                primary_line = line_num
            else:
                saw_system_traceback = True

        for m_colon in _COLON_LOC_RE.finditer(stripped):
            line_num = int(m_colon.group(2))
            path = ctx.record_location(m_colon.group(1), line_num)
            if path is not None:
                if path not in line_paths:
                    line_paths.append(path)
                if primary_path is None:
                    primary_path = path
                    primary_line = line_num

        if saw_system_traceback and not line_paths:
            active_tb_path = None
            continue

        if line_paths:
            for path in line_paths:
                ctx.add_file_evidence(path, stripped)
            active_tb_path = primary_path
            if first_path is None:
                first_path = primary_path
                first_line = primary_line
            if emit_facts and primary_path is not None:
                ctx.verified_facts.append(
                    VerifiedFact(
                        source=fact_source,
                        summary=f"Log reference in {primary_path}"
                        + (f":{primary_line}" if primary_line else ""),
                        evidence=stripped[:400],
                        file_path=primary_path,
                        line=primary_line,
                    )
                )
        elif active_tb_path is not None:
            # Associate indented traceback source lines and final exception line with the active frame
            ctx.add_file_evidence(active_tb_path, stripped)

    return first_path, first_line


def build_grounded_context(results: RunResultsResponse) -> GroundedContext:
    """Extract verified execution facts and observed source locations deterministically."""
    ctx = GroundedContext()
    corpus_parts: list[str] = []

    summary_path: str | None = None
    if results.summary:
        corpus_parts.append(results.summary)
        summary_path, _summary_line = _scan_text_block(
            ctx, results.summary, fact_source="log", emit_facts=True
        )

    for check in results.checks:
        check_path: str | None = None
        check_line: int | None = None
        if check.message:
            corpus_parts.append(f"{check.name}: {check.message}")
            check_path, check_line = _scan_text_block(
                ctx, check.message, fact_source="check", emit_facts=False
            )
        if check.outcome in {TestOutcome.FAILED, TestOutcome.ERROR}:
            evidence = check.message or f"Check '{check.name}' reported {check.outcome.value}"
            if check_path is not None:
                ctx.add_file_evidence(check_path, evidence)
            ctx.verified_facts.append(
                VerifiedFact(
                    source="check",
                    summary=f"Check '{check.name}' finished with outcome '{check.outcome.value}'.",
                    evidence=evidence,
                    file_path=check_path,
                    line=check_line,
                )
            )

    for finding in results.findings:
        normalized = ctx.record_location(finding.file_path, finding.line)
        evidence = finding.snippet or finding.message
        for part in (
            finding.rule_id,
            finding.title,
            finding.message,
            finding.file_path,
            finding.snippet,
        ):
            if part:
                corpus_parts.append(part)
                if normalized is not None:
                    ctx.add_file_evidence(normalized, part)
        ctx.verified_facts.append(
            VerifiedFact(
                source="finding",
                summary=f"[{finding.severity.value}] {finding.rule_id}: {finding.title}",
                evidence=evidence,
                file_path=normalized or finding.file_path,
                line=finding.line,
            )
        )

    if results.logs_excerpt:
        corpus_parts.append(results.logs_excerpt)
        _scan_text_block(ctx, results.logs_excerpt, fact_source="log", emit_facts=True)

    # Attach pathless summary text only when the entire run references a single repo file
    if results.summary and summary_path is None and len(ctx.observed_paths) == 1:
        only_path = next(iter(ctx.observed_paths))
        ctx.add_file_evidence(only_path, results.summary)

    ctx.evidence_corpus = "\n".join(corpus_parts)
    return ctx
