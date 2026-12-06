"""Real WhatsApp in and out, through Meta's WhatsApp Cloud API or Twilio's WhatsApp API (WA_PROVIDER).

What it does:
- A supplier (or the shop owner) sends the papers to the shop's WhatsApp number: the deal as a voice note
  or text, the delivery challan as a photo, the bill as a PDF. Each message lands in an open case for that
  supplier; when all three are in, the normal pipeline runs. Nobody retypes anything.
- Every message Billkul sends is checked by the guard model first.
- If the bill needs an answer only the supplier has (which "same as last time" rate was meant), the question
  goes to the supplier in Hindi straight away; it commits no money. The supplier's text or voice reply is
  read, matched to the open question and the bill is decided again.
- A message that commits money (pay / hold + credit note) is sent only when a person presses Approve.

The webhook listens on 127.0.0.1:8766 on its own, so only /webhook is exposed through the tunnel; the approval
screen (8765) stays local. Settings live in whatsapp.env (never committed):
  WA_TOKEN, WA_PHONE_NUMBER_ID, WA_VERIFY_TOKEN, WA_APP_SECRET, WA_GRAPH_VERSION (default v25.0),
  WA_CONTACTS="919800000000=SUP-GUPTA;919700000000=owner"   (which phone is which supplier, or the owner)
  WA_API_BASE (default https://graph.facebook.com; tests point it at a local fake)
Twilio instead (WA_PROVIDER=twilio): TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM (the sandbox
  number, e.g. +14155238886), WA_PUBLIC_URL (the tunnel's https address: Twilio signs that exact URL),
  TWILIO_API_BASE (default https://api.twilio.com). Both providers feed the same case logic below.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import hmac
import io
import json
import os
import base64
import queue
import urllib.parse
import re
import threading
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "cases"
RUNS = ROOT / "runs"
BUYER = "Sharma Kirana Stores"
OPEN_STATES = ("collecting", "checking", "waiting_supplier", "ready")
SLOT_HI = {"agreement": "सौदे का वॉइस नोट या मैसेज", "challan": "डिलीवरी चालान की फोटो", "invoice": "बिल (PDF)"}
GOT_HI = {"agreement": "मिल गया", "challan": "मिल गई", "invoice": "मिल गया"}  # फोटो is feminine
SLOT_TA = {"agreement": "ஒப்பந்த வாய்ஸ் நோட் அல்லது மெசேஜ்", "challan": "டெலிவரி சலான் போட்டோ", "invoice": "பில் (PDF)"}
SLOT_EN = {"agreement": "the deal (voice note or text)", "challan": "the delivery challan photo", "invoice": "the bill PDF"}
AUDIO_EXT = {"audio/ogg": "ogg", "audio/opus": "ogg", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/aac": "m4a",
             "audio/x-m4a": "m4a", "audio/wav": "wav", "audio/x-wav": "wav"}
_lock = threading.RLock()
_inbox: "queue.Queue[dict]" = queue.Queue()
_seen: set[str] = set()


# ---------------------------------------------------------------- settings
def cfg() -> dict:
    vals = {k: v for k, v in dotenv_values(ROOT / "whatsapp.env").items() if v is not None}
    vals.update({k: v for k, v in os.environ.items() if k.startswith(("WA_", "TWILIO_"))})
    vals.setdefault("WA_GRAPH_VERSION", "v25.0")
    vals.setdefault("WA_API_BASE", "https://graph.facebook.com")
    vals.setdefault("TWILIO_API_BASE", "https://api.twilio.com")
    vals.setdefault("WA_PROVIDER", "meta")
    return vals


def provider() -> str:
    return (cfg().get("WA_PROVIDER") or "meta").strip().lower()


def configured() -> bool:
    c = cfg()
    if provider() == "twilio":
        return all(c.get(k) for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM", "WA_PUBLIC_URL"))
    return all(c.get(k) for k in ("WA_TOKEN", "WA_PHONE_NUMBER_ID", "WA_VERIFY_TOKEN"))


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def contacts() -> dict[str, str]:
    out = {}
    for part in (cfg().get("WA_CONTACTS") or "").split(";"):
        if "=" in part:
            phone, who = part.split("=", 1)
            out[_digits(phone)] = who.strip()
    return out


def owner_phone() -> str | None:
    return next((p for p, who in contacts().items() if who == "owner"), None)


def supplier_phone(supplier_id: str) -> str | None:
    return next((p for p, who in contacts().items() if who == supplier_id), None)


def _suppliers() -> dict[str, dict]:
    with open(ROOT / "data" / "seed" / "suppliers.csv", encoding="utf-8") as fh:
        return {r["supplier_id"]: r for r in csv.DictReader(fh)}


_clock = lambda: dt.datetime.now()  # noqa: E731  tests replace this to simulate silence


def _now() -> str:
    return _clock().isoformat(timespec="seconds")


# WhatsApp allows free text only within 24 hours of the person's last message. The hint uses 23 h 50 min, a
# 10-minute margin for clock skew and slow delivery.
WINDOW_HINT = dt.timedelta(hours=23, minutes=50)
LATE_KINDS = ("final", "final_en", "notify")  # message kinds that can arrive after the window has closed
META_LATE_CODE = 131047
TWILIO_LATE_CODE = 63016


def _at(value) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _last_inbound(role: str, supplier_id: str | None = None) -> dt.datetime | None:
    """Time of the newest incoming message from this role, found in Billkul's own logs. A supplier is looked up
    across every case of that supplier; the owner across every case and the unmatched log. None when none is found."""
    msgs: list[dict] = []
    for case in wa_cases():
        try:
            st = _state(case)
        except (OSError, ValueError):
            continue
        if role == "supplier" and st.get("supplier_id") != supplier_id:
            continue
        msgs.extend(m for m in st.get("messages", []) if isinstance(m, dict))
    if role == "owner":
        log = RUNS / "wa_unmatched.jsonl"
        if log.exists():
            for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    msgs.append(rec)
    times = [t for m in msgs if m.get("dir") == "in" and m.get("from") == role and (t := _at(m.get("at")))]
    return max(times) if times else None


def _window_closed_hint(role: str, supplier_id: str | None = None) -> bool:
    """True only when the contact's last incoming message is older than 23 h 50 min. No message found: False,
    so the hint never blocks a send on its own."""
    last = _last_inbound(role, supplier_id)
    return last is not None and _clock() - last > WINDOW_HINT


def _is_late_refusal(errors) -> bool:
    """Meta sends a list of {code, ...}; Twilio sends the ErrorCode as a string."""
    if provider() == "twilio":
        return str(errors).strip() == str(TWILIO_LATE_CODE)
    if isinstance(errors, list):
        return any(isinstance(e, dict) and str(e.get("code")) == str(META_LATE_CODE) for e in errors)
    return False


# ---------------------------------------------------------------- Graph API
def _graph(method: str, path: str, body: dict | None = None, raw_url: str | None = None) -> tuple[bytes, str]:
    c = cfg()
    url = raw_url or f"{c['WA_API_BASE'].rstrip('/')}/{c['WA_GRAPH_VERSION']}/{path.lstrip('/')}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {c['WA_TOKEN']}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", "")


def _twilio(method: str, url: str, form: dict | None = None) -> tuple[bytes, str]:
    """Twilio REST call with basic auth. The auth header is not forwarded on redirects (media files redirect
    to a signed storage URL that rejects a second auth method)."""
    c = cfg()
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    tok = base64.b64encode(f"{c['TWILIO_ACCOUNT_SID']}:{c['TWILIO_AUTH_TOKEN']}".encode()).decode()
    req.add_unredirected_header("Authorization", f"Basic {tok}")
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", "")


def download_media(media_id: str) -> tuple[bytes, str]:
    """Meta: media id -> URL (valid 5 minutes) -> bytes, both with the token. Twilio: the id is the media URL."""
    if provider() == "twilio":
        data, ctype = _twilio("GET", media_id)
        return data, (ctype or "").split(";")[0].strip().lower()
    meta = json.loads(_graph("GET", f"{media_id}?phone_number_id={cfg()['WA_PHONE_NUMBER_ID']}")[0])
    data, ctype = _graph("GET", "", raw_url=meta["url"])
    return data, (meta.get("mime_type") or ctype or "").split(";")[0].strip().lower()


def _ack_en(got: str, missing: list) -> str:
    """The English copy of a supplier receipt, sent as its own message right after the Hindi or Tamil one (4 Dec 2026)."""
    return (f"Thanks, {SLOT_EN[got]} received. " +
            (f"Still to come: {', '.join(SLOT_EN[m] for m in missing)}." if missing else "All papers received. We will check the bill and reply."))


def send_text(to: str, text: str, case: Path | None, kind: str, guard_context: str | None = None) -> dict:
    """Send one text. guard_context=None means the caller already ran the guard on this exact text."""
    rec = {"dir": "out", "at": _now(), "to": "owner" if to == owner_phone() else "supplier", "kind": kind, "text": text}
    if guard_context is not None:
        from .reply import guard
        g = guard(text, guard_context)
        rec["guard"] = g["verdict"]
        if not g["ok"]:
            rec.update(status="blocked_by_guard")
            _log(case, rec)
            return rec
    try:
        c = cfg()
        if provider() == "twilio":
            form = {"From": f"whatsapp:+{_digits(c['TWILIO_WHATSAPP_FROM'])}", "To": f"whatsapp:+{to}", "Body": text,
                    "StatusCallback": c["WA_PUBLIC_URL"].rstrip("/") + "/webhook"}
            url = f"{c['TWILIO_API_BASE'].rstrip('/')}/2010-04-01/Accounts/{c['TWILIO_ACCOUNT_SID']}/Messages.json"
            resp = json.loads(_twilio("POST", url, form)[0])
            rec.update(status="sent", id=resp.get("sid"))
        else:
            body = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}}
            resp = json.loads(_graph("POST", f"{c['WA_PHONE_NUMBER_ID']}/messages", body)[0])
            rec.update(status="sent", id=(resp.get("messages") or [{}])[0].get("id"))
    except urllib.error.HTTPError as e:
        raw = e.read()
        late = _late_in_body(raw)
        rec.update(status="window_closed" if late else "send_failed",
                   error=f"HTTP {e.code}: {raw[:300].decode('utf-8', 'replace')}")
    except Exception as e:  # noqa: BLE001
        rec.update(status="send_failed", error=f"{type(e).__name__}: {str(e)[:200]}")
    _log(case, rec)
    return rec


def _late_in_body(raw: bytes) -> bool:
    """True when an error body is Meta 131047 ({"error": {"code": ...}}) or Twilio 63016 ({"code": ...})."""
    try:
        body = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(body, dict):
        return False
    if provider() == "twilio":
        return str(body.get("code")) == str(TWILIO_LATE_CODE)
    err = body.get("error")
    return isinstance(err, dict) and str(err.get("code")) == str(META_LATE_CODE)


# ---------------------------------------------------------------- templates (for a message sent after the window closed)
def _lang(code: str | None) -> str:
    return code if code in ("hi", "ta", "en") else "hi"


def _rs(value: float) -> str:
    """'Rs 2,550' for a whole amount, 'Rs 2,550.40' otherwise. Formatted by code, never by a model."""
    v = round(float(value or 0), 2)
    return f"Rs {v:,.0f}" if v == int(v) else f"Rs {v:,.2f}"


def _template_cfg(kind: str, lang: str) -> dict | None:
    """The template to use, or None when none is set for this provider. kind is 'bill_update' (to the supplier,
    in hi, ta or en) or 'owner_update' (to the owner, English)."""
    c = cfg()
    if kind == "owner_update":
        lang = "en"
    up = lang.upper()
    if provider() == "twilio":
        sid = (c.get(f"WA_TEMPLATE_BILL_UPDATE_SID_{up}") if kind == "bill_update" else c.get("WA_TEMPLATE_OWNER_UPDATE_SID"))
        return {"name": sid.strip(), "sid": sid.strip(), "language": lang} if sid and sid.strip() else None
    name = ((c.get(f"WA_TEMPLATE_BILL_UPDATE_{up}") or c.get("WA_TEMPLATE_BILL_UPDATE")) if kind == "bill_update"
            else c.get("WA_TEMPLATE_OWNER_UPDATE"))
    return {"name": name.strip(), "language": lang} if name and name.strip() else None


def send_template(to: str, kind: str, lang: str, params: list[str], case: Path | None, rec_kind: str) -> dict:
    """Send one approved template with three body parameters, logged as its own message (rec_kind 'final_template'
    or 'notify_template'). With no template configured nothing is sent: status window_closed_no_template."""
    rec = {"dir": "out", "at": _now(), "to": "owner" if to == owner_phone() else "supplier", "kind": rec_kind,
           "params": params}
    t = _template_cfg(kind, lang)
    if not t:
        rec.update(status="window_closed_no_template", note="the 24-hour window is closed and no template is set up; nothing was sent")
        _log(case, rec)
        return rec
    rec.update(template=t["name"], language=t["language"])
    try:
        c = cfg()
        if provider() == "twilio":
            form = {"From": f"whatsapp:+{_digits(c['TWILIO_WHATSAPP_FROM'])}", "To": f"whatsapp:+{to}", "ContentSid": t["sid"],
                    "ContentVariables": json.dumps({str(i + 1): p for i, p in enumerate(params)}, ensure_ascii=False),
                    "StatusCallback": c["WA_PUBLIC_URL"].rstrip("/") + "/webhook"}
            url = f"{c['TWILIO_API_BASE'].rstrip('/')}/2010-04-01/Accounts/{c['TWILIO_ACCOUNT_SID']}/Messages.json"
            resp = json.loads(_twilio("POST", url, form)[0])
            rec.update(status="sent", id=resp.get("sid"))
        else:
            body = {"messaging_product": "whatsapp", "to": to, "type": "template",
                    "template": {"name": t["name"], "language": {"code": t["language"]},
                                 "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]}}
            resp = json.loads(_graph("POST", f"{c['WA_PHONE_NUMBER_ID']}/messages", body)[0])
            rec.update(status="sent", id=(resp.get("messages") or [{}])[0].get("id"))
    except urllib.error.HTTPError as e:
        rec.update(status="send_failed", error=f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}")
    except Exception as e:  # noqa: BLE001
        rec.update(status="send_failed", error=f"{type(e).__name__}: {str(e)[:200]}")
    _log(case, rec)
    return rec


def _status_words(d: dict) -> str:
    """The short status for the owner template: 'hold Rs X', 'pay Rs X' or 'question open'."""
    pv = d["payment_voucher"]
    if d["status"] == "pay":
        return f"pay {_rs(pv['amount'])}"
    if d["status"] == "hold_and_claim":
        return f"hold {_rs(pv['withheld'])}"
    return "question open"


def _bill_params(d: dict) -> list[str]:
    """Bill-update template parameters: bill number, amount to pay, amount held."""
    pv = d["payment_voucher"]
    return [_bill_no(d), _rs(pv["amount"]), _rs(pv.get("withheld") or 0)]


def _bill_no(d: dict) -> str:
    """The bill number, or '-' when the bill has none (never the word None)."""
    no = (d.get("invoice") or {}).get("no")
    return str(no).strip() if no not in (None, "") and str(no).strip() else "-"


def _case_decision(case: Path) -> dict | None:
    try:
        return json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))["decision"]
    except (OSError, ValueError, KeyError):
        return None


def _queue_add(case: Path, phone: str, role: str, texts: list[tuple[str, str]]) -> None:
    """Keep the full texts in the case's queue until the contact writes again. A text already waiting is not
    added twice. A Hindi or Tamil text goes in front of a waiting English copy."""
    with _lock:
        st = _state(case)
        q = st.setdefault("queue", [])
        for text, kind in texts:
            if any(e["kind"] == kind and e["text"] == text and e["status"] == "waiting" for e in q):
                continue
            entry = {"to": phone, "role": role, "kind": kind, "text": text, "at": _now(), "status": "waiting"}
            at = next((i for i, e in enumerate(q) if kind == "final" and e["kind"] == "final_en" and e["status"] == "waiting"), len(q))
            q.insert(at, entry)
        _save(case, st)


def _late_path(phone: str, role: str, case: Path, texts: list[tuple[str, str]],
               template: tuple[str, str, list[str]] | None) -> dict:
    """Queue the full texts and send the template that says a message is waiting. With template None (the case has
    no decision to fill it from) the texts are only queued and no template is sent."""
    _queue_add(case, phone, role, texts)
    if template is None:
        return {"status": "window_closed_no_template", "at": _now(), "queued": len(texts),
                "note": "the 24-hour window is closed and there is nothing to fill a template with; the message waits"}
    tkind, lang, params = template
    rec = send_template(phone, tkind, lang, params, case, "notify_template" if texts[0][1] == "notify" else "final_template")
    status = "template_sent" if rec["status"] == "sent" else rec["status"]
    return {"status": status, "at": rec["at"], "id": rec.get("id"), "note": rec.get("note"), "error": rec.get("error"),
            "queued": len(texts), "template": rec.get("template")}


def send_or_queue(phone: str, role: str, supplier_id: str | None, texts: list[tuple[str, str]], case: Path,
                  template: tuple[str, str, list[str]] | None, guard_context: str | None = None) -> dict:
    """Send the texts as free text, or take the late path (queue + template) when the window is known or found to
    be closed. texts: [(text, kind), ...], the English copy last; it goes out only after the first text was sent.
    Inside the window this sends exactly what it always did, and returns the first text's record. When guard_context is
    given, the first text is guarded before it is sent or queued, so a queued text has passed the guard too."""
    closed = _window_closed_hint(role, supplier_id)
    if closed and guard_context is not None:
        from .reply import guard
        g = guard(texts[0][0], guard_context)
        if not g["ok"]:
            rec = {"dir": "out", "at": _now(), "to": role, "kind": texts[0][1], "text": texts[0][0], "guard": g["verdict"],
                   "status": "blocked_by_guard"}
            _log(case, rec)
            return rec
    if not closed:
        first = send_text(phone, texts[0][0], case, texts[0][1], guard_context)
        if first["status"] != "window_closed":
            if first["status"] == "sent":
                for text, kind in texts[1:]:
                    send_text(phone, text, case, kind)
            return first
    return _late_path(phone, role, case, texts, template)


def _late_fallback(case: Path, m: dict) -> None:
    """A message that a status webhook reported as refused (window closed): queue its text and send the template.
    Called after the lock is released; each message is handled once (fallback_done is set by _status_update)."""
    with _lock:
        st = _state(case)
        kind, text = m.get("kind"), m.get("text")
        role = "owner" if m.get("to") == "owner" else "supplier"
        phone = owner_phone() if role == "owner" else supplier_phone(st.get("supplier_id", ""))
        if not phone or kind not in LATE_KINDS:
            return
        if text:
            _queue_add(case, phone, role, [(text, kind)])
        d = _case_decision(case)
        if role == "owner":
            send_template(phone, "owner_update", "en", _owner_params(case, d, _status_words(d) if d else "question open"),
                          case, "notify_template")
            return
        # one bill-update template per approval: skip it when a final_template already follows the last final
        msgs = st.get("messages", [])
        last_final = max((i for i, x in enumerate(msgs) if x.get("kind") == "final"), default=-1)
        if any(x.get("kind") == "final_template" for x in msgs[last_final + 1:]) or not d:
            return
        lang = _lang(_suppliers().get(st.get("supplier_id"), {}).get("language"))
        send_template(phone, "bill_update", lang, _bill_params(d), case, "final_template")


def _owner_params(case: Path, d: dict | None, words: str) -> list[str]:
    """Owner-update template parameters: supplier name, bill number, short status."""
    sup = _suppliers().get(_state(case).get("supplier_id"), {})
    return [((d or {}).get("supplier") or {}).get("name") or sup.get("name", ""), _bill_no(d) if d else "-", words]


def notify_owner(case: Path, text: str, status_words: str) -> dict | None:
    """Tell the shop owner something about a bill. Inside the window it is the free text, as always; when the owner's
    window is closed it is queued for the owner's next message and the owner-update template goes out instead
    (supplier name, bill number, status_words: 'hold Rs X', 'pay Rs X' or 'question open'). None without an owner number."""
    op = owner_phone()
    if not op:
        return None
    template = ("owner_update", "en", _owner_params(case, _case_decision(case), status_words))
    return send_or_queue(op, "owner", None, [(text, "notify")], case, template, "Message to the shop owner on WhatsApp.")


def _flush_queue(phone: str) -> None:
    """Send the texts waiting for this contact, oldest case first and in queue order (Hindi or Tamil, then English),
    as free text. Each text goes out once: its entry changes from 'waiting' under the lock. A final text whose
    approval was withdrawn is dropped. A refused or failed send keeps the text waiting and stops this contact's flush,
    so the order is kept. Called from handle, which runs on the single worker thread."""
    with _lock:
        for case in wa_cases():
            while True:
                st = _state(case)
                i = next((k for k, e in enumerate(st.get("queue", [])) if e.get("status") == "waiting"
                          and _digits(e.get("to", "")) == phone), None)
                if i is None:
                    break
                e = st["queue"][i]
                if e["kind"] in ("final", "final_en") and not (case / "out" / "approval.json").exists():
                    e.update(status="dropped", note="approval withdrawn", dropped_at=_now())
                    _save(case, st)
                    continue
                rec = send_text(phone, e["text"], case, e["kind"])
                st = _state(case)  # send_text logged the message; work on the fresh copy
                e = st["queue"][i]
                if rec["status"] == "sent":
                    e.update(status="sent_from_queue", sent_at=rec["at"])
                    for m in reversed(st["messages"]):
                        if m.get("kind") == e["kind"] and m.get("id") == rec.get("id") and m.get("at") == rec["at"]:
                            m["status"] = "sent_from_queue"
                            break
                    _save(case, st)
                    continue
                e.update(last_refusal=rec["at"], last_refusal_status=rec["status"])
                _save(case, st)
                return


# ---------------------------------------------------------------- case state (cases/<id>/wa.json)
def _state(case: Path) -> dict:
    f = case / "wa.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _save(case: Path, st: dict) -> None:
    from .pipeline import write_json
    write_json(case / "wa.json", st)


def _log(case: Path | None, rec: dict) -> None:
    with _lock:
        if case is None:
            RUNS.mkdir(exist_ok=True)
            with (RUNS / "wa_unmatched.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return
        st = _state(case)
        st.setdefault("messages", []).append(rec)
        _save(case, st)


def _set(case: Path, **kw) -> dict:
    with _lock:
        st = _state(case)
        st.update(kw)
        _save(case, st)
        return st


def wa_cases() -> list[Path]:
    return sorted((p for p in CASES.glob("wa_*") if (p / "wa.json").exists()), key=lambda p: _state(p).get("created", ""))


def _open_case(supplier_id: str) -> Path | None:
    for p in reversed(wa_cases()):
        st = _state(p)
        if st.get("supplier_id") == supplier_id and st.get("state") in OPEN_STATES:
            return p
    return None


def _latest_case(supplier_id: str | None = None) -> Path | None:
    cases = [p for p in wa_cases() if supplier_id is None or _state(p).get("supplier_id") == supplier_id]
    return cases[-1] if cases else None


def _minutes_since_last(case: Path) -> float:
    st = _state(case)
    at = (st.get("messages") or [{}])[-1].get("at") or st.get("created")
    try:
        return (dt.datetime.now() - dt.datetime.fromisoformat(at)).total_seconds() / 60
    except (TypeError, ValueError):
        return 1e9


CHATTER_MINUTES = 120  # a text or voice note this soon after a checked bill is conversation, not a new deal


def _new_case(supplier_id: str) -> Path:
    slug = supplier_id.lower().replace("sup-", "")
    case = CASES / f"wa_{slug}_{dt.datetime.now():%Y%m%d_%H%M%S}"
    case.mkdir(parents=True)
    (case / "meta.yaml").write_text(yaml.safe_dump({"supplier_id": supplier_id, "buyer": BUYER, "source": "whatsapp"}), encoding="utf-8")
    _save(case, {"supplier_id": supplier_id, "created": _now(), "state": "collecting", "messages": [], "asked": {}})
    return case


def slots(case: Path) -> dict[str, str | None]:
    from .pipeline import INPUTS, _find
    return {k: (p.name if (p := _find(case, v)) else None) for k, v in INPUTS.items()}


# ---------------------------------------------------------------- incoming
def _slot_for(msg: dict) -> tuple[str, str] | None:
    """(slot, file extension) for a media message, or None."""
    t = msg["type"]
    media = msg.get(t) or {}
    mime = (media.get("mime_type") or "").split(";")[0].strip().lower()
    if t == "audio" or mime.startswith("audio/"):
        return "agreement", AUDIO_EXT.get(mime, "ogg")
    if t == "image" or mime.startswith("image/"):
        return "challan", "png" if mime in ("image/png", "image/webp") else "jpg"
    if t == "document" and (mime == "application/pdf" or (media.get("filename") or "").lower().endswith(".pdf")):
        return "invoice", "pdf"
    return None


def _save_media(case: Path, msg: dict, name: str) -> Path:
    data, mime = download_media(msg[msg["type"]]["id"])
    if mime == "image/webp":
        from PIL import Image
        buf = io.BytesIO()
        Image.open(io.BytesIO(data)).save(buf, "PNG")
        data = buf.getvalue()
    path = case / name
    path.write_bytes(data)
    return path


def _supplier_for_owner(msg: dict) -> str | None:
    """Owner forwards a paper: the caption names the supplier, else the supplier of the latest open case."""
    caption = ((msg.get(msg["type"]) or {}).get("caption") or (msg.get("text") or {}).get("body") or "").casefold()
    for sid, s in _suppliers().items():
        names = [s["name"].casefold(), s["name_hi"]] + [a.casefold() for a in s["aliases"].split("|")]
        if caption and any(n and n in caption for n in names):
            return sid
    cases = [p for p in wa_cases() if _state(p).get("state") in OPEN_STATES]
    return _state(cases[-1])["supplier_id"] if cases else None


def _capture(sender: str, msg: dict, entry: dict) -> None:
    """Test-recording mode (WA_CAPTURE_DIR set): a voice note from a known number is saved, numbered in arrival
    order, through the same Meta download path as a live deal. No bill is opened. Used to record voice set D."""
    folder = Path(cfg()["WA_CAPTURE_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    from .readers import sniff_audio
    with _lock:
        log = folder / "arrivals.jsonl"
        n = (sum(1 for _ in log.open(encoding="utf-8")) if log.exists() else 0) + 1
        try:
            data, mime = download_media(msg["audio"]["id"])
        except Exception as e:  # noqa: BLE001
            _log(None, {**entry, "note": f"capture download failed: {type(e).__name__}"})
            return
        # fix (3 Dec 2026): voice set E arrived as audio/aac but was saved as .ogg; name the file by what it is
        name = f"{n:02d}.{sniff_audio(data) or 'ogg'}"
        (folder / name).write_bytes(data)
        with (folder / "arrivals.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"n": n, "file": name, "wa_id": msg.get("id"), "at": entry["at"], "mime": mime,
                                 "bytes": len(data)}) + "\n")
    send_text(sender, f"Billkul test mode: recording {n} saved.", None, "ack", "Reply to the developer recording a test set.")


def handle(msg: dict) -> None:
    sender = _digits(msg.get("from", ""))
    who = contacts().get(sender)
    entry = {"dir": "in", "at": _now(), "wa_id": msg.get("id"), "type": msg.get("type"),
             "from": "owner" if who == "owner" else ("supplier" if who else "unknown")}
    if not who:
        _log(None, {**entry, "note": "number not in WA_CONTACTS; ignored"})
        return
    _flush_queue(sender)  # texts that waited for this contact go out first (24-hour window), then the message is handled
    if cfg().get("WA_CAPTURE_DIR") and msg.get("type") == "audio":
        return _capture(sender, msg, entry)
    if who == "owner" and msg.get("type") == "text":  # "ok", "thanks": never a new bill; keep it in the latest log
        _log(_latest_case(), {**entry, "text": (msg.get("text") or {}).get("body", ""), "note": "owner text, kept in the log"})
        return
    supplier_id = _supplier_for_owner(msg) if who == "owner" else who
    if not supplier_id:
        send_text(sender, "Billkul: which supplier is this for? Send it again with the supplier's name in the caption.",
                  None, "ack", "Reply to the shop owner on WhatsApp.")
        return
    case = _open_case(supplier_id)
    st = _state(case) if case else {}

    # a reply to a question we asked the supplier
    if case and who != "owner" and st.get("state") == "waiting_supplier" and msg["type"] in ("text", "audio"):
        return _answer_from_supplier(case, msg, entry)
    # a reply to the read-back of a voice deal; checked before a text could be taken as another line of a chat deal
    if case and who != "owner" and st.get("state") == "collecting" and _readback_open(st) and msg["type"] in ("text", "audio"):
        return _readback_answer(case, msg, entry)

    recent = _latest_case(supplier_id)
    # fix (4 Dec 2026): a voice note after a checked bill was logged as chatter with no reply, so a new voice deal
    # within two hours went unanswered. A voice note now starts a new bill; only a text is taken as conversation.
    if (msg["type"] == "text" and who != "owner" and (case is None or st.get("state") != "collecting")
            and recent and _state(recent).get("state") not in ("collecting", "closed") and _minutes_since_last(recent) < CHATTER_MINUTES):
        _log(recent, {**entry, "text": (msg.get("text") or {}).get("body"),
                      "note": "came after the bill was checked; kept in the log, no new bill"})
        return

    slot = _slot_for(msg) if msg["type"] != "text" else ("agreement", "txt")
    if not slot:
        _log(case, {**entry, "note": "not a voice note, text, photo or PDF; kept in the log only"})
        return
    name, ext = slot
    if case is None or st.get("state") != "collecting" or (slots(case)[name] and name != "agreement"):
        case = _new_case(supplier_id)
    if name == "agreement" and ext == "txt":
        sup = _suppliers()[supplier_id]
        sender_name = "Owner" if who == "owner" else sup["name"]
        line = f"{dt.datetime.now():%d/%m/%Y, %H:%M} - {sender_name}: {(msg.get('text') or {}).get('body', '').strip()}\n"
        with (case / "agreement.txt").open("a", encoding="utf-8") as fh:
            fh.write(line)
        _log(case, {**entry, "text": line.strip(), "file": "agreement.txt"})
    else:
        if name == "agreement" and slots(case)["agreement"] and not slots(case)["agreement"].endswith(".txt"):
            _log(case, {**entry, "note": "a second voice note; the first one is used"})
            return
        try:
            path = _save_media(case, msg, f"{name}.{ext}")
        except Exception as e:  # noqa: BLE001  e.g. Twilio's free trial keeps media in another account (HTTP 401/403)
            _log(case, {**entry, "status": "download_failed",
                        "note": f"could not download {SLOT_EN[name]}: {type(e).__name__} {getattr(e, 'code', '')}".strip()})
            return
        _log(case, {**entry, "file": path.name, "caption": (msg.get(msg["type"]) or {}).get("caption")})
        from . import reply, warm
        warm.warm(warm.PAPER_MODELS + [reply.MT_FALLBACK], "paper arrived")
    _after_paper(case, sender, who == "owner", name)


def _after_paper(case: Path, sender: str, from_owner: bool, got: str) -> None:
    have = slots(case)
    missing = [k for k, v in have.items() if not v]
    sup = _suppliers()[_state(case)["supplier_id"]]
    if from_owner:
        text = (f"Billkul: got {SLOT_EN[got]} for {sup['name']}. " +
                (f"Still waiting for {', '.join(SLOT_EN[m] for m in missing)}." if missing else "All three papers are in. Checking the bill now."))
        send_text(sender, text, case, "ack", "Reply to the shop owner on WhatsApp.")
    elif (sup.get("language") or "hi") == "ta":  # a Tamil-speaking supplier (added 3 Dec 2026)
        text = (f"நன்றி, {SLOT_TA[got]} கிடைத்தது. " +
                (f"இன்னும் வர வேண்டியவை: {', '.join(SLOT_TA[m] for m in missing)}." if missing else
                 "எல்லா ஆவணங்களும் கிடைத்தன. பில்லைச் சரிபார்த்து பதில் அனுப்புகிறோம்."))
        send_text(sender, text, case, "ack", "Reply to our supplier on WhatsApp.")
        send_text(sender, _ack_en(got, missing), case, "ack_en", "Reply to our supplier on WhatsApp.")
    else:
        text = (f"धन्यवाद, {SLOT_HI[got]} {GOT_HI[got]}। " +
                (f"अभी बाकी: {', '.join(SLOT_HI[m] for m in missing)}।" if missing else "सब कागज़ मिल गए। हम बिल जाँच कर जवाब देंगे।"))
        send_text(sender, text, case, "ack", "Reply to our supplier on WhatsApp.")
        send_text(sender, _ack_en(got, missing), case, "ack_en", "Reply to our supplier on WhatsApp.")
    if not missing:
        with _lock:  # an unanswered read-back expires: a later reply goes to the bill's own questions
            st = _state(case)
            if st.get("readback") and not st["readback"].get("result"):
                st["readback"]["expired"] = True
            st["state"] = "checking"
            _save(case, st)
        threading.Thread(target=_run_case, args=(case,), daemon=True).start()
    # read-back's template is Hindi, so it goes only to Hindi-speaking suppliers
    elif got == "agreement" and readback_on() and (sup.get("language") or "hi") == "hi" and not str(have["agreement"]).endswith(".txt"):
        threading.Thread(target=_send_readback, args=(case,), daemon=True).start()


# ---------------------------------------------------------------- read-back of a voice deal (WA_READBACK=1)
def readback_on() -> bool:
    return cfg().get("WA_READBACK") == "1"


def _readback_open(st: dict) -> bool:
    rb = st.get("readback") or {}
    return rb.get("status") == "sent" and not rb.get("result") and not rb.get("expired")


def _send_readback(case: Path) -> None:
    """Read the voice deal now (same reader and extractor as the pipeline) and read the terms back to the supplier.
    Not sent if the other papers arrived meanwhile: then the bill's own checks take over."""
    from . import readback
    from .extract import extract_agreement
    from .readers import read_voice
    from .reply import guard
    st = _state(case)
    sid = st["supplier_id"]
    try:
        rd = read_voice(case / slots(case)["agreement"])
        rb = readback.compose(extract_agreement(rd, _suppliers()[sid]["name"]))
    except Exception as e:  # noqa: BLE001
        _log(case, {"dir": "out", "at": _now(), "kind": "readback", "status": "not_sent", "note": f"could not read the voice note: {type(e).__name__}"})
        return
    phone = supplier_phone(sid)
    if not rb or not phone:
        _log(case, {"dir": "out", "at": _now(), "kind": "readback", "status": "not_sent",
                    "note": "read-back is only for a voice deal with one item" if not rb else "no WhatsApp number for this supplier"})
        return
    g = guard(rb["text_hi"], "Read the deal terms back to our supplier on WhatsApp and ask them to confirm.")  # outside the lock: it can be slow
    if not g["ok"]:
        _log(case, {"dir": "out", "at": _now(), "kind": "readback", "text": rb["text_hi"], "guard": g["verdict"], "status": "blocked_by_guard"})
        return
    with _lock:
        if _state(case).get("state") != "collecting":
            _log(case, {"dir": "out", "at": _now(), "kind": "readback", "status": "not_sent", "note": "the other papers arrived first"})
            return
        rec = send_text(phone, rb["text_hi"], case, "readback")  # guard already passed on this exact text
        st = _state(case)
        st["readback"] = {"at": rec["at"], "status": rec["status"], "guard": g["verdict"], "heard": rd["text"], **rb}
        _save(case, st)


def _readback_answer(case: Path, msg: dict, entry: dict) -> None:
    from . import readback
    from .readers import read_voice
    if msg["type"] == "audio":
        ext = AUDIO_EXT.get((msg["audio"].get("mime_type") or "").split(";")[0].strip().lower(), "ogg")
        n = sum(1 for f in case.glob("reply_rb_*"))
        path = _save_media(case, msg, f"reply_rb_{n + 1}.{ext}")
        rd = read_voice(path)
        text = f"{rd['text']}\n{rd.get('text_roman', '')}"
        _log(case, {**entry, "file": path.name, "text": rd["text"], "text_roman": rd.get("text_roman"), "note": "reply to the read-back"})
    else:
        text = (msg.get("text") or {}).get("body", "")
        _log(case, {**entry, "text": text, "note": "reply to the read-back"})
    with _lock:
        st = _state(case)
        res = readback.interpret(st["readback"], readback.parse_reply(text))
        st["readback"].setdefault("replies", []).append({"at": _now(), "text": text, **res})
        tries = len(st["readback"]["replies"])
        if res["status"] != "unclear" or tries >= 2:
            st["readback"]["result"] = res
        _save(case, st)
    sender = _digits(msg["from"])
    if res["status"] == "confirmed":
        send_text(sender, "धन्यवाद, सौदा नोट कर लिया।", case, "ack", "Reply to our supplier on WhatsApp.")
    elif res["status"] in ("disputed", "partly_confirmed"):
        send_text(sender, "धन्यवाद, आपका जवाब नोट कर लिया। दुकानदार इसे देखकर तय करेंगे।", case, "ack", "Reply to our supplier on WhatsApp.")
        says = ", ".join(f"Rs {v:g}" for v in res["supplier_says"]) or "no"
        notify_owner(case, f"Billkul: {_suppliers()[st['supplier_id']]['name']} replied to the read-back of the deal: {says}. "
                           f"Not used on its own; you decide when the bill is checked.", "question open")
    elif tries < 2:
        send_text(sender, "माफ़ कीजिए, जवाब साफ़ नहीं हुआ। सही है तो 'हाँ' लिखें, नहीं तो सही संख्या लिखें।", case, "ack",
                  "Reply to our supplier on WhatsApp.")


def _apply_readback(case: Path, r: dict) -> dict:
    """After the bill is checked: what the supplier confirmed in the read-back answers the bill's open questions,
    but only values the voice note supports (readback.gate). Goes through answers.json + redecide, like any answer."""
    from . import readback
    from .pipeline import redecide
    st = _state(case)
    res = (st.get("readback") or {}).get("result")
    if not res:
        return r
    transcript = ((r.get("reads") or {}).get("agreement") or {}).get("text", "")
    new = readback.gate(r, res, transcript)
    if not new:
        return r
    ans_f = case / "out" / "answers.json"
    answers = json.loads(ans_f.read_text(encoding="utf-8")) if ans_f.exists() else {}
    answers.update(new)
    with _lock:
        st = _state(case)
        st["readback"]["applied"] = new
        _save(case, st)
    return redecide(case, answers)


def _status_line(d: dict) -> str:
    pv = d["payment_voucher"]
    if d["status"] == "pay":
        return f"Pay Rs {pv['amount']:,.2f}."
    if d["status"] == "hold_and_claim":
        return f"Hold Rs {pv['withheld']:,.2f}, pay Rs {pv['amount']:,.2f}."
    sup_q = [q for q in d["questions"] if q.get("audience") == "supplier"]
    return "Needs an answer from the supplier; asked on WhatsApp." if sup_q else "Needs your answer."


def _run_case(case: Path) -> None:
    from .pipeline import run
    try:
        r = run(case)
    except Exception as e:  # noqa: BLE001
        _set(case, state="error", error=f"{type(e).__name__}: {str(e)[:300]}")
        notify_owner(case, f"Billkul could not check the bill in {case.name}: {type(e).__name__}. Open the approval screen.",
                     "question open")
        traceback.print_exc()
        return
    r = _apply_readback(case, r)
    # fix (3 Dec 2026): ask first, then mark ready only if no question went out. Marking "ready" first left a moment
    # where the bill looked finished before the supplier's question was sent (the end-to-end test caught it).
    ask_supplier(case, r)
    if _state(case).get("state") != "waiting_supplier":
        _set(case, state="ready")
    d = r["decision"]
    notify_owner(case, f"Billkul: {d['supplier']['name']} bill {d['invoice']['no']} checked. {_status_line(d)} Open the approval screen to approve.",
                 _status_words(d))


def ask_supplier(case: Path, result: dict) -> None:
    """Send the supplier's open question in Hindi. Only if the reply passed every check (guard on English and
    Hindi, numbers kept, back-translation roles). A question commits no money, so it does not wait for approval."""
    d, rep = result["decision"], result.get("reply") or {}
    sup_qs = [q for q in d["questions"] if q.get("audience") == "supplier"]
    if d["status"] != "needs_answer" or not sup_qs:
        return
    q = sup_qs[0]
    st = _state(case)
    if q["id"] in st.get("asked", {}):
        return
    phone = supplier_phone(st["supplier_id"])
    if rep.get("status") != "waiting_for_approval" or not rep.get("text_hi") or not phone:
        why = "no WhatsApp number for this supplier" if not phone else "the Hindi question did not pass the checks"
        _log(case, {"dir": "out", "at": _now(), "kind": "question", "status": "not_sent", "note": why})
        return
    rec = send_text(phone, rep["text_hi"], case, "question")  # guarded inside build_reply
    if rec.get("status") == "sent" and rep.get("text_en"):
        send_text(phone, rep["text_en"], case, "question_en")  # the guarded English draft, as its own message
    with _lock:
        st = _state(case)
        st.setdefault("asked", {})[q["id"]] = {"at": rec["at"], "status": rec["status"], "text_hi": rep["text_hi"],
                                               "text_en": rep.get("text_en"), "kind": q["kind"], "options": q["options"]}
        st["state"] = "waiting_supplier" if rec["status"] == "sent" else "ready"
        _save(case, st)


def _parse_answer(q: dict, text: str) -> dict:
    """Code first (a number that is one of the options), the model only if that is not clear. The model must quote
    the reply; a quote that is not in the reply is thrown away."""
    from .extract import _llm_json, evidence_ok, numbers_in
    nums = numbers_in(text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", ""))
    if q["kind"] == "pick_rate":
        hits = [o for o in q["options"] if float(o) in nums]
        if len(hits) == 1:
            return {"value": hits[0], "method": "code", "quote": hits[0]}
        enum = q["options"] + ["unclear"]
    elif q["kind"] == "number":
        plausible = sorted(n for n in nums if 0 < n < 100000)
        if len(plausible) == 1:
            return {"value": f"{plausible[0]:g}", "method": "code", "quote": f"{plausible[0]:g}"}
        enum = None
    else:
        enum = (q["options"] or ["yes", "no"]) + ["unclear"]
    schema = {"type": "object", "additionalProperties": False, "required": ["answer", "quote"],
              "properties": {"answer": {"type": "string", **({"enum": enum} if enum else {})}, "quote": {"type": "string"}}}
    task = (f"A supplier replied on WhatsApp to this question: {q.get('text_en') or q.get('text', '')}\n"
            f"Which answer did the supplier give? " + (f"Choose one of {enum}." if enum else "Answer with the number only, or 'unclear'.") +
            " If the reply does not clearly give one answer, say 'unclear'. 'quote' = the exact words from the reply that give the answer.")
    out = _llm_json(task, text, schema, max_tokens=200)
    ans = str(out.get("answer", "unclear")).strip()
    if ans == "unclear" or not evidence_ok(out.get("quote", ""), text):
        return {"value": None, "method": "model", "quote": out.get("quote"), "model_answer": ans}
    if not enum:
        try:
            ans = f"{float(ans.replace(',', '')):g}"
        except ValueError:
            return {"value": None, "method": "model", "quote": out.get("quote"), "model_answer": ans}
    return {"value": ans, "method": "model", "quote": out.get("quote")}


def _answer_from_supplier(case: Path, msg: dict, entry: dict) -> None:
    from . import memory
    from .pipeline import redecide
    from .readers import read_voice
    st = _state(case)
    qid, q = next(((k, v) for k, v in st.get("asked", {}).items() if not v.get("answer")), (None, None))
    if not q:
        _log(case, {**entry, "note": "supplier message while no question is open"})
        return
    if msg["type"] == "audio":
        ext = AUDIO_EXT.get((msg["audio"].get("mime_type") or "").split(";")[0].strip().lower(), "ogg")
        n = sum(1 for f in case.glob("reply_*"))
        path = _save_media(case, msg, f"reply_{n + 1}.{ext}")
        rd = read_voice(path)
        text = f"{rd['text']}\n{rd.get('text_roman', '')}"
        _log(case, {**entry, "file": path.name, "text": rd["text"], "text_roman": rd.get("text_roman")})
    else:
        text = (msg.get("text") or {}).get("body", "")
        _log(case, {**entry, "text": text})
    parsed = _parse_answer({**q, "id": qid}, text)
    sender = _digits(msg["from"])
    with _lock:
        st = _state(case)
        st["asked"][qid].setdefault("replies", []).append({"at": _now(), "text": text, **parsed})
        if parsed["value"] is not None:
            st["asked"][qid]["answer"] = parsed["value"]
        _save(case, st)
    tamil = (_suppliers()[st["supplier_id"]].get("language") or "hi") == "ta"
    if parsed["value"] is None:
        if tamil:
            opts = " அல்லது ".join(q["options"]) if q.get("options") else ""
            send_text(sender, "மன்னிக்கவும், பதில் தெளிவாக இல்லை. " + (f"இவற்றில் ஒரு விலையை எழுதுங்கள்: {opts}." if opts else "விலையை எண்களில் மட்டும் எழுதுங்கள்."),
                      case, "ack", "Reply to our supplier on WhatsApp.")
            return
        opts = " या ".join(q["options"]) if q.get("options") else ""
        send_text(sender, "माफ़ कीजिए, जवाब साफ़ नहीं हुआ। " + (f"कृपया इनमें से एक रेट लिखें: {opts}।" if opts else "कृपया रेट सिर्फ़ अंकों में लिखें।"),
                  case, "ack", "Reply to our supplier on WhatsApp.")
        return
    if tamil:
        send_text(sender, f"நன்றி, விலை ₹{parsed['value']} குறித்துக்கொண்டோம்.", case, "ack", "Reply to our supplier on WhatsApp.")
    else:
        send_text(sender, f"धन्यवाद, रेट ₹{parsed['value']} नोट कर लिया।", case, "ack", "Reply to our supplier on WhatsApp.")
    send_text(sender, f"Thanks, rate ₹{parsed['value']} noted.", case, "ack_en", "Reply to our supplier on WhatsApp.")
    ans_f = case / "out" / "answers.json"
    answers = json.loads(ans_f.read_text(encoding="utf-8")) if ans_f.exists() else {}
    answers[qid] = parsed["value"]
    memory.withdraw(case)  # outside every _lock block: memory.LOCK may be held while on_approved takes _lock
    from . import reply, warm
    warm.warm([reply.MT_FALLBACK, reply.GUARD], "supplier answered")
    r = redecide(case, answers)  # in the worker thread, so the new message is ready before we ask or notify
    with _lock:  # the answered question is closed; ask_supplier below opens the next one if there is one
        st = _state(case)
        st["state"] = "checking"
        _save(case, st)
    ask_supplier(case, r)
    if _state(case).get("state") != "waiting_supplier":
        _set(case, state="ready")
    d = r["decision"]
    notify_owner(case, f"Billkul: {d['supplier']['name']} answered: Rs {parsed['value']}. Bill {d['invoice']['no']} checked again. {_status_line(d)} Open the approval screen to approve.",
                 _status_words(d))


def on_approved(case: Path, result: dict) -> dict | None:
    """Called by the approval screen after Approve. Sends the money message to the supplier (already guarded)."""
    st = _state(case)
    if not st:
        return None
    rep = result.get("reply") or {}
    phone = supplier_phone(st["supplier_id"])
    if not phone:
        return {"status": "not_sent", "note": "no WhatsApp number for this supplier"}
    if rep.get("status") != "waiting_for_approval" or not rep.get("text_hi"):
        rec = {"dir": "out", "at": _now(), "to": "supplier", "kind": "final", "status": "not_sent", "note": "the message did not pass the checks"}
        _log(case, rec)
        return rec
    # fix (live run 3, 2 Dec 2026): two Approve clicks 4 s apart both passed this check before either send was logged,
    # and the message went out twice. The check and the send now happen under one lock.
    with _lock:
        st = _state(case)
        done = ("sent", "sent_from_queue")
        if (any(m.get("kind") == "final" and m.get("status") in done and m.get("text") == rep["text_hi"] for m in st.get("messages", []))
                or any(e.get("kind") == "final" and e.get("text") == rep["text_hi"] and e.get("status") in ("waiting",) + done
                       for e in st.get("queue", []))):  # sent, sent from the queue, or queued with its template
            return {"status": "already_sent", "note": "this exact message was already sent; not sent twice"}
        texts = [(rep["text_hi"], "final")] + ([(rep["text_en"], "final_en")] if rep.get("text_en") else [])
        d = result.get("decision") or _case_decision(case)
        lang = _lang(((d or {}).get("supplier") or {}).get("language") or _suppliers().get(st["supplier_id"], {}).get("language"))
        template = ("bill_update", lang, _bill_params(d)) if d else None  # no decision: queue only, no empty template
        rec = send_or_queue(phone, "supplier", st["supplier_id"], texts, case, template)
        if rec["status"] in ("sent", "template_sent", "window_closed_no_template"):
            _set(case, state="done")
        return rec


def _status_update(s: dict) -> list[tuple[Path, dict]]:
    """Delivery receipts (sent / delivered / read / failed) for messages we sent. A refusal because the 24-hour
    window is closed sets the message to window_closed. It returns the (case, message) of a late message that
    was not handled before, to act on after the lock is released."""
    late: list[tuple[Path, dict]] = []
    with _lock:
        for case in wa_cases():
            st = _state(case)
            for m in st.get("messages", []):
                if m.get("id") and m.get("id") == s.get("id"):
                    m["delivery"] = s.get("status")
                    if s.get("errors"):
                        m["delivery_error"] = str(s["errors"])[:300]
                    refused = (s.get("status") == "failed" or provider() == "twilio") and _is_late_refusal(s.get("errors"))
                    if refused and not m.get("fallback_done"):
                        m["status"] = "window_closed"
                        m["fallback_done"] = True
                        if m.get("kind") in LATE_KINDS:
                            late.append((case, dict(m)))
                    _save(case, st)
                    return late
    return late


def _worker() -> None:
    while True:
        item = _inbox.get()
        try:
            if item["kind"] == "message":
                handle(item["msg"])
            else:
                for case, m in _status_update(item["status"]):  # after _lock is released
                    _late_fallback(case, m)
        except Exception:  # noqa: BLE001
            traceback.print_exc()


# ---------------------------------------------------------------- webhook server
def twilio_signature(url: str, params: dict[str, str], token: str) -> str:
    """Twilio's scheme: HMAC-SHA1 over the full public URL + each POST param name and value, sorted by name."""
    payload = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), payload.encode("utf-8"), hashlib.sha1).digest()).decode()


def _twilio_signature_ok(path: str, params: dict[str, str], header: str | None) -> bool:
    c = cfg()
    if not c.get("TWILIO_AUTH_TOKEN"):
        return False
    url = c.get("WA_PUBLIC_URL", "").rstrip("/") + path  # what Twilio signed: the tunnel address, not 127.0.0.1
    return bool(header) and hmac.compare_digest(twilio_signature(url, params, c["TWILIO_AUTH_TOKEN"]), header)


def from_twilio(params: dict[str, str]) -> dict:
    """Twilio's form fields -> the same message shape Meta sends, so handle() serves both."""
    msg = {"from": _digits(params.get("From", "")), "id": params.get("MessageSid") or params.get("SmsMessageSid", "")}
    if int(params.get("NumMedia") or 0) > 0:
        mime = (params.get("MediaContentType0") or "").split(";")[0].strip().lower()
        kind = "audio" if mime.startswith("audio/") else "image" if mime.startswith("image/") else "document"
        msg["type"] = kind
        msg[kind] = {"id": params.get("MediaUrl0", ""), "mime_type": mime, "caption": params.get("Body") or None,
                     "filename": "bill.pdf" if mime == "application/pdf" else None}
    else:
        msg["type"] = "text"
        msg["text"] = {"body": params.get("Body", "")}
    return msg


def _signature_ok(body: bytes, header: str | None) -> bool:
    secret = cfg().get("WA_APP_SECRET")
    if not secret:
        return cfg().get("WA_ALLOW_UNSIGNED") == "1"  # only for local tests
    want = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(header) and hmac.compare_digest(want, header)


class Webhook(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _reply(self, code: int, body: bytes = b"", ctype: str = "text/plain") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802  Meta's verification handshake
        from urllib.parse import parse_qs, urlparse
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/webhook" and q.get("hub.mode") == "subscribe" and hmac.compare_digest(q.get("hub.verify_token", ""), cfg().get("WA_VERIFY_TOKEN", "")):
            return self._reply(200, q.get("hub.challenge", "").encode())
        self._reply(403)

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        if provider() == "twilio":
            return self._twilio_post(body, n)
        if self.path.split("?")[0] != "/webhook" or not _signature_ok(body, self.headers.get("X-Hub-Signature-256")):
            with _lock:  # refused calls: when, where, whether signed; never the body
                RUNS.mkdir(exist_ok=True)
                with (RUNS / "wa_refused.log").open("a", encoding="utf-8") as fh:
                    fh.write(f"{_now()} POST {self.path.split('?')[0]} bytes={n} signed={'yes' if self.headers.get('X-Hub-Signature-256') else 'no'}\n")
            return self._reply(403)
        self._reply(200)  # answer fast; work happens in the worker thread
        with _lock:  # raw bodies, local only (runs/ is gitignored): makes a payload surprise a quick fix
            RUNS.mkdir(exist_ok=True)
            with (RUNS / "wa_raw.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(body.decode("utf-8", "replace").replace("\n", " ") + "\n")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return
        for e in payload.get("entry", []):
            for ch in e.get("changes", []):
                v = ch.get("value", {})
                for m in v.get("messages", []):
                    if m.get("id") in _seen:
                        continue  # Meta retries deliveries
                    _seen.add(m.get("id"))
                    _inbox.put({"kind": "message", "msg": m})
                for s in v.get("statuses", []):
                    _inbox.put({"kind": "status", "status": s})


def _twilio_post(self, body: bytes, n: int) -> None:
    params = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True).items()}
    if self.path.split("?")[0] != "/webhook" or not _twilio_signature_ok(self.path, params, self.headers.get("X-Twilio-Signature")):
        with _lock:
            RUNS.mkdir(exist_ok=True)
            with (RUNS / "wa_refused.log").open("a", encoding="utf-8") as fh:
                fh.write(f"{_now()} POST {self.path.split('?')[0]} bytes={n} twilio signed={'yes' if self.headers.get('X-Twilio-Signature') else 'no'}\n")
        return self._reply(403)
    self._reply(200, b'<?xml version="1.0" encoding="UTF-8"?><Response></Response>', "text/xml")  # empty TwiML: no auto-reply
    with _lock:
        RUNS.mkdir(exist_ok=True)
        with (RUNS / "wa_raw.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"twilio": params}, ensure_ascii=False) + "\n")
    if params.get("MessageStatus") and params.get("SmsStatus") != "received" and not params.get("Body") and not params.get("NumMedia"):
        _inbox.put({"kind": "status", "status": {"id": params.get("MessageSid"), "status": params["MessageStatus"],
                                                 "errors": params.get("ErrorCode")}})
        return
    msg = from_twilio(params)
    if msg["id"] in _seen:
        return
    _seen.add(msg["id"])
    _inbox.put({"kind": "message", "msg": msg})


Webhook._twilio_post = _twilio_post


def start(port: int = 8766) -> ThreadingHTTPServer:
    threading.Thread(target=_worker, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Webhook)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    start()
    print("WhatsApp webhook on http://127.0.0.1:8766/webhook  (Ctrl+C to stop)")
    threading.Event().wait()
