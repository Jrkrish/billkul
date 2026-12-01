"""Export an approved debit note as TallyPrime import XML (Gateway of Tally > Import > Vouchers).

DRAFT format: Tally publishes sample XML for vouchers but no official Debit Note sample was found
(research 30 Nov). Ledger and stock names must already exist in the company. Import into a COPY of
the company first. The supplier's GST credit note number is filled in later (Section 34).
"""
from __future__ import annotations

import datetime as dt
from xml.sax.saxutils import escape


def debit_note_xml(decision: dict, voucher_no: str, purchase_ledger: str = "Purchase GST") -> str:
    dn = decision["debit_note"]
    party = escape(decision["supplier"]["name"])
    date = dt.date.today().strftime("%Y%m%d")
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
