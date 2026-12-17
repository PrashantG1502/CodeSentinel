import subprocess
import sys

# Check if uvicorn is available
result = subprocess.run([sys.executable, '-c', 'import uvicorn; print(uvicorn.__version__)'], 
                       capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
print('uvicorn check:', result.stdout, result.stderr)

# Try importing the backend
result2 = subprocess.run([sys.executable, '-c', 
    'import sys; sys.path.insert(0, "d:\\\\Projects\\\\CodeSentinel2.0\\\\backend"); from backend.app.main import create_app; print("Import OK")'], 
                       capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0')
print('Import check:', result2.stdout, result2.stderr)