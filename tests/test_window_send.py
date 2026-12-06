"""WhatsApp 24-hour window: templates and late-aware sending (offline, no network).

Uses the fakes of tests.test_window. Run: uv run python -m unittest tests.test_window_send
"""
from __future__ import annotations

import json
import os
import threading
import unittest
from pathlib import Path
from unittest import mock

from billkul import whatsapp
from tests.test_window import (META_LATE, OWNER, SUPPLIER, TWILIO_LATE, WindowBase, _http_error)

HI, EN = "नमस्ते गुप्ता जी, बिल 1001 पर Rs 100 रोका गया है।", "Hello, Rs 100 held on bill 1001."
TEMPLATES = {"WA_TEMPLATE_BILL_UPDATE_HI": "bill_update_hi", "WA_TEMPLATE_BILL_UPDATE_TA": "bill_update_ta",
             "WA_TEMPLATE_BILL_UPDATE_EN": "bill_update_en", "WA_TEMPLATE_OWNER_UPDATE": "owner_update",
             "WA_TEMPLATE_BILL_UPDATE_SID_HI": "HXhi", "WA_TEMPLATE_BILL_UPDATE_SID_TA": "HXta",
             "WA_TEMPLATE_BILL_UPDATE_SID_EN": "HXen", "WA_TEMPLATE_OWNER_UPDATE_SID": "HXowner"}


def result(lang="hi", status="hold_and_claim", pay=2550.0, held=100.0) -> dict:
    return {"decision": {"status": status, "supplier": {"id": "SUP-GUPTA", "name": "Gupta Traders", "language": lang},
                         "invoice": {"no": "1001"}, "payment_voucher": {"amount": pay, "withheld": held}, "questions": []},
            "reply": {"status": "waiting_for_approval", "text_hi": HI, "text_en": EN}}


class SendBase(WindowBase):
    templates = True

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, TEMPLATES if self.templates else {})
        p.start()
        self.addCleanup(p.stop)
        self.old = [{"dir": "in", "from": "supplier", "at": self.ago(hours=25)}]
        self.case = self.make_case("wa_gupta_1", "SUP-GUPTA", self.old)
        (self.case / "out").mkdir()
        self.res = result()
        (self.case / "out" / "result.json").write_text(json.dumps(self.res), encoding="utf-8")

    def kinds(self):
        return [(m["kind"], m["status"]) for m in whatsapp._state(self.case)["messages"] if m.get("dir") == "out"]

    def bodies(self):
        return [c[2] for c in self.calls]


class LateByHint(SendBase):
    def test_late_final_sends_the_template_with_three_parameters(self):
        rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "template_sent")
        self.assertEqual(len(self.calls), 1)  # no free text was tried
        t = self.bodies()[0]["template"]
        self.assertEqual((t["name"], t["language"]["code"]), ("bill_update_hi", "hi"))
        self.assertEqual([p["text"] for p in t["components"][0]["parameters"]], ["1001", "Rs 2,550", "Rs 100"])
        q = whatsapp._state(self.case)["queue"]
        self.assertEqual([(e["kind"], e["text"], e["status"]) for e in q], [("final", HI, "waiting"), ("final_en", EN, "waiting")])
        self.assertEqual(self.kinds(), [("final_template", "sent")])
        self.assertEqual(whatsapp._state(self.case)["state"], "done")

    def test_the_template_follows_the_suppliers_language(self):
        for lang in ("ta", "en"):
            with self.subTest(lang=lang):
                self.calls.clear()
                res = result(lang)
                (self.case / "wa.json").write_text(json.dumps({"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"}))
                whatsapp.on_approved(self.case, res)
                t = self.bodies()[0]["template"]
                self.assertEqual((t["name"], t["language"]["code"]), (f"bill_update_{lang}", lang))

    def test_no_template_means_nothing_is_sent(self):
        self.templates = False
        with mock.patch.dict(os.environ, {k: "" for k in TEMPLATES}):
            rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "window_closed_no_template")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.kinds(), [("final_template", "window_closed_no_template")])
        self.assertEqual(len(whatsapp._state(self.case)["queue"]), 2)

    def test_two_approvals_at_once_send_one_template(self):
        out = []
        threads = [threading.Thread(target=lambda: out.append(whatsapp.on_approved(self.case, self.res))) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(r["status"] for r in out), ["already_sent", "template_sent"])
        self.assertEqual(len(self.calls), 1)

    def test_a_missing_bill_number_is_a_dash_never_none(self):
        self.res["decision"]["invoice"]["no"] = None
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "template_sent")
        params = [p["text"] for p in self.bodies()[0]["template"]["components"][0]["parameters"]]
        self.assertEqual(params, ["-", "Rs 2,550", "Rs 100"])

    def test_no_decision_queues_the_texts_but_sends_no_template(self):
        (self.case / "out" / "result.json").unlink()
        res = {"reply": self.res["reply"]}
        rec = whatsapp.on_approved(self.case, res)
        self.assertEqual(rec["status"], "window_closed_no_template")
        self.assertEqual(self.calls, [])
        self.assertEqual(len(whatsapp._state(self.case)["queue"]), 2)

    def test_an_approval_repeated_later_sends_nothing_more(self):
        whatsapp.on_approved(self.case, self.res)
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "already_sent")
        self.assertEqual(len(self.calls), 1)


class LateByResponse(SendBase):
    def test_a_refused_free_text_falls_back_to_the_template(self):
        self.old[0]["at"] = self.ago(hours=1)  # the hint says open; the send is refused anyway
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"})
        real = self._fake_graph

        def refuse_text(method, path, body=None, raw_url=None):
            if (body or {}).get("type") == "text":
                self.calls.append(("meta", path, body))
                raise _http_error(400, META_LATE)
            return real(method, path, body, raw_url)

        with mock.patch.object(whatsapp, "_graph", refuse_text):
            rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "template_sent")
        self.assertEqual([c[2]["type"] for c in self.calls], ["text", "template"])
        self.assertEqual(self.kinds(), [("final", "window_closed"), ("final_template", "sent")])
        self.assertEqual(len(whatsapp._state(self.case)["queue"]), 2)


class LateByWebhook(SendBase):
    def test_a_webhook_refusal_falls_back_once_even_when_repeated(self):
        self.old[0]["at"] = self.ago(hours=1)
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"})
        whatsapp.on_approved(self.case, self.res)
        self.assertEqual([k for k, _ in self.kinds()], ["final", "final_en"])
        ids = {m["kind"]: m["id"] for m in whatsapp._state(self.case)["messages"] if m.get("id")}
        calls_before = len(self.calls)
        for _ in range(2):  # the same refusal delivered twice
            for kind in ("final", "final_en"):
                s = {"id": ids[kind], "status": "failed", "errors": [{"code": 131047}]}
                for case, m in whatsapp._status_update(s):
                    whatsapp._late_fallback(case, m)
        templates = [c for c in self.calls[calls_before:] if c[2]["type"] == "template"]
        self.assertEqual(len(templates), 1)
        self.assertEqual([(e["kind"], e["text"]) for e in whatsapp._state(self.case)["queue"]], [("final", HI), ("final_en", EN)])

    def test_a_late_owner_notification_falls_back_to_the_owner_template(self):
        n = whatsapp._log(self.case, {"dir": "out", "kind": "notify", "to": "owner", "text": "checked", "status": "sent", "id": "wamid.n"})
        case, m = whatsapp._status_update({"id": "wamid.n", "status": "failed", "errors": [{"code": 131047}]})[0]
        whatsapp._late_fallback(case, m)
        t = self.bodies()[-1]
        self.assertEqual((t["to"], t["template"]["name"]), (OWNER, "owner_update"))
        self.assertEqual([p["text"] for p in t["template"]["components"][0]["parameters"]], ["Gupta Traders", "1001", "hold Rs 100"])
        self.assertEqual(whatsapp._state(self.case)["queue"][0]["kind"], "notify")


class TwilioSend(SendBase):
    PROVIDER = "twilio"

    def test_the_template_goes_with_content_sid_and_variables(self):
        rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "template_sent")
        form = self.calls[0][2]
        self.assertEqual(form["ContentSid"], "HXhi")
        self.assertEqual(json.loads(form["ContentVariables"]), {"1": "1001", "2": "Rs 2,550", "3": "Rs 100"})
        self.assertNotIn("Body", form)

    def test_a_refused_free_text_falls_back(self):
        self.old[0]["at"] = self.ago(hours=1)
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"})
        real = self._fake_twilio

        def refuse_text(method, url, form=None):
            if "Body" in (form or {}):
                self.calls.append(("twilio", url, form))
                raise _http_error(400, TWILIO_LATE)
            return real(method, url, form)

        with mock.patch.object(whatsapp, "_twilio", refuse_text):
            rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "template_sent")
        self.assertEqual(self.calls[-1][2]["ContentSid"], "HXhi")


class InsideTheWindow(SendBase):
    def test_free_text_is_sent_exactly_as_before(self):
        self.old[0]["at"] = self.ago(hours=2)
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"})
        rec = whatsapp.on_approved(self.case, self.res)
        self.assertEqual(rec["status"], "sent")
        self.assertEqual([(c[2]["type"], c[2]["text"]["body"]) for c in self.calls], [("text", HI), ("text", EN)])
        self.assertEqual(self.kinds(), [("final", "sent"), ("final_en", "sent")])
        self.assertNotIn("queue", whatsapp._state(self.case))
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "already_sent")

    def test_no_hint_at_all_tries_free_text(self):
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": [], "state": "ready"})
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "sent")
        self.assertEqual(self.calls[0][2]["type"], "text")

    def test_another_failure_is_not_a_late_path(self):
        self.old[0]["at"] = self.ago(hours=1)
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "messages": self.old, "state": "ready"})
        self.refuse = _http_error(500, {"error": {"code": 1}})
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "send_failed")
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main()
