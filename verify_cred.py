import subprocess
# Set RUNNER_CREDENTIAL and verify it's non-empty
env = dict(__import__('os').environ)
env["RUNNER_CREDENTIAL"] = "runner-test-cred-12345"

# Verify the runner can read it
import importlib.util
spec = importlib.util.spec_from_file_location("runner", "d:\\Projects\\CodeSentinel2.0\\member3_runner\\runner.py")
# Just verify the env var is set and non-empty
print("RUNNER_CREDENTIAL =", env["RUNNER_CREDENTIAL"])
print("Length > 0:", len(env["RUNNER_CREDENTIAL"]) > 0)
print("Bearer header would be: Bearer " + env["RUNNER_CREDENTIAL"])