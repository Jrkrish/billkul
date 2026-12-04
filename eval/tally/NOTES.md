# Tally import test (3 Dec 2026)

TallyPrime EDU (Educational Mode), company "Sharma Kirana Stores", books from 1 Apr 2026, on the same laptop.
`uv run python -m scripts.tally_import cases/case01 --date 20261201` posted to Tally's XML interface (port 9000):

- Ledgers "Gupta Traders" (Sundry Creditors) and "Purchase GST" (Purchase Accounts): CREATED 2, ERRORS 0.
- Billkul's debit note for case01 (Maggi, Rs 1,836.80, against invoice GT/2026/1043): CREATED 1, ERRORS 0 (`case01_tally_reply.xml`).
- Read back from Tally (`case01_read_back.txt`): Debit Note, 1 Dec 2026, party Gupta Traders, reference GT/2026/1043,
  Gupta Traders Dr 1,836.80, Purchase GST Cr 1,836.80.

The date was set to 1 Dec because Educational Mode limits voucher dates. Not tested: GST ledgers and tax lines, stock items, a licensed company.

## Through Billkul's own approval step (3 Dec 2026, same evening)

With `TALLY_URL=http://127.0.0.1:9000` (and `TALLY_DATE=20261201` for Educational Mode), approving sample bill case04
(Mehta Oil Depot, Rs 500 freight held) on Billkul's screen posted its debit note to Tally by itself: ledger created,
voucher DN-CASE04-20261203 CREATED 1, ERRORS 0 (`case04_approval_via_billkul.json`). The approval was then undone so
the demo case stays as committed; the voucher stays in the Tally test company.
