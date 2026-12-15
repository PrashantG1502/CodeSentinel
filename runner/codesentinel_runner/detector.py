"""Static language detection and allowlisted test command resolution."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

_SHELL_META_RE = re.compile(r"[;&|`$><\\!\s\x00]")
_MAX_MANIFEST_BYTES = 262_144


class UnsupportedCheckError(ValueError):
    """Raised when a requested check is unknown or contains unsafe characters."""


@dataclass(frozen=True)
class CheckSpec:
    """Immutable allowlisted check definition mapped to a sandboxed image and argv."""

    name: str
    language: Literal["python", "node", "go"]
    image_field: Literal["python_image", "node_image", "go_image"]
    command: tuple[str, ...]


SUPPORTED_CHECKS: dict[str, CheckSpec] = {
    "pytest": CheckSpec(
        name="pytest",
        language="python",
        image_field="python_image",
        command=("pytest", "-q", "--tb=short", "-o", "cache_dir=/tmp/.pytest_cache"),
    ),
    "ruff": CheckSpec(
        name="ruff",
        language="python",
        image_field="python_image",
        command=("ruff", "check", "--cache-dir", "/tmp/.ruff_cache", "."),
    ),
    "unittest": CheckSpec(
        name="unittest",
        language="python",
        image_field="python_image",
        command=("python", "-m", "unittest", "discover", "-v"),
    ),
    "npm_test": CheckSpec(
        name="npm_test",
        language="node",
        image_field="node_image",
        command=("npm", "test", "--ignore-scripts"),
    ),
    "tsc": CheckSpec(
        name="tsc",
        language="node",
        image_field="node_image",
        command=("npx", "--no-install", "tsc", "--noEmit"),
    ),
    "go_test": CheckSpec(
        name="go_test",
        language="go",
        image_field="go_image",
        command=("go", "test", "./..."),
    ),
}


def _safe_is_file(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def _safe_read_json(path: Path) -> dict | None:
    if not _safe_is_file(path):
        return None
    try:
        if path.stat().st_size > _MAX_MANIFEST_BYTES:
            return None
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def detect_checks(repo_dir: Path) -> list[str]:
    """Statically inspect checked-out repository files to infer supported checks."""
    detected: list[str] = []

    has_python_manifest = any(
        _safe_is_file(repo_dir / name)
        for name in ("pyproject.toml", "pytest.ini", "setup.cfg", "requirements.txt")
    )
    tests_dir = repo_dir / "tests"
    has_python_tests = tests_dir.is_dir() and any(
        _safe_is_file(item) for item in tests_dir.glob("test_*.py")
    )

    if has_python_manifest:
        detected.append("pytest")
    elif has_python_tests:
        detected.append("unittest")

    pkg_json = _safe_read_json(repo_dir / "package.json")
    if pkg_json is not None:
        scripts = pkg_json.get("scripts")
        if isinstance(scripts, dict) and isinstance(scripts.get("test"), str):
            detected.append("npm_test")
        if _safe_is_file(repo_dir / "tsconfig.json"):
            detected.append("tsc")

    if _safe_is_file(repo_dir / "go.mod"):
        detected.append("go_test")

    return detected


def resolve_check_plan(repo_dir: Path, checks_requested: list[str]) -> list[CheckSpec]:
    """Resolve requested or auto-detected check names into immutable allowlisted CheckSpecs."""
    if checks_requested:
        plan: list[CheckSpec] = []
        seen: set[str] = set()
        for raw_name in checks_requested:
            cleaned = raw_name.strip()
            if not cleaned or _SHELL_META_RE.search(cleaned):
                raise UnsupportedCheckError(
                    f"Unsafe or malformed check name rejected: {raw_name!r}"
                )
            spec = SUPPORTED_CHECKS.get(cleaned)
            if spec is None:
                raise UnsupportedCheckError(
                    f"Unsupported check requested: {cleaned!r}"
                )
            if spec.name not in seen:
                plan.append(spec)
                seen.add(spec.name)
        return plan

    return [SUPPORTED_CHECKS[name] for name in detect_checks(repo_dir)]
