"""The window where you choose which senders to clear out and unsubscribe from."""
import subprocess
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tkinter import messagebox, ttk

import clear
import store
from platforms import system

SHOW_FILE = store.DATA / "review.show"
BG, TEXT, SOFT, LINE = "#ffffff", "#1c2024", "#5d6671", "#e3e6ea"


def group_senders(labels):
    """One row per sender, promotions first, then by number of emails."""
    rows = {}
    for label in sorted(labels.values(), key=lambda l: l["date"]):
        if label["kind"] == "keep":
            continue
        row = rows.setdefault(label["sender"], {"sender": label["sender"], "count": 0, "unread": 0,
                                                "promotions": 0, "url": None})
        row["count"] += 1
        row["unread"] += label["unread"]
        row["promotions"] += label["kind"] == "promotion"
        row["name"], row["subject"] = label["fromName"] or label["sender"], label["subject"]
        row["url"] = label["unsubscribeUrl"] or row["url"]   # the newest one works longest
    for row in rows.values():
        row["kind"] = "promotion" if row["promotions"] * 2 >= row["count"] else "newsletter"
    return sorted(rows.values(), key=lambda r: (r["kind"] != "promotion", -r["count"], r["name"].lower()))


def shorten(text, length):
    return text if len(text) <= length else text[:length - 1].rstrip() + "\u2026"


class Review:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Clear out promotions")
        self.root.configure(bg=BG)
        self.scale = system.ui_scale(self.root)
        self.root.geometry(f"{self.px(860)}x{self.px(680)}")
        self.rows, self.result = [], None

        self.text(self.root, "Choose what to clear out", 14, bold=True).pack(
            fill="x", padx=self.px(18), pady=(self.px(14), 0))
        self.text(self.root, f"Ticked senders move to the folder \"{clear.FOLDER}\" once a day. Nothing is "
                  "deleted. Unsubscribing tells the sender to stop, and can't be undone here.",
                  9, SOFT, wrap=820).pack(fill="x", padx=self.px(18), pady=(self.px(2), self.px(8)))

        bar = tk.Frame(self.root, bg=BG)
        bar.pack(side="bottom", fill="x", padx=self.px(18), pady=self.px(12))
        self.status = self.text(bar, "", 9, SOFT, wrap=360)
        self.status.pack(side="left")
        self.save_button = ttk.Button(bar, text="Save and clear out", command=self.save)
        self.save_button.pack(side="right")
        self.unopened_button = ttk.Button(bar, text="Tick Unsubscribe for never opened", command=self.tick_unopened)
        self.unopened_button.pack(side="right", padx=self.px(8))
        self.undo_button = ttk.Button(bar, text="Put back last clear-out", command=self.undo)
        self.undo_button.pack(side="right")

        holder = tk.Frame(self.root, bg=LINE)
        holder.pack(fill="both", expand=True, padx=self.px(18))
        self.canvas = tk.Canvas(holder, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(holder, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        self.list = tk.Frame(self.canvas, bg=BG)
        window = self.canvas.create_window(0, 0, window=self.list, anchor="nw")
        self.list.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))
        self.root.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(system.wheel_steps(e.delta), "units"))

        self.show_signal = SHOW_FILE.stat().st_mtime if SHOW_FILE.exists() else None
        self.come_forward()
        self.watch_signal()

        if clear.load_clear()["labels"]:
            self.fill()
        else:
            self.work("Reading your inbox. This can take a minute\u2026", lambda: self.run_clear("--label"))

    def px(self, value):
        return round(value * self.scale)

    def text(self, parent, text, size, color=TEXT, bold=False, wrap=None):
        return tk.Label(parent, text=text, bg=BG, fg=color, anchor="w", justify="left",
                        font=(system.FONT, size, "bold" if bold else "normal"),
                        wraplength=self.px(wrap) if wrap else 0)

    # --- staying easy to find ---

    def come_forward(self):
        """Opens on top of everything once, then behaves like any other window."""
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(500, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def watch_signal(self):
        """Comes forward when you ask for this window while it is already open."""
        signal = SHOW_FILE.stat().st_mtime if SHOW_FILE.exists() else None
        if signal != self.show_signal:
            self.show_signal = signal
            self.come_forward()
        self.root.after(500, self.watch_signal)

    # --- the list ---

    def fill(self):
        data, choices = clear.load_clear(), clear.load_choices()
        for child in self.list.winfo_children():
            child.destroy()
        self.rows = group_senders(data["labels"])
        self.list.columnconfigure(0, weight=1)
        for column, title in enumerate(("Sender and latest email", "Emails", "Opened", "Clear out", "Unsubscribe")):
            self.text(self.list, title, 9, SOFT, bold=True).grid(
                row=0, column=column, sticky="w", padx=self.px(10), pady=self.px(6))
        line, kind = 1, None
        for row in self.rows:
            if row["kind"] != kind:
                kind = row["kind"]
                title = "Promotions" if kind == "promotion" else "Newsletters and clubs (kept unless you tick them)"
                self.text(self.list, title, 11, bold=True).grid(
                    row=line, column=0, columnspan=5, sticky="w", padx=self.px(10), pady=(self.px(10), self.px(2)))
                line += 1
            box = tk.Frame(self.list, bg=BG)
            box.grid(row=line, column=0, sticky="we", padx=self.px(10), pady=self.px(4))
            name = row["name"] if row["name"] == row["sender"] else f"{row['name']}  <{row['sender']}>"
            self.text(box, shorten(name, 72), 10).pack(fill="x")
            self.text(box, shorten(row["subject"], 68), 9, SOFT).pack(fill="x")
            self.text(self.list, str(row["count"]), 10).grid(row=line, column=1, sticky="w", padx=self.px(10))
            self.text(self.list, str(row["count"] - row["unread"]), 10).grid(
                row=line, column=2, sticky="w", padx=self.px(10))
            choice = choices["senders"].get(row["sender"])
            row["clear"] = tk.BooleanVar(value=choice == "clear" or (choice is None and kind == "promotion"))
            row["unsubscribe"] = tk.BooleanVar(value=False)
            tk.Checkbutton(self.list, variable=row["clear"], bg=BG, activebackground=BG).grid(row=line, column=3)
            done = choices["unsubscribed"].get(row["sender"])
            row["can_unsubscribe"] = bool(row["url"]) and not (done and done["ok"])
            if row["can_unsubscribe"]:
                tk.Checkbutton(self.list, variable=row["unsubscribe"], bg=BG, activebackground=BG).grid(row=line, column=4)
            else:
                self.text(self.list, "Requested" if done and done["ok"] else "By hand", 9, SOFT).grid(row=line, column=4)
            line += 1
        self.undo_button.configure(state="normal" if data["last_batch"] else "disabled")
        self.status.configure(text=self.result or data["last_error"] or f"{len(self.rows)} senders")

    def tick_unopened(self):
        for row in self.rows:
            if row["can_unsubscribe"] and row["unread"] == row["count"]:
                row["unsubscribe"].set(True)

    # --- actions ---

    def save(self):
        moving = sum(r["count"] for r in self.rows if r["clear"].get())
        leaving = [r for r in self.rows if r["unsubscribe"].get()]
        question = (f"Move about {moving} emails to \"{clear.FOLDER}\" now, and do the same with new "
                    "promotions once a day?")
        if leaving:
            names = ", ".join(shorten(r["name"], 30) for r in leaving[:8])
            more = f" and {len(leaving) - 8} more" if len(leaving) > 8 else ""
            question += f"\n\nAlso unsubscribe from {len(leaving)}: {names}{more}. This can't be undone here."
        if not messagebox.askyesno("Clear out promotions", question, parent=self.root):
            return
        choices = clear.load_choices()
        choices["approved_at"] = choices["approved_at"] or datetime.now().isoformat(timespec="seconds")
        for row in self.rows:
            choices["senders"][row["sender"]] = "clear" if row["clear"].get() else "keep"
        store.write_json(clear.CHOICES_FILE, choices)
        self.work("Working\u2026", lambda: self.apply(leaving, choices))

    def apply(self, leaving, choices):
        parts = []
        if leaving:
            with ThreadPoolExecutor(4) as pool:
                results = list(pool.map(lambda r: clear.unsubscribe(r["url"]), leaving))
            now = datetime.now().isoformat(timespec="seconds")
            for row, ok in zip(leaving, results):
                choices["unsubscribed"][row["sender"]] = {"at": now, "ok": ok, "name": row["name"]}
            store.write_json(clear.CHOICES_FILE, choices)
            parts.append(f"Unsubscribe requests accepted: {sum(results)} of {len(results)}.")
            failed = [r["name"] for r, ok in zip(leaving, results) if not ok]
            if failed:
                parts.append("Not accepted: " + ", ".join(failed) + ".")
        parts.append(self.run_clear())
        return " ".join(parts)

    def undo(self):
        if messagebox.askyesno("Clear out promotions", "Put the last clear-out back in your Inbox?", parent=self.root):
            self.work("Putting emails back\u2026", lambda: self.run_clear("--undo"))

    def run_clear(self, *options):
        done = subprocess.run([system.console_python(), str(store.ROOT / "clear.py"), *options],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              **system.RUN_OPTIONS)
        lines = (done.stdout or done.stderr).strip().splitlines()
        return lines[-1][:200] if lines else "The clear-out stopped without a message."

    def work(self, message, task):
        """Runs task off the window's thread, then shows the text it returns."""
        buttons = (self.save_button, self.undo_button, self.unopened_button)
        for button in buttons:
            button.configure(state="disabled")
        self.status.configure(text=message)
        box = {}

        def job():
            try:
                box["text"] = task()
            except Exception as error:
                box["text"] = f"Something went wrong: {error}"[:200]
        thread = threading.Thread(target=job, daemon=True)
        thread.start()

        def wait():
            if thread.is_alive():
                self.root.after(200, wait)
                return
            self.result = box["text"]
            for button in buttons:
                button.configure(state="normal")
            self.fill()
        wait()


def main():
    store.DATA.mkdir(parents=True, exist_ok=True)
    with open(store.DATA / "review.lock", "w") as lock:
        if not system.lock(lock):
            SHOW_FILE.write_text(datetime.now().isoformat())   # the open window will notice
            return
        system.prepare_display()
        try:
            window = Review()
        except Exception as error:   # there is no console to show it in
            messagebox.showerror("Clear out promotions", f"This window could not open.\n\n{error}")
            raise
        window.root.mainloop()


if __name__ == "__main__":
    main()
