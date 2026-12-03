# Billkul

- **Workflow:** A purchase manager at an Indian MSME (a kirana wholesaler or a small manufacturer) agrees the deal with a supplier on a call or in a WhatsApp chat: rate, quantity, credit days, who pays transport. There is no purchase order. When the goods and the bill arrive, someone checks them by hand, from memory, or doesn't check at all.
- **Input:** Sent on **WhatsApp** (Meta Cloud API): the agreement as a Hindi/Hinglish **voice note** or **chat**, a **photo of the handwritten delivery challan** (what arrived), and the supplier's **tax invoice PDF** (what was billed).
- **Action:** Produces a **payment voucher**, or **holds the overcharge and drafts a debit note** asking the supplier for a GST credit note, plus a **message in the supplier's language** that has passed a guard model. Everything is JSON. Receipts and questions go out on WhatsApp at once; anything about money is sent only after a person approves it on the approval screen.
- **Proof:** Every rupee is computed in plain Python from quoted evidence. On the newest frozen hold-out (set C, 16 independently written deals) Billkul made the right call on **14/16**, got the exact amount on **9/11**, overpaid **₹0** and never paid a bill it should have asked about; both misses asked a person to confirm an item instead of holding. Both LLM baselines managed 12/16 and 5/11, and would have overpaid ₹2,678.60 and ₹2,880.60. The loop also ran **live on real WhatsApp** (voice note, handwritten challan photo, PDF in; approved Hindi credit-note request out). On 2 Dec it took three attempts. Speech-to-text mistakes made the first two give a wrong or misleading result that a person caught before approval; nothing was sent. The third went through with no step re-run by hand, though the approved message was sent twice (fixed, with a test). On 12 new real voice notes (voice set E, the fair test), reading spoken numbers by sound meant **0 bills decided wrong without asking**, against 4 with the earlier code. Each stage is also scored on its own ([eval/STAGES.md](eval/STAGES.md)). Details under [Results](#results) and [Live on WhatsApp](#live-on-whatsapp).

Superlinked has permission to republish this project as an example.

[![tests](https://github.com/Jrkrish/billkul/actions/workflows/tests.yml/badge.svg)](https://github.com/Jrkrish/billkul/actions/workflows/tests.yml)

**Billkul theek? Check before you pay.** An agent for Indian small businesses that checks a supplier's bill against the deal agreed on a phone call or WhatsApp and against what actually arrived. It then prepares the payment, or holds part of it with a debit note and a polite message to the supplier in Hindi.

![Billkul's approval screen: the agreed, received and billed figures side by side, the decision to hold ₹1,836.80, every check with its quote, and the three papers](docs/img/screen.png)

The one thing Billkul does differently: **the deal is a Hinglish voice note on real WhatsApp, the numbers in it are read by plain code (for a one-item voice deal, by how they sound), and whenever Billkul is not sure, of an item, a rate or a spoken number, it asks a person or the supplier instead of guessing.** No money message leaves until a person approves.

---

## Why this exists
In Indian B2B trade, deals are made on WhatsApp and phone calls in mixed Hindi and English, and the rules live in the owner's head. ONDC describes the typical retailer as ordering "through sales rep visits, phone calls, WhatsApp, separate brand apps and handwritten notes". When the bill comes, ₹440 instead of the agreed ₹420, 40 boxes billed when 38 arrived, or freight added that the supplier promised to pay, it is caught from memory or not at all. Accounts-payable tools match a bill against a formal purchase order. Here there isn't one: the "PO" is a voice note.

**Closest product:** [Peakflo's WhatsApp procurement capture](https://peakflo.co/blog/whatsapp-based-fnb-procurement-invoice-automation). It collects POs, invoices and delivery notes over WhatsApp and matches invoices to a PO **that already lives in Peakflo**. Billkul handles the case with **no PO at all**:
- the terms are read from a Hinglish voice note or chat, including a price that changes mid-call;
- the handwritten challan is read from a photo;
- "same rate as last time" is resolved from purchase history, or asked about;
- the reply goes to the supplier in Hindi, with a debit note.

The sell-side "WhatsApp order desk" is already well covered (Snapdo/Chat2Cash, ZöTok and others). Billkul deliberately works on the buying side.

## What it does (5 demo cases, all in `cases/`)
| Case | Inputs | What Billkul decides |
| --- | --- | --- |
| Maggi: rate and quantity wrong | voice note + handwritten challan + PDF | **Hold ₹1,836.80**: 2 boxes short (₹880) + ₹20 over the agreed rate on 38 boxes (₹760) + 12% GST. Pays ₹17,875.20 by the agreed 30 days, not the bill's 15 |
| Parle-G: price haggled down | voice note ("440 bola tha… 430 final") + challan + PDF | **Pay ₹12,685** at the final ₹430 |
| Tata salt: "same rate as last time" | voice note + challan + PDF | **Asks**: history has ₹255 (a 2-day scheme rate) and ₹265. The Hindi question goes to the supplier; answering ₹255 turns it into a ₹100 hold |
| Fortune oil: freight | WhatsApp chat + challan + PDF | **Hold ₹500**: freight billed although "gaadi bhada aapka" |
| Surf + an unknown besan | WhatsApp chat + challan + PDF | **Asks the owner**: "KWALITY BESAN 500G" is **not in the catalogue** (no match), and its rate was "to be told later" |

The voice notes are real recordings (read from Roman-script scripts), and the `*h` cases use **real handwritten challan photos** taken on a phone. These were read correctly 4/4. Other challans and all bills are synthetic.

## How it works
```mermaid
flowchart TD
    subgraph IN["1. What comes in on WhatsApp"]
        C["Chat text"]
        V["Voice note<br/>Hindi / Hinglish"]
        P["Challan photo<br/>handwritten"]
        B["Supplier invoice<br/>PDF"]
    end

    subgraph READ["2. Read on SIE"]
        W["whisper-large-v3-turbo<br/>Hindi + English hints"]
        O["LightOnOCR-3-4B"]
        D["docling"]
    end

    subgraph UND["3. Turn into typed records"]
        QA["Qwen3.8-27B + strict JSON Schema<br/><b>agreed terms</b>, each with a quote"]
        QC["Qwen3.8-27B + JSON Schema<br/><b>what arrived</b>"]
        T["Plain-code table parse<br/><b>what was billed</b><br/>Qwen fallback only if the sums fail"]
    end

    subgraph MATCH["4. Match every item to the catalogue"]
        M["bge-m3 + fuzzy search<br/>then Qwen3-Reranker-4B<br/>then pack-size and alias checks"]
    end

    DEC["<b>5. Plain Python decides</b><br/>agreed vs received vs billed<br/>purchase history · credit days · freight · GST<br/>every rupee computed in code"]

    PAY["Pay"]
    HOLD["Hold the overcharge<br/>+ debit note"]
    ASK["Ask a question<br/>owner or supplier"]

    subgraph MSG["6. Message to the supplier"]
        E["English draft from the numbers"]
        G1["Qwen3Guard-Gen-4B"]
        H["Qwen3.8-27B to Hindi<br/>Hy-MT2-1.8B fallback"]
        CHK["Every number kept? Only Hindi + English letters?<br/>Back-translated by Hy-MT, roles match?"]
        G2["Qwen3Guard again"]
    end

    APP["7. Approval screen<br/><b>a person decides</b>"]
    OUT["Payment voucher · debit note<br/>Tally XML draft · ledger entry"]
    WA["8. Money message sent on WhatsApp<br/>only after approval"]
    Q["Receipts and questions to the supplier<br/>go out at once: they commit no money"]

    C --> QA
    V --> W
    W --> QA
    P --> O --> QC
    B --> D --> T
    QA --> M
    QC --> M
    T --> M
    M --> DEC
    DEC --> PAY
    DEC --> HOLD
    DEC --> ASK
    PAY --> E
    HOLD --> E
    ASK --> E
    E --> G1 --> H --> CHK --> G2 --> APP
    APP --> OUT
    APP --> WA
    ASK -.-> Q

    classDef sie fill:#eaf0fa,stroke:#1f4e8c,color:#1d2433
    classDef code fill:#f7f2e4,stroke:#4a5060,color:#1d2433
    classDef person fill:#fbe9e7,stroke:#9e2a1d,color:#1d2433,stroke-width:2px
    classDef input fill:#ffffff,stroke:#9fb0c9,color:#1d2433
    classDef decide fill:#f7f2e4,stroke:#1d2433,color:#1d2433,stroke-width:2px
    classDef outcome fill:#ffffff,stroke:#4a5060,color:#1d2433
    class W,O,D,QA,QC,M,G1,H,G2 sie
    class T,E,CHK,OUT,WA,Q code
    class DEC decide
    class PAY,HOLD,ASK outcome
    class APP person
    class V,C,P,B input
    style IN fill:#fbfaf6,stroke:#c9d3e2,color:#4a5060
    style READ fill:#fbfaf6,stroke:#c9d3e2,color:#4a5060
    style UND fill:#fbfaf6,stroke:#c9d3e2,color:#4a5060
    style MATCH fill:#fbfaf6,stroke:#c9d3e2,color:#4a5060
    style MSG fill:#fbfaf6,stroke:#c9d3e2,color:#4a5060
```

**Blue boxes** run on Superlinked SIE. **Cream boxes** are plain Python. **The red box** is the person who approves.
Following Superlinked's own advice: plain code does the lookups and sums, small models do the reading, the 27B model handles Hinglish understanding, and **a person makes the final call**. Models never decide money. They read, and the code checks what they read against the source text.

**Safety rails:**
- The approval screen requires an answer to every open question before approval.
- The guard model checks the English draft and the Hindi text, in response mode, strictly: "Controversial" counts as unsafe.
- The translation is checked for every number, and for numbers swapped between roles (this caught "we *accepted* ₹420" instead of "we *agreed* ₹420").
- The Hindi may contain only Devanagari and plain English letters: Qwen3.8 sometimes slipped in a Punjabi vowel sign or a Cyrillic letter, which no number check catches. The fixed glossary phrases are restored if a vowel sign is dropped, and "including GST" must not come back as "excluding".
- **Numbers are read by code, not taken from the model.** `billkul/numbers.py` reads Hindi and Hinglish number words in Roman and Devanagari ("do sau pachpan", "ikkees sau nabbe", "दो सौ पचपन", "two fifty five"). A deal quantity the model got wrong is replaced by the count written next to a unit in its own quote; a number that still isn't in the deal's words is not used, and the owner is asked. (Until 2 Dec these checks were recorded but ignored, and an earlier version of this README wrongly said they blocked decisions.)
- **Spoken numbers are also read by sound.** Whisper writes a spoken number the way it sounded ("अत्तारा सा" for attharah sau, 1,800), which the model then misreads. For a one-item voice deal, code reads the number phrases by their sound, keeps every value a sound could mean, and uses a number only when it sits next to a unit, "sau/hazaar" or "rate". One clear reading replaces the model's number; a model number the sounds don't support is asked (voice set D below).
- **Read-back (switch `WA_READBACK=1`, off by default).** Right after a deal voice note arrives, Billkul reads the terms back to the supplier in Hindi ("10 बैग, रेट ₹255। सही है?"), offering the sound options where it is unsure. The supplier is the other side of the deal, so a reply never sets a number on its own: a "haan" counts only for values the voice note itself supports, any other number is shown to the owner and not used, and a rate that matches no recent bill stays the owner's question.
- **Every model call is on the screen.** "How Billkul checked this" lists each SIE call for the bill with its step, model, time and credits (cache hits marked), the top catalogue candidates for every item with each score, and how the voice note's numbers were read.
- A deal line that matches no catalogue item is never dropped: the owner sees its terms and says which bill item it is.
- A rate heard in a voice note that matches no recent bill and not the new bill is confirmed by the owner, who can play the note (speech-to-text once heard 255 as 250).
- WhatsApp: every incoming call must carry Meta's signature; unknown numbers are ignored; a message about money is sent only after approval, and once (since the 2 Dec fix: before it, a double click sent it twice).

**GST note:** a buyer's debit note is a commercial claim. Under Section 34 of the CGST Act only the **supplier** issues the GST credit note, so Billkul holds the amount and asks for one.

## Results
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

**Each stage on its own** (re-run 3 Dec 2026 from cache with today's code, so set C here is a re-run, not its first score; A and B were seen while building). Full report: [eval/STAGES.md](eval/STAGES.md), made by `uv run python eval/stages.py` with no model calls.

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

![How Billkul checked this: every SIE call for one bill, with its step, model, time and credits](docs/img/trace.png)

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

So on new notes the sound reader kept every wrong spoken number from deciding a bill silently, and Billkul asked first on 7 of 12. Two honest notes on how this run went: the notes arrived as AAC audio files (repackaged into m4a with ffmpeg, audio not re-encoded) and in a different order from the script, so each was paired with its line by the product and supplier heard in it, not by its numbers; a first scoring run with the wrong pairing is kept, void, in `eval/voiceE/void_first_run/`. One speaker (not a fluent Hindi speaker), 12 notes: a small sample. Per-note table: `eval/voiceE/RESULTS.md`.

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

## Live on WhatsApp
On 1 Dec 2026 one full deal ran on real WhatsApp, through Meta's Cloud API test number, with the developer's phone playing the supplier Gupta Traders:
1. A Hinglish **voice note** ("10 bag Tata namak, 255 wala rate"), a **photo of the handwritten challan** and the **bill PDF** were sent from the phone.
2. Billkul downloaded each one and answered with a Hindi receipt saying what was still missing; WhatsApp showed them delivered and read.
3. It read all three: agreed ₹255, 10 bags received, billed ₹265. Decision: **hold ₹100, pay ₹2,550** in 30 days (188 seconds, with some models cold).
4. A person approved it on the screen, and the Hindi credit-note request arrived on the phone word for word.

Honestly, it was not one uninterrupted pass. Three steps were re-run by hand after a fix: the first Hindi receipt (resent after the access token was renewed), the bill check (re-run after the server was restarted to load the voice-note fix below; the 188 seconds are from that re-run), and the final message (resent after the permanent token went in).

**2 Dec 2026: three attempts at a clean run.** Same deal, same challan photo and bill PDF, a new voice note each time in natural Hinglish, and the result cache switched off so every model call was live:

| Attempt | What speech-to-text heard | What Billkul did | Outcome |
| --- | --- | --- | --- |
| 1 | "ten bag" as "पेन्बेग" | The deal line matched no catalogue item and was **silently dropped**, so the screen asked "was salt ordered?" without showing the agreed ₹255. Answering "yes" would have paid the full ₹2,650, ₹100 too much | Not answered; nothing approved or sent |
| 2 | "255 wala rate" as "250 वाले रेट" (the developer confirmed from the clip that he said 255) | Held ₹150 instead of ₹100. Every check passed, because ₹250 *was* in the transcript | Caught before approval by the developer reading the transcript; nothing sent |
| 3 | "das bag" as "ब्रस्ट बेक", rate 255 heard right | Asked the owner to pair the deal line with the bill item; after "yes": **hold ₹100, pay ₹2,550** | Approved; the Hindi credit-note request arrived and was read |

Each receipt went out 1 to 3 seconds after its paper arrived; the bill check took 105 seconds and the checked Hindi message 112 seconds more (models cold after hours idle). Attempt 3 needed no step re-run by hand, but two things were not clean: the server was restarted once while the bill waited for the owner's answer (to fix a list where four identical-looking live bills made the owner answer the wrong one), and the tunnel was replaced after a network drop. And the approved message **went out twice**, 4 seconds apart.

What going live found, and what changed:
- **WhatsApp voice notes leave out the Ogg "end of stream" flag**, and SIE's decoder rejected the real file. `readers.py` now sets the flag (pure Python, page checksum recomputed); the same note then transcribed as "नमस्ते, गुप्ता ट्रेड़से, 10 बैग टाटा नमक, 255 वाला रेट।"
- **Meta's temporary access tokens expired within about an hour.** A permanent system-user token is used now.
- **Meta disabled the brand-new WhatsApp account** ("Commerce Policy") before it had sent anything, while the business profile was incomplete (legal name, country and website missing). It was restored later the same day.
- **A deal line Billkul could not match was thrown away** (attempt 1). Now the owner is shown it, with its rate, and says which bill item it is.
- **A rate heard in a voice note has no second source** (attempt 2): the challan checks the quantity, nothing checks the spoken rate. Billkul now asks the owner when the heard rate matches neither a recent bill from that supplier nor the new bill (see Limits for what this still misses).
- **The money message was sent twice** (attempt 3): while the first Approve was still sending, the screen's 3-second refresh redrew an unlocked button, and the "already sent?" check and the send were not done together. Now one lock covers check and send, a bill can be decided once (a second Approve is refused), and the button stays locked until the server answers. A test fires two approvals at the same moment and must see one message.
- **The money message said "as agreed, 30 days' credit"** when the deal never mentioned days (they came from the supplier's usual terms). It now says "as usual".
- **Twilio** is built in as a second provider (`WA_PROVIDER=twilio`), but its free "Try out WhatsApp" trial was not usable: inbound media sits in Twilio's shared account (HTTP 401/403 on download) and only template messages may be sent (error 21654).

**Read-back, added 3 Dec** (off unless `WA_READBACK=1`; tested against the fake Meta API, not yet on the real number). After the deal voice note, the supplier gets the terms back in Hindi and can answer "haan" or send the right number. On the screen, the WhatsApp section shows what was read back, the reply, and what it settled. What it cannot do: if speech-to-text mishears a number in the supplier's favour (says 255, heard 265) and the bill also says 265, a supplier's "haan" confirms the wrong number. It confirms the terms with the other side of the deal; it does not fix mishearing.

23 offline tests (`tests/test_offline.py`, `tests/test_readback.py`) pin the number reader, the read-back rules and the three live faults (dropped deal line, misheard voice rate, double send) with hand-made deals and a fake catalogue matcher; they need no SIE key or network and run on GitHub Actions on every push. `tests/wa_e2e.py` replays the whole loop against local fakes of Meta's and Twilio's APIs (16 checks each: signatures, unknown numbers, repeat deliveries, the question loop, a vague answer that is asked again, approval, two approvals at the same moment, no double send; with `READBACK=1`, 3 more: the read-back is sent, and the supplier's "haan" is recorded as a confirmation, not as a line of a chat deal). Setup: `docs/WHATSAPP_SETUP.md`.

## Run it
Needs [uv](https://docs.astral.sh/uv/) and an SIE Serverless key ([console.superlinked.com](https://console.superlinked.com)).
```bash
cd billkul
uv sync
echo SIE_API_KEY=your_key > .env              # never commit this
uv run python -m billkul.pipeline cases/case01   # one deal end to end -> cases/case01/out/result.json
uv run python -m billkul.server                  # approval screen at http://127.0.0.1:8765
uv run python eval/run_eval.py                   # the measured comparison below
```
The first call to a cold model can take a few minutes; `uv run python -m scripts.warmup` wakes every model first. Results are cached in `.cache/`.

A fresh run can differ from the committed result: on 3 Dec the same case01 voice note, at temperature 0, came back with the item name in Devanagari instead of Roman letters, the match score fell from 0.98 to 0.77, and Billkul asked to confirm the item instead of holding ₹1,836.80 straight away. That is the safe direction, but it means `cases/case01` may ask first on your machine.

**WhatsApp:** fill `whatsapp.env` (see `whatsapp.env.example` and `docs/WHATSAPP_SETUP.md`), start the server (it also starts the webhook on 127.0.0.1:8766), expose only that port with a tunnel, then `uv run python -m scripts.meta_webhook` to point Meta at it.

**Without a key:** the 9 demo results are committed (`cases/*/out/result.json`), so `uv run python -m billkul.server` shows the full approval screen straight after cloning. Answering a question or re-running a deal needs an SIE key.

## Repository
| Path | What |
| --- | --- |
| `billkul/readers.py` | voice, chat, photo, PDF → text (SIE) |
| `billkul/extract.py` | typed records with evidence checks; invoice table parse + fallback |
| `billkul/match.py` | catalogue matching with confidence and "no match" |
| `billkul/decide.py` | the call, in plain Python; answerable questions |
| `billkul/reply.py` | guarded Hindi message with number and role checks |
| `billkul/numbers.py` | Hindi/Hinglish number words read by code (Roman, Devanagari, English), and by sound for voice notes |
| `billkul/readback.py` | the read-back to the supplier: message, reply reading, and which answers may be used |
| `billkul/whatsapp.py` | WhatsApp in and out (Meta Cloud API or Twilio): webhook, media, one bill per supplier, the supplier question loop |
| `billkul/server.py`, `web/index.html` | approval screen (standard library only), with the WhatsApp inbox and conversation |
| `billkul/tally.py` | debit note → TallyPrime import XML (draft format; test on a copy company) |
| `data/seed/` | catalogue (40 items with Hindi and invoice-style names), suppliers, purchase history, rules |
| `cases/` | 5 demo deals + 4 with real handwritten challans |
| `eval/` | baselines, the independent test sets A, B and C, scorer, `FROZEN.txt` (hashes taken before each test set existed) |
| `tests/test_offline.py`, `tests/test_readback.py` | offline regression tests (no key, no network), run by GitHub Actions |
| `eval/stages.py`, `eval/STAGES.md` | each stage scored on its own; item matching one layer at a time |
| `tests/wa_e2e.py` | WhatsApp loop against fake Meta and Twilio APIs |
| `eval/voice_eval.py`, `eval/voiceD/` | voice set D: labels, scorer and results (recordings kept private) |
| `scripts/` | warm-up, Meta webhook re-point, Hindi message check over all deals, case and eval rendering |
| `docs/WHATSAPP_SETUP.md` | connecting a Meta app or Twilio |

## Honest limits
- Synthetic suppliers, catalogue, bills and most challans. Voice notes and 4 challans are real but role-played.
- Handwritten Hindi script, noisy phone-call audio and long multi-party threads are not tested yet.
- **Spoken money numbers are unreliable.** On 24 real voice notes (one speaker), the rate was read right on only 7 and Billkul still decided wrong without asking on 6; see voice set D. Reading numbers by sound took that to 0 on the same notes (tuned on them), and to 0 of 12 on new notes (set E, the fair test), but Billkul still had to ask on 7 of those 12: spoken numbers remain the weakest input.
- **Same input, different output.** At temperature 0, a re-run of the case01 voice note came back with the item spelt in Devanagari, and the match fell from 0.98 to 0.77 (Billkul asked instead of guessing). The models are not perfectly repeatable, so results can differ between runs.
- **Two bill lines matched to one item overwrite each other** (set B deal b09: Tata Salt and Tata Salt Lite). Billkul asked whether Lite is the same item, so no money moved; answering "no" restores the regular line and the right ₹100 hold, but a wrong "yes" would hold ₹450 and leave the regular line unchecked. Not changed before submission, to keep the measured code frozen.
- **Read-back confirms, it doesn't correct.** A mishearing in the supplier's favour that the supplier then confirms is not caught. Read-back has run against the fake Meta API only.
- A rate heard in a voice note has no second source. Billkul asks the owner when the heard rate matches neither a recent bill from that supplier nor the new bill. A mishearing that lands on one of those rates, or on an item with no purchase history, still passes, and then the owner's approval of the transcript is the only check. The hold-out sets use text chats only, so voice-number errors are not measured.
- Live WhatsApp has run one deal (four times, on 1 and 2 Dec), from one phone (the developer's, playing the supplier), on Meta's test number, which can message at most 5 registered phones. Speech-to-text got a quantity or rate wrong in 3 of the 4 voice notes; that is the weakest link found so far. The laptop needs a tunnel for the webhook.
- The Meta business is not verified and has no payment method, so Billkul can only reply inside WhatsApp's 24-hour window after the supplier writes. A money message approved more than 24 hours later would need a template and is not sent.
- The Tally XML follows Tally's sample format. No official Debit Note sample exists, so import into a copy company first.
- No survey measures how often MSMEs buy without a purchase order; the problem evidence above is qualitative.

## Licence
Apache 2.0 (see `LICENSE` and `NOTICE`). Copyright 2026 Jayakrishnan B. Superlinked has permission to republish this project as an example.
