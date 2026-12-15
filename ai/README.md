# CodeSentinel Grounded AI Analyzer (`codesentinel_ai`)

Provider-agnostic AI triage module for CodeSentinel that analyzes real `RunResultsResponse` outputs, extracts deterministic verified facts, and produces strictly grounded `codesentinel_contracts.Finding` models without fabricating errors or source locations.

---

## 1. Installation

`codesentinel-contracts` is a local monorepo dependency (not published on PyPI). Standalone installation of `codesentinel-ai` requires `codesentinel-contracts` to be available in the target environment (either pre-installed or co-installed from `../contracts`).

From `CodeSentinel/ai/`:

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -e ../contracts -e ".[dev]"
```

If dependencies are already cached offline in an existing virtual environment:

```bash
pip install --no-build-isolation --no-deps -e ../contracts -e .
```

---

## 2. Configuration (Environment Variables)

Never commit `.env` or hardcode API keys. Configure via environment variables:

| Variable | Required | Default | Description |
|---|---|---|---|
| `AI_PROVIDER` | ❌ | `noop` | `openai` \| `gemini` \| `noop` |
| `AI_API_KEY` | For `openai` / `gemini` | — | Provider API key (stored in `SecretStr`, header auth only) |
| `AI_MODEL` | ❌ | `gpt-4o-mini` (`gemini-2.0-flash` for `gemini`) | Validated model ID (`1..128` chars; Gemini disallows `/`, `:`, `..`) |
| `AI_BASE_URL` | ❌ | `https://api.openai.com/v1` (Gemini URL for `gemini`) | Validated `http`/`https` base URL (embedded credentials/queries rejected) |
| `AI_TIMEOUT_SECONDS` | ❌ | `15.0` | HTTP request timeout (`1..120`) |
| `AI_MAX_FINDINGS` | ❌ | `20` | Max findings emitted per analysis (`1..100`) |
| `AI_MAX_LOG_CHARS` | ❌ | `16000` | Max log characters forwarded in prompt (`500..65536`) |

---

## 3. Architecture & Anti-Fabrication Guarantees

1. **Deterministic Evidence Extraction (`evidence.py`):** Extracts `VerifiedFact` items, repository-relative `observed_paths` (including normalized Windows relative and `/workspace/...` paths), `observed_lines_by_path`, and per-file `file_evidence_by_path` directly from `RunResultsResponse` (`summary`, `checks`, `findings`, `logs_excerpt`). System/virtualenv paths (`/usr/...`, `.venv/...`, host-absolute paths) and path traversals are ignored.
2. **Provider Abstraction (`providers.py`):** `AiProvider` interface with `OpenAICompatibleProvider`, `GeminiProvider` (header-based `x-goog-api-key` auth, never in URL query strings; safe model/URL checks and blocked-candidate handling), `NoOpProvider`, and `close()` lifecycle cleanup.
3. **Strict Grounding & Sanitization (`analyzer.py`, `logging.py`):**
   - Skips AI calls on clean passing/empty runs with no failures, findings, or failed/timed-out job status—even when `logs_excerpt` is non-empty (`analysis_status="skipped"`, `findings=[]`).
   - Drops trivial evidence quotes (`< 6` chars or short alphanumeric-only tokens like `"error"`), hallucinated paths, or evidence belonging to a different file (`rejected_ungrounded_count`).
   - Only preserves `line` numbers verified in `observed_lines_by_path`.
   - Scrubs API keys, bearer tokens, URL credentials, bounded registered secrets, and CRLF/control characters from `diagnostic_note`, `summary`, and all `Finding` text fields, enforcing a `2000`-character cap on `AiAnalysisReport.summary`.
   - Separates verified facts (`VerifiedFact` list + `"Verified fact: ..."` in `Finding.message` + verbatim `Finding.snippet`) from AI guidance (`"[AI Suggestion] ..."` in `Finding.suggestion` and `"[AI Summary] ..."` in `AiAnalysisReport.summary`).
4. **Failure Isolation:** Missing keys, timeouts, malformed JSON, empty/blocked Gemini responses, HTTP errors, and unexpected provider runtime errors return `analysis_status="degraded"` with `verified_facts` preserved, `findings=[]`, and internally owned HTTP clients closed cleanly, never altering `job_status` or `test_outcome`.

---

## 4. Usage

```python
from codesentinel_contracts import RunResultsResponse
from codesentinel_ai import AiSettings, ResultsAnalyzer

results = RunResultsResponse.model_validate_json(raw_results_json)
analyzer = ResultsAnalyzer(AiSettings())
report = analyzer.analyze(results)
```

Run tests:

```bash
cd CodeSentinel/ai
pytest -v
```

---

## 5. Known Schema & Integration Limitations

- **Required `Finding.file_path` (`codesentinel_contracts`):** `Finding` requires a non-empty repository-relative `file_path` and uses `extra="forbid"`. Project-wide errors that do not mention a repository file path in logs/checks cannot be represented as a `Finding` without fabricating a path, so they are surfaced in `AiAnalysisReport.verified_facts` and `summary` instead.
- **No dedicated `evidence` or `provenance` fields on `Finding`:** `Finding` does not define separate `evidence` or `is_ai_generated` fields; verified verbatim evidence is placed in `Finding.snippet` / `Finding.message` (`"Verified fact: ..."`), and AI remediation is placed in `Finding.suggestion` (`"[AI Suggestion] ..."`).
- **Backend / Standalone boundary:** `codesentinel_ai` provides `ResultsAnalyzer` and typed models (`AiSettings`, `AiAnalysisReport`, `VerifiedFact`) ready for backend background-job integration; unit tests verify HTTP transports via `httpx.MockTransport` when live provider API keys are not supplied.
