@echo off
cd d:\Projects\CodeSentinel2.0\backend
.venv\Scripts\python - << 'PYEOF'
import uvicorn
from app.main import create_app
app = create_app()
uvicorn.run(app, host='127.0.0.1', port=3001)
PYEOF