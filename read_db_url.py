with open('d:\\Projects\\CodeSentinel2.0\\backend\\.env', 'r') as f:
    for line in f:
        if 'DATABASE_URL' in line:
            print(line.rstrip())