#!/usr/bin/env python3
import subprocess
import os

result = subprocess.run(
    ['git', 'diff', '--cached', '--name-status'], 
    capture_output=True, 
    text=True, 
    cwd=r'D:\Projects\CodeSentinel2.0'
)
print("STAGED FILES (git diff --cached --name-status):")
print(result.stdout)
print(f"Return code: {result.returncode}")