"""Wake every SIE model Billkul uses before a live demo, so the first real WhatsApp message is not stuck behind
a cold start (a cold model can take minutes). One tiny uncached call per model, all in parallel.

Usage: uv run python -m scripts.warmup        (run it ~10 minutes before the demo; costs a few credits)
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul import warm  # noqa: E402
from billkul.extract import LLM  # noqa: E402
from billkul.reply import MT, MT_FALLBACK  # noqa: E402


def calls():
    return {warm.LABELS[model]: fn for model, fn in warm.CALLS.items()}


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
