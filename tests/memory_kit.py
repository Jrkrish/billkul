"""Shared builders for the approved-purchase-memory tests (not collected as a test file). Offline, standard library only."""
from __future__ import annotations

import csv
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from billkul import memory


class MemoryCase(unittest.TestCase):
    """Live mode pointed at a temp folder for each test; seed-only mode and the folder removed afterwards."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="billkul_mem_"))
        memory.use_live(self.tmp)

    def tearDown(self):
        memory.use_seed_only()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @property
    def history_file(self) -> Path:
        return self.tmp / "approved_history.csv"

    @property
    def claims_file(self) -> Path:
        return self.tmp / "claims.json"


def line(sku: str, billed_rate=None, agreed_rate=None, qty=10.0, unit="peti", not_ordered=False, rate_source=None) -> dict:
    """One decision line as decide() returns it. billed_rate None means the item is not on the bill."""
    ln = {"sku": sku, "name": sku, "result": {"agreed_rate": agreed_rate, "not_ordered": not_ordered,
                                               "rate_source": rate_source or {"kind": "chat_deal"}}}
    if billed_rate is not None:
        ln["billed"] = {"qty": qty, "unit": unit, "rate": billed_rate}
    return ln


def decision(lines: list[dict], supplier="SUP-GUPTA", bill_no="GT/2026/4001", date_read="2026-12-04", days=30, claim=None) -> dict:
    """A decision with only the fields the memory module reads. claim is the debit note total, if there is one."""
    d = {"status": "pay", "supplier": {"id": supplier, "name": "Gupta Traders"},
            "invoice": {"no": bill_no, "date": "04-12-2026", "date_read": date_read, "total": 0.0},
            "lines": lines, "payment_voucher": {"credit_days_used": days}}
    if claim:
        d["debit_note"] = {"total": claim}
    return d


def history_row(**kw) -> dict:
    """A valid approved-history row; keyword arguments override any column."""
    row = {"date": "2026-12-01", "supplier_id": "SUP-GUPTA", "sku": "SKU-DET-125", "qty": "6", "unit": "peti",
           "rate": "830.0", "credit_days": "30", "freight": "", "invoice_no": "GT/2026/3999", "note": "approved bill",
           "source": "approved_bill", "case": "wa_t0", "approved_at": "2026-12-01T10:00:00", "rate_source": "{}"}
    row.update(kw)
    return row


def csv_text(rows: list[dict]) -> str:
    """Rows as the live history file holds them: the header, then one line per row."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=memory.HISTORY_COLS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def seed_rows() -> list[dict]:
    """The seed file as history_rows() should report it."""
    with open(memory.SEED_FILE, encoding="utf-8") as fh:
        return [{**r, "source": "seed_history"} for r in csv.DictReader(fh)]

# ---- decision-level fixtures (a Dettol line for SUP-GUPTA, which has no seed history) ----
DETTOL = {"sku": "SKU-DET-125", "name": "Dettol Original Soap 125g", "gst_rate": 18.0}


def matcher_for(sku: str = DETTOL["sku"], name: str = DETTOL["name"], gst_rate: float = DETTOL["gst_rate"]):
    """A fake catalogue matcher: every item text is the one item. No model is called."""
    def _m(text: str, alt: str | None = None) -> dict:
        return {"verdict": "matched", "sku": sku, "name": name, "confidence": 0.95, "why": ["test"], "gst_rate": gst_rate}
    return _m


matcher = matcher_for()


def papers(rate, source="deal.ogg", qty=6, bill_rate=850.0, basis="stated", bill_no="GT/2026/3001", date="05-12-2026",
           sku_text="Dettol sabun") -> dict:
    """Hand-built agreement, challan and bill for one line. rate is what the deal says (None: none heard)."""
    line = {"item_text": sku_text, "item_text_roman": sku_text, "qty": qty, "unit": "peti", "rate": rate, "rate_basis": basis,
            "offers": [rate] if rate else [], "evidence": f"{sku_text} chhah peti", "evidence_found": True, "number_issues": []}
    return {"agreement": {"supplier_mention": None, "lines": [line], "credit_days": None, "freight_by": "not_mentioned",
                          "gst": "not_mentioned", "evidence": line["evidence"], "evidence_found": True, "issues": [], "source": source},
            "challan": {"supplier_mention": None, "date": None, "notes": None, "source": "challan.jpg",
                        "lines": [{"item_text": "DETTOL SOAP", "qty": qty, "unit": "peti", "evidence": f"DETTOL SOAP - {qty} peti",
                                   "evidence_found": True}]},
            "invoice": {"source": "invoice.pdf", "method": "table_parse", "invoice_no": bill_no, "date": date,
                        "supplier_gstin": "23AAAPG1234M1Z5", "supplier_name": "Gupta Traders", "credit_days": 30, "freight": 0.0,
                        "taxable": qty * bill_rate, "tax": round(qty * bill_rate * 0.18, 2), "total": round(qty * bill_rate * 1.18, 2),
                        "arithmetic_ok": True,
                        "lines": [{"line": 1, "desc": "DETTOL ORIG SOAP 125G", "hsn": "3401", "qty": float(qty), "unit": "PETI",
                                   "rate": bill_rate, "gst_rate": 18.0, "amount": qty * bill_rate}]}}


def money(d: dict) -> tuple:
    """The Money_Decision of one bill: status, amount to pay, amount withheld, open question ids."""
    pv = d["payment_voucher"]
    return d["status"], pv["amount"], pv["withheld"], sorted(q["id"] for q in d["questions"])



# ---- server-level fixtures: case folders in a temp folder, no model, no message, no Tally ----
class ServerCase(MemoryCase):
    """Live memory plus the approval server's functions, with every outside call replaced.

    server.CASES and server.LEDGER point at the temp folder. The matcher, the reply builder and the WhatsApp send are
    stubs; billkul.sie.client raises, so a model call fails the test. Everything is restored in tearDown."""

    def setUp(self):
        import json as _json
        import os
        from unittest import mock

        from billkul import decide as decide_mod
        from billkul import pipeline, server, sie
        super().setUp()
        self.server, self.pipeline, self._json = server, pipeline, _json
        self.cases = self.tmp / "cases"
        self.cases.mkdir()
        self.sent = None   # what the stubbed WhatsApp send returns on approve
        no_model = mock.Mock(side_effect=AssertionError("a model was called"))
        stubs = [mock.patch.object(server, "CASES", self.cases), mock.patch.object(server, "LEDGER", self.tmp / "ledger.jsonl"),
                 mock.patch.object(decide_mod, "match", matcher), mock.patch.object(sie, "client", no_model),
                 mock.patch.object(pipeline, "build_reply", lambda d: {"status": "waiting_for_approval", "text_hi": "x", "text_en": "y"}),
                 mock.patch.object(server.whatsapp, "on_approved", lambda case, r: self.sent),
                 mock.patch.dict(os.environ, {}, clear=False)]
        for s in stubs:
            s.start()
            self.addCleanup(s.stop)
        os.environ.pop("TALLY_URL", None)

    def make_case(self, cid: str, p: dict, supplier: str = "SUP-GUPTA", answers: dict | None = None):
        """A case folder with its papers already read, decided once (no model: the matcher and reply are stubs)."""
        case = self.cases / cid
        (case / "out").mkdir(parents=True)
        (case / "meta.yaml").write_text(f"supplier_id: {supplier}\n", encoding="utf-8")
        (case / "out" / "result.json").write_text(self._json.dumps({"case": cid, "extracted": p, "reads": {}, "inputs": {}}), encoding="utf-8")
        self.pipeline.redecide(case, answers or {})
        return case

    def approve(self, case) -> dict:
        code, body = self.server.decide_bill(case, {"action": "approve"})
        assert code == 200, body
        return body

    def decision_of(self, case) -> dict:
        return self._json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))["decision"]
