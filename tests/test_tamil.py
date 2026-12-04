"""Tamil-speaking suppliers (added 3 Dec 2026): offline checks, no models, no network.

A supplier whose language is 'ta' gets Tamil receipts and Tamil replies, never the Hindi read-back; Hindi suppliers
are unchanged. Audio files are read by their bytes, not their name (voice set E arrived as AAC named .ogg)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from billkul import readers, whatsapp
from billkul.reply import draft_english, numbers_ok, script_ok


def decision(lang: str) -> dict:
    return {"status": "pay", "supplier": {"id": "SUP-X", "name": "Murugan Agencies", "language": lang},
            "invoice": {"no": "MA/1"}, "payment_voucher": {"amount": 1000.0, "credit_days_used": 30, "due_date": "2027-01-01",
                                                           "credit_days_source": "agreed"}}


class TamilReplyTest(unittest.TestCase):
    def test_greeting_follows_the_suppliers_language(self):
        self.assertTrue(draft_english(decision("ta")).startswith("Vanakkam Murugan,"))
        self.assertTrue(draft_english(decision("hi")).startswith("Namaste Murugan ji,"))

    def test_script_check_per_language(self):
        self.assertTrue(script_ok("வணக்கம் முருகன், Rs 255 கிரெடிட் நோட்", "ta")[0])
        self.assertFalse(script_ok("வணக்கம் नमस्ते", "ta")[0])      # a Devanagari word left in Tamil text
        self.assertFalse(script_ok("नमस्ते வணக்கம்")[0])             # and the other way round
        self.assertTrue(numbers_ok("Rs 255 and 100", "ரூ ௨௫௫ மற்றும் 100")[0])  # Tamil digits count as digits


class TamilWhatsAppTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.readbacks = [], []
        self._orig = (whatsapp.send_text, whatsapp._send_readback, whatsapp.CASES, os.environ.get("WA_READBACK"))
        whatsapp.send_text = lambda to, text, case, kind, ctx=None: self.sent.append(text) or {"status": "sent", "at": "now"}
        whatsapp._send_readback = lambda case: self.readbacks.append(case)
        os.environ["WA_READBACK"] = "1"
        self.tmp = Path(tempfile.mkdtemp())
        whatsapp.CASES = self.tmp

    def tearDown(self):
        whatsapp.send_text, whatsapp._send_readback, whatsapp.CASES, rb = self._orig
        if rb is None:
            os.environ.pop("WA_READBACK", None)
        else:
            os.environ["WA_READBACK"] = rb

    def case_for(self, supplier_id: str) -> Path:
        c = self.tmp / f"wa_{supplier_id.lower()}"
        c.mkdir()
        (c / "wa.json").write_text(json.dumps({"supplier_id": supplier_id, "state": "collecting", "messages": []}), encoding="utf-8")
        (c / "agreement.ogg").write_bytes(b"OggS")
        return c

    def test_tamil_supplier_gets_a_tamil_receipt_and_no_hindi_read_back(self):
        whatsapp._after_paper(self.case_for("SUP-MURUGAN"), "919000000006", False, "agreement")
        self.assertIn("நன்றி", self.sent[-2])                       # the Tamil receipt, then its English copy (4 Dec 2026)
        self.assertNotRegex(self.sent[-2], "[ऀ-ॿ]")
        self.assertTrue(self.sent[-1].startswith("Thanks, the deal"))
        self.assertEqual(self.readbacks, [])

    def test_hindi_supplier_is_unchanged_and_gets_the_read_back(self):
        whatsapp._after_paper(self.case_for("SUP-GUPTA"), "919000000001", False, "agreement")
        self.assertTrue(self.sent[-2].startswith("धन्यवाद, सौदे का वॉइस नोट या मैसेज मिल गया।"))  # Hindi, then English
        self.assertTrue(self.sent[-1].startswith("Thanks, the deal"))
        self.assertEqual(len(self.readbacks), 1)


class AudioFormatTest(unittest.TestCase):
    def test_container_is_read_from_the_bytes(self):
        self.assertEqual(readers.sniff_audio(b"OggS\x00\x02"), "ogg")
        self.assertEqual(readers.sniff_audio(b"RIFF\x00\x00\x00\x00WAVEfmt "), "wav")
        self.assertEqual(readers.sniff_audio(b"\x00\x00\x00\x20ftypM4A "), "m4a")
        self.assertEqual(readers.sniff_audio(b"\xff\xf1\x4c\x80"), "aac")   # raw AAC (ADTS), as voice set E arrived
        self.assertEqual(readers.sniff_audio(b"ID3\x04"), "mp3")


if __name__ == "__main__":
    unittest.main()
