"""Pairing a misheard deal line with the bill by how its brand sounds (added 3 Dec 2026). Offline, no models.

The papers confirm each other: when speech-to-text garbles a brand ("Tetral" for Dettol) the deal line matches no
catalogue item, but the bill names the item clearly. Billkul pairs them only when a brand word sounds like the brand
of exactly one unpaired bill item and of no other catalogue item. Swaps, junk and shared brands still go to a person."""
from __future__ import annotations

import unittest

from billkul.decide import decide

DETTOL = {"sku": "SKU-DET-125", "name": "Dettol Original Soap 125g", "gst_rate": 18.0}


def matcher(text: str, alt: str | None = None) -> dict:
    """Bill lines are printed clearly and match; the misheard deal and slip lines match nothing (like set E)."""
    t = f"{text} {alt or ''}".lower()
    if "dettol" in t:
        return {"verdict": "matched", "sku": DETTOL["sku"], "name": DETTOL["name"], "confidence": 0.95, "why": ["test"],
                "gst_rate": DETTOL["gst_rate"]}
    return {"verdict": "no_match", "sku": None, "name": None, "confidence": 0.1, "why": [], "gst_rate": 0.0}


def papers(deal_item: str, roman: str, qty=6, rate=830.0, bill_rate=850.0) -> dict:
    line = {"item_text": deal_item, "item_text_roman": roman, "qty": qty, "unit": "peti", "rate": rate, "rate_basis": "stated",
            "offers": [rate], "evidence": f"{deal_item} {qty} peti rate {rate:g}", "evidence_found": True, "number_issues": []}
    return {"agreement": {"supplier_mention": None, "lines": [line], "credit_days": None, "freight_by": "not_mentioned",
                          "gst": "not_mentioned", "evidence": line["evidence"], "evidence_found": True, "issues": [], "source": "deal.txt"},
            "challan": {"supplier_mention": None, "date": None, "notes": None, "source": "challan.jpg",
                        "lines": [{"item_text": "DETTOL SOAP", "qty": qty, "unit": "peti", "evidence": f"DETTOL SOAP - {qty} peti",
                                   "evidence_found": True}]},
            "invoice": {"source": "invoice.pdf", "method": "table_parse", "invoice_no": "GT/2026/2001", "date": "30-11-2026",
                        "supplier_gstin": "23AAAPG1234M1Z5", "supplier_name": "Gupta Traders", "credit_days": 30, "freight": 0.0,
                        "taxable": qty * bill_rate, "tax": round(qty * bill_rate * 0.18, 2), "total": round(qty * bill_rate * 1.18, 2),
                        "arithmetic_ok": True,
                        "lines": [{"line": 1, "desc": "DETTOL ORIG SOAP 125G", "hsn": "3401", "qty": float(qty), "unit": "PETI",
                                   "rate": bill_rate, "gst_rate": 18.0, "amount": qty * bill_rate}]}}


class PairingBySound(unittest.TestCase):
    def test_misheard_brand_is_paired_with_the_bill_and_decided(self):
        d = decide(papers("टेट्टाल साबुन", "Tetral soap"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertFalse([q for q in d["questions"] if q["id"].startswith("pair:")])
        self.assertTrue(any(c["check"] == "deal_paired_by_sound" for c in d["checks"]))
        self.assertEqual(d["status"], "hold_and_claim")              # agreed 830, billed 850: the rate check now runs

    def test_a_different_product_is_still_asked(self):
        d = decide(papers("लक्स साबुन", "Lux soap"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertTrue(any(q["id"].startswith("pair:") for q in d["questions"]))

    def test_junk_is_still_asked(self):
        d = decide(papers("पेन्बेग", "Penbeg"), "SUP-GUPTA", {}, matcher=matcher)
        self.assertTrue(any(q["id"].startswith("pair:") for q in d["questions"]))


if __name__ == "__main__":
    unittest.main()
