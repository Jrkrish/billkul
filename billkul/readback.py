"""Read-back: right after a deal voice note arrives, Billkul reads the terms back to the supplier in Hindi
("10 bag, rate Rs 255. Sahi hai?") and keeps the reply as evidence.

The supplier is the other side of the deal, so a reply never sets a number on its own:
- "haan" confirms only values the voice note itself supports (the same plain-code number reading as extract.py);
- a number the supplier sends counts only if it is one the sounds could mean (when Billkul offered options) or one of
  the rates already offered in a supplier question; any other number is shown to the owner and not used;
- what a reply settles goes through the normal answers + redecide path, so the decision engine is unchanged;
- a rate heard in the voice note that matches no recent bill (voice_rate) is still the OWNER's question: the read-back
  showed that heard rate, so a "haan" to it proves nothing about a mishearing.
Limit: a mishearing in the supplier's favour that the supplier then confirms is not caught here.
Only for a voice-note deal with one item (like extract._voice_numbers). Off unless WA_READBACK=1.
"""
from __future__ import annotations

import re

from . import numbers

UNIT_HI = {"peti": "पेटी", "petti": "पेटी", "bag": "बैग", "bags": "बैग", "carton": "कार्टन", "box": "बॉक्स", "bori": "बोरी",
           "bora": "बोरी", "tin": "टिन", "kg": "किलो", "kilo": "किलो", "litre": "लीटर", "packet": "पैकेट", "dozen": "दर्जन"}
# whole words only, in both scripts (voice replies arrive as Devanagari: हा must not match inside कहा, जी inside जीएसटी)
_DEV = "ऀ-ॿ"
YES = re.compile(r"(?<![a-z])(haan|han|haa|ha|hanji|haanji|ji|sahi|sahee|theek|thik|ok|okay|yes|yep|done|bilkul|correct)(?![a-z])|"
                 rf"(?<![{_DEV}])(हाँ|हां|हा|जी|सही|ठीक|बिल्कुल|बिलकुल)(?![{_DEV}])")
NO = re.compile(r"(?<![a-z])(nahi|nahin|nai|no|galat|wrong)(?![a-z])|"
                rf"(?<![{_DEV}])(नहीं|नही|गलत|ग़लत)(?![{_DEV}])")
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _fmt(x: float) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".") if x % 1 else f"{x:,.0f}"


def compose(agreement: dict) -> dict | None:
    """The read-back message for a one-item voice deal, or None. Shows the sound options where Billkul is unsure."""
    lines = agreement.get("lines") or []
    if len(lines) != 1:
        return None
    ln = lines[0]
    unit = UNIT_HI.get(str(ln.get("unit") or "").lower(), ln.get("unit") or "")
    item = ln.get("item_text_roman") or ln.get("item_text") or "सामान"
    shown, ask_opts = {}, {}
    if ln.get("qty_sound_options"):
        ask_opts["qty"] = [float(x) for x in ln["qty_sound_options"]]
        qty_part = f"मात्रा {' या '.join(_fmt(x) for x in ask_opts['qty'])} {unit}?"
    elif ln.get("qty") is not None:
        shown["qty"] = float(ln["qty"])
        qty_part = f"{_fmt(shown['qty'])} {unit}"
    else:
        qty_part = "मात्रा नहीं बताई"
    basis = ln.get("rate_basis")
    if basis == "same_as_last_time":
        rate_part = "रेट पिछली बार वाला"
    elif basis == "to_be_told_later":
        rate_part = "रेट बाद में बताएँगे"
    elif ln.get("rate_sound_options"):
        ask_opts["rate"] = [float(x) for x in ln["rate_sound_options"]]
        rate_part = f"रेट ₹{' या ₹'.join(_fmt(x) for x in ask_opts['rate'])}?"
    elif ln.get("rate") is not None:
        shown["rate"] = float(ln["rate"])
        rate_part = f"रेट ₹{_fmt(shown['rate'])} प्रति {unit}".strip()
    else:
        rate_part = "रेट नहीं बताया"
    tail = "सही है तो 'हाँ' लिखें, नहीं तो सही संख्या लिखें।" if not ask_opts else "सही संख्या लिखें, या सब सही है तो 'हाँ' लिखें।"
    text = f"आपके वॉइस नोट से हमने समझा: {item}, {qty_part}, {rate_part}। {tail}"
    return {"text_hi": text, "item": item, "shown": shown, "options": ask_opts, "rate_basis": basis}


def parse_reply(text: str) -> dict:
    """Plain code only: yes / no words (Roman and Devanagari) and the numbers in the reply (digits and number words)."""
    t = (text or "").translate(DEV_DIGITS).lower()
    nums = {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", t)}
    nums |= {float(v) for v in numbers.read_numbers(t)}
    return {"yes": bool(YES.search(t)), "no": bool(NO.search(t)), "numbers": sorted(nums)}


def interpret(rb: dict, parsed: dict) -> dict:
    """What the reply settles. values = field -> number the supplier confirmed or picked (still to be checked against the
    voice note by gate()); supplier_says = numbers that match nothing Billkul offered (owner sees them, never used)."""
    values, said = {}, []
    for field, opts in rb.get("options", {}).items():
        hits = [o for o in opts if any(abs(o - n) < 0.005 for n in parsed["numbers"])]
        if len(hits) == 1:
            values[field] = hits[0]
    used = set(values.values())
    shown = rb.get("shown", {})
    for n in parsed["numbers"]:
        if n in used or any(abs(n - v) < 0.005 for v in shown.values()):
            continue
        said.append(n)
    if parsed["yes"] and not parsed["no"] and not said:  # "haan, 265" is not a yes to 255
        for field, v in shown.items():
            values.setdefault(field, v)
    if parsed["no"] or said:
        status = "disputed" if not values else "partly_confirmed"
    elif values:
        status = "confirmed"
    else:
        status = "unclear"
    return {"status": status, "values": values, "supplier_says": said, **parsed}


def gate(result: dict, rb_result: dict, transcript: str) -> dict:
    """Answers to write for the bill's open questions. A value counts only if the voice note supports it
    (read exactly or by sound), so the supplier can pick among what was heard but never add a number."""
    def supported(v: float) -> bool:
        return numbers.present(v, transcript) or numbers.sound_present(v, transcript)

    vals = rb_result.get("values", {})
    nums = rb_result.get("numbers", [])
    answers = {}
    for q in result["decision"]["questions"]:
        qid = q["id"]
        if qid.startswith("deal_qty:") and "qty" in vals and supported(vals["qty"]):
            answers[qid] = _fmt(vals["qty"]).replace(",", "")
        elif qid.startswith("deal_rate:") and "rate" in vals and supported(vals["rate"]):
            answers[qid] = _fmt(vals["rate"]).replace(",", "")
        # voice_rate stays with the owner on purpose (live run 2: 255 heard as 250). The read-back showed the heard
        # rate, so a supplier's "haan" to it is circular evidence; it is shown beside the owner's question, never used.
        elif qid.startswith("rate:") and q.get("kind") == "pick_rate":
            # "same rate as last time" with several past rates: the supplier named one of the offered past rates
            hit = [o for o in q["options"] if any(abs(float(o) - n) < 0.005 for n in nums)]
            if len(hit) == 1:
                answers[qid] = hit[0]
    return answers
