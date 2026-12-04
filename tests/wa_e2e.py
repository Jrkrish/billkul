"""End-to-end test of the WhatsApp loop against a local fake of Meta's Graph API (no real WhatsApp needed).

It replays case03h (Jay's real voice note + handwritten challan + bill PDF) as WhatsApp messages:
supplier voice note -> owner forwards the challan photo -> supplier sends the bill PDF -> Billkul asks the
supplier which "same as last time" rate was meant -> the supplier answers "255" -> the bill is decided again ->
the owner approves -> the Hindi message goes out. Also checks: bad signature refused, unknown number ignored,
duplicate delivery ignored, verification handshake.

Run: uv run python -m tests.wa_e2e      (uses SIE for reading/guard; cached results make it fast)
     PROVIDER=twilio uv run python -m tests.wa_e2e   (same flow as Twilio form posts, Twilio signatures and REST)
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "cases" / "case03h"
SUPPLIER, OWNER, STRANGER = "911111111111", "912222222222", "913333333333"
FAKE, HOOK = 8899, 8767
os.environ.update({"WA_API_BASE": f"http://127.0.0.1:{FAKE}", "WA_GRAPH_VERSION": "v23.0", "WA_TOKEN": "test-token",
                   "WA_PHONE_NUMBER_ID": "1000", "WA_VERIFY_TOKEN": "verify-me", "WA_APP_SECRET": "app-secret",
                   "WA_CONTACTS": f"{SUPPLIER}=SUP-GUPTA;{OWNER}=owner"})
TWILIO = os.environ.get("PROVIDER") == "twilio"
PUBLIC = "https://example-tunnel.trycloudflare.com"
os.environ["WA_PROVIDER"] = "twilio" if TWILIO else "meta"  # never inherit the real whatsapp.env choice
os.environ["WA_CAPTURE_DIR"] = ""  # never inherit test-recording mode from whatsapp.env
READBACK = os.environ.get("READBACK") == "1"  # READBACK=1: also test the read-back of the voice deal
os.environ["WA_READBACK"] = "1" if READBACK else ""
if TWILIO:
    os.environ.update({"WA_PROVIDER": "twilio", "TWILIO_ACCOUNT_SID": "ACtest", "TWILIO_AUTH_TOKEN": "tw-secret",
                       "TWILIO_WHATSAPP_FROM": "+14155238886", "WA_PUBLIC_URL": PUBLIC, "TWILIO_API_BASE": f"http://127.0.0.1:{FAKE}"})
import base64  # noqa: E402
import urllib.parse  # noqa: E402

from billkul import whatsapp  # noqa: E402

MEDIA = {"m-voice": (SRC / "agreement.wav", "audio/wav"), "m-challan": (SRC / "challan.jpg", "image/jpeg"),
         "m-bill": (SRC / "invoice.pdf", "application/pdf")}
SENT: list[dict] = []


class FakeGraph(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):  # noqa: N802
        if TWILIO:
            if self.headers.get("Authorization") != "Basic " + base64.b64encode(b"ACtest:tw-secret").decode():
                return self._json({"error": "no auth"}, 401)
            f, mime = MEDIA[self.path.split("?")[0].rsplit("/", 1)[-1]]
            b = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        if self.headers.get("Authorization") != "Bearer test-token":
            return self._json({"error": "no token"}, 401)
        path = self.path.split("?")[0]
        if path.startswith("/file/"):
            f, mime = MEDIA[path[6:]]
            b = f.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            return self.wfile.write(b)
        mid = path.rsplit("/", 1)[-1]
        f, mime = MEDIA[mid]
        self._json({"messaging_product": "whatsapp", "url": f"http://127.0.0.1:{FAKE}/file/{mid}", "mime_type": mime, "id": mid})

    def do_POST(self):  # noqa: N802
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if TWILIO:
            assert self.path == "/2010-04-01/Accounts/ACtest/Messages.json", self.path
            f = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
            assert f["From"] == "whatsapp:+14155238886" and f["StatusCallback"] == PUBLIC + "/webhook", f
            SENT.append({"to": f["To"].replace("whatsapp:+", ""), "text": {"body": f["Body"]}})
            return self._json({"sid": f"SMfake{len(SENT)}"})
        body = json.loads(raw)
        SENT.append(body)
        self._json({"messages": [{"id": f"wamid.fake.{len(SENT)}"}]})


def post(payload: dict, secret: str = "app-secret") -> int:
    if TWILIO:
        return post_twilio(payload, bad=secret != "app-secret")
    b = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), b, hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"http://127.0.0.1:{HOOK}/webhook", data=b, method="POST",
                                 headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})
    try:
        return urllib.request.urlopen(req, timeout=10).status
    except urllib.error.HTTPError as e:
        return e.code


def post_twilio(payload: dict, bad: bool = False) -> int:
    """The same test message as Twilio would post it: form fields, media as a URL, signed over the public URL."""
    m = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    form = {"From": f"whatsapp:+{m['from']}", "To": "whatsapp:+14155238886", "MessageSid": "SM" + m["id"],
            "SmsStatus": "received", "AccountSid": "ACtest"}
    if m["type"] == "text":
        form.update(Body=m["text"]["body"], NumMedia="0")
    else:
        media = m[m["type"]]
        form.update(Body=media.get("caption") or "", NumMedia="1", MediaContentType0=media["mime_type"],
                    MediaUrl0=f"http://127.0.0.1:{FAKE}/2010-04-01/Accounts/ACtest/Messages/SM{m['id']}/Media/{media['id']}")
    sig = whatsapp.twilio_signature(PUBLIC + "/webhook", form, "wrong" if bad else "tw-secret")
    req = urllib.request.Request(f"http://127.0.0.1:{HOOK}/webhook", data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": sig})
    try:
        r = urllib.request.urlopen(req, timeout=10)
        assert b"<Response>" in r.read()
        return r.status
    except urllib.error.HTTPError as e:
        return e.code


def msg(frm: str, mid: str, kind: str, **fields) -> dict:
    return {"entry": [{"changes": [{"value": {"messages": [{"from": frm, "id": mid, "timestamp": str(int(time.time())), "type": kind, kind: fields}]}}]}]}


def wait(cond, what: str, timeout: float = 1200) -> None:
    t0 = time.time()
    while not cond():
        if time.time() - t0 > timeout:
            raise TimeoutError(what)
        time.sleep(0.5)
    print(f"  ok  {what}  ({time.time() - t0:.1f}s)")


def texts_to(phone: str) -> list[str]:
    return [s["text"]["body"] for s in SENT if s["to"] == phone]


def main() -> None:
    keep = os.environ.get("KEEP") == "1"  # KEEP=1: write the case into cases/ to look at it on the approval screen
    tmp = ROOT / "cases" if keep else Path(tempfile.mkdtemp(prefix="billkul_wa_"))
    whatsapp.CASES = tmp
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", FAKE), FakeGraph).serve_forever, daemon=True).start()
    whatsapp.start(port=HOOK)
    results = []
    try:
        # handshake
        r = urllib.request.urlopen(f"http://127.0.0.1:{HOOK}/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42")
        assert r.read() == b"42"
        print("  ok  verification handshake")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{HOOK}/webhook?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42")
            raise AssertionError("wrong verify token accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        print("  ok  wrong verify token refused")
        assert post(msg(SUPPLIER, "x1", "text", body="hi"), secret="wrong") == 403
        print("  ok  bad signature refused")
        assert post(msg(STRANGER, "s1", "text", body="send money")) == 200
        time.sleep(1)
        assert not whatsapp.wa_cases() and not SENT
        print("  ok  unknown number ignored (no case, no reply)")

        # 1. supplier's voice note (the deal), sent twice: Meta retries deliveries
        post(msg(SUPPLIER, "w1", "audio", id="m-voice", mime_type="audio/wav", voice=True))
        post(msg(SUPPLIER, "w1", "audio", id="m-voice", mime_type="audio/wav", voice=True))
        wait(lambda: len(texts_to(SUPPLIER)) >= 1, "supplier gets a Hindi receipt for the voice note")
        case = whatsapp.wa_cases()[0]
        assert (case / "agreement.wav").exists() and len(whatsapp.wa_cases()) == 1
        if READBACK:
            # 1b. Billkul reads the deal back; the supplier's "haan" is a read-back answer, not a chat-deal line
            wait(lambda: any("वॉइस नोट से हमने समझा" in t for t in texts_to(SUPPLIER)), "supplier gets the read-back of the deal")
            print("      read-back:", [t for t in texts_to(SUPPLIER) if "समझा" in t][-1][:200])
            post(msg(SUPPLIER, "rb1", "text", body="haan ji sahi hai"))
            wait(lambda: (whatsapp._state(case).get("readback") or {}).get("result"), "supplier's 'haan' recorded as the read-back answer")
            rbr = whatsapp._state(case)["readback"]["result"]
            assert rbr["status"] == "confirmed" and not rbr["supplier_says"], rbr
            assert not (case / "agreement.txt").exists(), "the 'haan' was taken as a line of a chat deal"
            print("  ok  read-back confirmed:", rbr["values"])
        # 2. owner forwards the challan photo, caption names the supplier
        post(msg(OWNER, "w2", "image", id="m-challan", mime_type="image/jpeg", caption="gupta ji ka maal aaya"))
        wait(lambda: len(texts_to(OWNER)) >= 1, "owner gets an English receipt for the challan")
        assert (case / "challan.jpg").exists()
        # 3. supplier sends the bill PDF -> pipeline runs -> question to the supplier in Hindi
        post(msg(SUPPLIER, "w3", "document", id="m-bill", mime_type="application/pdf", filename="GT-bill.pdf"))
        wait(lambda: whatsapp._state(case).get("state") in ("waiting_supplier", "ready", "error"), "bill checked by the pipeline")
        st = whatsapp._state(case)
        assert st["state"] == "waiting_supplier", st.get("error") or st["state"]
        q = texts_to(SUPPLIER)[-1]
        print("  ok  question sent to supplier:", q[:160])
        assert "255" in q and "265" in q
        # 4a. a vague reply: Billkul must not guess; it asks again
        n_sup = len(texts_to(SUPPLIER))
        post(msg(SUPPLIER, "w4a", "text", body="haan bhai wahi purana wala rate lagao"))
        wait(lambda: len(texts_to(SUPPLIER)) > n_sup, "vague reply -> Billkul asks again instead of guessing")
        assert whatsapp._state(case)["state"] == "waiting_supplier" and not next(iter(whatsapp._state(case)["asked"].values())).get("answer")
        print("      re-ask:", texts_to(SUPPLIER)[-1])
        # 4b. supplier answers in Hinglish text
        post(msg(SUPPLIER, "w4", "text", body="Bhai 255 wala rate tha, Tata salt ka"))
        wait(lambda: whatsapp._state(case).get("state") == "ready" and any("answered" in t for t in texts_to(OWNER)),
             "answer read, bill decided again, owner told")
        st = whatsapp._state(case)
        ans = next(iter(st["asked"].values()))
        assert ans["answer"] == "255", ans
        res = json.loads((case / "out" / "result.json").read_text(encoding="utf-8"))
        d = res["decision"]
        print(f"  ok  decision now {d['status']}: pay {d['payment_voucher']['amount']}, hold {d['payment_voucher']['withheld']}; reply {res['reply']['status']}")
        n_before = len(texts_to(SUPPLIER))
        # 5. owner approves on the screen -> final Hindi message to the supplier
        # two approvals at the same moment (live run 3 sent the message twice): exactly one may send
        outs = []
        ts = [threading.Thread(target=lambda: outs.append(whatsapp.on_approved(case, res))) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        sent = next((o for o in outs if o["status"] == "sent"), outs[0])
        print("  ok  on approve (two at once):", sorted(o["status"] for o in outs))
        if res["reply"]["status"] == "waiting_for_approval":
            assert sorted(o["status"] for o in outs) == ["already_sent", "sent"], outs
            # Hindi message once, then its English copy once (English copies added 4 Dec 2026)
            assert len(texts_to(SUPPLIER)) == n_before + (2 if res["reply"].get("text_en") else 1), "two simultaneous approvals sent twice"
            print("  ok  two approvals at once sent the message only once")
            print("  ok  final message:", texts_to(SUPPLIER)[-2 if res["reply"].get("text_en") else -1][:160])
        else:
            assert sent["status"] == "not_sent"
        # 6. chatter after the bill: no new bill, no reply; approving twice does not send twice
        n_cases, n_sent = len(whatsapp.wa_cases()), len(SENT)
        post(msg(SUPPLIER, "w6", "text", body="theek hai bhai, credit note bhej dunga"))
        post(msg(OWNER, "w7", "text", body="ok thanks"))
        time.sleep(2)
        assert len(whatsapp.wa_cases()) == n_cases and len(SENT) == n_sent, "chatter opened a bill or got a reply"
        print("  ok  chatter after the bill kept in the log; no new bill, no reply")
        again = whatsapp.on_approved(case, res)
        assert again["status"] == "already_sent" and len(SENT) == n_sent, again
        print("  ok  approving again does not send the message twice")
        results.append("PASS")
    finally:
        log = [(m["dir"], m.get("to") or m.get("from"), m.get("kind") or m.get("type"), m.get("status") or m.get("file") or "", m.get("guard", ""))
               for m in whatsapp._state(whatsapp.wa_cases()[0]).get("messages", [])] if whatsapp.wa_cases() else []
        print("\nConversation log:")
        for row in log:
            print("   ", row)
        print("\nMessages the fake Graph API received:", len(SENT))
        print("RESULT:", results[0] if results else "FAIL")
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
    sys.exit(0)
