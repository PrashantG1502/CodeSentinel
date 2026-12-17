import subprocess
r = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
open('status_out.txt', 'w').write(r.stdout)
open('status_err.txt', 'w').write(r.stderr)
print('stdout:', r.stdout[:200])
print('stderr:', r.stderr[:200])
print('returncode:', r.returncode)