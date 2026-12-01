# How Billkul was measured

1. **Freeze first.** The extraction prompt, matcher, decision rules, catalogue and both baselines were hashed in `FROZEN.txt` before any test deal existed. Every later change to them is logged there with its new hash.
2. **Independent test deals.** A separate helper, which could read only the catalogue, the supplier list and the purchase history (never Billkul's code or prompts), wrote each deal and its true answer from plain business rules:
   - Hinglish WhatsApp chat;
   - challan lines;
   - supplier invoice;
   - expected pay / hold / ask and the exact amount.

   `render_eval.py` turns each deal into `agreement.txt`, `challan.jpg` (handwriting-style font) and `invoice.pdf` (two layouts).
3. **Four systems, the same inputs** (all read by the same SIE models: docling, LightOnOCR):
   - `keyword`: regex + difflib + Billkul's plain-code decision step, with no models after reading;
   - `llm_only`: one Qwen3.8-27B call asked for the decision directly;
   - `llm_context`: the same, plus the catalogue and the supplier's 30-day purchase history;
   - `billkul`: the full pipeline.
4. **Scoring** (`run_eval.py`):
   - decision right;
   - exact amount to withhold (±₹1);
   - rupees overpaid versus wrongly withheld (a system that asks pays nothing yet, so it cannot overpay);
   - deals paid when they should have asked;
   - item matching;
   - deal-term extraction;
   - cost from SIE's own `credits_charged` (the one-time catalogue index is reported separately).
5. **Order of events.**
   - Set A (26 deals) was run once on frozen code → `setA_frozen/`.
   - Its misses were fixed (logged in `FROZEN.txt`).
   - A fresh set B (16 deals, different products, written after the fixes) was run → `setB/`.
   - Set A was re-run after the fixes → `setA_after_fixes/`. This run is tuned on A, so it is not a fair claim.

Run: `EVAL_SET=A uv run python eval/run_eval.py` or `EVAL_SET=B ...` (first runs on cold models take minutes; results are cached).
