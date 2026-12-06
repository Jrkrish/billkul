# Model bake-off: the rule, written before any run

Written 6 Dec 2026, before any bake-off run. Branch `bakeoff`, from `bd69230`. No production model changes in this round.

## Why

A judge's own approach (Superlinked workshop, 5 Dec) starts from one baseline: small, task-specific models used correctly, with your own data deciding which model fits. Billkul uses one large model, Qwen3.8-27B, for extraction. This bake-off measures, on Billkul's own labelled sets, whether a smaller model on SIE gives the same decisions for less.

## What is swapped (one model at a time; everything else as in `bd69230`)

| Step | Today | Swap(s) |
| --- | --- | --- |
| Extraction (deal, challan, bill to typed JSON) | `Qwen/Qwen3.8-27B-FP8` | `Qwen/Qwen3.5-4B` |
| Catalogue rerank | `Qwen/Qwen3-Reranker-4B` | `Qwen/Qwen3-Reranker-0.6B`, `tencent/R3-rerank-0.6b` |
| Handwritten challan OCR | `lightonai/LightOnOCR-3-4B` | `lightonai/LightOnOCR-2-1B` |

These steps are not swapped:

- **Speech:** the account's only other speech model, `nvidia/parakeet-tdt-0.6b-v3`, covers 25 European languages and not Hindi (model card, read 6 Dec 2026).
- **The Hindi reply and translation:** no labels exist to score them.
- **The guard:** the account has no drop-in smaller Qwen3Guard.

Only the decision path runs: read, extract, match, decide. No reply is built.

## Which sets choose, and which only confirm

- **Selection sets (all seen while building):**
  - text sets A (26 deals) and B (16), for every swap;
  - voice sets D (24), E (12) and F (12), for the extraction swap only, using the stored transcripts.
- **Confirmation set:** set C (16, the hold-out). Each surviving candidate runs on C once. The result is reported whatever it shows. Set C never selects.

## The rule

A swap becomes a candidate only if all three hold on the selection sets combined:

1. "Decided right" (pay, hold or ask, as labelled) is equal to or higher than today's model.
2. Rupees overpaid are equal to or lower than today's model.
3. SIE credits per deal are lower than today's model.

Ties count as passing rules 1 and 2.

## Fairness notes

- Today's model results come from the disk cache. Each swap makes fresh calls, and a fresh run of the same model can differ (case01, 3 Dec).
- To measure that run-to-run variation, today's extraction model is also re-run fresh, with the cache off, on set B. The variation is reported next to the swaps.
- Each new model is warmed with one small call, and its cold start is recorded.

## What gets reported

- **One table per step:** model, decisions right, rupees overpaid, exact holds, item matches right, credits per deal, seconds per deal and cold start.
- **The verdict per swap:** candidate or not, and the set C result for each candidate.
- **No outcome changes the code in this round.** Adopting a model is a separate change with its own eval check, so the README numbers keep matching the code.
