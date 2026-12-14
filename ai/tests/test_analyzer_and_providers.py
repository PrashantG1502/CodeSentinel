"""Tests for ResultsAnalyzer provider abstraction, error isolation, and edge cases."""

from __future__ import annotations

import json
from uuid import uuid4

import httpx
import pytest
from codesentinel_contracts import JobStatus, RunResultsResponse, TestCheck, TestOutcome

from codesentinel_ai import AiProvider, AiSettings, ResultsAnalyzer
from codesentinel_ai.providers import GeminiProvider, OpenAICompatibleProvider

SHA = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"


def _failed_run_results() -> RunResultsResponse:
    return RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.FAILED,
        summary="1 test failed",
        checks=[TestCheck(name="pytest", outcome=TestOutcome.FAILED, message="1 failed")],
        logs_excerpt="FAILED tests/test_app.py::test_login - AssertionError: 401 != 200",
    )


def test_empty_and_passing_results_skip_ai_without_fabricating_findings() -> None:
    analyzer = ResultsAnalyzer(AiSettings(AI_PROVIDER="noop"))

    empty_results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.QUEUED,
        test_outcome=TestOutcome.NOT_RUN,
    )
    empty_report = analyzer.analyze(empty_results)
    assert empty_report.analysis_status == "skipped"
    assert empty_report.findings == []
    assert empty_report.verified_facts == []

    passing_results = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.PASSED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.PASSED, message="10 passed")],
        logs_excerpt=None,
    )
    passing_report = analyzer.analyze(passing_results)
    assert passing_report.analysis_status == "skipped"
    assert passing_report.findings == []


def test_openai_compatible_provider_success_and_error_handling() -> None:
    ai_json = json.dumps(
        {
            "summary": "Login status assertion failed.",
            "findings": [
                {
                    "rule_id": "auth-status-mismatch",
                    "severity": "high",
                    "title": "Unexpected 200 status on unauthenticated login",
                    "description": "test_login failed because expected 401 did not match 200.",
                    "file_path": "tests/test_app.py",
                    "line": None,
                    "column": None,
                    "evidence": "FAILED tests/test_app.py::test_login - AssertionError: 401 != 200",
                    "suggestion": "Verify auth middleware returns HTTP 401 on missing token.",
                    "category": "unit-test",
                }
            ],
        }
    )

    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer sk-test-openai-key-123456"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": ai_json}}]},
        )

    settings = AiSettings(AI_PROVIDER="openai", AI_API_KEY="sk-test-openai-key-123456")
    provider = OpenAICompatibleProvider(
        settings, transport=httpx.MockTransport(ok_handler)
    )
    report = ResultsAnalyzer(settings, provider=provider).analyze(_failed_run_results())
    provider.close()

    assert report.analysis_status == "completed"
    assert report.provider == "openai"
    assert len(report.findings) == 1
    assert report.findings[0].rule_id == "ai/auth-status-mismatch"
    assert report.findings[0].suggestion == (
        "[AI Suggestion] Verify auth middleware returns HTTP 401 on missing token."
    )

    # Malformed non-JSON AI response degrades cleanly
    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not valid json {"}}]},
        )

    bad_provider = OpenAICompatibleProvider(
        settings, transport=httpx.MockTransport(bad_json_handler)
    )
    malformed_report = ResultsAnalyzer(settings, provider=bad_provider).analyze(
        _failed_run_results()
    )
    bad_provider.close()
    assert malformed_report.analysis_status == "degraded"
    assert malformed_report.findings == []
    assert malformed_report.job_status is JobStatus.COMPLETED
    assert malformed_report.test_outcome is TestOutcome.FAILED

    # Timeout degrades cleanly
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    timeout_provider = OpenAICompatibleProvider(
        settings, transport=httpx.MockTransport(timeout_handler)
    )
    timeout_report = ResultsAnalyzer(settings, provider=timeout_provider).analyze(
        _failed_run_results()
    )
    timeout_provider.close()
    assert timeout_report.analysis_status == "degraded"
    assert timeout_report.findings == []
    assert "timed out" in (timeout_report.diagnostic_note or "").lower()


def test_gemini_provider_uses_header_auth_and_handles_http_errors() -> None:
    def gemini_ok(request: httpx.Request) -> httpx.Response:
        # Ensure API key is sent in header, NEVER in URL query params
        assert "key=" not in str(request.url)
        assert request.headers["x-goog-api-key"] == "AIzaTestGeminiHeaderKey12345"
        payload = json.dumps({"summary": "No extra findings.", "findings": []})
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": payload}]}}]},
        )

    settings = AiSettings(
        AI_PROVIDER="gemini",
        AI_API_KEY="AIzaTestGeminiHeaderKey12345",
        AI_MODEL="gemini-2.0-flash",
    )
    gem = GeminiProvider(settings, transport=httpx.MockTransport(gemini_ok))
    ok_report = ResultsAnalyzer(settings, provider=gem).analyze(_failed_run_results())
    gem.close()
    assert ok_report.analysis_status == "completed"
    assert ok_report.provider == "gemini"

    def gemini_500(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "upstream failure"}})

    gem_err = GeminiProvider(settings, transport=httpx.MockTransport(gemini_500))
    err_report = ResultsAnalyzer(settings, provider=gem_err).analyze(
        _failed_run_results()
    )
    gem_err.close()
    assert err_report.analysis_status == "degraded"
    assert err_report.findings == []
    assert err_report.job_status is JobStatus.COMPLETED
    assert err_report.test_outcome is TestOutcome.FAILED


def test_passing_run_with_non_empty_logs_never_calls_provider() -> None:
    class _ForbiddenCallProvider(AiProvider):
        called = False

        @property
        def provider_name(self) -> str:
            return "forbidden"

        @property
        def model_name(self) -> str:
            return "forbidden-1"

        def generate_findings_json(self, **_kwargs) -> str:
            self.called = True
            raise AssertionError("Provider must not be called for passing runs")

    provider = _ForbiddenCallProvider()
    passing = RunResultsResponse(
        run_id=uuid4(),
        commit_sha=SHA,
        job_status=JobStatus.COMPLETED,
        test_outcome=TestOutcome.PASSED,
        checks=[TestCheck(name="pytest", outcome=TestOutcome.PASSED, message="10 passed")],
        logs_excerpt="10 passed",
    )
    report = ResultsAnalyzer(AiSettings(), provider=provider).analyze(passing)
    assert provider.called is False
    assert report.analysis_status == "skipped"
    assert report.findings == []


def test_results_analyzer_settings_property_and_provider_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _ok_transport(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"summary": "ok", "findings": []}'}}
                ]
            },
        )

    settings = AiSettings(AI_PROVIDER="openai", AI_API_KEY="sk-lifecycle-test-123456")

    # Caller-injected real provider must NOT be closed by ResultsAnalyzer.analyze()
    injected_real = OpenAICompatibleProvider(
        settings, transport=httpx.MockTransport(_ok_transport)
    )
    injected_analyzer = ResultsAnalyzer(settings, provider=injected_real)
    assert injected_analyzer.settings is settings
    injected_report = injected_analyzer.analyze(_failed_run_results())
    assert injected_report.analysis_status == "completed"
    assert injected_real._client.is_closed is False
    injected_real.close()
    assert injected_real._client.is_closed is True

    # Internally created real OpenAICompatibleProvider MUST be closed after analyze()
    created_providers: list[OpenAICompatibleProvider] = []

    def _build_owned_openai(cfg: AiSettings) -> OpenAICompatibleProvider:
        prov = OpenAICompatibleProvider(
            cfg, transport=httpx.MockTransport(_ok_transport)
        )
        created_providers.append(prov)
        return prov

    monkeypatch.setattr("codesentinel_ai.analyzer.build_provider", _build_owned_openai)
    owned_analyzer = ResultsAnalyzer(settings)
    assert owned_analyzer.settings is settings
    owned_report = owned_analyzer.analyze(_failed_run_results())
    assert owned_report.analysis_status == "completed"
    assert len(created_providers) == 1
    assert created_providers[0]._client.is_closed is True


def test_unexpected_provider_exception_degrades_without_secret_leak() -> None:
    class _ExplodingProvider(AiProvider):
        @property
        def provider_name(self) -> str:
            return "boom"

        @property
        def model_name(self) -> str:
            return "boom-1"

        def generate_findings_json(self, **_kwargs) -> str:
            raise RuntimeError("socket error with secret sk-untrusted-leak-999999")

    settings = AiSettings(AI_PROVIDER="openai", AI_API_KEY="sk-untrusted-leak-999999")
    report = ResultsAnalyzer(settings, provider=_ExplodingProvider()).analyze(
        _failed_run_results()
    )
    assert report.analysis_status == "degraded"
    assert report.findings == []
    assert report.diagnostic_note == "Unexpected AI provider error (RuntimeError)."
    assert "sk-untrusted-leak-999999" not in (report.diagnostic_note or "")


def test_gemini_blocked_and_empty_candidates_degrade_cleanly() -> None:
    settings = AiSettings(
        AI_PROVIDER="gemini",
        AI_API_KEY="AIzaTestGeminiHeaderKey12345",
        AI_MODEL="gemini-2.0-flash",
    )

    for payload in (
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"finishReason": "SAFETY", "content": {"parts": []}}]},
    ):
        gem = GeminiProvider(
            settings,
            transport=httpx.MockTransport(
                lambda _req, body=payload: httpx.Response(200, json=body)
            ),
        )
        report = ResultsAnalyzer(settings, provider=gem).analyze(_failed_run_results())
        gem.close()
        assert report.analysis_status == "degraded"
        assert report.findings == []


def test_max_findings_limit_and_punctuation_rule_id() -> None:
    ai_json = json.dumps(
        {
            "summary": "Multiple issues observed in failed test.",
            "findings": [
                {
                    "rule_id": "!!!",
                    "severity": "medium",
                    "title": f"Finding {idx}",
                    "description": "Failure observed in test_login.",
                    "file_path": "tests/test_app.py",
                    "line": None,
                    "column": None,
                    "evidence": "FAILED tests/test_app.py::test_login - AssertionError: 401 != 200",
                    "suggestion": "Check auth handler.",
                }
                for idx in range(5)
            ],
        }
    )

    class _StaticProvider(AiProvider):
        @property
        def provider_name(self) -> str:
            return "static"

        @property
        def model_name(self) -> str:
            return "static-1"

        def generate_findings_json(self, **_kwargs) -> str:
            return ai_json

    settings = AiSettings(AI_MAX_FINDINGS=2)
    report = ResultsAnalyzer(settings, provider=_StaticProvider()).analyze(
        _failed_run_results()
    )
    assert report.analysis_status == "completed"
    assert len(report.findings) == 2
    assert report.findings[0].rule_id == "ai/triage"
