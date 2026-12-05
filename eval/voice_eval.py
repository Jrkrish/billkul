"""Voice set D: real WhatsApp voice notes (one speaker) against labels hashed in eval/FROZEN.txt before recording.

Usage: uv run python eval/voice_eval.py      -> eval/voiceD/results.json and eval/voiceD/RESULTS.md

Three versions of Billkul read every note, then decide the same bill:
  before  = commit 454d1f0 (2 Dec morning): the model's numbers are used as they come
  after   = numbers read by code (billkul/numbers.py); a number not in the words is repaired, dropped or asked
  prompt  = after + the fixed Whisper prompt of shop words (readers.ASR_PROMPT)
Every note gets a bill and challan built from its label: the challan shows the spoken qty, the bill the spoken qty
and either the spoken rate (pay) or a higher one (hold). Outcomes:
  right        = decided with no question, exact status and amount
  asked        = Billkul asked a question first (safe: no money moves before a person answers)
  silent_wrong = decided with no question, wrong status or amount  <- the number that matters
"""
from __future__ import annotations

import copy
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul import memory  # noqa: E402

memory.use_seed_only()
from billkul.decide import decide  # noqa: E402
from billkul.extract import check_agreement_numbers, extract_agreement  # noqa: E402
from billkul.readers import ASR_PROMPT, read_voice  # noqa: E402
from billkul import sie  # noqa: E402

SET = __import__("os").environ.get("VOICE_SET", "D").upper()
D = ROOT / "eval" / f"voice{SET}"
LABELS = json.loads((D / "lines.json").read_text(encoding="utf-8"))["lines"]
CAT = {r["sku"]: r for r in csv.DictReader(open(ROOT / "data" / "seed" / "catalog.csv", encoding="utf-8"))}
SUP = {r["supplier_id"]: r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))}


def papers(lab: dict, agreement: dict) -> dict:
    c = CAT[lab["sku"]]
    qty, rate, gst = lab["qty"], float(lab["bill_rate"]), float(c["gst_rate"])
    alias = c["aliases"].split("|")[0]
    taxable = qty * rate
    return {"agreement": agreement,
            "challan": {"supplier_mention": None, "date": None, "notes": None, "source": "challan.jpg",
                        "lines": [{"item_text": alias, "qty": qty, "unit": c["unit"], "evidence": f"{alias} - {qty} {c['unit']}",
                                   "evidence_found": True}]},
            "invoice": {"source": "invoice.pdf", "method": "table_parse", "invoice_no": f"T/{lab['id']}", "date": "30-11-2026",
                        "supplier_gstin": SUP[lab["supplier"]]["gstin"], "supplier_name": SUP[lab["supplier"]]["name"],
                        "credit_days": int(SUP[lab["supplier"]]["default_credit_days"]), "freight": 0.0, "taxable": taxable,
                        "tax": round(taxable * gst / 100, 2), "total": round(taxable * (1 + gst / 100), 2), "arithmetic_ok": True,
                        "lines": [{"line": 1, "desc": c["invoice_abbrev"], "hsn": c["hsn"], "qty": float(qty), "unit": c["unit"].upper(),
                                   "rate": rate, "gst_rate": gst, "amount": taxable}]}}


def truth_agreement(lab: dict, source: str) -> dict:
    c = CAT[lab["sku"]]
    return {"supplier_mention": None, "credit_days": None, "freight_by": "not_mentioned", "gst": "not_mentioned",
            "evidence": lab["say"], "evidence_found": True, "issues": [], "source": source,
            "lines": [{"item_text": c["aliases"].split("|")[0], "item_text_roman": c["name"], "qty": lab["qty"], "unit": c["unit"],
                       "rate": lab["rate"], "rate_basis": "stated", "offers": [lab["rate"]], "evidence": lab["say"],
                       "evidence_found": True, "number_issues": []}]}


def outcome(d: dict, exp: dict) -> str:
    if d["questions"]:
        return "asked"
    same = d["status"] == exp["status"] and abs((d["payment_voucher"] or {}).get("withheld", 0) - exp["payment_voucher"]["withheld"]) < 1
    return "right" if same else "silent_wrong"


def as_before(ag: dict) -> dict:
    """Undo today's number code: the model's own qty, no flagged numbers (commit 454d1f0 behaviour)."""
    ag = copy.deepcopy(ag)
    for ln in ag["lines"]:
        for f in ("qty", "rate"):
            if f"{f}_model" in ln:
                ln[f] = ln[f"{f}_model"]
        ln["number_issues"] = []
    return ag


def main() -> None:
    # set E arrived as AAC audio files (the capture named them .ogg); SIE's Whisper accepts AAC only inside an m4a
    # container, so each was copied into one with ffmpeg (-c:a copy, no re-encoding) before any scoring
    m4a = D / "audio" / "m4a"
    notes = sorted(m4a.glob("*.m4a")) if m4a.exists() else sorted(p for p in (D / "audio").glob("*.ogg"))
    rows = []
    for p in notes:
        n = int(p.stem)
        if n > len(LABELS):
            continue
        # set E: recordings arrived out of script order; order.json pairs each recording with its line by the product
        # and supplier heard (never by the numbers scored). Without the file, recording n is line n (set D).
        order = json.loads((D / "order.json").read_text(encoding="utf-8"))["by_recording"] if (D / "order.json").exists() else None
        lab = next(x for x in LABELS if x["id"] == order[str(n)]) if order else LABELS[n - 1]
        name = SUP[lab["supplier"]]["name"]
        exp = decide(papers(lab, truth_agreement(lab, p.name)), lab["supplier"], {})
        if exp["questions"]:  # N03: even heard perfectly, a rate unlike recent bills is confirmed; owner answers the truth
            exp = decide(papers(lab, truth_agreement(lab, p.name)), lab["supplier"],
                         {q["id"]: str(lab["rate"]) for q in exp["questions"] if q["id"].startswith("voice_rate:")})
        row = {"n": n, "id": lab["id"], "say": lab["say"], "truth": {"qty": lab["qty"], "rate": lab["rate"]},
               "expected": {"status": exp["status"], "withheld": exp["payment_voucher"]["withheld"]}}
        for variant, prompt in (("plain", None), ("prompt", ASR_PROMPT)):
            read = read_voice(p, prompt)
            ag = extract_agreement(read, name)
            versions = {"before": as_before(ag), "after": ag} if variant == "plain" else {"prompt": ag}
            for v, a in versions.items():
                ln = (a["lines"] or [{}])[0]
                d = decide(papers(lab, a), lab["supplier"], {})
                row[v] = {"heard": read["text"], "qty": ln.get("qty"), "rate": ln.get("rate"),
                          "qty_ok": ln.get("qty") is not None and abs(float(ln["qty"]) - lab["qty"]) < 0.01,
                          "rate_ok": ln.get("rate") is not None and abs(float(ln["rate"]) - lab["rate"]) < 0.01,
                          "lines": len(a["lines"]), "outcome": outcome(d, exp),
                          "questions": [q["id"] for q in d["questions"]], "status": d["status"],
                          "withheld": (d["payment_voucher"] or {}).get("withheld")}
        rows.append(row)
        print(n, lab["id"], {v: (row[v]["qty"], row[v]["rate"], row[v]["outcome"]) for v in ("before", "after", "prompt")}, flush=True)

    def tally(v: str, ids=None) -> dict:
        rs = [r for r in rows if ids is None or r["id"][0] == ids]
        t = {"n": len(rs)}
        for k in ("qty_ok", "rate_ok"):
            t[k] = sum(r[v][k] for r in rs)
        for o in ("right", "asked", "silent_wrong"):
            t[o] = sum(r[v]["outcome"] == o for r in rs)
        return t

    score = {v: {"all": tally(v), "natural": tally(v, "N"), "tricky": tally(v, "T")} for v in ("before", "after", "prompt")}
    (D / "results.json").write_text(json.dumps({"score": score, "rows": rows, "meter": sie.meter_summary() if hasattr(sie, "meter_summary") else None},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# Voice set {SET}: real WhatsApp voice notes, one speaker", "",
          f"{len(rows)} notes scored. Labels were hashed in eval/FROZEN.txt before recording. Speaker: the developer, not a fluent Hindi speaker.", "",
          "| | before (2 Dec morning) | after (numbers read by code) | after + Whisper prompt |", "| --- | --- | --- | --- |"]
    for label, key in (("Quantity heard right", "qty_ok"), ("Rate heard right", "rate_ok"), ("Decided right, no question", "right"),
                       ("Asked first (safe)", "asked"), ("**Decided wrong without asking**", "silent_wrong")):
        md.append(f"| {label} | " + " | ".join(f"{score[v]['all'][key]}/{score[v]['all']['n']}" for v in ("before", "after", "prompt")) + " |")
    md += ["", "Natural half / tricky half (decided wrong without asking): " +
           ", ".join(f"{v} {score[v]['natural']['silent_wrong']}/{score[v]['natural']['n']} and {score[v]['tricky']['silent_wrong']}/{score[v]['tricky']['n']}"
                     for v in ("before", "after", "prompt")), "", "## Every note", "",
           "| # | line | truth qty, rate | before | after | prompt | heard (plain) |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        cell = lambda v: f"{r[v]['qty']}, {r[v]['rate']} → {r[v]['outcome']}"  # noqa: E731
        md.append(f"| {r['n']} | {r['id']} | {r['truth']['qty']}, {r['truth']['rate']} | {cell('before')} | {cell('after')} | {cell('prompt')} | {r['after']['heard']} |")
    (D / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:12]))


if __name__ == "__main__":
    main()
