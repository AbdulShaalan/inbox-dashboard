"""Tests use a temporary data folder and the example settings, never your own."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["INBOX_DASHBOARD_DATA"] = tempfile.mkdtemp(prefix="inbox-dashboard-test-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
