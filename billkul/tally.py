"""Export an approved debit note as TallyPrime import XML (Gateway of Tally > Import > Vouchers).

Tested 3 Dec 2026: imported into TallyPrime (Educational Mode) by scripts/tally_import.py, 1 voucher created, 0 errors
(eval/tally/). Tally publishes sample XML for vouchers but no official Debit Note sample was found
(research 30 Nov). Ledger and stock names must already exist in the company. Import into a COPY of
the company first. The supplier's GST credit note number is filled in later (Section 34).
"""
from __future__ import annotations

import datetime as dt
import re
import urllib.request
from xml.sax.saxutils import escape

PURCHASE_LEDGER = "Purchase GST"


def debit_note_xml(decision: dict, voucher_no: str, purchase_ledger: str = PURCHASE_LEDGER, date: str | None = None) -> str:
    dn = decision["debit_note"]
    party = escape(decision["supplier"]["name"])
    date = date or dt.date.today().strftime("%Y%m%d")
    total = dn["total"]
    lines = "".join(
        f"""
        <ALLLEDGERENTRIES.LIST>
          <LEDGERNAME>{escape(purchase_ledger)}</LEDGERNAME>
          <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
          <AMOUNT>{float(l.get('claim_total', 0)):.2f}</AMOUNT>
          <NARRATION>{escape(str(l.get('item', '')))}</NARRATION>
        </ALLLEDGERENTRIES.LIST>""" for l in dn["lines"])
    return f"""<ENVELOPE>
  <HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC><REPORTNAME>Vouchers</REPORTNAME></REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <VOUCHER VCHTYPE="Debit Note" ACTION="Create">
            <DATE>{date}</DATE>
            <VOUCHERTYPENAME>Debit Note</VOUCHERTYPENAME>
            <VOUCHERNUMBER>{escape(voucher_no)}</VOUCHERNUMBER>
            <PARTYLEDGERNAME>{party}</PARTYLEDGERNAME>
            <REFERENCE>{escape(str(dn.get('against_invoice') or ''))}</REFERENCE>
            <NARRATION>Against invoice {escape(str(dn.get('against_invoice') or ''))}. Requesting supplier GST credit note (Sec 34). Created by Billkul after owner approval.</NARRATION>
            <ALLLEDGERENTRIES.LIST>
              <LEDGERNAME>{party}</LEDGERNAME>
              <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
              <AMOUNT>-{total:.2f}</AMOUNT>
            </ALLLEDGERENTRIES.LIST>{lines}
          </VOUCHER>
        </TALLYMESSAGE>
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>
"""


# ---------------------------------------------------------------- posting to a running TallyPrime
def ledgers_xml(names_parents: list[tuple[str, str]]) -> str:
    """Ledger masters for Tally's 'All Masters' import. Tally needs a voucher's ledgers to exist first
    (help.tallysolutions.com/sample-xml); creating one that exists is reported, not fatal."""
    msgs = "".join(f"""
        <TALLYMESSAGE xmlns:UDF="TallyUDF">
          <LEDGER NAME="{escape(n)}" ACTION="Create">
            <NAME.LIST><NAME>{escape(n)}</NAME></NAME.LIST>
            <PARENT>{escape(p)}</PARENT>
          </LEDGER>
        </TALLYMESSAGE>""" for n, p in names_parents)
    return f"""<ENVELOPE>
  <HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>
  <BODY><IMPORTDATA>
    <REQUESTDESC><REPORTNAME>All Masters</REPORTNAME></REQUESTDESC>
    <REQUESTDATA>{msgs}
    </REQUESTDATA>
  </IMPORTDATA></BODY>
</ENVELOPE>"""


def tally_counts(reply: str) -> dict:
    """Tally's import reply: CREATED / ALTERED / ERRORS / ... counts and any LINEERROR text."""
    out = {k: int(m.group(1)) for k in ("CREATED", "ALTERED", "ERRORS", "IGNORED", "EXCEPTIONS", "CANCELLED")
           if (m := re.search(rf"<{k}>(\d+)</{k}>", reply))}
    errs = re.findall(r"<LINEERROR>(.*?)</LINEERROR>", reply, re.S)
    if errs:
        out["LINEERROR"] = [e.strip() for e in errs]
    return out


def post(xml: str, url: str, timeout: float = 30) -> str:
    req = urllib.request.Request(url, data=xml.encode("utf-8"), method="POST", headers={"Content-Type": "text/xml; charset=utf-8"})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")


def post_debit_note(decision: dict, voucher_no: str, url: str, date: str | None = None) -> dict:
    """Create the supplier and purchase ledgers if missing, then import the debit note into the company open in
    TallyPrime at `url` (e.g. http://127.0.0.1:9000). Returns Tally's counts; 'ok' only when 1 voucher is created
    with 0 errors. Tested 3 Dec 2026 against TallyPrime EDU (eval/tally/)."""
    led = tally_counts(post(ledgers_xml([(decision["supplier"]["name"], "Sundry Creditors"),
                                         (PURCHASE_LEDGER, "Purchase Accounts")]), url))
    vch = tally_counts(post(debit_note_xml(decision, voucher_no, date=date), url))
    return {"ok": vch.get("CREATED") == 1 and vch.get("ERRORS", 0) == 0, "voucher_no": voucher_no, "voucher": vch, "ledgers": led}
