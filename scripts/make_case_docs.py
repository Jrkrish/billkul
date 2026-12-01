"""Make synthetic supplier invoices (HTML -> PDF via headless Edge) and challan images for the demo cases.

Run: python scripts/make_case_docs.py
Inputs are synthetic and labelled as such in the README.
"""
from __future__ import annotations

import random
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"
EDGE = next((p for p in [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                         Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")] if p.exists()), None)
FONT_HI = r"C:\Windows\Fonts\Nirmala.ttc"
FONT_HAND = r"C:\Windows\Fonts\Inkfree.ttf"

SUPPLIERS = {
    "SUP-GUPTA": ("Gupta Traders", "12, Siyaganj, Indore 452007", "23AAAPG1234M1Z5"),
    "SUP-MEHTA": ("Mehta Oil Depot", "4, Freeganj, Ujjain 456010", "23AAFPM9012L1Z8"),
    "SUP-AGRAWAL": ("Agrawal Distributors", "88, Loha Mandi, Indore 452002", "23AABFA5678K1Z2"),
}

# case -> invoice spec (what the supplier BILLED) and challan spec (what ARRIVED)
CASE_SPECS = {
    "case01": {"supplier": "SUP-GUPTA", "inv_no": "GT/2026/1043", "date": "28-11-2026", "terms": "Payment: 15 days",
               "lines": [("MAGGI NDL 12X70G", "1902", 40, "PETI", 440.00, 12)], "freight": 0,
               "challan": ["GUPTA TRADERS - DELIVERY", "Sharma Kirana", "Maggi 12 wala - 38 peti", "(2 peti kam)", "dt 28/11"]},
    "case02": {"supplier": "SUP-GUPTA", "inv_no": "GT/2026/1047", "date": "29-11-2026", "terms": "Payment: 15 days",
               "lines": [("PARLE G 800G", "1905", 25, "CTN", 430.00, 18)], "freight": 0,
               "challan": ["GUPTA TRADERS - CHALLAN", "Sharma Kirana", "Parle G bada - 25 carton", "dt 29/11"]},
    "case03": {"supplier": "SUP-GUPTA", "inv_no": "GT/2026/1051", "date": "30-11-2026", "terms": "Payment: 30 days",
               "lines": [("TATA SALT 1KG", "2501", 10, "BAG", 265.00, 0)], "freight": 0,
               "challan": ["GUPTA TRADERS", "Sharma Kirana", "Tata namak - 10 bori", "dt 30/11"]},
    "case04": {"supplier": "SUP-MEHTA", "inv_no": "MOD/7841", "date": "30-11-2026", "terms": "Payment: 21 days",
               "lines": [("FORTUNE SOYA REF 15LTR TIN", "1507", 10, "TIN", 2180.00, 5)], "freight": 500,
               "challan": ["MEHTA OIL DEPOT", "Sharma Kirana Indore", "Fortune 15 ltr tin - 10", "dt 30/11"]},
    "case05": {"supplier": "SUP-AGRAWAL", "inv_no": "AD/26/3398", "date": "30-11-2026", "terms": "Payment: 15 days",
               "lines": [("SURF EXCEL EW 1KG", "3402", 12, "PETI", 1180.00, 18),
                         ("KWALITY BESAN 500G", "1106", 20, "PKT", 62.00, 0)], "freight": 0,
               "challan": ["AGRAWAL DISTRIBUTORS", "Sharma Kirana", "Surf excel 1kg - 12 peti", "Besan 500g - 20 pkt", "dt 30/11"]},
}


def invoice_html(spec: dict) -> str:
    name, addr, gstin = SUPPLIERS[spec["supplier"]]
    rows, taxable, tax = "", 0.0, 0.0
    for i, (desc, hsn, qty, unit, rate, gst) in enumerate(spec["lines"], 1):
        amt = qty * rate
        taxable += amt
        tax += amt * gst / 100
        rows += f"<tr><td>{i}</td><td>{desc}</td><td>{hsn}</td><td>{qty}</td><td>{unit}</td><td>{rate:.2f}</td><td>{gst}%</td><td>{amt:.2f}</td></tr>"
    if spec["freight"]:
        rows += f"<tr><td></td><td>FREIGHT CHARGES</td><td>9965</td><td></td><td></td><td></td><td>0%</td><td>{spec['freight']:.2f}</td></tr>"
    total = taxable + tax + spec["freight"]
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{font-family:Arial;font-size:12px;margin:28px}} table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #444;padding:4px}} h2{{margin:0}} .r{{text-align:right}}</style></head><body>
<h2>{name}</h2><div>{addr} &nbsp; GSTIN: {gstin}</div><h3>TAX INVOICE</h3>
<div>Invoice No: <b>{spec['inv_no']}</b> &nbsp; Date: {spec['date']}</div>
<div>Bill To: Sharma Kirana Stores, Indore &nbsp; GSTIN: 23AAKPS4321Q1Z9 &nbsp; Place of supply: Madhya Pradesh (23)</div><br>
<table><tr><th>#</th><th>Description</th><th>HSN</th><th>Qty</th><th>Unit</th><th>Rate</th><th>GST</th><th>Amount</th></tr>{rows}
<tr><td colspan=7 class=r>Taxable value</td><td>{taxable:.2f}</td></tr>
<tr><td colspan=7 class=r>CGST + SGST</td><td>{tax:.2f}</td></tr>
<tr><td colspan=7 class=r><b>Total</b></td><td><b>{total:.2f}</b></td></tr></table>
<p>{spec['terms']}. Goods once sold will not be taken back. Subject to Indore jurisdiction.</p>
<p>For {name} &nbsp; (Authorised signatory)</p></body></html>"""


def make_pdf(html: str, out: Path) -> None:
    tmp = out.with_suffix(".html")
    tmp.write_text(html, encoding="utf-8")
    if EDGE is None:
        raise SystemExit("Microsoft Edge not found; cannot print PDF")
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={out}", tmp.as_uri()], check=True, capture_output=True, timeout=120)
    tmp.unlink()


def make_challan(lines: list[str], out: Path, seed: int) -> None:
    """A phone-photo-like slip: off-white paper, handwriting-style font, slight rotation, blur, shadow."""
    rnd = random.Random(seed)
    w, h = 1000, 140 + 95 * len(lines)
    img = Image.new("RGB", (w, h), (246, 243, 232))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_HAND, 54)
    for i in range(0, h, 48):  # ruled lines
        d.line([(0, i), (w, i)], fill=(205, 215, 235), width=2)
    y = 50
    for line in lines:
        d.text((60 + rnd.randint(-8, 8), y), line, font=font, fill=(25, 35, 110))
        y += 95
    img = img.rotate(rnd.uniform(-3, 3), expand=True, fillcolor=(120, 110, 100))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    shade = Image.new("L", img.size, 0)
    ImageDraw.Draw(shade).rectangle([0, 0, img.size[0] // 3, img.size[1]], fill=40)
    img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, shade.filter(ImageFilter.GaussianBlur(60)))
    img.save(out, quality=82)


def main() -> None:
    for i, (case, spec) in enumerate(CASE_SPECS.items(), 1):
        folder = CASES / case
        folder.mkdir(parents=True, exist_ok=True)
        make_pdf(invoice_html(spec), folder / "invoice.pdf")
        make_challan(spec["challan"], folder / "challan.jpg", seed=i)
        print(case, "invoice.pdf", (folder / "invoice.pdf").stat().st_size, "challan.jpg", (folder / "challan.jpg").stat().st_size)
    # voice agreements recorded by the author (read from Roman-script scripts)
    voice = ROOT.parent / "data" / "voice"
    for case, rec in [("case01", "rec4.wav"), ("case02", "rec5.wav"), ("case03", "rec6.wav")]:
        if (voice / rec).exists():
            shutil.copy(voice / rec, CASES / case / "agreement.wav")
    (CASES / "case04" / "agreement.txt").write_text(
        "[29/11/26, 6:42 pm] Sharma Kirana: Mehta ji namaste, Fortune 15 litre wala tin 10 chahiye\n"
        "[29/11/26, 6:44 pm] Mehta Oil Depot: Ji 2190 chal raha hai abhi\n"
        "[29/11/26, 6:45 pm] Sharma Kirana: 2180 kar do, 21 din ka udhaar, gaadi bhada aapka\n"
        "[29/11/26, 6:47 pm] Mehta Oil Depot: Theek hai 2180 final, kal subah gaadi aa jayegi\n", encoding="utf-8")
    (CASES / "case05" / "agreement.txt").write_text(
        "[29/11/26, 11:05 am] Sharma Kirana: Agrawal ji, surf excel 1 kilo 12 peti bhejo, 1180 wala rate\n"
        "[29/11/26, 11:09 am] Agrawal Distributors: Ok ji, saath mein besan bhi bhej du? naya brand aaya hai\n"
        "[29/11/26, 11:10 am] Sharma Kirana: Haan 20 packet bhej do, rate baad mein batana\n"
        "[29/11/26, 11:11 am] Agrawal Distributors: Ji. 15 din ka udhaar rahega\n", encoding="utf-8")


if __name__ == "__main__":
    main()
