# Spoken prices: hearing what speech-to-text bent

**Problem.** Whisper on SIE rarely loses a Hinglish price, it bends it. "atthais sau sattar" (2,870) came out as "अताइस साथ सटार". Reading the number words it wrote then gives 28.

**What changed** (`billkul/spoken_price.py`):
1. When a price is in doubt, the same note is heard again on SIE: with a prompt, slowed down, loudness levelled, and both.
2. Every price from 10 to 9,999 is laid, as it is spoken, over the sounds of all five readings. The readings vote.
3. The owner gets up to three prices to tap, and can always type another. If nothing fits well, nothing is offered.

**What did not change.** A price heard only in a voice note never decides money. The bill's rate is never shown to the listener, because a listener who peeks at the bill learns to agree with an overcharge.

## The fair test: set G

12 new WhatsApp voice notes, recorded after the code was frozen. The lines were drawn by a script seeded with the hash of the frozen reader, and lines and recordings were hashed before scoring ([FROZEN.txt](FROZEN.txt)). Scored once, 10 Dec 2026. [The rule](SPOKEN_PRICE_RULE.md) was written before the code.

| Rule | Needed | Submitted version* | Now | |
|---|---|---|---|---|
| Right price one tap away | 9 of 12 | 6 | **10** | pass |
| First price offered is right | 3 more than submitted | 5 | **9** | pass |
| Decided wrong without asking | 0 | 0 | **0** | pass |

*The submitted version showed the owner no prices to tap on these notes; they had to type one. Its column counts the price it read plus the sound-alikes it had worked out internally, which is generous to it.

The third rule is a safety check, not a gain: heard prices only go onto the owner's question, so the new reader can't decide anything by design.

**What did not improve.** The first price is still wrong on 3 of 12, and on those 3 an owner who taps it without playing the note gets a wrong payment or a wrong hold. The submitted version would also have 3 (if the owner accepted the price it says it heard). So the question still asks the owner to play the note.

**The misses:**
- G03, 3,100: all five readings wrote 21 for "iktees" (31). Nothing left to recover; 2,100 was offered.
- G11, 909: "nau sau nau" was written "नाव साव नाव" and taken for 90, 100, 90: 9,090 was offered.
- G07, 107: 160 came first ("saat" 7 and "saath" 60 sound alike); 107 was second. The submitted version had this one right.

**How far to trust it.** 12 notes, one speaker, the developer. With 10 of 12, the true rate could be anywhere from 52% to 98% (95% interval). The reader has not been changed since; set G is now seen, and any change needs a new set.

## The notes it was built on

| Real voice notes (seen while building, not proof) | First price right | Right price one tap away | Wrong if the first is tapped without listening |
|---|---|---|---|
| | submitted* → now | submitted* → now | submitted* → now |
| D (24) | 16 → 23 | 19 → 24 | 4 → 0 |
| E (12) | 8 → 12 | 8 → 12 | 2 → 0 |
| F (12) | 1 → 8 | 1 → 10 | 8 → 1 |

The last column fell from 14 to 1 here but stayed at 3 on set G: the building notes were too kind.

Every note: [spoken_price_G.json](spoken_price_G.json), [spoken_price_DEF.json](spoken_price_DEF.json). Run it: `uv run python eval/spoken_price_eval.py G` (the recordings are private).

**It decides nothing by itself.** On the 60 bills behind all these notes, listening again changed 0 decisions.

**Nothing else moved.** 0 decision changes on 106 earlier deals (sets A to F, which don't use the new path), the nine demo cases end the same, 265 offline tests pass.

**Cost.** Only when a price is in doubt: four more Whisper calls, about 160 credits ($0.0016). All five readings without a cache took 7 to 9 seconds on three notes.

**Known limits.** One item per note. "barah sau, pachaas peti" (1,200, 50 boxes) sounds the same as "barah sau pachaas" (1,250). "teis" (23) and "tees" (30) are often written alike. The treated copies need ffmpeg; without it two readings are used. These questions are answered on Billkul's screen, not over WhatsApp.
