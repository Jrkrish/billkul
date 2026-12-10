"""Draw the 12 lines of voice set G. The seed is the hash of the frozen reader, so nobody picks the prices.
Run once, after billkul/spoken_price.py is frozen:  uv run python eval/make_voiceG.py"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from billkul.numbers import _HI  # noqa: E402

SAY = {n: canon for n, canon, _, _ in _HI}
G, A, M, J, K = ("Gupta ji", "SUP-GUPTA"), ("Agrawal ji", "SUP-AGRAWAL"), ("Mehta ji", "SUP-MEHTA"), ("Jain ji", "SUP-JAIN"), ("Khan bhai", "SUP-KHAN")
ITEMS = [(J, "Marie Gold biscuit", "carton", "SKU-BRT-MRI"), (G, "Tata Salt Lite", "bori", "SKU-TSL-LS"), (G, "Aashirvaad aata paanch kilo wala", "katta", "SKU-AAS-5K"),
         (J, "Parle-G chhota", "carton", "SKU-PGS-100"), (M, "Fortune tel ek litre wala", "peti", "SKU-FOR-1L"), (G, "Maggi chaar wala", "peti", "SKU-MAG-04"),
         (G, "Red Label chai", "peti", "SKU-RLB-1K"), (G, "Wagh Bakri chai", "peti", "SKU-WAG-1K"), (A, "Horlicks", "peti", "SKU-HOR-500"),
         (G, "Bournvita", "peti", "SKU-BRV-500"), (G, "Haldiram bhujia", "carton", "SKU-HLD-500"), (G, "Wheel powder", "peti", "SKU-WHL-1K"),
         (A, "Colgate", "peti", "SKU-CLG-200"), (G, "Kurkure", "carton", "SKU-KUR-90"), (M, "Dhara sarson tel", "peti", "SKU-DHR-1L"),
         (G, "Vim bar", "peti", "SKU-VIM-BAR"), (K, "toor dal", "bori", "SKU-TDL-1K"), (G, "Nescafe", "peti", "SKU-NES-50")]


def say_price(p: int) -> str:
    h, r = divmod(p, 100)
    head = f"{SAY[h // 10]} hazaar" if h >= 10 and h % 10 == 0 else f"{SAY[h]} sau"
    return head + (f" {SAY[r]}" if r else "")


def main() -> None:
    out = ROOT / "eval" / "voiceG" / "lines.json"
    if out.exists():
        raise SystemExit("set G is already drawn; it is drawn once")
    seed = hashlib.sha256((ROOT / "billkul" / "spoken_price.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    rnd = random.Random(seed)
    seen = {x["rate"] for s in "DEF" for x in json.loads((ROOT / "eval" / f"voice{s}" / "lines.json").read_text(encoding="utf-8"))["lines"]}
    big = rnd.sample([p for p in range(1010, 7000, 10) if p not in seen], 8)       # 4-digit prices: the hard ones
    small = rnd.sample([p for p in range(105, 1000) if p not in seen], 4)
    prices = big + small
    rnd.shuffle(prices)
    items, first = rnd.sample(ITEMS, 12), [True] * 5 + [False] * 7
    rnd.shuffle(first)
    over = [True] * 6 + [False] * 6                                                # half the bills overcharge by 2 to 8%
    rnd.shuffle(over)
    lines = []
    for i, (p, (sup, item, unit, sku), rate_first) in enumerate(zip(prices, items, first), 1):
        q = rnd.randint(2, 40)
        if rate_first:
            say = f"{sup[0]}, rate {say_price(p)}, {item} {SAY[q]} {unit}."
        else:
            say = f"{sup[0]}, {item} {SAY[q]} {unit}, " + rnd.choice([f"rate {say_price(p)}.", f"{say_price(p)} rate.", f"{say_price(p)} wala rate."])
        lines.append({"id": f"G{i:02d}", "say": say, "supplier": sup[1], "sku": sku, "qty": q, "rate": p,
                      "bill_rate": p + max(1, round(p * rnd.uniform(0.02, 0.08))) if over[i - 1] else p})
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"about": "Voice set G: the fair test of eval/SPOKEN_PRICE_RULE.md. Drawn by eval/make_voiceG.py with the frozen reader's "
                                        "hash as seed, hashed in eval/FROZEN.txt before recording. Recording n is line n.", "seed": seed, "lines": lines},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n".join(f"{x['id']}  {x['say']}" for x in lines))


if __name__ == "__main__":
    main()
