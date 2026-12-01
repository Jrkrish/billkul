"""One deal, end to end: read -> extract -> match + decide -> guarded reply. Writes cases/<case>/out/result.json.

Usage: python -m billkul.pipeline cases/case01 [cases/case02 ...]
"""
from __future__ import annotations

import csv
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from .decide import decide
from .extract import extract_agreement, extract_challan, extract_invoice
from .readers import read_any
from .reply import build_reply

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {"agreement": ("agreement.wav", "agreement.ogg", "agreement.opus", "agreement.mp3", "agreement.m4a", "agreement.txt"),
          "challan": ("challan.jpg", "challan.jpeg", "challan.png"), "invoice": ("invoice.pdf",)}


def write_json(path: Path, obj) -> None:
    """Write via a temp file and swap it in, so a reader (the screen, the WhatsApp worker) never sees half a file.
    Windows may refuse the swap for a moment while another thread reads the file: retry briefly."""
    tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    os.replace(tmp, path)


def _find(case: Path, names: tuple[str, ...]) -> Path | None:
    return next((case / n for n in names if (case / n).exists()), None)


def run(case: Path) -> dict:
    t0 = time.time()
    meta = yaml.safe_load((case / "meta.yaml").read_text(encoding="utf-8"))
    sup = next(r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))
               if r["supplier_id"] == meta["supplier_id"])
    paths = {k: _find(case, v) for k, v in INPUTS.items()}
    missing = [k for k, p in paths.items() if p is None]
    if missing:
        raise FileNotFoundError(f"{case.name}: missing {missing}")
    with ThreadPoolExecutor(max_workers=3) as pool:  # the three reads are independent
        reads = dict(zip(paths, pool.map(read_any, paths.values())))
    with ThreadPoolExecutor(max_workers=3) as pool:
        fa = pool.submit(extract_agreement, reads["agreement"], sup["name"])
        fc = pool.submit(extract_challan, reads["challan"])
        fi = pool.submit(extract_invoice, reads["invoice"])
        extracted = {"agreement": fa.result(), "challan": fc.result(), "invoice": fi.result()}
    decision = decide(extracted, meta["supplier_id"])
    reply = build_reply(decision)
    result = {"case": case.name, "inputs": {k: p.name for k, p in paths.items()},
              "formats": sorted({r["kind"] for r in reads.values()}), "reads": reads, "extracted": extracted,
              "decision": decision, "reply": reply, "seconds": round(time.time() - t0, 1)}
    out = case / "out"
    out.mkdir(exist_ok=True)
    write_json(out / "result.json", result)
    return result


_write_lock = threading.Lock()


def redecide(case: Path, answers: dict, background_reply: bool = False) -> dict:
    """Apply the owner's answers: re-run only the decision (instant, plain Python) and the reply.
    With background_reply the message is translated + guarded in a thread; result.json shows
    reply.status == 'translating' until it is done (cold SIE models can take minutes)."""
    out = case / "out"
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    meta = yaml.safe_load((case / "meta.yaml").read_text(encoding="utf-8"))
    result["decision"] = decide(result["extracted"], meta["supplier_id"], answers)
    result["answers"] = answers
    token = time.time()
    result["reply_token"] = token
    write_json(out / "answers.json", answers)

    def finish() -> None:
        try:
            reply = build_reply(result["decision"])
        except Exception as e:  # noqa: BLE001
            reply = {"status": "blocked_needs_review", "error": f"{type(e).__name__}: {str(e)[:200]}"}
        with _write_lock:
            cur = json.loads((out / "result.json").read_text(encoding="utf-8"))
            if cur.get("reply_token") == token:  # a newer answer may have replaced this one
                cur["reply"] = reply
                write_json(out / "result.json", cur)

    if background_reply:
        result["reply"] = {"status": "translating"}
        with _write_lock:
            write_json(out / "result.json", result)
        threading.Thread(target=finish, daemon=True).start()
        return result
    result["reply"] = build_reply(result["decision"])
    with _write_lock:
        write_json(out / "result.json", result)
    return result


def main(args: list[str]) -> None:
    for a in args:
        r = run(Path(a))
        d = r["decision"]
        print(f"{r['case']}: {d['status']}  pay {d['payment_voucher']['amount']:,.2f}  withheld {d['payment_voucher']['withheld']:,.2f}"
              f"  questions {len(d['questions'])}  reply {(r['reply'] or {}).get('status', 'none')}  ({r['seconds']}s)")


if __name__ == "__main__":
    main(sys.argv[1:])
