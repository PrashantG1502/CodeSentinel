import subprocess
r = subprocess.run(['cat', 'd:\Projects\CodeSentinel2.0\.env.local'], capture_output=True, text=True)
open('env_local.txt', 'w').write(r.stdout)
print('stdout:', r.stdout[:500])
print('stderr:', r.stderr[:200])
print('returncode:', r.returncode)