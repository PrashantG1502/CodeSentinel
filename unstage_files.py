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

# Filter to unstage frontend and audit files
unstage_list = []
for f in staged:
    skip = False
    for pattern in frontend_audit_patterns:
        if pattern in f:
            skip = True
            break
    if skip:
        unstage_list.append(f)

print(f"Files to unstage ({len(unstage_list)}):")
for f in unstage_list:
    print(f"  {f}")

# Run unstage commands
for f in unstage_list:
    unix_path = f.replace('\\', '/')
    # Use git restore --staged
    result = subprocess.run(
        ['git', 'restore', '--staged', unix_path], 
        capture_output=True, 
        text=True, 
        cwd=r'D:\Projects\CodeSentinel2.0'
    )
    print(f"  Unstaged: {f} - returncode: {result.returncode}")
    if result.stderr:
        print(f"    stderr: {result.stderr[:100]}")

# Check remaining staged files
result2 = subprocess.run(
    ['git', 'status', '--porcelain'], 
    capture_output=True, 
    text=True, 
    cwd=r'D:\Projects\CodeSentinel2.0'
)
remaining_staged = []
for line in result2.stdout.strip().split('\n'):
    if not line.strip():
        continue
    status = line[:2]
    filepath = line[3:]
    if len(status) == 2 and status[0] in 'AM':
        remaining_staged.append(filepath)

print(f"\nRemaining staged files: {len(remaining_staged)}")
for f in remaining_staged[:30]:
    print(f"  {f}")