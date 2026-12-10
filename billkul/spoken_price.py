"""Hear a Hinglish price in a voice note that speech-to-text bent.

Whisper rarely loses a spoken price; it bends it: "atthais sau sattar" (2,870) comes out as "अताइस साथ सटार". Reading
the number words it wrote then fails. So this works the other way round: for every price a shop might agree, how would a
person say it, and which saying best explains the sounds in every transcript of the note?

Each price is a chain of words (28 + sau + 70). The chain is laid over the transcript's sounds; like sounds cost little
(त/ठ/ट, "sau" heard as "sa" or "saath"), unlike sounds cost more, and any stretch of the transcript may be the price.
Several readings of the same note (as sent, prompted, levelled, slowed down) vote. The rate on the bill is never used:
a reader that peeks at the bill learns to agree with an overcharge.

The result is an ordered list of prices for a person to confirm. It never decides money.

Known limits: one item per note; "barah sau, pachaas peti" (1,200, 50 boxes) sounds the same as "barah sau pachaas"
(1,250); "teis" (23) and "tees" (30) are often written alike. The owner can always type the price.
"""
from __future__ import annotations

import contextvars
import io
import math
import os
import re
import shutil
import subprocess
import unicodedata
import wave
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

from .numbers import _HI

# ---------------------------------------------------------------- sounds
# One letter per sound, the same for Devanagari, Gujarati (Whisper sometimes writes it) and Roman.
_CONS = {"क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "c", "छ": "c", "ज": "j", "झ": "j", "ञ": "n", "ट": "t", "ठ": "t",
         "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d", "ध": "d", "न": "n", "प": "p", "फ": "p", "ब": "b", "भ": "b",
         "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v", "श": "s", "ष": "s", "स": "s", "ह": "h"}
_MATRA = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "e", "ॅ": "e", "ो": "o", "ौ": "o", "ॉ": "o"}
_INDEP = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "e", "ऍ": "e", "ओ": "o", "औ": "o", "ऑ": "o"}
_ROMAN = [("chh", "c"), ("sh", "s"), ("ch", "c"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("ph", "p"), ("jh", "j"),
          ("aa", "a"), ("ee", "i"), ("oo", "u"), ("au", "o"), ("aw", "o"), ("ow", "o"), ("ai", "e"), ("ay", "e"), ("ck", "k"), ("qu", "k"),
          ("x", "ks"), ("w", "v"), ("f", "p"), ("z", "j"), ("q", "k")]
VOWELS = set("aiueo")


def _indic(word: str) -> str:
    w = "".join(chr(ord(c) - 0x180) if 0x0A80 <= ord(c) <= 0x0AFF else c for c in word)  # Gujarati sits 0x180 above Devanagari
    w = unicodedata.normalize("NFD", unicodedata.normalize("NFC", w).replace("ड़", "र").replace("ढ़", "र"))
    out: list[str] = []
    n = len(w)
    for i, ch in enumerate(w):
        if ch in _CONS:
            out.append(_CONS[ch])
            nxt = next((c for c in w[i + 1:] if c != "़"), "")
            if nxt not in _MATRA and nxt != "्" and i + 1 < n and nxt:  # unwritten vowel, dropped at the end of a word
                out.append("a")
        elif ch in _MATRA:
            out.append(_MATRA[ch])
        elif ch in _INDEP:
            out.append(_INDEP[ch])
        elif ch in "ंँ" and i + 1 < n:
            out.append("n")
    return "".join(out)


def sounds(word: str) -> str:
    """'अताइस' -> 'atais', 'chaudah' -> 'codah'. Doubled letters count once."""
    if any(0x0900 <= ord(c) <= 0x097F or 0x0A80 <= ord(c) <= 0x0AFF for c in word):
        s = _indic(word)
    else:
        s = word.casefold()
        for a, b in _ROMAN:
            s = s.replace(a, b)
        s = re.sub(r"[^a-z]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)


_GROUP = {}
for _g in ("td", "kg", "pbv", "cjs", "rl", "nm"):
    for _c in _g:
        _GROUP[_c] = _g


def _sub(a: str, b: str) -> float:
    """Reward for hearing sound b where the price has sound a."""
    if a == b:
        return 0.35 if a in VOWELS else 1.0
    if a in VOWELS and b in VOWELS:
        return 0.05 if {a, b} in ({"a", "o"}, {"i", "e"}, {"o", "u"}) else -0.15
    if a in VOWELS or b in VOWELS:
        return -1.2
    if _GROUP.get(a) and _GROUP.get(a) == _GROUP.get(b):
        return 0.35
    if {a, b} in ({"r", "d"}, {"h", "s"}, {"v", "h"}):
        return 0.1
    return -1.0


_SKIP = {"a": 0.12, "i": 0.25, "u": 0.25, "e": 0.25, "o": 0.25, "h": 0.15, "y": 0.2, "r": 0.5, "n": 0.45, "v": 0.5}  # every other sound: 0.9


def _skip(c: str) -> float:
    return _SKIP.get(c, 0.9)


# ---------------------------------------------------------------- how prices are said
def _fused(s: str) -> str:
    """Two stops in a row are said as the second one: 'adtis' (38) is heard as 'atis'."""
    return re.sub(r"[tdkgpbcj](?=[tdkgpbcj])", "", s)


WORDS: dict[int, list[str]] = {}
for _n, _canon, _, _dev in _HI:
    _forms = [sounds(d) for d in _dev.split()] + [sounds(_canon)]
    WORDS[_n] = list(dict.fromkeys(_forms + [_fused(f) for f in _forms]))
# "sau" is short and unstressed, the word Whisper bends most: सौ, सा, सो, साव, or साथ; now and then it vanishes
SAU = [("so", 0.0), ("sa", 0.1), ("sav", 0.1), ("sat", 1.0), ("", 1.7)]
HAZAAR = [("hajar", 0.0), ("hasar", 0.0)]


def spoken(n: int) -> str:
    """One plain way to say n, for digits that Whisper already wrote as digits ('444' -> 'car so cavalis')."""
    if n <= 0 or n > 99999:
        return ""
    out = []
    if n >= 1000 and not (1100 <= n < 10000 and (n // 100) % 10):
        out += [WORDS[n // 1000][0] if n // 1000 in WORDS else "", "hajar"]; n %= 1000
    if n >= 100:
        out += [WORDS[n // 100][0], "so"]; n %= 100
    if n:
        out.append(WORDS[n][0])
    return "".join(out)


def _full(n: int) -> float:
    """The score of price n when every sound of it was heard."""
    return sum(_sub(c, c) for c in spoken(n)) or 1.0


def _prior(p: np.ndarray) -> np.ndarray:
    """Shop prices: big ones are round. Knowledge about prices in general, not about this bill."""
    big = p >= 1000
    cost = np.where(big, np.where(p % 10 == 0, 0.0, np.where(p % 5 == 0, 0.7, 1.6)), np.where(p % 5 == 0, 0.0, 0.25))
    return cost + np.where(p < 100, 0.8, 0.0) + np.where(p > 7000, 0.5, 0.0)


# ---------------------------------------------------------------- laying a price over a transcript
def _step(M: np.ndarray, ch: str, win: str) -> np.ndarray:
    """One sound of the price against the window. M[k, j]: best score of hypothesis k having used window[:j]."""
    out = M - _skip(ch)
    for j, w in enumerate(win, 1):
        out[:, j] = np.maximum(out[:, j], M[:, j - 1] + _sub(ch, w))
        out[:, j] = np.maximum(out[:, j], out[:, j - 1] - _skip(w))
    return out


def _word(M: np.ndarray, forms: list, win: str) -> np.ndarray:
    best = None
    for f in forms:
        s, cost = f if isinstance(f, tuple) else (f, 0.0)
        N = M - cost
        for ch in s:
            N = _step(N, ch, win)
        best = N if best is None else np.maximum(best, N)
    return best


MID_WORD = 0.8


@lru_cache(maxsize=512)
def _scores(words: str, near: str) -> dict[int, float]:
    """Score of every price 10..9999 against one window of sounds (words split by spaces). near: 'start' or 'end', the
    side of the word 'rate'. A price that starts or stops inside a word pays for it: Whisper does glue words together,
    but "bis fainal" (20, final) is not "pachpan" (55)."""
    win = words.replace(" ", "")
    W = len(win)
    edge = np.full(W + 1, MID_WORD)
    edge[np.cumsum([0] + [len(w) for w in words.split()])] = 0.0
    gap = 0.22 * np.arange(W + 1)
    start = (-gap if near == "start" else np.zeros(W + 1)) - edge
    end = (-gap[::-1] if near == "end" else np.zeros(W + 1)) - edge
    S = start[None, :]
    lead = np.concatenate([_word(S, WORDS[n], win) for n in range(1, 100)])          # n, before a multiplier or alone
    hundred = _word(lead, SAU, win)                                                   # n sau
    thousand = _word(lead[:9], HAZAAR, win)                                           # n hazaar
    k_h = np.concatenate([_word(thousand, WORDS[h], win) for h in range(1, 10)])      # n hazaar h
    k_hundred = _word(k_h, SAU, win)
    res: dict[int, float] = {}

    def keep(vals: np.ndarray, prices: list[int]) -> None:
        for v, p in zip((vals + end).max(axis=1), prices):
            if 10 <= p <= 9999 and v > res.get(p, -1e9):
                res[p] = float(v)

    keep(lead, list(range(1, 100)))
    keep(hundred, [n * 100 for n in range(1, 100)])
    keep(thousand, [n * 1000 for n in range(1, 10)])
    k_list = [t * 1000 + h * 100 for h in range(1, 10) for t in range(1, 10)]
    k_hundred = k_hundred - 0.8   # "chaar hazaar chaar sau" is rarer in trade talk than "chavaalis sau"
    keep(k_hundred, k_list)
    for r in range(1, 100):
        keep(_word(hundred, WORDS[r], win), [n * 100 + r for n in range(1, 100)])
        keep(_word(thousand, WORDS[r], win), [n * 1000 + r for n in range(1, 10)])
        keep(_word(k_hundred, WORDS[r], win), [k + r for k in k_list])
    return res


# ---------------------------------------------------------------- where in the transcript the price is
_UNIT = ["peti", "piti", "bori", "katan", "kartan", "karton", "kartun", "tin", "kata", "ladi", "peket", "boks", "katun", "carton"]
_DAYS = {"din", "dino", "divas", "des"}
_RATE = {"ret", "rat", "rist", "red", "re", "et", "rest"}


def _tokens(text: str) -> list[str]:
    text = re.sub(r"(\S)(रेट|rate)", r"\1 \2", text or "", flags=re.I)
    return re.findall(r"[0-9०-९]+|[^\W\d_]+(?:[ऀ-ःऺ-ॏઁ-ઃ઼-્][^\W\d_]*)*", text)


def _tok_sounds(t: str) -> str:
    d = t.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    return spoken(int(d)) if d.isdigit() and len(d) <= 5 else "" if d.isdigit() else sounds(t)


def _is_rate(t: str) -> bool:
    return t.casefold() == "rate" or (not t[0].isdigit() and sounds(t) in _RATE)


def _is_unit(t: str, nxt: str = "") -> bool:
    s = sounds(t)
    if s == "tin" and nxt and sounds(nxt) in {f for f, _ in SAU + HAZAAR if f}:  # "teen sau" (300), not "tin"
        return False
    return any(s.startswith(u[:4]) and abs(len(s) - len(u)) <= 1 for u in _UNIT)


def windows(text: str) -> list[tuple[str, str]]:
    """Stretches that may hold the price: after the word 'rate', and before it back to the last unit word."""
    toks = _tokens(text)
    snd = [_tok_sounds(t) for t in toks]
    at = [i for i, t in enumerate(toks) if _is_rate(t)]
    unit = [i for i, t in enumerate(toks) if _is_unit(t, toks[i + 1] if i + 1 < len(toks) else "")]
    out = []

    def whole(j: int) -> bool:
        """A number Whisper wrote in three or more digits is one piece: in "1050 860 रेट" the price starts at 860, and
        "रेट 420 फाइनल" ends at 420. Only a round hundred may go on: "400 अतारा" is 418."""
        return toks[j].isdigit() and len(toks[j]) >= 3

    for i in at:
        hi = next((j + 1 + (int(toks[j]) % 100 == 0) for j in range(i + 1, min(i + 8, len(toks))) if whole(j)), i + 8)
        hi = next((j for j in range(i + 2, min(hi, len(toks) - 1)) if sounds(toks[j + 1]) in _DAYS), hi)  # "..., pandrah din": credit
        out.append((" ".join(snd[i + 1:hi]), "start"))
        lo = max([u + 1 for u in unit if u < i], default=max(0, i - 7))
        lo = max([lo, *(j for j in range(lo, i) if whole(j))])
        out.append((" ".join(x for x, t in zip(snd[lo:i], toks[lo:i]) if sounds(t) not in ("vala", "val", "vale", "ala", "ka", "kar")), "end"))
    if not at:  # "rate" itself was bent: everything after the last unit
        lo = (max(unit) + 1) if unit else 0
        out.append((" ".join(snd[lo:]), "end"))
    return [(" ".join(w.split()), n) for w, n in dict.fromkeys(out) if len(w) >= 2]


def rank(texts: list[str], top: int = 3) -> list[dict]:
    """The best prices over all readings of one note, best first. share: against the other prices; fit: how much of the
    price was heard (1 = all of it)."""
    seen = [t for t in dict.fromkeys(re.sub(r"[\s,।.]+", " ", t or "").strip() for t in texts) if t]
    prices = np.arange(10, 10000)
    total, used = np.zeros(len(prices)), 0
    for t in seen:
        best = np.full(len(prices), -np.inf)
        for win, near in windows(t):
            sc = _scores(win[:40], near)
            best = np.maximum(best, np.array([sc.get(int(p), -9.0) for p in prices]))
        if np.isfinite(best).all() and best.max() > 1.5:  # a reading with nothing like a price in it has no vote
            total += best; used += 1
    if not used:
        return []
    score = total / used * math.sqrt(used) - _prior(prices)
    order = np.argsort(-score, kind="stable")[:40]
    share = np.exp((score[order] - score[order[0]]) / 0.6)
    share /= share.sum()
    return [{"price": float(prices[i]), "score": round(float(score[i]), 3), "share": round(float(s), 3),
             "fit": round(float(score[i]) / math.sqrt(used) / _full(int(prices[i])), 2)} for i, s in zip(order[:top], share)]


MIN_FIT = 0.5


def offer(texts: list[str], top: int = 3) -> list[float]:
    """Prices worth showing a person, best first; none when the best one explains too little of what was heard.
    On the 48 building notes a said price fitted 0.65 or better and a sentence with no price 0.32 or less (one price, 96,
    was too bent to tell apart: 0.26); 0.5 sits in the gap."""
    best = rank(texts, top)
    return [o["price"] for o in best] if best and best[0]["fit"] >= MIN_FIT else []


# ---------------------------------------------------------------- listening
# The same note, easier to hear: quiet phone recordings levelled, and slowed down. Whisper on SIE documents no beam or
# temperature setting, so a second opinion has to come from the sound itself.
_LEVEL = "loudnorm=I=-16:TP=-1.5"
COPIES = {"slower": "atempo=0.8", "levelled": f"highpass=f=90,{_LEVEL},aresample=16000",
          "levelled and slower": f"highpass=f=90,atempo=0.88,{_LEVEL}"}


def _copy(path: Path, audio_filter: str) -> bytes:
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        raise FileNotFoundError("ffmpeg")
    pcm = subprocess.run([exe, "-v", "error", "-i", str(path), "-af", audio_filter, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True, timeout=60).stdout
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:   # ffmpeg can't write a WAV's size into a pipe, and SIE rejects the file without it
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
    return buf.getvalue()


def transcripts(path: Path) -> list[dict]:
    """Five Hindi readings of the note: as sent (already made when the note was first read), as sent with a prompt, and
    three treated copies: four new Whisper calls. Without ffmpeg only the first two are made. One failed reading never
    spoils the others."""
    from .readers import ASR_PROMPT, _segments, _whisper, voice_bytes
    jobs = {"as sent": lambda: _segments(_whisper(*voice_bytes(path), "hi"))[0],
            "with a prompt": lambda: _segments(_whisper(*voice_bytes(path), "hi", ASR_PROMPT))[0]}
    for name, f in COPIES.items():
        jobs[name] = lambda f=f: _segments(_whisper(_copy(path, f), "wav", "hi"))[0]
    out = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {n: pool.submit(contextvars.copy_context().run, fn) for n, fn in jobs.items()}
        for n, f in futs.items():
            try:
                out.append({"copy": n, "text": f.result()})
            except Exception as e:  # noqa: BLE001
                out.append({"copy": n, "text": "", "error": type(e).__name__})
    return out


def hear_price(path: Path) -> dict:
    """Listen again for the price of a one-item voice deal."""
    read = transcripts(path)
    return {"prices": offer([r["text"] for r in read]), "readings": read}
