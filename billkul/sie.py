"""Thin SIE client: one place for the key, a disk cache, retries for cold models, and a usage log.

The key is read from BILLKUL_ENV, ./.env, or ../toolkit/.env. It is never printed or logged.
Errors are never cached.
SIE_REMOTE=forbid keeps every model call on Superlinked's own capacity (no relay partner); cold starts then wait instead.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from sie_sdk import SIEClient

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
USAGE = ROOT / "runs" / "usage.jsonl"
WAIT_S = 900  # cold models can take minutes to provision
_local = threading.local()
_lock = threading.Lock()


def _env_file() -> Path:
    for p in (os.environ.get("BILLKUL_ENV"), ROOT / ".env", ROOT.parent / "toolkit" / ".env",
              ROOT.parent / "cookbook" / ".env"):
        if p and Path(p).exists():
            return Path(p)
    raise RuntimeError("No .env with SIE_API_KEY found (set BILLKUL_ENV or add billkul/.env)")


def client() -> SIEClient:
    """One client per thread (calls run in parallel)."""
    if not hasattr(_local, "c"):
        load_dotenv(_env_file())
        key = os.environ.get("SIE_API_KEY", "").strip() or None
        base = os.environ.get("SIE_BASE_URL", "").strip() or None
        if not key and not base:
            raise RuntimeError("SIE_API_KEY missing")
        remote = os.environ.get("SIE_REMOTE", "").strip()
        if remote:
            _local.c = SIEClient(api_key=key, base_url=base, timeout_s=180, remote=remote)
        else:
            _local.c = SIEClient(api_key=key, base_url=base, timeout_s=180)
    return _local.c


def _default(o: Any) -> Any:
    if hasattr(o, "tolist"):  # numpy arrays and scalars (dense vectors)
        return o.tolist()
    if hasattr(o, "__dict__"):
        return o.__dict__
    return str(o)


def _jsonable(obj: Any) -> Any:
    return json.loads(json.dumps(obj, default=_default))


# ---- cost meter: credits_charged reported by SIE, attributed to a tag (e.g. "billkul" or "llm_only").
# Cached results still count their original cost, so a re-run reports the cost of running fresh.
import contextvars  # noqa: E402

METER: dict[str, dict] = {}
current_tag: contextvars.ContextVar[str] = contextvars.ContextVar("billkul_tag", default="untagged")


def _credits(obj: Any) -> float:
    if isinstance(obj, dict):
        own = obj.get("credits_charged")
        return (float(own) if isinstance(own, (int, float)) else 0.0) + sum(_credits(v) for k, v in obj.items() if k != "credits_charged")
    if isinstance(obj, list):
        return sum(_credits(v) for v in obj)
    return 0.0


# ---- per-bill trace: every SIE call made while checking one bill (step, model, time, credits, cached).
# The pipeline sets current_trace to a fresh dict per bill and copies the context into its worker threads.
current_trace: contextvars.ContextVar[dict | None] = contextvars.ContextVar("billkul_trace", default=None)
current_step: contextvars.ContextVar[str] = contextvars.ContextVar("billkul_step", default="")


def new_trace() -> dict:
    return {"t0": time.perf_counter(), "calls": []}


def _trace(op: str, model: str, value: Any, ms: int | None, start: float, was_cached: bool) -> None:
    tr = current_trace.get()
    if tr is None:
        return
    with _lock:
        tr["calls"].append({"step": current_step.get() or op, "op": op, "model": model,
                            "start_ms": round((start - tr["t0"]) * 1000), "ms": ms,
                            "credits": round(_credits(value), 1), "cached": was_cached})


def trace_out(tr: dict | None) -> list[dict]:
    return sorted(tr["calls"], key=lambda c: c["start_ms"]) if tr else []


def _meter(op: str, model: str, value: Any) -> None:
    tag = current_tag.get()
    with _lock:
        m = METER.setdefault(tag, {"calls": 0, "credits": 0.0, "by_model": {}})
        c = _credits(value)
        m["calls"] += 1
        m["credits"] += c
        bm = m["by_model"].setdefault(model, {"calls": 0, "credits": 0.0})
        bm["calls"] += 1
        bm["credits"] += c


def cached(op: str, model: str, key_payload: dict, fn: Callable[[], Any], retries: int = 2) -> Any:
    """Run fn() once per unique (op, model, payload); cache the JSON result on disk."""
    blob = json.dumps({"op": op, "model": model, **key_payload}, sort_keys=True, ensure_ascii=False, default=str)
    h = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    f = CACHE / f"{h}.json"
    if os.environ.get("BILLKUL_CACHE", "on") != "off" and f.exists():
        value = json.loads(f.read_text(encoding="utf-8"))
        _meter(op, model, value)
        _trace(op, model, value, None, time.perf_counter(), True)
        return value
    client()  # fail fast on a missing key, without retries
    last: Exception | None = None
    for attempt in range(retries + 1):
        t0 = time.perf_counter()
        try:
            value = _jsonable(fn())
        except Exception as e:  # noqa: BLE001 - record and retry
            last = e
            time.sleep(3 * (attempt + 1))
            continue
        ms = round((time.perf_counter() - t0) * 1000)
        with _lock:
            CACHE.mkdir(exist_ok=True)
            f.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            USAGE.parent.mkdir(exist_ok=True)
            with USAGE.open("a", encoding="utf-8") as fh:
                usage = value.get("usage") if isinstance(value, dict) else None
                fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "op": op, "model": model,
                                     "ms": ms, "usage": usage}) + "\n")
        _meter(op, model, value)
        _trace(op, model, value, ms, t0, False)
        return value
    raise RuntimeError(f"SIE {op} {model} failed after {retries + 1} tries: {last}")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
