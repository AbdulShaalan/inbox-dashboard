import json
import unittest
from datetime import datetime, timedelta

from . import *   # sets up the temporary data folder
import check
import store

NOW = datetime(2026, 12, 31, 12, 0)
CONFIG = {**json.loads(store.EXAMPLE_FILE.read_text(encoding="utf-8")), "professors": ["Rivera"], "batch_size": 2}


def mail(key, days_ago=0.1, **changes):
    message = {"folder": "inbox", "account": "me@example.com", "entryId": "E" + key,
               "storeId": "S", "messageId": key, "conversationId": "C" + key,
               "subject": "Subject " + key, "fromName": "Sam", "fromAddress": "sam@example.com",
               "date": (NOW - timedelta(days=days_ago)).isoformat(timespec="seconds"),
               "body": "Hello", "replied": False, "isMeeting": False}
    return {**message, **changes}


def entry(**changes):
    return {"needs_reply": False, "important": False, "urgent": False, "from_professor": False,
            "summary": "A summary.", "deadline": None, "application": None, **changes}


def job(status, company="Acme", role="Analyst", existing_id=None):
    return entry(application={"existing_id": existing_id, "company": company,
                              "role": role, "status": status})


def run(messages, answers, state=None, now=NOW, skip=()):
    """Runs a check with fake Outlook and Claude. answers is keyed by subject."""
    state = state or {**store.empty_state(), "last_check": (NOW - timedelta(days=1)).isoformat()}
    asked = []

    def ask(payload, model):
        asked.append([m["subject"] for m in payload["messages"]])
        return [{"id": m["id"], **answers.get(m["subject"], entry())}
                for m in payload["messages"] if m["subject"] not in skip]

    ok = check.run_check(state, CONFIG, now, read=lambda since: {"messages": messages, "skipped": 0},
                         ask=ask, save=lambda s: None, log=lambda t: None)
    return state, asked, ok


class Sorting(unittest.TestCase):
    def test_same_message_is_sorted_once(self):
        messages = [mail("1"), mail("1")]
        state, asked, _ = run(messages, {"Subject 1": entry(important=True)})
        self.assertEqual(asked, [["Subject 1"]])
        _, asked, _ = run(messages, {}, state)
        self.assertEqual(asked, [])

    def test_first_run_takes_only_job_mail_from_far_back(self):
        messages = [mail("old", 60), mail("oldjob", 60, subject="Your application to Acme"),
                    mail("new", 3)]
        _, asked, _ = run(messages, {}, store.empty_state())
        self.assertEqual(sum(asked, []), ["Your application to Acme", "Subject new"])

    def test_message_claude_leaves_out_is_shown_not_lost(self):
        state, asked, ok = run([mail("1")], {}, skip=["Subject 1"])
        self.assertEqual(len(asked), 2)
        self.assertTrue(ok and state["items"]["1"]["important"])

    def test_listed_professor_is_recognised(self):
        state, _, _ = run([mail("1", fromName="Dr. Ana Rivera", fromAddress="ar@example.edu")], {})
        self.assertTrue(state["items"]["1"]["from_professor"])

    def test_impostor_is_not_a_professor(self):
        state, _, _ = run([mail("1", fromName="Dr. Ana Rivera", fromAddress="x@evil.test")],
                          {"Subject 1": entry(from_professor=True, important=True)})
        self.assertFalse(state["items"]["1"]["from_professor"])

    def test_professor_can_be_listed_by_address(self):
        config = {**CONFIG, "professors": ["ana@gmail.test"]}
        self.assertTrue(check.is_listed_professor(mail("1", fromAddress="Ana@gmail.test"), config))

    def test_unimportant_mail_is_listed_so_mistakes_show(self):
        state, _, _ = run([mail("1")], {})
        self.assertEqual((list(state["quiet"]), state["items"]), (["1"], {}))

    def test_mail_that_synced_late_is_still_found(self):
        asked = []
        state = {**store.empty_state(), "last_check": NOW.isoformat()}
        check.run_check(state, CONFIG, NOW, read=lambda since: asked.append(since) or {"messages": [], "skipped": 0},
                        save=lambda s: None, log=lambda t: None)
        self.assertLessEqual(asked[0], NOW - timedelta(days=7))

    def test_foreign_quoted_replies_are_removed(self):
        for quote in ("Von: Sam <s@x.test>\nGesendet: Montag", "Am Mo., 1. Dez. 2026 um 9:00 schrieb Sam <s@x.test>:",
                      "De : Sam <s@x.test>\nEnvoy\u00e9 : lundi", "El lun, 1 dic 2026 a las 9:00, Sam escribi\u00f3:"):
            self.assertEqual(check.clean_body(f"Hallo\n\n{quote}\nsecret"), "Hallo")

    def test_bad_deadline_is_dropped(self):
        state, _, _ = run([mail("1")], {"Subject 1": entry(important=True, deadline="next week")})
        self.assertIsNone(state["items"]["1"]["deadline"])

    def test_body_loses_quotes_and_links(self):
        text = "Yes, see https://x.test/token=abc\n\nOn Mon, Dec 1, 2026 at 9:00 Sam wrote:\nsecret"
        self.assertEqual(check.clean_body(text), "Yes, see [link]")


class Applications(unittest.TestCase):
    def test_status_moves_forward_on_one_application(self):
        messages = [mail("1", 5), mail("2", 3), mail("3", 1)]
        state, _, _ = run(messages, {"Subject 1": job("applied"),
                                     "Subject 2": job("interview", "ACME, Inc.", "analyst"),
                                     "Subject 3": job("rejected", role="")})
        self.assertEqual([a["status"] for a in state["applications"].values()], ["rejected"])

    def test_late_confirmation_does_not_undo_interview(self):
        state, _, _ = run([mail("1", 3), mail("2", 1)],
                          {"Subject 1": job("interview"), "Subject 2": job("applied")})
        self.assertEqual(state["applications"]["a1"]["status"], "interview")

    def test_two_roles_at_one_company_stay_apart(self):
        state, _, _ = run([mail("1", 3), mail("2", 1)],
                          {"Subject 1": job("applied"), "Subject 2": job("applied", role="Engineer")})
        self.assertEqual(len(state["applications"]), 2)

    def test_applying_again_after_rejection(self):
        state, _, _ = run([mail("1", 9), mail("2", 1)], {"Subject 1": job("rejected"), "Subject 2": job("applied")})
        self.assertEqual([a["status"] for a in state["applications"].values()], ["applied"])

    def test_intern_and_internship_are_one_role(self):
        state, _, _ = run([mail("1", 3), mail("2", 1)], {
            "Subject 1": job("applied", role="Data Analyst Intern"),
            "Subject 2": job("interview", role="Data Analyst Internship")})
        self.assertEqual([a["status"] for a in state["applications"].values()], ["interview"])

    def test_offer_from_a_new_sender_says_check_sender(self):
        for address, shown in (("x@evil.test", "check_sender"), ("sam@example.com", "offer")):
            state, _, _ = run([mail("1", 3), mail("2", 1, fromAddress=address)],
                              {"Subject 1": job("applied"), "Subject 2": job("offer")})
            self.assertEqual(store.applications(state, UI, NOW, 30)[0]["shown_status"], shown)

    def test_unknown_id_from_claude_is_not_trusted(self):
        state, _, _ = run([mail("1")], {"Subject 1": job("applied", existing_id="a99")})
        self.assertEqual(list(state["applications"]), ["a1"])

    def test_no_response_after_silence(self):
        state, _, _ = run([mail("1", 40), mail("2", 40)],
                          {"Subject 1": job("applied"), "Subject 2": job("rejected", "Other")})
        shown = store.applications(state, UI, NOW, 30)
        self.assertEqual([a["shown_status"] for a in shown], ["no_response", "rejected"])


UI = {"done": {}, "alerted": {}, "last_summary": None}


class Display(unittest.TestCase):
    def test_reply_clears_the_item(self):
        state, _, _ = run([mail("1")], {"Subject 1": entry(needs_reply=True)})
        self.assertEqual(len(store.reply_needed(state, UI, NOW)), 1)
        sent = mail("s", 0, folder="sent", conversationId="C1")
        run([mail("1"), sent], {}, state)
        self.assertEqual(store.reply_needed(state, UI, NOW), [])

    def test_earlier_sent_mail_does_not_clear_it(self):
        sent = mail("s", 0.5, folder="sent", conversationId="C1")
        state, _, _ = run([mail("1"), sent], {"Subject 1": entry(needs_reply=True)})
        self.assertEqual(len(store.reply_needed(state, UI, NOW)), 1)

    def test_deadline_alert_window_and_only_once(self):
        state, _, _ = run([mail("1"), mail("2")], {
            "Subject 1": entry(important=True, deadline="2027-01-01T09:00"),
            "Subject 2": entry(important=True, deadline="2027-01-05")})
        alerts = store.pending_alerts(state, UI, NOW)
        self.assertEqual([(a[0], a[1]) for a in alerts],
                         [(["deadline:1"], "Due tomorrow 9:00 AM")])
        self.assertEqual(store.pending_alerts(state, {**UI, "alerted": {"deadline:1": 1}}, NOW), [])

    def test_assessment_due_next_week_needs_attention(self):
        assessment = {**job("assessment"), "important": True, "deadline": "2027-01-06"}
        state, _, _ = run([mail("1"), mail("2")], {
            "Subject 1": assessment, "Subject 2": entry(important=True, deadline="2027-01-06")})
        self.assertEqual([i["id"] for i in store.attention(state, UI, NOW)], ["1"])

    def test_unimportant_date_is_not_shown_or_alerted(self):
        state, _, _ = run([mail("1")], {"Subject 1": entry(deadline="2027-01-01T09:00")})
        self.assertEqual(store.upcoming(state, UI, NOW) + store.pending_alerts(state, UI, NOW), [])

    def test_old_urgent_mail_does_not_alert(self):
        state, _, _ = run([mail("1", 10)], {"Subject 1": entry(urgent=True)})
        self.assertEqual(store.pending_alerts(state, UI, NOW), [])

    def test_startup_summary_has_only_new_job_and_professor_mail(self):
        state, _, _ = run([mail("1"), mail("2"), mail("3", fromName="Rivera", fromAddress="r@example.edu")],
                          {"Subject 1": job("applied"), "Subject 2": entry(important=True)})
        self.assertEqual({i["id"] for i in store.startup_summary(state, UI, NOW - timedelta(minutes=1))},
                         {"1", "3"})
        later = {**UI, "last_summary": (NOW + timedelta(minutes=1)).isoformat()}
        self.assertEqual(store.startup_summary(state, later, NOW + timedelta(hours=1)), [])


class Scheduling(unittest.TestCase):
    def state(self, last, attempt=None):
        return {"last_check": last, "last_attempt": attempt or last}

    def test_missed_check_is_caught_up(self):
        self.assertTrue(store.check_is_due(self.state("2026-12-30T18:05:00"), CONFIG, NOW))
        self.assertFalse(store.check_is_due(self.state("2026-12-31T08:01:00"), CONFIG, NOW))

    def test_before_first_slot_uses_last_evening(self):
        early = NOW.replace(hour=6)
        self.assertFalse(store.check_is_due(self.state("2026-12-30T18:05:00"), CONFIG, early))
        self.assertTrue(store.check_is_due(self.state("2026-12-30T09:00:00"), CONFIG, early))

    def test_failed_check_waits_before_retrying(self):
        state = self.state("2026-12-30T18:05:00", "2026-12-31T11:45:00")
        self.assertFalse(store.check_is_due(state, CONFIG, NOW))
        self.assertTrue(store.check_is_due(state, CONFIG, NOW + timedelta(minutes=20)))

    def test_failure_keeps_finished_work_and_does_not_skip_mail(self):
        calls = []

        def ask(payload, model):
            calls.append(1)
            if len(calls) == 2:
                raise check.CheckError("Claude took too long to answer.")
            return [{"id": m["id"], **entry(important=True)} for m in payload["messages"]]

        before = (NOW - timedelta(days=1)).isoformat()
        state = {**store.empty_state(), "last_check": before}
        messages = [mail(str(n), n / 10) for n in range(1, 5)]
        ok = check.run_check(state, CONFIG, NOW, read=lambda s: {"messages": messages, "skipped": 0},
                             ask=ask, save=lambda s: None, log=lambda t: None)
        self.assertFalse(ok)
        self.assertEqual((state["last_check"], len(state["items"])), (before, 2))
        self.assertIn("too long", state["last_error"])
        _, asked, ok = run(messages, {}, state)
        self.assertTrue(ok and len(sum(asked, [])) == 2 and state["last_error"] is None)

    def test_one_bad_email_does_not_block_the_rest(self):
        def ask(payload, model):
            if any(m["subject"] == "Subject 3" for m in payload["messages"]):
                raise check.CheckError("Claude: refused")
            return [{"id": m["id"], **entry(important=True)} for m in payload["messages"]]

        state = {**store.empty_state(), "last_check": NOW.isoformat()}
        messages = [mail(str(n), n / 10) for n in range(1, 6)]

        def go():
            return check.run_check(state, CONFIG, NOW, read=lambda s: {"messages": messages, "skipped": 0},
                                   ask=ask, save=lambda s: None, log=lambda t: None)
        self.assertFalse(go())
        self.assertTrue(go())
        self.assertEqual(len(state["items"]), 5)
        self.assertIn("Could not be sorted", state["items"]["3"]["summary"])

    def test_when_claude_is_down_nothing_is_marked_unsorted(self):
        def ask(payload, model):
            raise check.CheckError("Claude: usage limit")

        state = {**store.empty_state(), "last_check": NOW.isoformat()}
        for _ in range(3):
            self.assertFalse(check.run_check(state, CONFIG, NOW, read=lambda s: {
                "messages": [mail(str(n)) for n in range(5)], "skipped": 0},
                ask=ask, save=lambda s: None, log=lambda t: None))
        self.assertEqual((state["items"], state["seen"]), ({}, {}))


class Files(unittest.TestCase):
    def test_damaged_file_falls_back_to_its_backup(self):
        path = store.DATA / "damaged.json"
        store.write_json(path, {"n": 1})
        store.write_json(path, {"n": 2})
        path.write_text("", encoding="utf-8")
        self.assertEqual(store.read_json(path, {}), {"n": 1})
        self.assertEqual(store.read_json(store.DATA / "missing.json", "default"), "default")


if __name__ == "__main__":
    unittest.main()
