"""Readers: turn what people actually send (voice note, chat text, photo, PDF) into text with provenance.

Each reader returns a dict: {"kind", "source", "text", ...extra}. No interpretation happens here.
"""
from __future__ import annotations

import html
import io
import re
from pathlib import Path

from PIL import Image, ImageOps
from sie_sdk.types import Item

from . import sie

MODELS = {
    "asr": "openai/whisper-large-v3-turbo",
    "ocr": "lightonai/LightOnOCR-3-4B",
    "pdf": "docling",
}
AUDIO_FORMATS = {".wav": "wav", ".ogg": "ogg", ".opus": "ogg", ".mp3": "mp3", ".m4a": "m4a"}
WA_LINE = re.compile(r"^\[?(\d{1,2}/\d{1,2}/\d{2,4}),? (\d{1,2}:\d{2}(?::\d{2})?\s?(?:[ap]\.?m\.?)?)\]?\s?-?\s?([^:]+):\s(.*)$", re.I)


# ---------------------------------------------------------------- voice
def _ogg_crc(page: bytes) -> int:
    """Ogg page CRC-32 (polynomial 0x04C11DB7, no reflection, initial 0), over the page with its CRC field zeroed."""
    crc = 0
    for byte in page:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
    return crc


def ogg_mark_end(data: bytes) -> bytes:
    """WhatsApp voice notes leave the 'end of stream' flag off the last Ogg page; SIE's decoder then reports
    'unexpected end of file' (found 1 Dec on a real voice note). Set the flag and fix that page's CRC.
    Audio bytes are untouched; files that already end properly are returned as they are."""
    i = data.rfind(b"OggS")
    if i < 0 or len(data) < i + 27 or data[i + 5] & 0x04:
        return data
    nseg = data[i + 26]
    seg_table = data[i + 27:i + 27 + nseg]
    end = i + 27 + nseg + sum(seg_table)
    if end != len(data):
        return data  # not a clean last page; leave it alone
    page = bytearray(data[i:end])
    page[5] |= 0x04
    page[22:26] = b"\x00\x00\x00\x00"
    page[22:26] = _ogg_crc(bytes(page)).to_bytes(4, "little")
    return data[:i] + bytes(page)


# Whisper prompt (SIE `instruction`): shop words only, never a deal's numbers. Probe on the 4 live clips, 2 Dec 2026:
# it fixed every misheard product name and kept the clean note clean, but fixed 0 of 3 wrong numbers. Fixed here
# before voice set D was scored; whether Billkul uses it is decided by that measurement.
ASR_PROMPT = "किराना ऑर्डर: टाटा नमक, मैगी, पारले जी, सर्फ। दस बैग, बीस पेटी, पचास कार्टन। वाला रेट, पिछली बार वाला रेट।"


def _whisper(data: bytes, fmt: str, language: str, prompt: str | None = None) -> dict:
    opts = {"timestamp_granularities": ["segment"], "language": language}
    key = {"audio": sie.digest(data), "opts": opts, **({"prompt": prompt} if prompt else {})}
    kw = {"instruction": prompt} if prompt else {}
    return sie.cached("asr", MODELS["asr"], key,
                      lambda: sie.client().extract(MODELS["asr"], Item(id="voice", audio={"data": data, "format": fmt}),
                                                   options=opts, provision_timeout_s=sie.WAIT_S, **kw))


def _segments(reply: dict) -> tuple[str, list[dict]]:
    d = reply.get("data") or {}
    # fix (4 Dec 2026): Whisper can return a segment with "end": None (9 of 24 native-speaker test clips, English pass);
    # round(None) crashed the whole voice read, so the bill could not be checked at all
    segs = [{"start": round(s.get("start") or 0, 1), "end": round(s.get("end") or 0, 1), "text": str(s.get("text", "")).strip()}
            for s in (d.get("segments") or []) if isinstance(s, dict)]
    text = " ".join(s["text"] for s in segs) if segs else str(d.get("text", "")).strip()
    return text.strip(), segs


def sniff_audio(data: bytes) -> str | None:
    """The container from the file's own first bytes (a WhatsApp file's name or MIME type can be wrong)."""
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[4:8] == b"ftyp":
        return "m4a"
    if data[:3] == b"ID3" or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2):
        return "mp3"
    if len(data) > 1 and data[0] == 0xFF and data[1] & 0xF6 == 0xF0:
        return "aac"  # raw AAC (ADTS), e.g. a phone that sends voice as audio/aac
    return None


def aac_to_m4a(data: bytes) -> bytes:
    """Raw AAC (ADTS) into an m4a container, audio not re-encoded. Found 3 Dec: voice notes from one phone arrived as
    audio/aac, which SIE's Whisper rejects ('declared audio format does not match probed container'). Needs ffmpeg
    (on PATH, or its path in FFMPEG); without it the error says what to do instead."""
    import os
    import shutil
    import subprocess
    import tempfile
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("voice note is raw AAC audio; install ffmpeg (or set FFMPEG) to read it, or send it as a WhatsApp voice note")
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "in.aac", Path(d) / "out.m4a"
        src.write_bytes(data)
        subprocess.run([exe, "-v", "error", "-y", "-f", "aac", "-i", str(src), "-c:a", "copy", str(dst)], check=True, timeout=60)
        return dst.read_bytes()


def voice_bytes(path: Path) -> tuple[bytes, str]:
    """The note as SIE's Whisper accepts it, and its format."""
    data = path.read_bytes()
    fmt = sniff_audio(data) or AUDIO_FORMATS.get(path.suffix.lower(), "wav")  # the bytes win over the file name
    if fmt == "aac":
        data, fmt = aac_to_m4a(data), "m4a"
    if fmt == "ogg":
        data = ogg_mark_end(data)
    return data, fmt


def read_voice(path: Path, prompt: str | None = None) -> dict:
    """Transcribe twice: Hindi hint (Devanagari, best for numbers/terms) and English hint (Roman Hinglish,
    best for brand names). Measured 30 Nov: hint 'hi' WER 15.7% vs 21.5% without a hint (FLEURS, 20 clips)."""
    data, fmt = voice_bytes(path)
    hi_text, hi_segs = _segments(_whisper(data, fmt, "hi", prompt))
    en_text, _ = _segments(_whisper(data, fmt, "en", prompt))
    return {"kind": "voice", "source": path.name, "text": hi_text, "text_roman": en_text, "segments": hi_segs}


# ---------------------------------------------------------------- chat text
def read_chat(path: Path) -> dict:
    """WhatsApp export lines -> messages. Lines that don't start a message are appended to the previous one."""
    msgs: list[dict] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        m = WA_LINE.match(raw.strip())
        if m:
            msgs.append({"date": m.group(1), "time": m.group(2).strip(), "sender": m.group(3).strip(), "text": m.group(4).strip()})
        elif msgs and raw.strip():
            msgs[-1]["text"] += " " + raw.strip()
    text = "\n".join(f"{m['sender']}: {m['text']}" for m in msgs)
    return {"kind": "chat", "source": path.name, "text": text, "messages": msgs}


# ---------------------------------------------------------------- photo
def _png(path: Path, max_edge: int = 2048) -> bytes:
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    img.thumbnail((max_edge, max_edge))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def plain(markdown: str) -> str:
    t = re.sub(r"</t[dh]>", " | ", markdown, flags=re.I)
    t = re.sub(r"</tr>|<br\s*/?>", "\n", t, flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", t)).replace("**", "")
    lines = (re.sub(r"[ \t]+", " ", ln).strip(" |") for ln in t.splitlines())
    return "\n".join(ln for ln in lines if ln)


def read_photo(path: Path) -> dict:
    png = _png(path)
    reply = sie.cached("ocr", MODELS["ocr"], {"image": sie.digest(png)},
                       lambda: sie.client().extract(MODELS["ocr"], Item(id=path.name, images=[png]), provision_timeout_s=sie.WAIT_S))
    md = next((str(e.get("text", "")) for e in (reply.get("entities") or []) if isinstance(e, dict) and e.get("label") == "markdown"), "")
    return {"kind": "photo", "source": path.name, "text": plain(md), "markdown": md}


# ---------------------------------------------------------------- PDF
def read_pdf(path: Path) -> dict:
    data = path.read_bytes()
    reply = sie.cached("pdf", MODELS["pdf"], {"pdf": sie.digest(data)},
                       lambda: sie.client().extract(MODELS["pdf"], Item(id=path.name, document={"data": data, "format": "pdf"}),
                                                    provision_timeout_s=sie.WAIT_S))
    d = reply.get("data") or {}
    md = str(d.get("markdown") or d.get("text") or "")
    return {"kind": "pdf", "source": path.name, "text": plain(md), "markdown": md}


def read_any(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext in AUDIO_FORMATS:
        return read_voice(path)
    if ext in (".txt",):
        return read_chat(path)
    if ext in (".jpg", ".jpeg", ".png", ".webp"):
        return read_photo(path)
    if ext == ".pdf":
        return read_pdf(path)
    raise ValueError(f"Unsupported input: {path.name}")
