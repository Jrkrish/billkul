"""A supplier bill in a DIFFERENT layout (columns, terms wording, no taxable row) to test the invoice fallback.
Output: tests/fixtures/alt_invoice.pdf
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from make_case_docs import EDGE  # noqa: E402

HTML = """<!doctype html><html><head><meta charset="utf-8"><style>body{font-family:Georgia;font-size:13px;margin:30px}
table{border-collapse:collapse;width:100%} td,th{border-bottom:1px solid #999;padding:5px;text-align:left}</style></head><body>
<div style="float:right">Bill # <b>KB-1188</b><br>Dated 30.11.2026<br>Terms: Net 30</div>
<h1 style="margin:0">KHAN BROTHERS WHOLESALE</h1><div>Sarafa Bazaar, Indore &middot; GST No. 23AAKPK7890P1Z6</div>
<p>To: M/s Sharma Kirana Stores</p>
<table><tr><th>Item</th><th>Pack</th><th>Bags</th><th>Price/Bag (Rs)</th><th>Value (Rs)</th></tr>
<tr><td>SUGAR M-30</td><td>50 KG</td><td>6</td><td>2,060.00</td><td>12,360.00</td></tr>
<tr><td>HAMMALI / LOADING</td><td></td><td></td><td></td><td>120.00</td></tr></table>
<p>GST @5% on sugar: Rs 618.00 &nbsp;&nbsp; <b>Grand Total: Rs 13,098.00</b></p></body></html>"""

out = ROOT / "tests" / "fixtures" / "alt_invoice.pdf"
out.parent.mkdir(parents=True, exist_ok=True)
tmp = out.with_suffix(".html")
tmp.write_text(HTML, encoding="utf-8")
subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}", tmp.as_uri()],
               check=True, capture_output=True, timeout=120)
tmp.unlink()
print(out, out.stat().st_size)
