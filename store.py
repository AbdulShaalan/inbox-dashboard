"""Shared data for the checker, the widget and the dashboard.

state.json is written only by check.py. ui.json (what you marked done, which
notifications were shown) is written only by the widget, so neither can
overwrite the other's changes.
"""
import json
import os
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("INBOX_DASHBOARD_DATA") or ROOT / "data")
STATE_FILE = DATA / "state.json"
UI_FILE = DATA / "ui.json"
CONFIG_FILE = ROOT / "config.json"
EXAMPLE_FILE = ROOT / "config.example.json"
DASHBOARD_FILE = DATA / "dashboard.html"

ACTIVE_STATUSES = ("applied", "assessment", "interview")
STATUS_LABELS = {
    "applied": "Applied",
    "assessment": "Assessment",
    "interview": "Interview",
    "offer": "Offer",
    "rejected": "Rejected",
    "no_response": "No response",
    "check_sender": "Check sender",
}
STATUS_ORDER = ["check_sender", "offer", "interview", "assessment", "applied", "no_response", "rejected"]

REPLY_DAYS = 30      # reply requests older than this drop off the lists
IMPORTANT_DAYS = 14  # same for other important mail without a coming deadline
RETRY_MINUTES = 30   # wait after a failed check
URGENT_ALERT_DAYS = 3
SOON_DAYS = 2              # deadlines this close show in the widget
APPLICATION_SOON_DAYS = 7  # assessments and interviews show earlier


def read_json(path, default):
    backup = path.with_suffix(".bak")
    for file in (path, backup):
        try:
            return json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            if file == path and not backup.exists():
                return default
        except ValueError:
            continue   # damaged, for example by a power cut
    raise ValueError(f"{path.name} is damaged, and so is its backup. Delete both to start again.")


def write_json(path, value):
    if path.exists():
        shutil.copyfile(path, path.with_suffix(".bak"))
    write_text(path, json.dumps(value, indent=1, ensure_ascii=False))


def write_text(path, text):
    """Replaces a file in one step, so nobody ever reads half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    for attempt in range(10):
        try:
            os.replace(temp, path)
            return
        except PermissionError:  # another process is reading it right now
            if attempt == 9:
                raise
            time.sleep(0.1)


def load_config():
    """Your settings, with the example's values for anything you left out."""
    config = json.loads(EXAMPLE_FILE.read_text(encoding="utf-8"))
    if CONFIG_FILE.exists():
        # Notepad may add a byte-order mark, which utf-8-sig accepts.
        config.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))
    return config


def empty_state():
    return {"last_check": None, "last_attempt": None, "last_error": None,
            "failed_batch": None, "items": {}, "applications": {}, "seen": {}, "quiet": {}}


def load_state():
    return {**empty_state(), **read_json(STATE_FILE, {})}


def save_state(state):
    write_json(STATE_FILE, state)


def load_ui():
    return {"done": {}, "alerted": {}, "last_summary": None, "position": None,
            **read_json(UI_FILE, {})}


def save_ui(ui):
    write_json(UI_FILE, ui)


def parse_time(text):
    return datetime.fromisoformat(text) if text else None


def deadline_of(item):
    """A date with no time counts until the end of that day."""
    text = item.get("deadline")
    if not text:
        return None
    if len(text) == 10:
        text += "T23:59:00"
    return datetime.fromisoformat(text)


def sender_text(item):
    """The name with its domain, because anyone can choose any name."""
    domain = item.get("fromAddress", "").rpartition("@")[2]
    return f"{item['from']} ({domain})" if domain and domain not in item["from"] else item["from"]


# --- what to show -----------------------------------------------------------

def _open_items(state, ui):
    return [i for k, i in state["items"].items()
            if k not in ui["done"] and not i.get("replied")]


def _newest_first(items):
    return sorted(items, key=lambda i: i["date"], reverse=True)


def _matters(item):
    """Whether its date is worth showing. Terms-of-service dates, for example, are not."""
    return bool(item["important"] or item["urgent"] or item["needs_reply"]
                or item["from_professor"] or item.get("application_id"))


def reply_needed(state, ui, now):
    oldest = now - timedelta(days=REPLY_DAYS)
    return _newest_first(i for i in _open_items(state, ui)
                         if i["needs_reply"] and parse_time(i["date"]) >= oldest)


def important(state, ui, now):
    oldest = now - timedelta(days=IMPORTANT_DAYS)
    found = []
    for item in _open_items(state, ui):
        if item["needs_reply"] or not (item["important"] or item["urgent"]):
            continue
        deadline = deadline_of(item)
        if deadline:
            keep = deadline >= now
        else:
            keep = parse_time(item["date"]) >= oldest
        if keep:
            found.append(item)
    return _newest_first(found)


def from_professors(state, ui, now):
    oldest = now - timedelta(days=IMPORTANT_DAYS)
    return _newest_first(i for i in _open_items(state, ui)
                         if i["from_professor"] and parse_time(i["date"]) >= oldest)


def upcoming(state, ui, now):
    # Replying to an invitation does not remove its date.
    found = [i for k, i in state["items"].items()
             if k not in ui["done"] and _matters(i) and deadline_of(i) and deadline_of(i) >= now]
    return sorted(found, key=deadline_of)


def attention(state, ui, now):
    """The widget's short list: urgent, due soon, or awaiting a reply."""
    chosen = {}
    for item in upcoming(state, ui, now):
        days = APPLICATION_SOON_DAYS if item.get("application_id") else SOON_DAYS
        if deadline_of(item) <= now + timedelta(days=days):
            chosen[item["id"]] = item
    for item in important(state, ui, now):
        if item["urgent"]:
            chosen.setdefault(item["id"], item)
    for item in reply_needed(state, ui, now):
        chosen.setdefault(item["id"], item)
    return list(chosen.values())


def applications(state, ui, now, no_response_days):
    rows = []
    for key, app in state["applications"].items():
        if key in ui["done"]:
            continue
        status = app["status"]
        silent = now - parse_time(app["last_update"]) > timedelta(days=no_response_days)
        if status in ACTIVE_STATUSES and silent:
            status = "no_response"
        if status == "offer" and app.get("new_sender"):
            status = "check_sender"   # fake offers are a common scam
        rows.append({**app, "shown_status": status})
    rows.sort(key=lambda a: a["last_update"], reverse=True)
    rows.sort(key=lambda a: STATUS_ORDER.index(a["shown_status"]))
    return rows


# --- when to check and what to notify ---------------------------------------

def latest_slot(now, check_times):
    slots = []
    for day in (now, now - timedelta(days=1)):
        for text in check_times:
            hour, minute = map(int, text.split(":"))
            slots.append(day.replace(hour=hour, minute=minute, second=0, microsecond=0))
    return max(s for s in slots if s <= now)


def check_is_due(state, config, now, at_startup=False):
    last = parse_time(state["last_check"])
    attempt = parse_time(state["last_attempt"])
    if not at_startup and attempt and now - attempt < timedelta(minutes=RETRY_MINUTES):
        return False
    if last is None:
        return True
    if at_startup:
        limit = timedelta(minutes=config["startup_check_if_older_than_minutes"])
        return now - last > limit
    return last < latest_slot(now, config["check_times"])


def pending_alerts(state, ui, now):
    """Items to notify about now, as (keys to remember, reason, item)."""
    alerts = []
    tomorrow = now + timedelta(hours=24)
    for item_id, item in state["items"].items():
        if item_id in ui["done"]:
            continue
        keys, reason = [], None
        urgent_key, deadline_key = f"urgent:{item_id}", f"deadline:{item_id}"
        recent = now - parse_time(item["date"]) <= timedelta(days=URGENT_ALERT_DAYS)
        if item["urgent"] and recent and not item.get("replied") and urgent_key not in ui["alerted"]:
            keys.append(urgent_key)
            reason = "Urgent"
        deadline = deadline_of(item)
        if deadline and _matters(item) and now <= deadline <= tomorrow and deadline_key not in ui["alerted"]:
            keys.append(deadline_key)
            reason = "Due " + friendly(deadline, now)
        if keys:
            alerts.append((keys, reason, item))
    return alerts


def startup_summary(state, ui, now):
    """New mail about applications or from professors since the last summary."""
    since = parse_time(ui["last_summary"]) or now - timedelta(days=1)
    found = [i for k, i in state["items"].items()
             if k not in ui["done"] and (i.get("application_id") or i["from_professor"])
             and parse_time(i["found_at"]) > since
             and parse_time(i["date"]) > since - timedelta(days=2)]
    return _newest_first(found)


def friendly(when, now):
    days = (when.date() - now.date()).days
    all_day = (when.hour, when.minute) == (23, 59)
    clock = "" if all_day else " " + when.strftime("%I:%M %p").lstrip("0")
    if days == 0:
        return "today" + clock
    if days == 1:
        return "tomorrow" + clock
    if days == -1:
        return "yesterday" + clock
    text = f"{when:%b} {when.day}"
    if when.year != now.year:
        text += f", {when.year}"
    return text + clock
