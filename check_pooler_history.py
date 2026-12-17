import subprocess
result = subprocess.run(
    ['cmd', '/c', 'cd', 'D:\Projects\CodeSentinel2.0', '&&', 'git', 'log', '--all', '--oneline', '--grep', 'pooler'],
    capture_output=True, text=True
)
print('stdout:', result.stdout[:500])
print('stderr:', result.stderr[:200])