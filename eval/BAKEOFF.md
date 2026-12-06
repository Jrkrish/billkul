# Model bake-off

Rule: `eval/BAKEOFF_RULE.md` (written before any run). Every swap changes one model; the rest is the code at `bd69230`. Today's model comes first in each table. Credits per deal count cached calls at their original cost. Cold start is the seconds of the first small call to the model (`warm`).

## extract

Today: `Qwen/Qwen3.8-27B-FP8`. Selection sets: A, B, D, E, F. Set C confirms only.

| model | set | deals | right | asked | wrong | Rs overpaid | bill lines right | deal fields right | challan right | credits per deal | cold start (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen/Qwen3.8-27B-FP8 (today) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 564.8 | — |
| Qwen/Qwen3.8-27B-FP8 (today) (fresh) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 499.1 | — |
| Qwen/Qwen3.8-27B-FP8 (today) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 813.6 | — |
| Qwen/Qwen3.8-27B-FP8 (today) (fresh) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 32/37 | 36/36 | 513.8 | — |
| Qwen/Qwen3.8-27B-FP8 (today) | C | 16 | 14 | 2 | 0 | Rs 0.00 | 35/35 | 30/34 | 34/34 | 704.3 | — |
| Qwen/Qwen3.8-27B-FP8 (today) | D | 24 | 9 | 15 | 0 | Rs 0.00 | — | — | — | 183.1 | — |
| Qwen/Qwen3.8-27B-FP8 (today) | E | 12 | 4 | 8 | 0 | Rs 0.00 | — | — | — | 182.8 | — |
| Qwen/Qwen3.8-27B-FP8 (today) | F | 12 | 0 | 12 | 0 | Rs 0.00 | — | — | — | 169.8 | — |
| Qwen/Qwen3.5-4B | A | 26 | 21 | 5 | 0 | Rs 0.00 | 42/42 | 31/42 | 40/41 | 357.8 | 1.7 |
| Qwen/Qwen3.5-4B | B | 16 | 15 | 1 | 0 | Rs 0.00 | 35/37 | 19/37 | 36/36 | 473.6 | 1.7 |
| Qwen/Qwen3.5-4B | C | not run | | | | | | | | | |
| Qwen/Qwen3.5-4B | D | 24 | 7 | 17 | 0 | Rs 0.00 | — | — | — | 168.1 | 1.7 |
| Qwen/Qwen3.5-4B | E | 12 | 3 | 9 | 0 | Rs 0.00 | — | — | — | 177.3 | 1.7 |
| Qwen/Qwen3.5-4B | F | 12 | 0 | 12 | 0 | Rs 0.00 | — | — | — | 169.3 | 1.7 |

Adapter for `Qwen/Qwen3.5-4B`: schema type arrays rewritten as anyOf (same meaning).

- `Qwen/Qwen3.5-4B`: **not a candidate**. right 46/90 against 55/90 (fails); overpaid Rs 0.00 against Rs 0.00 (ok); credits per deal 401.9 against 504.7 fresh on set A, B (ok); not comparable on set D, E, F (no fresh run of today's models or no credits).
  - Set C, confirmation (does not select): not run.

## rerank

Today: `Qwen/Qwen3-Reranker-4B`. Selection sets: A, B. Set C confirms only.

| model | set | deals | right | asked | wrong | Rs overpaid | bill lines right | deal fields right | challan right | credits per deal | cold start (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen/Qwen3-Reranker-4B (today) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 564.8 | — |
| Qwen/Qwen3-Reranker-4B (today) (fresh) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 499.1 | — |
| Qwen/Qwen3-Reranker-4B (today) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 813.6 | — |
| Qwen/Qwen3-Reranker-4B (today) (fresh) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 32/37 | 36/36 | 513.8 | — |
| Qwen/Qwen3-Reranker-4B (today) | C | 16 | 14 | 2 | 0 | Rs 0.00 | 35/35 | 30/34 | 34/34 | 704.3 | — |
| Qwen/Qwen3-Reranker-0.6B | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 547.4 | 1.2 |
| Qwen/Qwen3-Reranker-0.6B | B | 16 | 15 | 1 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 789.6 | 1.2 |
| Qwen/Qwen3-Reranker-0.6B | C | not run | | | | | | | | | |
| tencent/R3-rerank-0.6b | A | 26 | 25 | 1 | 0 | Rs 0.00 | 41/42 | 41/42 | 41/41 | 487.6 | 1.1 |
| tencent/R3-rerank-0.6b | B | 16 | 12 | 4 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 789.6 | 1.1 |
| tencent/R3-rerank-0.6b | C | not run | | | | | | | | | |

- `Qwen/Qwen3-Reranker-0.6B`: **not a candidate**. right 41/42 against 42/42 (fails); overpaid Rs 0.00 against Rs 0.00 (ok); credits per deal 639.7 against 504.7 fresh on set A, B (fails).
  - Set C, confirmation (does not select): not run.

- `tencent/R3-rerank-0.6b`: **not a candidate**. right 37/42 against 42/42 (fails); overpaid Rs 0.00 against Rs 0.00 (ok); credits per deal 602.7 against 504.7 fresh on set A, B (fails).
  - Set C, confirmation (does not select): not run.

## ocr

Today: `lightonai/LightOnOCR-3-4B`. Selection sets: A, B. Set C confirms only.

| model | set | deals | right | asked | wrong | Rs overpaid | bill lines right | deal fields right | challan right | credits per deal | cold start (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| lightonai/LightOnOCR-3-4B (today) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 564.8 | — |
| lightonai/LightOnOCR-3-4B (today) (fresh) | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 499.1 | — |
| lightonai/LightOnOCR-3-4B (today) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 813.6 | — |
| lightonai/LightOnOCR-3-4B (today) (fresh) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 32/37 | 36/36 | 513.8 | — |
| lightonai/LightOnOCR-3-4B (today) | C | 16 | 14 | 2 | 0 | Rs 0.00 | 35/35 | 30/34 | 34/34 | 704.3 | — |
| lightonai/LightOnOCR-2-1B | A | 26 | 26 | 0 | 0 | Rs 0.00 | 42/42 | 41/42 | 41/41 | 571.8 | 163.3 |
| lightonai/LightOnOCR-2-1B (fresh) | A | 26 | 25 | 1 | 0 | Rs 0.00 | 42/42 | 40/42 | 41/41 | 693.1 | 163.3 |
| lightonai/LightOnOCR-2-1B | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 702.8 | 163.3 |
| lightonai/LightOnOCR-2-1B (fresh) | B | 16 | 16 | 0 | 0 | Rs 0.00 | 35/37 | 33/37 | 36/36 | 794.6 | 163.3 |
| lightonai/LightOnOCR-2-1B | C | not run | | | | | | | | | |

- `lightonai/LightOnOCR-2-1B`: **not a candidate**. right 41/42 against 42/42 (fails); overpaid Rs 0.00 against Rs 0.00 (ok); credits per deal 731.8 against 504.7 fresh on set A, B (fails).
  - Set C, confirmation (does not select): not run.

## Run-to-run variation

Today's models on set B, cache off, against the cached baseline: right 16 against 16; asked 0 against 0; wrong 0 against 0; error 0 against 0; overpaid Rs 0.00 against Rs 0.00; credits per deal 513.81 against 813.56.

Which runs each rule used:
- The written rule did not say whether credits come from fresh or cached runs. Cached credits for today's models come from older runs and were found not comparable with fresh runs, so rule 3 compares fresh against fresh.
- Rule 3 (credits per deal): today's fresh run (`<set>__none__none__fresh.json`) on each selection set where it exists, against the swap's own fresh run when it exists, otherwise its normal run. A selection set with no fresh run of today's models is reported as not comparable for rule 3, and the rule is judged on the sets that have one.
- Rules 1 and 2 (right, overpaid): the swap's fresh run when it exists, otherwise its normal run, against today's cached run (the frozen decisions).
- Fresh runs are their own table rows, labelled "(fresh)".
- The OCR swap's first verdict ("candidate") compared its credits with cached figures for today's models and was wrong.
