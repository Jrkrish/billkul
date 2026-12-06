"""Wake the slow SIE models before a bill needs them.

A cold model can take minutes to start (the handwriting OCR and the back-translation model did, on the live runs).
warm() queues model ids on one background worker that sends one tiny call to each, one model at a time, so
pre-warming never adds more than one SIE call at once. It never raises, skips a model warmed or queued within
BILLKUL_WARM_EVERY seconds (default 120). It is off at import and only the approval server switches it on
(enable(), like memory.use_live). It stays off when BILLKUL_PREWARM=0 or when no SIE key or base URL is set.

The tiny calls live here (scripts/warmup.py uses the same table to wake everything at once before a demo).
"""
from __future__ import annotations

import io
import os
import queue
import threading
import time
import wave
from pathlib import Path

from PIL import Image, ImageDraw
from sie_sdk.types import Item

from . import sie
from .extract import LLM
from .match import EMBED, INSTRUCTION, RERANK
from .readers import MODELS
from .reply import GUARD, MT_FALLBACK

ROOT = Path(__file__).resolve().parents[1]

# the models a paper (voice note, challan photo, bill PDF) needs to be read
PAPER_MODELS = [MODELS["asr"], MODELS["ocr"], MODELS["pdf"]]
# the models that write and check the message to the supplier
REPLY_MODELS = [MT_FALLBACK, GUARD, LLM]

_clock = time.time  # tests replace this with a fake clock
_lock = threading.Lock()
_queue: "queue.Queue[tuple[str, str]]" = queue.Queue()
_worker: threading.Thread | None = None
_last: dict[str, float] = {}  # model -> when it was last queued
_status: dict[str, dict] = {}  # model -> outcome of the last warm-up


def _wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000)
    return buf.getvalue()


def _png() -> bytes:
    im = Image.new("RGB", (320, 80), "white")
    ImageDraw.Draw(im).text((10, 30), "Tata Salt 1kg  x 10", fill="black")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _pdf() -> bytes:
    return next((ROOT / "cases").glob("case*/invoice.pdf")).read_bytes()


def _table() -> dict:
    """Model id -> a function that makes one tiny call to that model."""
    c = sie.client
    W = sie.WAIT_S
    chat = [{"role": "user", "content": "Say OK."}]
    return {
        MODELS["asr"]: lambda: c().extract(MODELS["asr"], Item(id="w", audio={"data": _wav(), "format": "wav"}),
                                           options={"language": "hi"}, provision_timeout_s=W),
        MODELS["ocr"]: lambda: c().extract(MODELS["ocr"], Item(id="o", images=[_png()]), provision_timeout_s=W),
        MODELS["pdf"]: lambda: c().extract(MODELS["pdf"], Item(id="p", document={"data": _pdf(), "format": "pdf"}), provision_timeout_s=W),
        EMBED: lambda: c().encode(EMBED, [Item(text="tata salt 1kg")], provision_timeout_s=W),
        RERANK: lambda: c().score(RERANK, Item(text="tata namak"), [Item(text="Tata Salt Iodised 1kg")],
                                  instruction=INSTRUCTION, provision_timeout_s=W),
        LLM: lambda: c().chat_completions(LLM, chat, max_tokens=4, provision_timeout_s=W),
        MT_FALLBACK: lambda: c().chat_completions(MT_FALLBACK, chat, max_tokens=4, provision_timeout_s=W),
        GUARD: lambda: c().chat_completions(GUARD, [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}],
                                            max_completion_tokens=16, provision_timeout_s=W),
    }


CALLS = _table()

# what scripts/warmup.py prints for each model
LABELS = {
    MODELS["asr"]: "whisper (voice notes)",
    MODELS["ocr"]: "LightOnOCR (challan photos)",
    MODELS["pdf"]: "docling (bill PDFs)",
    EMBED: "bge-m3 (matching)",
    RERANK: "Qwen3-Reranker-4B (matching)",
    LLM: f"{LLM.split('/')[-1]} (terms, Hindi)",
    MT_FALLBACK: f"{MT_FALLBACK.split('/')[-1]} (check-back translation)",
    GUARD: "Qwen3Guard (every outgoing message)",
}


def _configured() -> bool:
    """True when an SIE key or base URL is in the environment, or an env file exists for the SIE client to load."""
    if os.environ.get("SIE_API_KEY", "").strip() or os.environ.get("SIE_BASE_URL", "").strip():
        return True
    try:
        sie._env_file()
    except Exception:  # noqa: BLE001
        return False
    return True


_on = False  # off at import; only the approval server switches pre-warming on


def enable() -> None:
    """Switch pre-warming on (the approval server does this at start-up)."""
    global _on
    _on = True


def disable() -> None:
    """Switch pre-warming off again."""
    global _on
    _on = False


def enabled() -> bool:
    return _on and os.environ.get("BILLKUL_PREWARM", "1").strip() != "0" and _configured()


def _every() -> float:
    try:
        return float(os.environ.get("BILLKUL_WARM_EVERY", "120"))
    except ValueError:
        return 120.0


def _run() -> None:
    """The worker: one model at a time, in queue order. An error is recorded and the worker goes on."""
    while True:
        model, reason = _queue.get()
        t0 = _clock()
        rec = {"model": model, "reason": reason, "started": t0, "seconds": None, "ok": False, "error": None}
        try:
            CALLS[model]()
            rec["ok"] = True
        except BaseException as e:  # noqa: BLE001 - never let a warm-up kill the worker
            rec["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        try:
            rec["seconds"] = round(_clock() - t0, 1)
        except Exception:  # noqa: BLE001
            pass
        with _lock:
            _status[model] = rec
        _queue.task_done()


def warm(models: list[str], reason: str) -> None:
    """Queue these models for a background warm-up and return at once. Never raises."""
    try:
        global _worker
        if not enabled():
            return
        now, every = _clock(), _every()
        with _lock:
            todo = []
            for m in models:
                if m in todo or m not in CALLS:
                    continue
                if m in _last and now - _last[m] < every:
                    continue
                _last[m] = now
                todo.append(m)
            if todo and (_worker is None or not _worker.is_alive()):
                _worker = threading.Thread(target=_run, name="billkul-warm", daemon=True)
                _worker.start()
        for m in todo:
            _queue.put((m, reason))
    except Exception:  # noqa: BLE001
        pass


def status() -> dict[str, dict]:
    """The last outcome per model."""
    with _lock:
        return {m: dict(r) for m, r in _status.items()}


def wait(timeout: float = 5.0) -> bool:
    """Block until the queue is empty and the worker is idle (used by tests). True if it finished in time."""
    end = time.monotonic() + timeout
    while _queue.unfinished_tasks:
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True
