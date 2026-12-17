with open('d:\\Projects\\CodeSentinel2.0\\backend\\.env', 'r') as f:
    lines = f.readlines()
for line in lines:
    if 'DATABASE_URL' in line:
        print(line.rstrip())