import subprocess
env = dict(__import__('os').environ)
env['PYTHONPATH'] = 'd:\\Projects\\CodeSentinel2.0\\backend'
proc = subprocess.Popen(
    ['uvicorn', 'backend.app.main:app', '--host', '0.0.0.0', '--port', '3001', '--reload'],
    cwd='d:\\Projects\\CodeSentinel2.0',
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
)
import time
time.sleep(3)
print('Process PID:', proc.pid)
print('STDOUT so far:', proc.stdout.read1(500) if proc.stdout else 'no output')
proc.terminate()