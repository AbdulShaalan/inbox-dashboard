"""Builds the dashboard page from the saved results."""
import sys
from datetime import datetime
from html import escape

import store
from platforms import system

STYLE = """
:root { --bg:#f6f7f9; --card:#fff; --text:#1c2024; --soft:#5d6671; --line:#e3e6ea;
  --good:#18794e; --warn:#a35200; --bad:#c62a2f; --info:#0b62c4; }
@media (prefers-color-scheme: dark) { :root { --bg:#15181c; --card:#1e2227; --text:#eceef0;
  --soft:#9ba4ae; --line:#30363d; --good:#4cc38a; --warn:#ffb057; --bad:#ff8589; --info:#74b3ff; } }
* { box-sizing:border-box }
body { margin:0; background:var(--bg); color:var(--text); font:15px/1.5 "Segoe UI",-apple-system,sans-serif }
main { max-width:1060px; margin:0 auto; padding:32px 20px 60px }
h1 { font-size:24px; margin:0 } h2 { font-size:17px; margin:0 0 4px }
.soft { color:var(--soft) } .error { color:var(--bad) }
section { background:var(--card); border:1px solid var(--line); border-radius:10px;
  padding:18px 20px; margin-top:18px }
.item { padding:12px 0; border-top:1px solid var(--line) }
.item:first-of-type { border-top:0 }
.head { display:flex; gap:12px; justify-content:space-between; align-items:baseline }
.head b, td { overflow-wrap:anywhere } .head span { white-space:nowrap }
.scroll { overflow-x:auto }
table { width:100%; border-collapse:collapse }
th { text-align:left; font-weight:600; color:var(--soft); font-size:13px }
th, td { padding:9px 14px 9px 0; border-top:1px solid var(--line); vertical-align:top }
tr:first-child th { border-top:0 }
.status { font-weight:600; white-space:nowrap }
summary { cursor:pointer; font-size:17px; font-weight:600 }
.offer { color:var(--good) } .check_sender { color:var(--bad) } .interview, .assessment { color:var(--warn) }
.applied { color:var(--info) } .no_response { color:var(--soft) } .rejected { color:var(--bad) }
"""


def full_sender(item):
    address = item.get("fromAddress", "")
    return f"{item['from']} <{address}>" if address and address != item["from"] else item["from"]


def quiet_html(state, now):
    """What was sorted as not worth showing, so mistakes can be noticed."""
    found = sorted(state["quiet"].values(), key=lambda i: i["date"], reverse=True)
    lines = "".join(f'<div class="item">{escape(i["subject"])}<div class="soft">{escape(full_sender(i))} '
                    f'&middot; {escape(store.friendly(store.parse_time(i["date"]), now))}</div></div>'
                    for i in found)
    return (f"<section><details><summary>Sorted as not important this week ({len(found)})</summary>"
            f"{lines}</details></section>")


def item_html(item, now):
    when = store.friendly(store.parse_time(item["date"]), now)
    deadline = store.deadline_of(item)
    due = ""
    if deadline and deadline >= now:
        due = f'<div class="interview">Date: {escape(store.friendly(deadline, now))}</div>'
    return (f'<div class="item"><div class="head"><b>{escape(item["summary"])}</b>'
            f'<span class="soft">{escape(when)}</span></div>'
            f'<div class="soft">{escape(full_sender(item))} &middot; {escape(item["subject"])} '
            f'&middot; {escape(item["account"])}</div>{due}</div>')


def section(title, items, empty, now):
    body = "".join(item_html(i, now) for i in items) or f'<p class="soft">{empty}</p>'
    return f"<section><h2>{title} ({len(items)})</h2>{body}</section>"


def applications_html(rows, now):
    if not rows:
        return '<section><h2>Applications (0)</h2><p class="soft">None found yet.</p></section>'
    lines = "".join(
        f'<tr><td>{escape(a["company"])}</td><td>{escape(a["role"] or "Not stated")}</td>'
        f'<td class="status {a["shown_status"]}">{store.STATUS_LABELS[a["shown_status"]]}</td>'
        f'<td>{escape(store.friendly(store.parse_time(a["last_update"]), now))}'
        f'<div class="soft">{escape(a.get("sender", ""))}</div></td></tr>'
        for a in rows)
    return (f"<section><h2>Applications ({len(rows)})</h2><div class='scroll'><table>"
            f"<tr><th>Company</th><th>Role</th><th>Status</th><th>Last update</th></tr>"
            f"{lines}</table></div></section>")


def render(state, ui, config, now):
    checked = store.parse_time(state["last_check"])
    status = f"Last checked {store.friendly(checked, now)}" if checked else "Not checked yet"
    error = ""
    if state["last_error"]:
        error = f'<p class="error">The last check failed. {escape(state["last_error"])}</p>'
    parts = [
        section("Reply needed", store.reply_needed(state, ui, now), "Nobody is waiting on you.", now),
        section("Important", store.important(state, ui, now), "Nothing important right now.", now),
        section("From professors", store.from_professors(state, ui, now), "Nothing in the last two weeks.", now),
        section("Upcoming deadlines", store.upcoming(state, ui, now), "No dates coming up.", now),
        applications_html(store.applications(state, ui, now, config["no_response_days"]), now),
        quiet_html(state, now),
    ]
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<meta http-equiv="refresh" content="300">'
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>Inbox dashboard</title><style>{STYLE}</style></head><body><main>"
            f'<h1>Inbox dashboard</h1><div class="soft">{escape(status)}</div>{error}'
            f"{''.join(parts)}</main></body></html>")


def build(state, ui, config, now):
    store.write_text(store.DASHBOARD_FILE, render(state, ui, config, now))


if __name__ == "__main__":
    build(store.load_state(), store.load_ui(), store.load_config(), datetime.now())
    if "--open" in sys.argv:
        system.open_file(store.DASHBOARD_FILE)
