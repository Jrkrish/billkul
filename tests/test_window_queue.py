"""WhatsApp 24-hour window: the queue of full texts, sent on the contact's next message (offline, no network).

Uses the fakes of tests.test_window and tests.test_window_send. Run: uv run python -m unittest tests.test_window_queue
"""
from __future__ import annotations

import json
import threading
import unittest
from unittest import mock

from billkul import whatsapp
from tests.test_window import META_LATE, OWNER, SUPPLIER, _http_error
from tests.test_window_send import EN, HI, SendBase


def incoming(sender: str, wa_id: str = "wamid.in1") -> dict:
    return {"from": sender, "id": wa_id, "type": "text", "text": {"body": "ji"}}


class QueueBase(SendBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(whatsapp, "_after_paper")  # the bill pipeline is not part of these tests
        p.start()
        self.addCleanup(p.stop)
        self.approved = True

    def approve_late(self):
        """Approve while the window is closed: the template goes out and the two texts wait."""
        if self.approved:
            (self.case / "out" / "approval.json").write_text("{}", encoding="utf-8")
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "template_sent")
        self.calls.clear()

    def texts_sent(self):
        return [c[2]["text"]["body"] for c in self.calls if c[2]["type"] == "text"]

    def queue(self):
        return [(e["kind"], e["status"]) for e in whatsapp._state(self.case)["queue"]]


class SentOnTheNextMessage(QueueBase):
    def test_the_queue_goes_out_in_order_and_only_once(self):
        self.approve_late()
        whatsapp.handle(incoming(SUPPLIER))
        self.assertEqual(self.texts_sent(), [HI, EN])  # Hindi first, then English
        self.assertEqual(self.queue(), [("final", "sent_from_queue"), ("final_en", "sent_from_queue")])
        self.assertEqual([m["status"] for m in whatsapp._state(self.case)["messages"]
                          if m.get("kind") in ("final", "final_en") and m.get("dir") == "out"],
                         ["sent_from_queue", "sent_from_queue"])
        whatsapp.handle(incoming(SUPPLIER, "wamid.in2"))
        self.assertEqual(self.texts_sent(), [HI, EN])  # nothing more
        self.assertEqual(whatsapp.on_approved(self.case, self.res)["status"], "already_sent")

    def test_two_messages_together_send_the_queue_once(self):
        self.approve_late()
        threads = [threading.Thread(target=whatsapp._flush_queue, args=(SUPPLIER,)) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.texts_sent(), [HI, EN])

    def test_another_contacts_message_does_not_send_this_queue(self):
        self.approve_late()
        whatsapp.handle(incoming(OWNER))
        self.assertEqual(self.texts_sent(), [])
        self.assertEqual(self.queue(), [("final", "waiting"), ("final_en", "waiting")])


class Dropped(QueueBase):
    def test_a_withdrawn_approval_drops_its_final_texts(self):
        self.approved = False  # no out/approval.json: the approval was withdrawn
        self.approve_late()
        whatsapp.handle(incoming(SUPPLIER))
        self.assertEqual(self.texts_sent(), [])
        q = whatsapp._state(self.case)["queue"]
        self.assertEqual([(e["status"], e["note"]) for e in q], [("dropped", "approval withdrawn")] * 2)


class RefusedAgain(QueueBase):
    def test_a_refusal_during_the_flush_keeps_the_text_waiting(self):
        self.approve_late()
        self.refuse = _http_error(400, META_LATE)
        whatsapp.handle(incoming(SUPPLIER))
        self.assertEqual(len(self.calls), 1)  # the English copy is not tried after the Hindi one was refused
        self.assertEqual(self.queue(), [("final", "waiting"), ("final_en", "waiting")])
        e = whatsapp._state(self.case)["queue"][0]
        self.assertEqual(e["last_refusal_status"], "window_closed")
        self.refuse = None
        self.calls.clear()
        whatsapp.handle(incoming(SUPPLIER, "wamid.in2"))  # the contact writes again; now it goes out
        self.assertEqual(self.texts_sent(), [HI, EN])
        self.assertEqual(self.queue(), [("final", "sent_from_queue"), ("final_en", "sent_from_queue")])


class OwnerQueue(QueueBase):
    def test_a_queued_owner_notification_goes_out_on_the_owners_next_message(self):
        whatsapp._queue_add(self.case, OWNER, "owner", [("Bill 1001 checked: hold Rs 100.", "notify")])
        whatsapp.handle(incoming(OWNER))
        self.assertEqual(self.texts_sent(), ["Bill 1001 checked: hold Rs 100."])
        self.assertEqual(self.queue(), [("notify", "sent_from_queue")])
        self.assertEqual(json.loads((self.case / "wa.json").read_text(encoding="utf-8"))["queue"][0]["to"], OWNER)


if __name__ == "__main__":
    unittest.main()
