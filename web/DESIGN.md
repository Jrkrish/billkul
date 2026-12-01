# Billkul approval screen: design direction

**Design read:** an internal back-office review tool for the purchase desk of an Indian kirana wholesaler (the owner or the munim, often on a phone), in an Indian account-book (bahi-khata) visual language. Dial: **ENERGY 1 / RHYTHM 2 / MOTION 1**.

- **ENERGY 1:** this is a working tool used many times a day, not a landing page. Calm and dense is correct.
- **RHYTHM 2:** each part of a bill has a different shape: decision line, question, three source documents, reconciliation table, message, approval. They should not all look like the same card.
- **MOTION 1:** hover and focus states only. Nothing on a money screen should move on its own.

## Decisions and their reasons (R-31)
| Decision | Reason |
| --- | --- |
| Cream paper background, dark ink text, thin blue ruling | Purchase checking in India is done in ruled account books; the screen should feel like the book it replaces, not like a SaaS dashboard |
| Red margin rule on the left of the bill sheet | The one identity motif: every bahi-khata page has it. Used once per sheet, not as a stripe on every row |
| Red ink only for money held back (withhold, claims, failed checks) | In Indian ledgers red marks deductions; this keeps red meaningful instead of decorative |
| One accent: deep ink blue for actions and the "pay" figure | Actions must be findable; one accent, used only on the primary action, links and focus |
| Palette: paper, ink, ruling blue, deduction red (+ amber only for "needs your answer") | 3 core colours + 1 state colour (R-29); amber is a real state, not decoration |
| The decision shown as one ledger stamp ("PAY" / "HOLD" / "ASK") | One focal point per screen; a stamp is how a passed voucher is marked in a paper office |
| IBM Plex Sans + IBM Plex Sans Devanagari | One family drawn for both Latin and Devanagari, so the English draft and the Hindi message read as one voice; tabular numerals line up rupee columns |
| Rupee amounts with tabular numerals, right-aligned | The core task is comparing numbers down columns |
| Bills listed as a register (rows), not cards | A list of bills is a register; rows are scannable and denser on a phone |
| A 3-way reconciliation table (agreed / received / billed / allowed / difference) at the centre | It is exactly the check the munim does by hand; the content defines the layout (C-3) |
| Status words in plain text with a small square marker, not capsule badges | Status is real data, so it is shown, but without pill + glow styling (R-09) |
| Radius 2-4 px | Paper has square corners; a small radius only on buttons for touch comfort |
| Shadow only under the bill sheet | One elevation level: the sheet sits on the desk; nothing else floats (R-12) |
| Day (paper) theme by default, with a working Night toggle | Paper is the identity; night mode exists for late evening bookkeeping and is fully supported (R-21, R-34) |
| No icons except check/cross marks in the checks list | The marks are the ledger's own tick and cross; no generic icon set (R-04) |

## Delivery gate (anti-slop), checked 1 Dec 2026 in the browser
| Rule | Result | Evidence |
| --- | --- | --- |
| R-02 em dash | PASS | 0 occurrences of the em-dash character in `web/index.html` |
| R-03 mobile | PASS | At 375 px: page width 375 = viewport, no element overflows, no button or input under 44 px tall; the reconciliation table stacks into labelled rows |
| R-17 / R-36 / R-38 numbers and claims | PASS | Every number on screen comes from the bill's result file; no statistics, testimonials or trust badges |
| R-24 / R-26 every control works | PASS | Row → opens bill; ₹255 → re-decides to "Hold ₹100, pay ₹2,550"; Approve → "Approved… written to the ledger" + download; Undo → back to open; Reject → dialog → "Rejected" stamp; Night/Day → theme switches and persists; "Open the PDF" and challan photo open the files |
| R-27 states | PASS | Loading ("Loading bills…", "Opening the bill…"), empty list (instructions to run the pipeline), error (list and sheet: message + "Try again"; tested with a missing bill), message "being written" state |
| R-25 contrast | PASS | Lowest pair 5.72:1 (amber on register paper, day); all text pairs ≥ 4.5:1 in both themes (computed) |
| R-32 keyboard | PASS | Tab reaches bill rows with a visible 3 px focus ring; Enter opens the bill and moves focus to it; Reject dialog opens focused on "Keep it open" and closes with Escape |
| R-34 / R-21 themes | PASS | Day (default, paper identity) and Night both checked on the full sheet |
| R-39 semantics | PASS | `lang="en"`, Hindi blocks `lang="hi"`, one `h1` per sheet, header/nav/main/footer, buttons for actions, links for files, labelled inputs, image alt text, `cursor: pointer` in base CSS |
| R-40 performance | PASS (code) | Images and iframes have width/height; no blocking third-party script; not measured with Lighthouse |
| R-09 / R-11 / R-12 badges, radius, shadow | PASS | No capsule badges; radius 2-4 px; one shadow (the bill sheet) |
| Console | PASS | No errors in normal use; the only error seen was the 404 from the deliberate missing-bill test |
