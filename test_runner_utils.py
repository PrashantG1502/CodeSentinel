"""Test MockApi and parse_pytest_counts from runner.py"""
import sys
sys.path.insert(0, 'd:\\Projects\\CodeSentinel2.0\\member3_runner')
from runner import MockApi, parse_pytest_counts

# Test 1: MockApi dispatch_job with valid demo_fixture + 40-char SHA
print("=" * 60)
print("Test 1: MockApi dispatch_job - valid input")
api = MockApi()
payload = {
    "code_ref": {
        "type": "demo_fixture",
        "commit_sha": "a" * 40  # valid 40-char SHA-1
    }
}
result = api.dispatch_job("test_cred", payload)
if result is not None:
    print(f"  PASS: dispatch_job returned run_id={result['run_id']}, token={result['token']}")
else:
    print("  FAIL: dispatch_job returned None")

# Test 2: MockApi dispatch_job - invalid type
print("=" * 60)
print("Test 2: MockApi dispatch_job - invalid type")
payload_invalid = {
    "code_ref": {
        "type": "invalid_type",
        "commit_sha": "a" * 40
    }
}
result = api.dispatch_job("test_cred", payload_invalid)
if result is None:
    print("  PASS: dispatch_job returned None for invalid type")
else:
    print(f"  FAIL: dispatch_job returned {result}")

# Test 3: MockApi dispatch_job - invalid SHA length
print("=" * 60)
print("Test 3: MockApi dispatch_job - invalid SHA length")
payload_bad_sha = {
    "code_ref": {
        "type": "demo_fixture",
        "commit_sha": "a" * 39  # too short
    }
}
result = api.dispatch_job("test_cred", payload_bad_sha)
if result is None:
    print("  PASS: dispatch_job returned None for invalid SHA length")
else:
    print(f"  FAIL: dispatch_job returned {result}")

# Test 4: MockApi dispatch_job - invalid SHA format (non-hex)
print("=" * 60)
print("Test 4: MockApi dispatch_job - invalid SHA format")
payload_bad_format = {
    "code_ref": {
        "type": "demo_fixture",
        "commit_sha": "g" * 40  # non-hex
    }
}
result = api.dispatch_job("test_cred", payload_bad_format)
if result is None:
    print("  PASS: dispatch_job returned None for non-hex SHA")
else:
    print(f"  FAIL: dispatch_job returned {result}")

# Test 5: callback_accepted
print("=" * 60)
print("Test 5: MockApi callback_accepted")
api2 = MockApi()
payload = {
    "code_ref": {
        "type": "demo_fixture",
        "commit_sha": "a" * 40
    }
}
job = api2.dispatch_job("cred", payload)
if job is not None:
    accepted = api2.callback_accepted(job["run_id"], job["token"])
    if accepted:
        print("  PASS: callback_accepted returns True for valid token")
    else:
        print("  FAIL: callback_accepted returned False")

# Test 6: parse_pytest_counts - success pattern
print("=" * 60)
print("Test 6: parse_pytest_counts - success pattern")
output = "3 passed, 1 failed, 2 skipped, 6 total"
result = parse_pytest_counts(output)
if result is not None:
    expected = {"run": 6, "passed": 3, "failed": 1, "skipped": 2}
    if result == expected:
        print(f"  PASS: {result}")
    else:
        print(f"  FAIL: got {result}, expected {expected}")
else:
    print("  FAIL: returned None")

# Test 7: parse_pytest_counts - failure pattern (FAILED lines)
print("=" * 60)
print("Test 7: parse_pytest_counts - failure pattern")
output = "E       FAILED test_sample\nE       FAILED test_other\n"
result = parse_pytest_counts(output)
if result is not None:
    # Fallback: counts FAILED lines
    print(f"  PASS: got {result} (fallback mode)")
else:
    print("  FAIL: returned None")

# Test 8: parse_pytest_counts - empty output
print("=" * 60)
print("Test 8: parse_pytest_counts - empty output")
result = parse_pytest_counts("")
if result is None:
    print("  PASS: returned None for empty output")
else:
    print(f"  FAIL: got {result}")

# Test 9: parse_pytest_counts - no pattern match
print("=" * 60)
print("Test 9: parse_pytest_counts - no matching pattern")
output = "some random output without the pattern"
result = parse_pytest_counts(output)
if result is None:
    print("  PASS: returned None")
else:
    print(f"  FAIL: got {result}")

print("=" * 60)
print("All MockApi and parse_pytest_counts tests complete")