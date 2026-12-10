"""One deal, end to end: read -> extract -> match + decide -> guarded reply. Writes cases/<case>/out/result.json.

Usage: python -m billkul.pipeline cases/case01 [cases/case02 ...]
"""
from __future__ import annotations

import contextvars
import csv
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import yaml

from . import sie, warm
from .decide import decide
from .extract import extract_agreement, extract_challan, extract_invoice
from .readers import AUDIO_FORMATS, read_any
from .reply import build_reply
from .spoken_price import hear_price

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


def _step(name: str, fn, *args):
    """Run fn under a step name, so every SIE call it makes is labelled in the bill's trace."""
    tok = sie.current_step.set(name)
    try:
        return fn(*args)
    finally:
        sie.current_step.reset(tok)


def _submit(pool: ThreadPoolExecutor, name: str, fn, *args):
    # each worker gets a copy of this context: the same trace dict, its own step name
    return pool.submit(contextvars.copy_context().run, _step, name, fn, *args)


def listen_again(note: Path, extracted: dict, decision: dict, again) -> tuple[dict, dict | None]:
    """When the price in a one-item voice deal is in doubt, hear the note again and offer the owner what it sounds like.
    The prices go on the question and nowhere else; the bill is not shown to the listener. A failure changes nothing."""
    if note.suffix.lower() not in AUDIO_FORMATS:  # a typed chat: nothing to hear
        return decision, None
    lines = extracted["agreement"].get("lines") or []
    # pair / match: which item it is comes first, and its answer can open the price question. That answer is applied at
    # once, with no model call, so the note is heard now (fix, 10 Dec 2026: those questions came up with no prices).
    doubt = ("voice_rate:", "deal_rate:", "pair:", "match:agreed:")
    if len(lines) != 1 or not any(q["id"].startswith(doubt) for q in decision["questions"]):
        return decision, None
    try:
        heard = hear_price(note)
    except Exception as e:  # noqa: BLE001 - the question is already there; this only makes it easier
        return decision, {"prices": [], "error": type(e).__name__}
    if not heard["prices"]:
        return decision, heard
    lines[0]["heard_prices"] = heard["prices"]
    return again(extracted), heard


def run(case: Path) -> dict:
    t0 = time.time()
    trace = sie.new_trace()
    tok = sie.current_trace.set(trace)
    try:
        meta = yaml.safe_load((case / "meta.yaml").read_text(encoding="utf-8"))
        sup = next(r for r in csv.DictReader(open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8"))
                   if r["supplier_id"] == meta["supplier_id"])
        paths = {k: _find(case, v) for k, v in INPUTS.items()}
        missing = [k for k, p in paths.items() if p is None]
        if missing:
            raise FileNotFoundError(f"{case.name}: missing {missing}")
        warm.warm(warm.REPLY_MODELS, "bill check started")  # the reply models wake while the reads run
        with ThreadPoolExecutor(max_workers=3) as pool:  # the three reads are independent
            futs = {k: _submit(pool, f"read {k}", read_any, p) for k, p in paths.items()}
            reads = {k: f.result() for k, f in futs.items()}
        with ThreadPoolExecutor(max_workers=3) as pool:
            fa = _submit(pool, "extract agreement", extract_agreement, reads["agreement"], sup["name"])
            fc = _submit(pool, "extract challan", extract_challan, reads["challan"])
            fi = _submit(pool, "extract invoice", extract_invoice, reads["invoice"])
            extracted = {"agreement": fa.result(), "challan": fc.result(), "invoice": fi.result()}
        t_dec = time.perf_counter()
        decision = _step("match + decide", partial(decide, case_id=case.name), extracted, meta["supplier_id"])
        decide_ms = round((time.perf_counter() - t_dec) * 1000)
        decision, again = _step("listen again", listen_again, paths["agreement"], extracted, decision,
                                lambda ex: decide(ex, meta["supplier_id"], case_id=case.name))
        reply = _step("reply", build_reply, decision)
    finally:
        sie.current_trace.reset(tok)
    result = {"case": case.name, "inputs": {k: p.name for k, p in paths.items()},
              "formats": sorted({r["kind"] for r in reads.values()}), "reads": reads, "extracted": extracted,
              "decision": decision, "reply": reply, "seconds": round(time.time() - t0, 1),
              **({"listened_again": again} if again else {}),
              "trace": {"calls": sie.trace_out(trace), "decide_ms": decide_ms,
                        "run_ms": round((time.time() - t0) * 1000)}}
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
    result["decision"] = decide(result["extracted"], meta["supplier_id"], answers, case_id=case.name)
    result["answers"] = answers
    token = time.time()
    result["reply_token"] = token
    write_json(out / "answers.json", answers)

    def traced_reply() -> tuple[dict | None, list[dict]]:
        tr = sie.new_trace()
        tok = sie.current_trace.set(tr)
        try:
            return _step("reply (after answers)", build_reply, result["decision"]), sie.trace_out(tr)
        finally:
            sie.current_trace.reset(tok)

    def keep_trace(res: dict, calls: list[dict]) -> None:
        t = res.setdefault("trace", {"calls": []})
        t["reply_calls"] = calls  # the first run's calls stay; the latest reply's calls sit beside them

    def finish() -> None:
        try:
            reply, calls = traced_reply()
        except Exception as e:  # noqa: BLE001
            reply, calls = {"status": "blocked_needs_review", "error": f"{type(e).__name__}: {str(e)[:200]}"}, []
        with _write_lock:
            cur = json.loads((out / "result.json").read_text(encoding="utf-8"))
            if cur.get("reply_token") == token:  # a newer answer may have replaced this one
                cur["reply"] = reply
                keep_trace(cur, calls)
                write_json(out / "result.json", cur)

    if background_reply:
        result["reply"] = {"status": "translating"}
        with _write_lock:
            write_json(out / "result.json", result)
        threading.Thread(target=finish, daemon=True).start()
        return result
    result["reply"], calls = traced_reply()
    keep_trace(result, calls)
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
