"""Score the price heard in real voice notes against eval/SPOKEN_PRICE_RULE.md.

Run: uv run python eval/spoken_price_eval.py [D E F ...]

Two versions over the same notes, each followed by a bill built from the note's label (eval/voice_eval.py):
  today = the submitted version: the rate it read, then other values that rate may be by sound
  new   = today + billkul/spoken_price.py, through the app's own listen_again
For each: first price offered right, right price within three, first price wrong, nothing offered. Then the bill:
  right / asked / decided wrong without asking (pass criterion 3 is the last one), and
  wrong if tapped blind = what would go wrong if the owner tapped the first price without playing the note.
The listener gets the recording only; the bill's rate is never passed to it."""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]
sys.stdout.reconfigure(encoding="utf-8")
from billkul import memory  # noqa: E402

memory.use_seed_only()
from billkul.decide import decide  # noqa: E402
from billkul.extract import extract_agreement  # noqa: E402
from billkul.pipeline import listen_again  # noqa: E402
from billkul.readers import read_voice  # noqa: E402
from billkul.spoken_price import hear_price  # noqa: E402
from voice_eval import SUP, outcome, papers, truth_agreement  # noqa: E402

PRICE_Q = ("voice_rate:", "deal_rate:")


def notes(s: str) -> list[tuple[Path, dict]]:
    """(recording, label) pairs, paired exactly as eval/voice_eval.py pairs them."""
    d = ROOT / "eval" / f"voice{s}"
    labels = json.loads((d / "lines.json").read_text(encoding="utf-8"))["lines"]
    order = json.loads((d / "order.json").read_text(encoding="utf-8"))["by_recording"] if (d / "order.json").exists() else None
    m4a = d / "audio" / "m4a"
    files = sorted(m4a.glob("*.m4a")) if m4a.exists() else sorted((d / "audio").glob("*.ogg"))
    out = []
    for p in files:
        n = int(p.stem)
        if n <= len(labels):
            out.append((p, next(x for x in labels if x["id"] == order[str(n)]) if order else labels[n - 1]))
    return out


def expected(lab: dict, name: str) -> dict:
    """The decision when every word is heard right (the owner confirms the true rate if Billkul would still ask)."""
    ex = papers(lab, truth_agreement(lab, name))
    d = decide(ex, lab["supplier"], {})
    return decide(ex, lab["supplier"], {q["id"]: str(lab["rate"]) for q in d["questions"] if q["id"].startswith(PRICE_Q)}) if d["questions"] else d


def tapped(ex: dict, lab: dict, d: dict, offered: list[float]) -> dict:
    ids = [q["id"] for q in d["questions"] if q["id"].startswith(PRICE_Q)]
    return decide(ex, lab["supplier"], {i: f"{offered[0]:g}" for i in ids}) if ids and offered else d


def score(path: Path, lab: dict) -> dict:
    agr = extract_agreement(read_voice(path), SUP[lab["supplier"]]["name"])
    ln = (agr["lines"] or [{}])[0]
    exp, row = expected(lab, path.name), {"id": lab["id"], "true": lab["rate"], "billed": lab["bill_rate"]}
    for v in ("today", "new"):
        ex = papers(lab, copy.deepcopy(agr))
        d = decide(ex, lab["supplier"], {})
        if v == "today":
            off = [float(x) for x in dict.fromkeys([ln.get("rate"), *(ln.get("rate_sound_options") or [])]) if x not in (None, "")][:3]
        else:
            before = d
            d, _ = listen_again(path, ex, d, lambda e: decide(e, lab["supplier"], {}))
            row["listening_changed_the_decision"] = any(before.get(k) != d.get(k) for k in ("status", "payment_voucher", "debit_note")) or \
                [q["id"] for q in before["questions"]] != [q["id"] for q in d["questions"]]
            off = hear_price(path)["prices"][:3]
        hit = [abs(x - lab["rate"]) < 0.01 for x in off]
        row[v] = {"offered": off, "first": bool(hit and hit[0]), "one_tap": any(hit), "wrong_first": bool(off and not hit[0]), "none": not off,
                  "bill": outcome(d, exp), "wrong_if_tapped_blind": outcome(tapped(ex, lab, d, off), exp) == "silent_wrong"}
    return row


def main() -> None:
    sets, rows = sys.argv[1:] or ["D", "E", "F"], []
    for s in sets:
        for path, lab in notes(s):
            r = {"set": s, **score(path, lab)}
            rows.append(r)
            f = lambda v: f"{'1st' if r[v]['first'] else 'tap' if r[v]['one_tap'] else ' - '} {[int(x) if x == int(x) else x for x in r[v]['offered']]!s:20s} {r[v]['bill']:12s}"  # noqa: E731
            print(f"{r['id']} true {r['true']:>5} billed {r['billed']:>5} | today {f('today')} | new {f('new')}", flush=True)
    print(f"\n{'':14s}first  one tap  wrong first  none | bill: right asked WRONG | wrong if tapped blind")
    tot = {}
    for s in [*sets, "all"]:
        rs = [r for r in rows if s in (r["set"], "all")]
        for v in ("today", "new"):
            c = Counter(k for r in rs for k in ("first", "one_tap", "wrong_first", "none", "wrong_if_tapped_blind") if r[v][k])
            b = Counter(r[v]["bill"] for r in rs)
            tot[f"{s} {v}"] = {"n": len(rs), **c, **{f"bill_{k}": n for k, n in b.items()}}
            print(f"{s:4s}{v:6s}{len(rs):3d} {c['first']:5d} {c['one_tap']:8d} {c['wrong_first']:12d} {c['none']:5d} | {b['right']:11d} {b['asked']:5d} {b['silent_wrong']:5d} | {c['wrong_if_tapped_blind']}")
    print("listening again changed a decision on", sum(r["listening_changed_the_decision"] for r in rows), "of", len(rows), "bills")
    (ROOT / "eval" / f"spoken_price_{''.join(sets)}.json").write_text(json.dumps({"totals": tot, "rows": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
