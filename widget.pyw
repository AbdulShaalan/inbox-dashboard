"""The desktop widget. It also runs the checks and shows the notifications."""
import json
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox

import clear
import dashboard
import store
from platforms import system

TICK_MS = 5000
WIDTH = 340
MAX_ATTENTION, MAX_APPLICATIONS = 5, 8

BG, HOVER, TEXT, SOFT, LINE = "#1e2227", "#2a3037", "#eceef0", "#9ba4ae", "#30363d"
BAD, LINK = "#ff8589", "#74b3ff"
STATUS_COLORS = {"offer": "#4cc38a", "interview": "#ffb057", "assessment": "#ffb057",
                 "applied": "#74b3ff", "no_response": SOFT, "rejected": BAD, "check_sender": BAD}


def notify(title, body):
    threading.Thread(target=system.notify, args=(title, body, store.DASHBOARD_FILE.as_uri()), daemon=True).start()


def shorten(text, length):
    return text if len(text) <= length else text[:length - 1].rstrip() + "\u2026"


class Widget:
    def __init__(self, auto_check=True):
        self.config = store.load_config()
        self.ui = store.load_ui()
        self.state = store.load_state()
        self.auto_check = auto_check
        self.process = None
        self.clearing = None
        self.started = {}      # when each script was last started automatically
        self.stamp = None
        self.drawn = None
        self.summary_pending = True
        self.summary_after = None   # wait for a check to succeed after this time

        self.root = tk.Tk()
        self.root.withdraw()   # shown by place(), once its position is known
        self.root.title("Inbox dashboard")
        self.root.overrideredirect(system.FRAMELESS)
        self.root.resizable(False, False)
        self.root.configure(bg=LINE)
        self.root.attributes("-topmost", self.config["widget_always_on_top"])
        self.scale = system.ui_scale(self.root)
        self.frame = tk.Frame(self.root, bg=BG)
        self.frame.pack(fill="both", expand=True, padx=1, pady=1)
        for button in system.MENU_BUTTONS:
            self.root.bind(button, lambda e: self.show_menu(e, None))

        now = datetime.now()
        if self.auto_check and store.check_is_due(self.state, self.config, now, at_startup=True):
            self.summary_after = now.replace(microsecond=0)
            self.may_start("check.py", now)
            self.start_check()
        self.tick()

    def px(self, value):
        return round(value * self.scale)

    # --- checks and notifications ---

    @property
    def checking(self):
        return self.process is not None

    def launch(self, script):
        log_file = (store.DATA / script).with_suffix(".log")
        with open(log_file, "w", encoding="utf-8") as log:
            return subprocess.Popen([system.console_python(), str(store.ROOT / script)],
                                    stdout=log, stderr=log, **system.RUN_OPTIONS)

    def start_check(self):
        if not self.checking:
            self.process = self.launch("check.py")

    def may_start(self, script, now):
        """Limits automatic starts, so a script that breaks at once can't loop."""
        last = self.started.get(script)
        if last and now - last < timedelta(minutes=store.RETRY_MINUTES):
            return False
        self.started[script] = now
        return True

    def start_clear_if_due(self, now):
        if self.clearing and self.clearing.poll() is None:
            return
        self.clearing = None
        if clear.is_due(clear.load_clear(), clear.load_choices(), self.state, now) \
                and self.may_start("clear.py", now):
            self.clearing = self.launch("clear.py")

    def tick(self):
        try:
            self.update()
        finally:
            self.root.after(TICK_MS, self.tick)

    def update(self):
        now = datetime.now()
        if self.checking and self.process.poll() is not None:
            self.process = None
        stamp = store.STATE_FILE.stat().st_mtime if store.STATE_FILE.exists() else None
        if stamp != self.stamp:
            self.state = store.load_state()
            self.stamp = stamp
        if not self.checking:
            if self.auto_check and store.check_is_due(self.state, self.config, now) \
                    and self.may_start("check.py", now):
                self.start_check()
            else:
                self.send_notifications(now)
                if self.auto_check:
                    self.start_clear_if_due(now)
        self.draw(now)

    def send_notifications(self, now):
        changed = False
        checked = store.parse_time(self.state["last_check"])
        if self.summary_pending and (not self.summary_after or checked and checked >= self.summary_after):
            self.summary_pending = False
            found = store.startup_summary(self.state, self.ui, now)
            self.ui["last_summary"] = now.isoformat(timespec="seconds")
            changed = True
            jobs = [i for i in found if i.get("application_id")]
            professors = [i for i in found if not i.get("application_id")]
            for title, items in (("Job applications", jobs), ("From professors", professors)):
                if items:
                    self.notify_items(f"{title}: {len(items)} new", [f"{i['from']}: {i['summary']}" if title == "Job applications"
                                                else f"{store.sender_text(i)}: {i['summary']}" for i in items])
        alerts = store.pending_alerts(self.state, self.ui, now)
        if alerts:
            for keys, _, _ in alerts:
                self.ui["alerted"].update(dict.fromkeys(keys, now.isoformat(timespec="seconds")))
            changed = True
            if len(alerts) == 1:
                _, reason, item = alerts[0]
                self.notify_items(f"{reason}: {shorten(store.sender_text(item), 50)}", [item["summary"]])
            else:
                self.notify_items(f"{len(alerts)} things need attention",
                                  [f"{reason}: {item['summary']}" for _, reason, item in alerts])
        if changed:
            store.save_ui(self.ui)

    def notify_items(self, title, lines):
        body = "\n".join(shorten(line, 90) for line in lines[:3])
        if len(lines) > 3:
            body += f"\nand {len(lines) - 3} more"
        notify(title, body)

    # --- actions ---

    def open_mail(self, row):
        if not row or not row.get("entryId"):
            return

        def work():
            if not system.open_mail(row["entryId"], row["storeId"]):
                self.root.after(0, lambda: messagebox.showinfo(
                    "Inbox dashboard", "This email could not be opened. It may have been moved or deleted."))
        threading.Thread(target=work, daemon=True).start()

    def mark_done(self, row):
        self.ui["done"][row["id"]] = datetime.now().isoformat(timespec="seconds")
        store.save_ui(self.ui)
        self.update()

    def open_dashboard(self):
        system.open_file(store.DASHBOARD_FILE)

    def open_review(self):
        subprocess.Popen([sys.executable, str(store.ROOT / "review.pyw")])

    def show_menu(self, event, row):
        menu = tk.Menu(self.root, tearoff=0)
        if row:
            menu.add_command(label="Open email", command=lambda: self.open_mail(row))
            menu.add_command(label="Mark done", command=lambda: self.mark_done(row))
            menu.add_separator()
        menu.add_command(label="Check now", command=self.check_now,
                         state="disabled" if self.checking else "normal")
        menu.add_command(label="Open dashboard", command=self.open_dashboard)
        menu.add_command(label="Clear out promotions\u2026", command=self.open_review)
        menu.add_separator()
        menu.add_command(label="Quit", command=self.root.destroy)
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def check_now(self):
        self.start_check()
        self.update()

    # --- drawing ---

    def draw(self, now):
        attention = store.attention(self.state, self.ui, now)
        apps = store.applications(self.state, self.ui, now, self.config["no_response_days"])
        checked = store.parse_time(self.state["last_check"])
        if self.checking:
            status = "Checking\u2026"
        elif checked:
            status = "Checked " + store.friendly(checked, now)
        else:
            status = "Not checked yet"
        error = None if self.checking else self.state["last_error"]

        snapshot = json.dumps([attention, apps, status, error, now.strftime("%Y-%m-%d %H")])
        if snapshot == self.drawn:
            return   # nothing changed, so avoid flicker
        dashboard.build(self.state, self.ui, self.config, now)

        for child in self.frame.winfo_children():
            child.destroy()
        header = tk.Frame(self.frame, bg=BG, cursor="fleur")
        header.pack(fill="x", padx=self.px(14), pady=(self.px(10), self.px(4)))
        title = self.label(header, "Inbox", 12, bold=True)
        title.pack(side="left")
        note = self.label(header, status, 9, SOFT)
        note.pack(side="right")
        for part in (header, title, note):
            part.bind("<Button-1>", self.drag_start)
            part.bind("<B1-Motion>", self.drag)
            part.bind("<ButtonRelease-1>", self.drag_end)
        if error:
            self.label(self.frame, "Last check failed. " + error, 9, BAD, wrap=WIDTH - 28).pack(
                fill="x", padx=self.px(14), pady=(0, self.px(4)))

        self.heading("Needs attention", len(attention))
        for item in attention[:MAX_ATTENTION]:
            deadline = store.deadline_of(item)
            detail = shorten(store.sender_text(item), 34)
            if deadline and deadline >= now:
                detail += " \u00b7 " + store.friendly(deadline, now)
            elif item["needs_reply"]:
                detail += " \u00b7 reply needed"
            self.row(item, shorten(item["summary"], 110), detail)
        self.footer(attention, MAX_ATTENTION, "Nothing right now")

        self.heading("Job applications", len(apps))
        for app in apps[:MAX_APPLICATIONS]:
            self.row(app, shorten(app["company"], 26), shorten(app["role"] or "Role not stated", 44),
                     store.STATUS_LABELS[app["shown_status"]], STATUS_COLORS[app["shown_status"]])
        self.footer(apps, MAX_APPLICATIONS, "None found yet")
        tk.Frame(self.frame, bg=LINE, height=1).pack(fill="x", pady=(self.px(6), 0))
        links = tk.Frame(self.frame, bg=BG)
        links.pack(fill="x", padx=self.px(14), pady=self.px(8))
        for side, text, action in (("left", "Clear out promotions", self.open_review),
                                   ("right", "Open dashboard", self.open_dashboard)):
            link = self.label(links, text, 9, LINK)
            link.configure(cursor="hand2")
            link.pack(side=side)
            link.bind("<Button-1>", lambda e, run=action: run())
        self.place()
        self.drawn = snapshot

    def label(self, parent, text, size, color=TEXT, bold=False, wrap=None):
        return tk.Label(parent, text=text, bg=BG, fg=color, anchor="w", justify="left",
                        font=(system.FONT, size, "bold" if bold else "normal"),
                        wraplength=self.px(wrap) if wrap else 0)

    def heading(self, text, count):
        tk.Frame(self.frame, bg=LINE, height=1).pack(fill="x", pady=(self.px(6), 0))
        self.label(self.frame, f"{text} ({count})", 9, SOFT, bold=True).pack(
            fill="x", padx=self.px(14), pady=(self.px(8), self.px(2)))

    def footer(self, rows, limit, empty):
        text = empty if not rows else f"{len(rows) - limit} more in the dashboard" if len(rows) > limit else None
        if text:
            self.label(self.frame, text, 9, SOFT).pack(fill="x", padx=self.px(14), pady=self.px(3))

    def row(self, data, title, detail, status=None, color=None):
        box = tk.Frame(self.frame, bg=BG, cursor="hand2")
        box.pack(fill="x")
        inner = tk.Frame(box, bg=BG)
        inner.pack(fill="x", padx=self.px(14), pady=self.px(4))
        parts = [box, inner]
        if status:
            right = self.label(inner, status, 9, color, bold=True)
            right.pack(side="right", anchor="n")
            parts.append(right)
        for text, size, shade in ((title, 10, TEXT), (detail, 9, SOFT)):
            line = self.label(inner, text, size, shade, wrap=WIDTH - (120 if status else 28))
            line.pack(fill="x")
            parts.append(line)

        def paint(background):
            for part in parts:
                part.configure(bg=background)
        box.bind("<Enter>", lambda e: paint(HOVER))
        box.bind("<Leave>", lambda e: paint(BG))
        for part in parts:
            part.bind("<Double-Button-1>", lambda e: self.open_mail(data))
            for button in system.MENU_BUTTONS:
                part.bind(button, lambda e: self.show_menu(e, data))

    # --- position ---

    def place(self):
        self.root.update_idletasks()
        width, height = self.px(WIDTH), self.frame.winfo_reqheight() + 2
        # The whole desktop, so a widget left on a second screen stays there.
        left, top, wide, high = system.desktop_bounds(self.root)
        x, y = self.ui["position"] or (self.root.winfo_screenwidth() - width - self.px(24), self.px(24))
        x = min(max(x, left), left + wide - width)
        y = min(max(y, top), max(top, top + high - height))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        if self.root.state() == "withdrawn":
            self.root.deiconify()

    def drag_start(self, event):
        self.grab = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def drag(self, event):
        self.root.geometry(f"+{event.x_root - self.grab[0]}+{event.y_root - self.grab[1]}")

    def drag_end(self, event):
        self.ui["position"] = [self.root.winfo_x(), self.root.winfo_y()]
        store.save_ui(self.ui)


def main():
    store.DATA.mkdir(parents=True, exist_ok=True)
    with open(store.DATA / "widget.lock", "w") as lock:
        if not system.lock(lock):
            return   # already on the desktop
        system.prepare_display()
        try:
            widget = Widget()
        except Exception as error:   # there is no console to show it in
            messagebox.showerror("Inbox dashboard", f"The widget could not start.\n\n{error}")
            raise
        widget.root.mainloop()


if __name__ == "__main__":
    main()
