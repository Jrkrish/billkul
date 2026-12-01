# Eval set A: 26 synthetic deals

| | Keyword + fuzzy | One LLM call | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 50% (13/26) | 81% (21/26) | 85% (22/26) | 100% (26/26) |
| Amount to withhold exact (±₹1), pay/hold deals | 21% (4/19) | 53% (10/19) | 58% (11/19) | 100% (19/19) |
| ₹ that would be OVERPAID (under-claimed) | ₹411.60 | ₹1,505.40 | ₹973.40 | ₹0.00 |
| Deals paid when it should have asked | 0 | 3 | 3 | 0 |
| ₹ wrongly withheld (over-claimed) | ₹0.00 | ₹76.00 | ₹76.00 | ₹0.00 |
| Bill line → right catalogue item / 'no match' | 81% (34/42) | — | — | 100% (42/42) |
| Deal terms extracted (qty, rate, credit, freight) | 49% (66/136) | — | — | 96% (130/136) |
| SIE credits per deal (incl. reading; 1 credit = $0.00001) | 55 | 147 | 219 | 326 (+ Hindi reply: 660) |
| One-time catalogue indexing (not per deal) | | | | 3108 credits |

## Per deal (D = decision right, A = amount right)
| id | expected | keyword | llm_only | llm_context | billkul |
| --- | --- | --- | --- | --- | --- |
| e01 | hold_and_claim ₹315.00 | needs_answer D✗ A✗ | hold_and_claim ₹306.00 D✓ A✗ | hold_and_claim ₹306.00 D✓ A✗ | hold_and_claim ₹315.00 D✓ A✓ |
| e02 | hold_and_claim ₹268.80 | needs_answer D✗ A✗ | hold_and_claim ₹216.00 D✓ A✗ | hold_and_claim ₹252.00 D✓ A✗ | hold_and_claim ₹268.80 D✓ A✓ |
| e03 | hold_and_claim ₹750.00 | needs_answer D✗ A✗ | hold_and_claim ₹750.00 D✓ A✓ | hold_and_claim ₹750.00 D✓ A✓ | hold_and_claim ₹750.00 D✓ A✓ |
| e04 | hold_and_claim ₹4,484.00 | hold_and_claim ₹4,484.00 D✓ A✓ | hold_and_claim ₹4,560.00 D✓ A✗ | hold_and_claim ₹4,560.00 D✓ A✗ | hold_and_claim ₹4,484.00 D✓ A✓ |
| e05 | hold_and_claim ₹247.80 | needs_answer D✗ A✗ | hold_and_claim ₹243.00 D✓ A✗ | hold_and_claim ₹243.00 D✓ A✗ | hold_and_claim ₹247.80 D✓ A✓ |
| e06 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| e07 | pay | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e08 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| e09 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e10 | pay | pay D✓ A✓ | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ |
| e11 | needs_answer | needs_answer D✓ | hold_and_claim ₹150.00 D✗ | hold_and_claim ₹150.00 D✗ | needs_answer D✓ |
| e12 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e13 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e14 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e15 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e16 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| e17 | hold_and_claim ₹3,964.80 | needs_answer D✗ A✗ | hold_and_claim ₹3,360.00 D✓ A✗ | hold_and_claim ₹3,456.00 D✓ A✗ | hold_and_claim ₹3,964.80 D✓ A✓ |
| e18 | needs_answer | needs_answer D✓ | pay D✗ | pay D✗ | needs_answer D✓ |
| e19 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e20 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| e21 | hold_and_claim ₹265.50 | hold_and_claim ₹265.50 D✓ A✓ | needs_answer D✗ A✗ | needs_answer D✗ A✗ | hold_and_claim ₹265.50 D✓ A✓ |
| e22 | hold_and_claim ₹710.00 | hold_and_claim ₹500.00 D✓ A✗ | hold_and_claim ₹500.00 D✓ A✗ | hold_and_claim ₹500.00 D✓ A✗ | hold_and_claim ₹710.00 D✓ A✓ |
| e23 | needs_answer | needs_answer D✓ | hold_and_claim ₹236.00 D✗ | hold_and_claim ₹236.00 D✗ | needs_answer D✓ |
| e24 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| e25 | hold_and_claim ₹1,856.00 | hold_and_claim ₹1,654.40 D✓ A✗ | hold_and_claim ₹1,232.00 D✓ A✗ | hold_and_claim ₹1,632.00 D✓ A✗ | hold_and_claim ₹1,856.00 D✓ A✓ |
| e26 | hold_and_claim ₹3,450.00 | needs_answer D✗ A✗ | hold_and_claim ₹3,450.00 D✓ A✓ | hold_and_claim ₹3,450.00 D✓ A✓ | hold_and_claim ₹3,450.00 D✓ A✓ |
