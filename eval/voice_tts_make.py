"""Make set F's 12 lines with 4 synthetic Hindi voices (Kokoro v1.0, open model, runs locally), clean and squeezed to
about WhatsApp quality (Opus 16 kbps, mono, 16 kHz). Synthetic voices, not people: never use these as a supplier's note.

Run with the Kokoro environment (not Billkul's):  ..\\tools\\tts\\.venv\\Scripts\\python.exe eval/voice_tts_make.py
Needs FFMPEG for the Opus copies. Audio goes to eval/voice_tts/audio/ (gitignored).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

ROOT = Path(__file__).resolve().parents[1]
TTS = ROOT.parent / "tools" / "tts"
OUT = ROOT / "eval" / "voice_tts" / "audio"
VOICES = ("hf_alpha", "hf_beta", "hm_omega", "hm_psi")

k = Kokoro(str(TTS / "kokoro-v1.0.onnx"), str(TTS / "voices-v1.0.bin"))
lines = json.loads((ROOT / "eval" / "voice_tts" / "lines_devanagari.json").read_text(encoding="utf-8"))["lines"]
for v in VOICES:
    for sub in ("clean", "opus16k"):
        (OUT / v / sub).mkdir(parents=True, exist_ok=True)
    for lid, text in lines.items():
        wav = OUT / v / "clean" / f"{lid}.wav"
        if not wav.exists():
            samples, sr = k.create(text, voice=v, speed=1.0, lang="hi")
            sf.write(str(wav), samples, sr)
        ogg = OUT / v / "opus16k" / f"{lid}.ogg"
        if not ogg.exists():
            subprocess.run([os.environ["FFMPEG"], "-loglevel", "error", "-y", "-i", str(wav), "-ac", "1", "-ar", "16000",
                            "-c:a", "libopus", "-b:a", "16k", str(ogg)], check=True)
    print(v, "done", flush=True)
sys.exit(0)
