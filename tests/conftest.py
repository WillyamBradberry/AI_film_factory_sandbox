import os
import sys

# Ensure `app` root is on sys.path so tests can import application modules when run via pytest
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

# Optional: expose paths for convenience in pytest modules
BASE_DIR = os.path.dirname(APP_DIR)
