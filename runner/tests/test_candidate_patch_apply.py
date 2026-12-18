"""Tests for safe unified-diff validation and isolated candidate patch application."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from codesentinel_runner.workspace import GitWorkspaceManager, WorkspaceError


def _init_git_repo(repo_dir: Path) -> str:
    subprocess.run(["git", "init", str(repo_dir)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "config", "user.name", "Test"], check=True)
    target = repo_dir / "app.py"
    target.write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo_dir), "add", "app.py"], check=True)
    subprocess.run(["git", "-C", str(repo_dir), "commit", "-m", "init"], check=True, capture_output=True)
    res = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def test_apply_valid_candidate_patch_in_disposable_workspace(tmp_path: Path) -> None:
    manager = GitWorkspaceManager(tmp_path)
    run_root, repo_dir, empty_hooks = manager.prepare_run_workspace(uuid4())
    _init_git_repo(repo_dir)

    diff = (
        "diff --git a/app.py b/app.py\n"
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1 +1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
    )
    touched = manager.apply_candidate_patch(
        repo_dir=repo_dir,
        empty_hooks_dir=empty_hooks,
        unified_diff=diff,
        patch_file_path=run_root / "candidate.patch",
    )
    assert touched == ["app.py"]
    assert (repo_dir / "app.py").read_text(encoding="utf-8") == "x = 2\n"


@pytest.mark.parametrize(
    "bad_diff",
    [
        "",
        "not a diff header",
        "diff --git a/app.py b/../evil.py\n--- a/app.py\n+++ b/../evil.py\n@@ -1 +1 @@\n-a\n+b\n",
        "--- /etc/passwd\n+++ /etc/passwd\n@@ -1 +1 @@\n-a\n+b\n",
        "--- a/.git/config\n+++ b/.git/config\n@@ -1 +1 @@\n-a\n+b\n",
        '--- "a/app.py"\n+++ "b/.git/hooks/pre-commit"\n@@ -1 +1 @@\n-a\n+b\n',
        "diff --git a/app.py b/app.py\nrename from app.py\nrename to ../evil.py\n",
        "diff --git a/app.py b/app.py\nnew file mode 120000\n--- /dev/null\n+++ b/link.py\n",
        "diff --git a/app.py b/app.py\nGIT binary patch\nliteral 0\n",
        "--- a/app.py\x00\n+++ b/app.py\n",
    ],
)
def test_validate_unified_diff_rejects_unsafe_or_malformed_diffs(bad_diff: str) -> None:
    with pytest.raises(WorkspaceError) as exc_info:
        GitWorkspaceManager.validate_unified_diff(bad_diff)
    assert exc_info.value.error_code == "PATCH_APPLY_FAILED"


def test_apply_candidate_patch_rejects_non_matching_hunk(tmp_path: Path) -> None:
    manager = GitWorkspaceManager(tmp_path)
    run_root, repo_dir, empty_hooks = manager.prepare_run_workspace(uuid4())
    _init_git_repo(repo_dir)

    bad_hunk = (
        "--- a/app.py\n"
        "+++ b/app.py\n"
        "@@ -1 +1 @@\n"
        "-x = 999\n"
        "+x = 2\n"
    )
    with pytest.raises(WorkspaceError) as exc_info:
        manager.apply_candidate_patch(
            repo_dir=repo_dir,
            empty_hooks_dir=empty_hooks,
            unified_diff=bad_hunk,
            patch_file_path=run_root / "candidate.patch",
        )
    assert exc_info.value.error_code == "PATCH_APPLY_FAILED"
    assert (repo_dir / "app.py").read_text(encoding="utf-8") == "x = 1\n"
