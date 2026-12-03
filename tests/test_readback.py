"""Read-back of a voice deal (WA_READBACK=1): the message, the reply parser and the gate. Offline, no models.

The rule under test: the supplier is the other side of the deal, so a reply never sets a number on its own.
"haan" confirms only values the voice note supports; any other number is shown to the owner and not used."""
from __future__ import annotations

import unittest

from billkul import readback


def agreement(**ln) -> dict:
    base = {"item_text": "टाटा नमक", "item_text_roman": "Tata Salt", "qty": 10, "unit": "bag", "rate": 255,
            "rate_basis": "stated", "number_issues": []}
    base.update(ln)
    return {"lines": [base]}


class ComposeTest(unittest.TestCase):
    def test_one_item_shows_qty_and_rate(self):
        rb = readback.compose(agreement())
        self.assertIn("10 बैग", rb["text_hi"])
        self.assertIn("₹255", rb["text_hi"])
        self.assertEqual(rb["shown"], {"qty": 10.0, "rate": 255.0})

    def test_unsure_rate_offers_the_sound_options(self):
        rb = readback.compose(agreement(rate=20, rate_sound_options=[720, 6020], number_issues=["rate"]))
        self.assertIn("₹720 या ₹6,020", rb["text_hi"])
        self.assertNotIn("rate", rb["shown"])
        self.assertEqual(rb["options"]["rate"], [720.0, 6020.0])

    def test_same_as_last_time_is_said_not_guessed(self):
        rb = readback.compose(agreement(rate=None, rate_basis="same_as_last_time"))
        self.assertIn("पिछली बार वाला", rb["text_hi"])
        self.assertNotIn("rate", rb["shown"])

    def test_two_items_get_no_read_back(self):
        self.assertIsNone(readback.compose({"lines": [agreement()["lines"][0]] * 2}))


class ParseTest(unittest.TestCase):
    def test_yes_words(self):
        for t in ("haan", "Haan ji", "हाँ", "हां सही है", "ok", "bilkul sahi"):
            self.assertTrue(readback.parse_reply(t)["yes"], t)
            self.assertFalse(readback.parse_reply(t)["no"], t)

    def test_no_words(self):
        for t in ("nahi", "नहीं, 265 था", "galat hai"):
            self.assertTrue(readback.parse_reply(t)["no"], t)

    def test_numbers_in_digits_devanagari_digits_and_words(self):
        self.assertEqual(readback.parse_reply("२६५")["numbers"], [265.0])
        self.assertIn(255.0, readback.parse_reply("rate do sau pachpan")["numbers"])
        self.assertIn(1250.0, readback.parse_reply("1,250")["numbers"])

    def test_yes_is_not_found_inside_other_words(self):
        for t in ("chahiye", "आपने 265 कहा था", "यहाँ भेजो", "जीएसटी अलग", "रहा"):
            self.assertFalse(readback.parse_reply(t)["yes"], t)
        self.assertFalse(readback.parse_reply("नहींचाहिए")["no"])


class InterpretAndGateTest(unittest.TestCase):
    def result_with(self, *questions) -> dict:
        return {"decision": {"questions": list(questions)}}

    def test_haan_confirms_what_was_shown(self):
        res = readback.interpret(readback.compose(agreement()), readback.parse_reply("haan"))
        self.assertEqual(res["status"], "confirmed")
        self.assertEqual(res["values"], {"qty": 10.0, "rate": 255.0})

    def test_supplier_number_is_never_used_on_its_own(self):
        rb = readback.compose(agreement())
        res = readback.interpret(rb, readback.parse_reply("nahi, rate 265"))
        self.assertEqual(res["status"], "disputed")
        self.assertEqual(res["values"], {})
        self.assertEqual(res["supplier_says"], [265.0])
        q = {"id": "voice_rate:SKU-TSL-1K", "kind": "pick_rate", "options": ["255", "265"]}
        self.assertEqual(readback.gate(self.result_with(q), res, "टाटा नमक 10 बैग 255 वाला रेट"), {})

    def test_haan_never_settles_the_owners_voice_rate_question(self):
        # live run 2: 255 was heard as 250. The read-back shows the heard rate, so a careless "haan" proves nothing.
        rb = readback.compose(agreement(rate=250))
        res = readback.interpret(rb, readback.parse_reply("हाँ"))
        q = {"id": "voice_rate:SKU-TSL-1K", "kind": "pick_rate", "options": ["250", "255", "265"]}
        self.assertEqual(readback.gate(self.result_with(q), res, "टाटा नमक 10 बैग 250 वाला रेट"), {})

    def test_haan_with_another_number_is_not_a_yes(self):
        res = readback.interpret(readback.compose(agreement()), readback.parse_reply("haan bhai, 265"))
        self.assertEqual(res["status"], "disputed")
        self.assertEqual(res["values"], {})
        self.assertEqual(res["supplier_says"], [265.0])

    def test_qty_haan_is_used_only_when_the_voice_note_supports_it(self):
        res = readback.interpret(readback.compose(agreement(qty=10)), readback.parse_reply("haan"))
        q = {"id": "deal_qty:SKU-TSL-1K", "kind": "number", "options": []}
        self.assertEqual(readback.gate(self.result_with(q), res, "दस बैग टाटा नमक"), {"deal_qty:SKU-TSL-1K": "10"})
        self.assertEqual(readback.gate(self.result_with(q), res, "पेनबेग टाटा नमक"), {})

    def test_picking_one_of_the_offered_sound_options(self):
        rb = readback.compose(agreement(rate=20, rate_sound_options=[720, 6020], number_issues=["rate"]))
        res = readback.interpret(rb, readback.parse_reply("720"))
        self.assertEqual(res["values"]["rate"], 720.0)
        q = {"id": "deal_rate:SKU-TSL-1K", "kind": "number", "options": []}
        self.assertEqual(readback.gate(self.result_with(q), res, "सात सौ बीस रेट"), {"deal_rate:SKU-TSL-1K": "720"})

    def test_same_as_last_time_reply_must_be_an_offered_past_rate(self):
        rb = readback.compose(agreement(rate=None, rate_basis="same_as_last_time"))
        q = {"id": "rate:SKU-TSL-1K", "kind": "pick_rate", "options": ["255", "265"]}
        res = readback.interpret(rb, readback.parse_reply("255 wala"))
        self.assertEqual(readback.gate(self.result_with(q), res, "रेट पिछली बार वाला"), {"rate:SKU-TSL-1K": "255"})
        res = readback.interpret(rb, readback.parse_reply("280"))
        self.assertEqual(readback.gate(self.result_with(q), res, "रेट पिछली बार वाला"), {})


if __name__ == "__main__":
    unittest.main()
