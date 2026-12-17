import subprocess
result = subprocess.run(['git', 'log', '--oneline', '--format=%h %an %s'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
print('stdout:', repr(result.stdout))
print('stderr:', repr(result.stderr))
print('returncode:', result.returncode)