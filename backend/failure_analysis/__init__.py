"""Member 4: Gemini-powered failure analysis and patch proposal module."""

from .config import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_MAX_OUTPUT_TOKENS,
    GeminiConfig,
    normalize_model_name,
    validate_base_url,
)
from .run_adapter import (
    InsufficientDiagnosticEvidenceError,
    RunAdapterError,
    RunIneligibleError,
    build_failure_analysis_request,
)
from .sanitizer import ContextBounds
from .schemas import (
    AnalysisError,
    AnalysisMeta,
    ConfidenceLevel,
    EvidenceItem,
    FailureAnalysisRequest,
    FailureAnalysisResponse,
    RequestValidationError,
    SuggestedFix,
    validate_relative_patch_path,
)
from .service import (
    FailureAnalysisService,
    analyze_failure,
    analyze_failure_dict,
)

__all__ = [
    "AnalysisError",
    "AnalysisMeta",
    "ConfidenceLevel",
    "ContextBounds",
    "DEFAULT_GEMINI_MODEL",
    "DEFAULT_MAX_OUTPUT_TOKENS",
    "EvidenceItem",
    "FailureAnalysisRequest",
    "FailureAnalysisResponse",
    "FailureAnalysisService",
    "GeminiConfig",
    "InsufficientDiagnosticEvidenceError",
    "RequestValidationError",
    "RunAdapterError",
    "RunIneligibleError",
    "SuggestedFix",
    "analyze_failure",
    "analyze_failure_dict",
    "build_failure_analysis_request",
    "normalize_model_name",
    "validate_base_url",
    "validate_relative_patch_path",
]
