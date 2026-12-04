"""Import an approved Billkul debit note into a running TallyPrime, over Tally's own HTTP XML interface.

TallyPrime must be open with a company loaded and its HTTP server on (F1 Help > Settings > Advanced Configuration,
port 9000; per help.tallysolutions.com/xml-integration). Tally needs the ledgers to exist before a voucher that uses
them (help.tallysolutions.com/sample-xml), so this first creates the supplier ledger (Sundry Creditors) and the
purchase ledger (Purchase Accounts) if missing, then imports the voucher, then reads Tally's reply.

Usage: uv run python -m scripts.tally_import cases/case01 [--date 20261201] [--port 9000]
Educational Mode accepts only some dates (1st, 2nd and last day of a month), so --date picks one.
Prints Tally's counts (CREATED, ERRORS, ...) and any LINEERROR. Nothing else on the laptop is changed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.tally import post_debit_note  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("--date", default=None, help="YYYYMMDD; Educational Mode allows only some days")
    ap.add_argument("--port", type=int, default=9000)
    a = ap.parse_args()
    case = Path(a.case)
    r = json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))
    d = r["decision"]
    if not d.get("debit_note"):
        sys.exit(f"{case.name}: no debit note in this decision ({d['status']})")
    res = post_debit_note(d, f"DN-{case.name.upper()}", f"http://127.0.0.1:{a.port}", a.date)
    print("ledgers:", res["ledgers"])
    print("voucher:", res["voucher"], "ok" if res["ok"] else "NOT OK")


if __name__ == "__main__":
    main()
