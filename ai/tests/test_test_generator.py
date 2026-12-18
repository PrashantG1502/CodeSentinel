"""Tests for grounded AI test generation, path/syntax validation, and provider errors."""

from __future__ import annotations

import json

import pytest

from codesentinel_ai import (
    AiProvider,
    AiProviderConfigError,
    AiSettings,
    AiTestGenerationError,
    NoOpProvider,
    generate_grounded_test_proposal,
    validate_permitted_test_path,
)


class _StubProvider(AiProvider):
    def __init__(self, raw_json: str) -> None:
        self._raw_json = raw_json

    @property
    def provider_name(self) -> str:
        return "stub"

    @property
    def model_name(self) -> str:
        return "stub-v1"

    def generate_findings_json(self, **kwargs) -> str:
        return "{}"

    def generate_json_from_prompt(self, *, system_prompt: str, user_prompt: str) -> str:
        return self._raw_json


def test_generate_grounded_test_proposal_valid_python() -> None:
    payload = json.dumps(
        {
            "target_file_path": "app/webhook.py",
            "test_file_path": "tests/test_webhook_sig.py",
            "framework": "pytest",
            "target_behavior": "Reject unsigned webhooks",
            "rationale": "Covers missing signature branch",
            "test_code": "def test_rejects_missing_sig():\n    assert True\n",
            "source_references": ["app/webhook.py:4"],
            "limitations": [],
        }
    )
    proposal = generate_grounded_test_proposal(
        _StubProvider(payload),
        repo_url="https://github.com/acme/pay",
        commit_sha="a" * 40,
        source_files={"app/webhook.py": "def handle():\n    return True\n"},
        existing_test_paths=["tests/test_existing.py"],
        findings_summary=[],
    )
    assert proposal.test_file_path == "tests/test_webhook_sig.py"
    assert proposal.framework == "pytest"
    assert any("not yet been demonstrated" in item for item in proposal.limitations)


@pytest.mark.parametrize(
    "bad_path",
    [
        "../tests/test_escape.py",
        ".git/hooks/test_bad.py",
        "app/regular_module.py",
        "/abs/test_root.py",
    ],
)
def test_validate_permitted_test_path_rejects_unsafe_locations(bad_path: str) -> None:
    with pytest.raises(AiTestGenerationError):
        validate_permitted_test_path(bad_path)


def test_generate_test_rejects_malformed_json_and_bad_syntax() -> None:
    with pytest.raises(AiTestGenerationError):
        generate_grounded_test_proposal(
            _StubProvider("{not valid json"),
            repo_url="https://github.com/acme/pay",
            commit_sha="a" * 40,
            source_files={},
            existing_test_paths=[],
            findings_summary=[],
        )

    bad_syntax = json.dumps(
        {
            "target_file_path": "app/a.py",
            "test_file_path": "tests/test_a.py",
            "framework": "pytest",
            "target_behavior": "x",
            "rationale": "y",
            "test_code": "def broken(:\n    pass\n",
        }
    )
    with pytest.raises(AiTestGenerationError):
        generate_grounded_test_proposal(
            _StubProvider(bad_syntax),
            repo_url="https://github.com/acme/pay",
            commit_sha="a" * 40,
            source_files={},
            existing_test_paths=[],
            findings_summary=[],
        )


def test_noop_provider_refuses_test_generation() -> None:
    provider = NoOpProvider(AiSettings(_env_file=None, AI_PROVIDER="noop"))
    with pytest.raises(AiProviderConfigError):
        provider.generate_json_from_prompt(system_prompt="s", user_prompt="u")
