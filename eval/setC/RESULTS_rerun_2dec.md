# Eval set C: 16 synthetic deals

| | Keyword + fuzzy | One LLM call | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 31% (5/16) | 75% (12/16) | 75% (12/16) | 88% (14/16) |
| Amount to withhold exact (±₹1), pay/hold deals | 0% (0/11) | 45% (5/11) | 45% (5/11) | 82% (9/11) |
| ₹ that would be OVERPAID (under-claimed) | ₹0.00 | ₹2,678.60 | ₹2,880.60 | ₹0.00 |
| Deals paid when it should have asked | 0 | 2 | 2 | 0 |
| ₹ wrongly withheld (over-claimed) | ₹0.00 | ₹94.40 | ₹132.00 | ₹0.00 |
| Bill line → right catalogue item / 'no match' | 60% (21/35) | — | — | 100% (35/35) |
| Deal terms extracted (qty, rate, credit, freight) | 23% (23/100) | — | — | 88% (88/100) |
| SIE credits per deal (incl. reading; 1 credit = $0.00001) | 57 | 152 | 214 | 413 (+ Hindi reply: 571) |
| One-time catalogue indexing (not per deal) | | | | 6216 credits |

## Per deal (D = decision right, A = amount right)
| id | expected | keyword | llm_only | llm_context | billkul |
| --- | --- | --- | --- | --- | --- |
| c01 | hold_and_claim ₹84.00 | needs_answer D✗ A✗ | hold_and_claim ₹100.00 D✓ A✗ | hold_and_claim ₹105.00 D✓ A✗ | needs_answer D✗ A✗ |
| c02 | needs_answer | needs_answer D✓ | pay D✗ | pay D✗ | needs_answer D✓ |
| c03 | pay | needs_answer D✗ A✗ | needs_answer D✗ A✗ | needs_answer D✗ A✗ | pay D✓ A✓ |
| c04 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| c05 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| c06 | hold_and_claim ₹4,851.00 | needs_answer D✗ A✗ | hold_and_claim ₹4,851.00 D✓ A✓ | hold_and_claim ₹4,851.00 D✓ A✓ | hold_and_claim ₹4,851.00 D✓ A✓ |
| c07 | pay | needs_answer D✗ A✗ | hold_and_claim ₹40.00 D✗ A✗ | hold_and_claim ₹72.60 D✗ A✗ | pay D✓ A✓ |
| c08 | hold_and_claim ₹2,423.40 | needs_answer D✗ A✗ | hold_and_claim ₹124.00 D✓ A✗ | hold_and_claim ₹124.00 D✓ A✗ | hold_and_claim ₹2,423.40 D✓ A✓ |
| c09 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| c10 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
| c11 | needs_answer | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ | needs_answer D✓ |
| c12 | hold_and_claim ₹3,162.40 | needs_answer D✗ A✗ | hold_and_claim ₹2,783.20 D✓ A✗ | hold_and_claim ₹2,581.20 D✓ A✗ | hold_and_claim ₹3,162.40 D✓ A✓ |
| c13 | hold_and_claim ₹450.00 | needs_answer D✗ A✗ | hold_and_claim ₹450.00 D✓ A✓ | hold_and_claim ₹450.00 D✓ A✓ | hold_and_claim ₹450.00 D✓ A✓ |
| c14 | hold_and_claim ₹141.60 | needs_answer D✗ A✗ | hold_and_claim ₹180.00 D✓ A✗ | hold_and_claim ₹180.00 D✓ A✗ | needs_answer D✗ A✗ |
| c15 | needs_answer | needs_answer D✓ | hold_and_claim ₹470.00 D✗ | hold_and_claim ₹470.00 D✗ | needs_answer D✓ |
| c16 | pay | needs_answer D✗ A✗ | pay D✓ A✓ | pay D✓ A✓ | pay D✓ A✓ |
