"""WhatsApp 24-hour window: the contact hint and the detection of a refused late send (offline, no network).

The Graph and Twilio calls are replaced by fakes that can refuse a recipient with Meta 131047 or Twilio 63016.
The clock is replaced to simulate hours of silence. Cases and logs live in a temporary folder.

Run: uv run python -m unittest tests.test_window
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from billkul import whatsapp

SUPPLIER, OWNER = "911111111111", "912222222222"
NOW = dt.datetime(2026, 12, 5, 12, 0, 0)


def _http_error(code: int, body: dict) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://fake", code, "error", {}, io.BytesIO(json.dumps(body).encode()))


META_LATE = {"error": {"message": "Re-engagement message", "type": "OAuthException", "code": 131047}}
META_OTHER = {"error": {"message": "Rate limit hit", "type": "OAuthException", "code": 130429}}
TWILIO_LATE = {"code": 63016, "message": "Outside messaging window", "status": 400}
TWILIO_OTHER = {"code": 21211, "message": "Invalid 'To' number", "status": 400}


class WindowBase(unittest.TestCase):
    """Meta by default; PROVIDER is set per test class. Fakes record every call."""
    PROVIDER = "meta"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cases, self.runs = self.tmp / "cases", self.tmp / "runs"
        self.cases.mkdir()
        env = {"WA_PROVIDER": self.PROVIDER, "WA_CONTACTS": f"{SUPPLIER}=SUP-GUPTA;{OWNER}=owner",
               "WA_CAPTURE_DIR": "", "WA_READBACK": "", "WA_TOKEN": "t", "WA_PHONE_NUMBER_ID": "1000",
               "WA_VERIFY_TOKEN": "v", "TWILIO_ACCOUNT_SID": "ACtest", "TWILIO_AUTH_TOKEN": "tw",
               "TWILIO_WHATSAPP_FROM": "+14155238886", "WA_PUBLIC_URL": "https://example.invalid"}
        patches = [mock.patch.dict(os.environ, env), mock.patch.object(whatsapp, "CASES", self.cases),
                   mock.patch.object(whatsapp, "RUNS", self.runs), mock.patch.object(whatsapp, "_clock", lambda: NOW)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.calls: list[tuple] = []
        self.refuse: object = None  # an HTTPError to raise on the next send, or None
        p1 = mock.patch.object(whatsapp, "_graph", self._fake_graph)
        p2 = mock.patch.object(whatsapp, "_twilio", self._fake_twilio)
        for p in (p1, p2):
            p.start()
            self.addCleanup(p.stop)

    def _fake_graph(self, method, path, body=None, raw_url=None):
        self.calls.append(("meta", path, body))
        if self.refuse is not None:
            raise self.refuse
        return json.dumps({"messages": [{"id": f"wamid.{len(self.calls)}"}]}).encode(), "application/json"

    def _fake_twilio(self, method, url, form=None):
        self.calls.append(("twilio", url, form))
        if self.refuse is not None:
            raise self.refuse
        return json.dumps({"sid": f"SM{len(self.calls)}"}).encode(), "application/json"

    def make_case(self, name: str, supplier_id: str, messages: list[dict]) -> Path:
        case = self.cases / name
        case.mkdir(parents=True)
        whatsapp._save(case, {"supplier_id": supplier_id, "created": "2026-12-01T09:00:00", "state": "ready",
                              "messages": messages, "asked": {}})
        return case

    def ago(self, **kw) -> str:
        return (NOW - dt.timedelta(**kw)).isoformat(timespec="seconds")


class ContactHint(WindowBase):
    def test_old_supplier_message_means_closed(self):
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": self.ago(hours=25)}])
        self.assertTrue(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))

    def test_recent_supplier_message_means_open(self):
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": self.ago(hours=1)}])
        self.assertFalse(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))

    def test_no_message_means_try_the_send(self):
        self.assertIsNone(whatsapp._last_inbound("supplier", "SUP-GUPTA"))
        self.assertFalse(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "out", "from": "supplier", "at": self.ago(hours=30)}])
        self.assertFalse(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))  # only incoming messages count

    def test_threshold_is_23_hours_50_minutes(self):
        case = self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": self.ago(hours=23, minutes=49)}])
        self.assertFalse(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))
        whatsapp._save(case, {"supplier_id": "SUP-GUPTA", "messages": [{"dir": "in", "from": "supplier", "at": self.ago(hours=23, minutes=51)}]})
        self.assertTrue(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))

    def test_supplier_hint_is_newest_across_the_suppliers_cases(self):
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": self.ago(hours=40)}])
        self.make_case("wa_gupta_2", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": self.ago(hours=2)}])
        self.make_case("wa_other_1", "SUP-OTHER", [{"dir": "in", "from": "supplier", "at": self.ago(minutes=5)}])
        self.assertEqual(whatsapp._last_inbound("supplier", "SUP-GUPTA"), NOW - dt.timedelta(hours=2))
        self.assertFalse(whatsapp._window_closed_hint("supplier", "SUP-GUPTA"))

    def test_owner_hint_uses_every_case_and_the_unmatched_log(self):
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "owner", "at": self.ago(hours=30)},
                                                    {"dir": "in", "from": "supplier", "at": self.ago(minutes=1)}])
        self.runs.mkdir()
        (self.runs / "wa_unmatched.jsonl").write_text(
            json.dumps({"dir": "in", "from": "owner", "at": self.ago(hours=3)}) + "\nnot json\n", encoding="utf-8")
        self.assertEqual(whatsapp._last_inbound("owner"), NOW - dt.timedelta(hours=3))
        self.assertFalse(whatsapp._window_closed_hint("owner"))

    def test_unreadable_entries_are_skipped(self):
        self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "in", "from": "supplier", "at": "yesterday"},
                                                    {"dir": "in", "from": "supplier"}, "junk",
                                                    {"dir": "in", "from": "supplier", "at": self.ago(hours=26)}])
        self.assertEqual(whatsapp._last_inbound("supplier", "SUP-GUPTA"), NOW - dt.timedelta(hours=26))


class ResponseErrorMeta(WindowBase):
    def test_131047_in_the_response_is_window_closed(self):
        self.refuse = _http_error(400, META_LATE)
        rec = whatsapp.send_text(SUPPLIER, "hello", None, "final")
        self.assertEqual(rec["status"], "window_closed")
        self.assertEqual(rec["text"], "hello")
        self.assertIn("131047", rec["error"])

    def test_other_http_errors_stay_send_failed(self):
        self.refuse = _http_error(429, META_OTHER)
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")
        self.refuse = _http_error(500, {"unexpected": True})
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")
        self.refuse = urllib.error.HTTPError("http://fake", 502, "bad gateway", {}, io.BytesIO(b"<html>"))
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")

    def test_the_twilio_code_is_not_a_late_refusal_on_meta(self):
        self.refuse = _http_error(400, TWILIO_LATE)
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")

    def test_network_error_stays_send_failed(self):
        self.refuse = urllib.error.URLError("no route")
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")

    def test_a_good_send_is_unchanged(self):
        rec = whatsapp.send_text(SUPPLIER, "hello", None, "final")
        self.assertEqual((rec["status"], rec["id"], rec["to"]), ("sent", "wamid.1", "supplier"))
        self.assertEqual(self.calls[0][2]["text"], {"body": "hello"})

    def test_the_refused_message_is_logged_with_its_text_in_the_case(self):
        case = self.make_case("wa_gupta_1", "SUP-GUPTA", [])
        self.refuse = _http_error(400, META_LATE)
        whatsapp.send_text(SUPPLIER, "full message", case, "final")
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual((m["status"], m["text"]), ("window_closed", "full message"))


class ResponseErrorTwilio(WindowBase):
    PROVIDER = "twilio"

    def test_63016_in_the_response_is_window_closed(self):
        self.refuse = _http_error(400, TWILIO_LATE)
        rec = whatsapp.send_text(SUPPLIER, "hello", None, "final")
        self.assertEqual(rec["status"], "window_closed")
        self.assertIn("63016", rec["error"])

    def test_other_errors_stay_send_failed(self):
        self.refuse = _http_error(400, TWILIO_OTHER)
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")

    def test_the_meta_code_is_not_a_late_refusal_on_twilio(self):
        self.refuse = _http_error(400, META_LATE)
        self.assertEqual(whatsapp.send_text(SUPPLIER, "hello", None, "final")["status"], "send_failed")

    def test_a_good_send_is_unchanged(self):
        rec = whatsapp.send_text(SUPPLIER, "hello", None, "final")
        self.assertEqual((rec["status"], rec["id"]), ("sent", "SM1"))
        self.assertEqual(self.calls[0][2]["Body"], "hello")


class WebhookMeta(WindowBase):
    def sent_case(self, kind="final", wid="wamid.77") -> Path:
        return self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "out", "kind": kind, "to": "supplier", "text": "t",
                                                            "status": "sent", "id": wid}])

    def test_failed_131047_sets_window_closed_and_reports_it(self):
        case = self.sent_case()
        late = whatsapp._status_update({"id": "wamid.77", "status": "failed", "errors": [{"code": 131047, "title": "Re-engagement"}]})
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual((m["status"], m["delivery"], m["fallback_done"]), ("window_closed", "failed", True))
        self.assertIn("131047", m["delivery_error"])
        self.assertEqual(m["text"], "t")
        self.assertEqual([(c, x["kind"]) for c, x in late], [(case, "final")])

    def test_a_repeated_webhook_reports_the_message_once(self):
        self.sent_case()
        s = {"id": "wamid.77", "status": "failed", "errors": [{"code": 131047}]}
        self.assertEqual(len(whatsapp._status_update(s)), 1)
        self.assertEqual(whatsapp._status_update(s), [])

    def test_every_late_kind_is_reported_and_other_kinds_are_not(self):
        for kind, expect in (("final", 1), ("final_en", 1), ("notify", 1), ("ack", 0)):
            with self.subTest(kind=kind):
                case = self.sent_case(kind, f"wamid.{kind}")
                late = whatsapp._status_update({"id": f"wamid.{kind}", "status": "failed", "errors": [{"code": 131047}]})
                self.assertEqual(len(late), expect)
                self.assertEqual(whatsapp._state(case)["messages"][0]["status"], "window_closed")
                (case / "wa.json").unlink()
                case.rmdir()

    def test_other_failures_keep_todays_behaviour(self):
        case = self.sent_case()
        late = whatsapp._status_update({"id": "wamid.77", "status": "failed", "errors": [{"code": 131026, "title": "Undeliverable"}]})
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual(late, [])
        self.assertEqual((m["status"], m["delivery"]), ("sent", "failed"))
        self.assertIn("131026", m["delivery_error"])
        self.assertNotIn("fallback_done", m)

    def test_131047_on_a_status_that_is_not_failed_is_ignored(self):
        case = self.sent_case()
        self.assertEqual(whatsapp._status_update({"id": "wamid.77", "status": "delivered", "errors": [{"code": 131047}]}), [])
        self.assertEqual(whatsapp._state(case)["messages"][0]["status"], "sent")

    def test_plain_receipts_only_record_delivery(self):
        case = self.sent_case()
        self.assertEqual(whatsapp._status_update({"id": "wamid.77", "status": "read"}), [])
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual((m["status"], m["delivery"]), ("sent", "read"))
        self.assertNotIn("delivery_error", m)

    def test_an_unknown_message_id_changes_nothing(self):
        case = self.sent_case()
        self.assertEqual(whatsapp._status_update({"id": "wamid.other", "status": "failed", "errors": [{"code": 131047}]}), [])
        self.assertEqual(whatsapp._state(case)["messages"][0]["status"], "sent")


class WebhookTwilio(WindowBase):
    PROVIDER = "twilio"

    def sent_case(self, kind="final") -> Path:
        return self.make_case("wa_gupta_1", "SUP-GUPTA", [{"dir": "out", "kind": kind, "to": "supplier", "text": "t",
                                                            "status": "sent", "id": "SM77"}])

    def test_error_code_63016_sets_window_closed_and_reports_it(self):
        case = self.sent_case()
        late = whatsapp._status_update({"id": "SM77", "status": "failed", "errors": "63016"})
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual((m["status"], m["delivery"], m["fallback_done"]), ("window_closed", "failed", True))
        self.assertEqual(m["delivery_error"], "63016")
        self.assertEqual(len(late), 1)
        self.assertEqual(whatsapp._status_update({"id": "SM77", "status": "failed", "errors": "63016"}), [])

    def test_undelivered_with_63016_is_also_late(self):
        case = self.sent_case("notify")
        late = whatsapp._status_update({"id": "SM77", "status": "undelivered", "errors": "63016"})
        self.assertEqual(whatsapp._state(case)["messages"][0]["status"], "window_closed")
        self.assertEqual(len(late), 1)

    def test_other_error_codes_keep_todays_behaviour(self):
        case = self.sent_case()
        late = whatsapp._status_update({"id": "SM77", "status": "failed", "errors": "30008"})
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual(late, [])
        self.assertEqual((m["status"], m["delivery"], m["delivery_error"]), ("sent", "failed", "30008"))

    def test_a_status_without_an_error_code_only_records_delivery(self):
        case = self.sent_case()
        self.assertEqual(whatsapp._status_update({"id": "SM77", "status": "delivered", "errors": None}), [])
        m = whatsapp._state(case)["messages"][0]
        self.assertEqual((m["status"], m["delivery"]), ("sent", "delivered"))


if __name__ == "__main__":
    unittest.main()
