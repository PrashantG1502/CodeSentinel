import subprocess
r = subprocess.run(['git', 'status'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
open('status.txt', 'w').write(r.stdout)