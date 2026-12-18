"""Public exports for CodeSentinel grounded AI analyzer."""

from codesentinel_ai.analyzer import ResultsAnalyzer
from codesentinel_ai.config import AiSettings
from codesentinel_ai.evidence import GroundedContext, build_grounded_context
from codesentinel_ai.models import AiAnalysisReport, AiFindingDraft, VerifiedFact
from codesentinel_ai.providers import (
    AiProvider,
    AiProviderConfigError,
    AiProviderError,
    AiProviderTimeoutError,
    GeminiProvider,
    NoOpProvider,
    OpenAICompatibleProvider,
    build_provider,
)
from codesentinel_ai.test_generator import (
    AiTestGenerationError,
    GeneratedTestProposal,
    generate_grounded_test_proposal,
    validate_generated_test_syntax,
    validate_permitted_test_path,
)

__all__ = [
    "AiAnalysisReport",
    "AiFindingDraft",
    "AiProvider",
    "AiProviderConfigError",
    "AiProviderError",
    "AiProviderTimeoutError",
    "AiSettings",
    "AiTestGenerationError",
    "GeminiProvider",
    "GeneratedTestProposal",
    "GroundedContext",
    "NoOpProvider",
    "OpenAICompatibleProvider",
    "ResultsAnalyzer",
    "VerifiedFact",
    "build_grounded_context",
    "build_provider",
    "generate_grounded_test_proposal",
    "validate_generated_test_syntax",
    "validate_permitted_test_path",
]
