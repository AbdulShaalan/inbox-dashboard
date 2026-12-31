"""macOS: Apple Mail through JavaScript for Automation, and macOS notifications."""
import fcntl
import json
import shutil
import subprocess
import sys
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import quote

from .common import run_json

SCRIPTS = Path(__file__).resolve().parent / "jxa"
RUN_OPTIONS = {}
FRAMELESS = False   # borderless Tk windows are unreliable on macOS
FONT = "Helvetica Neue"
MENU_BUTTONS = ("<Button-2>", "<Button-3>", "<Control-Button-1>")


def _command(script, job):
    return ["osascript", "-l", "JavaScript", str(SCRIPTS / script), json.dumps(job)]


def read_mail(since, until, body_chars):
    form = "%Y-%m-%dT%H:%M:%S"
    job = {"since": since.strftime(form), "until": until.strftime(form), "bodyChars": body_chars}
    result = run_json(_command("read_mail.js", job), "Apple Mail")
    for message in result["messages"]:
        name, address = parseaddr(message.pop("sender", ""))
        message.update(fromName=name or address, fromAddress=address)
    return result


def move_mail(action, folder, items):
    job = {"action": action, "folder": folder, "items": items}
    return run_json(_command("move_mail.js", job), "Apple Mail", timeout=600)


def open_mail(entry_id, store_id):
    # Apple Mail opens message: links by their Message-ID.
    link = "message://" + quote(f"<{entry_id.strip('<>')}>", safe="")
    return subprocess.run(["open", link], capture_output=True, timeout=90).returncode == 0


def notify(title, body, link):
    script = "on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run"
    subprocess.run(["osascript", "-e", script, title, body], capture_output=True, timeout=90)


def open_file(path):
    subprocess.run(["open", str(path)], timeout=90)


def lock(file):
    """Holds the lock until the file is closed. Returns False if another process has it."""
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def find_claude():
    # Programs started at login do not get the PATH your terminal has.
    for path in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"),
                 Path("/usr/local/bin/claude")):
        if path.exists():
            return str(path)
    return shutil.which("claude")


def console_python():
    return sys.executable


def prepare_display():
    pass


def ui_scale(root):
    return 1.0


def desktop_bounds(root):
    return [0, 0, root.winfo_screenwidth(), root.winfo_screenheight()]


def wheel_steps(delta):
    return -1 if delta > 0 else 1
