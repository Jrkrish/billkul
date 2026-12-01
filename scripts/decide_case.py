"""Run the decision step on cases that have out/extracted.json. Usage: python scripts/decide_case.py all | case01 ..."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.decide import decide  # noqa: E402


def main(names: list[str]) -> None:
    cases = sorted(p for p in (ROOT / "cases").iterdir() if p.is_dir()) if names == ["all"] else [ROOT / "cases" / n for n in names]
    for case in cases:
        ex = json.loads((case / "out" / "extracted.json").read_text(encoding="utf-8"))
        sup = yaml.safe_load((case / "meta.yaml").read_text(encoding="utf-8"))["supplier_id"]
        d = decide(ex, sup)
        (case / "out" / "decision.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"=== {case.name}: {d['status'].upper()}   pay ₹{d['payment_voucher']['amount']:,.2f}  withheld ₹{d['payment_voucher']['withheld']:,.2f}  due {d['payment_voucher']['due_date']}")
        for c in d["checks"]:
            print(f"   {'OK ' if c['ok'] else 'XX '} {c['check']}: {c['detail']}" + (f"  [₹{c['amount']:,.2f}]" if c["amount"] else ""))
        for q in d["questions"]:
            print(f"   ?  [{q['audience']}] {q['text']}  options={q['options']}  id={q['id']}")
        for n in d["notes"]:
            print(f"   ·  {n if isinstance(n, str) else json.dumps(n, ensure_ascii=False)[:120]}")
        if d.get("debit_note"):
            print(f"   DEBIT NOTE ₹{d['debit_note']['total']:,.2f}: " + "; ".join(f"{l.get('item')} ₹{l.get('claim_total')}" for l in d['debit_note']['lines']))


if __name__ == "__main__":
    main(sys.argv[1:] or ["all"])
