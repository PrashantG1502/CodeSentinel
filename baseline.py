import subprocess
r = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd=r'd:\Projects\CodeSentinel2.0')
print('stdout:', r.stdout)
print('returncode:', r.returncode)