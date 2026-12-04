"""A rate heard only in a voice note never decides money alone (added 3 Dec 2026, after voice set F). Offline.

On set F's WhatsApp voice notes Whisper dropped "sau" from prices (1,260 read as 12) and, with no purchase history,
nothing confirmed the rate, so Billkul held almost whole bills. Now: no recent bill to compare and a bill showing a
different rate -> the owner confirms the rate; a voice deal whose rate was not heard -> the owner is asked."""
from __future__ import annotations

import unittest

from billkul.decide import decide

DETTOL = {"sku": "SKU-DET-125", "name": "Dettol Original Soap 125g", "gst_rate": 18.0}   # no purchase history


def matcher(text: str, alt: str | None = None) -> dict:
    return {"verdict": "matched", "sku": DETTOL["sku"], "name": DETTOL["name"], "confidence": 0.95, "why": ["test"],
            "gst_rate": DETTOL["gst_rate"]}


def papers(rate, source="deal.ogg", qty=6, bill_rate=850.0, basis="stated") -> dict:
    line = {"item_text": "Dettol sabun", "item_text_roman": "Dettol soap", "qty": qty, "unit": "peti", "rate": rate,
            "rate_basis": basis, "offers": [rate] if rate else [], "evidence": "Dettol sabun chhah peti", "evidence_found": True,
            "number_issues": []}
    return {"agreement": {"supplier_mention": None, "lines": [line], "credit_days": None, "freight_by": "not_mentioned",
                          "gst": "not_mentioned", "evidence": line["evidence"], "evidence_found": True, "issues": [], "source": source},
            "challan": {"supplier_mention": None, "date": None, "notes": None, "source": "challan.jpg",
                        "lines": [{"item_text": "DETTOL SOAP", "qty": qty, "unit": "peti", "evidence": f"DETTOL SOAP - {qty} peti",
                                   "evidence_found": True}]},
            "invoice": {"source": "invoice.pdf", "method": "table_parse", "invoice_no": "GT/2026/3001", "date": "30-11-2026",
                        "supplier_gstin": "23AAAPG1234M1Z5", "supplier_name": "Gupta Traders", "credit_days": 30, "freight": 0.0,
                        "taxable": qty * bill_rate, "tax": round(qty * bill_rate * 0.18, 2), "total": round(qty * bill_rate * 1.18, 2),
                        "arithmetic_ok": True,
                        "lines": [{"line": 1, "desc": "DETTOL ORIG SOAP 125G", "hsn": "3401", "qty": float(qty), "unit": "PETI",
                                   "rate": bill_rate, "gst_rate": 18.0, "amount": qty * bill_rate}]}}


class VoiceRateNeedsASecondSource(unittest.TestCase):
    def test_misheard_rate_with_no_history_is_asked_not_held(self):
        d = decide(papers(12.0), "SUP-GUPTA", {}, matcher=matcher)              # "barah sau saath" read as 12
        q = [x for x in d["questions"] if x["id"] == "voice_rate:SKU-DET-125"]
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["kind"], "number")                                  # the owner types it: it may be neither number
        self.assertEqual(d["status"], "needs_answer")
        answered = decide(papers(12.0), "SUP-GUPTA", {"voice_rate:SKU-DET-125": "830"}, matcher=matcher)
        self.assertEqual(answered["status"], "hold_and_claim")
        self.assertAlmostEqual(answered["payment_voucher"]["withheld"], 6 * 20 * 1.18, places=2)

    def test_rate_matching_the_bill_needs_no_question(self):
        d = decide(papers(850.0), "SUP-GUPTA", {}, matcher=matcher)
        self.assertFalse([x for x in d["questions"] if x["id"].startswith("voice_rate:")])
        self.assertEqual(d["status"], "pay")

    def test_a_text_chat_is_unchanged(self):
        d = decide(papers(830.0, source="deal.txt"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertFalse([x for x in d["questions"] if x["id"].startswith("voice_rate:")])
        self.assertEqual(d["status"], "hold_and_claim")

    def test_a_voice_deal_with_no_rate_heard_is_asked(self):
        d = decide(papers(None), "SUP-GUPTA", {}, matcher=matcher)
        self.assertTrue([x for x in d["questions"] if x["id"] == "deal_rate:SKU-DET-125"])
        self.assertEqual(d["status"], "needs_answer")


if __name__ == "__main__":
    unittest.main()
