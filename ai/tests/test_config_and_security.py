"""Tests for AI configuration, API key handling, and log secret redaction."""

from __future__ import annotations

import json
import logging
from uuid import uuid4

import pytest
from codesentinel_contracts import JobStatus, RunResultsResponse, TestCheck, TestOutcome
from pydantic import ValidationError

from codesentinel_ai import AiProvider, AiSettings, ResultsAnalyzer
from codesentinel_ai.logging import (
    _MAX_REGISTERED_SECRETS,
    _REGISTERED_SECRETS,
    AiSensitiveDataFilter,
    clear_ai_secrets,
    register_ai_secret,
    sanitize_ai_text,
)

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def test_missing_api_key_degrades_gracefully_without_crashing() -> None:
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt="FAILED tests/test_auth.py::test_expired",
    )
    settings = AiSettings(AI_PROVIDER="openai", AI_API_KEY="")
    analyzer = ResultsAnalyzer(settings)
    report = analyzer.analyze(results)

    assert report.analysis_status == "degraded"
    assert report.job_status is JobStatus.COMPLETED
    assert report.test_outcome is TestOutcome.FAILED
    assert report.findings == []
    assert len(report.verified_facts) >= 1
    assert report.diagnostic_note is not None
    assert "AI_API_KEY" in report.diagnostic_note


def test_secret_redaction_scrubs_keys_and_tokens() -> None:
    clear_ai_secrets()
    try:
        register_ai_secret("custom-secret-key-9999")
        scrubbed = sanitize_ai_text(
            "Authorization: Bearer sk-1234567890abcdef and AIzaSyD1234567890abcdef and custom-secret-key-9999"
        )
        assert "sk-1234567890abcdef" not in scrubbed
        assert "AIzaSyD1234567890abcdef" not in scrubbed
        assert "custom-secret-key-9999" not in scrubbed
        assert "[REDACTED]" in scrubbed

        record = logging.LogRecord(
            name="ai",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Failed with key %s",
            args=("AIzaSyD1234567890abcdef",),
            exc_info=None,
        )
        assert AiSensitiveDataFilter().filter(record) is True
        assert "AIzaSyD1234567890abcdef" not in record.getMessage()

        crlf_clean = sanitize_ai_text("line1\r\nFAKE_LOG_ENTRY: ok\tnow")
        assert "\r" not in crlf_clean
        assert "\n" not in crlf_clean
        assert crlf_clean == "line1 FAKE_LOG_ENTRY: ok now"

        # Bounded secret cache evicts oldest beyond cap without growing unbounded
        clear_ai_secrets()
        for idx in range(80):
            register_ai_secret(f"ephemeral-secret-value-{idx:03d}")
        assert _MAX_REGISTERED_SECRETS == 64
        assert len(_REGISTERED_SECRETS) == 64
        assert "ephemeral-secret-value-000" not in _REGISTERED_SECRETS
        assert (
            sanitize_ai_text("ephemeral-secret-value-000")
            == "ephemeral-secret-value-000"
        )
        assert "ephemeral-secret-value-079" in _REGISTERED_SECRETS
        assert "[REDACTED]" in sanitize_ai_text("ephemeral-secret-value-079")
    finally:
        clear_ai_secrets()


def test_invalid_base_urls_and_gemini_models_rejected() -> None:
    for bad_url in (
        "ftp://example.com/v1",
        "file:///etc/passwd",
        "https://user:pass@api.openai.com/v1",
        "https://api.openai.com/v1?leak=1",
        "not a url",
    ):
        with pytest.raises(ValidationError):
            AiSettings(AI_PROVIDER="openai", AI_BASE_URL=bad_url)

    for bad_model in ("../evil", "gemini/flash", "gemini-2.0-flash?x=1", "bad model"):
        with pytest.raises(ValidationError):
            AiSettings(AI_PROVIDER="gemini", AI_MODEL=bad_model)

    gemini_defaults = AiSettings(
        AI_PROVIDER="gemini",
        AI_API_KEY="AIzaTestKey123456789",
        _env_file=None,
    )
    assert gemini_defaults.model == "gemini-3.1-flash-lite"
    assert gemini_defaults.base_url == "https://generativelanguage.googleapis.com/v1beta"


def test_summary_and_finding_fields_scrub_secrets_crlf_and_bound_length() -> None:
    class _LeakingProvider(AiProvider):
        @property
        def provider_name(self) -> str:
            return "leaky"

        @property
        def model_name(self) -> str:
            return "leaky-1"

        def generate_findings_json(self, **_kwargs) -> str:
            return json.dumps(
                {
                    "summary": "Bad\r\nBearer sk-summarysecret12345 " + ("x" * 2500),
                    "findings": [
                        {
                            "rule_id": "secret-echo",
                            "severity": "high",
                            "title": "Token\r\nAIzaSyLeakedTitleSecret99",
                            "description": "Leaked Bearer sk-descsecret12345678 in log.",
                            "file_path": "tests/test_auth.py",
                            "line": None,
                            "column": None,
                            "evidence": "FAILED tests/test_auth.py::test_x Bearer sk-evidencesecret1234",
                            "suggestion": "Rotate\nkey custom-api-secret-value-42 immediately.",
                        }
                    ],
                }
            )

    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt="FAILED tests/test_auth.py::test_x Bearer sk-evidencesecret1234",
    )
    settings = AiSettings(AI_PROVIDER="openai", AI_API_KEY="custom-api-secret-value-42")
    try:
        report = ResultsAnalyzer(settings, provider=_LeakingProvider()).analyze(results)
        assert len(report.summary) <= 2000
        assert "\r" not in report.summary and "\n" not in report.summary
        assert "sk-summarysecret12345" not in report.summary
        assert len(report.findings) == 1
        f = report.findings[0]
        assert "AIzaSyLeakedTitleSecret99" not in f.title
        assert "\r" not in f.title and "\n" not in f.title
        assert "sk-descsecret12345678" not in f.message
        assert "sk-evidencesecret1234" not in (f.snippet or "")
        assert "custom-api-secret-value-42" not in (f.suggestion or "")
    finally:
        clear_ai_secrets()


def test_ai_settings_env_precedence_gemini_fallback_and_overrides(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify env-file precedence, GEMINI_API_KEY fallback, model override, and noop preservation."""
    from codesentinel_ai.config import DEFAULT_AI_ENV_FILES

    assert [p.name for p in DEFAULT_AI_ENV_FILES] == [".env", ".env.local", ".env"]
    assert DEFAULT_AI_ENV_FILES[2].parent.name == "backend"

    root_env = tmp_path / ".env"
    root_local = tmp_path / ".env.local"
    backend_env = tmp_path / "backend.env"
    root_env.write_text("AI_PROVIDER=noop\n", encoding="utf-8")
    root_local.write_text("GEMINI_API_KEY=AIzaFromEnvLocal9999\n", encoding="utf-8")
    backend_env.write_text("AI_PROVIDER=gemini\n", encoding="utf-8")

    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # backend/.env selects gemini + .env.local supplies GEMINI_API_KEY fallback + default model
    loaded = AiSettings(_env_file=(root_env, root_local, backend_env))
    assert loaded.provider == "gemini"
    assert loaded.model == "gemini-3.1-flash-lite"
    assert loaded.api_key.get_secret_value() == "AIzaFromEnvLocal9999"

    # Explicit AI_API_KEY and AI_MODEL override fallback and default
    overridden = AiSettings(
        _env_file=(root_env, root_local, backend_env),
        AI_API_KEY="AIzaExplicitOverride111",
        AI_MODEL="gemini-3-flash-preview",
    )
    assert overridden.api_key.get_secret_value() == "AIzaExplicitOverride111"
    assert overridden.model == "gemini-3-flash-preview"

    # OpenAI and noop must NOT inherit GEMINI_API_KEY
    openai_cfg = AiSettings(_env_file=(root_env, root_local), AI_PROVIDER="openai")
    assert openai_cfg.api_key.get_secret_value() == ""
    noop_cfg = AiSettings(_env_file=(root_env, root_local, backend_env), AI_PROVIDER="noop")
    assert noop_cfg.provider == "noop"

    # Process environment variables override .env files
    monkeypatch.setenv("AI_PROVIDER", "noop")
    monkeypatch.setenv("AI_MODEL", "gpt-4o-mini")
    env_override = AiSettings(_env_file=(root_env, root_local, backend_env))
    assert env_override.provider == "noop"
    assert env_override.model == "gpt-4o-mini"
    monkeypatch.delenv("AI_PROVIDER", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)

    # Missing Gemini credentials degrade gracefully
    results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt="FAILED tests/test_math.py::test_divide",
    )
    degraded = ResultsAnalyzer(
        AiSettings(AI_PROVIDER="gemini", AI_API_KEY="", GEMINI_API_KEY="", _env_file=None)
    ).analyze(results)
    assert degraded.analysis_status == "degraded"
    assert "AI_API_KEY" in (degraded.diagnostic_note or "")
