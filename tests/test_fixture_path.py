"""Unit tests for CodeSentinel Verification Runner - FIXTURE PATH TEST."""

import os
import sys
import json
import re
import tempfile
import shutil

# Add the runner directory to path so we can import it
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "member3_runner"))

from runner import (
    clamp_output,
    parse_pytest_counts,
    limit_resources,
    MockApi,
    claim_and_run_job,
    callback_fail,
)


class TestFixturePathResolution:
    """Verify the demo fixture can be found at a stable location."""

    def test_fixture_exists_at_repo_root(self):
        """Fixture should exist at demo-fixtures/basic_pytest/test_demo.py relative to repo root."""
        # Determine repo root - two levels up from tests/
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        fixture_path = os.path.join(repo_root, "demo-fixtures", "basic_pytest", "test_demo.py")
        assert os.path.isfile(fixture_path), f"Fixture not found at {fixture_path}"

    def test_fixture_content(self):
        """Fixture should contain the deterministic failing test."""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        fixture_path = os.path.join(repo_root, "demo-fixtures", "basic_pytest", "test_demo.py")
        with open(fixture_path) as f:
            content = f.read()
        assert "1 / 0" in content  # confirms the deterministic fail

    def test_fixture_pytest_ini(self):
        """pytest.ini should exist in the fixture directory."""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pytest_ini = os.path.join(repo_root, "demo-fixtures", "basic_pytest", "pytest.ini")
        assert os.path.isfile(pytest_ini), f"pytest.ini not found at {pytest_ini}"

    def test_fixture_requirements(self):
        """requirements.txt should exist in the fixture directory."""
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        req_path = os.path.join(repo_root, "demo-fixtures", "basic_pytest", "requirements.txt")
        assert os.path.isfile(req_path), f"requirements.txt not found at {req_path}"