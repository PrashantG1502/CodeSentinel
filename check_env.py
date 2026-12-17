import subprocess
r = subprocess.run(['type', 'd:\Projects\CodeSentinel2.0\.env.local'], capture_output=True, text=True)
print('stdout:', r.stdout)
print('stderr:', r.stderr)
print('returncode:', r.returncode)