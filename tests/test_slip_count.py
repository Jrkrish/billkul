"""The count on a delivery slip is never the pack size. Found by the drawn product test (11 Dec 2026): "tile grout 1 kg - 50"
was read as 1 packet, and 49 looked missing. Offline: the model's wrong answer is given, the code has to put it right."""
from __future__ import annotations

import unittest
from unittest import mock

from billkul import extract


def read(text: str, item: str, qty) -> float | None:
    rec = {"supplier_mention": None, "date": None, "notes": None, "lines": [{"item_text": item, "qty": qty, "unit": None, "evidence": item}]}
    with mock.patch.object(extract, "_llm_json", return_value=rec):
        return extract.extract_challan({"text": text, "source": "challan.txt"})["lines"][0]["qty"]


class SlipCount(unittest.TestCase):
    def test_the_number_after_the_dash_is_the_count(self):
        for line, item, wrong, right in (("tile grout 1 kg - 50", "tile grout 1 kg", 1, 50), ("GI nipple 1/2 - 12", "GI nipple 1/2", 1, 12), ("door closer 60 kg - 15", "door closer", 60, 15),
                                         ("white cement 5 kg - 6", "white cement", 5, 6), ("Fortune 15 ltr tin - 10", "Fortune 15 ltr tin", 15, 10), ("Maggi 12 wala - 38 peti", "Maggi 12 wala", 12, 38),
                                         ("tape 5m : 54 pcs", "tape 5m", 5, 54), ("MCB 32A DP = 15", "MCB 32A DP", 32, 15), ("Parle G chhota - 10 carton (2 kam)", "Parle G chhota", 2, 10)):
            with self.subTest(line):
                self.assertEqual(read("Delivery slip\n" + line + "\ndt 11/12", item, wrong), right)

    def test_without_a_dash_a_size_is_still_not_a_count(self):
        for line, item, wrong, right in (("tape 5m 54", "tape", 5, 54), ("LED batten 20W 30 pcs", "LED batten", 20, 30), ("pipe wrench 14 inch 6", "pipe wrench", 14, 6)):
            with self.subTest(line):
                self.assertEqual(read(line, item, wrong), right)

    def test_a_right_reading_stays(self):
        for line, item, qty in (("Tata namak - 10 bori", "Tata namak", 10), ("sand 4 trolley", "sand", 4), ("glass 8mm 120 sqft", "glass 8mm", 120), ("plain words only", "plain words", None)):
            with self.subTest(line):
                self.assertEqual(read(line, item, qty), qty)


def table(text: str, rows: list[tuple[str, float | None]]) -> list[dict]:
    rec = {"supplier_mention": None, "date": None, "notes": None, "lines": [{"item_text": i, "qty": q, "unit": "PCS", "evidence": i} for i, q in rows]}
    with mock.patch.object(extract, "_llm_json", return_value=rec):
        return extract.extract_challan({"text": text, "source": "challan.jpg"})["lines"]


class PhotographedTable(unittest.TestCase):
    """The photo reader gives a printed table one cell per line, so an item's line holds only its name. The size in the name was then taken
    for the count on 3 of 4 bills (live WhatsApp run, 11 Dec 2026)."""
    HEAD = "# Jaiswal Paint Centre\n## DELIVERY CHALLAN\nTo: Lakshmi Hardware Date: 06-12-2026\nSr\nItem\nQty delivered\n"
    NAMES = ["GI NIPPLE 1/2 INCH", "CEILING FAN 48 INCH", "WOOD PRIMER 4L", "SINK COCK LONG", "SPANNER SET 8 PCS"]
    QTY = [5, 75, 46, 12, 10]
    AFTER = HEAD + "\n".join(f"{i}\n{n}\n{q} PCS" for i, (n, q) in enumerate(zip(NAMES, QTY), 1)) + "\nReceived by: ____"
    APART = HEAD + "\n".join(f"{i}\n{n}\n{q}\nPCS" for i, (n, q) in enumerate(zip(NAMES, QTY), 1))
    BARE = HEAD + "\n".join(f"{i}\n{n}\n{q}" for i, (n, q) in enumerate(zip(NAMES, QTY), 1))
    FIRST = HEAD + "\n".join(f"{q} PCS\n{n}" for n, q in zip(NAMES, QTY)) + "\nReceived by: ____"
    NUMBERED = HEAD + "\n".join(f"{i}. {n}\n{q} PCS" for i, (n, q) in enumerate(zip(NAMES, QTY), 1))

    def test_a_right_count_is_never_replaced_by_a_size(self):
        for text in (self.AFTER, self.APART, self.BARE, self.FIRST, self.NUMBERED):
            with self.subTest(text[-60:]):
                self.assertEqual([x["qty"] for x in table(text, list(zip(self.NAMES, self.QTY)))], self.QTY)

    def test_a_size_given_as_the_count_is_put_right(self):
        wrong = [1, 48, 4, 12, 8]
        for text in (self.AFTER, self.APART, self.FIRST, self.NUMBERED):
            with self.subTest(text[-60:]):
                self.assertEqual([x["qty"] for x in table(text, list(zip(self.NAMES, wrong)))], self.QTY)

    def test_when_the_slip_does_not_make_it_plain_a_person_is_asked(self):
        got = table(self.BARE, [(n, q) for n, q in zip(self.NAMES, [1, 48, 4, 12, 8])])
        self.assertEqual([x["qty"] for x in got], [None, None, None, 12, None]); self.assertTrue(got[1]["qty_unsure"])

    def test_a_line_that_says_its_own_count_is_left_alone(self):
        """Sets B and C: the model gives the whole line as the item (the gate caught this on 11 Dec 2026)."""
        for line, q in (("- Nescafe 50g - 3 peti", 3), ("Horlicks 500g 5 jar", 5), ("Dettol 2 peti", 2), ("Maggi 12 wala 38 peti", 38)):
            with self.subTest(line):
                got = table(f"Delivery slip\n{line}\ndt 11/12/2026\nTotal 1 item, 2 loose", [(line.lstrip("- "), q)]); self.assertEqual((got[0]["qty"], got[0].get("qty_unsure")), (q, None))

    def test_a_count_like_its_own_size_stays(self):
        got = table("Item\nQty\nPADLOCK 50MM\n50 PCS\nROLLER 9 INCH\n9 PCS", [("PADLOCK 50MM", 50), ("ROLLER 9 INCH", 9)]); self.assertEqual([x["qty"] for x in got], [50, 9]); self.assertTrue(got[0]["count_plain"])


if __name__ == "__main__":
    unittest.main()
