import subprocess
r = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True, cwd=r'd:\Projects\CodeSentinel2.0')
open('baseline_status.txt', 'w').write(r.stdout)
open('baseline_status_err.txt', 'w').write(r.stderr)
print('stdout:', r.stdout[:500])
print('returncode:', r.returncode)