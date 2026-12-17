import subprocess
result = subprocess.run(
    ['cmd', '/c', 'type', 'D:\\Projects\\CodeSentinel2.0\\backend\\.env'],
    capture_output=True, text=True
)
for line in result.stdout.split('\n'):
    if 'DATABASE_URL' in line:
        print(line)