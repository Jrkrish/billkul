"""Posting an approved debit note to TallyPrime (added 3 Dec 2026). Offline: a stand-in for Tally's XML port.

Tested for real once against TallyPrime EDU (eval/tally/: 1 voucher created, 0 errors). Here a small local server
plays Tally, so the request shape and the reading of Tally's reply are checked on every push."""
from __future__ import annotations

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from billkul.tally import debit_note_xml, post_debit_note, tally_counts

DECISION = {"supplier": {"name": "Gupta Traders"},
            "debit_note": {"total": 1836.8, "against_invoice": "GT/2026/1043",
                           "lines": [{"item": "Maggi 2-Minute Masala Noodles 70g (pack of 12)", "claim_total": 1836.8}]}}
OK = "<RESPONSE><CREATED>1</CREATED><ALTERED>0</ALTERED><ERRORS>0</ERRORS></RESPONSE>"
BAD = "<RESPONSE><CREATED>0</CREATED><ERRORS>1</ERRORS><LINEERROR>Voucher totals do not match!</LINEERROR></RESPONSE>"


class FakeTally(BaseHTTPRequestHandler):
    got: list[str] = []
    reply = OK

    def log_message(self, *a):
        pass

    def do_POST(self):  # noqa: N802
        body = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        FakeTally.got.append(body)
        out = (FakeTally.reply if "<REPORTNAME>Vouchers</REPORTNAME>" in body else OK).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


class TallyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeTally)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakeTally.got, FakeTally.reply = [], OK

    def test_voucher_balances_and_names_the_party(self):
        xml = debit_note_xml(DECISION, "DN-1", date="20261201")
        self.assertIn("<VOUCHERTYPENAME>Debit Note</VOUCHERTYPENAME>", xml)
        self.assertIn("<DATE>20261201</DATE>", xml)
        self.assertIn("<AMOUNT>-1836.80</AMOUNT>", xml)          # party debited
        self.assertIn("<AMOUNT>1836.80</AMOUNT>", xml)           # purchase ledger credited

    def test_ledgers_first_then_the_voucher(self):
        res = post_debit_note(DECISION, "DN-1", self.url, "20261201")
        self.assertTrue(res["ok"])
        self.assertIn("<REPORTNAME>All Masters</REPORTNAME>", FakeTally.got[0])
        self.assertIn("<PARENT>Sundry Creditors</PARENT>", FakeTally.got[0])
        self.assertIn("<REPORTNAME>Vouchers</REPORTNAME>", FakeTally.got[1])

    def test_a_tally_error_is_reported_not_hidden(self):
        FakeTally.reply = BAD
        res = post_debit_note(DECISION, "DN-1", self.url)
        self.assertFalse(res["ok"])
        self.assertEqual(res["voucher"]["LINEERROR"], ["Voucher totals do not match!"])

    def test_reading_tallys_reply(self):
        self.assertEqual(tally_counts(OK), {"CREATED": 1, "ALTERED": 0, "ERRORS": 0})


if __name__ == "__main__":
    unittest.main()
