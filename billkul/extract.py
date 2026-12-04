"""Turn read text into typed records.

- Agreement (Hinglish voice/chat): Qwen3.8-27B on SIE with a strict JSON Schema. gliner2 is en/fr/es only,
  so it is not used on Hinglish (research 30 Nov). The model must quote its evidence; Python checks the
  quote and the numbers are present in the source text.
- Invoice (English PDF): the docling table is parsed in plain Python (code does lookups and sums); header
  fields come from regex; Qwen is only a fallback when the table can't be parsed.
- Challan (photo OCR, often handwritten Hinglish): Qwen with a JSON Schema, evidence-checked.
"""
from __future__ import annotations

import json
import re
import unicodedata

from . import numbers, sie

LLM = "Qwen/Qwen3.8-27B-FP8"

AGREEMENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["supplier_mention", "lines", "credit_days", "freight_by", "gst", "evidence"],
    "properties": {
        "supplier_mention": {"type": "string", "description": "how the supplier is named, e.g. 'Gupta ji'"},
        "lines": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["item_text", "item_text_roman", "qty", "unit", "rate", "rate_basis", "offers", "evidence"],
            "properties": {
                "item_text": {"type": "string", "description": "product exactly as said"},
                "item_text_roman": {"type": "string", "description": "the same product in Roman letters, English brand spelling"},
                "qty": {"type": ["number", "null"]},
                "unit": {"type": ["string", "null"], "description": "peti, carton, bori, tin, packet, katta..."},
                "rate": {"type": ["number", "null"], "description": "FINAL agreed rate per unit in rupees; null if not stated"},
                "rate_basis": {"type": "string", "enum": ["stated", "same_as_last_time", "to_be_told_later", "not_mentioned"]},
                "offers": {"type": "array", "items": {"type": "number"}, "description": "every rate mentioned for this item, in the order said"},
                "evidence": {"type": "string", "description": "the exact words from the text that state qty and rate"},
            }}},
        "credit_days": {"type": ["integer", "null"], "description": "agreed days to pay; null if not stated"},
        "freight_by": {"type": "string", "enum": ["supplier", "buyer", "not_mentioned"]},
        "gst": {"type": "string", "enum": ["extra", "included", "not_mentioned"]},
        "evidence": {"type": "string", "description": "exact words stating credit days, freight and GST"},
    },
}

CHALLAN_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["supplier_mention", "lines", "date", "notes"],
    "properties": {
        "supplier_mention": {"type": ["string", "null"]},
        "date": {"type": ["string", "null"]},
        "lines": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["item_text", "qty", "unit", "evidence"],
            "properties": {"item_text": {"type": "string"}, "qty": {"type": ["number", "null"]},
                           "unit": {"type": ["string", "null"]}, "evidence": {"type": "string"}}}},
        "notes": {"type": ["string", "null"], "description": "remarks such as shortage or damage, e.g. '2 peti kam'"},
    },
}

# General rules only. Do not add phrases copied from demo or eval cases (keeps measured accuracy honest).
SYSTEM = (
    "You extract facts from Indian purchase conversations and delivery slips. Text may be Hindi (Devanagari), "
    "Roman Hinglish or English, possibly from speech-to-text with misspellings. Rules: "
    "(1) When a value is negotiated, rate/qty is the FINAL agreed value and `offers` lists every rate mentioned "
    "for that item in the order said. "
    "(2) Freight: wording that transport is on the other party's side/cost means the supplier pays; wording that "
    "transport is separate/extra/on us means the buyer pays; otherwise not_mentioned. "
    "(3) If the rate is referred to a previous purchase instead of stated, rate_basis is same_as_last_time and "
    "rate is null. If the rate is deferred to later, rate_basis is to_be_told_later and rate is null. "
    "(4) Numbers may be spoken as Hindi/Urdu words; convert them to digits. "
    "(5) Speech-to-text may turn a brand or product name into a word that looks like a person's name or "
    "misspell it; keep such words in item_text. item_text must include brand/product words, not only size words. "
    "(6) item_text_roman is the same item written in Roman letters with normal English brand spelling. "
    "(7) Never invent values: use null when not stated. Evidence must be copied from the text."
)


def _llm_json(task: str, text: str, schema: dict, max_tokens: int = 900) -> dict | None:
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"{task}\n\nTEXT:\n{text}"}]
    rf = {"type": "json_schema", "json_schema": {"name": "record", "schema": schema, "strict": True}}
    reply = sie.cached("chat", LLM, {"msgs": msgs, "rf": rf},
                       lambda: sie.client().chat_completions(LLM, msgs, max_tokens=max_tokens, temperature=0.0,
                                                             response_format=rf, provision_timeout_s=sie.WAIT_S))
    content = reply["choices"][0]["message"]["content"]
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        # fix (3 Dec 2026, voice set F): the model looped on one character until its length limit, so its JSON was cut
        # off mid-escape and the whole bill crashed. First try escaping stray backslashes; if it still does not parse,
        # nothing in it can be trusted: return None and the caller treats the paper as unreadable (a person is asked).
        fixed = re.sub(r'\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})', r"\\\\", content)
        try:
            return json.loads(fixed)
        except json.JSONDecodeError:
            return None


def _squash(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").casefold()
    return re.sub(r"[\s\W_]+", "", s)


def evidence_ok(evidence: str, source: str) -> bool:
    """Evidence counts only if every quoted piece appears in the source (spacing and punctuation ignored).
    Pieces may be joined with '...' when the model quotes several messages."""
    src = _squash(source)
    pieces = [_squash(p) for p in re.split(r"\.\.\.|…", evidence or "")]
    pieces = [p for p in pieces if p]
    return bool(pieces) and all(p in src for p in pieces)


def numbers_in(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text or "")}


def extract_agreement(read: dict, supplier_name: str | None = None) -> dict:
    """read: output of read_voice/read_chat. Uses both Devanagari and Roman transcripts when present.
    supplier_name comes from the WhatsApp contact, not from speech."""
    source = read["text"] + ("\n[Roman transcript]\n" + read["text_roman"] if read.get("text_roman") else "")
    task = "Extract the purchase agreement the BUYER made with the SUPPLIER."
    if supplier_name:
        task += (f" The supplier is {supplier_name} (known from the chat contact), so a person-like word that is not "
                 "the supplier is probably part of a product name.")
    rec = _llm_json(task, source, AGREEMENT_SCHEMA)
    unreadable = rec is None
    if unreadable:  # unreadable model answer: no terms at all, so every bill line becomes a question for a person
        rec = {"supplier_mention": None, "lines": [], "credit_days": None, "freight_by": "not_mentioned", "gst": "not_mentioned",
               "evidence": "", "issues": []}
    check_agreement_numbers(rec, source, voice_text=read["text"] if read.get("kind") == "voice" else None)
    if unreadable:
        rec["issues"].append("the deal could not be read: the model's answer was cut off")
    rec["evidence_found"] = evidence_ok(rec.get("evidence", ""), source)
    rec["source"] = read["source"]
    return rec


def _unique(cands: list[set[float]]) -> float | None:
    return next(iter(cands[0])) if len(cands) == 1 and len(cands[0]) == 1 else None


def _voice_numbers(rec: dict, voice_text: str) -> None:
    """fix (voice set D, 2 Dec 2026): Whisper hears the sounds of spoken numbers but spells them as said ("अत्तारा सा"
    for attharah sau, 1800), and the model then reads those spellings wrongly (800). For a voice note with one item,
    a number code reads cleanly by sound (one phrase, one value, joined to "रेट" or a unit) replaces the model's;
    a model number that is not among the sound readings at all is flagged, and the owner is asked."""
    lines = rec["lines"]
    if len(lines) != 1:
        return
    ln = lines[0]
    for field, finder in (("rate", numbers.rate_candidates), ("qty", numbers.qty_candidates)):
        cands = finder(voice_text)
        code = _unique(cands)
        v = ln.get(field)
        if code is None and cands and v is not None and not any(abs(float(v) - c) < 0.001 for s in cands for c in s):
            # code hears the phrase as e.g. 720 or 6020; the model's 20 is neither (set D T08): ask
            ln["number_issues"].append(field)
            ln[f"{field}_sound_options"] = sorted({c for s in cands for c in s})
            continue
        if code is not None and (v is None or abs(float(v) - code) > 0.001):
            ln.setdefault(f"{field}_model", v)
            ln[field], ln[f"{field}_fixed_by_sound"] = code, True
            ln.pop("qty_dropped_not_stated", None) if field == "qty" else None


def check_agreement_numbers(rec: dict, source: str, voice_text: str | None = None) -> dict:
    """fix (2 Dec 2026, after reading set C): the model turned spoken number words into wrong digits ("pachees" 25
    -> 50, "tees" 30 -> 3, "bees" 20 -> 2). Code now reads the numbers (billkul/numbers.py):
    - a qty the code can't find in the source is replaced by the one count written next to a unit (peti, carton,
      bori...) in the line's own quote, when the quote is really in the source and that count is unambiguous;
    - any qty or rate still not found in the source is recorded per line (`number_issues`), and the decision
      step asks the owner instead of using it."""
    issues = []
    for ln in rec["lines"]:
        ln["evidence_found"] = evidence_ok(ln.get("evidence", ""), source)
        ln["number_issues"] = []
        q = ln.get("qty")
        if q is not None and not numbers.present(q, source):
            first = re.split(r"\.\.\.|…", ln.get("evidence") or "")[0]
            counts = numbers.counts_by_unit(first) if ln["evidence_found"] else []
            if len(counts) == 1:
                ln["qty_model"], ln["qty"], ln["qty_fixed_by_code"] = q, counts[0], True
            elif not counts:
                # no count next to a unit in the line's own words: the model's number is not a stated term (set C c10:
                # it invented "1"). Dropped, not used and not asked: the challan gives the quantity received.
                ln["qty_model"], ln["qty"], ln["qty_dropped_not_stated"] = q, None, True
    if voice_text:
        _voice_numbers(rec, voice_text)
    for ln in rec["lines"]:
        for field in ("qty", "rate"):
            v = ln.get(field)
            if ln.get(f"{field}_fixed_by_sound"):
                continue
            if field in ln["number_issues"]:
                issues.append(f"{field} {v:g} for '{ln['item_text']}' is not one of the readings by sound")
                continue
            if v is not None and not numbers.present(v, source) and not (voice_text and numbers.sound_present(v, voice_text)):
                msg = f"{field} {v:g} for '{ln['item_text']}' not found in the source text"
                ln["number_issues"].append(field)
                issues.append(msg)
    rec["issues"] = issues
    return rec


# Spoken Hindi numbers 1-50 (used only to verify a number the model returned is really in the source).
_HI_WORDS = ("ek do teen char paanch chhah saat aath nau das gyarah barah terah chaudah pandrah solah satrah "
             "atharah unnis bees ikkis baais teis chaubis pachchees chhabbis sattais atthais untees tees iktees "
             "battees taintees chauntees paintees chhattees saintees adtees untaalis chaalis iktaalis bayaalis "
             "taintaalis chavaalis paintaalis chhiyaalis saintaalis adtaalis unchaas pachaas").split()
_HI_DEV = ("एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस "
           "चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
           "चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास").split()
HINDI_NUM = {i + 1: [_HI_WORDS[i], _HI_DEV[i]] for i in range(50)}


def _hindi_number_present(v: float, source: str) -> bool:
    s = source.casefold()
    return any(w in s for w in HINDI_NUM.get(int(v), []))


def extract_challan(read: dict) -> dict:
    rec = _llm_json("Extract what was DELIVERED according to this delivery slip / challan.", read["text"], CHALLAN_SCHEMA, 600)
    if rec is None:  # unreadable model answer: nothing counts as received, so nothing is paid without a person
        rec = {"supplier_mention": None, "date": None, "notes": "the slip could not be read: the model's answer was cut off", "lines": []}
    for ln in rec["lines"]:
        ln["evidence_found"] = evidence_ok(ln.get("evidence", ""), read["text"])
        # fix (after eval set A, e25): the quantity must be a number written on that line. The model once
        # subtracted a "2 carton kam" note from "18 carton" and returned 16. Code restores the written number.
        # Find the slip line that names this item (spacing/case ignored) and take the number written on it.
        item = _squash(ln.get("item_text") or "")
        src_lines = [s for s in read["text"].splitlines() if item and item in _squash(s)]
        line_nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", re.sub(r"\(.*?\)", "", src_lines[0]))] if src_lines else []
        if ln.get("qty") is not None and line_nums and float(ln["qty"]) not in line_nums:
            ln["qty_model"] = ln["qty"]
            ln["qty"] = line_nums[-1]
            ln["qty_fixed_by_code"] = True
    rec["source"] = read["source"]
    return rec


# ---------------------------------------------------------------- invoice (plain code first)
def _num(s: str) -> float | None:
    s = (s or "").replace(",", "").replace("₹", "").strip().rstrip("%")
    try:
        return float(s)
    except ValueError:
        return None


INVOICE_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["supplier_name", "supplier_gstin", "invoice_no", "date", "credit_days", "lines", "freight", "taxable", "tax", "total"],
    "properties": {
        "supplier_name": {"type": ["string", "null"]}, "supplier_gstin": {"type": ["string", "null"]},
        "invoice_no": {"type": ["string", "null"]}, "date": {"type": ["string", "null"]},
        "credit_days": {"type": ["integer", "null"], "description": "payment terms in days, e.g. 'Net 15' -> 15"},
        "lines": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["desc", "hsn", "qty", "unit", "rate", "gst_rate", "amount"],
            "properties": {"desc": {"type": "string"}, "hsn": {"type": ["string", "null"]}, "qty": {"type": ["number", "null"]},
                           "unit": {"type": ["string", "null"]}, "rate": {"type": ["number", "null"]},
                           "gst_rate": {"type": ["number", "null"], "description": "percent"}, "amount": {"type": ["number", "null"]}}}},
        "freight": {"type": ["number", "null"], "description": "freight/transport charge billed, 0 if none"},
        "taxable": {"type": ["number", "null"]}, "tax": {"type": ["number", "null"]}, "total": {"type": ["number", "null"]},
    },
}
CREDIT_PATTERNS = (r"Payment:?\s*(\d+)\s*days", r"Net\s*(\d+)", r"due\s+(?:in|within)\s+(\d+)\s*days",
                   r"within\s+(\d+)\s*days", r"credit(?:\s+period)?:?\s*(\d+)\s*days")


def extract_invoice(read: dict) -> dict:
    """Plain-code parse first (cheap, exact). If the table can't be parsed or the sums don't add up,
    fall back to Qwen3.8 with a JSON Schema and re-check the sums in Python."""
    md, text = read.get("markdown", ""), read["text"]
    rec: dict = {"source": read["source"], "method": "table_parse", "lines": []}
    m = re.search(r"Invoice\s*(?:No\.?|Number|#):?\s*\**\s*([A-Z0-9][A-Z0-9/\-]+)", text, re.I)
    rec["invoice_no"] = m.group(1) if m else None
    m = re.search(r"Date:?\s*(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})", text, re.I)
    rec["date"] = m.group(1) if m else None
    m = re.search(r"GSTIN:?\s*([0-9A-Z]{15})", text)
    rec["supplier_gstin"] = m.group(1) if m else None
    rec["supplier_name"] = text.splitlines()[0].strip().lstrip("#").strip() if text else None
    rec["credit_days"] = next((int(m.group(1)) for p in CREDIT_PATTERNS if (m := re.search(p, text, re.I))), None)
    rec["freight"] = 0.0
    for row in _table_rows(md):
        cells = [c.strip() for c in row]
        if len(cells) >= 8 and cells[0].isdigit():
            rec["lines"].append({"line": int(cells[0]), "desc": cells[1], "hsn": cells[2], "qty": _num(cells[3]),
                                 "unit": cells[4], "rate": _num(cells[5]), "gst_rate": _num(cells[6]), "amount": _num(cells[7])})
        elif len(cells) >= 8 and "FREIGHT" in cells[1].upper():
            rec["freight"] = _num(cells[7]) or 0.0
        elif len(cells) >= 8 and not cells[0] and cells[1] and _num(cells[7]) is not None and \
                not re.search(r"taxable|cgst|sgst|igst|total", cells[1], re.I):
            # fix (after eval set A, e11): a charge row such as HAMMALI / LOADING has no line number; keep it as a
            # no-quantity charge line so the decision step asks about it instead of silently paying it.
            rec["lines"].append({"line": None, "desc": cells[1], "hsn": cells[2] or None, "qty": None, "unit": None,
                                 "rate": None, "gst_rate": _num(cells[6]), "amount": _num(cells[7])})
        else:  # summary rows; docling may merge cells and repeat "Taxable value 21800.00" in every cell
            joined = " ".join(cells)
            for key, pat in (("taxable", r"taxable value\s*([\d,]+\.?\d*)"), ("tax", r"(?:cgst|sgst|igst)[^\d]*([\d,]+\.?\d*)"),
                             ("total", r"\btotal\b\s*([\d,]+\.?\d*)")):
                m = re.search(pat, joined, re.I)
                if m and key not in rec:
                    rec[key] = _num(m.group(1))
                    break
    rec["arithmetic_ok"] = _sums_ok(rec)
    if not rec["lines"] or not rec["arithmetic_ok"]:
        llm = _llm_json("Extract this supplier tax invoice. Copy numbers exactly as printed.", md or text, INVOICE_SCHEMA, 1200)
        if llm is None:  # unreadable fallback: keep the table parse, marked as not adding up, so a person checks it
            rec.update({"method": "table_parse_unchecked", "arithmetic_ok": False})
            return rec
        llm.update({"source": read["source"], "method": "llm_fallback"})
        llm["freight"] = llm.get("freight") or 0.0
        llm["arithmetic_ok"] = _sums_ok(llm)
        return llm
    return rec


def _sums_ok(rec: dict) -> bool:
    """Code does sums: each line qty x rate = amount, and lines add up to the taxable value."""
    lines = rec.get("lines") or []
    if not lines:
        return False
    for ln in lines:
        if None not in (ln.get("qty"), ln.get("rate"), ln.get("amount")) and abs(ln["qty"] * ln["rate"] - ln["amount"]) > 1:
            return False
    calc = sum((ln.get("qty") or 0) * (ln.get("rate") or 0) for ln in lines)
    return rec.get("taxable") is None or abs(calc - rec["taxable"]) < 1


def _table_rows(md: str) -> list[list[str]]:
    rows = []
    for line in md.splitlines():
        if line.strip().startswith("|") and not re.match(r"^\|\s*-", line.strip()):
            rows.append(line.strip().strip("|").split("|"))
    return rows
