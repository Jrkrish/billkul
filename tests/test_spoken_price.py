"""Prices that speech-to-text bent, heard by how they are said. Offline: no SIE call in here.

The transcripts are what Whisper on SIE really wrote for voice notes of sets D, E and F, which were used to build the
reader. They guard against breaking it; they are not evidence of accuracy (that is set G, eval/SPOKEN_PRICE_RULE.md)."""
from __future__ import annotations

import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from billkul import pipeline, spoken_price
from billkul.decide import decide
from billkul.spoken_price import offer, rank, sounds, spoken
from tests.test_voice_rate_rule import matcher, papers

VR, DR = "voice_rate:SKU-DET-125", "deal_rate:SKU-DET-125"


class Hearing(unittest.TestCase):
    def test_bent_prices(self):
        for text, price in (("रेट अताइस साथ सटार।", 2870), ("रेट, सत्रा साथ बीस", 1720), ("रेट तीन साव पैन साथ", 365),
                            ("रेट, तुरिशात, सा पचास, अमलगी, तीन पेट।", 6350), ("कार्टून टीन सा साथ रेट", 360),
                            ("25 कार्टून चार सा अट्टीस वाला रेट", 438), ("10 पेटी 1050 860 रेट", 860),
                            ("છૌદા કાટાન ચાર સા છાલીસ રેટ", 440)):
            with self.subTest(text):
                self.assertEqual(offer([text])[0], price)

    def test_a_clearly_said_price_is_heard_as_itself(self):
        from billkul.numbers import _HI
        dev = {n: d.split()[0] for n, _, _, d in _HI}
        for p in range(110, 9990, 130):   # 76 prices
            h, r = divmod(p, 100)
            if h % 10 == 0:
                said = f"{dev[h // 10]} हज़ार" + (f" {dev[r]}" if r else "")
            else:
                said = f"{dev[h]} सौ" + (f" {dev[r]}" if r else "")
            with self.subTest(p, said=said):
                self.assertIn(p, offer([f"पेटी भेजो, रेट {said}।"]))

    def test_the_words_after_the_price_stay_out_of_it(self):
        """Found by the regression gate on demo case01: "420 फाइनल" was offered as 455 (pachpan) first."""
        for text, price in (("मैगी 40 पेटी भेज दीजिए, रेट 420 फाइनल, पेमेंट 30 दिन में करेंगे", 420),
                            ("रेट चार सौ बीस फाइनल, पेमेंट तीस दिन में", 420), ("रेट छह सौ पचास, पंद्रह दिन में पेमेंट", 650),
                            ("रेट 400 अतारा, भेज दो", 418), ("रेट नौ सौ दस पक्का", 910)):
            with self.subTest(text):
                self.assertEqual(offer([text])[0], price)

    def test_no_price_said_means_nothing_offered(self):
        for text in ("गुप्ता जी, मैगी बारा वाला बीस पेटी भेज दीजिये।", "फॉर्च्यून तेल बारा टिन, रेट पिछली बार वाला।",
                     "चीनी दस बोरी भेजो, रेट बाद में बताना", "सर्फ एक्सेल पंद्रह पेटी, वही पुराना रेट", "", "ॐ ॐ ॐ ॐ"):
            with self.subTest(text):
                self.assertEqual(offer([text]), [])

    def test_at_most_three_and_readings_vote(self):
        one = ["रेट बारा साथ"]
        self.assertLessEqual(len(offer(one)), 3)
        self.assertEqual(offer(one + ["रेट बारा सौ साठ", "रेट बारा सा साठ"])[0], 1260)

    def test_the_reader_is_never_given_the_bill(self):
        self.assertEqual(list(inspect.signature(spoken_price.hear_price).parameters), ["path"])
        self.assertEqual(list(inspect.signature(rank).parameters), ["texts", "top"])
        self.assertNotIn("invoice", inspect.getsource(spoken_price))

    def test_sounds(self):
        self.assertEqual(sounds("अताइस"), "atais")
        self.assertEqual(sounds("છાલીસ"), sounds("छालीस"))   # Gujarati script, same sounds
        self.assertEqual(spoken(1260), "barahsosat")


def heard(p, prices, **kw) -> dict:
    x = papers(p, **kw)
    if prices is not None:
        x["agreement"]["lines"][0]["heard_prices"] = prices
    return x


def outcome(d: dict) -> dict:
    """What the owner sees and what is paid, without the copy of the papers kept beside it."""
    return {k: d.get(k) for k in ("status", "questions", "checks", "payment_voucher", "debit_note")}


class Asking(unittest.TestCase):
    """The prices heard are offered to the owner. They never decide anything."""

    def q(self, d, qid):
        return next((x for x in d["questions"] if x["id"] == qid), None)

    def test_offered_best_first_with_typing_still_possible(self):
        d = decide(heard(12.0, [830.0, 838.0, 828.0]), "SUP-GUPTA", {}, matcher=matcher)
        q = self.q(d, VR)
        self.assertEqual((q["kind"], q["options"], q["type_it"]), ("pick_rate", ["830", "838", "828"], True))
        self.assertIn("Rs 830", q["text"])
        self.assertEqual(d["status"], "needs_answer")

    def test_nothing_is_decided_even_when_the_first_price_is_the_billed_one(self):
        d = decide(heard(12.0, [850.0, 830.0]), "SUP-GUPTA", {}, matcher=matcher)   # the bill says 850
        self.assertEqual(d["status"], "needs_answer")
        self.assertIsNotNone(self.q(d, VR))

    def test_a_tapped_or_a_typed_price_is_what_counts(self):
        for ans in ("830", "835"):
            d = decide(heard(12.0, [838.0, 830.0]), "SUP-GUPTA", {VR: ans}, matcher=matcher)
            self.assertAlmostEqual(d["payment_voucher"]["withheld"], 6 * (850 - int(ans)) * 1.18, places=2)

    def test_misheard_offers_are_not_called_final_after_an_answer(self):
        ex = papers(18.0)
        ex["agreement"]["lines"][0]["offers"] = [47.0, 44.0]
        said = lambda a: " ".join(c["detail"] for c in decide(ex, "SUP-GUPTA", a, matcher=matcher)["checks"]) +             " ".join(map(str, decide(ex, "SUP-GUPTA", a, matcher=matcher)["notes"]))  # noqa: E731
        self.assertIn("rates discussed", said({}))
        self.assertNotIn("rates discussed", said({VR: "830"}))

    def test_no_rate_read_at_all(self):
        q = self.q(decide(heard(None, [830.0]), "SUP-GUPTA", {}, matcher=matcher), DR)
        self.assertEqual((q["kind"], q["options"]), ("pick_rate", ["830"]))

    def test_without_heard_prices_nothing_changes(self):
        for p, qid in ((12.0, VR), (None, DR)):
            self.assertEqual(outcome(decide(heard(p, None), "SUP-GUPTA", {}, matcher=matcher)),
                             outcome(decide(heard(p, []), "SUP-GUPTA", {}, matcher=matcher)))
            self.assertEqual(self.q(decide(heard(p, []), "SUP-GUPTA", {}, matcher=matcher), qid)["kind"], "number")

    def test_heard_prices_alone_never_raise_or_settle_a_question(self):
        base = decide(heard(850.0, None), "SUP-GUPTA", {}, matcher=matcher)
        self.assertEqual(outcome(decide(heard(850.0, [830.0]), "SUP-GUPTA", {}, matcher=matcher)), outcome(base))


class ListeningAgain(unittest.TestCase):
    """The note is replayed only when its price is in doubt, and a failure there never stops the bill."""

    def again(self, ex, prices=(830.0,), err=None):
        from functools import partial
        d = partial(decide, matcher=matcher)
        with mock.patch.object(pipeline, "hear_price", side_effect=err, return_value={"prices": list(prices)}) as h:
            return pipeline.listen_again(Path("deal.ogg"), ex, d(ex, "SUP-GUPTA"), lambda e: d(e, "SUP-GUPTA")), h

    def test_only_when_the_price_is_open(self):
        (d, n), h = self.again(papers(850.0))
        self.assertFalse(h.called)
        self.assertEqual((d["status"], n), ("pay", None))

    def test_adds_the_prices_to_the_open_question(self):
        ex = papers(12.0)
        (d, n), h = self.again(ex)
        self.assertTrue(h.called)
        self.assertEqual(d["questions"][0]["options"], ["830"])
        self.assertEqual(ex["agreement"]["lines"][0]["heard_prices"], [830.0])   # kept, so a later re-decide shows them too

    def test_also_when_the_item_must_be_settled_first(self):
        """Found 10 Dec building a demo from set G note 06 (4,840): the item question came first, and the price question
        that opened after its answer had no prices to tap, because the note was never heard again."""
        for verdict, qid in (("no_match", "pair:wo purana maal"), ("ask", "match:agreed:wo purana maal")):
            def m(text, alt=None, verdict=verdict):
                return {**matcher(text, alt), "verdict": verdict if text == "wo purana maal" else "matched"}
            ex = papers(850.0)                                           # heard as billed: only the item question opens
            ex["agreement"]["lines"][0].update(item_text="wo purana maal", item_text_roman="wo purana maal", rate=18.0 if verdict == "no_match" else 850.0)
            dec = lambda e, a=None: decide(e, "SUP-GUPTA", a, matcher=m)  # noqa: E731
            with self.subTest(qid), mock.patch.object(pipeline, "hear_price", return_value={"prices": [830.0]}) as h:
                first, _ = pipeline.listen_again(Path("deal.ogg"), ex, dec(ex), dec)
                self.assertEqual([q["id"] for q in first["questions"]], [qid])
                self.assertTrue(h.called)
                if verdict == "no_match":
                    after = dec(ex, {qid: "yes"})["questions"]
                    self.assertEqual([(q["id"], q["options"]) for q in after], [(VR, ["830"])])

    def test_a_typed_chat_is_never_listened_to(self):
        for issues in ([], ["rate"]):
            ex = papers(18.0, source="agreement.txt")
            ex["agreement"]["lines"][0].update(item_text="wo purana maal", item_text_roman=None, number_issues=issues)
            none = lambda t, alt=None: {**matcher(t, alt), "verdict": "no_match" if t == "wo purana maal" else "matched"}  # noqa: E731
            dec = lambda e: decide(e, "SUP-GUPTA", matcher=none)  # noqa: E731
            with self.subTest(issues), mock.patch.object(pipeline, "hear_price", return_value={"prices": [830.0]}) as h:
                d, n = pipeline.listen_again(Path("agreement.txt"), ex, dec(ex), dec)
                self.assertTrue(d["questions"])
                self.assertFalse(h.called)
                self.assertIsNone(n)

    def test_also_on_the_question_about_a_number_not_in_the_words(self):
        ex = papers(27.0)
        ex["agreement"]["lines"][0]["number_issues"] = ["rate"]
        (d, _), h = self.again(ex)
        self.assertTrue(h.called)
        q = next(x for x in d["questions"] if x["id"] == DR)
        self.assertEqual((q["kind"], q["options"], q.get("type_it")), ("pick_rate", ["830"], True))

    def test_a_doubtful_quantity_gets_no_price_buttons(self):
        ex = papers(850.0)
        ex["agreement"]["lines"][0].update(number_issues=["qty"], heard_prices=[830.0])
        q = next(x for x in decide(ex, "SUP-GUPTA", {}, matcher=matcher)["questions"] if x["id"].startswith("deal_qty:"))
        self.assertEqual((q["kind"], q["options"]), ("number", []))

    def test_failure_leaves_the_question_as_it_was(self):
        (d, n), _ = self.again(papers(12.0), err=RuntimeError("SIE is down"))
        self.assertEqual(d["questions"][0]["kind"], "number")
        self.assertIn("RuntimeError", n["error"])

    def test_not_for_a_note_with_two_items(self):
        ex = papers(12.0)
        ex["agreement"]["lines"].append(dict(ex["agreement"]["lines"][0]))
        _, h = self.again(ex)
        self.assertFalse(h.called)   # it can't tell whose price it heard


if __name__ == "__main__":
    unittest.main()
