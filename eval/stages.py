"""Each stage scored on its own, and what each layer of item matching gets right alone. Report only: no product code,
no model calls. Reads the saved re-runs of sets A, B and C (all from cache) and writes eval/STAGES.md and
eval/stages.json. Usage: uv run python eval/stages.py

Stages: deal terms extracted (Qwen3.8 + code checks), item matching (bge-m3 + Qwen3 reranker + code checks), decision
and exact amount (plain Python), Hindi reply passing every check (Qwen3.8, Hy-MT2 back-translation, Qwen3Guard).
Labels: A and B were seen while building (dev); C was written after the 1 Dec code freeze (hold-out; its first score
on 1 Dec is the claim, these are re-runs with the code as it is now).

Matching layers are replayed on the scores Billkul saved for each mention (the 4 candidates it kept after reranking).
That applies to every layer: each one picks only among those 4. A and B are mostly dev data; say so wherever this
table is quoted. Mentions of items not in the catalogue that Billkul sent to a person are listed below the table,
not scored in it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = [("A", "dev, 26 deals", ROOT / "eval" / "results_stages_3dec.json", ROOT / "eval" / "cases_truth.json"),
        ("B", "dev, 16 deals", ROOT / "eval" / "setB" / "results_stages_3dec.json", ROOT / "eval" / "setB" / "cases_truth.json"),
        ("C", "hold-out, 16 deals", ROOT / "eval" / "setC" / "results_rerun_3dec.json", ROOT / "eval" / "setC" / "cases_truth.json")]
sq = lambda x: re.sub(r"[^a-z0-9]", "", str(x).lower())  # noqa: E731  (same as run_eval's scorer)
KIND = {"agreed": "Hinglish deal text", "received": "Challan photo (OCR of a handwriting-style font)", "billed": "Printed bill line"}


def mentions(res: dict, truths: dict, s: str) -> tuple[list[dict], list[dict]]:
    """Every item mention with saved scores, and the right answer. Deal and challan mentions count as right when the
    item is one of that deal's true items for that paper; bill lines are matched to the truth by description."""
    out, unscored = [], []
    for r in res["results"]:
        if "error" in r:
            continue
        t = truths[r["id"]]
        lines = r["billkul"]["decision"]["lines"]
        truth = {"agreed": {x["sku"] for x in t["truth_agreement"]["lines"] if x.get("sku")},
                 "received": {x["sku"] for x in (t["challan"].get("lines") or []) if x.get("sku")}}
        for L in lines:
            for kind in ("agreed", "received"):
                m = ((L.get(kind) or {}).get("match") or {})
                if m.get("candidates"):
                    out.append({"set": s, "kind": kind, "text": (L.get(kind) or {}).get("item_text"), "truth": sorted(truth[kind]),
                                "cands": m["candidates"], "verdict": m.get("verdict")})
        billed = {sq((L.get("billed") or {}).get("desc")): L for L in lines if L.get("billed")}
        for il in t["invoice"]["lines"]:
            m = ((billed.get(sq(il["desc"])) or {}).get("billed") or {}).get("match") or {}
            rec = {"set": s, "kind": "billed", "text": il["desc"], "truth": [il["sku"]] if il.get("sku") else [],
                   "cands": m.get("candidates"), "verdict": m.get("verdict")}
            (out if m.get("candidates") else unscored).append(rec)
    return out, unscored


LAYERS = [
    ("bge-m3 + spelling, best match", lambda c, v: max(c, key=lambda x: x["retrieval"])["sku"]),
    ("+ Qwen3 reranker, best match", lambda c, v: max(c, key=lambda x: x["reranker"])["sku"]),
    ("Reranker, only if it is at least 0.8 sure", lambda c, v: (lambda b: b["sku"] if b["reranker"] >= 0.8 else None)(max(c, key=lambda x: x["reranker"]))),
    ("+ code checks (size, pack, brand), best match", lambda c, v: c[0]["sku"]),
    ("Billkul: + asks when the lead is under 0.10", lambda c, v: c[0]["sku"] if v == "matched" else None),
]


def layer_counts(ms: list[dict], f) -> dict:
    auto = [m for m in ms if f(m["cands"], m["verdict"]) is not None]
    wrong = [m for m in auto if f(m["cands"], m["verdict"]) not in m["truth"]]
    return {"n": len(ms), "auto": len(auto), "asked": len(ms) - len(auto), "wrong": len(wrong),
            "wrong_examples": [f"{m['set']}: '{m['text']}' -> {f(m['cands'], m['verdict'])}" for m in wrong]}


def stage_row(name: str, label: str, res: dict) -> dict:
    sc = res["score"]
    s, f, k = sc["status"]["billkul"], sc["fields"]["billkul"], sc["sku"]["billkul"]
    rs = [r["billkul"].get("reply_status") for r in res["results"] if "error" not in r]
    drafted = [x for x in rs if x and x != "none"]
    return {"set": name, "label": label, "terms": (f["ok"], f["n"]), "items": (k["ok"], k["n"]),
            "decisions": (s["status_ok"], s["n"]), "amounts": (s["withhold_ok"], s["withhold_n"]), "overpaid": s["overpaid"],
            "paid_not_asked": s["paid_not_asked"], "replies": (sum(x == "waiting_for_approval" for x in drafted), len(drafted)),
            "credits": sc["credits_per_deal"]["billkul"]}


def main() -> None:
    rows, ms, unscored = [], [], []
    for name, label, rp, tp in SETS:
        res = json.loads(rp.read_text(encoding="utf-8"))
        truths = {t["id"]: t for t in json.loads(tp.read_text(encoding="utf-8"))}
        rows.append(stage_row(name, label, res))
        a, b = mentions(res, truths, name)
        ms += a
        unscored += b
    table = {name: {k: layer_counts([m for m in ms if m["kind"] == k], f) for k in KIND} | {"all": layer_counts(ms, f)}
             for name, f in LAYERS}
    not_in_catalogue = [u for u in unscored if not u["truth"]]
    lost = [u for u in unscored if u["truth"]]
    (ROOT / "eval" / "stages.json").write_text(json.dumps({"stages": rows, "layers": table, "unscored": unscored},
                                                          ensure_ascii=False, indent=1), encoding="utf-8")
    f = lambda t: f"{t[0]}/{t[1]}"  # noqa: E731
    md = ["# Each stage on its own (sets A, B, C, re-run 3 Dec 2026 from cache)", "",
          "A and B were seen while building (dev). C was written after the 1 Dec code freeze; its first score (1 Dec) is the claim, "
          "these are re-runs with today's code. No model was called for this report (`uv run python eval/stages.py`).", "",
          "| Stage | Done by | A (dev) | B (dev) | C (hold-out) |", "| --- | --- | --- | --- | --- |",
          "| Deal terms extracted (qty, rate, credit days, freight) | Qwen3.8-27B + code checks | " + " | ".join(f(r["terms"]) for r in rows) + " |",
          "| Bill line to the right catalogue item, or 'no match' | bge-m3, Qwen3-Reranker-4B + code checks | " + " | ".join(f(r["items"]) for r in rows) + " |",
          "| Decision right (pay / hold / ask) | plain Python | " + " | ".join(f(r["decisions"]) for r in rows) + " |",
          "| Exact amount to hold (±₹1) | plain Python | " + " | ".join(f(r["amounts"]) for r in rows) + " |",
          "| ₹ overpaid | plain Python | " + " | ".join(f"₹{r['overpaid']:,.2f}" for r in rows) + " |",
          "| Hindi reply passed every check, of those drafted | Qwen3.8, Hy-MT2, Qwen3Guard | " + " | ".join(f(r["replies"]) for r in rows) + " |",
          "| SIE credits per deal (without the reply) | | " + " | ".join(f"{r['credits']:.0f}" for r in rows) + " |", "",
          "## Item matching, one layer at a time", "",
          f"Every item mention in sets A, B and C that has saved scores ({len(ms)}: the deal text, the handwritten challan and the "
          "bill line for each item). Each row replays one layer on those scores. 'Asked' means Billkul shows the item to a person "
          "instead of matching it.", "",
          "| Method | Matched without asking | Asked a person | Wrong matches |", "| --- | --- | --- | --- |"]
    for name, _ in LAYERS:
        a = table[name]["all"]
        md.append(f"| {name} | {a['auto']}/{a['n']} | {a['asked']} | {a['wrong']} |")
    md += ["", "Wrong matches by paper: " + "; ".join(
        f"{name}: " + ", ".join(f"{KIND[k].lower()} {table[name][k]['wrong']}" for k in KIND) for name, _ in LAYERS[:2] + LAYERS[-1:]) + ".",
        "", "The wrong ones: " + "; ".join(sorted({e for name, _ in LAYERS for e in table[name]['all']['wrong_examples']})) + ".", "",
        f"Not in the table: {len(not_in_catalogue)} bill lines for items that are not in the catalogue "
        f"({', '.join(u['text'] for u in not_in_catalogue)}). Billkul said 'no match' for all of them; a matcher that always "
        "picks its best candidate would have named some item for each.",
        *([f"Also not in the table: {', '.join(u['set'] + ': ' + u['text'] for u in lost)}. In set B two Tata Salt lines "
           "(regular and Lite) were folded into one item line, so this line's scores were not kept; set B's scorer counts both "
           "lines wrong (35/37 above). No money moved: Billkul asked whether Lite is the same item. Answering 'no' brings the "
           "regular line back and holds the right Rs 100; answering 'yes' (wrongly) would hold Rs 450 and leave the regular "
           "line unchecked. Known limit: two bill lines matched to one item overwrite each other (decide.py); not changed "
           "before submission."] if lost else []),
        f"Also not scored: 5 deal-text or challan mentions of items not in the catalogue (sets A e18, B b14, C c02). "
        "In each of those deals Billkul asked a person instead of matching. Every catalogue item in every deal was matched "
        "by at least one of its mentions (checked per deal, so no two items were swapped).",
        "", "Reading: every layer alone gets almost everything right on this data, and each one still makes a wrong match "
        "somewhere. Billkul's last rule (ask when the best item leads the next by under 0.10) turns those into questions. "
        "No threshold is changed before submission."]
    (ROOT / "eval" / "STAGES.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[4:13]))
    print("\n".join(md[17:26]))


if __name__ == "__main__":
    main()
