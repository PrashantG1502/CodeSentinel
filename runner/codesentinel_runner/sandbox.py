"""Hardened Docker container sandbox for executing untrusted repository checks."""

from __future__ import annotations

import logging
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Event, Thread
from typing import Optional
from uuid import UUID

from codesentinel_runner.config import RunnerSettings
from codesentinel_runner.detector import CheckSpec
from codesentinel_runner.logging import sanitize_log_text

logger = logging.getLogger(__name__)


class SandboxUnavailableError(RuntimeError):
    """Raised when container isolation is unavailable (fail-closed, never run on host)."""


@dataclass(frozen=True)
class SandboxExecutionResult:
    """Bounded outcome from running a single check inside an isolated container."""

    check_name: str
    exit_code: Optional[int]
    duration_ms: int
    logs_excerpt: str
    logs_truncated: bool
    timed_out: bool = False
    cancelled: bool = False


def _minimal_docker_cli_env() -> dict[str, str]:
    """Pass only minimal host CLI env to the docker client, never runner secrets."""
    env: dict[str, str] = {}
    for key in (
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "HOME",
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
    ):
        val = os.environ.get(key)
        if val:
            env[key] = val
    return env


def _drain_stream_bounded(
    stream: object,
    max_bytes: int,
    chunks: list[str],
    overflow_flag: list[bool],
) -> None:
    """Drain subprocess stdout/stderr continuously up to a bounded byte cap."""
    if stream is None:
        return
    collected_bytes = 0
    read_fn = getattr(stream, "read", None)
    if read_fn is None:
        return
    while True:
        piece = read_fn(4096)
        if not piece:
            break
        piece_bytes = len(piece.encode("utf-8", errors="replace"))
        if collected_bytes < max_bytes:
            chunks.append(piece)
            collected_bytes += piece_bytes
            if collected_bytes > max_bytes:
                overflow_flag[0] = True
        else:
            overflow_flag[0] = True


def _bound_output(raw_text: str, max_bytes: int, *, pre_truncated: bool = False) -> tuple[str, bool]:
    cleaned = sanitize_log_text(raw_text)
    encoded = cleaned.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return cleaned, pre_truncated
    truncated = encoded[:max_bytes].decode("utf-8", errors="ignore")
    return truncated, True


class DockerSandboxExecutor:
    """Executes allowlisted checks inside unprivileged, network-disabled Docker containers."""

    def __init__(self, settings: RunnerSettings) -> None:
        self._settings = settings

    def check_docker_available(self) -> None:
        """Verify Docker daemon reachability; fail closed if unavailable."""
        cmd = [self._settings.docker_binary, "info", "--format", "{{.ServerVersion}}"]
        try:
            proc = subprocess.run(
                cmd,
                env=_minimal_docker_cli_env(),
                capture_output=True,
                text=True,
                timeout=5,
                shell=False,
                check=False,
            )
        except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
            raise SandboxUnavailableError(
                "Docker isolation is unavailable; refusing to execute untrusted code directly on the host."
            ) from exc

        if proc.returncode != 0:
            raise SandboxUnavailableError(
                "Docker daemon is not reachable; refusing to execute untrusted code directly on the host."
            )

    def build_docker_command(
        self,
        *,
        run_id: UUID,
        repo_dir: Path,
        check: CheckSpec,
        container_name: str,
    ) -> list[str]:
        """Build hardened non-privileged docker run argv with strict limits."""
        image = getattr(self._settings, check.image_field)
        resolved_repo = repo_dir.resolve()
        repo_path_str = str(resolved_repo)
        if any(ch in repo_path_str for ch in (",", "\n", "\r", "\x00")):
            raise SandboxUnavailableError(
                "Resolved workspace path contains characters unsafe for container bind mount."
            )
        mount_spec = f"type=bind,src={repo_path_str},dst=/workspace,readonly"

        return [
            self._settings.docker_binary,
            "run",
            "--rm",
            "--init",
            "--name",
            container_name,
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--read-only",
            "--user",
            "65534:65534",
            "--cpus",
            str(self._settings.cpu_limit),
            "--memory",
            f"{self._settings.memory_mb}m",
            "--memory-swap",
            f"{self._settings.memory_mb}m",
            "--pids-limit",
            str(self._settings.pids_limit),
            "--ulimit",
            "nofile=1024:1024",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=256m",
            "--mount",
            mount_spec,
            "--workdir",
            "/workspace",
            "-e",
            "CI=true",
            "-e",
            "HOME=/tmp",
            "-e",
            "TMPDIR=/tmp",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "npm_config_cache=/tmp/.npm",
            "-e",
            "GOCACHE=/tmp/.gocache",
            "--label",
            f"codesentinel.run_id={run_id}",
            image,
            *check.command,
        ]

    def _force_remove_container(self, container_name: str) -> None:
        try:
            subprocess.run(
                [self._settings.docker_binary, "rm", "-f", container_name],
                env=_minimal_docker_cli_env(),
                capture_output=True,
                text=True,
                timeout=5,
                shell=False,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("Failed to force-remove container %s", container_name)

    def execute_check(
        self,
        *,
        run_id: UUID,
        repo_dir: Path,
        check: CheckSpec,
        timeout_seconds: int,
        cancel_event: Optional[Event] = None,
    ) -> SandboxExecutionResult:
        """Execute a single check inside an isolated Docker container."""
        self.check_docker_available()

        container_name = f"codesentinel-{run_id.hex[:12]}-{check.name}"
        cmd = self.build_docker_command(
            run_id=run_id,
            repo_dir=repo_dir,
            check=check,
            container_name=container_name,
        )

        started = time.monotonic()
        deadline = started + timeout_seconds

        proc = subprocess.Popen(
            cmd,
            env=_minimal_docker_cli_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
        )

        chunks: list[str] = []
        overflow_flag = [False]
        reader = Thread(
            target=_drain_stream_bounded,
            args=(proc.stdout, self._settings.max_log_bytes, chunks, overflow_flag),
            daemon=True,
        )
        reader.start()

        timed_out = False
        cancelled = False
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break
            if time.monotonic() >= deadline:
                timed_out = True
                break
            time.sleep(0.1)

        if cancelled or timed_out:
            self._force_remove_container(container_name)
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        else:
            proc.wait()

        reader.join(timeout=2.0)
        if proc.stdout is not None:
            try:
                proc.stdout.close()
            except OSError:
                pass

        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        bounded_logs, truncated = _bound_output(
            "".join(chunks),
            self._settings.max_log_bytes,
            pre_truncated=overflow_flag[0],
        )

        return SandboxExecutionResult(
            check_name=check.name,
            exit_code=None if (timed_out or cancelled) else proc.returncode,
            duration_ms=duration_ms,
            logs_excerpt=bounded_logs,
            logs_truncated=truncated,
            timed_out=timed_out,
            cancelled=cancelled,
        )
