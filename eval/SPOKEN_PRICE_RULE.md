# Spoken price: the rule, written before the code

Written 10 Dec 2026, before any line of the new reader. Its hash goes in `FROZEN.txt`.

**Problem.** Whisper on SIE often bends a Hinglish price ("atthais sau sattar", 2,870, came out as "अताइस साथ सटार"). Today the owner then plays the note and types the rate.

**Goal.** Put the right price one tap away. A price heard only in a voice note still never decides money alone.

**What is scored, per voice note, from the voice alone:**
- *First*: the first price offered is the true one.
- *One tap*: the true price is among at most 3 offered prices.
- *Wrong first*: the first price offered is wrong. It can mislead the owner, so it is reported, not hidden.
- *Decided wrong without asking*: must stay 0.

**Not allowed as evidence:** the rate on the bill. A reader that looks at the bill would learn to agree with an overcharge.

**Sets.** D, E and F (48 real notes) have been seen many times: they are for building only. Set G (12 new notes) is drawn by a seeded script after the code is frozen, recorded after its labels are hashed, and scored once.

**Pass on set G, all three:**
1. One tap on at least 9 of 12.
2. First right on at least 3 more notes than today's version gets on the same 12.
3. Decided wrong without asking: 0.

**Must not get worse:** 0 decision changes on sets A, B and C; every offline test passes; a fresh clone passes with no key.
