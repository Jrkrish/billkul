"""How many supplier messages pass every check (guard EN + HI, numbers kept, back-translation roles, GST sense)?

Runs the current reply code on every deal that needs a supplier message: demo cases, eval set A and set B
(decisions recomputed from cached reads). Set A and B are development data for this; the honest number for a
changed reply step comes from a fresh hold-out set.

Usage: uv run python -m scripts.reply_check  ->  runs/reply_check.json + a summary
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.decide import decide  # noqa: E402
from billkul.extract import extract_agreement, extract_challan, extract_invoice  # noqa: E402
from billkul.pipeline import INPUTS, _find  # noqa: E402
from billkul.readers import read_any  # noqa: E402
from billkul.reply import build_reply  # noqa: E402

SUP = {r["supplier_id"]: r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))}


def deals() -> list[tuple[str, Path, str, dict]]:
    out = []
    for d in sorted((ROOT / "cases").glob("case*")):
        sid = yaml.safe_load((d / "meta.yaml").read_text(encoding="utf-8"))["supplier_id"]
        out.append(("demo", d, sid, {}))
    out.append(("demo", ROOT / "cases" / "case03h", "SUP-GUPTA", {"rate:SKU-TSL-1K": "255"}))
    for label, truth_f in (("A", ROOT / "eval" / "cases_truth.json"), ("B", ROOT / "eval" / "setB" / "cases_truth.json")):
        base = truth_f.parent / "cases"
        for t in json.loads(truth_f.read_text(encoding="utf-8")):
            out.append((label, base / t["id"], t["supplier_id"], {}))
    return out


def one(item):
    label, d, sid, answers = item
    try:
        paths = {k: _find(d, v) for k, v in INPUTS.items()}
        reads = {k: read_any(p) for k, p in paths.items()}
        ex = {"agreement": extract_agreement(reads["agreement"], SUP[sid]["name"]), "challan": extract_challan(reads["challan"]),
              "invoice": extract_invoice(reads["invoice"])}
        dec = decide(ex, sid, answers)
        r = build_reply(dec)
        if r is None:
            return {"set": label, "deal": d.name + (" +answer" if answers else ""), "status": "no_message"}
        return {"set": label, "deal": d.name + (" +answer" if answers else ""), "decision": dec["status"], "status": r["status"],
                "guard_en": r["guard_en"], "guard_hi": r["guard_hi"], "numbers_ok": r["numbers_ok"], "lost": r["lost_number_roles"],
                "model": r["translation_model"], "text_en": r["text_en"], "text_hi": r["text_hi"], "back": r["back_translation"]}
    except Exception as e:  # noqa: BLE001
        return {"set": label, "deal": d.name, "status": f"error: {type(e).__name__}: {str(e)[:200]}"}


def main() -> None:
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(one, deals()))
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs" / "reply_check.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    for label in ("demo", "A", "B"):
        rs = [r for r in rows if r["set"] == label and r["status"] != "no_message"]
        ok = sum(r["status"] == "waiting_for_approval" for r in rs)
        print(f"{label}: {ok}/{len(rs)} messages passed every check")
        for r in rs:
            if r["status"] != "waiting_for_approval":
                print(f"   {r['deal']}: {r['status']} guard {r.get('guard_en')}/{r.get('guard_hi')} numbers {r.get('numbers_ok')} lost {r.get('lost')}")


if __name__ == "__main__":
    main()
