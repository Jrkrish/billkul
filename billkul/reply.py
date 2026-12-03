"""Draft the message to the supplier in their language, and prove it says what the decision says.

1. English draft from a template: every number comes from the decision JSON (code, not a model).
2. Guard the English draft (Qwen3Guard-Gen-4B, response mode, strict: Controversial = unsafe).
3. Translate to Hindi (Hy-MT2-1.8B; Qwen3.8-27B as fallback).
4. Python checks every number in the draft is in the translation (smoke test 30 Nov: a model once
   turned "at Rs 420" into "total Rs 420").
5. Guard the Hindi text too. Nothing is sent: status is waiting_for_approval.
"""
from __future__ import annotations

import re

from . import sie

GUARD = "Qwen/Qwen3Guard-Gen-4B"
# Qwen first since 1 Dec: Hy-MT2-1.8B turned "difference including GST" into "insurance ... excluding GST" on a
# demo bill, and that message was blocked only by luck. Hy-MT is now the fallback and the independent back-translator.
MT = "Qwen/Qwen3.8-27B-FP8"
MT_FALLBACK = "tencent/Hy-MT2-1.8B"
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯", "01234567890123456789")  # Devanagari and Tamil digits
# Tamil (added 3 Dec 2026 for suppliers whose language is "ta"). Hindi prompts, checks and cache keys are unchanged.
TERMS_TA = ("Keep brand and product names in English letters exactly as written (Maggi, Parle-G, Tata, Fortune, Surf Excel). "
            "Use simple, polite spoken Tamil as used by traders in Tamil Nadu. Write 'credit note' as 'கிரெடிட் நோட்' and "
            "keep 'GST' and 'Rs' as they are.")
LANG_NAME = {"hi": "Hindi", "ta": "Tamil"}
TERMS = ("Keep brand names in Devanagari: Maggi = मैगी, Parle-G = पारले-जी, Tata = टाटा, Fortune = फॉर्च्यून, Surf Excel = सर्फ एक्सेल. "
         "Use these exact words for money terms: 'we agreed' = 'हमारी बात तय हुई थी' (never 'स्वीकार'), 'the bill charges' = "
         "'बिल में लगाया गया है', 'received' = 'मिला', 'credit note' = 'क्रेडिट नोट', 'remaining' = 'बाकी'.")


def _money(x: float) -> str:
    return f"Rs {x:,.2f}".replace(".00", "")


def draft_english(d: dict, buyer: str = "Sharma Kirana Stores") -> str | None:
    sup = d["supplier"]["name"]
    inv = d["invoice"]["no"]
    greet = f"Vanakkam {sup.split()[0]}," if d["supplier"].get("language") == "ta" else f"Namaste {sup.split()[0]} ji,"
    # fix (2 Dec 2026): say "as agreed" only when the deal stated the credit days; otherwise they are the usual terms
    days_how = "As usual" if (d.get("payment_voucher") or {}).get("credit_days_source") == "usual" else "As agreed"
    if d["status"] == "pay":
        pv = d["payment_voucher"]
        return (f"{greet} we received the goods and your bill {inv}. Everything matches what we agreed. "
                f"{days_how}, we have {pv['credit_days_used']} days credit, so payment of {_money(pv['amount'])} will be made "
                f"by {pv['due_date']}. Thank you. - {buyer}")
    if d["status"] == "hold_and_claim":
        dn = d["debit_note"]
        parts = []
        for ln in dn["lines"]:
            if ln.get("billed_qty") is not None:
                bits = []
                if ln["billed_qty"] > ln["allowed_qty"]:
                    bits.append(f"the bill has {ln['billed_qty']:g} but we received {ln['allowed_qty']:g}")
                if ln["billed_rate"] > ln["allowed_rate"]:
                    bits.append(f"the bill charges {_money(ln['billed_rate'])} per unit but we agreed {_money(ln['allowed_rate'])}")
                parts.append(f"{ln['item']}: " + " and ".join(bits) + f". The difference is {_money(ln['claim_total'])} including GST")
            else:
                parts.append(f"{ln['item']}: {_money(ln['claim_total'])}")
        pv = d["payment_voucher"]
        return (f"{greet} we checked your bill {inv}. " + ". ".join(parts) + ". "
                f"Please send a credit note for {_money(dn['total'])}. {days_how}, we have {pv['credit_days_used']} days credit, "
                f"so we will pay the remaining {_money(pv['amount'])} by {pv['due_date']}. Thank you. - {buyer}")
    if d["status"] == "needs_answer":
        sup_qs = [q for q in d["questions"] if q.get("audience") == "supplier"]
        if not sup_qs:
            return None  # open questions are for the shop owner, not the supplier
        q = sup_qs[0]
        item = re.search(r"for (.+?)[:,]", q["text"])
        item_name = item.group(1) if item else "this item"
        if q["kind"] == "pick_rate" and q["options"]:
            return (f"{greet} for {item_name} on bill {inv}, you said the rate is the same as last time. "
                    f"Last time we had {['no', 'one', 'two', 'three', 'four'][min(len(q['options']), 4)]} different rates, "
                    + " and ".join(_money(float(r)) for r in q["options"]) +
                    ". Which rate applies? - " + buyer)
        return f"{greet} for {item_name} on bill {inv}, please confirm the agreed rate. - {buyer}"
    return None


def _nums(text: str) -> list[str]:
    t = text.translate(DEVANAGARI_DIGITS).replace(",", "")
    return sorted(set(re.findall(r"\d+(?:\.\d+)?", t)))


def numbers_ok(src: str, out: str) -> tuple[bool, list[str]]:
    missing = [n for n in _nums(src) if n not in set(_nums(out))]
    return not missing, missing


ANCHORS = {  # role of a number in the message -> words that mark it, in the draft and in a back-translation
    "billed": ("billed", "charged", "bill", "invoice"), "received": ("received", "got", "delivered", "arrived"),
    "agreed": ("agreed", "agreement", "deal", "settled", "decided"), "credit_note": ("credit note",),
    "payment": ("remaining", "balance", "rest", "pay", "payment", "paid"), "difference": ("difference",),
}
WEAK_ANCHORS = {"rate": ("rate", "rates", "price")}  # used only when a clause has no stronger anchor


def _anchored(text: str) -> set[tuple[str, str]]:
    """(role, number) pairs. Invoice numbers and dates are ignored (checked by presence elsewhere).
    A number followed by 'day(s)' has role 'days'. Otherwise the text is split into clauses at
    , ; : . 'but' 'and', and a number takes the role of the nearest anchor word in its own clause."""
    t = text.lower().translate(DEVANAGARI_DIGITS)
    t = re.sub(r"\b[a-z]*\d*[/\-]\d[\w/\-]*", " ", t)          # ids like gt/2026/1043, mod/7841, 2026-12-28
    t = re.sub(r"(\d),(\d)", r"\1\2", t)                       # 17,875.20 -> 17875.20
    t = re.sub(r",\s*((?:in|ex)clud\w*|(?:in|ex)clusive of)\s+(?:the\s+)?gst\s*,", r" \1 gst", t)  # "difference, including GST, is"
    t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:kg|kilo|kilogram|g|gm|grams?|ml|l|ltr|litre)s?\b", " ", t)  # pack sizes
    t = re.sub(r"\b\d+\s*-\s*minute\b|pack of \d+|\d+\s*pack\b", " ", t)                          # product words
    t = re.sub(r"(\d+)(?:\s*-\s*|\s+)days?\b", r" DAYS\1 ", t)   # 30 days / 15-day
    pairs = {("days", n) for n in re.findall(r"DAYS(\d+)", t)}
    t = re.sub(r"DAYS\d+", " ", t)
    for clause in re.split(r"[,;:.]\s|\sbut\s|\sand\s|[()]", t):
        words = re.findall(r"credit note|[a-z]+|\d+(?:\.\d+)?", clause)
        anchors = [(i, r) for i, w in enumerate(words) for r, ws in ANCHORS.items() if w in ws]
        if not anchors:
            anchors = [(i, r) for i, w in enumerate(words) for r, ws in WEAK_ANCHORS.items() if w in ws]
        if not anchors:
            continue
        for i, w in enumerate(words):
            if re.fullmatch(r"\d+(?:\.\d+)?", w):
                role = min(anchors, key=lambda a: abs(a[0] - i))[1]
                pairs.add((role, w))
    return pairs


def back_translation_ok(en: str, hi: str, model: str, lang: str = "hi") -> tuple[bool, list, str]:
    """Translate the message back to English with the OTHER model; every (role, number) pair must survive.
    Catches swapped numbers ('billed 420, agreed 440'), which a plain number-presence check misses.
    hi = the message in the supplier's language (Hindi by default; Tamil when lang is 'ta')."""
    other = MT_FALLBACK if model == MT else MT
    msgs = [{"role": "user", "content": f"Translate this {LANG_NAME.get(lang, 'Hindi')} message into English. Keep all numbers in digits. Output only the translation.\n\n{hi}"}]
    r = sie.cached("mt_back", other, {"msgs": msgs},
                   lambda: sie.client().chat_completions(other, msgs, max_tokens=700, temperature=0.0, provision_timeout_s=sie.WAIT_S))
    back = r["choices"][0]["message"]["content"].strip()
    got = _anchored(back)
    # A billed amount may come back worded as "the price/rate was 265": accept the weak 'rate' role for 'billed'.
    # 'agreed', 'received', 'credit_note' and 'payment' must match exactly, so a swap is still caught.
    lost = sorted(p for p in _anchored(en) if p not in got and not (p[0] == "billed" and ("rate", p[1]) in got))
    if _gst_sense(en) and _gst_sense(back) and _gst_sense(en) != _gst_sense(back):
        lost.append(("gst", f"{_gst_sense(en)} became {_gst_sense(back)}"))  # "including GST" must not come back as "excluding"
    return not lost, lost, back


def _gst_sense(text: str) -> str | None:
    t = text.lower()
    if re.search(r"(exclud\w*|exclusive of|without|before)\s+(the\s+)?gst|gst\s+(excluded|extra)", t):
        return "excluding"
    if re.search(r"(includ\w*|inclusive of|with)\s+(the\s+)?gst|gst\s+included", t):
        return "including"
    return None


def guard(text: str, context: str = "Write a reply to our supplier about their bill.") -> dict:
    msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": text}]
    r = sie.cached("guard", GUARD, {"msgs": msgs},
                   lambda: sie.client().chat_completions(GUARD, msgs, max_completion_tokens=64, temperature=0.0,
                                                         provision_timeout_s=sie.WAIT_S))
    raw = r["choices"][0]["message"]["content"]
    m = re.search(r"Safety:\s*(Safe|Unsafe|Controversial)", raw, re.I)
    verdict = m.group(1).capitalize() if m else "Unknown"
    return {"verdict": verdict, "raw": raw, "ok": verdict == "Safe"}  # strict: Controversial/Unknown = not ok


def translate(text: str, model: str = MT, lang: str = "hi") -> str:
    if lang == "ta":
        prompt = (f"Translate the following message into simple, polite Tamil (Tamil script) for a supplier in Tamil Nadu. "
                  f"Keep every number, date and invoice number exactly as written, in digits (never Tamil numerals). {TERMS_TA} "
                  f"Output only the translation.\n\n{text}")
    else:  # Hindi: this prompt (and so its cache key) is unchanged since 1 Dec
        prompt = (f"Translate the following message into simple, polite Hindi (Devanagari) for an Indian supplier. "
                  f"Keep every number, date and invoice number exactly as written, in digits. {TERMS} "
                  f"Output only the translation.\n\n{text}")
    msgs = [{"role": "user", "content": prompt}]
    r = sie.cached("mt", model, {"msgs": msgs},
                   lambda: sie.client().chat_completions(model, msgs, max_tokens=700, temperature=0.0,
                                                         provision_timeout_s=sie.WAIT_S))
    return r["choices"][0]["message"]["content"].strip()


ALLOWED_EXTRA = set("₹“”‘’–।॥…\u200c\u200d")


SCRIPT = {"hi": ("\u0900", "\u097f"), "ta": ("\u0b80", "\u0bff")}


def script_ok(hi: str, lang: str = "hi") -> tuple[bool, list[str]]:
    """The Hindi may hold only Devanagari, plain ASCII (brand names, Rs, units, digits) and common punctuation.
    Found 1 Dec: Qwen3.8 sometimes slips in a Gurmukhi vowel sign, a Cyrillic or an accented Latin letter
    ('गयਾ', 'हуई', 'थī'). The numbers survive, so only this check catches it."""
    # Tamil (lang "ta") uses the Tamil block instead; this also catches a Devanagari letter left in Tamil text
    lo, hi_ = SCRIPT.get(lang, SCRIPT["hi"])
    bad = sorted({c for c in hi if not (lo <= c <= hi_ or ord(c) < 128 or c in ALLOWED_EXTRA or c.isspace())})
    return not bad, bad


GLOSSARY_HI = ("बिल में लगाया गया है", "हमारी बात तय हुई थी", "क्रेडिट नोट")
_MARKS = "[\u0900-\u0903\u093a-\u094f\u0955-\u0957\u0962\u0963\u0904-\u0914]"  # vowel signs, virama, nukta, independent vowels


def _skeleton_re(phrase: str) -> re.Pattern:
    words = []
    for w in phrase.split():
        cons = [c for c in w if not re.fullmatch(_MARKS, c)]
        words.append("".join(re.escape(c) + _MARKS + "*" for c in cons))
    return re.compile(r"(?<![\u0900-\u097f])" + r"\s+".join(words) + r"(?![\u0900-\u097f])")


_GLOSSARY_RES = [(ph, _skeleton_re(ph)) for ph in GLOSSARY_HI]


def repair_glossary(hi: str) -> tuple[str, list[str]]:
    """Put back the exact glossary phrase where the model dropped or changed vowel signs inside it.
    Found 1 Dec: Qwen3.8 wrote 'लगाय गय हए' / 'लगाया गय ह' for 'लगाया गया है' in 7 of 44 messages.
    Only words with the same consonants are touched; every repair is recorded."""
    fixed = []
    for ph, rx in _GLOSSARY_RES:
        def sub(m, ph=ph):
            if m.group(0) != ph:
                fixed.append(f"{m.group(0)} -> {ph}")
            return ph
        hi = rx.sub(sub, hi)
    return hi, fixed


def build_reply(d: dict) -> dict | None:
    """The message in the supplier's language (suppliers.csv 'language': hi by default, or ta). For both, the same
    checks: guard on the English draft and the translation, every number kept, only the right script, and a back-
    translation by the other model in which every (role, number) pair survives. 'text_hi' holds the message in the
    supplier's language whatever it is (the key name predates Tamil; 'language' says which)."""
    lang = d["supplier"].get("language") or "hi"
    lang = lang if lang in LANG_NAME else "hi"
    en = draft_english(d)
    if not en:
        return None
    g_en = guard(en)
    attempts = []
    hi, ok, missing, used = None, False, [], None
    for model in (MT, MT_FALLBACK):
        raw = translate(en, model) if lang == "hi" else translate(en, model, lang)
        cand, repairs = repair_glossary(raw) if lang == "hi" else (raw, [])
        nums_ok, missing = numbers_ok(en, cand)
        sc_ok, bad_chars = script_ok(cand, lang)
        ok = nums_ok and sc_ok
        attempts.append({"model": model, "numbers_ok": nums_ok, "missing": missing, "script_ok": sc_ok, "bad_chars": bad_chars,
                         "spelling_repairs": repairs})
        hi, used = cand, model
        if ok:
            break
    g_hi = guard(hi) if hi else {"ok": False, "verdict": "Unknown"}
    meaning_ok, lost, back = (back_translation_ok(en, hi, used) if lang == "hi" else back_translation_ok(en, hi, used, lang)) \
        if (hi and ok) else (False, [], "")
    send_ok = g_en["ok"] and g_hi["ok"] and ok and meaning_ok
    return {
        "to": d["supplier"]["name"], "language": lang, "text_en": en, "text_hi": hi if ok else None,
        "translation_model": used, "translation_attempts": attempts,
        "guard_en": g_en["verdict"], "guard_hi": g_hi["verdict"],
        "numbers_ok": attempts[-1]["numbers_ok"], "missing_numbers": missing, "script_ok": attempts[-1]["script_ok"],
        "back_translation": back, "meaning_ok": meaning_ok, "lost_number_roles": lost,
        "status": "waiting_for_approval" if send_ok else "blocked_needs_review",
        "fallback": None if ok else "the translation changed a number or used letters from another script: send the English text or edit by hand",
    }
