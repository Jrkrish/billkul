"""Offline regression tests: no SIE key, no network, no private data. Run: uv run python -m unittest discover -s tests -v

Each test pins a failure found on 2 Dec 2026 (eval set C or the live WhatsApp runs), using hand-made deals and a
fake catalogue matcher, so it runs anywhere (GitHub Actions included)."""
from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from billkul import whatsapp
from billkul.decide import decide
from billkul.extract import check_agreement_numbers
from billkul.numbers import counts_by_unit, read_numbers

SALT = {"sku": "SKU-TSL-1K", "name": "Tata Salt Iodised 1kg", "gst_rate": 0.0}
KURKURE = {"sku": "SKU-KUR-90", "name": "Kurkure Masala Munch 90g", "gst_rate": 12.0}


def fake_match(text: str, alt: str | None = None) -> dict:
    """Catalogue matcher stand-in: plain keywords, no models. Junk words make 'no_match' (like the live run)."""
    t = f"{text} {alt or ''}".lower()
    hit = SALT if ("namak" in t or "salt" in t or "नमक" in t) and "penback" not in t else \
        KURKURE if "kurkure" in t else None
    if not hit:
        return {"verdict": "no_match", "sku": None, "name": None, "confidence": 0.2, "why": [], "gst_rate": 0.0}
    return {"verdict": "matched", "sku": hit["sku"], "name": hit["name"], "confidence": 0.9, "why": ["test"],
            "gst_rate": hit["gst_rate"]}


def deal(item: str, qty, rate, evidence: str, source: str = "deal.ogg", roman: str | None = None, **kw) -> dict:
    line = {"item_text": item, "item_text_roman": roman or item, "qty": qty, "unit": "bori", "rate": rate,
            "rate_basis": "stated", "offers": [rate] if rate else [], "evidence": evidence, "evidence_found": True, **kw}
    return {"supplier_mention": "Gupta", "lines": [line], "credit_days": None, "freight_by": "not_mentioned",
            "gst": "not_mentioned", "evidence": evidence, "evidence_found": True, "issues": [], "source": source}


def papers(agreement: dict, qty=10, bill_rate=265.0, item="Tata namak 1kg") -> dict:
    return {"agreement": agreement,
            "challan": {"supplier_mention": "Gupta", "date": "30/11/26", "notes": None, "source": "challan.jpg",
                        "lines": [{"item_text": item, "qty": qty, "unit": "bori", "evidence": f"{item} - {qty} bori",
                                   "evidence_found": True}]},
            "invoice": {"source": "invoice.pdf", "method": "table_parse", "invoice_no": "GT/2026/1051", "date": "30-11-2026",
                        "supplier_gstin": "23AAAPG1234M1Z5", "supplier_name": "Gupta Traders", "credit_days": 30,
                        "freight": 0.0, "taxable": qty * bill_rate, "tax": 0.0, "total": qty * bill_rate, "arithmetic_ok": True,
                        "lines": [{"line": 1, "desc": "TATA SALT 1KG", "hsn": "2501", "qty": float(qty), "unit": "BAG",
                                   "rate": bill_rate, "gst_rate": 0.0, "amount": qty * bill_rate}]}}


class Numbers(unittest.TestCase):
    def test_spoken_numbers(self):
        cases = {
            "maggi 12 wala pachees peti": [12, 25],          # set C: model wrote 50
            "parle g bada tees carton": [30],                # set C: model wrote 3
            "Parle G bada bees carton... good day das carton": [20, 10],
            "red label chai chhe peti": [6],                 # set C: model wrote 3
            "Tata namak das bori, two fifty five rate": [10, 255],
            "do sau pachpan wala rate": [255],
            "Fortune tel barah tin, ikkees sau nabbe rate": [12, 2190],
            "cheeni chhah bori, do hazaar pachaas": [6, 2050],
            "दो सौ पचपन वाला रेट, पच्चीस पेटी": [255, 25],
            "clinic plus ladi sau": [100],
            "saadhe teen sau": [350],
            "aapke saath kaam karke accha laga": [],         # "saath" (with) is not 60 here
            "main do minute mein aata hoon": [],             # "do" (give/two) alone is not a number
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(read_numbers(text), [float(x) for x in want])

    def test_counts_next_to_units(self):
        self.assertEqual(counts_by_unit("Aashirvaad aata das kilo wala tees katta"), [30.0])  # 10 kg is a pack size
        self.assertEqual(counts_by_unit("kaju das carton ... 720"), [10.0])


class DealNumbers(unittest.TestCase):
    def test_wrong_qty_word_is_repaired_by_code(self):
        # set C c01: "pachees peti" (25) came back as 50
        ag = deal("maggi 12 wala", 50, 415, "maggi 12 wala pachees peti... chalo 415")
        check_agreement_numbers(ag, "maggi 12 wala pachees peti bhejo... maggi 425... chalo 415")
        ln = ag["lines"][0]
        self.assertEqual((ln["qty"], ln["qty_model"], ln.get("qty_fixed_by_code")), (25.0, 50, True))
        self.assertEqual(ln["number_issues"], [])

    def test_rate_not_in_the_words_is_asked_not_used(self):
        ag = deal("tata namak", 10, 252, "tata namak das bori, 255 wala rate")
        source = "tata namak das bori, 255 wala rate"
        check_agreement_numbers(ag, source)
        self.assertEqual(ag["lines"][0]["number_issues"], ["rate"])
        d = decide(papers(ag), "SUP-GUPTA", {}, matcher=fake_match)
        self.assertEqual(d["status"], "needs_answer")
        self.assertIn("deal_rate:SKU-TSL-1K", [q["id"] for q in d["questions"]])
        d = decide(papers(ag), "SUP-GUPTA", {"deal_rate:SKU-TSL-1K": "255"}, matcher=fake_match)
        self.assertEqual((d["status"], d["payment_voucher"]["withheld"]), ("hold_and_claim", 100.0))


class LiveFailures(unittest.TestCase):
    """The three faults found on real WhatsApp on 2 Dec 2026."""

    def test_run1_unmatched_deal_line_is_shown_not_dropped(self):
        # speech-to-text heard "ten bag" as "पेन्बेग"; the deal line matched nothing and used to vanish
        ag = deal("पेनबेग, टाटानमक", None, 255, "पेनबेग, टाटानमक, 255 अलारेट", roman="Penback, Tata Namak")
        d = decide(papers(ag), "SUP-GUPTA", {}, matcher=fake_match)
        qid = "pair:पेनबेग, टाटानमक"
        self.assertEqual([q["id"] for q in d["questions"]], [qid])
        self.assertIn("Rs 255", d["questions"][0]["text"])
        yes = decide(papers(ag), "SUP-GUPTA", {qid: "yes"}, matcher=fake_match)
        self.assertEqual((yes["status"], yes["payment_voucher"]["withheld"], yes["payment_voucher"]["amount"]),
                         ("hold_and_claim", 100.0, 2550.0))

    def test_run2_misheard_voice_rate_is_confirmed_by_the_owner(self):
        # "255 wala rate" heard as "250"; past bills for salt were 255 and 265, the new bill 265
        ag = deal("दस बैग टाटा नमक", 10, 250, "दस बैग टाटा नमक 250 वाले रेट")
        d = decide(papers(ag), "SUP-GUPTA", {}, matcher=fake_match)
        q = [q for q in d["questions"] if q["id"] == "voice_rate:SKU-TSL-1K"]
        self.assertTrue(q and q[0]["audience"] == "owner")
        self.assertEqual(q[0]["options"], ["250", "255", "265"])
        ok = decide(papers(ag), "SUP-GUPTA", {"voice_rate:SKU-TSL-1K": "255"}, matcher=fake_match)
        self.assertEqual(ok["payment_voucher"]["withheld"], 100.0)

    def test_voice_rate_matching_the_bill_needs_no_question(self):
        ag = deal("kurkure", 14, 440, "kurkure chaudah carton 440")
        p = papers(ag, qty=14, bill_rate=440.0, item="kurkure")
        p["invoice"]["lines"][0]["desc"] = "KURKURE 90G"
        d = decide(p, "SUP-GUPTA", {}, matcher=fake_match)
        self.assertNotIn("voice_rate:SKU-KUR-90", [q["id"] for q in d["questions"]])

    def test_run3_two_approvals_at_once_send_one_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "wa_test_case"
            case.mkdir()
            (case / "wa.json").write_text(json.dumps({"supplier_id": "SUP-GUPTA", "state": "ready", "messages": []}),
                                          encoding="utf-8")
            sent = []
            orig_cfg, orig_send, orig_cases = whatsapp.cfg, whatsapp.send_text, whatsapp.CASES

            def slow_send(to, text, c, kind, guard_context=None):
                time.sleep(0.3)  # a real send takes about a second; widen the window
                rec = {"dir": "out", "at": "now", "to": "supplier", "kind": kind, "status": "sent", "text": text}
                sent.append(rec)
                whatsapp._log(c, rec)
                return rec

            whatsapp.cfg = lambda: {**orig_cfg(), "WA_CONTACTS": "919999999999=SUP-GUPTA"}
            whatsapp.send_text = slow_send
            whatsapp.CASES = Path(tmp)  # only this test's case: real cases/ must not decide the 24-hour window here
            try:
                result = {"reply": {"status": "waiting_for_approval", "text_hi": "नमस्ते, Rs 100 का क्रेडिट नोट भेजें।"}}
                outs: list = []
                ts = [threading.Thread(target=lambda: outs.append(whatsapp.on_approved(case, result))) for _ in range(2)]
                [t.start() for t in ts]
                [t.join() for t in ts]
            finally:
                whatsapp.cfg, whatsapp.send_text, whatsapp.CASES = orig_cfg, orig_send, orig_cases
            self.assertEqual(len(sent), 1)
            self.assertEqual(sorted(o["status"] for o in outs), ["already_sent", "sent"])


class VoiceReader(unittest.TestCase):
    def test_segment_without_end_time_does_not_crash(self):
        """Found 4 Dec 2026: Whisper returned a segment with "end": None on 9 of 24 native-speaker clips, and the
        whole voice read crashed, so the bill could not be checked."""
        from billkul.readers import _segments
        text, segs = _segments({"data": {"segments": [{"start": 0.0, "end": None, "text": " 1963 में बाँध बनने के बाद "}]}})
        self.assertEqual(text, "1963 में बाँध बनने के बाद")
        self.assertEqual(segs[0]["end"], 0)


if __name__ == "__main__":
    unittest.main()
