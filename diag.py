#!/usr/bin/env python3
import sys
import os
sys.path.insert(0, '.')
from backend.app.core.config import run_config_diagnostic
exit_code, payload = run_config_diagnostic(check_db=True)
print("EXIT CODE:", exit_code)
import json
print(json.dumps(payload, indent=2))