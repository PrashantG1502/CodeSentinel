#!/usr/bin/env python3
import subprocess
import os

# Read the current git status
result = subprocess.run(
    ['git', 'status', '--porcelain'], 
    capture_output=True, 
    text=True, 
    cwd=r'D:\Projects\CodeSentinel2.0'
)
lines = result.stdout.strip().split('\n')

# Parse staged files
staged = []
for line in lines:
    if not line.strip():
        continue
    status = line[:2]
    filepath = line[3:]
    if len(status) == 2 and status[0] in 'AM':
        staged.append(filepath)

# Frontend and audit files to unstage
frontend_audit_patterns = [
    'frontend/src/',
    'brain/',
    'project_readiness_audit.md',
    'pytest_collection_errors.txt',
    'pytest_collection_errors2.txt',
    'pytest_full_result.txt',
]

# Filter to keep only backend files
backend_only = []
for f in staged:
    skip = False
    for pattern in frontend_audit_patterns:
        if pattern in f:
            skip = True
            break
    if not skip:
        backend_only.append(f)

print("Files to keep (backend only):")
for f in backend_only:
    print(f"  {f}")

print(f"\nTotal: {len(backend_only)} files")

# Create a script to unstage these files
unstage_cmds = []
for f in backend_only:
    # Convert path separators
    unix_path = f.replace('\\', '/')
    unstage_cmds.append(f'git restore --staged "{unix_path}"')

print("\nUnstage commands:")
for cmd in unstage_cmds[:5]:
    print(f"  {cmd}")
if len(unstage_cmds) > 5:
    print(f"  ... and {len(unstage_cmds) - 5} more")