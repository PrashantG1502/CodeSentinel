import subprocess
result = subprocess.run(['git', 'log', '--all', '-p', '--', 'backend/.env'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
print('stdout:', result.stdout[:3000])
print('stderr:', result.stderr[:200])
print('returncode:', result.returncode)