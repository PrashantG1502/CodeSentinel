"""Safe temporary workspace cloning, pinned commit checkout, and cleanup."""

from __future__ import annotations

import base64
import logging
import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from codesentinel_contracts.validators import validate_commit_sha, validate_repo_url

from codesentinel_runner.logging import register_redacted_secret, sanitize_log_text

logger = logging.getLogger(__name__)


class WorkspaceError(RuntimeError):
    """Raised when repository cloning, checkout, or workspace validation fails."""

    def __init__(self, message: str, *, error_code: str = "WORKSPACE_ERROR") -> None:
        super().__init__(sanitize_log_text(message))
        self.error_code = error_code


def _handle_remove_readonly(
    func: Callable[[str], None], path: str, _exc_info: BaseException
) -> None:
    """Clear read-only attributes (e.g., Windows Git pack files) during cleanup."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def _minimal_git_env(
    *,
    git_auth: Optional[tuple[str, str]] = None,
    repo_url: Optional[str] = None,
) -> dict[str, str]:
    """Build a minimal environment for git without exposing runner/host secrets."""
    env: dict[str, str] = {
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    for key in ("PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP"):
        val = os.environ.get(key)
        if val:
            env[key] = val

    if git_auth is not None and repo_url:
        username, token = git_auth
        parsed = urlsplit(repo_url.strip())
        if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
            register_redacted_secret(token)
            raw_pair = f"{username}:{token}".encode("utf-8")
            encoded_basic = base64.b64encode(raw_pair).decode("ascii")
            register_redacted_secret(encoded_basic)
            origin = f"{parsed.scheme.lower()}://{parsed.netloc}/"
            env["GIT_CONFIG_COUNT"] = "2"
            env["GIT_CONFIG_KEY_0"] = f"http.{origin}.extraheader"
            env["GIT_CONFIG_VALUE_0"] = f"Authorization: Basic {encoded_basic}"
            env["GIT_CONFIG_KEY_1"] = "credential.helper"
            env["GIT_CONFIG_VALUE_1"] = ""

    return env


class GitWorkspaceManager:
    """Manages isolated per-run temporary directories and hardened git checkouts."""

    def __init__(
        self,
        workdir: Path,
        *,
        git_binary: str = "git",
        clone_timeout_seconds: int = 60,
    ) -> None:
        self._base_workdir = workdir.resolve()
        self._git_binary = git_binary
        self._clone_timeout_seconds = clone_timeout_seconds

    @property
    def base_workdir(self) -> Path:
        """Return resolved root directory containing ephemeral run workspaces."""
        return self._base_workdir

    def prepare_run_workspace(self, run_id: UUID) -> tuple[Path, Path, Path]:
        """Create an isolated run directory, repo subdirectory, and empty hooks dir."""
        self._base_workdir.mkdir(parents=True, exist_ok=True)
        run_root = (self._base_workdir / f"{run_id}-{uuid4().hex[:8]}").resolve()
        if not run_root.is_relative_to(self._base_workdir):
            raise WorkspaceError(
                "Resolved workspace path escaped configured workdir.",
                error_code="WORKSPACE_PATH_ESCAPE",
            )
        repo_dir = run_root / "repo"
        empty_hooks_dir = run_root / "empty-hooks"
        run_root.mkdir(parents=True, exist_ok=False)
        empty_hooks_dir.mkdir(parents=True, exist_ok=False)
        try:
            os.chmod(run_root, 0o700)
        except OSError:
            pass
        return run_root, repo_dir, empty_hooks_dir

    def _run_git(
        self,
        args: list[str],
        *,
        empty_hooks_dir: Path,
        cwd: Path | None = None,
        git_auth: Optional[tuple[str, str]] = None,
        repo_url: Optional[str] = None,
    ) -> str:
        cmd = [
            self._git_binary,
            "-c",
            f"core.hooksPath={empty_hooks_dir}",
            "-c",
            "core.symlinks=false",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "protocol.file.allow=never",
            "-c",
            "protocol.ext.allow=never",
            "-c",
            "submodule.recurse=false",
            *args,
        ]
        try:
            completed = subprocess.run(
                cmd,
                cwd=cwd,
                env=_minimal_git_env(git_auth=git_auth, repo_url=repo_url),
                capture_output=True,
                text=True,
                timeout=self._clone_timeout_seconds,
                shell=False,
                check=False,
            )
        except FileNotFoundError as exc:
            raise WorkspaceError(
                "Git binary is not available on runner host.",
                error_code="GIT_UNAVAILABLE",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise WorkspaceError(
                f"Git operation timed out after {self._clone_timeout_seconds}s.",
                error_code="CLONE_TIMEOUT",
            ) from exc

        if completed.returncode != 0:
            stderr = sanitize_log_text(completed.stderr.strip())
            raise WorkspaceError(
                f"Git command failed ({completed.returncode}): {stderr[:400]}",
                error_code="CLONE_FAILED",
            )
        return completed.stdout.strip()

    @staticmethod
    def _reject_symlinks(repo_dir: Path) -> None:
        """Fail if any symlink exists anywhere in the checked-out repository."""
        resolved_root = repo_dir.resolve()
        for root, dirs, files in os.walk(resolved_root, followlinks=False):
            root_path = Path(root)
            for name in (*dirs, *files):
                candidate = root_path / name
                if candidate.is_symlink():
                    raise WorkspaceError(
                        f"Symlink detected in untrusted repository: {candidate.relative_to(resolved_root)}",
                        error_code="UNSAFE_REPOSITORY_SYMLINK",
                    )

    def clone_and_checkout(
        self,
        *,
        repo_url: str,
        commit_sha: str,
        repo_dir: Path,
        empty_hooks_dir: Path,
        git_auth: Optional[tuple[str, str]] = None,
    ) -> str:
        """Clone repository with hooks/symlinks disabled and checkout exact commit_sha."""
        try:
            safe_url = validate_repo_url(repo_url)
            pinned_sha = validate_commit_sha(commit_sha)
        except ValueError as exc:
            raise WorkspaceError(
                f"Invalid repository reference: {exc}",
                error_code="INVALID_REPOSITORY_REF",
            ) from exc

        self._run_git(
            [
                "clone",
                "--no-checkout",
                "--no-tags",
                "--",
                safe_url,
                str(repo_dir),
            ],
            empty_hooks_dir=empty_hooks_dir,
            git_auth=git_auth,
            repo_url=safe_url,
        )

        self._run_git(
            ["-C", str(repo_dir), "checkout", "--detach", pinned_sha, "--"],
            empty_hooks_dir=empty_hooks_dir,
        )

        checked_out_sha = self._run_git(
            ["-C", str(repo_dir), "rev-parse", "HEAD"],
            empty_hooks_dir=empty_hooks_dir,
        ).lower()

        if checked_out_sha != pinned_sha:
            raise WorkspaceError(
                f"Checked-out HEAD {checked_out_sha!r} does not match pinned commit_sha {pinned_sha!r}.",
                error_code="COMMIT_SHA_MISMATCH",
            )

        self._reject_symlinks(repo_dir)
        return checked_out_sha

    def cleanup_workspace(self, run_root: Path) -> None:
        """Safely delete the run workspace directory under base_workdir."""
        resolved = run_root.resolve()
        if not resolved.is_relative_to(self._base_workdir) or resolved == self._base_workdir:
            logger.warning(
                "Refusing to delete path outside runner workdir: %s", resolved
            )
            return
        if resolved.exists():
            shutil.rmtree(resolved, onexc=_handle_remove_readonly)
