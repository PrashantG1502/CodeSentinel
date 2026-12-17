import subprocess
r = subprocess.run(['python', '-m', 'pytest', 'test_demo.py', '-v', '--tb=short'], capture_output=True, text=True, cwd='d:\\Projects\\CodeSentinel2.0\\demo-fixtures\\basic_pytest')
open('pytest_run_out.txt', 'w').write(r.stdout)
open('pytest_run_err.txt', 'w').write(r.stderr)
print('returncode:', r.returncode)
print('stdout:', r.stdout)
print('stderr:', r.stderr)