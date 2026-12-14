"""Demo test that fails by design; fix is to remove the division by zero."""
import pytest

def test_sample():
    """Demo test that fails by design."""
    x = 1 / 0  # deliberately fails → ZeroDivisionError
    assert x > 0