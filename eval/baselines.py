"""Two baselines, written BEFORE any eval case existed (see eval/FROZEN.txt and the file date).

1. keyword: regex + difflib for the agreement and challan, difflib for catalogue matching, then the same
   plain-Python decision step as Billkul. It uses the same SIE readers (speech/OCR/PDF text), so the
   comparison isolates the understanding + matching steps.
2. llm_only: ONE Qwen3.8-27B call per deal over all the read text, asked for the final decision directly
   (no extraction schema, no matcher, no Python checks). Measures "just ask a big model".
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul import sie  # noqa: E402
from billkul.decide import decide  # noqa: E402
from billkul.extract import extract_invoice  # noqa: E402
from billkul.match import catalog  # noqa: E402

UNITS = r"peti|peeti|box|boxes|carton|cartons|ctn|bori|bag|bags|katta|tin|tins|dabba|packet|packets|pkt|pkts|pack"


# ---------------------------------------------------------------- keyword baseline
def kw_match(text: str, alt: str | None = None) -> dict:
    q = (alt or text).lower()
    best, best_s = None, 0.0
    for r in catalog():
        for n in r["names"]:
            s = difflib.SequenceMatcher(None, q, n.lower()).ratio()
            if s > best_s:
                best, best_s = r, s
    verdict = "matched" if best_s >= 0.6 else "no_match"
    return {"verdict": verdict, "sku": best["sku"] if verdict == "matched" else None,
            "name": best["name"] if verdict == "matched" else None, "confidence": round(best_s, 3), "why": ["difflib"],
            "gst_rate": float(best["gst_rate"]) if best else 0.0}


def kw_agreement(text: str) -> dict:
    t = text.lower()
    lines = []
    for m in re.finditer(rf"([a-z][a-z0-9 \-]{{2,40}}?)\s+(\d+)\s*({UNITS})\b", t):
        item, qty, unit = m.group(1).strip(), float(m.group(2)), m.group(3)
        tail = t[m.end(): m.end() + 160]
        rates = re.findall(r"(?:rate|rs\.?|₹|@|bhav)\s*(\d{2,6})|(\d{2,6})\s*(?:final|rupay|rupees|wala rate)", tail)
        nums = [float(a or b) for a, b in rates]
        basis = "stated" if nums else "not_mentioned"
        if re.search(r"pichh?li|last time|wahi|same rate|pehle wala", tail):
            basis, nums = "same_as_last_time", []
        if re.search(r"baad (?:me|mein)|later", tail):
            basis, nums = "to_be_told_later", []
        lines.append({"item_text": item.split()[-3:] and " ".join(item.split()[-3:]), "item_text_roman": None, "qty": qty,
                      "unit": unit, "rate": nums[-1] if nums else None, "rate_basis": basis, "offers": nums, "evidence": m.group(0)})
    cd = re.search(r"(\d{1,3})\s*(?:din|days|day)", t)
    if re.search(r"(?:bhada|bhaada|freight|transport|gaadi)[^.\n]{0,25}(?:aapka|aapki|aap ka|aapke|your)", t) or \
       re.search(r"(?:aapki taraf|aapka)[^.\n]{0,15}(?:bhada|freight)", t):
        fb = "supplier"
    elif re.search(r"(?:bhada|bhaada|freight)[^.\n]{0,15}(?:alag|extra|hamara|humara)", t):
        fb = "buyer"
    else:
        fb = "not_mentioned"
    gst = "extra" if re.search(r"gst\s*(?:alag|extra)", t) else ("included" if re.search(r"gst\s*(?:sahit|included|ke saath)", t) else "not_mentioned")
    return {"supplier_mention": "", "lines": lines, "credit_days": int(cd.group(1)) if cd else None, "freight_by": fb, "gst": gst, "evidence": ""}


def kw_challan(text: str) -> dict:
    lines = []
    for ln in text.splitlines():
        m = re.search(rf"(.+?)\s*[-:–]\s*(\d+)\s*({UNITS})?\b", ln, re.I)
        if m and not re.search(r"challan|no[.:]|dt|date|sign", m.group(1), re.I):
            lines.append({"item_text": m.group(1).strip(), "qty": float(m.group(2)), "unit": m.group(3), "evidence": ln})
    return {"supplier_mention": None, "date": None, "lines": lines, "notes": None}


class _NoLLM(Exception):
    pass


def kw_invoice(read: dict) -> dict:
    """Same plain-code table parse as Billkul, but the LLM fallback is switched off (no models in this baseline)."""
    import billkul.extract as ex

    real = ex._llm_json
    ex._llm_json = lambda *a, **k: (_ for _ in ()).throw(_NoLLM())
    try:
        return extract_invoice(read)
    except _NoLLM:
        return {"source": read["source"], "method": "unparsed", "lines": [], "invoice_no": None, "date": None,
                "supplier_gstin": None, "credit_days": None, "freight": 0.0, "total": None}
    finally:
        ex._llm_json = real


def keyword_baseline(reads: dict, supplier_id: str) -> dict:
    agr_text = reads["agreement"].get("text_roman") or reads["agreement"]["text"]
    extracted = {"agreement": kw_agreement(agr_text), "challan": kw_challan(reads["challan"]["text"]),
                 "invoice": kw_invoice(reads["invoice"])}
    return {"extracted": extracted, "decision": decide(extracted, supplier_id, matcher=kw_match)}


# ---------------------------------------------------------------- LLM-only baseline
LLM = "Qwen/Qwen3.8-27B-FP8"
LLM_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["status", "withhold_rupees", "pay_rupees", "reasons"],
              "properties": {"status": {"type": "string", "enum": ["pay", "hold_and_claim", "needs_answer"]},
                             "withhold_rupees": {"type": "number"}, "pay_rupees": {"type": "number"},
                             "reasons": {"type": "array", "items": {"type": "string"}}}}


def llm_context_baseline(reads: dict, supplier_id: str, supplier_name: str) -> dict:
    """Fairer one-call LLM: same prompt as llm_only, plus the catalogue names and this supplier's purchase
    history for the 30 days before the invoice date (written before eval set B existed)."""
    import csv
    import datetime as dt

    inv = kw_invoice(reads["invoice"])
    d = None
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            d = dt.datetime.strptime(inv.get("date") or "", fmt).date()
            break
        except ValueError:
            pass
    hist = [r for r in csv.DictReader(open(ROOT / "data" / "seed" / "purchase_history.csv", encoding="utf-8"))
            if r["supplier_id"] == supplier_id and (d is None or 0 <= (d - dt.date.fromisoformat(r["date"])).days <= 30)]
    names = {r["sku"]: r["name"] for r in catalog()}
    cat = "\n".join(f"- {r['name']} (invoice code {r['invoice_abbrev']}, GST {r['gst_rate']}%)" for r in catalog())
    hist_txt = "\n".join(f"- {r['date']}: {names.get(r['sku'], r['sku'])} at Rs {r['rate']} per {r['unit']}" for r in hist) or "(none in the last 30 days)"
    extra = (f"\n\nOUR CATALOGUE (items we stock):\n{cat}\n\nOUR PURCHASES FROM {supplier_name} IN THE 30 DAYS BEFORE THIS INVOICE:\n{hist_txt}\n"
             "If the deal says 'same rate as last time', use this history: one distinct rate -> that rate; two or more different "
             "rates or none -> needs_answer. An invoice item not in the catalogue -> needs_answer.")
    return llm_only_baseline(reads, supplier_name, extra)


def llm_only_baseline(reads: dict, supplier_name: str, extra: str = "") -> dict:
    prompt = (
        "You are the purchase manager of an Indian shop. Below are (1) the deal agreed with the supplier "
        f"{supplier_name} on a call or chat, (2) the delivery challan of what arrived, (3) the supplier's tax invoice. "
        "Decide: 'pay' if the bill matches the deal and the delivery; 'hold_and_claim' if the bill overcharges "
        "(rate above the agreed rate, more quantity billed than received, freight billed although the supplier agreed "
        "to pay it, a charge never agreed), with withhold_rupees = the overcharge including GST at the line's rate; "
        "'needs_answer' if something cannot be decided (rate 'same as last time' without knowing which, rate to be told "
        "later, an item you cannot identify). pay_rupees = invoice total minus withhold_rupees. Our purchase history: "
        "use only what is given here (none).\n\n"
        f"(1) DEAL:\n{reads['agreement']['text']}\n{reads['agreement'].get('text_roman') or ''}\n\n"
        f"(2) CHALLAN:\n{reads['challan']['text']}\n\n(3) INVOICE:\n{reads['invoice'].get('markdown') or reads['invoice']['text']}{extra}")
    msgs = [{"role": "user", "content": prompt}]
    rf = {"type": "json_schema", "json_schema": {"name": "decision", "schema": LLM_SCHEMA, "strict": True}}
    r = sie.cached("chat", LLM, {"msgs": msgs, "rf": rf},
                   lambda: sie.client().chat_completions(LLM, msgs, max_tokens=700, temperature=0.0, response_format=rf,
                                                         provision_timeout_s=sie.WAIT_S))
    try:
        return json.loads(r["choices"][0]["message"]["content"])
    except json.JSONDecodeError:
        # harness fairness (set B): a long answer was cut off at 700 tokens; retry once with a bigger budget
        r = sie.cached("chat", LLM, {"msgs": msgs, "rf": rf, "max_tokens": 2500},
                       lambda: sie.client().chat_completions(LLM, msgs, max_tokens=2500, temperature=0.0, response_format=rf,
                                                             provision_timeout_s=sie.WAIT_S))
        return json.loads(r["choices"][0]["message"]["content"])
