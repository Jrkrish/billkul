"""Local approval screen for Billkul (standard library only). Binds to 127.0.0.1.

Run:  uv run python -m billkul.server        then open http://127.0.0.1:8765

Nothing is sent or paid from here: "Approve" records the decision in runs/ledger.jsonl and writes the
payment voucher, the debit note and a Tally XML draft into cases/<case>/out/ for a person to act on.
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import numbers, whatsapp
from .pipeline import redecide, write_json
from .tally import debit_note_xml, post_debit_note

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"
WEB = ROOT / "web"
LEDGER = ROOT / "runs" / "ledger.jsonl"
MEDIA_OK = re.compile(r"^(agreement\.(wav|ogg|opus|mp3|m4a|txt)|challan\.(jpg|jpeg|png)|invoice\.pdf|reply_\d+\.(ogg|mp3|m4a|wav))$")
CASE_OK = re.compile(r"^[a-z0-9_]+$")


def _case(cid: str) -> Path | None:
    p = CASES / cid
    return p if CASE_OK.match(cid) and (p / "out" / "result.json").exists() else None


def _load(case: Path) -> dict:
    r = json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))
    ap = case / "out" / "approval.json"
    r["approval"] = json.loads(ap.read_text(encoding="utf-8")) if ap.exists() else None
    r["media"] = sorted(f.name for f in case.iterdir() if MEDIA_OK.match(f.name))
    wa = case / "wa.json"
    r["whatsapp"] = json.loads(wa.read_text(encoding="utf-8")) if wa.exists() else None
    r["voice_proof"] = _voice_proof(r)
    return r


def _voice_proof(r: dict) -> dict | None:
    """For the screen only: how the money numbers in a voice note were read (plain code, no model call).
    Same functions extract.py uses, re-run on the saved transcript."""
    ra = (r.get("reads") or {}).get("agreement") or {}
    if ra.get("kind") != "voice":
        return None
    text = ra.get("text") or ""
    lines = (r.get("extracted") or {}).get("agreement", {}).get("lines") or []
    ln = lines[0] if len(lines) == 1 else {}
    out = {"heard": text, "heard_roman": ra.get("text_roman"), "fields": []}
    for field, finder in (("qty", numbers.qty_candidates), ("rate", numbers.rate_candidates)):
        cands = [sorted(s) for s in finder(text)]
        out["fields"].append({"field": field, "by_sound": cands, "model": ln.get(f"{field}_model", ln.get(field)),
                              "used": ln.get(field), "fixed_by_sound": bool(ln.get(f"{field}_fixed_by_sound")),
                              "asked": field in (ln.get("number_issues") or []),
                              "options": ln.get(f"{field}_sound_options")})
    return out


APPROVE_LOCK = threading.Lock()


def _summary(case: Path) -> dict:
    r = _load(case)
    d = r["decision"]
    return {"case": case.name, "status": d["status"], "supplier": d["supplier"]["name"], "invoice": d["invoice"]["no"],
            "total": d["invoice"]["total"], "pay": d["payment_voucher"]["amount"], "withheld": d["payment_voucher"]["withheld"],
            "open_questions": len(d["questions"]), "formats": r.get("formats", []),
            "approval": (r["approval"] or {}).get("action"), "handwritten": case.name.endswith(("h", "h2")),
            "whatsapp": (r["whatsapp"] or {}).get("state"), "arrived": _arrived(case.name),
            **_cost(r)}


def _cost(r: dict) -> dict:
    """SIE calls and credits for one bill, from its trace (bills checked before the trace existed have none)."""
    t = r.get("trace") or {}
    calls = [c for c in (t.get("calls") or []) + (t.get("reply_calls") or []) if "one time" not in c.get("step", "")]
    if not calls:
        return {"sie_calls": None, "credits": None, "models": None, "seconds": r.get("seconds")}
    return {"sie_calls": len(calls), "credits": round(sum(c.get("credits") or 0 for c in calls), 1),
            "models": len({c["model"] for c in calls}), "seconds": r.get("seconds")}


def _arrived(name: str) -> str | None:
    """'wa_gupta_20261202_114542' -> '2 Dec 11:45' (when the first paper came in on WhatsApp)."""
    m = re.match(r"^wa_.+_(\d{8})_(\d{4})\d{2}$", name)
    if not m:
        return None
    d, t = m.groups()
    return f"{int(d[6:8])} {('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split())[int(d[4:6]) - 1]} {t[:2]}:{t[2:]}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/inbox":  # WhatsApp cases still collecting papers (no result yet)
            items = []
            for c in whatsapp.wa_cases():
                st = json.loads((c / "wa.json").read_text(encoding="utf-8"))
                if (c / "out" / "result.json").exists():
                    continue
                sup = whatsapp._suppliers().get(st["supplier_id"], {})
                items.append({"case": c.name, "supplier": sup.get("name"), "state": st.get("state"), "created": st.get("created"),
                              "error": st.get("error"), "have": whatsapp.slots(c)})
            return self._json(items)
        if path == "/api/status":  # header badges; never includes a token, number or URL
            c = whatsapp.cfg()
            return self._json({"provider": whatsapp.provider(), "whatsapp_ready": whatsapp.configured(),
                               "capture": bool(c.get("WA_CAPTURE_DIR"))})
        if path == "/api/cases":
            done =[p for p in CASES.iterdir() if p.is_dir() and (p / "out" / "result.json").exists()]
            # live WhatsApp bills first, newest on top; then the sample papers
            cases = sorted((p for p in done if p.name.startswith("wa_")), reverse=True) +                 sorted(p for p in done if not p.name.startswith("wa_"))
            return self._json([_summary(c) for c in cases])
        m = re.match(r"^/api/case/([a-z0-9_]+)$", path)
        if m and (case := _case(m.group(1))):
            return self._json(_load(case))
        m = re.match(r"^/media/([a-z0-9_]+)/([\w.]+)$", path)
        if m and (case := _case(m.group(1))) and MEDIA_OK.match(m.group(2)):
            f = case / m.group(2)
            return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        m = re.match(r"^/download/([a-z0-9_]+)/(tally_debit_note\.xml|payment_voucher\.json|debit_note\.json)$", path)
        if m and (case := _case(m.group(1))) and (case / "out" / m.group(2)).exists():
            return self._send(200, (case / "out" / m.group(2)).read_bytes(), "application/octet-stream")
        self._json({"error": "not found"}, 404)

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        m = re.match(r"^/api/case/([a-z0-9_]+)/(answer|approve|reset)$", self.path)
        if not m or not (case := _case(m.group(1))):
            return self._json({"error": "not found"}, 404)
        out = case / "out"
        if m.group(2) == "answer":
            ans_f = out / "answers.json"
            answers = json.loads(ans_f.read_text(encoding="utf-8")) if ans_f.exists() else {}
            answers[str(body["id"])] = body["value"]
            redecide(case, answers, background_reply=True)
            (out / "approval.json").unlink(missing_ok=True)  # any change needs a fresh approval
            return self._json(_load(case))
        if m.group(2) == "reset":
            (out / "answers.json").unlink(missing_ok=True)
            (out / "approval.json").unlink(missing_ok=True)
            redecide(case, {}, background_reply=True)
            return self._json(_load(case))
        # approve / reject: one decision per bill (fix, live run 3: a second click approved and sent again)
        with APPROVE_LOCK:
            if (out / "approval.json").exists():
                return self._json({"error": "This bill is already decided. Use 'Undo answers and decision' to decide again."}, 409)
            return self._decide(case, out, body)

    def _decide(self, case: Path, out: Path, body: dict):
        r = _load(case)
        d = r["decision"]
        action = body.get("action")
        if action not in ("approve", "reject"):
            return self._json({"error": "action must be approve or reject"}, 400)
        if action == "approve" and d["questions"]:
            return self._json({"error": "Answer the open questions first."}, 400)
        if action == "approve" and (r.get("reply") or {}).get("status") == "translating":
            return self._json({"error": "The message to the supplier is still being translated and checked."}, 400)
        stamp = dt.datetime.now().isoformat(timespec="seconds")
        files = []
        if action == "approve":
            (out / "payment_voucher.json").write_text(json.dumps({**d["payment_voucher"], "approved_at": stamp}, ensure_ascii=False, indent=2), encoding="utf-8")
            files.append("payment_voucher.json")
            if d.get("debit_note"):
                vno = f"DN-{case.name.upper()}-{dt.date.today():%Y%m%d}"
                (out / "debit_note.json").write_text(json.dumps({**d["debit_note"], "voucher_no": vno, "approved_at": stamp}, ensure_ascii=False, indent=2), encoding="utf-8")
                (out / "tally_debit_note.xml").write_text(debit_note_xml(d, vno), encoding="utf-8")
                files += ["debit_note.json", "tally_debit_note.xml"]
        sent = whatsapp.on_approved(case, r) if action == "approve" else None
        rec = {"case": case.name, "action": action, "at": stamp, "note": body.get("note", ""), "status": d["status"],
               "invoice": d["invoice"]["no"], "supplier": d["supplier"]["name"], "pay": d["payment_voucher"]["amount"],
               "withheld": d["payment_voucher"]["withheld"], "message_status": (r.get("reply") or {}).get("status"), "files": files}
        if sent:
            rec["whatsapp"] = {k: sent.get(k) for k in ("status", "at", "id", "note", "error")}
        # added 3 Dec 2026: the approved debit note goes straight into the books when TallyPrime is running
        # (TALLY_URL, e.g. http://127.0.0.1:9000). TALLY_DATE (YYYYMMDD) pins the voucher date for Tally's Educational
        # Mode, which accepts only some dates. Tally's reply is kept with the approval; a failure never blocks it.
        if action == "approve" and d.get("debit_note") and os.environ.get("TALLY_URL"):
            try:
                rec["tally"] = post_debit_note(d, vno, os.environ["TALLY_URL"], os.environ.get("TALLY_DATE") or None)
            except Exception as e:  # noqa: BLE001
                rec["tally"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}
        write_json(out / "approval.json", rec)
        LEDGER.parent.mkdir(exist_ok=True)
        with LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return self._json(_load(case))


def main(port: int = 8765) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Billkul approval screen: http://127.0.0.1:{port}")
    if whatsapp.configured():
        whatsapp.start()
        print("WhatsApp webhook: http://127.0.0.1:8766/webhook (expose only this port through the tunnel)")
    else:
        print("WhatsApp: not set up (no whatsapp.env); the screen works on the cases folder only")
    srv.serve_forever()


if __name__ == "__main__":
    main()
