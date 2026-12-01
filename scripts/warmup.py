"""Wake every SIE model Billkul uses before a live demo, so the first real WhatsApp message is not stuck behind
a cold start (a cold model can take minutes). One tiny uncached call per model, all in parallel.

Usage: uv run python -m scripts.warmup        (run it ~10 minutes before the demo; costs a few credits)
"""
from __future__ import annotations

import io
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image, ImageDraw
from sie_sdk.types import Item

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul import sie  # noqa: E402
from billkul.extract import LLM  # noqa: E402
from billkul.match import EMBED, INSTRUCTION, RERANK  # noqa: E402
from billkul.readers import MODELS  # noqa: E402
from billkul.reply import GUARD, MT, MT_FALLBACK  # noqa: E402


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


def calls():
    c = sie.client
    W = sie.WAIT_S
    chat = [{"role": "user", "content": "Say OK."}]
    pdf = next((ROOT / "cases").glob("case*/invoice.pdf")).read_bytes()
    return {
        "whisper (voice notes)": lambda: c().extract(MODELS["asr"], Item(id="w", audio={"data": _wav(), "format": "wav"}),
                                                     options={"language": "hi"}, provision_timeout_s=W),
        "LightOnOCR (challan photos)": lambda: c().extract(MODELS["ocr"], Item(id="o", images=[_png()]), provision_timeout_s=W),
        "docling (bill PDFs)": lambda: c().extract(MODELS["pdf"], Item(id="p", document={"data": pdf, "format": "pdf"}), provision_timeout_s=W),
        "bge-m3 (matching)": lambda: c().encode(EMBED, [Item(text="tata salt 1kg")], provision_timeout_s=W),
        "Qwen3-Reranker-4B (matching)": lambda: c().score(RERANK, Item(text="tata namak"), [Item(text="Tata Salt Iodised 1kg")],
                                                          instruction=INSTRUCTION, provision_timeout_s=W),
        f"{LLM.split('/')[-1]} (terms, Hindi)": lambda: c().chat_completions(LLM, chat, max_tokens=4, provision_timeout_s=W),
        f"{MT_FALLBACK.split('/')[-1]} (check-back translation)": lambda: c().chat_completions(MT_FALLBACK, chat, max_tokens=4, provision_timeout_s=W),
        "Qwen3Guard (every outgoing message)": lambda: c().chat_completions(GUARD, [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}],
                                                                           max_completion_tokens=16, provision_timeout_s=W),
    }


def main() -> None:
    assert MT in (LLM, MT_FALLBACK)
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {pool.submit(fn): name for name, fn in calls().items()}
        starts = time.time()
        for f in as_completed(futs):
            name = futs[f]
            try:
                f.result()
                print(f"  ready  {name}  ({time.time() - starts:.0f}s)")
            except Exception as e:  # noqa: BLE001
                print(f"  FAILED {name}: {type(e).__name__}: {str(e)[:160]}")
    print(f"All done in {time.time() - t0:.0f}s.")


if __name__ == "__main__":
    main()
