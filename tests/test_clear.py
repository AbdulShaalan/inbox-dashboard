import http.client
import io
import unittest
import urllib.error
from datetime import timedelta

from .test_check import CONFIG, NOW, entry, job, mail, run as run_check
import check
import clear
import store


def bulk(key, kind="promotion", sender="news@shop.test", **changes):
    return mail(key, fromAddress=sender, **{
        "fromName": "Shop", "bulk": True, "unsubscribeUrl": "https://shop.test/u", "unread": True, "flagged": False,
        "subject": f"{kind} {key}", **changes})


def fake_ask(payload, model, prompt, schema):
    return [{"id": m["id"], "kind": m["subject"].split()[0]} for m in payload["messages"]
            if not m["subject"].startswith("missing")]


def run(messages, choices=None, data=None, state=None, move_mail=True):
    data = data or {**clear.load_clear(), "labels": {}, "moved": {}, "last_batch": [], "last_run": None}
    choices = {"approved_at": "2026-12-31T09:00:00", "senders": {}, "unsubscribed": {}, **(choices or {})}
    sent = []

    def mover(action, items):
        sent.extend(i["key"] for i in items)
        return {"moved": [dict(i) for i in items], "failed": 0}

    clear.run(data, choices, state or store.empty_state(), CONFIG, NOW, move_mail,
              read=lambda since, chars: {"messages": messages}, ask=fake_ask, mover=mover)
    return data, sent


class Clearing(unittest.TestCase):
    def test_promotions_go_and_newsletters_stay_by_default(self):
        _, sent = run([bulk("1"), bulk("2", "newsletter"), bulk("3", "keep"), bulk("4", "missing")])
        self.assertEqual(sent, ["1"])

    def test_your_choice_for_a_sender_wins(self):
        messages = [bulk("1"), bulk("2", "newsletter", "poems@x.test"), bulk("3", "keep", "poems@x.test")]
        _, sent = run(messages, {"senders": {"news@shop.test": "keep", "poems@x.test": "clear"}})
        self.assertEqual(sent, ["2"])

    def test_nothing_moves_before_approval_or_when_only_labelling(self):
        self.assertEqual(run([bulk("1")], {"approved_at": None})[1], [])
        self.assertEqual(run([bulk("1")], move_mail=False)[1], [])

    def test_protected_mail_never_moves(self):
        state, _, _ = run_check([mail("9")], {"Subject 9": entry(important=True)})
        protected = [
            bulk("person", bulk=False), bulk("flag", flagged=True), bulk("replied", replied=True),
            bulk("invite", isMeeting=True), bulk("9"),
            bulk("school", sender="news@example.edu"), bulk("bank", sender="a@mail.examplebank.test"),
            bulk("job", subject="promotion about your application"),
            bulk("receipt", subject="promotion Your order receipt"),
            bulk("prof", fromName="Rivera", sender="r@example.edu"), bulk("junk", folder="junk"), bulk("sent", folder="sent")]
        everyone = {m["fromAddress"]: "clear" for m in protected}
        self.assertEqual(run(protected, {"senders": everyone}, state=state)[1], [])

    def test_mail_you_put_back_stays(self):
        data, sent = run([bulk("1")])
        self.assertEqual(clear.undo(data, lambda a, items: {"moved": items}), 1)
        _, again = run([bulk("1")], data=data)
        self.assertEqual((sent, again), (["1"], []))

    def test_undo_remembers_what_it_could_not_put_back(self):
        data, _ = run([bulk("1"), bulk("2")])
        clear.undo(data, lambda a, items: {"moved": items[:1]})
        self.assertEqual([i["key"] for i in data["last_batch"]], ["2"])

    def test_progress_is_saved_after_every_batch(self):
        messages = [bulk(str(n)) for n in range(clear.MOVE_BATCH + 10)]
        data, saved = {**clear.load_clear()}, []

        def mover(action, items):
            if saved and saved[-1]:
                raise check.CheckError("Outlook took too long to answer.")
            return {"moved": items}
        with self.assertRaises(check.CheckError):
            clear.run(data, {"approved_at": "x", "senders": {}}, store.empty_state(), CONFIG, NOW, True,
                      read=lambda s, c: {"messages": messages}, ask=fake_ask, mover=mover,
                      save=lambda: saved.append(len(data["last_batch"])))
        self.assertEqual((saved[-1], len(data["moved"])), (clear.MOVE_BATCH, clear.MOVE_BATCH))

    def test_finished_labels_survive_a_failed_batch(self):
        messages = [bulk(str(n)) for n in range(clear.BATCH + 5)]
        data = clear.load_clear()

        def ask(payload, *rest):
            if len(payload["messages"]) < clear.BATCH:
                raise check.CheckError("Claude took too long to answer.")
            return fake_ask(payload, *rest)
        with self.assertRaises(check.CheckError):
            clear.update_labels(data, messages, NOW, store.empty_state(), CONFIG, ask)
        self.assertEqual(len(data["labels"]), clear.BATCH)

    def test_daily_run_keeps_labels_for_mail_it_did_not_read(self):
        data, _ = run([bulk("old", days_ago=60), bulk("gone", days_ago=2)], move_mail=False)
        data["last_run"] = NOW.isoformat()
        data, _ = run([], {"senders": {"news@shop.test": "keep"}}, data=data)
        self.assertEqual(list(data["labels"]), ["old"])

    def test_runs_once_a_day_after_a_check(self):
        state = {"last_check": NOW.isoformat()}
        ok = {"approved_at": "x"}
        yesterday = (NOW - timedelta(days=1)).isoformat()
        self.assertTrue(clear.is_due({"last_run": yesterday}, ok, state, NOW))
        self.assertFalse(clear.is_due({"last_run": NOW.isoformat()}, ok, state, NOW))
        self.assertFalse(clear.is_due({"last_run": yesterday}, ok, {"last_check": yesterday}, NOW))
        self.assertFalse(clear.is_due({"last_run": None}, {"approved_at": None}, state, NOW))


class Unsubscribing(unittest.TestCase):
    def opener(self, status=200, error=None):
        calls = []

        class Fake:
            def open(self, request, timeout):
                calls.append(request)
                if error:
                    raise error
                response = io.BytesIO()
                response.status = status
                return response
        return Fake(), calls

    def test_sends_only_the_standard_request(self):
        opener, calls = self.opener()
        self.assertTrue(clear.unsubscribe("https://shop.test/u?t=1", opener, lambda u: True))
        self.assertEqual((calls[0].method, calls[0].data), ("POST", b"List-Unsubscribe=One-Click"))

    def test_failure_is_reported(self):
        for error in (urllib.error.URLError("down"), http.client.BadStatusLine("x"), TimeoutError()):
            opener, _ = self.opener(error=error)
            self.assertFalse(clear.unsubscribe("https://shop.test/u", opener, lambda u: True))

    def test_refuses_unsafe_addresses(self):
        for url in ("http://example.com/u", "https://127.0.0.1/u", "https://192.168.1.1/u",
                    "https://localhost/u", "file:///c:/x", "https://[bad/u", "", None):
            opener, calls = self.opener()
            self.assertFalse(clear.unsubscribe(url, opener))
            self.assertEqual(calls, [])


class Headers(unittest.TestCase):
    def link(self, results, address="news@mail.shop.test", post="List-Unsubscribe=One-Click"):
        message = {"fromAddress": address, "headers":
                   f"Authentication-Results: {results}\r\nFrom: Shop\r\nList-Unsubscribe: <mailto:x@shop.test>,\r\n"
                   f" <https://shop.test/u?t=1>\r\nList-Unsubscribe-Post: {post}\r\n"}
        check.add_bulk_info(message)
        self.assertTrue(message["bulk"])
        return message["unsubscribeUrl"]

    def test_link_needs_the_senders_own_signature(self):
        good = "https://shop.test/u?t=1"
        self.assertEqual(self.link("spf=pass; dkim=pass (ok) header.d=shop.test;dmarc=none"), good)
        self.assertEqual(self.link("dkim=pass header.d=esp.test; dmarc=pass action=none header.from=mail.shop.test"), good)
        self.assertIsNone(self.link("dkim=pass header.d=evil.test; dmarc=fail header.from=mail.shop.test"))
        self.assertIsNone(self.link("dkim=fail header.d=shop.test"))
        self.assertIsNone(self.link("dkim=pass header.d=shop.test", post="no"))

    def test_topmost_result_counts_and_hostile_headers_are_quick(self):
        message = {"fromAddress": "a@shop.test", "headers": "Authentication-Results: dkim=fail\n"
                   "Authentication-Results: dkim=pass header.d=shop.test\nList-Unsubscribe-Post: List-Unsubscribe=One-Click\n"
                   "List-Unsubscribe: " + "<https://" * 7000}
        check.add_bulk_info(message)
        self.assertIsNone(message["unsubscribeUrl"])


class Junk(unittest.TestCase):
    def test_junk_shows_only_for_a_known_application_and_changes_no_status(self):
        state, _, _ = run_check([mail("1", 3)], {"Subject 1": job("applied")})
        junk = [mail("2", folder="junk", subject="Your application at Acme"),
                mail("3", folder="junk", subject="Your application at Scam")]
        run_check(junk, {"Your application at Acme": job("offer"),
                         "Your application at Scam": job("offer", "Scam")}, state)
        self.assertEqual([a["status"] for a in state["applications"].values()], ["applied"])
        self.assertTrue(state["items"]["2"]["summary"].startswith("Found in Junk"))
        self.assertNotIn("3", state["items"])

    def test_mail_rescued_from_junk_is_sorted(self):
        subject = "Your application at New Co"
        state, _, _ = run_check([mail("1", folder="junk", subject=subject)], {subject: job("interview", "New Co")})
        self.assertEqual(state["applications"], {})
        state, asked, _ = run_check([mail("1", subject=subject)], {subject: job("interview", "New Co")}, state)
        self.assertEqual(len(state["applications"]), 1)

    def test_junk_copy_does_not_replace_the_inbox_copy(self):
        subject = "Your application"
        copies = [mail("1", subject=subject), mail("1", folder="junk", subject=subject)]
        state, asked, _ = run_check(copies, {subject: job("applied")})
        self.assertEqual((asked, len(state["applications"])), ([[subject]], 1))


if __name__ == "__main__":
    unittest.main()
