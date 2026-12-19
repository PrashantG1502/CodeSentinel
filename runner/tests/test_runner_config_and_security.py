"""Tests for runner configuration, secret redaction, and sandbox fail-closed security."""

from __future__ import annotations

import io
import logging
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from codesentinel_runner.config import RunnerConfigurationError, RunnerSettings
from codesentinel_runner.detector import SUPPORTED_CHECKS
from codesentinel_runner.logging import (
    SensitiveDataFilter,
    clear_redacted_secrets,
    register_redacted_secret,
    sanitize_log_text,
)
from codesentinel_runner.sandbox import DockerSandboxExecutor, SandboxUnavailableError


def test_runner_settings_validation_and_missing_token() -> None:
    settings = RunnerSettings(
        RUNNER_ID="runner-alpha_01",
        RUNNER_API_BASE_URL="https://api.example.com/",
        RUNNER_AUTH_TOKEN="",
    )
    assert settings.api_base_url == "https://api.example.com"
    with pytest.raises(RunnerConfigurationError, match="RUNNER_AUTH_TOKEN"):
        settings.require_auth_token()

    with pytest.raises(ValueError):
        RunnerSettings(RUNNER_ID="bad runner!")

    with pytest.raises(ValueError):
        RunnerSettings(RUNNER_API_BASE_URL="https://user:pass@api.example.com")

    with pytest.raises(ValueError):
        RunnerSettings(RUNNER_API_BASE_URL="ftp://api.example.com")


def test_secret_redaction_in_logs_and_exceptions() -> None:
    clear_redacted_secrets()
    secret = "runner-secret-token-xyz-987654"
    register_redacted_secret(secret)
    try:
        scrubbed = sanitize_log_text(
            f"Authorization: Bearer {secret} and raw {secret} and https://u:pw@host/repo"
        )
        assert secret not in scrubbed
        assert "pw" not in scrubbed
        assert "[REDACTED]" in scrubbed

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Header was Bearer %s",
            args=(secret,),
            exc_info=None,
        )
        flt = SensitiveDataFilter()
        assert flt.filter(record) is True
        assert secret not in record.getMessage()
    finally:
        clear_redacted_secrets()


def test_docker_sandbox_command_hardening_and_limits(tmp_path: Path) -> None:
    settings = RunnerSettings(
        RUNNER_AUTH_TOKEN="super-secret-runner-token",
        RUNNER_MEMORY_MB=256,
        RUNNER_CPU_LIMIT=0.5,
        RUNNER_PIDS_LIMIT=32,
    )
    executor = DockerSandboxExecutor(settings)
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    cmd = executor.build_docker_command(
        run_id=uuid4(),
        repo_dir=repo_dir,
        check=SUPPORTED_CHECKS["pytest"],
        container_name="codesentinel-test-box",
    )

    joined = " ".join(cmd)
    assert "--privileged" not in cmd
    assert "--network=none" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--read-only" in cmd
    assert "--user" in cmd
    assert "65534:65534" in cmd
    assert "--cpus" in cmd and "0.5" in cmd
    assert "--memory" in cmd and "256m" in cmd
    assert "--memory-swap" in cmd
    assert "--pids-limit" in cmd and "32" in cmd
    assert f"type=bind,src={repo_dir.resolve()},dst=/workspace,readonly" in cmd
    assert "super-secret-runner-token" not in joined


def test_docker_unavailable_fails_closed_never_runs_on_host(tmp_path: Path) -> None:
    settings = RunnerSettings(
        RUNNER_AUTH_TOKEN="token-123",
        RUNNER_DOCKER_BIN="nonexistent-docker-binary-codesentinel",
    )
    executor = DockerSandboxExecutor(settings)
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    with pytest.raises(SandboxUnavailableError, match="refusing to execute untrusted code"):
        executor.execute_check(
            run_id=uuid4(),
            repo_dir=repo_dir,
            check=SUPPORTED_CHECKS["pytest"],
            timeout_seconds=10,
        )


def test_sandbox_bounded_stream_draining_prevents_overflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = RunnerSettings(
        RUNNER_AUTH_TOKEN="token-123",
        MAX_LOG_BYTES=1024,
    )
    executor = DockerSandboxExecutor(settings)
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    noisy_output = "A" * 20_000

    class NoisyPopen:
        def __init__(self, *_args, **_kwargs) -> None:
            self.returncode = 0
            self.stdout = io.StringIO(noisy_output)

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_a, **_kw: subprocess.CompletedProcess(
            args=["docker", "info"], returncode=0, stdout="27.0.0", stderr=""
        ),
    )
    monkeypatch.setattr(subprocess, "Popen", NoisyPopen)

    result = executor.execute_check(
        run_id=uuid4(),
        repo_dir=repo_dir,
        check=SUPPORTED_CHECKS["pytest"],
        timeout_seconds=10,
    )
    assert result.exit_code == 0
    assert result.logs_truncated is True
    assert len(result.logs_excerpt.encode("utf-8")) <= 1024


def test_docker_image_flag_injection_and_mount_comma_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsafe characters"):
        RunnerSettings(
            RUNNER_AUTH_TOKEN="token-123",
            RUNNER_PYTHON_IMAGE="--privileged",
        )

    settings = RunnerSettings(RUNNER_AUTH_TOKEN="token-123")
    executor = DockerSandboxExecutor(settings)
    comma_dir = tmp_path / "repo,readonly=false"
    comma_dir.mkdir()
    with pytest.raises(SandboxUnavailableError, match="unsafe for container bind mount"):
        executor.build_docker_command(
            run_id=uuid4(),
            repo_dir=comma_dir,
            check=SUPPORTED_CHECKS["pytest"],
            container_name="codesentinel-comma-test",
        )

