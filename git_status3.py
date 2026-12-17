import subprocess
r = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True, cwd=r'd:\Projects\CodeSentinel2.0')
open('status_out2.txt', 'w').write(r.stdout)
open('status_err2.txt', 'w').write(r.stderr)
print('stdout:', r.stdout[:500])
print('returncode:', r.returncode)