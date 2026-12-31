"""Opens the real windows and helper scripts on whichever computer runs the tests."""
import importlib.machinery
import importlib.util

import subprocess
import sys
import tkinter as tk
import unittest
from datetime import datetime, timedelta
from unittest import mock

from .test_check import entry, job, mail, run
from .test_clear import bulk, run as run_clear
import clear
import store
from platforms import system


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, str(store.ROOT / f"{name}.pyw"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


widget, review = load("widget"), load("review")


def labels(parent):
    found = [parent] if isinstance(parent, tk.Label) else []
    return found + [l for child in parent.winfo_children() for l in labels(child)]


def texts(parent):
    return [label.cget("text") for label in labels(parent)]


class WidgetWindow(unittest.TestCase):
    def setUp(self):
        now = datetime.now()
        self.state, _, _ = run([mail("1", fromAddress="hr@acme.test"), mail("2")], {
            "Subject 1": {**job("interview"), "important": True, "urgent": True},
            "Subject 2": entry(needs_reply=True)}, now=now)
        for item in self.state["items"].values():
            item["date"] = item["found_at"] = now.isoformat(timespec="seconds")
        self.state["last_check"] = now.isoformat(timespec="seconds")
        for file in (store.STATE_FILE, store.UI_FILE):
            for path in (file, file.with_suffix(".bak")):
                path.unlink(missing_ok=True)
        store.save_state(self.state)
        self.notes = []
        patch = mock.patch.object(widget, "notify", lambda title, body: self.notes.append(title))
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, **options):
        window = widget.Widget(**options)
        self.addCleanup(window.root.destroy)
        window.root.update()
        return window

    def test_shows_results_notifies_once_and_marks_done(self):
        window = self.open(auto_check=False)
        shown = " ".join(texts(window.root))
        for text in ("Needs attention (2)", "Job applications (1)", "Acme", "Interview"):
            self.assertIn(text, shown)
        self.assertIn("Job applications: 1 new", self.notes)
        self.assertTrue(store.DASHBOARD_FILE.exists())
        count = len(self.notes)
        window.mark_done(self.state["items"]["2"])
        self.assertIn("Needs attention (1)", " ".join(texts(window.root)))
        self.assertEqual(len(self.notes), count)

    def test_links_open_with_one_click(self):
        with mock.patch.object(widget.Widget, "open_review") as opened:
            window = self.open(auto_check=False)
            link = next(l for l in labels(window.root) if l.cget("text") == "Clear out promotions")
            link.event_generate("<Button-1>")
            window.root.update()
        self.assertEqual(opened.call_count, 1)

    def test_startup_summary_waits_for_a_check_that_works(self):
        self.state["last_check"] = (datetime.now() - timedelta(days=1)).isoformat()
        store.save_state(self.state)
        failed = mock.Mock(poll=lambda: 1)
        with mock.patch.object(widget.Widget, "launch", return_value=failed) as launch:
            window = self.open()
            window.update()
            self.assertEqual(launch.call_count, 1)   # a broken check must not loop
            self.assertFalse([n for n in self.notes if "new" in n])
            self.state["last_check"] = (datetime.now() + timedelta(seconds=2)).isoformat()
            window.state = self.state
            window.send_notifications(datetime.now())
        self.assertIn("Job applications: 1 new", self.notes)

    def test_dashboard_locked_for_a_moment_is_retried(self):
        window = self.open(auto_check=False)
        window.drawn = None
        with mock.patch.object(widget.dashboard, "build", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                window.update()
        self.assertIsNone(window.drawn)


class ReviewWindow(unittest.TestCase):
    def test_saving_records_choices_and_unsubscribes_only_ticked(self):
        data, _ = run_clear([bulk("1"), bulk("2", "newsletter", "poems@x.test")], move_mail=False)
        store.write_json(clear.CLEAR_FILE, data)
        window = review.Review()
        self.addCleanup(window.root.destroy)
        window.root.update()
        self.assertEqual([(r["sender"], r["clear"].get()) for r in window.rows],
                         [("news@shop.test", True), ("poems@x.test", False)])
        window.rows[0]["unsubscribe"].set(True)
        with mock.patch.object(review.messagebox, "askyesno", return_value=True), \
                mock.patch.object(clear, "unsubscribe", return_value=True) as sent, \
                mock.patch.object(review.Review, "run_clear", return_value="1 moved"):
            window.save()
            end = datetime.now() + timedelta(seconds=10)
            while window.result is None and datetime.now() < end:
                window.root.update()
        self.assertEqual(sent.call_count, 1)
        choices = clear.load_choices()
        self.assertEqual(choices["senders"], {"news@shop.test": "clear", "poems@x.test": "keep"})
        self.assertTrue(choices["approved_at"] and choices["unsubscribed"]["news@shop.test"]["ok"])


    def test_asking_again_brings_the_open_window_forward(self):
        data, _ = run_clear([bulk("1")], move_mail=False)
        store.write_json(clear.CLEAR_FILE, data)
        with open(store.DATA / "review.lock", "w") as lock:
            self.assertTrue(system.lock(lock))
            window = review.Review()
            self.addCleanup(window.root.destroy)
            with mock.patch.object(window, "come_forward") as forward:
                review.main()   # a second copy: signals the first one and leaves
                window.watch_signal()
            self.assertEqual(forward.call_count, 1)


class ThisComputer(unittest.TestCase):
    def test_lock_keeps_a_second_copy_out(self):
        path = store.DATA / "test.lock"
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from platforms import system; "
                "sys.exit(0 if system.lock(open(sys.argv[2], 'w')) else 5)")
        command = [sys.executable, "-c", code, str(store.ROOT), str(path)]
        with open(path, "w") as file:
            self.assertTrue(system.lock(file))
            self.assertEqual(subprocess.run(command).returncode, 5)
        self.assertEqual(subprocess.run(command).returncode, 0)

    def test_helper_scripts_have_no_syntax_errors(self):
        for script in sorted(system.SCRIPTS.iterdir()):
            if sys.platform == "win32":
                check = ("$e = $null; [void][Management.Automation.Language.Parser]::ParseFile("
                         f"'{script}', [ref]$null, [ref]$e); exit $e.Count")
                command = ["powershell", "-NoProfile", "-Command", check]
            else:
                command = ["osacompile", "-l", "JavaScript", "-o", str(store.DATA / "x.scpt"), str(script)]
            done = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, f"{script.name}: {done.stderr}")


if __name__ == "__main__":
    unittest.main()
