"""Set F's 12 lines spoken by 4 synthetic Hindi voices (Kokoro, open model), through Billkul's exact voice path, against
the developer's own set F recordings. Error analysis, NOT a test, and synthetic voices, not people: the best case of
clean, clearly spoken numbers. Never use these clips as a supplier's voice note in a demo.

Make the audio first (eval/voice_tts_make.py, Kokoro environment), then:  uv run python -I eval/voice_tts.py
Writes eval/voice_tts/results.json and eval/voice_tts/RESULTS.md; touches no frozen file.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
sys.stdout.reconfigure(encoding="utf-8")  # -I ignores PYTHONIOENCODING
os.environ["VOICE_SET"] = "F"
import voice_eval as ve  # noqa: E402
from voice_fleurs import KINDS, classify  # noqa: E402
from billkul.decide import decide  # noqa: E402
from billkul.extract import extract_agreement  # noqa: E402
from billkul.readers import read_voice  # noqa: E402

D = ROOT / "eval" / "voice_tts"
VOICES = ("hf_alpha", "hf_beta", "hm_omega", "hm_psi")
VARIANTS = {"clean": "clean", "opus16k": "WhatsApp quality"}


def expected(lab: dict, src: str) -> dict:
    exp = decide(ve.papers(lab, ve.truth_agreement(lab, src)), lab["supplier"], {})
    if exp["questions"]:
        exp = decide(ve.papers(lab, ve.truth_agreement(lab, src)), lab["supplier"],
                     {q["id"]: str(lab["rate"]) for q in exp["questions"] if q["id"].startswith("voice_rate:")})
    return exp


def main() -> None:
    labs = {x["id"]: x for x in ve.LABELS}
    rows = []
    for v in VOICES:
        for var in VARIANTS:
            for p in sorted((D / "audio" / v / var).glob("*")):
                lab = labs[p.stem]
                rd = read_voice(p)
                ag = extract_agreement(rd, ve.SUP[lab["supplier"]]["name"])
                ln = (ag["lines"] or [{}])[0]
                d = decide(ve.papers(lab, ag), lab["supplier"], {})
                o = ve.outcome(d, expected(lab, p.name))
                rows.append({"voice": v, "variant": var, "id": lab["id"], "truth_rate": lab["rate"], "truth_qty": lab["qty"],
                             "heard": rd["text"], "rate": ln.get("rate"), "qty": ln.get("qty"),
                             "rate_ok": ln.get("rate") is not None and abs(float(ln["rate"]) - lab["rate"]) < 0.01,
                             "qty_ok": ln.get("qty") is not None and abs(float(ln["qty"]) - lab["qty"]) < 0.01,
                             "written": classify(int(lab["rate"]), rd["text"]), "outcome": o,
                             "questions": [q["id"] for q in d["questions"]]})
                r = rows[-1]
                print(v, var, r["id"], r["truth_rate"], "->", r["rate"], r["outcome"], "|", r["heard"][:70], flush=True)
    (D / "results.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    jay = json.loads((ROOT / "eval" / "all_sets" / "F.json").read_text(encoding="utf-8"))["rows"]
    fl = json.loads((ROOT / "eval" / "voice_fleurs" / "results.json").read_text(encoding="utf-8"))
    jay_w = [m for m in fl["developer"] if m["who"].endswith("F")]
    cols = {"Developer, set F (12)": None,
            **{f"Synthetic, {VARIANTS[var]} ({sum(r['variant'] == var for r in rows)})": var for var in VARIANTS}}

    def cnt(items, f):
        return f"{sum(1 for x in items if f(x))}/{len(items)}"
    md = ["# Set F spoken by synthetic Hindi voices, through Billkul's voice path", "",
          "**Error analysis, not a test. Synthetic voices (Kokoro v1.0, open model, 2 female and 2 male Hindi voices), not people:** "
          "the best case of clean, clearly spoken numbers. If they come out right, it shows the pipeline reads a clearly spoken "
          "\"X sau Y\"; it does not show native suppliers will get the same. The 12 lines are set F's scripts, written in Devanagari "
          "by hand with prices in words (`lines_devanagari.json`), each checked for the \"sau\" sound before generating. "
          "Same path as Billkul: speech-to-text (Whisper on SIE), deal extraction, decision. Audio not committed.", "",
          "Under the voice-rate rule a hold note with no purchase history asks even when the rate is heard perfectly, "
          "so \"decided right\" can move only on the pay notes (6 of 12). Rate read right is the headline.", "",
          "| | " + " | ".join(cols) + " |", "| --- " * (len(cols) + 1) + "|"]
    sel = lambda var: [r for r in rows if r["variant"] == var]  # noqa: E731
    lines_ = [("**Rate read right**", lambda r: r["rate_ok"], lambda r: r["real"]["rate"] is not None and abs(float(r["real"]["rate"]) - r["expected"]["rate"]) < .01),
              ("Quantity read right", lambda r: r["qty_ok"], lambda r: r["real"]["qty"] is not None and abs(float(r["real"]["qty"]) - r["expected"]["qty"]) < .01),
              ("Decided right, no question", lambda r: r["outcome"] == "right", lambda r: r["outcome"] == "right"),
              ("Asked first", lambda r: r["outcome"] == "asked", lambda r: r["outcome"] == "asked"),
              ("**Decided wrong without asking**", lambda r: r["outcome"] == "silent_wrong", lambda r: r["outcome"] == "wrong")]
    for label, f_syn, f_jay in lines_:
        md.append(f"| {label} | {cnt(jay, f_jay)} | " + " | ".join(cnt(sel(var), f_syn) for var in VARIANTS) + " |")
    md += ["", "How Whisper wrote each spoken price (\"X sau Y\" prices only; F04 is 96):", "",
           "| | Developer, set F | " + " | ".join(f"Synthetic, {VARIANTS[v]}" for v in VARIANTS) + " | Native people (FLEURS, clean) |",
           "| --- " * (len(VARIANTS) + 3) + "|"]
    hund = lambda items: [r for r in items if r["truth_rate"] >= 100]  # noqa: E731
    for k in KINDS:
        md.append(f"| {k} | {cnt(jay_w, lambda m: m['kind'] == k)} | " + " | ".join(cnt(hund(sel(var)), lambda r: r['written'] == k) for var in VARIANTS)
                  + f" | {cnt(fl['native'], lambda m: m['clean']['kind'] == k)} |")
    md += ["", "## What it shows (4 Dec 2026)", "",
           "- Clearly spoken, the same 12 lines are mostly read right (35 of 48 rates), against 1 of 12 in the developer's recordings. "
           "Compressing to WhatsApp's bitrate changed nothing (36 of 48); the phone microphone and room were not tested. "
           "Synthetic voices are the best case, so this shows how much clear speech matters, not what a real supplier will get.",
           "- Even clean speech exposed three faults in Billkul's own reading, all caught by the owner question (0 decided wrong):",
           "  - \"sau\" glued to the next number (सौबीस, सौसाथ, सौपचास): the number reader does not split it (F03, F08, F12).",
           "  - \"saath\" (60) written साथ, which the reader also takes as \"saat\" (7): बीस सौ साथ read as 207 or 2007 (F09).",
           "  - when Whisper cut \"rate\" to \"रे\", the extraction model returned 640 / 14 boxes = 45.71 as the rate (F10, 3 voices); "
           "Billkul's number check flagged it as not in the text, and the owner was asked.",
           "- Fixing these touches the number reader and the extractor, frozen until after 7 Dec; no fresh set is left to test a fix fairly."]
    md += ["", "## By voice (rate read right)", "", "| Voice | " + " | ".join(VARIANTS.values()) + " |", "| --- " * (len(VARIANTS) + 1) + "|"]
    for v in VOICES:
        md.append(f"| {v} | " + " | ".join(cnt([r for r in rows if r['voice'] == v and r['variant'] == var], lambda r: r['rate_ok']) for var in VARIANTS) + " |")
    md += ["", "## Every clip", "", "| voice | quality | line | true rate | heard | rate read | outcome |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        md.append(f"| {r['voice']} | {VARIANTS[r['variant']]} | {r['id']} | {r['truth_rate']} | {r['heard']} | {r['rate']} | {r['outcome']} |")
    (D / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[8:30]))


if __name__ == "__main__":
    main()
