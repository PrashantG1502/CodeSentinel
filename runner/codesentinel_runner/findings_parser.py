"""Deterministic parser/adapter for extracting Finding records from check outputs."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

from codesentinel_contracts import Finding, FindingSeverity
from codesentinel_contracts.limits import MAX_FINDINGS_PER_RUN

from .sandbox import SandboxExecutionResult

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[mK]")
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[/\\]")

# ruff default/concise text format: path/to/file.py:12:5: F401 `os` imported but unused
_RUFF_TEXT_RE = re.compile(
    r"^(?P<path>[^:\r\n]+?):(?P<line>\d+):(?:(?P<col>\d+):)?\s*(?P<code>[A-Z]{1,6}\d+)\s+(?P<msg>.+)$"
)

# pytest short summary / failure lines:
# FAILED tests/test_app.py::test_fail - AssertionError: boom
_PYTEST_FAILED_RE = re.compile(
    r"^FAILED\s+(?P<nodeid>\S+?)(?:\s+-\s+(?P<msg>.+))?$"
)
# tests/test_app.py:12: AssertionError
_PYTEST_LOC_RE = re.compile(
    r"^(?P<path>[^:\r\n]+\.py):(?P<line>\d+):\s*(?P<msg>[A-Za-z_][A-Za-z0-9_]*(?:Error|Exception|Warning)?(?::\s*.*)?)$"
)

# tsc diagnostic: src/index.ts(10,5): error TS2322: Type 'string' is not assignable to type 'number'.
_TSC_DIAG_RE = re.compile(
    r"^(?P<path>[^(\r\n]+?)\((?P<line>\d+),(?P<col>\d+)\):\s*(?P<kind>error|warning)\s+(?P<code>TS\d+):\s*(?P<msg>.+)$"
)

# go test failure location:     foo_test.go:24: expected 1, got 2
_GO_TEST_LOC_RE = re.compile(
    r"^\s*(?P<path>[^:\r\n]+\.go):(?P<line>\d+):\s*(?P<msg>.+)$"
)


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _normalize_relative_path(raw_path: str) -> str | None:
    path = raw_path.strip().replace("\\", "/")
    if not path:
        return None
    if _WINDOWS_DRIVE_RE.match(path):
        return None
    for prefix in ("/workspace/", "./", "/"):
        if path.startswith(prefix):
            path = path[len(prefix) :]
    path = path.lstrip("/")
    if not path or path.startswith("..") or "/../" in path or "\x00" in path:
        return None
    return path[:500]


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 1:
        return value
    if isinstance(value, str) and value.isdigit():
        parsed = int(value)
        return parsed if parsed >= 1 else None
    return None


def _truncate(text: str, limit: int) -> str:
    cleaned = text.strip()
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 3)].rstrip() + "..."


def _ruff_severity(code: str) -> FindingSeverity:
    upper = code.upper()
    if upper.startswith(("S", "B", "F", "E9")):
        return FindingSeverity.HIGH if upper.startswith("S") else FindingSeverity.MEDIUM
    if upper.startswith(("E", "W", "I", "N", "UP")):
        return FindingSeverity.LOW
    return FindingSeverity.MEDIUM


def _make_finding(
    *,
    rule_id: str,
    severity: FindingSeverity,
    title: str,
    message: str,
    file_path: str,
    line: int | None = None,
    column: int | None = None,
    category: str | None = None,
) -> Finding | None:
    norm_path = _normalize_relative_path(file_path)
    if norm_path is None:
        return None
    clean_rule = _truncate(rule_id or "check-failure", 120)
    clean_title = _truncate(title or clean_rule, 200)
    clean_message = _truncate(message or clean_title, 2000)
    if not clean_rule or not clean_title or not clean_message:
        return None
    return Finding(
        rule_id=clean_rule,
        severity=severity,
        title=clean_title,
        message=clean_message,
        file_path=norm_path,
        line=line,
        column=column,
        category=category,
    )


def _parse_ruff(logs: str) -> list[Finding]:
    stripped = _strip_ansi(logs).strip()
    if not stripped:
        return []

    findings: list[Finding] = []
    # Try JSON array output first (e.g. `ruff check --output-format json`)
    if stripped.startswith("["):
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, list):
            for item in payload:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code") or "RUFF").strip()
                msg = str(item.get("message") or "").strip()
                filename = str(item.get("filename") or "")
                location = item.get("location") if isinstance(item.get("location"), dict) else {}
                line = _positive_int(location.get("row"))
                col = _positive_int(location.get("column"))
                finding = _make_finding(
                    rule_id=code,
                    severity=_ruff_severity(code),
                    title=f"Ruff {code}: {msg}" if msg else f"Ruff {code}",
                    message=msg or f"Ruff rule {code} violated.",
                    file_path=filename,
                    line=line,
                    column=col,
                    category="lint",
                )
                if finding is not None:
                    findings.append(finding)
            return findings

    for raw_line in stripped.splitlines():
        line_text = raw_line.strip()
        if not line_text:
            continue
        match = _RUFF_TEXT_RE.match(line_text)
        if not match:
            continue
        code = match.group("code")
        msg = match.group("msg").strip()
        finding = _make_finding(
            rule_id=code,
            severity=_ruff_severity(code),
            title=f"Ruff {code}: {msg}",
            message=msg,
            file_path=match.group("path"),
            line=_positive_int(match.group("line")),
            column=_positive_int(match.group("col")),
            category="lint",
        )
        if finding is not None:
            findings.append(finding)
    return findings


def _parse_pytest(logs: str) -> list[Finding]:
    stripped = _strip_ansi(logs)
    if not stripped.strip():
        return []

    findings: list[Finding] = []
    # Map file_path -> first observed line number from traceback lines
    file_lines: dict[str, int] = {}
    for raw_line in stripped.splitlines():
        loc_match = _PYTEST_LOC_RE.match(raw_line.strip())
        if loc_match:
            norm = _normalize_relative_path(loc_match.group("path"))
            line_no = _positive_int(loc_match.group("line"))
            if norm and line_no and norm not in file_lines:
                file_lines[norm] = line_no

    for raw_line in stripped.splitlines():
        line_text = raw_line.strip()
        if not line_text:
            continue
        match = _PYTEST_FAILED_RE.match(line_text)
        if not match:
            continue
        nodeid = match.group("nodeid")
        file_part, _, test_part = nodeid.partition("::")
        norm = _normalize_relative_path(file_part)
        if norm is None:
            continue
        detail = (match.group("msg") or "Test case failed").strip()
        test_name = test_part or norm
        finding = _make_finding(
            rule_id="pytest.test-failure",
            severity=FindingSeverity.HIGH,
            title=f"Test failed: {test_name}",
            message=detail,
            file_path=norm,
            line=file_lines.get(norm),
            category="test",
        )
        if finding is not None:
            findings.append(finding)
    return findings


def _parse_tsc(logs: str) -> list[Finding]:
    stripped = _strip_ansi(logs)
    if not stripped.strip():
        return []

    findings: list[Finding] = []
    for raw_line in stripped.splitlines():
        line_text = raw_line.strip()
        if not line_text:
            continue
        match = _TSC_DIAG_RE.match(line_text)
        if not match:
            continue
        code = match.group("code")
        kind = match.group("kind").lower()
        msg = match.group("msg").strip()
        severity = FindingSeverity.HIGH if kind == "error" else FindingSeverity.LOW
        finding = _make_finding(
            rule_id=code,
            severity=severity,
            title=f"TypeScript {code}: {msg}",
            message=msg,
            file_path=match.group("path"),
            line=_positive_int(match.group("line")),
            column=_positive_int(match.group("col")),
            category="typecheck",
        )
        if finding is not None:
            findings.append(finding)
    return findings


def _parse_go_test(logs: str) -> list[Finding]:
    stripped = _strip_ansi(logs)
    if not stripped.strip():
        return []

    findings: list[Finding] = []
    for raw_line in stripped.splitlines():
        match = _GO_TEST_LOC_RE.match(raw_line)
        if not match:
            continue
        msg = match.group("msg").strip()
        finding = _make_finding(
            rule_id="go_test.failure",
            severity=FindingSeverity.HIGH,
            title=f"Go test failure: {msg}",
            message=msg,
            file_path=match.group("path"),
            line=_positive_int(match.group("line")),
            category="test",
        )
        if finding is not None:
            findings.append(finding)
    return findings


_PARSERS = {
    "ruff": _parse_ruff,
    "pytest": _parse_pytest,
    "tsc": _parse_tsc,
    "go_test": _parse_go_test,
}


def extract_findings_from_results(
    exec_results: Sequence[SandboxExecutionResult],
    *,
    max_findings: int = MAX_FINDINGS_PER_RUN,
) -> list[Finding]:
    """Deterministically extract, deduplicate, and bound Finding items from check outputs."""
    deduped: list[Finding] = []
    seen: set[tuple[str, str, int | None, str]] = set()

    for res in exec_results:
        if res.timed_out or res.cancelled:
            continue
        if res.exit_code == 0:
            continue
        parser = _PARSERS.get(res.check_name)
        if parser is None:
            continue
        for finding in parser(res.logs_excerpt):
            key = (finding.rule_id, finding.file_path, finding.line, finding.message)
            if key in seen:
                continue
            seen.add(key)
            deduped.append(finding)
            if len(deduped) >= max_findings:
                return deduped

    return deduped
