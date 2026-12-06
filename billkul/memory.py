"""Purchase history and open claims: the seed history, plus what a person approved on the screen.

Two modes. Seed-only (the default at import) reads data/seed/purchase_history.csv alone and no claim:
the eval runners, the tests and the scripts stay in it, so they never see a developer's runs/ folder.
Live mode, switched on only by the approval server, also reads and writes runs/approved_history.csv
and runs/claims.json. Reads take no lock; every write holds LOCK.

This module uses only the standard library. It must not import pipeline or decide: decide imports it.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import os
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED_FILE = ROOT / "data" / "seed" / "purchase_history.csv"
HISTORY_COLS = ["date", "supplier_id", "sku", "qty", "unit", "rate", "credit_days", "freight", "invoice_no", "note",
                "source", "case", "approved_at", "rate_source"]
# the one lock for approval.json create/remove and every history or claims write (server.APPROVE_LOCK points here)
LOCK = threading.RLock()

# None in seed-only mode; set together by use_live()
_history_file: Path | None = None
_claims_file: Path | None = None


def use_live(runs_dir: Path) -> None:
    """Live mode: approved history and claims live in runs_dir. Only stores the paths; creates no file."""
    global _history_file, _claims_file
    runs_dir = Path(runs_dir)
    with LOCK:
        _history_file = runs_dir / "approved_history.csv"
        _claims_file = runs_dir / "claims.json"


def use_seed_only() -> None:
    """Seed-only mode: seed history only, no claims read or written."""
    global _history_file, _claims_file
    with LOCK:
        _history_file = None
        _claims_file = None


def live() -> bool:
    return _history_file is not None


def _valid(row: dict) -> bool:
    """An approved row the engine can use: an ISO date, a numeric rate, and a supplier, item and bill number."""
    try:
        dt.date.fromisoformat((row.get("date") or "").strip())
        rate = float(row.get("rate"))
    except (ValueError, TypeError):
        return False
    if not (math.isfinite(rate) and rate > 0):   # nan, inf, 0 and negatives would poison every amount
        return False
    return all((row.get(k) or "").strip() for k in ("supplier_id", "sku", "invoice_no"))


def _read_text(path: Path) -> str:
    """Read a live file whole. Windows refuses a read for a moment while a writer swaps the file in: retry briefly."""
    for i in range(5):
        try:
            with open(path, encoding="utf-8", newline="") as fh:
                return fh.read()
        except PermissionError:
            time.sleep(0.02 * (i + 1))
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def history_rows() -> list[dict]:
    """Purchase history as the decision engine reads it: the seed rows, then (live mode only) the valid approved rows.
    No lock: the live file is replaced whole, so a reader sees the old or the new one. The one place to add a later source."""
    with open(SEED_FILE, encoding="utf-8") as fh:
        rows = [{**r, "source": "seed_history"} for r in csv.DictReader(fh)]
    if _history_file is not None:
        try:
            rows += [{**r, "source": "approved_bill"} for r in csv.DictReader(io.StringIO(_read_text(_history_file), newline="")) if _valid(r)]
        except (OSError, csv.Error, UnicodeDecodeError):
            pass   # a missing or unreadable file is seed history only
    return rows


def is_live_case(case_id: str) -> bool:
    """Only a bill that arrived on WhatsApp (case id wa_...) is remembered; the sample papers never are."""
    return str(case_id).startswith("wa_")


def approved_lines(case_id: str, decision: dict, approved_at: str) -> list[dict]:
    """One history row per bill line that has an agreed rate and was not rejected. The row keeps the AGREED rate,
    never the billed one, so an overcharge does not become the next bill's 'recent rate'."""
    inv = decision.get("invoice") or {}
    days = (decision.get("payment_voucher") or {}).get("credit_days_used")
    rows = []
    for ln in decision.get("lines") or []:
        b, res = ln.get("billed"), ln.get("result") or {}
        if not b or res.get("agreed_rate") is None or res.get("not_ordered"):
            continue
        rows.append({"date": inv.get("date_read"), "supplier_id": (decision.get("supplier") or {}).get("id"),
                     "sku": ln.get("sku"), "qty": b.get("qty"), "unit": b.get("unit"), "rate": res["agreed_rate"],
                     "credit_days": days, "freight": "", "invoice_no": inv.get("no"), "note": "approved bill",
                     "source": "approved_bill", "case": case_id, "approved_at": approved_at,
                     "rate_source": json.dumps(res.get("rate_source"))})
    return rows


def _write_atomic(path: Path, text: str) -> None:
    """Write via a temp file and swap it in, as pipeline.write_json does (memory cannot import pipeline).
    Windows may refuse the swap for a moment while another thread reads the file: retry briefly."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)   # runs/ is not in a fresh clone
    tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    os.replace(tmp, path)


class ClaimNotOpen(Exception):
    """The claim is already closed, or there is no such claim."""


def _history_text(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=HISTORY_COLS, lineterminator="\n", restval="", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


def _read_history_raw() -> list[dict]:
    """Every row of the live history file as written, valid or not (so a rewrite keeps rows it does not own).
    A missing file is no rows; an unreadable one raises, so the caller does not overwrite it."""
    try:
        return list(csv.DictReader(io.StringIO(_read_text(_history_file), newline="")))
    except FileNotFoundError:
        return []


def _read_claims() -> list[dict]:
    """The claim records. A missing file is no claims; an unreadable one raises, so it is never overwritten."""
    try:
        data = json.loads(_read_text(_claims_file))
    except FileNotFoundError:
        return []
    claims = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(claims, list):
        raise ValueError("claims.json is not a claims list")
    return claims


def _write_claims(claims: list[dict]) -> None:
    _write_atomic(_claims_file, json.dumps({"claims": claims}, ensure_ascii=False, indent=2))


def _remove_case(case_id: str) -> None:
    """Take the history rows and the claim of one case out of the live files. Writes a file only if it changes."""
    rows, claims = _read_history_raw(), _read_claims()
    kept_rows = [r for r in rows if r.get("case") != case_id]
    kept_claims = [c for c in claims if c.get("case") != case_id]
    if len(kept_rows) != len(rows):
        _write_atomic(_history_file, _history_text(kept_rows))
    if len(kept_claims) != len(claims):
        _write_claims(kept_claims)


def record_approval(case_id: str, decision: dict, voucher_no: str | None, approved_at: str) -> dict:
    """Remember an approved bill: its agreed rates as history rows, and its debit note as an open claim.
    Replaces anything already held for the case, so approving again holds exactly one set. Never raises:
    the summary is stored with the approval and shown on the screen."""
    out = {"history_rows": 0, "claim": False, "skipped": None, "error": None}
    with LOCK:
        try:
            if not live():
                out["error"] = "memory is not live (approval server only)"
                return out
            if not is_live_case(case_id):
                out["skipped"] = "sample bill"
                return out
            inv = decision.get("invoice") or {}
            new_rows = []
            if not (inv.get("no") or "").strip():
                out["skipped"] = "no bill number"
            elif not inv.get("date_read"):
                out["skipped"] = "bill date not read"
            else:
                new_rows = approved_lines(case_id, decision, approved_at)
            rows, claims = _read_history_raw(), _read_claims()   # both read first: an unreadable file stops everything
            kept_rows = [r for r in rows if r.get("case") != case_id]
            kept_claims = [c for c in claims if c.get("case") != case_id]
            if new_rows or len(kept_rows) != len(rows):
                _write_atomic(_history_file, _history_text(kept_rows + new_rows))
            out["history_rows"] = len(new_rows)
            if voucher_no:
                kept_claims.append({"case": case_id, "supplier_id": (decision.get("supplier") or {}).get("id"),
                                    "bill_no": inv.get("no"), "voucher_no": voucher_no,
                                    "total": (decision.get("debit_note") or {}).get("total"), "approved_at": approved_at,
                                    "status": "open", "closed_at": None, "close_note": None})
                out["claim"] = True
            if out["claim"] or len(kept_claims) != len(claims):
                _write_claims(kept_claims)
        except Exception as e:  # noqa: BLE001
            out["error"] = f"{type(e).__name__}: {str(e)[:160]}"
        return out


def undo_notice(removed: dict) -> dict | None:
    """What an Undo could not take back: a WhatsApp message already sent, or a debit note already in Tally.
    A template that told the supplier a message is waiting counts as sent. removed["message_reached"] is True when
    the case's WhatsApp log shows a final message that reached the supplier (see _final_reached)."""
    sent = (((removed.get("whatsapp") or {}).get("status")) in ("sent", "already_sent", "sent_from_queue", "template_sent")
            or bool(removed.get("message_reached")))
    tally = bool((removed.get("tally") or {}).get("ok"))
    if not (sent or tally):
        return None
    return {"message_sent": sent, "tally_posted": tally,
            "tally_voucher": (removed.get("voucher_no") or None) if tally else None,
            "undone_at": dt.datetime.now().isoformat(timespec="seconds")}


def _final_reached(case: Path) -> bool:
    """True when the case's WhatsApp log (wa.json) shows the final message, or the template that announces it,
    reached the supplier: a final or its English copy that was sent or sent from the queue, or a final_template sent."""
    try:
        wa = json.loads((Path(case) / "wa.json").read_text(encoding="utf-8"))
        msgs = wa.get("messages") or []
    except (OSError, ValueError, AttributeError):
        return False
    return any(isinstance(m, dict) and (
        (m.get("kind") in ("final", "final_en") and m.get("status") in ("sent", "already_sent", "sent_from_queue"))
        or (m.get("kind") == "final_template" and m.get("status") == "sent")) for m in msgs)


def withdraw(case: Path) -> dict | None:
    """Undo an approval: remove approval.json and the rows and claim it added, and save an undo notice if the
    approval had already reached the supplier or Tally. Returns the removed approval record, or None if the
    bill was not approved (then nothing changes). In seed-only mode no file under runs/ is touched."""
    case = Path(case)
    approval = case / "out" / "approval.json"
    with LOCK:
        if not approval.exists():
            return None
        try:
            removed = json.loads(approval.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            removed = {}
        if not isinstance(removed, dict):
            removed = {}
        approval.unlink(missing_ok=True)
        voucher = None
        if live():
            try:
                voucher = next((c.get("voucher_no") for c in _read_claims() if c.get("case") == case.name), None)
                _remove_case(case.name)
            except Exception:  # noqa: BLE001  an unreadable store is left as it is; the approval is still undone
                pass
        if not voucher:
            try:
                voucher = json.loads((case / "out" / "debit_note.json").read_text(encoding="utf-8")).get("voucher_no")
            except (OSError, ValueError, AttributeError):
                pass
        notice = undo_notice({**removed, "voucher_no": voucher, "message_reached": _final_reached(case)})
        if notice:
            _write_atomic(case / "out" / "undo_notice.json", json.dumps(notice, ensure_ascii=False, indent=2))
        return removed


def clear_undo_notice(case: Path) -> None:
    with LOCK:
        (Path(case) / "out" / "undo_notice.json").unlink(missing_ok=True)


def open_claims(supplier_id: str, exclude_case: str) -> list[dict]:
    """Open claims of one supplier, apart from the one belonging to exclude_case. No lock. Empty in seed-only
    mode and when the file is missing or unreadable."""
    if not live():
        return []
    try:
        claims = _read_claims()
    except (OSError, ValueError):
        return []
    return [c for c in claims if isinstance(c, dict) and c.get("status") == "open"
            and c.get("supplier_id") == supplier_id and c.get("case") != exclude_case]


def close_claim(case_id: str, note: str = "") -> dict:
    """Mark a claim as closed (the credit note arrived). The record stays in the file. Raises ClaimNotOpen."""
    with LOCK:
        claims = _read_claims() if live() else []
        for c in claims:
            if c.get("case") == case_id and c.get("status") == "open":
                c.update(status="closed", closed_at=dt.datetime.now().isoformat(timespec="seconds"), close_note=note or "")
                _write_claims(claims)
                return c
    raise ClaimNotOpen(case_id)
