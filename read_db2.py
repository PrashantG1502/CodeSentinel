import subprocess
result = subprocess.run(['cmd', '/c', 'type', 'D:\\Projects\\CodeSentinel2.0\\backend\\.env'], capture_output=True, text=True)
lines = result.stdout.split('\n')
for line in lines:
    if 'DATABASE_URL' in line:
        print(line)
print('STDERR:', result.stderr)