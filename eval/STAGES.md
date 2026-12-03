# Each stage on its own (sets A, B, C, re-run 3 Dec 2026 from cache)

A and B were seen while building (dev). C was written after the 1 Dec code freeze; its first score (1 Dec) is the claim, these are re-runs with today's code. No model was called for this report (`uv run python eval/stages.py`).

| Stage | Done by | A (dev) | B (dev) | C (hold-out) |
| --- | --- | --- | --- | --- |
| Deal terms extracted (qty, rate, credit days, freight) | Qwen3.8-27B + code checks | 132/136 | 101/106 | 93/100 |
| Bill line to the right catalogue item, or 'no match' | bge-m3, Qwen3-Reranker-4B + code checks | 42/42 | 35/37 | 35/35 |
| Decision right (pay / hold / ask) | plain Python | 26/26 | 16/16 | 14/16 |
| Exact amount to hold (±₹1) | plain Python | 19/19 | 12/12 | 9/11 |
| ₹ overpaid | plain Python | ₹0.00 | ₹0.00 | ₹0.00 |
| Hindi reply passed every check, of those drafted | Qwen3.8, Hy-MT2, Qwen3Guard | 21/22 | 12/13 | 10/10 |
| SIE credits per deal (without the reply) | | 326 | 425 | 413 |

## Item matching, one layer at a time

Every item mention in sets A, B and C that has saved scores (332: the deal text, the handwritten challan and the bill line for each item). Each row replays one layer on those scores. 'Asked' means Billkul shows the item to a person instead of matching it.

| Method | Matched without asking | Asked a person | Wrong matches |
| --- | --- | --- | --- |
| bge-m3 + spelling, best match | 332/332 | 0 | 1 |
| + Qwen3 reranker, best match | 332/332 | 0 | 3 |
| Reranker, only if it is at least 0.8 sure | 331/332 | 1 | 2 |
| + code checks (size, pack, brand), best match | 332/332 | 0 | 2 |
| Billkul: + asks when the lead is under 0.10 | 328/332 | 4 | 0 |

Wrong matches by paper: bge-m3 + spelling, best match: hinglish deal text 1, challan photo (ocr of a handwriting-style font) 0, printed bill line 0; + Qwen3 reranker, best match: hinglish deal text 2, challan photo (ocr of a handwriting-style font) 0, printed bill line 1; Billkul: + asks when the lead is under 0.10: hinglish deal text 0, challan photo (ocr of a handwriting-style font) 0, printed bill line 0.

The wrong ones: A: 'maggi peti' -> SKU-MAG-04; B: 'TATA SALT LITE 1KG' -> SKU-TSL-1K; C: 'fortune tin' -> SKU-FOR-1L; C: 'patanjali dant kanti' -> SKU-PSD-150.

Not in the table: 3 bill lines for items that are not in the catalogue (EVEREST GARAM MSL 100G, SANTOOR SANDAL 100G, PTJL DANT KANTI 200G). Billkul said 'no match' for all of them; a matcher that always picks its best candidate would have named some item for each.
Also not in the table: B: TATA SALT 1KG. In set B two Tata Salt lines (regular and Lite) were folded into one item line, so this line's scores were not kept; set B's scorer counts both lines wrong (35/37 above). No money moved: Billkul asked whether Lite is the same item. Answering 'no' brings the regular line back and holds the right Rs 100; answering 'yes' (wrongly) would hold Rs 450 and leave the regular line unchecked. Known limit: two bill lines matched to one item overwrite each other (decide.py); not changed before submission.
Also not scored: 5 deal-text or challan mentions of items not in the catalogue (sets A e18, B b14, C c02). In each of those deals Billkul asked a person instead of matching. Every catalogue item in every deal was matched by at least one of its mentions (checked per deal, so no two items were swapped).

Reading: every layer alone gets almost everything right on this data, and each one still makes a wrong match somewhere. Billkul's last rule (ask when the best item leads the next by under 0.10) turns those into questions. No threshold is changed before submission.
