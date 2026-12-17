import subprocess
import sys
sys.path.insert(0, 'd:\Projects\CodeSentinel2.0\demo-fixtures\basic_pytest')
result = subprocess.run(['python', '-m', 'pytest', 'test_demo.py', '-v', '--tb=short'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0\\demo-fixtures\\basic_pytest')
print('stdout:', result.stdout)
print('stderr:', result.stderr)
print('returncode:', result.returncode)