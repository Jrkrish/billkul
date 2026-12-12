"""A till receipt prints "CGST 9%" and "SGST 9%", and the model gave 9 as the GST rate of each line: a claim then got half its GST
(found with the product version on 11 Dec 2026). 2.5, 9 and 14 are never a whole GST rate on goods, only one half of 5, 18 and 28."""
from __future__ import annotations

import unittest
from unittest import mock

from billkul import extract


def read(rates, fallback=True):
    lines = [{"desc": f"ITEM {i}", "hsn": None, "qty": 10.0, "unit": "PCS", "rate": 100.0, "gst_rate": r, "amount": 1000.0} for i, r in enumerate(rates, 1)]
    llm = {"supplier_name": "X", "supplier_gstin": None, "invoice_no": "B/1", "date": None, "credit_days": None, "lines": lines, "freight": 0.0, "taxable": 1000.0 * len(rates), "tax": None, "total": None}
    md = "" if fallback else "| 1 | ITEM 1 | 1234 | 10 | PCS | 100.00 | %s | 1000.00 |\n" % rates[0]
    with mock.patch.object(extract, "_llm_json", return_value=llm):
        return [ln["gst_rate"] for ln in extract.extract_invoice({"source": "x.pdf", "text": "Invoice No: B/1", "markdown": md})["lines"]]


class HalfGst(unittest.TestCase):
    def test_a_half_rate_is_made_whole(self):
        self.assertEqual(read([9, 2.5, 14]), [18, 5, 28])

    def test_a_whole_rate_stays(self):
        for r in (0, 5, 12, 18, 28, 40, None):
            with self.subTest(r):
                self.assertEqual(read([r]), [r])

    def test_the_printed_table_too(self):
        self.assertEqual(read([9], fallback=False), [18])
        self.assertEqual(read([18], fallback=False), [18])


if __name__ == "__main__":
    unittest.main()
