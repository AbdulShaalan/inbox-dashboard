"""Windows: classic Outlook through PowerShell, and Windows notifications."""
import ctypes
import json
import msvcrt
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .common import ToolError, run_json

SCRIPTS = Path(__file__).resolve().parent / "powershell"
RUN_OPTIONS = {"creationflags": subprocess.CREATE_NO_WINDOW}
FRAMELESS = True
FONT = "Segoe UI"
MENU_BUTTONS = ("<Button-3>",)


def _command(script, *args):
    return ["powershell", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File",
            str(SCRIPTS / script), *args]


def read_mail(since, until, body_chars):
    form = "%Y-%m-%dT%H:%M:%S"
    return run_json(_command("read_mail.ps1", "-Since", since.strftime(form), "-Until", until.strftime(form),
                             "-BodyChars", str(body_chars)), "Outlook", **RUN_OPTIONS)


def move_mail(action, folder, items):
    job = {"action": action, "folder": folder, "items": items}
    return run_json(_command("move_mail.ps1"), "Outlook", json.dumps(job).encode("utf-8"), 600, **RUN_OPTIONS)


def open_mail(entry_id, store_id):
    return subprocess.run(_command("open_mail.ps1", "-EntryId", entry_id, "-StoreId", store_id),
                          capture_output=True, timeout=90, **RUN_OPTIONS).returncode == 0


def notify(title, body, link):
    note = json.dumps({"title": title, "body": body, "open": link}).encode("utf-8")
    subprocess.run(_command("notify.ps1"), input=note, capture_output=True, timeout=90, **RUN_OPTIONS)


def open_file(path):
    os.startfile(path)


def lock(file):
    """Holds the lock until the file is closed. Returns False if another process has it."""
    try:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def find_claude():
    native = Path.home() / ".local/bin/claude.exe"
    found = str(native) if native.exists() else shutil.which("claude.exe")
    if not found and shutil.which("claude"):
        # The npm version is a .cmd file, and Windows cuts long instructions passed to one.
        raise ToolError("This needs the native version of Claude Code, not the npm one. See the README.")
    return found


def console_python():
    return str(Path(sys.executable).with_name("python.exe"))


def prepare_display():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)


def ui_scale(root):
    return root.winfo_fpixels("1i") / 96


def desktop_bounds(root):
    """Left, top, width and height of all screens together."""
    return [ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79)]


def wheel_steps(delta):
    return -delta // 60
