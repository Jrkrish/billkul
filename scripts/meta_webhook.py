"""Point Meta's webhook for this WhatsApp account at the current tunnel address, without the dashboard.

Uses Meta's per-account webhook override (POST /{WABA_ID}/subscribed_apps with override_callback_uri and
verify_token). Meta checks the new address at once with the verify handshake, so Billkul must be running.
The token and verify token come from whatsapp.env and are never printed.

Usage: uv run python -m scripts.meta_webhook <WABA_ID>      (WA_PUBLIC_URL must be set in whatsapp.env)
"""
from __future__ import annotations

import json
import sys
import urllib.error

from billkul import whatsapp as w


def main(waba: str) -> None:
    c = w.cfg()
    url = (c.get("WA_PUBLIC_URL") or "").rstrip("/")
    if not url.startswith("https://"):
        sys.exit("Set WA_PUBLIC_URL (the tunnel's https address) in whatsapp.env first.")
    try:
        r = json.loads(w._graph("POST", f"{waba}/subscribed_apps",
                                {"override_callback_uri": url + "/webhook", "verify_token": c["WA_VERIFY_TOKEN"]})[0])
        print("override:", r)
    except urllib.error.HTTPError as e:
        print("override FAILED", e.code, e.read()[:400].decode("utf-8", "replace"))
        return
    apps = json.loads(w._graph("GET", f"{waba}/subscribed_apps")[0])
    for a in apps.get("data", []):
        d = a.get("whatsapp_business_api_data") or {}
        print(" ", d.get("name"), "->", a.get("override_callback_uri") or "(app default)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "1725625788981429")
