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
def _whisper(data: bytes, fmt: str, language: str) -> dict:
    opts = {"timestamp_granularities": ["segment"], "language": language}
    return sie.cached("asr", MODELS["asr"], {"audio": sie.digest(data), "opts": opts},
                      lambda: sie.client().extract(MODELS["asr"], Item(id="voice", audio={"data": data, "format": fmt}),
                                                   options=opts, provision_timeout_s=sie.WAIT_S))


def _segments(reply: dict) -> tuple[str, list[dict]]:
    d = reply.get("data") or {}
    segs = [{"start": round(s.get("start", 0), 1), "end": round(s.get("end", 0), 1), "text": str(s.get("text", "")).strip()}
            for s in (d.get("segments") or []) if isinstance(s, dict)]
    text = " ".join(s["text"] for s in segs) if segs else str(d.get("text", "")).strip()
    return text.strip(), segs


def read_voice(path: Path) -> dict:
    """Transcribe twice: Hindi hint (Devanagari, best for numbers/terms) and English hint (Roman Hinglish,
    best for brand names). Measured 30 Nov: hint 'hi' WER 15.7% vs 21.5% without a hint (FLEURS, 20 clips)."""
    data = path.read_bytes()
    fmt = AUDIO_FORMATS.get(path.suffix.lower(), "wav")
    hi_text, hi_segs = _segments(_whisper(data, fmt, "hi"))
    en_text, _ = _segments(_whisper(data, fmt, "en"))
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
