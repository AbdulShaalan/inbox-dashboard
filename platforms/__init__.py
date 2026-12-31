"""Picks the code for this computer. Everything else in the project is shared."""
import sys

if sys.platform == "win32":
    from . import windows as system
elif sys.platform == "darwin":
    from . import mac as system
else:
    raise SystemExit("Inbox dashboard runs on Windows and macOS only.")
