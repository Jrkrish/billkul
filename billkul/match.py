"""Match messy item names (agreement, challan, invoice) to catalogue SKUs, with a confidence and a verdict.

Retrieve: bge-m3 dense similarity + character fuzzy score over each SKU's names (English, Devanagari,
invoice abbreviation, aliases). Rerank the top candidates with Qwen3-Reranker. Verdict from rules.yaml:
matched / ask (person confirms) / no_match. The model never picks silently: low confidence -> ask.
"""
from __future__ import annotations

import csv
import difflib
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from sie_sdk.types import Item

from . import sie

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "seed"
EMBED = "BAAI/bge-m3"
RERANK = "Qwen/Qwen3-Reranker-4B"  # 0.6B scored pack-size variants ~equal (30 Nov test); 4B separates better
INSTRUCTION = "Given a product name written by an Indian shopkeeper or supplier, judge whether the catalogue entry is the same product and pack size."

UNIT_MAP = {  # spoken / printed unit -> canonical
    "peti": "peti", "पेटी": "peti", "पेती": "peti", "box": "peti", "case": "peti", "cs": "peti",
    "carton": "carton", "ctn": "carton", "कार्टन": "carton", "कार्टुन": "carton",
    "bori": "bori", "बोरी": "bori", "bag": "bori", "bags": "bori", "katta": "bori", "कट्टा": "bori",
    "poori": "bori?", "पूरी": "bori?",  # common speech-to-text slip for bori; needs the challan/SKU to confirm
    "tin": "tin", "टिन": "tin", "dabba": "tin", "डब्बा": "tin",
    "packet": "packet", "pkt": "packet", "pack": "packet", "पैकेट": "packet",
}


def unit_norm(u: str | None) -> str | None:
    if not u:
        return None
    return UNIT_MAP.get(u.strip().lower().rstrip("."), u.strip().lower())


@lru_cache(maxsize=1)
def catalog() -> list[dict]:
    with open(SEED / "catalog.csv", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["names"] = [r["name"], r["name_hi"], r["invoice_abbrev"], *[a for a in r["aliases"].split("|") if a]]
        r["doc"] = f"{r['name']} | {r['name_hi']} | {r['invoice_abbrev']} | unit: {r['unit']} | also called: {r['aliases'].replace('|', ', ')}"
    return rows


@lru_cache(maxsize=1)
def rules() -> dict:
    return yaml.safe_load((SEED / "rules.yaml").read_text(encoding="utf-8"))


def _embed(texts: list[str]) -> np.ndarray:
    out = sie.cached("encode", EMBED, {"texts": texts},
                     lambda: sie.client().encode(EMBED, [Item(text=t) for t in texts], provision_timeout_s=sie.WAIT_S))
    out = out if isinstance(out, list) else [out]
    m = np.array([o["dense"] for o in out], dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


@lru_cache(maxsize=1)
def _catalog_vectors() -> tuple[np.ndarray, list[int]]:
    names, owner = [], []
    for i, r in enumerate(catalog()):
        for n in r["names"]:
            names.append(n)
            owner.append(i)
    tok = sie.current_tag.set("setup_catalogue_index")  # one-time cost, metered apart from per-deal cost
    stok = sie.current_step.set("catalogue index (one time)")
    try:
        return _embed(names), owner
    finally:
        sie.current_step.reset(stok)
        sie.current_tag.reset(tok)


def _fuzzy(a: str, b: str) -> float:
    a, b = re.sub(r"\W+", " ", a.lower()).strip(), re.sub(r"\W+", " ", b.lower()).strip()
    spaced = difflib.SequenceMatcher(None, a, b).ratio()
    # fix (after eval set A, e20): PDF text can lose spaces ("TATATEAGOLD 1KG"), so also compare without spaces
    squashed = difflib.SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio()
    return max(spaced, squashed)


def retrieve(query: str, k: int = 8) -> list[tuple[int, float]]:
    vecs, owner = _catalog_vectors()
    q = _embed([query])[0]
    sims = vecs @ q
    best: dict[int, float] = {}
    for j, s in enumerate(sims):
        i = owner[j]
        best[i] = max(best.get(i, -1.0), float(s))
    for i, r in enumerate(catalog()):  # fuzzy over every name, catches abbreviations like 'MAGGI NDL 12X70G'
        f = max(_fuzzy(query, n) for n in r["names"])
        best[i] = max(best.get(i, -1.0), 0.5 * best.get(i, 0) + 0.5 * f)
    return sorted(best.items(), key=lambda x: -x[1])[:k]


def _prob(x: float) -> float:
    """Reranker scores may be logits or probabilities; map to 0..1."""
    return x if 0.0 <= x <= 1.0 else 1 / (1 + math.exp(-x))


def rerank(query: str, cands: list[int]) -> list[tuple[int, float]]:
    docs = [catalog()[i]["doc"] for i in cands]
    out = sie.cached("score", RERANK, {"q": query, "docs": docs, "ins": INSTRUCTION},
                     lambda: sie.client().score(RERANK, Item(text=query), [Item(text=d) for d in docs],
                                                instruction=INSTRUCTION, provision_timeout_s=sie.WAIT_S))
    res = []
    for s in out.get("scores", []):
        idx = int(str(s.get("item_id", "item-0")).split("-")[-1])
        res.append((cands[idx], _prob(float(s.get("score")))))
    return sorted(res, key=lambda x: -x[1])


# ---------------------------------------------------------------- plain-code checks on top of the reranker
_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|kilo|g|gm|gram|l|ltr|litre|liter|ml)\b", re.I)
_UNIT_CANON = {"kg": "kg", "kilo": "kg", "g": "g", "gm": "g", "gram": "g", "l": "l", "ltr": "l", "litre": "l", "liter": "l", "ml": "ml"}
VARIANT_WORDS = {"lite", "gold", "classic", "family", "chhota", "small", "active", "original", "strong"}
SIZE_WORDS = {"bada": "large", "बड़ा": "large", "big": "large", "chhota": "small", "छोटा": "small", "small": "small"}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s.lower())).strip()


def sizes(text: str) -> set[str]:
    """Pack-size tokens: '15 ltr' -> '15l', '12X70G' -> {'12x', '70g'}, '12 wala' -> '12x'."""
    t = text.lower().replace("×", "x")
    out = {f"{float(n):g}{_UNIT_CANON[u.lower()]}" for n, u in _SIZE.findall(t)}
    out |= {f"{n}x" for n in re.findall(r"\b(\d+)\s*x\s*\d", t)}
    out |= {f"{n}x" for n in re.findall(r"\b(\d+)\s*(?:wala|वाला|pack|pc|pcs)\b", t)}
    out |= {f"{n}x" for n in re.findall(r"pack of (\d+)", t)}
    return out


def _dims(tokens: set[str]) -> dict[str, set[str]]:
    d: dict[str, set[str]] = {}
    for tok in tokens:
        d.setdefault(re.sub(r"[\d.]", "", tok), set()).add(tok)
    return d


def code_checks(query: str, sku: dict) -> tuple[float, list[str]]:
    """Score adjustment and reasons. Conflicting pack size is a strong penalty."""
    adj, why = 0.0, []
    qn = _norm(query)
    names = [_norm(n) for n in sku["names"]]
    qs_ = qn.replace(" ", "")
    if any(n and (n in qn or qn in n) and len(min(n, qn, key=len)) >= 6 for n in names):
        adj += 0.15
        why.append("name/alias/invoice code matches")
    elif any(n and len(n.replace(" ", "")) >= 6 and (n.replace(" ", "") in qs_ or qs_ in n.replace(" ", "")) for n in names):
        adj += 0.15
        why.append("name matches ignoring spaces")
    qs, ss = _dims(sizes(query)), _dims(sizes(" ".join(sku["names"]) + " " + sku["pack"]))
    for dim, vals in qs.items():
        if dim in ss:
            if vals & ss[dim]:
                adj += 0.10
                why.append(f"pack size {', '.join(sorted(vals))} matches")
            else:
                adj -= 0.40
                why.append(f"pack size {', '.join(sorted(vals))} conflicts with {', '.join(sorted(ss[dim]))}")
    qwords, swords = set(qn.split()), set(_norm(sku["name"]).split())
    for w in (VARIANT_WORDS & swords) - qwords:
        adj -= 0.05
        why.append(f"variant '{w}' not mentioned")
    qsize = {SIZE_WORDS[w] for w in qwords if w in SIZE_WORDS}
    alias_size = {SIZE_WORDS[w] for n in names for w in n.split() if w in SIZE_WORDS}
    if qsize and alias_size:
        if qsize & alias_size:
            adj += 0.10
            why.append("size word matches")
        else:
            adj -= 0.30
            why.append("size word conflicts")
    return adj, why


def match(query: str, also: str | None = None) -> dict:
    """query: item text as written/said. also: an alternative spelling (e.g. the Roman version).
    Verdict: matched (sure), ask (a person confirms), no_match (not in the catalogue)."""
    q = query if not also or also == query else f"{also} ({query})"
    found = retrieve(q)
    first = dict(found)  # retrieval score per catalogue row (bge-m3 cosine blended with fuzzy name match)
    cands = [i for i, _ in found]
    ranked = rerank(q, cands)
    scored = []
    for i, p in ranked:
        adj, why = code_checks(q, catalog()[i])
        scored.append((i, p, p + adj, why))
    scored.sort(key=lambda x: -x[2])
    top_i, top_p, top_s, why = scored[0]
    second_s = scored[1][2] if len(scored) > 1 else 0.0
    th = rules()["matching"]
    if top_p < th["ask_score"]:
        verdict = "no_match"
    elif top_s >= th["accept_score"] and top_s - second_s >= 0.10:
        verdict = "matched"
    else:
        verdict = "ask"
    sku = catalog()[top_i]
    shown = [{"sku": catalog()[i]["sku"], "name": catalog()[i]["name"], "retrieval": round(first.get(i, 0.0), 3),
              "reranker": round(p, 3), "final": round(s, 3), "why": w} for i, p, s, w in scored[:4]]
    return {"query": q, "verdict": verdict, "candidates": shown,
            "thresholds": {"accept": th["accept_score"], "ask": th["ask_score"], "margin": 0.10}, "sku": sku["sku"] if verdict != "no_match" else None,
            "name": sku["name"] if verdict != "no_match" else None,
            # fix (after eval set A, e20): a near tie with the runner-up must not display as 100% sure
            "confidence": round(min(1.0, max(0.0, top_s)) * min(1.0, 0.5 + (top_s - second_s) / 0.6), 3),
            "reranker": round(top_p, 3), "why": why, "margin": round(top_s - second_s, 3),
            "runner_up": {"sku": catalog()[scored[1][0]]["sku"], "score": round(second_s, 3)} if len(scored) > 1 else None,
            "catalog_unit": sku["unit"], "gst_rate": float(sku["gst_rate"])}
