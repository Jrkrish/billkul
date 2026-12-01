# Billkul eval: 26 synthetic deals (generated independently; see eval/README.md)

| | Keyword + fuzzy baseline | One-call LLM (Qwen3.8-27B) | **Billkul** |
| --- | --- | --- | --- |
| Decision correct (pay / hold / ask) | 46% (12/26) | 81% (21/26) | **88% (23/26)** |
| Amount to withhold exact (±₹1), pay/hold deals | 21% (4/19) | 53% (10/19) | **84% (16/19)** |
| Bill line → right catalogue item (or 'no match') | 71% (30/42) | — | **83% (35/42)** |
| Deal terms extracted (qty, rate, credit days, freight) | 49% (66/136) | — | **96% (130/136)** |
| SIE cost per deal (incl. reading) | 55 credits ($0.0005) | 147 credits ($0.0015) | 386 credits ($0.0039); 727 with the Hindi reply |



## Per deal
| id | expected | keyword | llm_only | billkul |
| --- | --- | --- | --- | --- |
| e01 | hold_and_claim ₹315.00 | needs_answer  ✗ | hold_and_claim ₹306.00 ✓ | hold_and_claim ₹315.00 ✓ |
| e02 | hold_and_claim ₹268.80 | needs_answer  ✗ | hold_and_claim ₹216.00 ✓ | hold_and_claim ₹268.80 ✓ |
| e03 | hold_and_claim ₹750.00 | needs_answer  ✗ | hold_and_claim ₹750.00 ✓ | hold_and_claim ₹750.00 ✓ |
| e04 | hold_and_claim ₹4,484.00 | hold_and_claim ₹4,484.00 ✓ | hold_and_claim ₹4,560.00 ✓ | hold_and_claim ₹4,484.00 ✓ |
| e05 | hold_and_claim ₹247.80 | needs_answer  ✗ | hold_and_claim ₹243.00 ✓ | hold_and_claim ₹247.80 ✓ |
| e06 | needs_answer  | needs_answer  ✓ | needs_answer  ✓ | needs_answer  ✓ |
| e07 | pay  | pay  ✓ | pay  ✓ | pay  ✓ |
| e08 | needs_answer  | needs_answer  ✓ | needs_answer  ✓ | needs_answer  ✓ |
| e09 | pay  | needs_answer  ✗ | pay  ✓ | pay  ✓ |
| e10 | pay  | pay  ✓ | needs_answer  ✗ | pay  ✓ |
| e11 | needs_answer  | pay  ✗ | hold_and_claim ₹150.00 ✗ | pay  ✗ |
| e12 | pay  | needs_answer  ✗ | pay  ✓ | pay  ✓ |
| e13 | pay  | needs_answer  ✗ | pay  ✓ | pay  ✓ |
| e14 | pay  | needs_answer  ✗ | pay  ✓ | pay  ✓ |
| e15 | pay  | needs_answer  ✗ | pay  ✓ | pay  ✓ |
| e16 | needs_answer  | needs_answer  ✓ | needs_answer  ✓ | needs_answer  ✓ |
| e17 | hold_and_claim ₹3,964.80 | needs_answer  ✗ | hold_and_claim ₹3,360.00 ✓ | hold_and_claim ₹3,964.80 ✓ |
| e18 | needs_answer  | needs_answer  ✓ | pay  ✗ | needs_answer  ✓ |
| e19 | pay  | needs_answer  ✗ | pay  ✓ | hold_and_claim ₹20.16 ✗ |
| e20 | pay  | needs_answer  ✗ | pay  ✓ | needs_answer  ✗ |
| e21 | hold_and_claim ₹265.50 | hold_and_claim ₹265.50 ✓ | needs_answer  ✗ | hold_and_claim ₹265.50 ✓ |
| e22 | hold_and_claim ₹710.00 | hold_and_claim ₹500.00 ✓ | hold_and_claim ₹500.00 ✓ | hold_and_claim ₹710.00 ✓ |
| e23 | needs_answer  | needs_answer  ✓ | hold_and_claim ₹236.00 ✗ | needs_answer  ✓ |
| e24 | needs_answer  | needs_answer  ✓ | needs_answer  ✓ | needs_answer  ✓ |
| e25 | hold_and_claim ₹1,856.00 | hold_and_claim ₹1,654.40 ✓ | hold_and_claim ₹1,232.00 ✓ | hold_and_claim ₹3,088.00 ✓ |
| e26 | hold_and_claim ₹3,450.00 | needs_answer  ✗ | hold_and_claim ₹3,450.00 ✓ | hold_and_claim ₹3,450.00 ✓ |
