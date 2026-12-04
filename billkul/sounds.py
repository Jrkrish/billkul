"""Does a misheard product name sound like a catalogue item? Plain code, no model.

Used in one place only (decide.py, pairing): a deal line that matched no catalogue item may be paired with the one
bill item still unpaired, without asking, when a BRAND word of the deal sounds like that item's brand. Speech-to-text
writes brands as they sounded ("Tetral" for Dettol, "Dara Sarsan Til" for Dhara sarson tel), and the reranker then
scores them near zero, although the bill names the item clearly. Generic words (soap, oil, chips, peti...) and number
words never count, so a substituted product ("Lux soap" agreed, Dettol billed) or junk ("पेन्बेग") still goes to a
person.

A word is reduced to how it sounds: Devanagari is spelled out in Roman letters, aspirates become plain (dh -> d),
t and d merge, and two forms are compared: consonants only ("lace" and "lays" both "ls"), and consonants with vowel
classes (a dropped, e/i -> i, o/u -> u), which must be at least 75% alike for words of three or more sounds.
"""
from __future__ import annotations

import difflib
import re

from . import numbers

_DEV_CONS = {"क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "ch", "छ": "ch", "ज": "j", "झ": "j", "ञ": "n",
             "ट": "t", "ठ": "t", "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d", "ध": "d", "न": "n",
             "प": "p", "फ": "f", "ब": "b", "भ": "b", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
             "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "k", "ख़": "k", "ग़": "g", "ज़": "j", "ड़": "r", "ढ़": "r",
             "फ़": "f"}
_DEV_VOW = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "e", "ो": "o", "ौ": "o", "ृ": "ri", "ॉ": "o",
            "अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "e", "ओ": "o", "औ": "o", "ऑ": "o"}
GENERIC = {
    "soap", "sabun", "saboon", "oil", "tel", "til", "tail", "chips", "powder", "pavdar", "biscuit", "biscuits", "namkeen",
    "peti", "petti", "carton", "cartoon", "katta", "bag", "bori", "bora", "tin", "kilo", "kg", "litre", "liter", "ltr",
    "packet", "pack", "box", "dabba", "bottle", "wala", "wali", "vala", "vali", "waala", "rate", "ji", "bhai", "sir",
    "anna", "big", "bada", "bara", "small", "chhota", "the", "of", "and", "gram", "grams", "gm", "ml", "refined", "pure",
    "gold", "masala", "tea", "chai", "salt", "namak", "sugar", "cheeni", "sabji", "bhejo", "bhej", "dena", "dijiye",
}


def _roman(word: str) -> str:
    """Devanagari spelled out in Roman letters (a consonant followed by another consonant carries its inherent 'a';
    a final consonant does not, as Hindi is spoken: नमक -> namak); Roman letters are kept, lowercased."""
    out = []
    chars = list(word)
    for i, ch in enumerate(chars):
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if ch in _DEV_CONS:
            out.append(_DEV_CONS[ch])
            if nxt and nxt in _DEV_CONS:
                out.append("a")
        elif ch in _DEV_VOW:
            out.append(_DEV_VOW[ch])
        elif ch in "ंँ":
            out.append("n")
        elif "a" <= ch.lower() <= "z":
            out.append(ch.lower())
    return "".join(out)


def _forms(word: str) -> tuple[str, str]:
    """(consonants only, consonants with vowel classes) for one word."""
    w = _roman(word)
    for a, b in (("ph", "f"), ("th", "t"), ("dh", "d"), ("kh", "k"), ("gh", "g"), ("bh", "b"), ("sh", "s"), ("ch", "c"),
                 ("ck", "k"), ("q", "k"), ("x", "ks"), ("z", "j"), ("w", "v")):
        w = w.replace(a, b)
    w = re.sub(r"c(?=[eiy])", "s", w).replace("c", "k")
    w = w.replace("d", "t")
    w = re.sub(r"e$", "", w) if len(w) > 3 else w          # silent final e ("lace", "tide")
    vow = re.sub(r"[a]", "", w)
    vow = re.sub(r"[eiy]", "i", vow)
    vow = re.sub(r"[ou]", "u", vow)
    vow = re.sub(r"(.)\1+", r"\1", vow)
    cons = re.sub(r"[aeiouy]", "", w)
    cons = re.sub(r"(.)\1+", r"\1", cons)
    return cons, vow


def brand_words(text: str) -> list[str]:
    """Words that can carry a brand: not generic, not a number word, at least 3 letters."""
    words = re.findall(r"[a-zA-Z']+|[ऀ-ॿ]+", text or "")
    keep = []
    for w in words:
        r = _roman(w.replace("'", ""))
        if len(r) < 3 or r in GENERIC or numbers.word_value(w.lower()) is not None:
            continue
        keep.append(w.replace("'", ""))
    return keep


def _alike(a: str, b: str) -> bool:
    ca, va = _forms(a)
    cb, vb = _forms(b)
    if len(ca) >= 2 and ca == cb:
        return True
    # both the consonants and the vowel-class forms must be close ("Tetral" ~ Dettol yes; "Tide" ~ Dettol no)
    return (min(len(ca), len(cb)) >= 2 and min(len(va), len(vb)) >= 3
            and difflib.SequenceMatcher(None, ca, cb).ratio() >= 0.75 and difflib.SequenceMatcher(None, va, vb).ratio() >= 0.75)


def _targets(names: list[str]) -> set[str]:
    out = set()
    for n in names:
        bw = brand_words(n)
        if bw:
            out.add(bw[0])
            if len(bw) > 1:
                out.add(bw[0] + bw[1])                        # "Vim bar" also as "Vimbar"
    return out


def sounds_like(deal_texts: list[str], item_names: list[str], other_items: list[list[str]] = ()) -> str | None:
    """The deal's brand word and the item's brand word that sound alike, as 'deal ~ item', or None.
    item_names: the item's name and aliases (its brand words are the first one or two words of each).
    other_items: every other catalogue item's names. A brand that sounds like any of them too (Tata: salt, salt lite,
    tea) proves nothing, so it does not count."""
    targets = _targets(item_names)
    others = [_targets(n) for n in other_items]
    for t in deal_texts:
        dw = brand_words(t)
        for w in dw + ([dw[0] + dw[1]] if len(dw) > 1 else []):
            hit = next((tgt for tgt in targets if _alike(w, tgt)), None)
            if hit and not any(_alike(w, o) for ot in others for o in ot):
                return f"{w} ~ {hit}"
    return None
