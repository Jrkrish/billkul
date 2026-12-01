"""Run every reader on one or more case folders, in parallel, and save what was read.

Usage: python scripts/read_case.py case01 [case02 ...]   (or 'all')
"""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.readers import read_any  # noqa: E402

INPUTS = ("agreement.wav", "agreement.ogg", "agreement.opus", "agreement.txt", "challan.jpg", "challan.png", "invoice.pdf")


def main(names: list[str]) -> None:
    cases = sorted(p for p in (ROOT / "cases").iterdir() if p.is_dir()) if names == ["all"] else [ROOT / "cases" / n for n in names]
    jobs = [(c, c / f) for c in cases for f in INPUTS if (c / f).exists()]
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda j: (j[0], j[1].name, _safe(j[1])), jobs))
    for case in cases:
        out = {name: r for c, name, r in results if c == case}
        (case / "out").mkdir(exist_ok=True)
        (case / "out" / "read.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"=== {case.name}")
        for name, r in out.items():
            print(f"  [{r.get('kind', 'error')}] {name}: {(r.get('text') or r.get('error', ''))[:220]!r}")
            if r.get("text_roman"):
                print(f"      roman: {r['text_roman'][:200]!r}")
    print(f"done in {time.time() - t0:.1f}s")


def _safe(path: Path) -> dict:
    try:
        return read_any(path)
    except Exception as e:  # noqa: BLE001
        return {"kind": "error", "source": path.name, "error": f"{type(e).__name__}: {str(e)[:300]}"}


if __name__ == "__main__":
    main(sys.argv[1:] or ["all"])
