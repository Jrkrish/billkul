"""Score Billkul vs baselines on a test set.

Usage: EVAL_SET=A|B uv run python eval/run_eval.py      (A = eval/cases_truth.json + eval/cases, B = eval/setB/...)
Writes <set dir>/results.json and <set dir>/RESULTS.md. Cost = credits_charged reported by SIE (1 credit = $0.00001).
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
from billkul import memory  # noqa: E402

memory.use_seed_only()
from baselines import keyword_baseline, llm_context_baseline, llm_only_baseline  # noqa: E402

from billkul import sie  # noqa: E402
from billkul.decide import decide  # noqa: E402
from billkul.extract import extract_agreement, extract_challan, extract_invoice  # noqa: E402
from billkul.readers import read_any  # noqa: E402
from billkul.reply import build_reply  # noqa: E402

SET = os.environ.get("EVAL_SET", "A").upper()
SETDIR = ROOT / "eval" if SET == "A" else ROOT / "eval" / f"set{SET}"
CASES = SETDIR / "cases"
SUP = {r["supplier_id"]: r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))}
SYSTEMS = ("keyword", "llm_only", "llm_context", "billkul")
LABEL = {"keyword": "Keyword + fuzzy", "llm_only": "One LLM call", "llm_context": "One LLM call + catalogue + history", "billkul": "**Billkul**"}


def tagged(tag, fn, *a):
    tok = sie.current_tag.set(tag)
    try:
        return fn(*a)
    finally:
        sie.current_tag.reset(tok)


def run_case(truth: dict) -> dict:
    d = CASES / truth["id"]
    out = {"id": truth["id"], "expected": truth["expected"]}
    try:
        reads = {k: tagged("reads", read_any, d / f) for k, f in (("agreement", "agreement.txt"), ("challan", "challan.jpg"), ("invoice", "invoice.pdf"))}
        sup = truth["supplier_id"]
        name = SUP[sup]["name"]

        def billkul():
            ex = {"agreement": extract_agreement(reads["agreement"], name), "challan": extract_challan(reads["challan"]),
                  "invoice": extract_invoice(reads["invoice"])}
            return {"extracted": ex, "decision": decide(ex, sup)}
        bk = tagged("billkul", billkul)
        out["billkul"] = {"status": bk["decision"]["status"], "withhold": bk["decision"]["payment_voucher"]["withheld"],
                          "decision": bk["decision"], "extracted": bk["extracted"]}
        try:
            r = tagged("billkul_reply", build_reply, bk["decision"])
            out["billkul"]["reply_status"] = (r or {}).get("status", "none")
        except Exception as e:  # noqa: BLE001
            out["billkul"]["reply_status"] = f"error: {e}"
    except Exception as e:  # noqa: BLE001 - reading or Billkul failed: the whole deal counts as an error
        out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        return out
    # Each baseline is isolated: its crash counts against that baseline only (status "error" = wrong).
    for key, fn, args in (("keyword", keyword_baseline, (reads, sup)), ("llm_only", llm_only_baseline, (reads, name)),
                          ("llm_context", llm_context_baseline, (reads, sup, name))):
        try:
            res = tagged(key, fn, *args)
            if key == "keyword":
                out[key] = {"status": res["decision"]["status"], "withhold": res["decision"]["payment_voucher"]["withheld"],
                            "decision": res["decision"], "extracted": res["extracted"]}
            else:
                out[key] = {"status": res["status"], "withhold": res["withhold_rupees"], "reasons": res["reasons"]}
        except Exception as e:  # noqa: BLE001
            out[key] = {"status": "error", "withhold": None, "error": f"{type(e).__name__}: {str(e)[:200]}",
                        "decision": {"lines": []}, "extracted": {"agreement": {}}}
    return out


def money_errors(sys_res: dict, e: dict) -> tuple[float, float, int]:
    """(rupees overpaid, rupees wrongly withheld, paid-without-asking count).
    A system that asks (needs_answer) or crashes (error) pays nothing yet, so it cannot overpay on that deal."""
    if sys_res["status"] in ("needs_answer", "error"):
        return 0.0, 0.0, 0
    w = float(sys_res["withhold"] or 0)
    if e["status"] == "needs_answer":
        return 0.0, 0.0, 1
    ew = float(e["withhold"] or 0)
    return max(0.0, ew - w), max(0.0, w - ew), 0


def score(results: list[dict], truths: dict) -> dict:
    s = {k: {"status_ok": 0, "withhold_ok": 0, "withhold_n": 0, "n": 0, "overpaid": 0.0, "overheld": 0.0, "paid_not_asked": 0} for k in SYSTEMS}
    sku = {k: {"ok": 0, "n": 0} for k in ("keyword", "billkul")}
    fields = {k: {"ok": 0, "n": 0} for k in ("keyword", "billkul")}
    for r in results:
        if "error" in r:
            continue
        e = r["expected"]
        for k in SYSTEMS:
            s[k]["n"] += 1
            st_ok = r[k]["status"] == e["status"]
            s[k]["status_ok"] += st_ok
            if e["status"] != "needs_answer":
                s[k]["withhold_n"] += 1
                s[k]["withhold_ok"] += st_ok and abs(float(r[k]["withhold"] or 0) - float(e["withhold"] or 0)) <= 1.0
            op, oh, pna = money_errors(r[k], e)
            s[k]["overpaid"] += op
            s[k]["overheld"] += oh
            s[k]["paid_not_asked"] += pna
        t = truths[r["id"]]
        for k in ("keyword", "billkul"):
            dec = r[k]["decision"]
            # scorer fix: the PDF reader can drop spaces ("SOYA REF" -> "SOYAREF"), so compare descriptions without spaces
            sq = lambda x: re.sub(r"[^a-z0-9]", "", str(x).lower())  # noqa: E731
            billed = {sq(L["billed"]["desc"]): L["sku"] for L in dec["lines"] if L.get("billed")}
            for il in t["invoice"]["lines"]:
                sku[k]["n"] += 1
                sku[k]["ok"] += (billed.get(sq(il["desc"])) == il["sku"]) if il.get("sku") else (sq(il["desc"]) not in billed)
            ta = t["truth_agreement"]
            agr = {L["sku"]: L["agreed"] for L in dec["lines"] if L.get("agreed")}
            for tl in ta["lines"]:
                p = agr.get(tl["sku"])
                fields[k]["n"] += 2
                fields[k]["ok"] += bool(p) and p.get("qty") is not None and float(p["qty"]) == float(tl["qty"])
                fields[k]["ok"] += bool(p) and ((tl["rate"] is None and p.get("rate") is None and p.get("rate_basis") == tl["rate_basis"])
                                                or (tl["rate"] is not None and p.get("rate") is not None and abs(float(p["rate"]) - float(tl["rate"])) < 0.01))
            ex = r[k]["extracted"]["agreement"]
            fields[k]["n"] += 2
            fields[k]["ok"] += ex.get("credit_days") == ta.get("credit_days")
            fields[k]["ok"] += ex.get("freight_by") == ta.get("freight_by")
    m = sie.METER
    n = max(1, len([r for r in results if "error" not in r]))
    rc = m.get("reads", {}).get("credits", 0.0)
    cr = lambda tag: m.get(tag, {}).get("credits", 0.0)  # noqa: E731
    cost = {"keyword": rc / n, "llm_only": (rc + cr("llm_only")) / n, "llm_context": (rc + cr("llm_context")) / n,
            "billkul": (rc + cr("billkul")) / n, "billkul_with_reply": (rc + cr("billkul") + cr("billkul_reply")) / n}
    cost["setup_catalogue_index_once"] = cr("setup_catalogue_index")
    return {"set": SET, "status": s, "sku": sku, "fields": fields, "credits_per_deal": cost, "meter": m, "n": n}


def pct(a, b):
    return f"{100 * a / b:.0f}% ({a}/{b})" if b else "—"


def main() -> None:
    truths = {t["id"]: t for t in json.loads((SETDIR / "cases_truth.json").read_text(encoding="utf-8"))}
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run_case, truths.values()))
    sc = score(results, truths)
    (SETDIR / "results.json").write_text(json.dumps({"score": sc, "results": results}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    S, K, F, C = sc["status"], sc["sku"], sc["fields"], sc["credits_per_deal"]
    head = "| | " + " | ".join(LABEL[k] for k in SYSTEMS) + " |"
    md = [f"# Eval set {SET}: {sc['n']} synthetic deals\n", head, "| --- " * (len(SYSTEMS) + 1) + "|",
          "| Decision right (pay / hold / ask) | " + " | ".join(pct(S[k]["status_ok"], S[k]["n"]) for k in SYSTEMS) + " |",
          "| Amount to withhold exact (±₹1), pay/hold deals | " + " | ".join(pct(S[k]["withhold_ok"], S[k]["withhold_n"]) for k in SYSTEMS) + " |",
          "| ₹ that would be OVERPAID (under-claimed) | " + " | ".join(f"₹{S[k]['overpaid']:,.2f}" for k in SYSTEMS) + " |",
          "| Deals paid when it should have asked | " + " | ".join(str(S[k]["paid_not_asked"]) for k in SYSTEMS) + " |",
          "| ₹ wrongly withheld (over-claimed) | " + " | ".join(f"₹{S[k]['overheld']:,.2f}" for k in SYSTEMS) + " |",
          f"| Bill line → right catalogue item / 'no match' | {pct(K['keyword']['ok'], K['keyword']['n'])} | — | — | {pct(K['billkul']['ok'], K['billkul']['n'])} |",
          f"| Deal terms extracted (qty, rate, credit, freight) | {pct(F['keyword']['ok'], F['keyword']['n'])} | — | — | {pct(F['billkul']['ok'], F['billkul']['n'])} |",
          "| SIE credits per deal (incl. reading; 1 credit = $0.00001) | " + " | ".join(f"{C[k]:.0f}" for k in SYSTEMS) + f" (+ Hindi reply: {C['billkul_with_reply']:.0f}) |",
          f"| One-time catalogue indexing (not per deal) | | | | {C['setup_catalogue_index_once']:.0f} credits |",
          ""]
    errs = [f"{r['id']}: {r['error']}" for r in results if "error" in r]
    if errs:
        md += ["Errors: " + "; ".join(errs), ""]
    md += ["## Per deal (D = decision right, A = amount right)", "| id | expected | " + " | ".join(SYSTEMS) + " |", "| --- " * (len(SYSTEMS) + 2) + "|"]
    for r in results:
        if "error" in r:
            md.append(f"| {r['id']} | {r['expected']['status']} | " + " | ".join("error" for _ in SYSTEMS) + " |")
            continue
        e = r["expected"]

        def cell(k):
            x = r[k]
            dok = x["status"] == e["status"]
            amt = f" ₹{float(x['withhold'] or 0):,.2f}" if x["status"] == "hold_and_claim" else ""
            aok = "" if e["status"] == "needs_answer" else (" A✓" if dok and abs(float(x["withhold"] or 0) - float(e["withhold"] or 0)) <= 1 else " A✗")
            return f"{x['status']}{amt} D{'✓' if dok else '✗'}{aok}"
        ew = f" ₹{e['withhold']:,.2f}" if e.get("withhold") else ""
        md.append(f"| {r['id']} | {e['status']}{ew} | " + " | ".join(cell(k) for k in SYSTEMS) + " |")
    (SETDIR / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:13]))


if __name__ == "__main__":
    main()
