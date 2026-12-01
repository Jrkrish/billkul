"""Run extraction on cases whose inputs were already read (cases/<case>/out/read.json).

Usage: python scripts/extract_case.py all | case01 ...
"""
from __future__ import annotations

import csv
import json
import sys

import yaml
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.extract import extract_agreement, extract_challan, extract_invoice  # noqa: E402


def one(case: Path) -> tuple[str, dict]:
    read = json.loads((case / "out" / "read.json").read_text(encoding="utf-8"))
    agr = next((v for k, v in read.items() if k.startswith("agreement")), None)
    ch = next((v for k, v in read.items() if k.startswith("challan")), None)
    inv = read.get("invoice.pdf")
    sup_id = yaml.safe_load((case / "meta.yaml").read_text(encoding="utf-8")).get("supplier_id")
    sup_name = next((r["name"] for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))
                     if r["supplier_id"] == sup_id), None)
    out = {}
    for name, fn, src in (("agreement", lambda r: extract_agreement(r, sup_name), agr), ("challan", extract_challan, ch),
                          ("invoice", extract_invoice, inv)):
        try:
            out[name] = fn(src) if src and src.get("kind") != "error" else {"error": "no input"}
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": f"{type(e).__name__}: {str(e)[:300]}"}
    (case / "out" / "extracted.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return case.name, out


def main(names: list[str]) -> None:
    cases = sorted(p for p in (ROOT / "cases").iterdir() if p.is_dir()) if names == ["all"] else [ROOT / "cases" / n for n in names]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, out in pool.map(one, cases):
            print(f"=== {name}")
            for k, v in out.items():
                print(f"  {k}: {json.dumps(v, ensure_ascii=False)[:600]}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["all"])
