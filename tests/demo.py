"""Shows the widget with made-up data, kept apart from your real results.

    python tests/demo.py [seconds]     close it from its right-click menu
"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["INBOX_DASHBOARD_DATA"] = tempfile.mkdtemp(prefix="inbox-dashboard-demo-")
import store
from platforms import system

now = datetime.now()


def at(**ago):
    return (now - timedelta(**ago)).isoformat(timespec="seconds")


def item(key, sender, subject, summary, **flags):
    return {"id": key, "account": "demo@example.com", "from": sender, "fromAddress": "", "subject": subject,
            "summary": summary, "date": at(hours=2), "found_at": at(minutes=1), "conversationId": key,
            "entryId": "", "storeId": "", "needs_reply": False, "important": True, "urgent": False,
            "from_professor": False, "deadline": None, "application_id": None, "replied": False, **flags}


def app(key, company, role, status, days):
    return {"id": key, "company": company, "role": role, "status": status,
            "first_seen": at(days=days), "last_update": at(days=days)}


items = [
    item("1", "Dana Lee", "Interview availability", "Northwind wants times for your interview; reply by tomorrow.",
         needs_reply=True, urgent=True, application_id="a1",
         deadline=(now + timedelta(hours=20)).isoformat(timespec="minutes")),
    item("2", "Maria Chen", "ABC 101 topic", "Professor Chen asks for a narrower project topic before Monday's class.",
         needs_reply=True, from_professor=True),
    item("3", "Bursar's Office", "Balance due", "Your spring tuition balance is due in five days.",
         deadline=(now + timedelta(days=5)).strftime("%Y-%m-%d")),
    item("4", "<script>alert(1)</script>", "<b>Escaping test</b>", "Tags such as <img src=x> must show as plain text."),
]
apps = [app("a1", "Northwind", "Data Analyst Intern", "interview", 0),
        app("a2", "Contoso", "IT Support Assistant", "assessment", 4),
        app("a3", "Tailspin Toys", "Business Analyst", "applied", 9),
        app("a4", "Fabrikam", "Software Engineer", "rejected", 6),
        app("a5", "Adventure Works With A Very Long Company Name", "", "applied", 45)]
store.save_state({**store.empty_state(), "last_check": at(minutes=5), "last_attempt": at(minutes=5),
                  "last_error": "Example of a failed check." if "--error" in sys.argv else None,
                  "items": {i["id"]: i for i in items}, "applications": {a["id"]: a for a in apps}})

loader = importlib.machinery.SourceFileLoader("widget", str(ROOT / "widget.pyw"))
widget = importlib.util.module_from_spec(importlib.util.spec_from_loader("widget", loader))
loader.exec_module(widget)
if "--quiet" in sys.argv:
    widget.notify = lambda title, body: print("NOTIFY", title, "|", body)

system.prepare_display()
demo = widget.Widget(auto_check=False)
demo.root.attributes("-topmost", True)
seconds = next((int(a) for a in sys.argv[1:] if a.isdigit()), None)
if seconds:
    demo.root.after(seconds * 1000, demo.root.destroy)
demo.root.update()
r = demo.root
print(json.dumps([r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()]), flush=True)
r.mainloop()
