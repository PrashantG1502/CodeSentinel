#!/usr/bin/env python3
import subprocess
import os

# Read the current staged changes
result = subprocess.run(
    ['git', 'diff', '--cached', '--name-status'], 
    capture_output=True, 
    text=True, 
    cwd=r'D:\Projects\CodeSentinel2.0'
)

# Parse staged entries (format: "AM filename" or "A filename" etc.)
staged = []
for line in result.stdout.strip().split('\n'):
    if not line.strip():
        continue
    # Git diff --cached output: "status filepath" where status is 2 chars
    # But when piped from cached, it might differ - let's use porcelain
    parts = line.split(' ', 1)
    if len(parts) == 2:
        status, filepath = parts
        staged.append((status, filepath))

# Allowlisted Member 1 files
allowlist = set([
    'backend/alembic/versions/20261216_0005_github_connections.py',
    'backend/app/api/v1/auth.py',
    'backend/app/api/v1/github.py',
    'backend/app/api/v1/runner.py',
    'backend/app/api/v1/runs.py',
    'backend/app/core/config.py',
    'backend/app/core/security.py',
    'backend/app/db/models.py',
    'backend/app/main.py',
    'backend/app/schemas/__init__.py',
    'backend/app/services/github_service.py',
    'backend/app/services/runner_service.py',
    'backend/app/services/runs_service.py',
    'backend/pyproject.toml',
    'backend/tests/conftest.py',
    'backend/tests/test_github_integration.py',
    'runner/codesentinel_runner/api_client.py',
    'runner/codesentinel_runner/logging.py',
    'runner/codesentinel_runner/worker.py',
    'runner/codesentinel_runner/workspace.py',
    'runner/tests/test_github_source_auth.py',
    'backend/tests/test_github_source_auth.py',
])

# Files currently staged that are NOT in allowlist
staged_not_allowlist = []
for status, filepath in staged:
    # Normalize path separators
    norm_path = filepath.replace('\\', '/')
    if norm_path not in allowlist:
        staged_not_allowlist.append((status, norm_path))

print("=" * 60)
print("STAGED FILES NOT IN ALLOWLIST (need unstaging):")
print("=" * 60)
for status, filepath in staged_not_allowlist:
    print(f"  {status}  {filepath}")

print(f"\nTotal NOT in allowlist: {len(staged_not_allowlist)}")

# Files in allowlist that are NOT staged
staged_paths = set()
for status, filepath in staged:
    norm_path = filepath.replace('\\', '/')
    staged_paths.add(norm_path)

missing_from_staged = allowlist - staged_paths
print(f"\nAllowlisted files MISSING from staging:")
for f in sorted(missing_from_staged):
    print(f"  {f}")

# Also check for the suspicious entries from the status output
print(f"\nStaged paths total: {len(staged_paths)}")
print(f"Allowlist total: {len(allowlist)}")

# Check specific concerning entries
concerning = [f for f in staged_paths if f.startswith('.') or 'brain/' in f or 'frontend/' in f or 'project_readiness' in f or 'pytest_collection' in f or 'sandbox' in f or 'tatus' in f or 'tests/__init__' in f]
print(f"\nConcerning staged paths (should be unstaged):")
for f in sorted(concerning):
    print(f"  {f}")