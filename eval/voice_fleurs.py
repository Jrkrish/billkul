"""Native Hindi speakers saying "X sau Y" numbers, through Billkul's speech-to-text, against the developer's own notes.

Audio: Google FLEURS, hi_in test split (Conneau et al. 2022, CC BY 4.0), 24 clips of read Wikipedia sentences whose
reference holds a number spoken as "X sau Y" (200-999, or a year 1100-1999). The clips stay out of git
(eval/voice_fleurs/audio/); clips.json lists them. Each clip is read twice with the shipped Hindi speech-to-text request (read_voice's Hindi pass, no prompt):
as published (clean microphone) and squeezed to about WhatsApp quality (Opus 16 kbps, mono, 16 kHz).
The developer's side reuses the cached transcripts of voice sets D, E and F (eval/all_sets/*.json): no model calls.

Speech-to-text and number reading only: these are not deals, so nothing goes through extract or decide.
Usage: uv run python -I eval/voice_fleurs.py     (needs FFMPEG for the Opus copies)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.stdout.reconfigure(encoding="utf-8")  # -I ignores PYTHONIOENCODING
sys.path.insert(0, str(ROOT))
from billkul.numbers import read_numbers, sound_phrases  # noqa: E402
from billkul import readers  # noqa: E402


def hindi_text(path: Path) -> str:
    """read_voice's Hindi pass, exactly (same request, same cache key). Not read_voice itself: on these clips the
    English pass returns a segment with no end time and read_voice crashes on it (found 4 Dec, noted in RESULTS.md)."""
    data = path.read_bytes()
    fmt = readers.sniff_audio(data) or "wav"
    if fmt == "ogg":
        data = readers.ogg_mark_end(data)
    d = readers._whisper(data, fmt, "hi", None).get("data") or {}
    segs = [str(x.get("text", "")).strip() for x in (d.get("segments") or []) if isinstance(x, dict)]
    return (" ".join(segs) if segs else str(d.get("text", ""))).strip()

D = ROOT / "eval" / "voice_fleurs"
SAU_ODD = re.compile(r"(?:^|[\s,।])(?:सा|साव|सव|सो|सों|साथ|साहसी)(?=[\s,।]|$)")
# glued or other spellings seen in the native clips: नौसो (nau sau), आट्चो / आच्चो (aath sau), अट्रा सोग (atthara sau)
SAU_GLUED = re.compile(r"(?:सो|चो|सोग)(?=[\s,।]|$)")
KINDS = ("right digits", "words with सौ, true value among the reader's candidates", "words with सौ, true value not among them", "words, 'sau' misspelled (सा, साव, सो, साथ, नौसो, आट्चो...)", "wrong digits or missing")


def recoverable(n: int, text: str) -> bool:
    try:
        if n in {int(v) for v in read_numbers(text) if float(v).is_integer()}:
            return True
    except Exception:  # noqa: BLE001
        pass
    return any(float(n) in v for _, _, v in sound_phrases(text)[1])


def classify(n: int, text: str) -> str:
    digits = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text or "") if x.replace(",", "").isdigit()}
    if n in digits:
        return KINDS[0]
    if "सौ" in (text or ""):
        return KINDS[1] if recoverable(n, text) else KINDS[2]
    if SAU_ODD.search(text or "") or SAU_GLUED.search(text or ""):
        return KINDS[3]
    return KINDS[4]


def opus_copy(wav: Path) -> Path:
    out = wav.parent / "opus16k" / (wav.stem + ".ogg")
    if not out.exists():
        out.parent.mkdir(exist_ok=True)
        subprocess.run([os.environ["FFMPEG"], "-loglevel", "error", "-y", "-i", str(wav), "-ac", "1", "-ar", "16000",
                        "-c:a", "libopus", "-b:a", "16k", str(out)], check=True)
    return out


def main() -> None:
    clips = json.loads((D / "clips.json").read_text(encoding="utf-8"))
    rows = []
    for c in clips:
        wav = D / "audio" / c["file"]
        clean = hindi_text(wav)
        squeezed = hindi_text(opus_copy(wav))
        for n in c["numbers"]:
            rows.append({"who": "native (FLEURS)", "clip": c["file"], "gender": c["gender"], "number": n, "reference": c["raw"],
                         "clean": {"heard": clean, "kind": classify(n, clean), "value_recoverable": recoverable(n, clean)},
                         "whatsapp_quality": {"heard": squeezed, "kind": classify(n, squeezed), "value_recoverable": recoverable(n, squeezed)}})
        print(c["file"], c["numbers"], "|", rows[-1]["clean"]["kind"], "|", rows[-1]["whatsapp_quality"]["kind"], flush=True)
    mine = []
    for s in "DEF":
        for r in json.loads((ROOT / "eval" / "all_sets" / f"{s}.json").read_text(encoding="utf-8"))["rows"]:
            if " sau " in f" {r['said'].lower()} ".replace(",", " "):
                n = int(r["expected"]["rate"])
                mine.append({"who": f"developer, set {s}", "id": r["id"], "number": n, "said": r["said"], "heard": r["heard"],
                             "kind": classify(n, r["heard"]), "value_recoverable": recoverable(n, r["heard"])})
    (D / "results.json").write_text(json.dumps({"native": rows, "developer": mine}, ensure_ascii=False, indent=1), encoding="utf-8")

    def col(items, key=None):
        get = (lambda x: x[key]) if key else (lambda x: x)
        n = len(items)
        return [f"{sum(get(x)['kind'] == k for x in items)}/{n}" for k in KINDS] + [f"**{sum(get(x)['value_recoverable'] for x in items)}/{n}**"]
    sets = {s: [m for m in mine if m["who"].endswith(s)] for s in "DEF"}
    md = ["# Native Hindi speakers against the developer: how Whisper writes \"X sau Y\" numbers", "",
          "**Error analysis, not a test.** Audio: Google FLEURS, Hindi test split (CC BY 4.0): "
          f"{len(clips)} clips, {len(rows)} numbers, {len({c['fleurs_id'] for c in clips})} sentences, each read by 2 to 3 native speakers "
          "(no speaker ids), read Wikipedia text on a clean microphone. The developer's side: every rate in voice sets D, E and F "
          "that was spoken with \"sau\" (WhatsApp voice notes, not a fluent Hindi speaker), from the transcripts already cached. "
          "Same speech-to-text path as Billkul uses (whisper-large-v3-turbo on SIE, no prompt). Small samples: read the counts, not the percentages.", "",
          "| How Whisper wrote the number | Native, clean mic | Native, squeezed to WhatsApp quality | Developer, set D | Developer, set E | Developer, set F |",
          "| --- | --- | --- | --- | --- | --- |"]
    cols = [col(rows, "clean"), col(rows, "whatsapp_quality"), col(sets["D"]), col(sets["E"]), col(sets["F"])]
    for i, k in enumerate(list(KINDS) + ["**Value readable by Billkul's number reader**"]):
        md.append(f"| {k} | " + " | ".join(c[i] for c in cols) + " |")
    small = [r for r in rows if r["number"] < 1000]
    words = [r for r in rows if r["clean"]["kind"] not in (KINDS[0], KINDS[4])]
    md += ["", f"**Numbers that are not years** (closest to prices; {len(small)} numbers, {len({r['reference'] for r in small})} sentences, very small): "
           f"right digits {sum(r['clean']['kind'] == KINDS[0] for r in small)}/{len(small)} clean, "
           f"{sum(r['whatsapp_quality']['kind'] == KINDS[0] for r in small)}/{len(small)} at WhatsApp quality; the misses are "
           + ", ".join(f"{r['number']} heard as \"{next((w for w in r['clean']['heard'].split() if SAU_GLUED.search(w) or SAU_ODD.search(' ' + w + ' ')), '?')}\"" for r in small if r['clean']['kind'] != KINDS[0]) + ".",
           "", f"**Billkul's number reader recovered {sum(r['clean']['value_recoverable'] for r in words)} of the {len(words)} native numbers written in words** "
           "(its sound rules were built on the developer's spellings, सा and साव, not on glued forms like नौसो or आट्चो)."]
    md += ["", "Years in the native clips may be written as digits more readily than prices, because Whisper has seen years as digits "
           "far more often; that is why the table splits how each number was written, not just right or wrong. "
           "One native miss is not a hearing error: clip 1732_1's speaker skipped the bracket \"(AD 1000-1300)\" that holds the number.", "",
           "**What it shows (4 Dec 2026):** for native speakers Whisper wrote the number as digits in most clips; for the developer it almost "
           "always wrote words. When it wrote a native speaker's number in words, \"sau\" came out garbled too (नौसो, आट्चो, अट्रा सोग, घाट सो), "
           "so the misspelling is Whisper's, not only the accent. Compressing the native clips to WhatsApp's bitrate changed nothing; "
           "the phone microphone and room were not tested. What these clips cannot separate: accent against reading style (read Wikipedia sentences, familiar years) "
           "against spoken price notes.", "",
           "## Every native clip", "", "| clip | number | reference | heard (clean) | kind | heard (WhatsApp quality) | kind |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        md.append(f"| {r['clip']} | {r['number']} | {r['reference']} | {r['clean']['heard']} | {r['clean']['kind']} | "
                  f"{r['whatsapp_quality']['heard']} | {r['whatsapp_quality']['kind']} |")
    md += ["", "Attribution: FLEURS (Conneau et al., 2022, \"FLEURS: Few-shot Learning Evaluation of Universal Representations of Speech\"), "
           "Google, CC BY 4.0, via huggingface.co/datasets/google/fleurs. Only clip ids, reference text and transcripts are kept here; the audio is not redistributed."]
    (D / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[4:12]))


if __name__ == "__main__":
    main()
