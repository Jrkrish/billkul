"""Make the call in plain Python: agreement vs challan (what arrived) vs bill (what was charged).

Models only read and match; every rupee here is computed by code from the extracted records and
rules.yaml, and every check carries the quotes it is based on. Nothing is sent or paid: the output
waits for a person to approve.

GST note (research 30 Nov): a buyer's "debit note" is a commercial claim; under Section 34 only the
supplier issues the GST credit note. So an overcharge = payment held for the disputed amount + a debit
note asking the supplier for a credit note.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from . import memory
from .match import catalog, match, rules, unit_norm
from .sounds import sounds_like

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed"


def _date(s: str | None) -> dt.date | None:
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            return dt.datetime.strptime((s or "").strip(), fmt).date()
        except ValueError:
            pass
    return None


def suppliers() -> dict[str, dict]:
    with open(SEED / "suppliers.csv", encoding="utf-8") as fh:
        return {r["supplier_id"]: r for r in csv.DictReader(fh)}


def history() -> list[dict]:
    """Purchase history: the seed rows, plus the approved bills when the approval server has turned memory on."""
    return memory.history_rows()


def last_rates(supplier_id: str, sku: str, before: dt.date, window_days: int) -> list[dict]:
    rows = [r for r in history() if r["supplier_id"] == supplier_id and r["sku"] == sku]
    rows = [r for r in rows if 0 <= (before - dt.date.fromisoformat(r["date"])).days <= window_days]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def _is_voice(agr: dict) -> bool:
    return str(agr.get("source") or "").lower().endswith((".ogg", ".opus", ".wav", ".mp3", ".m4a"))


def _heard_options(line: dict, past: list[float] = ()) -> list[str]:
    """Prices heard on listening again (spoken_price.py), best first, then recent rates. They are only offered to the owner."""
    return [f"{r:g}" for r in dict.fromkeys([*line["heard_prices"], *past])] if line.get("heard_prices") else []


def _again(line: dict) -> str:
    hp = line.get("heard_prices")
    return f"On listening again it sounds most like Rs {hp[0]:g}. " if hp else ""


def _sku_name(sku: str) -> str:
    return next(r["name"] for r in catalog() if r["sku"] == sku)


def decide(extracted: dict, supplier_id: str, answers: dict | None = None, matcher=None, case_id: str | None = None) -> dict:
    """answers: {question_id: value} given by the shop owner (or relayed from the supplier) in the approval screen.
    case_id: the bill's own case folder name; rows approved from this same bill never confirm it (see _drop_own)."""
    agr, ch, inv = extracted["agreement"], extracted["challan"], extracted["invoice"]
    R = rules()
    sup = suppliers()[supplier_id]
    read_date = _date(inv.get("date"))
    inv_date = read_date or dt.date.today()
    checks, questions, notes = [], [], []
    answers = answers or {}
    used: dict = {}
    extra_claims: list[dict] = []

    def ask(qid: str, text: str, kind: str, options: list | None = None, audience: str = "owner", type_it: bool = False):
        """Return the answer if given; otherwise record an open question and return None."""
        if qid in answers and answers[qid] not in (None, ""):
            used[qid] = answers[qid]
            return answers[qid]
        questions.append({"id": qid, "text": text, "kind": kind, "options": options or [], "audience": audience,
                          **({"type_it": True} if type_it else {})})   # type_it: the options are guesses, another number is fine
        return None

    def _drop_own(rows: list[dict]) -> list[dict]:
        """A bill must not confirm itself: leave out approved rows of this case, and of this supplier's same bill number
        (a copy of the bill in another case). Rows with no case key (seed rows, the eval's simulated row) always stay."""
        bill = (inv.get("invoice_no") or "").strip()
        return [r for r in rows
                if not (case_id and r.get("case") == case_id)
                and not (bill and r.get("source") == "approved_bill"
                         and r.get("supplier_id") == supplier_id and (r.get("invoice_no") or "").strip() == bill)]

    def check(name: str, ok: bool, detail: str, evidence: dict | None = None, amount: float = 0.0):
        checks.append({"check": name, "ok": ok, "detail": detail, "evidence": evidence or {}, "amount": round(amount, 2)})

    # ---- supplier identity (GSTIN on the bill vs supplier master; contact comes from the chat)
    gst_ok = (inv.get("supplier_gstin") or "") == sup["gstin"]
    check("supplier_gstin", gst_ok, f"Bill GSTIN {inv.get('supplier_gstin')} vs {sup['name']} on file {sup['gstin']}",
          {"bill": inv.get("supplier_gstin"), "master": sup["gstin"]})
    if not gst_ok:
        ask("gstin", f"The bill's GSTIN ({inv.get('supplier_gstin')}) is not {sup['name']}'s GSTIN on file. Is this the right supplier?", "yes_no", ["yes", "no"])

    # ---- match every mention to a SKU
    lines: dict[str, dict] = {}
    unmatched = []

    def put(kind: str, text: str, alt: str | None, payload: dict):
        m = (matcher or match)(text, alt)
        payload["match"] = {k: m[k] for k in ("verdict", "sku", "name", "confidence", "why")}
        # proof for the screen (not used by any decision): top candidates with every score, and the margin
        payload["match"].update({k: m[k] for k in ("query", "candidates", "thresholds", "margin", "reranker") if k in m})
        if m["verdict"] == "no_match":
            unmatched.append((kind, text, payload))
            return
        if m["verdict"] == "ask":
            a = ask(f"match:{kind}:{text}", f"Is '{text}' ({kind}) the same as {m['name']}? (confidence {m['confidence']})", "yes_no", ["yes", "no"])
            if a == "no":
                unmatched.append((kind, text, payload))
                return
        lines.setdefault(m["sku"], {"sku": m["sku"], "name": m["name"], "gst_rate_catalog": m["gst_rate"]})[kind] = payload

    for ln in agr.get("lines", []):
        put("agreed", ln["item_text"], ln.get("item_text_roman"), dict(ln))
    for ln in ch.get("lines", []):
        put("received", ln["item_text"], None, dict(ln))
    charges = []
    for ln in inv.get("lines", []):
        if ln.get("qty") in (None, 0):
            charges.append(ln)
        else:
            put("billed", ln["desc"], None, dict(ln))

    # unmatched items: if all three documents mention an unknown item, it is one new product, not three
    for kind, text, payload in unmatched:
        if kind == "billed":
            later = [p for k, t, p in unmatched if k == "agreed" and p.get("rate_basis") == "to_be_told_later"]
            hint = " The chat said its rate would be told later." if later else ""
            a = ask(f"new_item:{text}", f"'{text}' on the bill ({payload.get('qty') or 0:g} x Rs {payload.get('rate') or 0:g}) is not in our catalogue (no match).{hint} Accept this line or reject it?",
                    "accept_reject", ["accept", "reject"])
            check("item_in_catalogue", a == "accept", f"'{text}' not in catalogue" + (f" -> owner: {a}" if a else ""), {"bill": text})
            if a == "reject":
                amt = float(payload.get("amount") or 0)
                gst = float(payload.get("gst_rate") or 0) / 100
                extra_claims.append({"item": f"{text} (rejected: not in catalogue)", "claim_taxable": amt, "gst_rate": gst * 100,
                                     "claim_gst": round(amt * gst, 2), "claim_total": round(amt * (1 + gst), 2)})
    # fix (live WhatsApp run, 2 Dec 2026): a deal line that matched no catalogue item used to vanish, so the owner was
    # asked "was it ordered?" without ever seeing the agreed rate (speech-to-text had turned "ten bag" into "पेन्बेग",
    # and the extra word sank the match). Now the owner is shown the deal line and pairs it with a bill item.
    pairing_open: set[str] = set()
    for kind, text, payload in unmatched:
        if kind != "agreed":
            continue
        roman = payload.get("item_text_roman")
        terms = [f"{payload['qty']:g} {payload.get('unit') or ''}".strip() if payload.get("qty") is not None else "",
                 f"Rs {payload['rate']:g}" if payload.get("rate") is not None else ""]
        said = f"'{text}'" + (f" ({roman})" if roman and roman != text else "") + \
               (f" at {', '.join(t for t in terms if t)}" if any(terms) else "")
        orphans = [s for s, L in lines.items() if L.get("billed") and not L.get("agreed")]
        if not orphans:
            check("deal_item_on_bill", True, f"The deal mentions {said}; it matched no catalogue item and no bill line is left to pair it with",
                  {"agreed": payload.get("evidence")})
            continue
        names = [lines[s]["name"] for s in orphans]
        # added 3 Dec 2026: the papers confirm each other. Speech-to-text writes a brand as it sounded ("Tetral" for
        # Dettol), so the deal line matches nothing, while the bill names the item clearly. If a brand word of the deal
        # sounds like the brand of exactly one unpaired bill item, and like no other catalogue item, pair them.
        # Generic words, number words and shared brands (Tata) never count, so swaps and junk still go to a person.
        cat = {r["sku"]: r for r in catalog()}
        heard = [t for t in (text, roman) if t]
        by_sound = [(s, ev) for s in orphans if s in cat and
                    (ev := sounds_like(heard, cat[s]["names"], [r["names"] for k, r in cat.items() if k != s]))]
        if len(by_sound) == 1:
            pick, ev = by_sound[0]
            payload["match"] = {**payload["match"], "verdict": "paired_by_sound", "sku": pick, "name": lines[pick]["name"],
                                "why": [f"sounds like the bill's item: {ev}"]}
            lines[pick]["agreed"] = payload
            check("deal_paired_by_sound", True, f"The deal mentions {said}; it sounds like {lines[pick]['name']} on the bill ({ev}), "
                  "the only unpaired bill item with that brand", {"agreed": payload.get("evidence")})
            continue
        if len(orphans) == 1:
            a = ask(f"pair:{text}", f"The deal mentions {said}, which matched no catalogue item. Is it the {names[0]} on the bill?",
                    "yes_no", ["yes", "no"])
            pick = orphans[0] if a == "yes" else None
        else:
            a = ask(f"pair:{text}", f"The deal mentions {said}, which matched no catalogue item. Which bill item is it?",
                    "choose", names + ["none"])
            pick = orphans[names.index(a)] if a in names else None
        if a in (None, ""):
            pairing_open.update(orphans)
        elif pick:
            payload["match"] = {**payload["match"], "verdict": "paired_by_owner", "sku": pick, "name": lines[pick]["name"]}
            lines[pick]["agreed"] = payload
    # ---- per-SKU money checks
    tol = R["tolerances"]
    claim_lines, payable_taxable = [], 0.0
    for sku, L in lines.items():
        a, r_, b = L.get("agreed"), L.get("received"), L.get("billed")
        ev = {"agreed": (a or {}).get("evidence"), "received": (r_ or {}).get("evidence"), "billed": (b or {}).get("desc")}
        if not b:
            check("billed", True, f"{L['name']}: agreed/received but not on this bill", ev)
            continue
        if sku in pairing_open:  # one question at a time: first which deal line this bill item belongs to
            check("deal_paired", False, f"{L['name']}: waiting for the owner to pair it with a deal line", ev)
            continue
        not_ordered = False
        num_src = None
        # fix (2 Dec 2026): a qty or rate the model returned that code cannot read in the deal's own words is not used;
        # the owner is asked for it (extract.check_agreement_numbers). Before this, the check was recorded but ignored.
        if a and a.get("number_issues"):
            a = dict(a)
            for field in a["number_issues"]:
                said = a.get("evidence") or a.get("item_text")
                hp = bool(field == "rate" and a.get("heard_prices"))
                ans = ask(f"deal_{field}:{sku}",
                          f"The deal for {L['name']}: Billkul read {field} {a.get(field):g}, but that number is not in the words "
                          f"of the deal (\"{said}\"). {_again(a) if hp else ''}What {field} was agreed?",
                          "pick_rate" if hp else "number", _heard_options(a) if hp else [], type_it=hp)
                check(f"deal_{field}_read", ans is not None,
                      f"{L['name']}: {field} {a.get(field):g} not found in the deal's words" + (f" -> owner: {ans}" if ans is not None else ""), ev)
                a[field] = float(ans) if ans is not None else a.get(field)
                if field == "rate" and ans is not None:
                    num_src = {"kind": "answer", "question": f"deal_rate:{sku}", "asked": "owner"}
            L["agreed"] = a
        if not a:
            ans = ask(f"ordered:{sku}", f"{L['name']} is on the bill but not in the agreement. Was it ordered?", "yes_no", ["yes", "no"])
            check("ordered", ans == "yes", f"{L['name']} billed but no agreement found" + (f" -> owner says {ans}" if ans else ""), ev)
            not_ordered = ans == "no"
        # agreed rate
        agreed_rate, basis = (a or {}).get("rate"), (a or {}).get("rate_basis", "not_mentioned")
        # where the agreed rate came from (shown on the screen and stored with an approved bill; changes no decision)
        src = num_src or ({"kind": "voice_note" if _is_voice(agr) else "chat_deal"} if agreed_rate is not None else None)
        if a and basis == "same_as_last_time":
            past = _drop_own(last_rates(supplier_id, sku, inv_date, R["history"]["same_rate_window_days"]))
            distinct = sorted({float(p["rate"]) for p in past})
            if len(distinct) == 1:
                agreed_rate = distinct[0]
                src = {"kind": "history", "source": past[0].get("source") or "seed_history",
                       "bill_no": past[0]["invoice_no"], "date": past[0]["date"]}
                check("same_as_last_time", True, f"'Same as last time' = ₹{agreed_rate:g} (invoice {past[0]['invoice_no']}, {past[0]['date']})", ev)
            elif len(distinct) > 1:
                opts = "; ".join(f"₹{float(p['rate']):g} on {p['date']} ({p['invoice_no']}{', ' + p['note'] if p['note'] else ''})" for p in past)
                ans = ask(f"rate:{sku}", f"'Rate same as last time' for {L['name']}: there were {len(distinct)} different recent rates: {opts}. Which one was meant?",
                          "pick_rate", [f"{r:g}" for r in distinct], audience="supplier")
                if ans is not None:
                    agreed_rate = float(ans)
                    src = {"kind": "answer", "question": f"rate:{sku}", "asked": "supplier"}
                check("same_as_last_time", ans is not None, f"ambiguous: {opts}" + (f" -> confirmed Rs {float(ans):g}" if ans is not None else ""), ev)
            else:
                ans = ask(f"rate:{sku}", f"'Rate same as last time' for {L['name']}, but no purchase from {sup['name']} in the last {R['history']['same_rate_window_days']} days. What was the rate?",
                          "number", [], audience="supplier")
                if ans is not None:
                    agreed_rate = float(ans)
                    src = {"kind": "answer", "question": f"rate:{sku}", "asked": "supplier"}
        elif a and basis == "to_be_told_later":
            ans = ask(f"rate_later:{sku}", f"Rate for {L['name']} was 'to be told later'. Bill says Rs {b['rate']:g}. Accept this rate?", "accept_reject", ["accept", "reject"])
            if ans == "accept":
                agreed_rate = float(b["rate"])
                src = {"kind": "bill_rate_accepted", "question": f"rate_later:{sku}"}
            check("rate_agreed", ans == "accept", f"rate not agreed in advance; billed Rs {b['rate']:g}" + (f" -> owner: {ans}" if ans else ""), ev)
            not_ordered = not_ordered or ans == "reject"
        # fix (live WhatsApp run 2, 2 Dec 2026): speech-to-text heard "255 wala rate" as "250". The quantity is checked
        # against the challan, but a spoken rate has no second source. So a rate heard in a voice note that matches none
        # of this supplier's recent rates for the item is confirmed by the OWNER (asking the supplier invites the higher
        # billed rate). Limits: a mishearing that lands on a past rate or on the billed rate, or an item with no history, still passes.
        # (3 Dec 2026, set F: the model can return a rate with basis "not_mentioned" and the rate is still used, so the
        # check covers any rate heard in a voice note, except "same as last time" and "to be told later", handled above)
        if a and agreed_rate is not None and basis not in ("same_as_last_time", "to_be_told_later") and _is_voice(agr):
            past = _drop_own(last_rates(supplier_id, sku, inv_date, R["history"]["same_rate_window_days"]))
            distinct = sorted({float(p["rate"]) for p in past})
            # the supplier's own bill showing the heard rate is a second source, so no question then (case02: 440 -> 430)
            if distinct and float(agreed_rate) not in distinct and abs(float(agreed_rate) - float(b["rate"])) > 0.005:
                heard = float(agreed_rate)
                opts = "; ".join(f"Rs {float(p['rate']):g} on {p['date']} ({p['invoice_no']})" for p in past)
                ans = ask(f"voice_rate:{sku}",
                          f"The voice note sounds like Rs {heard:g} for {L['name']} (heard: \"{a.get('evidence', '')}\"), but "
                          f"{sup['name']}'s recent bills for it were {opts}. {_again(a)}Play the voice note: which rate was agreed?",
                          "pick_rate", _heard_options(a, distinct) or [f"{r:g}" for r in sorted({heard, *distinct})], type_it=bool(a.get("heard_prices")))
                if ans is not None:
                    agreed_rate = float(ans)
                    src = {"kind": "answer", "question": f"voice_rate:{sku}", "asked": "owner"}
                check("voice_rate", ans is not None,
                      f"rate heard in the voice note Rs {heard:g} is not a recent rate ({opts})" +
                      (f" -> owner confirmed Rs {float(ans):g}" if ans is not None else ""), ev)
            # fix (3 Dec 2026, voice set F): on real WhatsApp voice notes Whisper dropped "sau" from prices ("barah sau
            # saath", 1,260, came out as "बरा साथ", read as 12), and with no purchase history nothing confirmed the rate,
            # so Billkul held almost the whole bill. Rule: a rate heard only in a voice note never decides money alone.
            # With no recent bill to compare and the bill showing a different rate, the owner plays the note and types it.
            elif not distinct and abs(float(agreed_rate) - float(b["rate"])) > 0.005:
                heard = float(agreed_rate)
                ans = ask(f"voice_rate:{sku}",
                          f"The voice note sounds like Rs {heard:g} for {L['name']} (heard: \"{a.get('evidence', '')}\"), the bill "
                          f"says Rs {float(b['rate']):g}, and there is no recent bill from {sup['name']} to compare. {_again(a)}Play the voice "
                          f"note: what rate was agreed?", "pick_rate" if a.get("heard_prices") else "number", _heard_options(a),
                          type_it=bool(a.get("heard_prices")))
                if ans is not None:
                    agreed_rate = float(ans)
                    src = {"kind": "answer", "question": f"voice_rate:{sku}", "asked": "owner"}
                check("voice_rate", ans is not None,
                      f"rate heard in the voice note Rs {heard:g}, bill Rs {float(b['rate']):g}, no recent bill to confirm it" +
                      (f" -> owner: Rs {float(ans):g}" if ans is not None else ""), ev)
            else:
                # no question: the heard rate is a recent rate, or it is the rate on the bill itself. Record which.
                same = [p for p in past if float(p["rate"]) == float(agreed_rate)]
                if same:
                    p0 = same[0]   # newest first
                    src = {**src, "confirmed_by": {"source": p0.get("source") or "seed_history", "bill_no": p0["invoice_no"], "date": p0["date"]}}
                elif abs(float(agreed_rate) - float(b["rate"])) <= 0.005:
                    src = {**src, "confirmed_by": {"source": "bill", "bill_no": inv.get("invoice_no")}}
        # same fix: a voice deal whose rate was not heard at all is asked, never filled in from the bill (set F, F04)
        if a and agreed_rate is None and basis in ("stated", "not_mentioned") and _is_voice(agr) and \
                not any(q["id"] == f"deal_rate:{sku}" for q in questions):
            ans = ask(f"deal_rate:{sku}", f"The voice note for {L['name']} names no rate that could be read (heard: "
                      f"\"{a.get('evidence', '')}\"). The bill says Rs {float(b['rate']):g}. {_again(a)}Play the voice note: what rate was agreed?",
                      "pick_rate" if a.get("heard_prices") else "number", _heard_options(a), type_it=bool(a.get("heard_prices")))
            if ans is not None:
                agreed_rate = float(ans)
                src = {"kind": "answer", "question": f"deal_rate:{sku}", "asked": "owner"}
            check("deal_rate_heard", ans is not None, f"{L['name']}: no rate heard in the voice note" +
                  (f" -> owner: Rs {float(ans):g}" if ans is not None else ""), ev)
        if a and len(a.get("offers") or []) > 1 and (src or {}).get("kind") != "answer":  # an answer replaces what was heard
            notes.append(f"{L['name']}: rates discussed {a['offers']} -> final ₹{a['rate']:g}")
        billed_qty, billed_rate = float(b["qty"]), float(b["rate"])
        recv_qty = float(r_["qty"]) if r_ and r_.get("qty") is not None else None
        agreed_qty = float(a["qty"]) if a and a.get("qty") is not None else None
        # unit sanity (spoken unit may be misheard; catalogue unit decides)
        units = {k: unit_norm(v.get("unit")) for k, v in (("agreed", a), ("received", r_), ("billed", b)) if v}
        # quantity: bill vs what arrived
        if recv_qty is None:
            ans = ask(f"received:{sku}", f"The delivery slip says \"{r_['qty_unsure']}\" for {L['name']}. How many arrived?" if r_ and r_.get("qty_unsure") else f"No delivery slip line for {L['name']}. How many arrived?", "number")
            recv_qty = float(ans) if ans is not None else None
        if recv_qty is None:
            qty_ok_for_pay = billed_qty
        else:
            short = billed_qty - recv_qty
            check("qty_billed_vs_received", short <= tol["qty_units"],
                  f"{L['name']}: billed {billed_qty:g}, received {recv_qty:g}" + (f" -> {short:g} short" if short > 0 else ""), ev,
                  amount=max(0.0, short) * billed_rate)
            qty_ok_for_pay = min(billed_qty, recv_qty)
        if agreed_qty is not None and recv_qty is not None and recv_qty < agreed_qty:
            notes.append(f"{L['name']}: ordered {agreed_qty:g}, received {recv_qty:g}; {agreed_qty - recv_qty:g} still pending")
        # rate: bill vs agreement
        if agreed_rate is not None:
            over = billed_rate - float(agreed_rate)
            check("rate_billed_vs_agreed", over <= tol["rate_rupees"],
                  f"{L['name']}: billed ₹{billed_rate:g} vs agreed ₹{float(agreed_rate):g}" + (f" (+₹{over:g}/unit)" if over > 0 else ""),
                  ev, amount=max(0.0, over) * qty_ok_for_pay if over > tol["rate_rupees"] else 0.0)
            # fix (after eval set A, e19): within the tolerance the billed rate counts as the agreed rate in the claim too
            pay_rate = billed_rate if over <= tol["rate_rupees"] else float(agreed_rate)
        else:
            pay_rate = billed_rate
        # GST rate sanity vs catalogue HSN rate
        if b.get("gst_rate") is not None and abs(float(b["gst_rate"]) - L["gst_rate_catalog"]) > 0.01:
            check("gst_rate", False, f"{L['name']}: billed GST {b['gst_rate']:g}% vs catalogue {L['gst_rate_catalog']:g}%", ev)
        allowed = 0.0 if not_ordered else qty_ok_for_pay * pay_rate
        claim = billed_qty * billed_rate - allowed
        gst = float(b.get("gst_rate") or 0) / 100
        payable_taxable += allowed
        if claim > 0.005:
            claim_lines.append({"sku": sku, "item": L["name"], "billed_qty": billed_qty, "billed_rate": billed_rate,
                                "allowed_qty": qty_ok_for_pay, "allowed_rate": pay_rate, "claim_taxable": round(claim, 2),
                                "gst_rate": gst * 100, "claim_gst": round(claim * gst, 2), "claim_total": round(claim * (1 + gst), 2)})
        L["units"] = units
        L["result"] = {"billed": billed_qty * billed_rate, "allowed": allowed, "claim": round(claim, 2),
                       "agreed_rate": float(agreed_rate) if agreed_rate is not None else None,
                       "rate_source": src if agreed_rate is not None else None, "not_ordered": not_ordered}

    # ---- terms: credit days and freight
    agreed_days = agr.get("credit_days")
    days_word, days_ev = "agreed", agr.get("evidence")
    if agreed_days is None:
        agreed_days = int(sup["default_credit_days"])
        notes.append(f"Credit days not stated in the deal; using {sup['name']}'s usual {agreed_days} days")
        # fix (2 Dec 2026): the deal quote was shown as evidence for days it never stated
        days_word, days_ev = "usual terms on file", f"usual terms on file: {agreed_days} days"
    bill_days = inv.get("credit_days")
    if bill_days is not None:
        check("credit_days", bill_days >= agreed_days - R["tolerances"]["credit_days_shorter"],
              f"Bill says {bill_days} days, {days_word} {agreed_days} days", {"agreed": days_ev, "billed": f"{bill_days} days"})
    # Freight from ONE source: the parsed freight field if set, else freight-like charge lines (never both).
    FREIGHT_WORDS = ("FREIGHT", "TRANSPORT", "BHADA", "CARTAGE", "DELIVERY CHARGE")
    is_freight = [c for c in charges if any(w in str(c.get("desc", "")).upper() for w in FREIGHT_WORDS)]
    freight_billed = float(inv.get("freight") or 0) or sum(float(c.get("amount") or 0) for c in is_freight)
    # Any other charge (hammali, loading, packing...) that the deal never mentioned becomes a question, not a silent payment.
    for c in charges:
        if c in is_freight:
            continue
        amt = float(c.get("amount") or 0)
        ans = ask(f"charge:{c.get('desc')}", f"The bill adds '{c.get('desc')}' Rs {amt:g}, which the deal never mentioned. Accept it?", "accept_reject", ["accept", "reject"])
        check("extra_charge", ans == "accept", f"'{c.get('desc')}' Rs {amt:g} not in the agreement" + (f" -> owner: {ans}" if ans else ""),
              {"billed": c.get("desc")}, amount=0 if ans == "accept" else amt)
        if ans == "reject":
            extra_claims.append({"item": f"{c.get('desc')} (charge not agreed)", "claim_total": amt})
    freight_claim = 0.0
    if freight_billed > 0:
        if agr.get("freight_by") == "supplier":
            freight_claim = freight_billed
            check("freight", False, f"₹{freight_billed:g} freight billed, but the supplier agreed to pay transport",
                  {"agreed": agr.get("evidence"), "billed": f"freight ₹{freight_billed:g}"}, amount=freight_billed)
        elif agr.get("freight_by") == "not_mentioned":
            ans = ask("freight", f"Rs {freight_billed:g} freight is on the bill; the deal didn't say who pays transport. Accept it?", "accept_reject", ["accept", "reject"])
            if ans == "reject":
                freight_claim = freight_billed
    # ---- totals and the proposed action
    claim_lines += extra_claims
    claim_total = round(sum(c["claim_total"] for c in claim_lines) + freight_claim, 2)
    invoice_total = float(inv.get("total") or 0)
    due = inv_date + dt.timedelta(days=agreed_days)
    if questions:
        status = "needs_answer"
    elif claim_total > 0:
        status = "hold_and_claim"
    else:
        status = "pay"
    out = {
        "status": status,
        "supplier": {"id": supplier_id, "name": sup["name"], "language": sup["language"]},
        "invoice": {"no": inv.get("invoice_no"), "date": inv.get("date"), "total": invoice_total,
                    "date_read": read_date.isoformat() if read_date else None},
        "lines": list(lines.values()),
        "checks": checks,
        "questions": questions,
        "answers_used": used,
        "notes": notes,
        "requires_approval": True,
    }
    if claim_total > 0:
        out["debit_note"] = {
            "type": "debit_note_commercial_claim",
            "against_invoice": inv.get("invoice_no"),
            "lines": claim_lines + ([{"item": "Freight billed contrary to agreement", "claim_total": freight_claim}] if freight_claim else []),
            "total": claim_total,
            "request": "Please issue a GST credit note for this amount (Section 34: the supplier issues the credit note).",
        }
    out["payment_voucher"] = {
        "pay_to": sup["name"], "invoice": inv.get("invoice_no"),
        "amount": round(invoice_total - claim_total, 2), "withheld": claim_total,
        "due_date": due.isoformat(), "credit_days_used": agreed_days, "credit_days_source": "agreed" if days_word == "agreed" else "usual",
        "status": "draft_waiting_for_answers" if questions else "draft_waiting_for_approval",
    }
    return out
