# Eval set B: 16 synthetic deals

| | Keyword + fuzzy | One LLM call | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 38% (6/16) | 75% (12/16) | 69% (11/16) | 100% (16/16) |
| Amount to withhold exact (±₹1), pay/hold deals | 17% (2/12) | 42% (5/12) | 50% (6/12) | 100% (12/12) |
| ₹ that would be OVERPAID (under-claimed) | ₹0.00 | ₹241.92 | ₹89.50 | ₹0.00 |
| Deals paid when it should have asked | 0 | 2 | 3 | 0 |
| ₹ wrongly withheld (over-claimed) | ₹0.00 | ₹44.20 | ₹40.20 | ₹0.00 |
| Bill line → right catalogue item / 'no match' | 73% (27/37) | — | — | 95% (35/37) |
| Deal terms extracted (qty, rate, credit, freight) | 28% (30/106) | — | — | 95% (101/106) |
| SIE credits per deal (incl. reading; 1 credit = $0.00001) | 57 | 163 | 368 | 425 (+ Hindi reply: 646) |
| One-time catalogue indexing (not per deal) | | | | 6216 credits |

## Per deal (D = decision right, A = amount right)
| id | expected | keyword | llm_only | llm_context | billkul |
| --- | --- | --- | --- | --- | --- |
| b01 | hold_and_claim ₹2,926.40 | needs_answer D✗ A✗ | hold_and_claim ₹2,952.80 D✓ A✗ | hold_and_claim ₹2,952.80 D✓ A✗ | hold_and_claim ₹2,926.40 D✓ A✓ |
| b02 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| b03 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| b04 | hold_and_claim ₹800.00 | needs_answer D✗ A✗ | hold_and_claim ₹800.00 D✓ A✓ | hold_and_claim ₹800.00 D✓ A✓ | hold_and_claim ₹800.00 D✓ A✓ |
| b05 | pay | needs_answer D✗ A✗ | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ |
| b06 | needs_answer | needs_answer D✓ | hold_and_claim ₹300.00 D✗ | hold_and_claim ₹300.00 D✗ | needs_answer D✓ |
| b07 | pay | needs_answer D✗ A✗ | hold_and_claim ₹10.80 D✗ A✗ | hold_and_claim ₹10.80 D✗ A✗ | pay D✓ A✓ |
| b08 | hold_and_claim ₹169.92 | needs_answer D✗ A✗ | hold_and_claim ₹96.00 D✓ A✗ | error D✗ A✗ | hold_and_claim ₹169.92 D✓ A✓ |
| b09 | needs_answer | needs_answer D✓ | needs_answer D✓ | pay D✗ | needs_answer D✓ |
| b10 | pay | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| b11 | hold_and_claim ₹1,375.50 | needs_answer D✗ A✗ | hold_and_claim ₹1,207.50 D✓ A✗ | hold_and_claim ₹1,290.00 D✓ A✗ | hold_and_claim ₹1,375.50 D✓ A✓ |
| b12 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| b13 | hold_and_claim ₹84.00 | needs_answer D✗ A✗ | hold_and_claim ₹88.00 D✓ A✗ | hold_and_claim ₹80.00 D✓ A✗ | hold_and_claim ₹84.00 D✓ A✓ |
| b14 | needs_answer | needs_answer D✓ | pay D✗ | pay D✗ | needs_answer D✓ |
| b15 | pay | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| b16 | hold_and_claim ₹627.00 | needs_answer D✗ A✗ | hold_and_claim ₹630.00 D✓ A✗ | hold_and_claim ₹630.00 D✓ A✗ | hold_and_claim ₹627.00 D✓ A✓ |
