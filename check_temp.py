#!/usr/bin/env python3
import tempfile, os
print('TEMP:', tempfile.gettempdir())
print('TMPDIR:', os.environ.get('TMPDIR'))
print('TEMP_ENV:', os.environ.get('TEMP'))
print('TMP:', os.environ.get('TMP'))