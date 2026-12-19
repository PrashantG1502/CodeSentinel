"""Minimal stdlib HTTP client for the Gemini generateContent REST API."""

from __future__ import annotations

import http.client
import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Mapping

from .config import GeminiConfig, normalize_model_name, validate_base_url
from .prompting import GEMINI_RESPONSE_SCHEMA, SYSTEM_INSTRUCTION
from .sanitizer import redact_secrets

_BLOCKED_FINISH_REASONS = frozenset(
    {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "LANGUAGE"}
)


class GeminiClientError(Exception):
    """Base error raised by GeminiClient."""


class GeminiMissingKeyError(GeminiClientError):
    """Raised when GEMINI_API_KEY is missing or a placeholder."""


class GeminiQuotaError(GeminiClientError):
    """Raised when Gemini rejects the request due to quota or rate limits."""


class GeminiTimeoutError(GeminiClientError):
    """Raised when the Gemini request exceeds the configured timeout."""


class GeminiAuthError(GeminiClientError):
    """Raised when Gemini rejects the API key or permissions (401/403)."""


class GeminiNetworkError(GeminiClientError):
    """Raised on network/DNS/socket errors while contacting Gemini."""


class GeminiProviderError(GeminiClientError):
    """Raised on upstream HTTP 4xx/5xx, network failures, or invalid envelopes."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


TransportFn = Callable[[urllib.request.Request, float], Any]


def _default_transport(request: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(request, timeout=timeout)


def _scrub(message: str, api_key: str | None) -> str:
    extra = (api_key,) if api_key else ()
    cleaned, _ = redact_secrets(message, extra)
    return cleaned


def _extract_error_details(raw_body: str, api_key: str | None) -> tuple[str, str]:
    """Extract upstream error status and message without leaking secrets."""
    try:
        parsed = json.loads(raw_body)
        err = parsed.get("error", {}) if isinstance(parsed, dict) else {}
        status = str(err.get("status", "")).strip()
        msg = str(err.get("message", "")).strip() or raw_body[:300]
        return status, _scrub(msg, api_key)
    except (ValueError, TypeError):
        return "", _scrub(raw_body[:300], api_key)


class GeminiClient:
    """Thin wrapper over Gemini's `generateContent` HTTP endpoint."""

    def __init__(
        self,
        config: GeminiConfig,
        *,
        transport: TransportFn | None = None,
    ) -> None:
        self._config = config
        self._transport = transport or _default_transport

    def generate_analysis(self, user_prompt: str) -> str:
        """Send prompt to Gemini and return the raw model text output."""
        if not self._config.is_configured or self._config.api_key is None:
            raise GeminiMissingKeyError(
                "GEMINI_API_KEY is not configured on the backend."
            )

        api_key = self._config.api_key
        try:
            base_url = validate_base_url(self._config.base_url)
        except ValueError as exc:
            raise GeminiProviderError(str(exc), retryable=False) from None

        model_name = normalize_model_name(self._config.model)
        encoded_model = urllib.parse.quote(model_name, safe="-_.")
        url = f"{base_url}/models/{encoded_model}:generateContent"

        payload: dict[str, Any] = {
            "systemInstruction": {
                "parts": [{"text": SYSTEM_INSTRUCTION}],
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": user_prompt}],
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": self._config.max_output_tokens,
                "responseMimeType": "application/json",
                "responseSchema": GEMINI_RESPONSE_SCHEMA,
            },
        }
        body_bytes = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(
            url=url,
            data=body_bytes,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
        )

        try:
            with self._transport(request, self._config.timeout_seconds) as resp:
                raw_response = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raw_err = ""
            try:
                raw_err = exc.read().decode("utf-8", errors="replace")
            except Exception:
                raw_err = str(exc.reason)
            status_str, detail = _extract_error_details(raw_err, api_key)
            if exc.code == 429 or status_str == "RESOURCE_EXHAUSTED":
                raise GeminiQuotaError(
                    f"Gemini API quota or rate limit exceeded ({exc.code}): {detail}"
                ) from None
            if exc.code in (401, 403):
                raise GeminiAuthError(
                    f"Gemini API rejected credentials ({exc.code}): {detail}"
                ) from None
            retryable = exc.code >= 500 or exc.code == 408
            raise GeminiProviderError(
                f"Gemini API returned HTTP {exc.code}: {detail}",
                retryable=retryable,
            ) from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (TimeoutError, socket.timeout)):
                raise GeminiTimeoutError(
                    f"Gemini API request timed out after {self._config.timeout_seconds}s."
                ) from None
            raise GeminiNetworkError(
                f"Network error contacting Gemini API: {_scrub(str(exc.reason), api_key)}"
            ) from None
        except (TimeoutError, socket.timeout):
            raise GeminiTimeoutError(
                f"Gemini API request timed out after {self._config.timeout_seconds}s."
            ) from None
        except http.client.HTTPException as exc:
            raise GeminiProviderError(
                f"Gemini HTTP stream error: {_scrub(str(exc) or type(exc).__name__, api_key)}",
                retryable=True,
            ) from None
        except (ssl.SSLError, OSError) as exc:
            raise GeminiNetworkError(
                f"Network/socket error reading Gemini response: {_scrub(str(exc) or type(exc).__name__, api_key)}"
            ) from None

        return self._extract_candidate_text(raw_response, api_key)

    @staticmethod
    def _extract_candidate_text(raw_response: str, api_key: str) -> str:
        try:
            envelope: Mapping[str, Any] = json.loads(raw_response)
        except ValueError as exc:
            raise GeminiProviderError(
                f"Gemini HTTP response was not valid JSON: {exc}",
                retryable=True,
            ) from None

        if not isinstance(envelope, Mapping):
            raise GeminiProviderError(
                "Gemini HTTP response JSON must be an object.",
                retryable=True,
            )

        candidates = envelope.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            prompt_feedback = envelope.get("promptFeedback")
            detail = _scrub(str(prompt_feedback), api_key) if prompt_feedback else "no candidates"
            raise GeminiProviderError(
                f"Gemini returned no analysis candidates ({detail}).",
                retryable=False,
            )

        first = candidates[0]
        if not isinstance(first, Mapping):
            raise GeminiProviderError("Gemini candidate entry had unexpected shape.", retryable=True)

        finish_reason = first.get("finishReason")
        if finish_reason == "MAX_TOKENS":
            raise GeminiProviderError(
                "Gemini response was truncated at maxOutputTokens limit (finishReason=MAX_TOKENS).",
                retryable=True,
            )
        if isinstance(finish_reason, str) and finish_reason in _BLOCKED_FINISH_REASONS:
            raise GeminiProviderError(
                f"Gemini blocked or halted the analysis output (finishReason={finish_reason}).",
                retryable=False,
            )

        content = first.get("content")
        parts = content.get("parts") if isinstance(content, Mapping) else None
        if not isinstance(parts, list) or not parts:
            reason_label = finish_reason or "UNKNOWN"
            raise GeminiProviderError(
                f"Gemini candidate had no content parts (finishReason={reason_label}).",
                retryable=False,
            )

        if finish_reason is not None and finish_reason != "STOP":
            raise GeminiProviderError(
                f"Gemini candidate stopped with unexpected finishReason={finish_reason}.",
                retryable=False,
            )

        text_chunks = [
            part["text"]
            for part in parts
            if isinstance(part, Mapping) and isinstance(part.get("text"), str)
        ]
        combined = "".join(text_chunks).strip()
        if not combined:
            raise GeminiProviderError("Gemini candidate text was empty.", retryable=True)
        return combined
