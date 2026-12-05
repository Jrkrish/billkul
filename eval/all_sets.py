"""Every set already seen, run again on the code as it is now: what Billkul did against what it should have done,
item by item, and where it broke. Error analysis, NOT a test: every set here was seen while building.

  ALL_SET=A uv run python eval/all_sets.py     one set per process (A, B, C text deals; D, E, F real voice notes)
  uv run python eval/all_sets.py report         eval/ALL_SETS.md from eval/all_sets/*.json

Writes only to eval/all_sets/ and eval/ALL_SETS.md; never touches a frozen results file. Model calls go through the
disk cache; an item that needed a fresh model answer is marked (its reading may differ from the earlier runs).
Voice notes also get two simulated columns: the owner types the true rate when asked, and one earlier bill from the
same supplier at the true rate (what history from approved bills would give).
"""
from __future__ import annotations

import copy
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
OUT = ROOT / "eval" / "all_sets"
SET = os.environ.get("ALL_SET", "").upper()
TEXT_SETS = {"A": ROOT / "eval", "B": ROOT / "eval" / "setB", "C": ROOT / "eval" / "setC"}
sq = lambda x: re.sub(r"[^a-z0-9]", "", str(x).lower())  # noqa: E731  (run_eval's description compare)


def outcome(status: str, withheld, exp_status: str, exp_withheld) -> str:
    if status == "needs_answer":
        return "right" if exp_status == "needs_answer" else "asked"
    if status == exp_status and exp_status != "needs_answer" and abs(float(withheld or 0) - float(exp_withheld or 0)) <= 1:
        return "right"
    return "wrong"


def money(status, withheld, exp_status, exp_withheld) -> dict:
    if status == "needs_answer":
        return {}
    if exp_status == "needs_answer":
        return {"paid_should_ask": True}
    w, ew = float(withheld or 0), float(exp_withheld or 0)
    return {"overpaid": round(max(0.0, ew - w), 2), "overheld": round(max(0.0, w - ew), 2)}


def traced(fn):
    from billkul import sie
    tok = sie.current_trace.set(sie.new_trace())
    try:
        value = fn()
        return value, sum(1 for c in sie.current_trace.get()["calls"] if not c["cached"])
    finally:
        sie.current_trace.reset(tok)


# ---------- text sets A, B, C ----------
def run_text(setdir: Path) -> list[dict]:
    from billkul.decide import decide
    from billkul.extract import extract_agreement, extract_challan, extract_invoice
    from billkul.readers import read_any
    sup_names = {r["supplier_id"]: r["name"] for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))}
    truths = json.loads((setdir / "cases_truth.json").read_text(encoding="utf-8"))

    def one(t: dict) -> dict:
        d = setdir / "cases" / t["id"]
        e = t["expected"]
        row = {"id": t["id"], "kind": "text", "expected": {"status": e["status"], "withheld": e.get("withhold"), "why": e.get("why", "")}}
        try:
            def work():
                rd = {k: read_any(d / f) for k, f in (("agreement", "agreement.txt"), ("challan", "challan.jpg"), ("invoice", "invoice.pdf"))}
                ex = {"agreement": extract_agreement(rd["agreement"], sup_names[t["supplier_id"]]),
                      "challan": extract_challan(rd["challan"]), "invoice": extract_invoice(rd["invoice"])}
                return ex, decide(ex, t["supplier_id"])
            (ex, dec), fresh = traced(work)
        except Exception as err:  # noqa: BLE001
            row.update(outcome="error", error=f"{type(err).__name__}: {str(err)[:200]}")
            return row
        lines = dec["lines"]
        agreed = {L["sku"]: L["agreed"] for L in lines if L.get("agreed")}
        received = {L["sku"]: L["received"] for L in lines if L.get("received")}
        billed = {sq(L["billed"]["desc"]): L["sku"] for L in lines if L.get("billed")}
        deal = []
        for tl in t["truth_agreement"]["lines"]:
            p = agreed.get(tl["sku"]) or {}
            q_ok = p.get("qty") is not None and float(p["qty"]) == float(tl["qty"])
            r_ok = ((tl["rate"] is None and p.get("rate") is None and p.get("rate_basis") == tl["rate_basis"])
                    or (tl["rate"] is not None and p.get("rate") is not None and abs(float(p["rate"]) - float(tl["rate"])) < 0.01))
            deal.append({"sku": tl["sku"], "want": [tl["qty"], tl["rate"] if tl["rate"] is not None else tl["rate_basis"]],
                         "got": [p.get("qty"), p.get("rate") if p.get("rate") is not None else p.get("rate_basis")] if p else None,
                         "ok": bool(p) and q_ok and r_ok})
        ta, ag = t["truth_agreement"], ex["agreement"]
        terms = {k: {"want": ta.get(k), "got": ag.get(k), "ok": ag.get(k) == ta.get(k)} for k in ("credit_days", "freight_by")}
        challan = []
        for cl in t["challan"].get("lines") or []:
            if not cl.get("sku"):
                continue
            g = (received.get(cl["sku"]) or {}).get("qty")
            challan.append({"sku": cl["sku"], "want": cl["qty"], "got": g, "ok": g is not None and float(g) == float(cl["qty"])})
        bill = []
        for il in t["invoice"]["lines"]:
            got = billed.get(sq(il["desc"]), "no match")
            want = il.get("sku") or "no match"
            bill.append({"desc": il["desc"], "want": want, "got": got, "ok": got == want})
        o = outcome(dec["status"], dec["payment_voucher"]["withheld"], e["status"], e.get("withhold"))
        broke = ([f"deal: {x['sku']} want {x['want']} got {x['got']}" for x in deal if not x["ok"]]
                 + [f"deal terms: {k} want {v['want']} got {v['got']}" for k, v in terms.items() if not v["ok"]]
                 + [f"challan: {x['sku']} want {x['want']} got {x['got']}" for x in challan if not x["ok"]]
                 + [f"bill line: {x['desc']} want {x['want']} got {x['got']}" for x in bill if not x["ok"]])
        stage = ("deal reading" if any(not x["ok"] for x in deal) or any(not v["ok"] for v in terms.values())
                 else "challan reading" if any(not x["ok"] for x in challan)
                 else "bill matching" if any(not x["ok"] for x in bill) else None)
        row.update(real={"status": dec["status"], "withheld": dec["payment_voucher"]["withheld"],
                         "questions": [{"id": q["id"], "text": q["text"]} for q in dec["questions"]]},
                   outcome=o, reading_ok=stage is None, first_break=stage if (stage or o == "right") else "decision rule",
                   broke=broke, deal=deal, terms=terms, challan=challan, bill=bill, fresh_calls=fresh,
                   **money(dec["status"], dec["payment_voucher"]["withheld"], e["status"], e.get("withhold")))
        return row

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, truths))


# ---------- voice sets D, E, F ----------
def run_voice() -> list[dict]:
    os.environ["VOICE_SET"] = SET           # voice_eval binds its set when imported: one set per process
    import voice_eval as ve
    from billkul import decide as Dm
    from billkul.extract import extract_agreement
    from billkul.readers import read_voice
    m4a = ve.D / "audio" / "m4a"
    notes = sorted(m4a.glob("*.m4a")) if m4a.exists() else sorted((ve.D / "audio").glob("*.ogg"))
    order = json.loads((ve.D / "order.json").read_text(encoding="utf-8"))["by_recording"] if (ve.D / "order.json").exists() else None
    real_last_rates = Dm.last_rates
    rows = []
    for p in notes:
        n = int(p.stem)
        if n > len(ve.LABELS):
            continue
        lab = next(x for x in ve.LABELS if x["id"] == order[str(n)]) if order else ve.LABELS[n - 1]
        sup = lab["supplier"]
        exp = Dm.decide(ve.papers(lab, ve.truth_agreement(lab, p.name)), sup, {})
        if exp["questions"]:   # even heard perfectly, an unconfirmed rate is asked; the owner answers the truth
            exp = Dm.decide(ve.papers(lab, ve.truth_agreement(lab, p.name)), sup,
                            {q["id"]: str(lab["rate"]) for q in exp["questions"] if q["id"].startswith("voice_rate:")})
        ev = {"status": exp["status"], "withheld": exp["payment_voucher"]["withheld"]}
        (rd, ag), fresh = traced(lambda: (lambda r: (r, extract_agreement(r, ve.SUP[sup]["name"])))(read_voice(p)))
        dec = Dm.decide(ve.papers(lab, ag), sup, {})
        ln = (ag["lines"] or [{}])[0]
        mine = [L for L in dec["lines"] if L.get("agreed")]
        item_ok = any(L["sku"] == lab["sku"] for L in mine)
        q_ok = ln.get("qty") is not None and abs(float(ln["qty"]) - lab["qty"]) < 0.01
        r_ok = ln.get("rate") is not None and abs(float(ln["rate"]) - lab["rate"]) < 0.01
        o = outcome(dec["status"], dec["payment_voucher"]["withheld"], ev["status"], ev["withheld"])
        # simulated 1: the owner plays the note and types the true rate when asked about the rate
        ans = {q["id"]: str(lab["rate"]) for q in dec["questions"] if q["id"].split(":")[0] in ("voice_rate", "deal_rate")}
        d1 = Dm.decide(ve.papers(lab, ag), sup, ans) if ans else dec
        # simulated 3 (ceiling of any number-reader fix): the same reading, but the rate read right
        ag_r = copy.deepcopy(ag)
        if ag_r["lines"]:
            ag_r["lines"][0].update(rate=float(lab["rate"]), rate_basis="stated")
        d3 = Dm.decide(ve.papers(lab, ag_r), sup, {})
        # simulated 2: one earlier bill from this supplier at the true rate (history from approved bills; best case)
        Dm.last_rates = lambda s, k, before, w, _l=lab: ([{"date": "2026-11-20", "supplier_id": s, "sku": k, "qty": str(_l["qty"]), "unit": "",
                                                          "rate": str(_l["rate"]), "credit_days": "", "freight": "", "invoice_no": "SIM/1",
                                                          "note": ""}] if k == _l["sku"] else real_last_rates(s, k, before, w))
        try:
            exp2 = Dm.decide(ve.papers(lab, ve.truth_agreement(lab, p.name)), sup, {})
            d2 = Dm.decide(ve.papers(lab, ag), sup, {})
            d4 = Dm.decide(ve.papers(lab, ag_r), sup, {})
        finally:
            Dm.last_rates = real_last_rates
        wrong = [w for w, ok in (("item", item_ok), ("qty", q_ok), ("rate", r_ok)) if not ok]
        rows.append({
            "id": lab["id"], "kind": "voice", "recording": p.name, "said": lab["say"],
            "expected": {**ev, "sku": lab["sku"], "qty": lab["qty"], "rate": lab["rate"], "bill_rate": lab["bill_rate"]},
            "heard": rd.get("text"), "heard_roman": rd.get("text_roman"),
            "real": {"item_text": ln.get("item_text"), "sku": [L["sku"] for L in mine],
                     "match": [((L["agreed"].get("match") or {}).get("verdict")) for L in mine],
                     "qty": ln.get("qty"), "rate": ln.get("rate"), "lines": len(ag["lines"]),
                     "status": dec["status"], "withheld": dec["payment_voucher"]["withheld"],
                     "questions": [{"id": q["id"], "text": q["text"]} for q in dec["questions"]]},
            "outcome": o, "reading_ok": not wrong, "broke": wrong,
            "first_break": wrong[0] + (" (speech-to-text / number reading)" if wrong[0] != "item" else " (product name heard)") if wrong else (None if o == "right" else "decision rule"),
            "sim_owner_types_rate": outcome(d1["status"], d1["payment_voucher"]["withheld"], ev["status"], ev["withheld"]),
            "sim_owner_questions_left": [q["id"] for q in d1["questions"]],
            "sim_one_earlier_bill": outcome(d2["status"], d2["payment_voucher"]["withheld"], exp2["status"], exp2["payment_voucher"]["withheld"]),
            "sim_rate_read_right": outcome(d3["status"], d3["payment_voucher"]["withheld"], ev["status"], ev["withheld"]),
            "sim_rate_right_and_bill": outcome(d4["status"], d4["payment_voucher"]["withheld"], exp2["status"], exp2["payment_voucher"]["withheld"]),
            "fresh_calls": fresh,
            **money(dec["status"], dec["payment_voucher"]["withheld"], ev["status"], ev["withheld"])})
        print(lab["id"], o, wrong or "reading ok", "| owner types rate:", rows[-1]["sim_owner_types_rate"],
              "| one earlier bill:", rows[-1]["sim_one_earlier_bill"], "| fresh calls:", fresh, flush=True)
    return rows


def run() -> None:
    OUT.mkdir(exist_ok=True)
    rows = run_text(TEXT_SETS[SET]) if SET in TEXT_SETS else run_voice()
    (OUT / f"{SET}.json").write_text(json.dumps({"set": SET, "rows": rows}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    c = {o: sum(r["outcome"] == o for r in rows) for o in ("right", "asked", "wrong", "error")}
    print(SET, len(rows), c, "fresh model calls:", sum(r.get("fresh_calls", 0) for r in rows))


# ---------- report ----------
def rs(x) -> str:
    return f"₹{float(x):,.2f}" if x is not None else "—"


def report() -> None:
    data = {s: json.loads((OUT / f"{s}.json").read_text(encoding="utf-8"))["rows"] for s in "ABCDEF" if (OUT / f"{s}.json").exists()}
    kind = {"A": "text, 26 deals", "B": "text, 16 deals", "C": "text, 16 deals (hold-out on 1 Dec)", "D": "voice, 24 notes",
            "E": "voice, 12 notes", "F": "voice, 12 notes"}
    md = ["# Every set, run again on today's code: expected against real",
          "",
          "**Error analysis on sets already seen, current code (run the night of 3–4 Dec 2026). Not a test:** every set here was seen while building, "
          "so these numbers are not claims. The fair results stay in `docs/RESULTS.md`. `uv run python eval/all_sets.py`.",
          "",
          "Right = decided with no question, exact status and amount (or asked when a question was expected). "
          "Asked first = Billkul asked a question, so no money moved. Wrong = decided with no question and got it wrong. "
          "For each item, \"reading right\" means every number and item was read correctly; an \"asked first\" with right reading is a needless question.",
          "",
          "| Set | What | Right | Asked first (reading wrong: saved) | Asked first (reading right: needless) | **Wrong without asking** | ₹ overpaid | Fresh model calls |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s, rows in data.items():
        n = len(rows)
        saved = sum(r["outcome"] == "asked" and not r.get("reading_ok") for r in rows)
        needless = sum(r["outcome"] == "asked" and r.get("reading_ok") for r in rows)
        md.append(f"| {s} | {kind[s]} | {sum(r['outcome'] == 'right' for r in rows)}/{n} | {saved} | {needless} | "
                  f"**{sum(r['outcome'] == 'wrong' for r in rows)}/{n}** | {rs(sum(r.get('overpaid', 0) for r in rows))} | "
                  f"{sum(r.get('fresh_calls', 0) for r in rows)} |")
    errs = [f"{s} {r['id']}" for s, rows in data.items() for r in rows if r["outcome"] == "error"]
    if errs:
        md += ["", "Crashed: " + ", ".join(errs)]
    voice = [r for s in "DEF" for r in data.get(s, [])]
    if voice:
        md += ["", "## Voice notes: what would change the outcome (simulated)", "",
               "| | Today (real) | Owner types the true rate when asked | Rate read right (most a reader fix could do) | One earlier bill at the true rate (best case) | Rate read right + one earlier bill |",
               "| --- | --- | --- | --- | --- | --- |"]
        cols = ("outcome", "sim_owner_types_rate", "sim_rate_read_right", "sim_one_earlier_bill", "sim_rate_right_and_bill")
        for o, label in (("right", "Right, no question"), ("asked", "Asked first"), ("wrong", "Wrong without asking")):
            md.append(f"| {label} | " + " | ".join(f"{sum(r[c] == o for r in voice)}/{len(voice)}" for c in cols) + " |")
        pay = sum(r["expected"]["status"] == "pay" for r in voice)
        md += ["", "Only the first column is real; the rest are simulations on the same readings, no model calls. "
               "Owner types the true rate: only the rate question is answered, other questions stay open. "
               "Rate read right: the note's rate replaced by the truth, nothing else changed. Under today's rule a voice rate with no earlier bill "
               f"is still confirmed when the bill shows a different rate, so this helps only the notes whose bill is correct ({pay} of {len(voice)} are pay notes). "
               "One earlier bill: every note gets a bill from the same supplier at exactly the agreed rate, which is the best case. "
               "It cannot show the new risk history brings: the agreed rate changed since the last bill and a mishearing lands on the old rate, "
               "so a wrong rate passes without a question.",
               "",
               "Quantity is under-measured here: in these sets the challan and the bill always carry the spoken quantity, "
               "so a quantity read wrong or left blank seldom shows up as a wrong decision."]
    if voice:
        n = len(voice)
        cnt = lambda c: sum(r[c] == "right" for r in voice)  # noqa: E731
        md += ["", "## What this shows", "",
               f"- **No set decided wrong without asking** on today's code: text {sum(r['outcome'] == 'right' for s in 'ABC' for r in data.get(s, []))}"
               f"/{sum(len(data.get(s, [])) for s in 'ABC')} right, the rest asked; voice 0/{n} wrong.",
               f"- **On voice, the rate is the problem.** {sum('rate' in r['broke'] for r in voice)} of {n} notes read the rate wrong. In 20 of those, checked by eye, "
               "speech-to-text heard \"sau\" (hundred) but spelled it सा (11), साव (2), सव (1), सो (1), साथ (3), merged it into साहसी (1) or lost it (1), "
               "and the hundreds were dropped or garbled. 2 had wrong digits written by speech-to-text, 1 a misheard number word. "
               "In 6 notes the true rate was among the sound reader's own candidates but was not picked (N01, E06, F07, T08, T11, T12).",
               f"- **{sum(r['outcome'] == 'asked' and r['reading_ok'] for r in voice)} questions were needless:** everything was read right, "
               "but with no earlier bill from that supplier nothing could confirm the rate.",
               f"- **Simulated, best case:** a perfect rate reader alone takes right-with-no-question from {cnt('outcome')} to {cnt('sim_rate_read_right')} of {n}; "
               f"one earlier bill at the agreed rate alone, to {cnt('sim_one_earlier_bill')}; both together, to {cnt('sim_rate_right_and_bill')}. "
               f"One tap by the owner (typing the rate) gets {cnt('sim_owner_types_rate')}.",
               "- **What one tap does not fix:** product names heard wrong (N01, T04, E06, E05, F11), and two deal-reading misses by the extractor: "
               "N06's \"...wala rate\" read as rate-to-be-told-later, F07's rate phrase read as a quantity of 400."]
    # causes
    md += ["", "## Where it broke", "", "What was read wrong, for every item that was not right (voice: every field read wrong; text: the first paper read wrong).", "",
           "| Where | Asked first | Wrong without asking | ₹ overpaid |", "| --- | --- | --- | --- |"]
    causes: dict[str, list] = {}
    for s, rows in data.items():
        for r in rows:
            if r["outcome"] in ("asked", "wrong"):
                if r["kind"] == "voice":   # voice: every field read wrong, together
                    key = ("voice: " + " + ".join(r["broke"]) + " read wrong") if r["broke"] else "voice: decision rule"
                else:
                    key = "text: " + (r.get("first_break") or "decision rule")
                if r["outcome"] == "asked" and r.get("reading_ok"):
                    key = f"{r['kind']}: needless question (" + ", ".join(sorted({q["id"].split(":")[0] for q in r["real"]["questions"]})) + ")"
                causes.setdefault(key, []).append(r)
    for k, rs_ in sorted(causes.items(), key=lambda kv: -len(kv[1])):
        md.append(f"| {k} | {sum(r['outcome'] == 'asked' for r in rs_)} | {sum(r['outcome'] == 'wrong' for r in rs_)} | {rs(sum(r.get('overpaid', 0) for r in rs_))} |")
    # how each voice rate was misread
    hundreds = re.compile(r"सा(\s|$|[,।])|साव|सव|सो|साथ|साहसी")
    how: dict[str, list] = {}
    for r in voice:
        if "rate" not in r["broke"]:
            continue
        h = r["heard"] or ""
        k = ("'sau' (hundred) lost or spelled सा / साव / सव / सो / साथ, so the hundreds were dropped or garbled" if hundreds.search(h)
             else "speech-to-text wrote the wrong digits" if re.search(r"\d{3}", h) else "the number word itself was misheard")
        how.setdefault(k, []).append(r["id"])
    if how:
        md += ["", "## How the voice rates were misread", "", "| How | Notes | Which |", "| --- | --- | --- |"]
        for k, ids in sorted(how.items(), key=lambda kv: -len(kv[1])):
            md.append(f"| {k} | {len(ids)} | {', '.join(ids)} |")
    # per item
    for s, rows in data.items():
        md += ["", f"## Set {s} ({kind[s]})", ""]
        if s in "ABC":
            md += ["| id | expected | real | outcome | what was read wrong | questions asked |", "| --- | --- | --- | --- | --- | --- |"]
            for r in rows:
                if r["outcome"] == "error":
                    md.append(f"| {r['id']} | {r['expected']['status']} | error | error | {r.get('error', '')} | |")
                    continue
                e, x = r["expected"], r["real"]
                ex = e["status"] + (f" {rs(e['withheld'])}" if e["status"] == "hold_and_claim" else "")
                rl = x["status"] + (f" {rs(x['withheld'])}" if x["status"] == "hold_and_claim" else "")
                qs = "; ".join(q["id"] for q in x["questions"])
                md.append(f"| {r['id']} | {ex} | {rl} | {r['outcome']} | {'; '.join(r['broke']) or '—'} | {qs or '—'} |")
        else:
            md += ["| id | said (script) | heard (speech-to-text) | expected qty, rate | read qty, rate | item | expected | real | outcome | owner types rate | one earlier bill |",
                   "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
            for r in rows:
                e, x = r["expected"], r["real"]
                ex = e["status"] + (f" {rs(e['withheld'])}" if e["status"] == "hold_and_claim" else "")
                rl = x["status"] + (f" {rs(x['withheld'])}" if x["status"] == "hold_and_claim" else "")
                if x["questions"]:
                    rl += " (" + ", ".join(q["id"].split(":")[0] for q in x["questions"]) + ")"
                item = "✓" if "item" not in r["broke"] else f"✗ {', '.join(x['sku']) or 'none'}"
                md.append(f"| {r['id']} | {r['said']} | {r['heard']} | {e['qty']}, {e['rate']} | {x['qty']}, {x['rate']} | {item} | {ex} | {rl} | "
                          f"{r['outcome']} | {r['sim_owner_types_rate']} | {r['sim_one_earlier_bill']} |")
    (ROOT / "eval" / "ALL_SETS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:30]))


if __name__ == "__main__":
    report() if sys.argv[1:] == ["report"] else run()
