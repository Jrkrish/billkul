"""WhatsApp 24-hour window: owner notifications, the undo notice and the outcome shown on the screen (offline).

Uses the fakes of tests.test_window and tests.test_window_send. Run: uv run python -m unittest tests.test_window_owner
"""
from __future__ import annotations

import json
import unittest

from billkul import memory, server, whatsapp
from memory_kit import ServerCase, papers
from tests.test_window import OWNER
from tests.test_window_send import SendBase


class OwnerLate(SendBase):
    def setUp(self):
        super().setUp()
        from billkul import reply
        # offline: an owner notification is guarded, and the guard model must not be called here (CI has no key or cache)
        self.addCleanup(setattr, reply, "guard", reply.guard)
        reply.guard = lambda text, context="": {"ok": True, "verdict": "Safe"}

    def test_a_late_owner_notification_sends_the_owner_template(self):
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "state": "ready", "messages": self.old + [
            {"dir": "in", "from": "owner", "at": self.ago(hours=30)}]})
        rec = whatsapp.notify_owner(self.case, "Billkul: bill 1001 checked. Hold Rs 100.", "hold Rs 100")
        self.assertEqual(rec["status"], "template_sent")
        self.assertEqual(len(self.calls), 1)  # no free text was tried
        body = self.bodies()[0]
        self.assertEqual((body["to"], body["template"]["name"], body["template"]["language"]["code"]), (OWNER, "owner_update", "en"))
        self.assertEqual([p["text"] for p in body["template"]["components"][0]["parameters"]],
                         ["Gupta Traders", "1001", "hold Rs 100"])
        q = whatsapp._state(self.case)["queue"]
        self.assertEqual([(e["kind"], e["role"], e["status"]) for e in q], [("notify", "owner", "waiting")])

    def test_an_open_window_sends_the_free_text(self):
        whatsapp._save(self.case, {"supplier_id": "SUP-GUPTA", "state": "ready", "messages": [
            {"dir": "in", "from": "owner", "at": self.ago(hours=1)}]})
        rec = whatsapp.notify_owner(self.case, "Billkul: bill 1001 checked.", "pay Rs 2,550")
        self.assertEqual(rec["status"], "sent")
        self.assertEqual([c[2]["type"] for c in self.calls], ["text"])
        self.assertEqual(self.calls[0][2]["text"]["body"], "Billkul: bill 1001 checked.")

    def test_the_status_words_come_from_the_decision(self):
        d = self.res["decision"]
        self.assertEqual(whatsapp._status_words(d), "hold Rs 100")
        d.update(status="pay")
        self.assertEqual(whatsapp._status_words(d), "pay Rs 2,550")
        d.update(status="ask")
        self.assertEqual(whatsapp._status_words(d), "question open")


class UndoNotice(ServerCase):
    def approved_case(self, cid: str, log: list[dict] | None, approval_status: str = "not_sent"):
        case = self.make_case(cid, papers(850.0, bill_no="GT/2026/3100", date="30-11-2026"))
        self.sent = {"status": approval_status} if approval_status else None
        self.approve(case)
        if log is not None:
            (case / "wa.json").write_text(json.dumps({"supplier_id": "SUP-GUPTA", "messages": log}), encoding="utf-8")
        return case

    def test_withdraw_counts_a_final_sent_from_the_queue(self):
        case = self.approved_case("wa_t1", [{"dir": "out", "kind": "final", "status": "sent_from_queue"}])
        memory.withdraw(case)
        self.assertTrue(self.server._load_view(case)["undo_notice"]["message_sent"])

    def test_withdraw_counts_a_sent_final_template(self):
        case = self.approved_case("wa_t1", [{"dir": "out", "kind": "final_template", "status": "sent"}])
        memory.withdraw(case)
        self.assertTrue(self.server._load_view(case)["undo_notice"]["message_sent"])

    def test_withdraw_ignores_a_template_that_was_not_sent_and_a_waiting_text(self):
        case = self.approved_case("wa_t1", [{"dir": "out", "kind": "final_template", "status": "window_closed_no_template"},
                                            {"dir": "out", "kind": "final", "status": "window_closed"}])
        memory.withdraw(case)
        self.assertIsNone(self.server._load_view(case)["undo_notice"])

    def test_the_approval_record_status_counts_too(self):
        case = self.approved_case("wa_t1", None, "template_sent")
        self.assertEqual(self.approval(case)["whatsapp"]["status"], "template_sent")
        memory.withdraw(case)
        self.assertTrue(self.server._load_view(case)["undo_notice"]["message_sent"])

    def approval(self, case) -> dict:
        return json.loads((case / "out" / "approval.json").read_text(encoding="utf-8"))

    def test_the_view_carries_the_outcome_from_the_live_log(self):
        case = self.approved_case("wa_t1", [out("final", "window_closed"), out("final_template", "sent")], "sent")
        self.assertEqual(self.server._load_view(case)["final_outcome"]["status"], "template_sent")
        memory.withdraw(case)
        self.assertIsNone(self.server._load_view(case)["final_outcome"])

    def test_the_approval_record_carries_the_late_statuses(self):
        for i, status in enumerate(("template_sent", "window_closed_no_template")):
            case = self.approved_case(f"wa_t{i + 1}", None, status)
            self.assertEqual(self.approval(case)["whatsapp"]["status"], status)


def approved(wa_status: str, messages: list[dict] | None, queue: list[dict] | None = None, note: str | None = None) -> dict:
    """A bill as the screen reads it: an approval record plus the live log (None when there is no log)."""
    return {"approval": {"action": "approve", "whatsapp": {"status": wa_status, "note": note}},
            "whatsapp": None if messages is None else {"messages": messages, "queue": queue or []}}


def out(kind: str, status: str, **kw) -> dict:
    return {"dir": "out", "kind": kind, "status": status, **kw}


class FinalOutcome(unittest.TestCase):
    def test_nothing_without_an_approval_or_a_message(self):
        self.assertIsNone(server._final_outcome({"approval": None, "whatsapp": None}))
        self.assertIsNone(server._final_outcome({"approval": {"action": "reject"}, "whatsapp": None}))
        self.assertIsNone(server._final_outcome({"approval": {"action": "approve"}, "whatsapp": None}))

    def test_sent_and_sent_from_the_queue_mean_sent(self):
        for status in ("sent", "sent_from_queue"):
            with self.subTest(status=status):
                self.assertEqual(server._final_outcome(approved("sent", [out("final", status)]))["status"], "sent")

    def test_a_refusal_after_the_approval_record_said_sent_is_not_shown_as_sent(self):
        r = approved("sent", [out("final", "window_closed"), out("final_template", "sent")],
                     [{"kind": "final", "status": "waiting"}])
        self.assertEqual(server._final_outcome(r)["status"], "template_sent")

    def test_the_queue_alone_can_show_that_the_text_went_out(self):
        r = approved("template_sent", [out("final_template", "sent")], [{"kind": "final", "status": "sent_from_queue"}])
        self.assertEqual(server._final_outcome(r)["status"], "sent")

    def test_a_template_that_was_not_set_up_says_so(self):
        r = approved("window_closed_no_template", [out("final_template", "window_closed_no_template",
                                                      note="the 24-hour window is closed and no template is set up; nothing was sent")])
        self.assertEqual(server._final_outcome(r), {"status": "window_closed_no_template", "template_missing": True,
                                                    "note": "the 24-hour window is closed and no template is set up; nothing was sent"})

    def test_texts_only_queued_do_not_say_a_template_is_missing(self):
        r = approved("window_closed_no_template", [], [{"kind": "final", "status": "waiting"}],
                     note="the 24-hour window is closed and there is nothing to fill a template with; the message waits")
        o = server._final_outcome(r)
        self.assertEqual((o["status"], o["template_missing"]), ("window_closed_no_template", False))

    def test_without_a_log_the_approval_record_is_used(self):
        self.assertEqual(server._final_outcome(approved("sent", None))["status"], "sent")
        self.assertEqual(server._final_outcome(approved("already_sent", None))["status"], "sent")
        self.assertEqual(server._final_outcome(approved("send_failed", None, note="boom"))["status"], "send_failed")
        self.assertEqual(server._final_outcome(approved("template_sent", None))["status"], "template_sent")


if __name__ == "__main__":
    unittest.main()
