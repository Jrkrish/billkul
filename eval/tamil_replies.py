"""Tamil replies, measured: set C's decisions, sent to a Tamil-speaking supplier (language 'ta').

The decisions are the saved set C re-run (eval/setC/results_rerun_3dec.json); only the supplier's language and name
change, so every amount and question is the same as the Hindi run. Each message goes through the same checks as
Hindi: guard on the English draft and the Tamil text (Qwen3Guard-Gen-4B), every number kept, Tamil script only, and a
back-translation by the other model (Hy-MT2-1.8B) in which every (role, number) pair survives.
Writes eval/tamil/results.json and eval/tamil/REVIEW.md (a sheet for a fluent Tamil reader to mark each message).
Usage: uv run python eval/tamil_replies.py
"""
from __future__ import annotations

import copy
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.reply import build_reply  # noqa: E402

OUT = ROOT / "eval" / "tamil"


def one(r: dict) -> dict | None:
    d = copy.deepcopy(r["billkul"]["decision"])
    d["supplier"] = {**d["supplier"], "name": "Murugan Agencies", "language": "ta"}
    rep = build_reply(d)
    if rep is None:
        return None
    return {"deal": r["id"], "decision": d["status"], "status": rep["status"], "language": rep["language"],
            "guard_en": rep["guard_en"], "guard_ta": rep["guard_hi"], "numbers_ok": rep["numbers_ok"],
            "script_ok": rep["script_ok"], "meaning_ok": rep["meaning_ok"], "lost": rep["lost_number_roles"],
            "model": rep["translation_model"], "text_en": rep["text_en"], "text_ta": rep["text_hi"],
            "back": rep["back_translation"], "attempts": rep["translation_attempts"]}


def main() -> None:
    res = json.loads((ROOT / "eval" / "setC" / "results_rerun_3dec.json").read_text(encoding="utf-8"))
    rows = [r for r in res["results"] if "error" not in r]
    with ThreadPoolExecutor(max_workers=4) as pool:
        out = [x for x in pool.map(one, rows) if x]
    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    passed = [x for x in out if x["status"] == "waiting_for_approval"]
    md = ["# Tamil replies on set C (16 deals, decisions from the 3 Dec re-run)", "",
          f"**{len(passed)} of {len(out)} drafted messages passed every automatic check** (guard on English and Tamil, every "
          "number kept, Tamil script only, back-translation by the other model keeps every amount's role).", "",
          "A fluent Tamil reader marks each message below: OK, or not OK with what is wrong. The automatic checks look at "
          "numbers and safety; only a person can say whether the Tamil reads naturally.", ""]
    for x in out:
        flags = "passed every check" if x["status"] == "waiting_for_approval" else (
            f"held back: guard {x['guard_en']}/{x['guard_ta']}, numbers {x['numbers_ok']}, script {x['script_ok']}, "
            f"meaning {x['meaning_ok']} {x['lost'] or ''}")
        md += [f"## {x['deal']} ({x['decision']}): {flags}", "", f"English: {x['text_en']}", "",
               f"Tamil: {x['text_ta'] or '(not shown: a check failed before the back-translation)'}", "",
               f"Back to English (Hy-MT2): {x['back'] or '-'}", "", "Reviewer: [ ] OK  [ ] not OK, because: ", ""]
    (OUT / "REVIEW.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(md[2])
    for x in out:
        print(x["deal"], x["status"], x["guard_en"], x["guard_ta"], x["numbers_ok"], x["script_ok"], x["meaning_ok"], x["lost"])


if __name__ == "__main__":
    main()
