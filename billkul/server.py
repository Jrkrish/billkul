"""Local approval screen for Billkul (standard library only). Binds to 127.0.0.1.

Run:  uv run python -m billkul.server        then open http://127.0.0.1:8765

Nothing is sent or paid from here: "Approve" records the decision in runs/ledger.jsonl and writes the
payment voucher, the debit note and a Tally XML draft into cases/<case>/out/ for a person to act on.
"""
from __future__ import annotations

import datetime as dt
import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .pipeline import redecide
from .tally import debit_note_xml

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"
WEB = ROOT / "web"
LEDGER = ROOT / "runs" / "ledger.jsonl"
MEDIA_OK = re.compile(r"^(agreement\.(wav|ogg|opus|txt)|challan\.(jpg|jpeg|png)|invoice\.pdf)$")
CASE_OK = re.compile(r"^[a-z0-9_]+$")


def _case(cid: str) -> Path | None:
    p = CASES / cid
    return p if CASE_OK.match(cid) and (p / "out" / "result.json").exists() else None


def _load(case: Path) -> dict:
    r = json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))
    ap = case / "out" / "approval.json"
    r["approval"] = json.loads(ap.read_text(encoding="utf-8")) if ap.exists() else None
    r["media"] = sorted(f.name for f in case.iterdir() if MEDIA_OK.match(f.name))
    return r


def _summary(case: Path) -> dict:
    r = _load(case)
    d = r["decision"]
    return {"case": case.name, "status": d["status"], "supplier": d["supplier"]["name"], "invoice": d["invoice"]["no"],
            "total": d["invoice"]["total"], "pay": d["payment_voucher"]["amount"], "withheld": d["payment_voucher"]["withheld"],
            "open_questions": len(d["questions"]), "formats": r.get("formats", []),
            "approval": (r["approval"] or {}).get("action"), "handwritten": case.name.endswith(("h", "h2"))}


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
        if path == "/api/cases":
            cases = sorted(p for p in CASES.iterdir() if p.is_dir() and (p / "out" / "result.json").exists())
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
        # approve / reject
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
        rec = {"case": case.name, "action": action, "at": stamp, "note": body.get("note", ""), "status": d["status"],
               "invoice": d["invoice"]["no"], "supplier": d["supplier"]["name"], "pay": d["payment_voucher"]["amount"],
               "withheld": d["payment_voucher"]["withheld"], "message_status": (r.get("reply") or {}).get("status"), "files": files}
        (out / "approval.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        LEDGER.parent.mkdir(exist_ok=True)
        with LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return self._json(_load(case))


def main(port: int = 8765) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Billkul approval screen: http://127.0.0.1:{port}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
