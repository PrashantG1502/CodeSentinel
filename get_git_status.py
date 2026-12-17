import subprocess
r = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd=r'd:\Projects\CodeSentinel2.0')
open('git_status_baseline.txt', 'w').write(r.stdout)
print('Done. Return code:', r.returncode)