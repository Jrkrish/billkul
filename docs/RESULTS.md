# Results in full

The README shows the headline tables (hold-out set C and voice sets E and F). Everything measured is here, in the order it was measured, with what each set may and may not claim.

Measured with an independent, synthetic test set. The method protects against grading our own homework:
- A separate helper wrote the deals and their true answers from the business rules alone, without seeing any Billkul code or prompts.
- The baselines and the system code were **hash-frozen before each test set existed** (`eval/FROZEN.txt`).
- A deal that **asks** a question pays nothing yet, so the "overpaid" row counts only real money lost.

**Newest hold-out, set C (16 deals, code frozen 1 Dec 2026 before the deals were written):**

| | Keyword + fuzzy | One LLM call (Qwen3.8-27B) | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 31% (5/16) | 75% (12/16) | 75% (12/16) | **88% (14/16)** |
| Amount to withhold exact (±₹1) | 0% (0/11) | 45% (5/11) | 45% (5/11) | **82% (9/11)** |
| ₹ that would be **overpaid** | ₹0 | ₹2,678.60 | ₹2,880.60 | **₹0** |
| Deals **paid when it should have asked** | 0 | 2 | 2 | **0** |
| ₹ wrongly withheld | ₹0 | ₹94.40 | ₹132.00 | **₹0** |
| Bill line → right catalogue item or "no match" | 60% (21/35) | — | — | **100% (35/35)** |
| Deal terms extracted (qty, rate, credit days, freight) | 23% (23/100) | — | — | 88% (88/100) |
| SIE credits per deal (1 credit = $0.00001) | 57 | 152 | 214 | 413 (582 with the Hindi message) |

**Billkul's two misses on set C** (c01 Maggi, c14 Parle-G): it was only about 50% sure that an item name on the bill or slip was the catalogue item, so it **asked a person to confirm the item** instead of holding. The claim it had computed was exactly right (₹84.00 and ₹141.60), but the scorer counts "ask" as wrong when the answer is "hold", and so do we. No money would have moved without a person.

**Hindi messages on set C:** all **10 messages Billkul drafted** passed every check (c01 and c14 produced none, because Billkul asked instead of holding). Four chats on set C mix in Devanagari lines.

**What changed after set C was scored (2 Dec), measured again on all three sets.** Reading set C's mistakes showed Qwen3.8 turning spoken number words into wrong digits: "pachees" (25) became 50, "tees" (30) became 3, "bees" (20) became 2. The decisions survived, because the money uses the challan's count, but the deal terms were wrong. With numbers read by code (model calls reused from cache, so only the code changed):

| Set | Decisions right | Exact amount | Deal terms right | Overpaid |
| --- | --- | --- | --- | --- |
| A | 26/26 | 19/19 | 130 → **132**/136 | ₹0 |
| B | 16/16 | 12/12 | 98 → **101**/106 | ₹0 |
| C | 14/16 (same) | 9/11 (same) | 88 → **93**/100 | ₹0 |

This is measured on sets already seen, so it is a check that nothing broke, not a fresh claim. The headline numbers above stay the frozen ones. A first version of this change dropped set C to 11/16; two of those were bugs in the new reader (fixed) and one was the model inventing a quantity the deal never stated (now dropped, not asked).

**Each stage on its own** (re-run 3 Dec 2026 from cache with today's code, so set C here is a re-run, not its first score; A and B were seen while building). Full report: [eval/STAGES.md](../eval/STAGES.md), made by `uv run python eval/stages.py` with no model calls.

| Stage | Done by | A (dev) | B (dev) | C (hold-out) |
| --- | --- | --- | --- | --- |
| Deal terms extracted | Qwen3.8-27B + code checks | 132/136 | 101/106 | 93/100 |
| Bill line to the right item, or "no match" | bge-m3, Qwen3-Reranker-4B + code checks | 42/42 | 35/37 | 35/35 |
| Decision right | plain Python | 26/26 | 16/16 | 14/16 |
| Exact amount to hold (±₹1) | plain Python | 19/19 | 12/12 | 9/11 |
| Hindi reply passed every check, of those drafted | Qwen3.8, Hy-MT2, Qwen3Guard | 21/22 | 12/13 | 10/10 |

**Item matching, one layer at a time.** Every item mention with saved scores (332 across the three sets, mostly dev data: the deal text, the challan and the bill line for each item), replayed one layer at a time on the four candidates Billkul kept:

| Method | Matched without asking | Asked a person | Wrong matches |
| --- | --- | --- | --- |
| bge-m3 + spelling, best match | 332 | 0 | 1 |
| + Qwen3 reranker, best match | 332 | 0 | 3 |
| Reranker, only if it is at least 0.8 sure | 331 | 1 | 2 |
| + code checks (size, pack, brand), best match | 332 | 0 | 2 |
| **Billkul: + asks when the best item leads the next by under 0.10** | 328 | 4 | **0** |

Every layer alone gets almost everything right on this data, and each still makes a wrong match somewhere ("maggi peti" as the 4-pack, "fortune tin" as the 1-litre). The last rule turns those into questions. Items that are not in the catalogue (3 bill lines, 5 deal or challan mentions) are not in the table: Billkul said "no match" or asked for every one. No threshold was changed after seeing this.

![How Billkul checked this: every SIE call for one bill, with its step, model, time and credits](img/trace.png)

**Voice set D: real WhatsApp voice notes (24, one speaker).** The hold-out sets are text chats, so speech was never measured. The developer recorded 24 deal lines as WhatsApp voice notes; the labels, the scorer and every setting were hashed in `eval/FROZEN.txt` before recording. Half the lines are deliberately tricky (15/50, 14/40, 16/60, English vs Hindi number words). Each note decides a bill built from its label.

| | Before 2 Dec fixes | Numbers read by code | + Whisper word prompt |
| --- | --- | --- | --- |
| Quantity heard right | 11/24 | 11/24 | 8/24 |
| Rate heard right | 7/24 | 7/24 | 5/24 |
| Decided right, no question | 9/24 | 8/24 | 4/24 |
| Asked first (safe) | 7/24 | 10/24 | 15/24 |
| **Decided wrong without asking** | **8/24** | **6/24** | **5/24** |

Plainly: **speech-to-text is the weakest link.** Whisper heard the sounds of the numbers but spelled them as spoken in this speaker's accent ("चार सव पन्रा" for chaar sau pandrah, 415; "अत्तारा सा" for attharah sau, 1,800), and the model then turned those spellings into wrong digits (1,800 → 800, 6,200 → 2,700). Product names and units were heard correctly, which points away from background noise. A word prompt for Whisper fixed product names in a probe on the live clips but made numbers worse here, so Billkul does not use it. Limits: one speaker who is not a fluent Hindi speaker, 24 notes, half adversarial. Per-note table: `eval/voiceD/RESULTS.md`. The recordings themselves stay private.

**Then the numbers were read by sound** (see How it works). On the same 24 notes, **built and tuned on them, so this is not a fair claim**: quantity heard right 11 → 20/24, rate heard right 7 → 16/24, decided right with no question 9 → 15/24, asked first 9/24, and **decided wrong without asking 8 → 0/24** (`eval/voiceD/RESULTS_sound_dev.md`). On 71 existing deal texts the sound reader found no number the old reader didn't. The fair test is **voice set E**: 12 new notes with different products, numbers and word order, labels hashed in `eval/FROZEN.txt` after the reader was finished and before recording, recordings hashed before scoring:

| Voice set E (fair test, 12 new notes) | 2 Dec morning code | Numbers read by sound | + Whisper prompt |
| --- | --- | --- | --- |
| Quantity heard right | 7/12 | 8/12 | 8/12 |
| Rate heard right | 3/12 | **8/12** | 7/12 |
| Decided right, no question | 2/12 | 5/12 | 4/12 |
| Asked first (safe) | 6/12 | 7/12 | 7/12 |
| **Decided wrong without asking** | **4/12** | **0/12** | 1/12 |

One speaker, 12 notes: a small sample. Billkul still asked first on 7 of 12. Per-note table and how the run was done: `eval/voiceE/`.

**Voice set F** (12 more notes, labels hashed before recording, code frozen before scoring; the first run crashed on two unreadable model answers, so the fair run is the frozen code plus only the crash handling, `eval/voiceF/void_first_run/`):

| Voice set F (fair test, 12 new notes) | 2 Dec morning code | Numbers read by sound | + Whisper prompt |
| --- | --- | --- | --- |
| Quantity heard right | 6/12 | 9/12 | 8/12 |
| Rate heard right | 0/12 | 1/12 | 1/12 |
| Decided right, no question | 2/12 | 1/12 | 0/12 |
| Asked first (safe) | 1/12 | 2/12 | 8/12 |
| **Decided wrong without asking** | 9/12 | **9/12** | 4/12 |

What went wrong: 8 of the 12 rates were four digits, said like "barah sau saath" (1,260). On WhatsApp-mic notes Whisper mostly lost "sau", so the reader saw 12, and with no purchase history for these suppliers nothing disagreed with it. Billkul then held almost the whole bill. Pairing a misheard product name by sound (built on set D before F) fired on 2 notes (F04, F09) and turned both from "asked" into "decided wrong"; with it off, F would have been 7/12 wrong instead of 9/12. Per-note table: `eval/voiceF/RESULTS.md`.

**The fix, made after seeing F (not a fair test):** a rate heard only in a voice note never decides money alone. If neither the bill nor a recent bill from the supplier shows the same rate, the owner types the agreed rate (`voice_rate`); a voice deal with no rate heard asks for it (`deal_rate`). Re-scored with the fix (`RESULTS_rule_posthoc.md` in each voice folder):

| With the fix (after seeing F) | D (24) | E (12) | F (12) |
| --- | --- | --- | --- |
| Decided right, no question | 9/24 | 4/12 | 0/12 |
| Asked first (safe) | 15/24 | 8/12 | 12/12 |
| **Decided wrong without asking** | 0/24 | 0/12 | 0/12 |

The cost is plain: on a voice deal with no purchase history, Billkul now asks almost every time, even when it heard the rate right (F10). Sets A, B and C (text chats) did not change. The Maggi demo now asks to confirm ₹420 before holding ₹1,836.80. No fresh voice set has tested the fix.

**Is it the speaker's accent?** (4 Dec, error analysis, not a test; `eval/voice_fleurs/RESULTS.md`.) Every voice note above is one speaker who is not a fluent Hindi speaker. 24 clips of native speakers from Google FLEURS (CC BY 4.0) saying "X sau Y" numbers, mostly years, went through the same speech-to-text: Whisper wrote the right digits for 22 of 27 numbers (6 of the 8 that are not years), against 3 of the developer's 42 rates. But when it wrote a native speaker's number in words, "sau" came out garbled too (नौसो, आट्चो, अट्रा सोग; 4 cases, none recovered by Billkul's number reader), and compressing the native clips to WhatsApp's bitrate changed nothing (23 of 27; the phone microphone and room were not tested). So the misspelling is Whisper's own. Likely, but not shown: the accent, or the reading style (read sentences, mostly familiar years), decides how often it happens; these clips cannot separate the two.

**The same set F lines in synthetic voices** (4 Dec, error analysis, not a test; `eval/voice_tts/RESULTS.md`): 4 open-model Hindi voices (Kokoro), not people, so the best case of clear speech. Rates read right: 35 of 48, against 1 of 12 in the developer's recordings; compressing to WhatsApp's bitrate changed nothing (microphone and room not tested). The misses showed three faults in Billkul's own reading (a glued "सौबीस", साठ written साथ, and the extraction model dividing 640 by 14 boxes when "rate" was cut short); the owner question caught every one, and none is fixed before 7 Dec.

**Earlier hold-out, set B (16 deals, run after the set A fixes; before the Hindi-message changes of 1 Dec):**

| | Keyword + fuzzy | One LLM call (Qwen3.8-27B) | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 38% (6/16) | 75% (12/16) | 69% (11/16) | **100% (16/16)** |
| Amount to withhold exact (±₹1) | 17% (2/12) | 42% (5/12) | 50% (6/12) | **100% (12/12)** |
| ₹ that would be **overpaid** | ₹0 | ₹241.92 | ₹89.50 | **₹0** |
| Deals **paid when it should have asked** | 0 | 2 | 3 | **0** |
| ₹ wrongly withheld | ₹0 | ₹44.20 | ₹40.20 | ₹0 |
| Bill line → right catalogue item or "no match" | 73% (27/37) | — | — | 95% (35/37) |
| Deal terms extracted (qty, rate, credit days, freight) | 28% (30/106) | — | — | 92% (98/106) |
| SIE credits per deal (1 credit = $0.00001) | 57 | 163 | 368 | 425 (749 with the Hindi reply) |

Every test deal's agreement is a **WhatsApp text chat**. Voice was measured separately (FLEURS and the 3 real notes, below), so this table is not a voice result.

**Hindi replies on set B:** of the 13 deals that needed a supplier message, **9 passed every check** and **4 were blocked for a person to review** (a blocked reply is never sent). Reading those blocks showed a real flaw: the small translator once turned "difference including GST" into "insurance ... excluding GST". Qwen3.8 now translates, Hy-MT checks it back, and the checks above were added; set C (10 of 10 drafted messages passed) is the first fair measure of that change.

**First run, set A (26 deals, frozen code, before any fix):**

| | Keyword + fuzzy | One LLM call | **Billkul** |
| --- | --- | --- | --- |
| Decision right | 46% (12/26) | 81% (21/26) | **88% (23/26)** |
| Amount exact | 21% (4/19) | 53% (10/19) | **84% (16/19)** |
| ₹ overpaid / paid when it should have asked | ₹411.60 / 1 | ₹1,505.40 / 3 | **₹0** / 1 (a ₹150 "HAMMALI" charge it missed) |
| ₹ wrongly withheld | ₹0 | ₹76 | ₹1,252.16 |

**What set A's misses taught us** (all fixed, logged in `eval/FROZEN.txt`, then measured on set B):
1. Charge rows without a line number (HAMMALI) were dropped by the bill parser.
2. The ₹0.50 rate tolerance was applied to the check but not to the claim.
3. "TATATEAGOLD 1KG", a PDF that lost its spaces, matched Tata **Salt** at a displayed 100%. Names are now also compared without spaces, and the shown confidence drops when the runner-up is close.
4. The model subtracted a "2 carton kam" note from a written "18 carton". Code now restores the number written on the slip line.

After the fixes, set A scores 100%/100%, but that is tuned on A and not a fair claim. Sets B and C are the fair ones.

**Known error on set B:** "TATA SALT LITE 1KG" was matched to regular Tata Salt. The decision was still right, because that deal had to ask anyway. Left unfixed so set B stays a clean hold-out.

**How to read this honestly:**
- 16 deals per hold-out set is a small sample.
- The test challans are a handwriting-style font, and the bills come from two templates. Real documents will be harder.
- The LLM baselines are an open 27B model on SIE, not a frontier model.
- Billkul costs about 2–3× a single LLM call: 413 SIE credits per deal on set C (about ₹0.35; about ₹0.50 with the Hindi message), plus a one-time catalogue index (1,554 credits on the set C run). The extra cost buys exact amounts and zero overpayment on these tests.
- Full per-deal tables: `eval/setC/RESULTS.md`, `eval/setB/RESULTS.md`, `eval/setA_frozen/RESULTS.md`, `eval/setA_after_fixes/RESULTS.md`.

Also measured:
- **Speech:** on 20 Google FLEURS Hindi clips, whisper-large-v3-turbo on SIE scored 21.5% word error rate with no hint and **15.7%** with the `hi` hint (strict scoring).
- **Real voice notes:** on the 3 real deal notes, every number and term was heard correctly. Brand names were misspelt; matching recovers them.
- **Handwriting:** on 4 real handwritten challans (Roman Hinglish), the item, quantity and unit were correct 4/4. Handwritten Devanagari is untested.

**Remembered approvals (5 Dec 2026; not measured yet).** Billkul can now remember the agreed rate of each WhatsApp bill a person approves, and use it when the same supplier's next voice deal names that rate, so the owner is not asked again. The gain is not measured: on the voice sets, one earlier bill per supplier at the true rate moves "decided right, no question" from 13 to 24 of 48, but that is a best-case simulation, not a result. Every eval decision on sets A to F is unchanged (0 differences in 810 decisions). Three known limits are pinned by tests: a mishearing that lands on an old approved rate is not questioned (a wrongful hold when the rate rose; an overpayment when it fell and the bill sits between the two rates), and a rate confirmed only by the bill is carried forward as history.

**Model bake-off (6 Dec 2026, `eval/BAKEOFF.md`).** With the rule written before any run (`eval/BAKEOFF_RULE.md`), three models (extraction, catalogue rerank, handwriting OCR) were each swapped for a smaller SIE model, one at a time, on Billkul's own sets: Qwen3.5-4B for extraction decided 46 of 90 deals right against 55 for Qwen3.8-27B; Qwen3-Reranker-0.6B 41 of 42 against 42; R3-rerank-0.6b 37 of 42; LightOnOCR-2-1B 41 of 42 and more credits per deal (fresh against fresh). Every swap overpaid Rs 0: the smaller models were as safe but asked more often, so no model changed. A first verdict that the smaller OCR passed compared fresh credits with cached ones and was wrong; the report says so. Hindi speech could not be swapped: the account's other speech model covers European languages only. The guard has no smaller drop-in on the account, and the Hindi reply and translation have no labels to score them, so they were not swapped; nor were the PDF and embedding steps.

**Time per bill (6 Dec 2026).** Live bills on 4 Dec took 233 to 393 s, almost all of it two models waking on SIE Serverless (handwriting OCR 120 to 252 s, back-translation 96 to 175 s). With warm models, a full bill with the Hindi reply took 30.0 s (sample case02, cache off, all 17 calls fresh). The approval server now wakes those models in the background as papers arrive; its effect on a live bill is not measured yet.
