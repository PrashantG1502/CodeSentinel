import subprocess
r = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True, cwd=r'd:\Projects\CodeSentinel2.0')
open('git_status_final.txt', 'w').write(r.stdout)
open('git_status_err.txt', 'w').write(r.stderr)
print('stdout length:', len(r.stdout))
print('returncode:', r.returncode)