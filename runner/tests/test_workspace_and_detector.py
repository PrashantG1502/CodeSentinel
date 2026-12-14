"""Tests for hardened git workspace management, SHA verification, cleanup, and check detection."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from codesentinel_runner.detector import (
    UnsupportedCheckError,
    detect_checks,
    resolve_check_plan,
)
from codesentinel_runner.workspace import GitWorkspaceManager, WorkspaceError

VALID_SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
OTHER_SHA = "f9e8d7c6b5a4938271605f4e3d2c1b0a9f8e7d6c"


def test_workspace_clone_failure_and_timeout_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = GitWorkspaceManager(tmp_path / "work", clone_timeout_seconds=15)
    run_root, repo_dir, hooks_dir = manager.prepare_run_workspace(uuid4())

    def fake_clone_fail(*_args, **_kwargs):
        return subprocess.CompletedProcess(
            args=["git"],
            returncode=128,
            stdout="",
            stderr="fatal: repository not found",
        )

    monkeypatch.setattr(subprocess, "run", fake_clone_fail)
    with pytest.raises(WorkspaceError) as exc_info:
        manager.clone_and_checkout(
            repo_url="https://github.com/example-org/missing",
            commit_sha=VALID_SHA,
            repo_dir=repo_dir,
            empty_hooks_dir=hooks_dir,
        )
    assert exc_info.value.error_code == "CLONE_FAILED"

    def fake_timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(cmd=["git"], timeout=15)

    monkeypatch.setattr(subprocess, "run", fake_timeout)
    with pytest.raises(WorkspaceError) as timeout_exc:
        manager.clone_and_checkout(
            repo_url="https://github.com/example-org/slow",
            commit_sha=VALID_SHA,
            repo_dir=repo_dir,
            empty_hooks_dir=hooks_dir,
        )
    assert timeout_exc.value.error_code == "CLONE_TIMEOUT"

    manager.cleanup_workspace(run_root)
    assert not run_root.exists()


def test_invalid_commit_sha_and_head_mismatch_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = GitWorkspaceManager(tmp_path / "work")
    run_root, repo_dir, hooks_dir = manager.prepare_run_workspace(uuid4())

    # Invalid short SHA rejected before git is even invoked
    with pytest.raises(WorkspaceError) as bad_ref:
        manager.clone_and_checkout(
            repo_url="https://github.com/example-org/repo",
            commit_sha="abc1234",
            repo_dir=repo_dir,
            empty_hooks_dir=hooks_dir,
        )
    assert bad_ref.value.error_code == "INVALID_REPOSITORY_REF"

    # Simulated HEAD mismatch after checkout
    def fake_git(cmd, **_kwargs):
        if "rev-parse" in cmd:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=OTHER_SHA, stderr="")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_git)
    with pytest.raises(WorkspaceError) as mismatch:
        manager.clone_and_checkout(
            repo_url="https://github.com/example-org/repo",
            commit_sha=VALID_SHA,
            repo_dir=repo_dir,
            empty_hooks_dir=hooks_dir,
        )
    assert mismatch.value.error_code == "COMMIT_SHA_MISMATCH"

    manager.cleanup_workspace(run_root)


def test_git_hardened_flags_passed_on_clone_and_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = GitWorkspaceManager(tmp_path / "work")
    run_root, repo_dir, hooks_dir = manager.prepare_run_workspace(uuid4())
    recorded_cmds: list[list[str]] = []

    def fake_git(cmd, **kwargs):
        recorded_cmds.append(list(cmd))
        env = kwargs.get("env", {})
        # Ensure runner secrets and host git user config/helpers are isolated
        assert "RUNNER_AUTH_TOKEN" not in env
        assert "HOME" not in env
        assert env.get("GIT_CONFIG_NOSYSTEM") == "1"
        assert env.get("GIT_CONFIG_GLOBAL") == os.devnull
        if "clone" in cmd:
            repo_dir.mkdir(parents=True, exist_ok=True)
        if "rev-parse" in cmd:
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=VALID_SHA, stderr="")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_git)
    checked = manager.clone_and_checkout(
        repo_url="https://github.com/example-org/repo",
        commit_sha=VALID_SHA.upper(),
        repo_dir=repo_dir,
        empty_hooks_dir=hooks_dir,
    )
    assert checked == VALID_SHA
    assert len(recorded_cmds) == 3
    for cmd in recorded_cmds:
        assert f"core.hooksPath={hooks_dir}" in cmd
        assert "core.symlinks=false" in cmd
        assert "core.fsmonitor=false" in cmd
        assert "protocol.file.allow=never" in cmd
        assert "submodule.recurse=false" in cmd

    manager.cleanup_workspace(run_root)


def test_symlink_rejection_and_readonly_cleanup(tmp_path: Path) -> None:
    manager = GitWorkspaceManager(tmp_path / "work")
    run_root, repo_dir, _hooks_dir = manager.prepare_run_workspace(uuid4())
    repo_dir.mkdir(parents=True)
    ro_file = repo_dir / "pack.idx"
    ro_file.write_text("packed", encoding="utf-8")
    os.chmod(ro_file, stat.S_IREAD)

    # Simulate symlink rejection if OS permits creating symlinks
    symlink_path = repo_dir / "escape"
    try:
        symlink_path.symlink_to(tmp_path)
    except OSError:
        pass
    else:
        with pytest.raises(WorkspaceError) as sym_exc:
            manager._reject_symlinks(repo_dir)
        assert sym_exc.value.error_code == "UNSAFE_REPOSITORY_SYMLINK"

    manager.cleanup_workspace(run_root)
    assert not run_root.exists()


def test_language_detection_and_malicious_command_rejection(tmp_path: Path) -> None:
    py_repo = tmp_path / "py_repo"
    py_repo.mkdir()
    (py_repo / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    assert detect_checks(py_repo) == ["pytest"]

    node_repo = tmp_path / "node_repo"
    node_repo.mkdir()
    (node_repo / "package.json").write_text('{"scripts":{"test":"vitest"}}', encoding="utf-8")
    (node_repo / "tsconfig.json").write_text("{}", encoding="utf-8")
    assert detect_checks(node_repo) == ["npm_test", "tsc"]

    go_repo = tmp_path / "go_repo"
    go_repo.mkdir()
    (go_repo / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
    assert detect_checks(go_repo) == ["go_test"]

    malicious_inputs = [
        ["pytest; rm -rf /"],
        ["pytest && curl https://evil.example"],
        ["$(whoami)"],
        ["bash"],
        ["python -c 'import os'"],
    ]
    for bad in malicious_inputs:
        with pytest.raises(UnsupportedCheckError):
            resolve_check_plan(py_repo, bad)
