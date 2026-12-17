with open('d:\\Projects\\CodeSentinel2.0\\backend\\.env', 'r') as f:
    content = f.read()
# Only print the DATABASE_URL line, redacted
for line in content.splitlines():
    if 'DATABASE_URL' in line:
        print(line)