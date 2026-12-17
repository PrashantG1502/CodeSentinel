"""Manual integration check against the live Gemini API.

Only runs when both `GEMINI_API_KEY` and `RUN_GEMINI_INTEGRATION=1` are set
in the environment. Never commit real API keys.

Usage:
    RUN_GEMINI_INTEGRATION=1 GEMINI_API_KEY=... python -m unittest backend/tests/manual_integration_gemini.py
"""

from __future__ import annotations

import json
import os
import unittest

from backend.failure_analysis import GeminiConfig, analyze_failure_dict


def _integration_enabled() -> bool:
    cfg = GeminiConfig.from_env()
    return cfg.is_configured and os.environ.get("RUN_GEMINI_INTEGRATION") == "1"


@unittest.skipUnless(
    _integration_enabled(),
    "Manual integration test requires GEMINI_API_KEY and RUN_GEMINI_INTEGRATION=1.",
)
class TestManualGeminiIntegration(unittest.TestCase):
    def test_live_failure_analysis(self) -> None:
        payload = {
            "run_id": "manual_smoke_1",
            "test_name": "tests/test_math.py::test_divide",
            "failure_message": "ZeroDivisionError: division by zero",
            "logs": (
                "Traceback (most recent call last):\n"
                '  File "tests/test_math.py", line 4, in test_divide\n'
                "    assert divide(10, 0) is None\n"
                '  File "src/math_utils.py", line 2, in divide\n'
                "    return a / b\n"
                "ZeroDivisionError: division by zero\n"
            ),
            "code_snippet": "def divide(a: float, b: float) -> float | None:\n    return a / b\n",
            "file_path": "src/math_utils.py",
            "language": "python",
            "exit_code": 1,
        }
        result = analyze_failure_dict(payload)
        print(json.dumps(result, indent=2))

        self.assertEqual(result["status"], "ok")
        self.assertIn(result["confidence"], ("high", "medium", "low"))
        self.assertTrue(result["observed_evidence"])
        self.assertTrue(result["limitations"])


if __name__ == "__main__":
    unittest.main()
