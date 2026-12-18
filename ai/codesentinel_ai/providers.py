"""Provider abstraction and HTTP adapters for AI verification analysis."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx
from codesentinel_contracts import RunResultsResponse

from codesentinel_ai.config import AiSettings, validate_ai_base_url
from codesentinel_ai.evidence import GroundedContext
from codesentinel_ai.logging import register_ai_secret, sanitize_ai_text

_SAFE_GEMINI_MODEL_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


class AiProviderError(RuntimeError):
    """Base error for AI provider failures."""


class AiProviderTimeoutError(AiProviderError):
    """Raised when an AI provider call exceeds timeout."""


class AiProviderConfigError(AiProviderError):
    """Raised when provider credentials or URLs are missing/invalid."""


class AiProvider(ABC):
    """Abstract interface allowing AI providers to be swapped cleanly."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short identifier for the provider."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Configured model identifier."""

    @abstractmethod
    def generate_findings_json(
        self,
        *,
        results: RunResultsResponse,
        context: GroundedContext,
        max_findings: int,
        max_log_chars: int,
    ) -> str:
        """Return raw JSON string matching {"summary": str, "findings": [...]}."""

    def generate_json_from_prompt(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Execute a structured JSON generation request using this provider."""
        raise NotImplementedError(
            f"{type(self).__name__} does not implement generate_json_from_prompt."
        )

    def close(self) -> None:
        """Release any underlying transport resources (no-op by default)."""
        return None


def build_analysis_prompt(
    *,
    results: RunResultsResponse,
    context: GroundedContext,
    max_findings: int,
    max_log_chars: int,
) -> tuple[str, str]:
    """Build system and user prompts strictly scoped to observed run artifacts."""
    system_prompt = (
        "You are CodeSentinel AI Triage. Analyze ONLY the supplied verification run "
        "checks, findings, and log excerpts. NEVER invent file paths, line numbers, "
        "error messages, or evidence not present in the input. "
        "Return valid JSON ONLY with keys: "
        '{"summary": "<concise grounded summary>", "findings": ['
        '{"rule_id": "string", "severity": "info|low|medium|high|critical", '
        '"title": "string", "description": "string", "file_path": "relative/path", '
        '"line": integer_or_null, "column": integer_or_null, '
        '"evidence": "verbatim quote from input", "suggestion": "string", '
        '"category": "string"}]}. '
        f"Return at most {max_findings} findings. If no file-anchored failure is present, "
        'return {"summary": "...", "findings": []}.'
    )

    payload = {
        "run_id": str(results.run_id),
        "commit_sha": results.commit_sha,
        "job_status": results.job_status.value,
        "test_outcome": results.test_outcome.value,
        "summary": results.summary,
        "observed_paths": sorted(context.observed_paths),
        "checks": [c.model_dump(mode="json") for c in results.checks],
        "existing_findings": [f.model_dump(mode="json") for f in results.findings],
        "logs_excerpt": (results.logs_excerpt or "")[:max_log_chars],
    }
    return system_prompt, json.dumps(payload, separators=(",", ":"))


class OpenAICompatibleProvider(AiProvider):
    """Adapter for OpenAI-compatible chat completions APIs."""

    def __init__(
        self,
        settings: AiSettings,
        *,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._settings = settings
        self._api_key = settings.api_key.get_secret_value().strip()
        if not self._api_key:
            raise AiProviderConfigError(
                "AI_API_KEY is required when AI_PROVIDER='openai'."
            )
        register_ai_secret(self._api_key)
        try:
            self._base_url = validate_ai_base_url(settings.base_url)
        except ValueError as exc:
            raise AiProviderConfigError(str(exc)) from exc
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=settings.timeout_seconds,
            transport=transport,
        )

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._settings.model

    def close(self) -> None:
        self._client.close()

    def generate_findings_json(
        self,
        *,
        results: RunResultsResponse,
        context: GroundedContext,
        max_findings: int,
        max_log_chars: int,
    ) -> str:
        system_prompt, user_prompt = build_analysis_prompt(
            results=results,
            context=context,
            max_findings=max_findings,
            max_log_chars=max_log_chars,
        )
        return self.generate_json_from_prompt(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

    def generate_json_from_prompt(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        body: dict[str, Any] = {
            "model": self._settings.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            response = self._client.post(
                "/chat/completions",
                json=body,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.TimeoutException as exc:
            raise AiProviderTimeoutError(
                f"AI provider timed out after {self._settings.timeout_seconds}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise AiProviderError(
                sanitize_ai_text(
                    f"AI provider HTTP error: {type(exc).__name__}",
                    extra_secrets=(self._api_key,),
                )
            ) from exc

        if not response.is_success:
            raise AiProviderError(
                sanitize_ai_text(
                    f"AI provider returned HTTP {response.status_code}.",
                    extra_secrets=(self._api_key,),
                )
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("content must be a string")
            return content
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AiProviderError("Malformed OpenAI response structure.") from exc


class GeminiProvider(AiProvider):
    """Adapter for Google Gemini generateContent API using header-based API key auth."""

    def __init__(
        self,
        settings: AiSettings,
        *,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._settings = settings
        self._api_key = settings.api_key.get_secret_value().strip()
        if not self._api_key:
            raise AiProviderConfigError(
                "AI_API_KEY is required when AI_PROVIDER='gemini'."
            )
        register_ai_secret(self._api_key)
        if not _SAFE_GEMINI_MODEL_RE.match(settings.model) or ".." in settings.model:
            raise AiProviderConfigError(
                "Gemini AI_MODEL contains unsafe path characters."
            )
        try:
            base = validate_ai_base_url(settings.base_url)
        except ValueError as exc:
            raise AiProviderConfigError(str(exc)) from exc
        if base == "https://api.openai.com/v1":
            base = "https://generativelanguage.googleapis.com/v1beta"
        self._client = httpx.Client(
            base_url=base,
            timeout=settings.timeout_seconds,
            transport=transport,
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._settings.model

    def close(self) -> None:
        self._client.close()

    def generate_findings_json(
        self,
        *,
        results: RunResultsResponse,
        context: GroundedContext,
        max_findings: int,
        max_log_chars: int,
    ) -> str:
        system_prompt, user_prompt = build_analysis_prompt(
            results=results,
            context=context,
            max_findings=max_findings,
            max_log_chars=max_log_chars,
        )
        return self.generate_json_from_prompt(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )

    def generate_json_from_prompt(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        try:
            response = self._client.post(
                f"/models/{self._settings.model}:generateContent",
                json=body,
                headers={
                    "x-goog-api-key": self._api_key,
                    "Content-Type": "application/json",
                },
            )
        except httpx.TimeoutException as exc:
            raise AiProviderTimeoutError(
                f"Gemini provider timed out after {self._settings.timeout_seconds}s."
            ) from exc
        except httpx.HTTPError as exc:
            raise AiProviderError(
                sanitize_ai_text(
                    f"Gemini provider HTTP error: {type(exc).__name__}",
                    extra_secrets=(self._api_key,),
                )
            ) from exc

        if not response.is_success:
            raise AiProviderError(
                sanitize_ai_text(
                    f"Gemini provider returned HTTP {response.status_code}.",
                    extra_secrets=(self._api_key,),
                )
            )

        try:
            data = response.json()
        except (TypeError, ValueError) as exc:
            raise AiProviderError("Malformed Gemini JSON response.") from exc

        if not isinstance(data, dict):
            raise AiProviderError("Malformed Gemini response structure.")

        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise AiProviderError("Gemini response returned no candidates.")

        try:
            parts = candidates[0]["content"]["parts"]
            if not isinstance(parts, list) or not parts:
                raise AiProviderError("Gemini response candidate contained no parts.")
            text = parts[0]["text"]
            if not isinstance(text, str):
                raise ValueError("text must be a string")
            return text
        except AiProviderError:
            raise
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AiProviderError("Malformed Gemini response structure.") from exc


class NoOpProvider(AiProvider):
    """Offline/disabled provider returning no AI findings (deterministic facts only)."""

    def __init__(self, settings: AiSettings) -> None:
        self._settings = settings

    @property
    def provider_name(self) -> str:
        return "noop"

    @property
    def model_name(self) -> str:
        return "none"

    def generate_findings_json(
        self,
        *,
        results: RunResultsResponse,
        context: GroundedContext,
        max_findings: int,
        max_log_chars: int,
    ) -> str:
        return json.dumps(
            {
                "summary": (
                    f"Observed {len(context.verified_facts)} verified fact(s); "
                    "AI provider disabled (AI_PROVIDER=noop)."
                ),
                "findings": [],
            }
        )

    def generate_json_from_prompt(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        raise AiProviderConfigError(
            "AI_PROVIDER is set to 'noop'; configure Gemini or OpenAI to generate tests."
        )


def build_provider(
    settings: AiSettings,
    *,
    transport: Optional[httpx.BaseTransport] = None,
) -> AiProvider:
    """Instantiate the configured AI provider."""
    if settings.provider == "openai":
        return OpenAICompatibleProvider(settings, transport=transport)
    if settings.provider == "gemini":
        return GeminiProvider(settings, transport=transport)
    return NoOpProvider(settings)
