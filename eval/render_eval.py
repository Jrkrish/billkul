"""Render eval/cases_truth.json into input files: eval/cases/<id>/{agreement.txt, challan.jpg, invoice.pdf, meta.yaml}.
Two invoice layouts ('standard' and 'alt') so the bill reader is not tested only on one template.
Challans are a handwriting-style FONT (real handwriting was tested separately on 4 phone photos).
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from make_case_docs import EDGE, make_challan  # noqa: E402

SUP = {r["supplier_id"]: r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))}
import os
SET = os.environ.get("EVAL_SET", "A").upper()
SETDIR = ROOT / "eval" if SET == "A" else ROOT / "eval" / f"set{SET}"
OUT = SETDIR / "cases"


def totals(inv: dict) -> tuple[float, float, float]:
    taxable = sum(l["qty"] * l["rate"] for l in inv["lines"])
    tax = sum(l["qty"] * l["rate"] * l["gst_rate"] / 100 for l in inv["lines"])
    extra = float(inv.get("freight") or 0) + sum(float(c["amount"]) for c in inv.get("extra_charges", []))
    return taxable, tax, taxable + tax + extra


def standard_html(case: dict) -> str:
    inv, s = case["invoice"], SUP[case["supplier_id"]]
    rows = "".join(f"<tr><td>{i}</td><td>{l['desc']}</td><td>{l.get('hsn') or ''}</td><td>{l['qty']:g}</td><td>{l['unit']}</td>"
                   f"<td>{l['rate']:.2f}</td><td>{l['gst_rate']:g}%</td><td>{l['qty'] * l['rate']:.2f}</td></tr>" for i, l in enumerate(inv["lines"], 1))
    if inv.get("freight"):
        rows += f"<tr><td></td><td>FREIGHT CHARGES</td><td>9965</td><td></td><td></td><td></td><td>0%</td><td>{float(inv['freight']):.2f}</td></tr>"
    for c in inv.get("extra_charges", []):
        rows += f"<tr><td></td><td>{c['desc']}</td><td></td><td></td><td></td><td></td><td>0%</td><td>{float(c['amount']):.2f}</td></tr>"
    taxable, tax, total = totals(inv)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>body{{font-family:Arial;font-size:12px;margin:28px}}
table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #444;padding:4px}} .r{{text-align:right}}</style></head><body>
<h2 style="margin:0">{s['name']}</h2><div>{s['city']} &nbsp; GSTIN: {s['gstin']}</div><h3>TAX INVOICE</h3>
<div>Invoice No: <b>{inv['invoice_no']}</b> &nbsp; Date: {case['invoice_date']}</div>
<div>Bill To: Sharma Kirana Stores, Indore &nbsp; GSTIN: 23AAKPS4321Q1Z9</div><br>
<table><tr><th>#</th><th>Description</th><th>HSN</th><th>Qty</th><th>Unit</th><th>Rate</th><th>GST</th><th>Amount</th></tr>{rows}
<tr><td colspan=7 class=r>Taxable value</td><td>{taxable:.2f}</td></tr><tr><td colspan=7 class=r>CGST + SGST</td><td>{tax:.2f}</td></tr>
<tr><td colspan=7 class=r><b>Total</b></td><td><b>{total:.2f}</b></td></tr></table>
<p>Payment: {inv['credit_days']} days. Subject to local jurisdiction.</p></body></html>"""


def alt_html(case: dict) -> str:
    inv, s = case["invoice"], SUP[case["supplier_id"]]
    rows = "".join(f"<tr><td>{l['desc']}</td><td>{l['qty']:g} {l['unit']}</td><td>{l['rate']:,.2f}</td><td>{l['gst_rate']:g}%</td>"
                   f"<td>{l['qty'] * l['rate']:,.2f}</td></tr>" for l in inv["lines"])
    if inv.get("freight"):
        rows += f"<tr><td>TRANSPORT / FREIGHT</td><td></td><td></td><td></td><td>{float(inv['freight']):,.2f}</td></tr>"
    for c in inv.get("extra_charges", []):
        rows += f"<tr><td>{c['desc']}</td><td></td><td></td><td></td><td>{float(c['amount']):,.2f}</td></tr>"
    taxable, tax, total = totals(inv)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>body{{font-family:Georgia;font-size:13px;margin:30px}}
table{{border-collapse:collapse;width:100%}} td,th{{border-bottom:1px solid #999;padding:5px;text-align:left}}</style></head><body>
<div style="float:right">Bill # <b>{inv['invoice_no']}</b><br>Dated {case['invoice_date'].replace('-', '.')}<br>Terms: Net {inv['credit_days']}</div>
<h1 style="margin:0">{s['name'].upper()}</h1><div>{s['city']} &middot; GST No. {s['gstin']}</div><p>To: M/s Sharma Kirana Stores</p>
<table><tr><th>Item</th><th>Qty</th><th>Price (Rs)</th><th>GST</th><th>Value (Rs)</th></tr>{rows}</table>
<p>GST: Rs {tax:,.2f} &nbsp;&nbsp; <b>Grand Total: Rs {total:,.2f}</b></p></body></html>"""


def pdf(html: str, out: Path) -> None:
    tmp = out.with_suffix(".html")
    tmp.write_text(html, encoding="utf-8")
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}", tmp.as_uri()],
                   check=True, capture_output=True, timeout=120)
    tmp.unlink()


def main() -> None:
    cases = json.loads((SETDIR / "cases_truth.json").read_text(encoding="utf-8"))
    for i, c in enumerate(cases):
        d = OUT / c["id"]
        d.mkdir(parents=True, exist_ok=True)
        dd, mm, yy = c["invoice_date"].split("-")
        chat = "\n".join(f"[{int(dd) - 1 if int(dd) > 1 else 1}/{int(mm)}/{yy[2:]}, {m.get('time', '10:00 am')}] {m['sender']}: {m['text']}" for m in c["chat"])
        (d / "agreement.txt").write_text(chat + "\n", encoding="utf-8")
        lines = [SUP[c["supplier_id"]]["name"].upper(), "To: Sharma Kirana"] + [l["text"] for l in c["challan"]["lines"]]
        if c["challan"].get("note"):
            lines.append(f"({c['challan']['note']})")
        lines.append(f"dt {int(dd)}/{int(mm)}")
        make_challan(lines, d / "challan.jpg", seed=100 + i)
        pdf(alt_html(c) if c["invoice"].get("layout") == "alt" else standard_html(c), d / "invoice.pdf")
        (d / "meta.yaml").write_text(f"supplier_id: {c['supplier_id']}\nbuyer: Sharma Kirana Stores\n", encoding="utf-8")
        print(c["id"], c["invoice"].get("layout", "standard"), c["expected"]["status"])


if __name__ == "__main__":
    main()
