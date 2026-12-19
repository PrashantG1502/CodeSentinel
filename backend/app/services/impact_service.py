"""Repository-derived file-level impact analysis and explainable risk scoring."""

from __future__ import annotations

import ast
import base64
import logging
import posixpath
import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional
from urllib.parse import quote
from uuid import UUID

from codesentinel_contracts import FindingSeverity, TestOutcome
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.errors import ApiError
from app.db.models import FindingRecord, RunResult, VerificationRun
from app.schemas import (
    ImpactDependencyEdge,
    RiskFactor,
    RunImpactResponse,
    RunRiskAssessment,
)
from app.services import github_service, runs_service

logger = logging.getLogger(__name__)

SUPPORTED_IMPACT_LANGUAGES = ("python", "typescript", "javascript")

_PYTHON_EXTS = (".py", ".pyi")
_TS_JS_EXTS = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
_MAX_SOURCE_FILES_TO_FETCH = 20
_MAX_SOURCE_BYTES = 100_000

_SECURITY_PATH_KEYWORDS = (
    "auth",
    "oauth",
    "security",
    "token",
    "secret",
    "webhook",
    "payment",
    "billing",
    "crypto",
    "permission",
    "session",
    "middleware",
    "sql",
    "db",
)

_TS_BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_TS_LINE_COMMENT_RE = re.compile(r"//[^\r\n]*")
_TS_IMPORT_FROM_RE = re.compile(
    r"""^\s*(?:import|export)\s+(?:type\s+)?(?:[\s\S]*?\s+from\s+)?['"]([^'"]+)['"]""",
    re.MULTILINE,
)
_TS_REQUIRE_RE = re.compile(
    r"""\b(?:require|import)\s*\(\s*['"]([^'"]+)['"]\s*\)"""
)


@dataclass(frozen=True)
class ParsedImport:
    """Single import specifier extracted from a source file."""

    target: str
    line: int
    raw_specifier: str
    is_internal: bool


def _normalize_repo_path(raw_path: str) -> str:
    cleaned = raw_path.strip().replace("\\", "/").lstrip("/")
    normalized = posixpath.normpath(cleaned)
    return "" if normalized == "." else normalized


def _file_extension(path: str) -> str:
    dot_idx = path.rfind(".")
    return path[dot_idx:].lower() if dot_idx != -1 else ""


def is_supported_source_file(path: str) -> bool:
    """Return True if path uses a supported Python/TypeScript/JavaScript extension."""
    ext = _file_extension(path)
    return ext in _PYTHON_EXTS or ext in _TS_JS_EXTS


def is_test_file_path(path: str) -> bool:
    """Return True when path matches standard Python/JS/TS test file conventions."""
    norm = _normalize_repo_path(path)
    if not norm:
        return False
    basename = posixpath.basename(norm)
    parts = set(norm.split("/"))
    if basename.startswith("test_") and basename.endswith(_PYTHON_EXTS):
        return True
    if basename.endswith(("_test.py", "_test.pyi")):
        return True
    for suffix in (".test.ts", ".test.tsx", ".test.js", ".test.jsx", ".spec.ts", ".spec.tsx", ".spec.js", ".spec.jsx"):
        if basename.endswith(suffix):
            return True
    return bool(parts & {"tests", "__tests__"}) and is_supported_source_file(norm)


def _strip_test_affixes(stem: str) -> str:
    for prefix in ("test_",):
        if stem.startswith(prefix):
            stem = stem[len(prefix) :]
    for suffix in ("_test", ".test", ".spec"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def _file_stem(path: str) -> str:
    basename = posixpath.basename(path)
    ext = _file_extension(basename)
    return basename[: -len(ext)] if ext else basename


def _resolve_python_module(
    current_file: str,
    module: Optional[str],
    level: int,
    repo_paths_set: set[str],
) -> Optional[str]:
    current_dir = posixpath.dirname(current_file)
    if level > 0:
        base_dir = current_dir
        for _ in range(level - 1):
            base_dir = posixpath.dirname(base_dir)
        rel_parts = module.split(".") if module else []
        candidate_base = _normalize_repo_path(posixpath.join(base_dir, *rel_parts))
    else:
        if not module:
            return None
        candidate_base = _normalize_repo_path(module.replace(".", "/"))

    if not candidate_base:
        return None

    candidates = [
        f"{candidate_base}.py",
        f"{candidate_base}.pyi",
        f"{candidate_base}/__init__.py",
    ]
    # Also try stripping a leading top-level package segment (e.g. backend/app/... vs app/...)
    for prefix in ("backend/", "src/", "app/"):
        candidates.extend(
            [
                f"{prefix}{candidate_base}.py",
                f"{prefix}{candidate_base}/__init__.py",
            ]
        )

    for candidate in candidates:
        if candidate in repo_paths_set:
            return candidate
    return None


def parse_python_imports(
    file_path: str,
    content: str,
    repo_paths: Iterable[str],
) -> tuple[list[ParsedImport], Optional[str]]:
    """Parse Python AST imports and resolve repository-internal targets."""
    repo_paths_set = {_normalize_repo_path(p) for p in repo_paths}
    try:
        tree = ast.parse(content, filename=file_path)
    except SyntaxError as exc:
        return [], f"Python syntax error in {file_path} at line {exc.lineno or 1}: {exc.msg}"

    parsed: list[ParsedImport] = []
    seen: set[tuple[str, int]] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolved = _resolve_python_module(file_path, alias.name, 0, repo_paths_set)
                if resolved and (resolved, node.lineno) not in seen:
                    seen.add((resolved, node.lineno))
                    parsed.append(
                        ParsedImport(
                            target=resolved,
                            line=node.lineno,
                            raw_specifier=alias.name,
                            is_internal=True,
                        )
                    )
        elif isinstance(node, ast.ImportFrom):
            dots = "." * node.level
            resolved_any = False
            for alias in node.names:
                if alias.name == "*":
                    continue
                sub_mod = f"{node.module}.{alias.name}" if node.module else alias.name
                resolved = _resolve_python_module(
                    file_path, sub_mod, node.level, repo_paths_set
                )
                if resolved:
                    resolved_any = True
                    if (resolved, node.lineno) not in seen:
                        seen.add((resolved, node.lineno))
                        parsed.append(
                            ParsedImport(
                                target=resolved,
                                line=node.lineno,
                                raw_specifier=f"{dots}{sub_mod}",
                                is_internal=True,
                            )
                        )
            if not resolved_any and node.module:
                resolved = _resolve_python_module(
                    file_path, node.module, node.level, repo_paths_set
                )
                if resolved and (resolved, node.lineno) not in seen:
                    seen.add((resolved, node.lineno))
                    parsed.append(
                        ParsedImport(
                            target=resolved,
                            line=node.lineno,
                            raw_specifier=f"{dots}{node.module}",
                            is_internal=True,
                        )
                    )
    return parsed, None


def _resolve_ts_js_specifier(
    current_file: str,
    specifier: str,
    repo_paths_set: set[str],
) -> Optional[str]:
    if not specifier.startswith("."):
        return None
    current_dir = posixpath.dirname(current_file)
    base = _normalize_repo_path(posixpath.join(current_dir, specifier))
    candidates = [base]
    # Handle ESM `.js` imports pointing to `.ts`/`.tsx` sources
    if base.endswith(".js"):
        stem = base[:-3]
        candidates.extend([f"{stem}.ts", f"{stem}.tsx", f"{stem}.jsx"])
    for ext in _TS_JS_EXTS:
        candidates.append(f"{base}{ext}")
    for ext in _TS_JS_EXTS:
        candidates.append(f"{base}/index{ext}")
    for candidate in candidates:
        if candidate in repo_paths_set:
            return candidate
    return None


def _blank_comments_preserving_lines(content: str) -> str:
    def _replace_block(match: re.Match[str]) -> str:
        return "\n" * match.group(0).count("\n")

    no_block = _TS_BLOCK_COMMENT_RE.sub(_replace_block, content)
    return _TS_LINE_COMMENT_RE.sub("", no_block)


def parse_ts_js_imports(
    file_path: str,
    content: str,
    repo_paths: Iterable[str],
) -> list[ParsedImport]:
    """Extract ES/CommonJS relative imports from TypeScript/JavaScript source."""
    repo_paths_set = {_normalize_repo_path(p) for p in repo_paths}
    cleaned = _blank_comments_preserving_lines(content)
    parsed: list[ParsedImport] = []
    seen: set[tuple[str, int]] = set()

    for pattern in (_TS_IMPORT_FROM_RE, _TS_REQUIRE_RE):
        for match in pattern.finditer(cleaned):
            specifier = match.group(1).strip()
            line = cleaned[: match.start()].count("\n") + 1
            resolved = _resolve_ts_js_specifier(file_path, specifier, repo_paths_set)
            if resolved and (resolved, line) not in seen:
                seen.add((resolved, line))
                parsed.append(
                    ParsedImport(
                        target=resolved,
                        line=line,
                        raw_specifier=specifier,
                        is_internal=True,
                    )
                )
    return parsed


def _is_security_sensitive_path(path: str) -> bool:
    lowered = path.lower()
    return any(keyword in lowered for keyword in _SECURITY_PATH_KEYWORDS)


def compute_deterministic_risk(
    *,
    affected_files: list[str],
    edges: list[ImpactDependencyEdge],
    findings: list[FindingRecord],
    checks: list[dict[str, Any]],
    test_outcome: str,
    source_access_available: bool,
    parsed_files: list[str],
    unsupported_files: list[str],
) -> RunRiskAssessment:
    """Compute an explainable, deterministic change-risk score with explicit uncertainty."""
    missing_evidence: list[str] = []

    # 1. Findings severity & volume (max 35)
    active_findings = [
        f for f in findings if f.status in ("open", "accepted")
    ]
    severity_weights = {
        FindingSeverity.CRITICAL.value: 15,
        FindingSeverity.HIGH.value: 10,
        FindingSeverity.MEDIUM.value: 5,
        FindingSeverity.LOW.value: 2,
        FindingSeverity.INFO.value: 1,
    }
    raw_finding_pts = sum(severity_weights.get(f.severity, 2) for f in active_findings)
    finding_pts = min(35, raw_finding_pts)
    finding_factor = RiskFactor(
        key="findings",
        label="Open/accepted findings severity & volume",
        points=finding_pts,
        max_points=35,
        status="observed",
        evidence=(
            f"{len(active_findings)} active finding(s) across {len(findings)} total recorded."
            if findings
            else "0 findings recorded for this run."
        ),
    )

    # 2. Check execution failures (max 25)
    if checks:
        failed_checks = [c for c in checks if c.get("outcome") == TestOutcome.FAILED.value]
        error_checks = [c for c in checks if c.get("outcome") == TestOutcome.ERROR.value]
        raw_check_pts = len(failed_checks) * 10 + len(error_checks) * 12
        check_pts = min(25, raw_check_pts)
        check_status = "observed"
        check_evidence = (
            f"{len(failed_checks)} failed, {len(error_checks)} errored out of {len(checks)} check(s)."
        )
    elif test_outcome in (TestOutcome.FAILED.value, TestOutcome.ERROR.value):
        check_pts = 15
        check_status = "observed"
        check_evidence = f"Run test_outcome={test_outcome} (no per-check breakdown)."
    elif test_outcome in (TestOutcome.NOT_RUN.value, TestOutcome.UNVERIFIED.value):
        check_pts = 5
        check_status = "missing"
        check_evidence = f"Checks not verified (test_outcome={test_outcome})."
        missing_evidence.append(
            f"Execution verification incomplete (test_outcome={test_outcome})."
        )
    else:
        check_pts = 0
        check_status = "observed"
        check_evidence = f"Run test_outcome={test_outcome}."

    check_factor = RiskFactor(
        key="check_failures",
        label="Verification check failures",
        points=check_pts,
        max_points=25,
        status=check_status,
        evidence=check_evidence,
    )

    # 3. Change / dependency footprint (max 20)
    direct_edge_count = sum(
        1 for e in edges if e.relationship_type in ("direct_import", "direct_test_import")
    )
    if affected_files or direct_edge_count:
        footprint_pts = min(20, len(affected_files) * 4 + direct_edge_count * 2)
        footprint_status = "observed"
        footprint_evidence = (
            f"{len(affected_files)} affected file(s) and {direct_edge_count} direct import edge(s)."
        )
    else:
        footprint_pts = 0
        footprint_status = "missing"
        footprint_evidence = "No file-level findings or parsed dependency edges recorded."
        missing_evidence.append("No changed or affected file footprint available.")

    if not source_access_available:
        missing_evidence.append(
            "Repository source unavailable for static import graph; dependency footprint may be understated."
        )
    if unsupported_files:
        missing_evidence.append(
            f"{len(unsupported_files)} affected file(s) could not be import-parsed."
        )

    footprint_factor = RiskFactor(
        key="dependency_footprint",
        label="Affected file & dependency footprint",
        points=footprint_pts,
        max_points=20,
        status=footprint_status,
        evidence=footprint_evidence,
    )

    # 4. Security-sensitive paths (max 20)
    candidate_paths = sorted(
        set(affected_files)
        | {e.source for e in edges}
        | {e.target for e in edges}
    )
    sensitive_paths = [p for p in candidate_paths if _is_security_sensitive_path(p)]
    sec_pts = min(20, len(sensitive_paths) * 8)
    sec_factor = RiskFactor(
        key="security_sensitive_paths",
        label="Security-sensitive file paths",
        points=sec_pts,
        max_points=20,
        status="observed" if candidate_paths else "missing",
        evidence=(
            f"Matched sensitive path patterns in: {', '.join(sensitive_paths[:5])}."
            if sensitive_paths
            else "No security-sensitive path keywords matched in observed files."
        ),
    )

    total_score = max(0, min(100, finding_pts + check_pts + footprint_pts + sec_pts))
    if total_score >= 75:
        level: str = "critical"
    elif total_score >= 50:
        level = "high"
    elif total_score >= 25:
        level = "medium"
    else:
        level = "low"

    has_checks = bool(checks) or test_outcome in (
        TestOutcome.PASSED.value,
        TestOutcome.FAILED.value,
        TestOutcome.ERROR.value,
    )
    if has_checks and source_access_available and parsed_files and not unsupported_files:
        confidence: str = "high"
    elif has_checks or parsed_files:
        confidence = "medium"
    else:
        confidence = "low"

    explanation = (
        f"Heuristic change-risk estimate {total_score}/100 ({level}, {confidence} confidence) "
        f"from {len(active_findings)} active finding(s), {len(affected_files)} affected file(s), "
        f"and {direct_edge_count} direct dependency edge(s)."
    )

    return RunRiskAssessment(
        score=total_score,
        level=level,  # type: ignore[arg-type]
        confidence=confidence,  # type: ignore[arg-type]
        is_estimate=True,
        explanation=explanation,
        factors=[finding_factor, check_factor, footprint_factor, sec_factor],
        missing_evidence=missing_evidence,
    )


def analyze_impact_and_risk(
    *,
    run: VerificationRun,
    findings: list[FindingRecord],
    checks: list[dict[str, Any]],
    source_files: dict[str, str],
    repo_tree_paths: list[str],
    source_access_available: bool,
    extra_limitations: Optional[list[str]] = None,
) -> RunImpactResponse:
    """Build deterministic file-level import edges, test links, and risk score."""
    limitations: list[str] = list(extra_limitations or [])
    norm_tree = sorted({_normalize_repo_path(p) for p in repo_tree_paths if _normalize_repo_path(p)})
    affected_files = sorted(
        {_normalize_repo_path(f.file_path) for f in findings if _normalize_repo_path(f.file_path)}
    )
    affected_set = set(affected_files)

    parsed_files: list[str] = []
    unsupported_files: list[str] = []
    edges: list[ImpactDependencyEdge] = []
    seen_edges: set[tuple[str, str, str, Optional[int]]] = set()

    def _add_edge(edge: ImpactDependencyEdge) -> None:
        key = (edge.source, edge.target, edge.relationship_type, edge.line)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append(edge)

    # Parse available source files (affected files + candidate test files)
    for rel_path in sorted(source_files.keys()):
        norm_path = _normalize_repo_path(rel_path)
        content = source_files[rel_path]
        ext = _file_extension(norm_path)
        if ext in _PYTHON_EXTS:
            parsed_imports, syntax_err = parse_python_imports(norm_path, content, norm_tree)
            if syntax_err:
                unsupported_files.append(norm_path)
                limitations.append(syntax_err)
                continue
            parsed_files.append(norm_path)
        elif ext in _TS_JS_EXTS:
            parsed_imports = parse_ts_js_imports(norm_path, content, norm_tree)
            parsed_files.append(norm_path)
        else:
            unsupported_files.append(norm_path)
            limitations.append(
                f"Import parsing is unsupported for '{norm_path}' (supported: Python, TypeScript, JavaScript)."
            )
            continue

        file_is_test = is_test_file_path(norm_path)
        for imp in parsed_imports:
            if file_is_test and imp.target in affected_set:
                _add_edge(
                    ImpactDependencyEdge(
                        source=norm_path,
                        target=imp.target,
                        relationship_type="direct_test_import",
                        confidence="high",
                        evidence=f"Test file imports '{imp.raw_specifier}' at line {imp.line}.",
                        line=imp.line,
                    )
                )
            elif norm_path in affected_set:
                _add_edge(
                    ImpactDependencyEdge(
                        source=norm_path,
                        target=imp.target,
                        relationship_type="direct_import",
                        confidence="high",
                        evidence=f"Direct import '{imp.raw_specifier}' at line {imp.line}.",
                        line=imp.line,
                    )
                )
            elif imp.target in affected_set:
                _add_edge(
                    ImpactDependencyEdge(
                        source=norm_path,
                        target=imp.target,
                        relationship_type="direct_import",
                        confidence="high",
                        evidence=f"Dependent file imports '{imp.raw_specifier}' at line {imp.line}.",
                        line=imp.line,
                    )
                )

    # Identify affected files that had no source fetched (or unsupported extension when source unavailable)
    parsed_set = set(parsed_files)
    unsupported_set = set(unsupported_files)
    for af in affected_files:
        if af not in parsed_set and af not in unsupported_set:
            if not is_supported_source_file(af):
                unsupported_files.append(af)
                limitations.append(
                    f"Import parsing is unsupported for '{af}' (supported: Python, TypeScript, JavaScript)."
                )

    # Discover associated test files: direct_test_import already recorded; add inferred_test_naming if not direct
    direct_test_sources = {
        e.source for e in edges if e.relationship_type == "direct_test_import"
    }
    test_candidates = [p for p in norm_tree if is_test_file_path(p)]
    affected_stems = {
        _file_stem(af).lower(): af
        for af in affected_files
        if _file_stem(af).lower() not in {"__init__", "index", "main"}
    }
    for test_path in test_candidates:
        if test_path in direct_test_sources:
            continue
        test_stem = _strip_test_affixes(_file_stem(test_path).lower())
        matched_target = affected_stems.get(test_stem)
        if matched_target:
            _add_edge(
                ImpactDependencyEdge(
                    source=test_path,
                    target=matched_target,
                    relationship_type="inferred_test_naming",
                    confidence="medium",
                    evidence=(
                        f"Filename '{posixpath.basename(test_path)}' matches module stem '{test_stem}' "
                        "(naming heuristic, not a parsed import edge)."
                    ),
                    line=None,
                )
            )

    associated_tests = sorted(
        {
            e.source
            for e in edges
            if e.relationship_type in ("direct_test_import", "inferred_test_naming")
        }
    )

    if not limitations:
        limitations.append(
            "Analysis covers file-level static imports (Python, TypeScript, JavaScript) and test associations; dynamic imports and function-level call graphs are not included."
        )

    risk = compute_deterministic_risk(
        affected_files=affected_files,
        edges=edges,
        findings=findings,
        checks=checks,
        test_outcome=run.test_outcome,
        source_access_available=source_access_available,
        parsed_files=parsed_files,
        unsupported_files=sorted(set(unsupported_files)),
    )

    if not source_access_available:
        analysis_status: str = "metadata_only"
    elif unsupported_files or not affected_files:
        analysis_status = "partial"
    else:
        analysis_status = "complete"

    return RunImpactResponse(
        run_id=run.id,
        commit_sha=run.commit_sha,
        analysis_scope="file_imports_and_risk",
        analysis_status=analysis_status,  # type: ignore[arg-type]
        source_access_available=source_access_available,
        supported_languages=list(SUPPORTED_IMPACT_LANGUAGES),
        affected_files=affected_files,
        parsed_files=sorted(set(parsed_files)),
        unsupported_files=sorted(set(unsupported_files)),
        associated_tests=associated_tests,
        edges=edges,
        risk=risk,
        limitations=limitations,
    )


def _fetch_github_source_for_run(
    db: Session,
    *,
    run: VerificationRun,
    affected_files: list[str],
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
) -> tuple[dict[str, str], list[str], bool, list[str]]:
    """Best-effort bounded GitHub source fetch at run.commit_sha; never fabricates data."""
    limitations: list[str] = []
    if principal is None:
        return {}, [], False, [
            "GitHub repository source was not fetched because no authenticated user session was provided."
        ]

    parsed_repo = github_service.parse_github_repo_full_name(run.repo_url)
    if parsed_repo is None:
        return {}, [], False, [
            "Repository URL is not a recognized GitHub repository; static import parsing skipped."
        ]

    token = github_service.get_decrypted_github_token(
        db,
        user_id=principal.user_id,
        settings=settings,
    )
    if not token:
        return {}, [], False, [
            "No connected GitHub token available to retrieve source files for import parsing."
        ]

    owner, repo = parsed_repo
    try:
        tree_resp = github_service._github_get_json(
            f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/git/trees/{quote(run.commit_sha, safe='')}?recursive=1",
            token=token,
            settings=settings,
        )
    except ApiError as exc:
        logger.info("Impact tree fetch unavailable for run %s (%s)", run.id, exc.code)
        return {}, [], False, [
            f"GitHub tree retrieval failed ({exc.code}); returning run metadata and risk score without import edges."
        ]

    raw_tree = tree_resp.get("tree") if isinstance(tree_resp, dict) else None
    if not isinstance(raw_tree, list):
        return {}, [], False, ["GitHub tree response did not contain file entries."]

    repo_tree_paths = [
        _normalize_repo_path(item["path"])
        for item in raw_tree
        if isinstance(item, dict)
        and item.get("type") == "blob"
        and isinstance(item.get("path"), str)
    ]
    if tree_resp.get("truncated"):
        limitations.append("GitHub repository tree was truncated; test discovery may be incomplete.")

    # Prioritize affected supported files + candidate test files matching affected stems
    affected_stems = {
        _file_stem(af).lower()
        for af in affected_files
        if _file_stem(af).lower() not in {"__init__", "index", "main"}
    }
    candidate_tests = [
        p
        for p in repo_tree_paths
        if is_test_file_path(p)
        and (
            _strip_test_affixes(_file_stem(p).lower()) in affected_stems
            or not affected_stems
        )
    ]
    files_to_fetch: list[str] = []
    for p in [*affected_files, *candidate_tests]:
        if p and is_supported_source_file(p) and p not in files_to_fetch:
            files_to_fetch.append(p)
        if len(files_to_fetch) >= _MAX_SOURCE_FILES_TO_FETCH:
            break

    source_files: dict[str, str] = {}
    for rel_path in files_to_fetch:
        encoded_path = "/".join(quote(seg, safe="") for seg in rel_path.split("/"))
        try:
            file_resp = github_service._github_get_json(
                f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}/contents/{encoded_path}?ref={quote(run.commit_sha, safe='')}",
                token=token,
                settings=settings,
            )
        except ApiError:
            limitations.append(f"Could not retrieve '{rel_path}' at commit {run.commit_sha[:7]}.")
            continue

        if not isinstance(file_resp, dict) or file_resp.get("type") != "file":
            continue
        size = int(file_resp.get("size") or 0)
        if size > _MAX_SOURCE_BYTES:
            limitations.append(f"Skipped '{rel_path}' ({size} bytes exceeds {_MAX_SOURCE_BYTES}-byte limit).")
            continue
        raw_content = file_resp.get("content")
        encoding = file_resp.get("encoding")
        if isinstance(raw_content, str) and encoding == "base64":
            try:
                decoded = base64.b64decode(raw_content, validate=False).decode(
                    "utf-8", errors="replace"
                )
                source_files[rel_path] = decoded
            except ValueError:
                limitations.append(f"Could not decode base64 contents for '{rel_path}'.")

    return source_files, repo_tree_paths, True, limitations


def get_run_impact(
    db: Session,
    *,
    run_id: UUID,
    principal: Optional[AuthenticatedPrincipal],
    settings: Settings,
) -> RunImpactResponse:
    """Compute repository-derived impact graph and risk score for an authorized run."""
    run = runs_service.get_run_or_404(db, run_id)
    runs_service.enforce_run_ownership(
        run,
        principal,
        auth_required=settings.effective_auth_required,
    )

    findings = (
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
    checks = list(result_row.checks or []) if result_row is not None else []

    affected_files = sorted(
        {_normalize_repo_path(f.file_path) for f in findings if _normalize_repo_path(f.file_path)}
    )
    source_files, repo_tree_paths, source_available, fetch_limitations = _fetch_github_source_for_run(
        db,
        run=run,
        affected_files=affected_files,
        principal=principal,
        settings=settings,
    )

    return analyze_impact_and_risk(
        run=run,
        findings=list(findings),
        checks=checks,
        source_files=source_files,
        repo_tree_paths=repo_tree_paths,
        source_access_available=source_available,
        extra_limitations=fetch_limitations,
    )
