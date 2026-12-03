"""Read numbers in Hinglish and Hindi text with plain code: digits, Roman Hindi words ("do sau pachpan"),
Devanagari words ("दो सौ पचपन"), Devanagari digits and simple English ("two fifty five", "ten").

Why (2 Dec 2026): on eval set C, Qwen3.8 turned spoken number words into wrong digits ("pachees" 25 -> 50,
"tees" 30 -> 3, "bees" 20 -> 2, "das" 10 -> 1, "chhe" 6 -> 3). A model may read the deal, but the digits are
checked by this code. A word this code can't place with confidence is left out, never guessed.
"""
from __future__ import annotations

import re
import unicodedata

# 1-99, canonical Roman spelling, then common variants; Devanagari spelling(s)
_HI = [
    (1, "ek", "", "एक"), (2, "do", "", "दो"), (3, "teen", "tin", "तीन"), (4, "chaar", "char chār", "चार"),
    (5, "paanch", "panch paach", "पांच पाँच पाच"), (6, "chhah", "chhe chhai che chah chhay chheh", "छह छः छे छै"),
    (7, "saat", "sat", "सात"), (8, "aath", "ath", "आठ"), (9, "nau", "nao now", "नौ"), (10, "das", "dus dass", "दस"),
    (11, "gyarah", "gyara giyarah gyaarah", "ग्यारह"), (12, "barah", "baarah bara baara", "बारह"),
    (13, "terah", "tera", "तेरह"), (14, "chaudah", "chauda chodah choudah", "चौदह"),
    (15, "pandrah", "pandra pandhra pundrah", "पंद्रह पन्द्रह पंद्रा पन्द्रा"), (16, "solah", "sola", "सोलह"),
    (17, "satrah", "satra", "सत्रह"), (18, "attharah", "atharah athara aththarah attharaa", "अठारह"),
    (19, "unnees", "unnis unees unis", "उन्नीस"), (20, "bees", "bis", "बीस"), (21, "ikkees", "ikkis ekkis", "इक्कीस"),
    (22, "baais", "bais baees", "बाईस"), (23, "teis", "teyis tees_23", "तेईस"), (24, "chaubees", "chaubis chobis", "चौबीस"),
    (25, "pachchees", "pachees pachis pachchis pacchis pachhis", "पच्चीस"), (26, "chhabbees", "chhabbis chabbis", "छब्बीस"),
    (27, "sattais", "sattaees satais", "सत्ताईस"), (28, "atthais", "athais attais", "अट्ठाईस"),
    (29, "untees", "untis", "उनतीस"), (30, "tees", "tis", "तीस"), (31, "iktees", "iktis ikattis", "इकतीस"),
    (32, "battees", "battis", "बत्तीस"), (33, "taintees", "tetis taintis", "तैंतीस"), (34, "chauntees", "chautis chontis", "चौंतीस"),
    (35, "paintees", "paintis pentis", "पैंतीस"), (36, "chhattees", "chhattis chattis", "छत्तीस"),
    (37, "saintees", "saintis sentis", "सैंतीस"), (38, "adtees", "adtis artees artis arteesh", "अड़तीस अड़तीस"),
    (39, "untaalis", "untalis", "उनतालीस"), (40, "chaalis", "chalis chaalees", "चालीस"),
    (41, "iktaalis", "iktalis", "इकतालीस"), (42, "bayaalis", "bayalis", "बयालीस"), (43, "taintaalis", "tentalis", "तैंतालीस"),
    (44, "chavaalis", "chawalis chauwalis", "चवालीस"), (45, "paintaalis", "pentalis paintalis", "पैंतालीस"),
    (46, "chhiyaalis", "chhiyalis chiyalis", "छियालीस"), (47, "saintaalis", "sentalis", "सैंतालीस"),
    (48, "adtaalis", "artalis adtalis", "अड़तालीस"), (49, "unchaas", "unchas", "उनचास"),
    (50, "pachaas", "pachas pachaas", "पचास"), (51, "ikyaavan", "ikyavan ikyawan", "इक्यावन"), (52, "baavan", "bavan bawan", "बावन"),
    (53, "tirpan", "tirepan", "तिरपन"), (54, "chauvan", "chauwan chowan", "चौवन"), (55, "pachpan", "pachpun", "पचपन"),
    (56, "chhappan", "chappan", "छप्पन"), (57, "sattaavan", "sattavan", "सत्तावन"), (58, "atthaavan", "athavan atthavan", "अट्ठावन"),
    (59, "unsath", "unsadh", "उनसठ"), (60, "saath", "sath_60", "साठ"), (61, "iksath", "eksath", "इकसठ"),
    (62, "baasath", "basath", "बासठ"), (63, "tirsath", "tresath", "तिरसठ"), (64, "chausath", "chaunsath", "चौंसठ"),
    (65, "painsath", "pensath", "पैंसठ"), (66, "chhiyaasath", "chiyasath chhiyasath", "छियासठ"),
    (67, "sadsath", "sarsath", "सड़सठ"), (68, "adsath", "arsath", "अड़सठ"), (69, "unhattar", "unattar", "उनहत्तर"),
    (70, "sattar", "satar", "सत्तर"), (71, "ikhattar", "ikattar", "इकहत्तर"), (72, "bahattar", "bahatar", "बहत्तर"),
    (73, "tihattar", "tehattar", "तिहत्तर"), (74, "chauhattar", "chohattar", "चौहत्तर"), (75, "pachhattar", "pachattar", "पचहत्तर"),
    (76, "chhihattar", "chihattar", "छिहत्तर"), (77, "sathattar", "satattar", "सतहत्तर"), (78, "athattar", "athhattar", "अठहत्तर"),
    (79, "unaasi", "unasi", "उनासी उन्यासी"), (80, "assi", "asi", "अस्सी"), (81, "ikyaasi", "ikyasi", "इक्यासी"),
    (82, "bayaasi", "bayasi", "बयासी"), (83, "tiraasi", "tirasi", "तिरासी"), (84, "chauraasi", "chaurasi", "चौरासी"),
    (85, "pachaasi", "pachasi", "पचासी"), (86, "chhiyaasi", "chiyasi", "छियासी"), (87, "sattaasi", "sattasi", "सत्तासी"),
    (88, "atthaasi", "athasi", "अट्ठासी"), (89, "navaasi", "nawasi", "नवासी"), (90, "nabbe", "nabbay nabe", "नब्बे"),
    (91, "ikyaanave", "ikyanave", "इक्यानवे"), (92, "baanave", "banave", "बानवे"), (93, "tiraanave", "tiranave", "तिरानवे"),
    (94, "chauraanave", "chauranave", "चौरानवे"), (95, "pachaanave", "pachanave", "पचानवे"),
    (96, "chhiyaanave", "chiyanave", "छियानवे"), (97, "sattaanave", "sattanave", "सत्तानवे"),
    (98, "atthaanave", "athanave", "अट्ठानवे"), (99, "ninyaanave", "ninyanave", "निन्यानवे"),
]
_EN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
       "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
       "seventy": 70, "eighty": 80, "ninety": 90}
HUNDRED = {"sau", "so", "सौ", "hundred"}
THOUSAND = {"hazaar", "hazar", "hajar", "hajaar", "हज़ार", "हजार", "thousand"}
FRACTION = {"dedh": 1.5, "डेढ़": 1.5, "dhai": 2.5, "dhaai": 2.5, "ढाई": 2.5}
SAADHE = {"saadhe", "sadhe", "साढ़े", "साढे"}  # "saadhe teen" = 3.5
# Roman words that are also ordinary words; read as numbers only next to another number word or a unit
_AMBIGUOUS = {"do", "so", "sat", "tin", "das", "nau", "now", "sath", "saath", "bis", "tis", "che", "sola", "bara", "tera", "ek", "chah"}

_ROMAN: dict[str, int] = {}
_DEV: dict[str, int] = {}
for n, canon, variants, dev in _HI:
    for w in [canon, *variants.split()]:
        if "_" not in w:
            _ROMAN[w] = n
    for w in dev.split():
        _DEV[unicodedata.normalize("NFC", w)] = n


def _dev_key(w: str) -> str:
    """Devanagari spelling-insensitive key: drop nukta, turn chandrabindu into anusvara, drop halant and ZWJ."""
    w = unicodedata.normalize("NFD", w)
    w = w.replace("़", "").replace("ँ", "ं").replace("्", "").replace("‍", "").replace("‌", "")
    return unicodedata.normalize("NFC", w)


_DEVK = {_dev_key(k): v for k, v in _DEV.items()}
_DEVDIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def word_value(tok: str) -> int | None:
    t = tok.casefold()
    if t in _ROMAN:
        return _ROMAN[t]
    if t in _EN:
        return _EN[t]
    if any("ऀ" <= ch <= "ॿ" for ch in t):
        return _DEVK.get(_dev_key(t))
    return None


_TOKEN = re.compile(r"[0-9०-९][0-9०-९,]*(?:\.[0-9]+)?|[\wऀ-ॿ]+", re.UNICODE)


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text or "")


def read_numbers(text: str) -> list[float]:
    """Every number in the text, in order. Compounds are joined: 'do sau pachpan' -> 255, 'ikkees sau nabbe' -> 2190,
    'do hazaar pachaas' -> 2050, 'two fifty five' -> 255 (Indian English rate style), 'saadhe teen' -> 3.5."""
    toks = tokens(text)
    out: list[float] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        tl = t.casefold()
        if t[0].isdigit() or "०" <= t[0] <= "९":
            v = float(t.translate(_DEVDIGITS).replace(",", ""))
            j = i + 1
            # "2 hazaar", "21 sau"
            if j < len(toks) and toks[j].casefold() in THOUSAND:
                v *= 1000; j += 1
            elif j < len(toks) and toks[j].casefold() in HUNDRED:
                v *= 100; j += 1
            out.append(v); i = j
            continue
        frac, j = None, i
        if tl in FRACTION:
            frac = FRACTION[tl]
        elif tl in SAADHE and i + 1 < len(toks) and word_value(toks[i + 1]) is not None:
            frac, j = word_value(toks[i + 1]) + 0.5, i + 1
        if frac is not None:  # "dedh", "dhai sau" (250), "saadhe teen sau" (350), "saadhe chaar hazaar" (4500)
            nxt = toks[j + 1].casefold() if j + 1 < len(toks) else ""
            if nxt in THOUSAND:
                frac, j = frac * 1000, j + 1
            elif nxt in HUNDRED and nxt != "so":
                frac, j = frac * 100, j + 1
            out.append(frac); i = j + 1
            continue
        if tl in ("sau", "सौ", "hundred", "hazaar", "hazar", "हज़ार", "हजार", "thousand"):  # a bare "sau" = 100
            out.append(100.0 if tl in ("sau", "सौ", "hundred") else 1000.0); i += 1
            continue
        v = word_value(t)
        if v is None:
            i += 1
            continue
        # compound: [n] hazaar [m] sau [k] | [n] sau [k] | English "two fifty five"
        total, j, cur = 0, i, v
        if tl in _EN and v < 10 and j + 1 < len(toks) and toks[j + 1].casefold() in _EN and _EN[toks[j + 1].casefold()] >= 10:
            tens = _EN[toks[j + 1].casefold()]; j += 1
            if tens >= 20 and j + 1 < len(toks) and toks[j + 1].casefold() in _EN and _EN[toks[j + 1].casefold()] < 10:
                tens += _EN[toks[j + 1].casefold()]; j += 1
            out.append(float(v * 100 + tens)); i = j + 1
            continue
        if tl in _EN and v >= 20 and j + 1 < len(toks) and toks[j + 1].casefold() in _EN and _EN[toks[j + 1].casefold()] < 10:
            cur = v + _EN[toks[j + 1].casefold()]; j += 1
        while True:
            nxt = toks[j + 1].casefold() if j + 1 < len(toks) else ""
            if nxt in THOUSAND:
                total += cur * 1000; j += 1; cur = 0
            elif nxt in HUNDRED:
                total += cur * 100; j += 1; cur = 0
            else:
                break
            after = toks[j + 1] if j + 1 < len(toks) else ""
            w = word_value(after) if after and not after[0].isdigit() else None
            if w is not None:
                cur = w; j += 1
            else:
                break
        total += cur
        lone_ambiguous = tl in _AMBIGUOUS and j == i
        if not lone_ambiguous or _near_unit(toks, i):
            out.append(float(total))
        i = j + 1
    return out


UNITS = {"peti", "petti", "carton", "cartoon", "box", "bori", "bora", "katta", "kattа", "tin", "bag", "bags", "packet",
         "pack", "ladi", "dabba", "kilo", "kg", "litre", "liter", "ltr", "bundle", "पेटी", "कार्टन", "बोरी", "कट्टा",
         "टिन", "बैग", "पैकेट", "डिब्बा", "लड़ी", "किलो", "लीटर"}


def _near_unit(toks: list[str], i: int) -> bool:
    """An ambiguous word like "das" counts as a number next to a unit, before or after it ("das peti", "tin das")."""
    return any(t.casefold() in UNITS for t in toks[max(0, i - 2):i] + toks[i + 1:i + 3])


def present(value: float, text: str) -> bool:
    """True if this value is one of the numbers code reads in the text."""
    return any(abs(v - float(value)) < 0.001 for v in read_numbers(text))


# units that count packages (a quantity), not a pack size such as "5 kilo" or "1 litre"
COUNT_UNITS = {"peti", "petti", "carton", "cartoon", "cartons", "box", "boxes", "bori", "bora", "boriya", "katta",
               "tin", "tins", "bag", "bags", "packet", "packets", "pack", "ladi", "dabba", "bundle", "case", "cases",
               "पेटी", "कार्टन", "बोरी", "बोरा", "कट्टा", "टिन", "बैग", "पैकेट", "डिब्बा", "लड़ी", "लडी", "बॉक्स", "बक्सा", "डब्बा"}


def counts_by_unit(text: str) -> list[float]:
    """Numbers directly followed (within one word) by a counting unit: 'pachees peti' -> [25]; 'das kilo wala tees
    katta' -> [30]. Distinct values only."""
    toks = tokens(text)
    found: list[float] = []
    for k, t in enumerate(toks):
        if t.casefold() not in COUNT_UNITS:
            continue
        for back in (1, 2):
            if k - back < 0:
                break
            vals = read_numbers(" ".join(toks[max(0, k - back - 3):k + 1]))  # include the unit: "das carton"
            w = toks[k - back]
            if w[0].isdigit() or "०" <= w[0] <= "९" or word_value(w) is not None or w.casefold() in ("sau", "सौ", "hazaar", "हजार", "हज़ार"):
                if vals:
                    v = vals[-1]
                    if v not in found:
                        found.append(v)
                break
    return found


# ---------------------------------------------------------------- phonetic layer (voice notes only)
# Why (voice set D, 2 Dec 2026): Whisper heard the sounds of spoken numbers but spelled them as the speaker said them:
# "चार सव पन्रा" (chaar sau pandrah, 415), "अत्तारा सा" (attharah sau, 1800), "बाशाच सौ" (baasath sau, 6200),
# "साथ सा वीस" (saat sau bees, 720). Reading by sound: vowel signs dropped, aspirated = plain, retroflex = dental,
# श/ष = स, व = ब, a final ह dropped, double letters merged. Several numbers can sound alike (साथ 60 / सात 7), so this
# returns every candidate, never one guess, and only next to a unit, a hundred/thousand word or a rate word.
_ASPIRATE = str.maketrans({"ख": "क", "घ": "ग", "छ": "च", "झ": "ज", "ठ": "त", "ट": "त", "ढ": "द", "ड": "द", "थ": "त",
                           "ध": "द", "फ": "प", "भ": "ब", "व": "ब", "श": "स", "ष": "स", "ण": "न"})


_VOWEL = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "e",
          "ो": "o", "ौ": "o", "ृ": "i"}


def skel(word: str) -> str:
    """Sound key: consonants simplified, vowel signs reduced to a/i/u/e/o (length ignored), a final 'ह' or 'ा' dropped."""
    w = unicodedata.normalize("NFC", word).replace("ड़", "र").replace("ढ़", "र")
    w = unicodedata.normalize("NFD", w)
    out = []
    for ch in w:
        o = ord(ch)
        if ch in _VOWEL:
            out.append(_VOWEL[ch]); continue
        if 0x093E <= o <= 0x094D or ch in "़ँंः‍‌":
            continue  # halant, nukta, anusvara, chandrabindu, visarga, other signs
        if 0x0904 <= o <= 0x0914:
            ch = "अ"  # every independent vowel
        out.append(ch.translate(_ASPIRATE))
    s = "".join(out).replace("a", "")          # 'ा' versus the unwritten vowel varies too much between spellings
    s = re.sub(r"(.)\1+", r"\1", s)              # double letters merged: त्त -> त
    if len(s) > 2 and s.endswith("ह"):
        s = s[:-1]
    return s


_SKEL: dict[str, set[int]] = {}
for _w, _v in _DEV.items():
    _SKEL.setdefault(skel(_w), set()).add(_v)
_HUNDRED_SK = {"स", "सo", "सब", "सoब"}  # सौ, सा, सो, सव, साव
_THOUSAND_SK = {"हजर", "हसर"}
_RATE_SK = {"रeत", "रiसत", "रत"}  # रेट, रिष्ट ("वाला" is too common: "12 wala", "bada wala")
_UNIT_SK = {skel(u) for u in COUNT_UNITS if any("\u0900" <= c <= "\u097f" for c in u)} | {"कत", "करतन", "करतun", "पeतi", "पiतi", "बoरi"}


def _edit1(a: str, b: str) -> bool:
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def sound_values(word: str) -> set[int]:
    """Numbers 1-99 a Devanagari word may stand for by sound (empty if none)."""
    if not any("\u0900" <= c <= "\u097f" for c in word):
        return set()
    k = skel(word)
    if not k:
        return set()
    if k in _SKEL:
        return set(_SKEL[k])
    if len(k) >= 3:
        vals: set[int] = set()
        for kk, vs in _SKEL.items():
            if len(kk) >= 3 and _edit1(k, kk):
                vals |= vs
        return vals
    return set()


def _dev(t: str) -> bool:
    return any("\u0900" <= c <= "\u097f" for c in t)


def _is_unit(t: str) -> bool:
    if t.casefold() in UNITS or t.casefold() in COUNT_UNITS:
        return True
    k = skel(t) if _dev(t) else ""
    # loose match only for longer words: "ठीक" (fine) is one letter from "टिन" (tin)
    return bool(k) and (k in _UNIT_SK or (len(k) >= 4 and any(_edit1(k, u) for u in _UNIT_SK if len(u) >= 4)))


def _ctx(toks: list[str], i: int) -> bool:
    """A word is read by sound only right before a hundred/thousand word, or next to a unit or a rate word."""
    if i + 1 < len(toks):
        nk = skel(toks[i + 1]) if _dev(toks[i + 1]) else toks[i + 1].casefold()
        if nk in _HUNDRED_SK or nk in _THOUSAND_SK or nk in ("sau", "hazaar"):
            return True
    for t in toks[max(0, i - 2):i] + toks[i + 1:i + 3]:
        tl = t.casefold()
        if tl == "rate" or (_dev(t) and skel(t) in _RATE_SK) or _is_unit(t):
            return True
    return False


def sound_phrases(text: str) -> tuple[list[str], list[tuple[int, int, set[float]]]]:
    """Number phrases read by sound, each as a set of possible values: 'चार सव पन्रा' -> [{415}],
    'साथ सा वीस' -> [{720, 6020}]. Exact digits and exact words are included as one-value sets."""
    text = re.sub(r"(\S)(रेट)", r"\1 \2", text or "")  # Whisper glues "rate" on: "नबेरेट" -> "नबे रेट"
    toks = tokens(text)
    out: list[tuple[int, int, set[float]]] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if _is_unit(t):  # "पेटी" sounds like पैंतीस (35); a unit is never a number
            i += 1
            continue
        exact = word_value(t)
        if t[0].isdigit() or "०" <= t[0] <= "९":
            out.append((i, i, {float(t.translate(_DEVDIGITS).replace(",", ""))})); i += 1
            continue
        if exact is not None and t.casefold() in _AMBIGUOUS and not (_near_unit(toks, i) or (i + 1 < len(toks) and toks[i + 1].casefold() in HUNDRED | THOUSAND)):
            exact = None  # "do" (give), "saath" (with): a number only next to a unit or before sau/hazaar
            vals: set = set()
        else:
            vals = {exact} if exact is not None else (sound_values(t) if _ctx(toks, i) else set())
        if not vals:
            i += 1
            continue
        cands, j = {float(v) for v in vals}, i
        while j + 1 < len(toks):
            nk = skel(toks[j + 1]) if any("\u0900" <= c <= "\u097f" for c in toks[j + 1]) else toks[j + 1].casefold()
            mult = 1000 if (nk in _THOUSAND_SK or nk in THOUSAND) else 100 if (nk in _HUNDRED_SK or nk in ("sau", "hundred")) else None
            if not mult:
                break
            j += 1
            rest: set[float] = {0.0}
            if j + 1 < len(toks):
                nxt = toks[j + 1]
                rv = {word_value(nxt)} if word_value(nxt) is not None else sound_values(nxt)
                if rv:
                    rest = {float(r) for r in rv}; j += 1
            cands = {c * mult + r for c in cands for r in rest}
        out.append((i, j, cands))
        i = j + 1
    return toks, out


def sound_candidates(text: str) -> list[set[float]]:
    return [c for _, _, c in sound_phrases(text)[1]]


def _is_rate_word(t: str) -> bool:
    return t.casefold() == "rate" or (_dev(t) and skel(t) in _RATE_SK)


_FILLER = {"wala", "wali", "wale", "ka", "ki", "ke", "वाला", "वाली", "वाले", "वला", "का", "की", "के", "आला", "अला", "ओलो"}


def rate_candidates(text: str) -> list[set[float]]:
    """Number phrases joined to a rate word with nothing but filler between ("chaar sau pandrah wala rate",
    "rate baasath sau"). A stray fragment in between ("चार, सो, सी, रेट": assi lost its first sound) means the
    reading is not clean, so it is left out and Billkul asks."""
    toks, ph = sound_phrases(text)
    rates = [k for k, t in enumerate(toks) if _is_rate_word(t)]
    out = []
    for a, b, c in ph:
        if b + 1 < len(toks) and _is_unit(toks[b + 1]):
            continue  # "चार पेटी रेट": 4 is the quantity
        for r in rates:
            gap = toks[b + 1:r] if r > b else toks[r + 1:a] if r < a else []
            if (r > b or r < a) and len(gap) <= 2 and all(g.casefold() in _FILLER for g in gap):
                out.append(c)
                break
    return out


def qty_candidates(text: str) -> list[set[float]]:
    """Number phrases directly before a counting unit ("टीस कटा" -> 30), read by sound."""
    toks, ph = sound_phrases(text)
    return [c for a, b, c in ph if b + 1 < len(toks) and _is_unit(toks[b + 1]) and toks[b + 1].casefold() not in
            ("kilo", "kg", "litre", "liter", "ltr", "किलो", "लीटर", "लिटर")]


def sound_present(value: float, text: str) -> bool:
    return any(any(abs(c - float(value)) < 0.001 for c in s) for s in sound_candidates(text))
