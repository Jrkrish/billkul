# Billkul

- **Workflow:** A purchase manager at an Indian MSME (a kirana wholesaler or a small manufacturer) agrees the deal with a supplier on a call or in a WhatsApp chat: rate, quantity, credit days, who pays transport. There is no purchase order. When the goods and the bill arrive, someone checks them by hand, from memory, or doesn't check at all.
- **Input:** Sent on **WhatsApp** (Meta Cloud API): the agreement as a Hindi/Hinglish **voice note** or **chat**, a **photo of the handwritten delivery challan** (what arrived), and the supplier's **tax invoice PDF** (what was billed).
- **Action:** Produces a **payment voucher**, or **holds the overcharge and drafts a debit note** asking the supplier for a GST credit note, plus a **message in the supplier's language, followed by an English copy**, each passed by a guard model. Everything is JSON, and an approved debit note is posted straight into TallyPrime when it is running (tested: `eval/tally/`). Receipts and questions go out on WhatsApp at once; anything about money is sent only after a person approves it on the approval screen.
- **Proof:** Every rupee is computed in plain Python from quoted evidence. On the newest frozen hold-out (set C, 16 independently written deals) Billkul made the right call on **14/16**, got the exact amount on **9/11**, overpaid **₹0** and never paid a bill it should have asked about; both misses asked a person to confirm an item instead of holding. Both LLM baselines managed 12/16 and 5/11, and would have overpaid ₹2,678.60 and ₹2,880.60. The loop also ran **live on real WhatsApp** (voice note, handwritten challan photo, PDF in; approved Hindi credit-note request out). On 2 Dec it took three attempts. Speech-to-text mistakes made the first two give a wrong or misleading result that a person caught before approval; nothing was sent. The third went through with no step re-run by hand, though the approved message was sent twice (fixed, with a test). Voice is the weak spot. On 12 new real voice notes (set E, a fair test), reading spoken numbers by sound meant **0 bills decided wrong without asking**, against 4 with the earlier code. On the next 12 (set F, mostly prices over ₹1,000, the WhatsApp mic) it decided **9 wrong without asking**: speech-to-text dropped "sau" (hundred). Now a rate heard only in a voice note is confirmed by the owner unless a bill shows the same rate. That fix was made after seeing F, so it has no fair test yet. Each stage is also scored on its own ([eval/STAGES.md](eval/STAGES.md)). Details under [Results](#results) and [Live on WhatsApp](#live-on-whatsapp).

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
| Maggi: rate and quantity wrong | voice note + handwritten challan + PDF | **Asks the owner to confirm ₹420** (heard only in the voice note, no recent bill to compare), then **holds ₹1,836.80**: 2 boxes short (₹880) + ₹20 over the agreed rate on 38 boxes (₹760) + 12% GST. Pays ₹17,875.20 by the agreed 30 days, not the bill's 15 |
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

**Models on Superlinked SIE** (every call goes through `billkul/sie.py`; each bill's "How Billkul checked this" panel lists every call with its time and credits):

| SIE model | Job | Code |
| --- | --- | --- |
| `openai/whisper-large-v3-turbo` | Voice note to text (Hindi and English passes) | `billkul/readers.py` |
| `lightonai/LightOnOCR-3-4B` | Handwritten challan photo to text | `billkul/readers.py` |
| `docling` | Bill PDF to text and tables | `billkul/readers.py` |
| `Qwen/Qwen3.8-27B-FP8` | Deal and challan to typed JSON; the supplier message in Hindi or Tamil | `billkul/extract.py`, `billkul/reply.py` |
| `BAAI/bge-m3` | Catalogue search for each item name | `billkul/match.py` |
| `Qwen/Qwen3-Reranker-4B` | Re-ranks the catalogue candidates | `billkul/match.py` |
| `Qwen/Qwen3Guard-Gen-4B` | Checks every outgoing message | `billkul/reply.py`, `billkul/whatsapp.py` |
| `tencent/Hy-MT2-1.8B` | Translates the message back to check its meaning; fallback translator | `billkul/reply.py` |

**Safety rails** (full list: [docs/SAFETY.md](docs/SAFETY.md)):
- **Models read, plain Python decides.** Every rupee is computed in code from quoted evidence; the model's numbers are checked against the source text.
- **When not sure, it asks.** An item that barely leads the next candidate, an unclear rate, a spoken number the sounds don't support: each becomes a question for the owner or the supplier.
- **Numbers are read by code**, in Roman and Devanagari, and for voice notes by how they sound ("अत्तारा सा" is 1,800).
- **Every message to the supplier is checked:** a guard model on the draft and the translation, every number kept, only the right script, and a back-translation by a second model in which every amount keeps its role.
- **Money waits for a person.** A message about money goes out only after approval, and only once.
- **Every model call is on the screen** ("How Billkul checked this"): step, model, time and credits, with each catalogue candidate's score.
- **Each model was tested against a smaller one on SIE** using Billkul's own sets, with the rule written before any run: none matched it yet (the 4B extractor decided 46 of 90 deals against 55 for the 27B; every swap overpaid Rs 0). [eval/BAKEOFF.md](eval/BAKEOFF.md)

![How Billkul checked this: every SIE call for one bill, with its step, model, time and credits](docs/img/trace.png)

**GST note:** a buyer's debit note is a commercial claim. Under Section 34 of the CGST Act only the **supplier** issues the GST credit note, so Billkul holds the amount and asks for one.

## Results
Synthetic deals written by a separate helper from the business rules alone, without seeing Billkul's code; the code was hash-frozen before each test set existed (`eval/FROZEN.txt`). A deal that asks a question pays nothing yet, so "overpaid" counts only real money lost.

**Hold-out set C** (16 deals, written after the 1 Dec code freeze):

| | Keyword + fuzzy | One LLM call (Qwen3.8-27B) | One LLM call + catalogue + history | **Billkul** |
| --- | --- | --- | --- | --- |
| Decision right (pay / hold / ask) | 31% (5/16) | 75% (12/16) | 75% (12/16) | **88% (14/16)** |
| Amount to withhold exact (±₹1) | 0% (0/11) | 45% (5/11) | 45% (5/11) | **82% (9/11)** |
| ₹ that would be **overpaid** | ₹0 | ₹2,678.60 | ₹2,880.60 | **₹0** |
| Deals **paid when it should have asked** | 0 | 2 | 2 | **0** |
| Bill line → right catalogue item or "no match" | 60% (21/35) | — | — | **100% (35/35)** |
| SIE credits per deal (1 credit = $0.00001) | 57 | 152 | 214 | 413 |

Both misses asked a person to confirm an item instead of holding; the amount it had worked out was exact. All 10 Hindi messages it drafted passed every check.

**Voice sets E and F** (12 new real voice notes each, labels hashed before recording, code frozen before each set):

| | E: earlier code | E: numbers read by sound | F: numbers read by sound |
| --- | --- | --- | --- |
| Rate read right | 3/12 | **8/12** | 1/12 |
| Decided right, no question | 2/12 | 5/12 | 1/12 |
| Asked first (safe) | 6/12 | 7/12 | 2/12 |
| **Decided wrong without asking** | **4/12** | **0/12** | **9/12** |

Set F was recorded on the WhatsApp mic, and 8 of its 12 prices are four digits. Speech-to-text dropped "sau", so ₹1,260 became 12. With no purchase history, nothing caught it. Matching a misheard product name by sound (added before F) turned 2 of F's questions into wrong decisions; with the fix below, both ask again.

**Fix, made after seeing F:** a rate heard only in a voice note never decides money alone; unless the bill or a recent bill shows the same rate, the owner types the agreed rate. Re-scored with the fix (**not a fair test**, no fresh set has tried it): decided wrong without asking 0/24 (set D), 0/12 (E), 0/12 (F); decided right with no question falls to 9/24, 4/12 and 0/12. One speaker: a small sample.

Each stage scored on its own, item matching layer by layer, voice set D, the earlier sets A and B and how to read all of it: [docs/RESULTS.md](docs/RESULTS.md).

## Live on WhatsApp
The whole loop has run on real WhatsApp (Meta Cloud API test number, the developer's phone playing the supplier): a Hinglish voice note, a handwritten challan photo and the bill PDF in; Hindi receipts at once; the bill checked (**hold ₹100, pay ₹2,550**); a person approved; the Hindi credit-note request arrived on the phone. On 2 Dec it took three attempts: speech-to-text misheard the first two, a person caught both before approval, and both faults are now fixed and covered by tests. Reading the deal back to the supplier is built and tested, and off by default.

What going live found, the tests, and the read-back: [docs/LIVE_RUNS.md](docs/LIVE_RUNS.md). Setup: [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md). Messages after WhatsApp's 24-hour window go out as an approved template, the full message on the next reply: [docs/TEMPLATES.md](docs/TEMPLATES.md).

## Run it
Needs [uv](https://docs.astral.sh/uv/) and an SIE Serverless key ([console.superlinked.com](https://console.superlinked.com)).
```bash
cd billkul
uv sync
echo SIE_API_KEY=your_key > .env              # never commit this
uv run python -m billkul.pipeline cases/case01   # one deal end to end -> cases/case01/out/result.json
uv run python -m billkul.server                  # approval screen at http://127.0.0.1:8765
uv run python eval/run_eval.py                   # the measured comparison (Results)
```
The first call to a cold model can take a few minutes; `uv run python -m scripts.warmup` wakes every model first. With warm models a full bill took 30 s (6 Dec, cache off); the approval server also wakes the slow models in the background as papers arrive (not yet timed live). `SIE_REMOTE=forbid` keeps every call on Superlinked's own capacity. Results are cached in `.cache/`; a fresh run can differ (on 3 Dec a re-run of case01 asked to confirm the item before holding).

**WhatsApp:** fill `whatsapp.env` (see `whatsapp.env.example` and `docs/WHATSAPP_SETUP.md`), start the server (it also starts the webhook on 127.0.0.1:8766), expose only that port with a tunnel, then `uv run python -m scripts.meta_webhook` to point Meta at it.

**Without a key:** the 9 demo results are committed (`cases/*/out/result.json`), so `uv run python -m billkul.server` shows the full approval screen straight after cloning. The Maggi demo `case01` is committed with the owner's answer (₹420) already given, so it shows the hold; `case01h` and `case01h2` show the question before it. Answering a question or re-running a deal needs an SIE key.

## Repository
| Path | What |
| --- | --- |
| `billkul/readers.py` | voice, chat, photo, PDF → text (SIE) |
| `billkul/extract.py` | typed records with evidence checks; invoice table parse + fallback |
| `billkul/match.py` | catalogue matching with confidence and "no match" |
| `billkul/decide.py` | the call, in plain Python; answerable questions |
| `billkul/memory.py` | purchase history: the seed, plus the agreed rates of bills a person approved (approval server only); open debit-note claims |
| `billkul/reply.py` | the guarded message to the supplier, with number and role checks |
| `billkul/numbers.py` | Hindi/Hinglish number words read by code (Roman, Devanagari, English), and by sound for voice notes |
| `billkul/sounds.py` | a misheard product name paired with its catalogue item by sound |
| `billkul/readback.py` | the read-back to the supplier: message, reply reading, and which answers may be used |
| `billkul/whatsapp.py` | WhatsApp in and out (Meta Cloud API or Twilio): webhook, media, one bill per supplier, the supplier question loop |
| `billkul/server.py`, `web/index.html` | approval screen (standard library only), with the WhatsApp inbox and conversation |
| `billkul/tally.py`, `scripts/tally_import.py` | debit note → TallyPrime import XML, posted to a running TallyPrime (tested: `eval/tally/`) |
| `data/seed/` | catalogue (40 items with Hindi and invoice-style names), suppliers, purchase history, rules |
| `cases/` | 5 demo deals + 4 with real handwritten challans |
| `eval/` | baselines, the independent test sets A, B and C, scorer, `FROZEN.txt` (hashes taken before each test set existed) |
| `tests/test_*.py` | 40 offline tests (no key, no network), run by GitHub Actions |
| `eval/stages.py`, `eval/STAGES.md` | each stage scored on its own; item matching one layer at a time |
| `tests/wa_e2e.py` | WhatsApp loop against fake Meta and Twilio APIs |
| `eval/voice_eval.py`, `eval/voiceD/`, `voiceE/`, `voiceF/` | voice sets: labels, scorer and results (recordings kept private) |
| `scripts/` | warm-up, Meta webhook re-point, Hindi message check over all deals, case and eval rendering |
| `docs/` | results in full, live runs in full, safety rails in full, WhatsApp setup |

## Honest limits
- Synthetic suppliers, catalogue, bills and most challans. The voice notes and 4 challans are real, role-played by one speaker.
- **Spoken numbers and product names are the weakest input:** on set F Billkul decided 9 of 12 voice deals wrong without asking. With the fix it asks the owner on almost every voice deal that has no purchase history, and the fix has no fair test yet. Phone-call audio is untested; voice arrives as WhatsApp voice notes.
- Model output can differ between runs, even at temperature 0.
- Two bill lines matched to one catalogue item overwrite each other (seen once, in set B; Billkul asked first, so no money moved).
- Live WhatsApp runs on Meta's test number, replies only inside the 24-hour window, and the laptop needs a tunnel.
- Tally: Billkul's debit note imported into TallyPrime (Educational Mode, plain ledgers, 1 voucher created, 0 errors; `eval/tally/`). GST tax lines and stock items in Tally are not tested.

## Licence
Apache 2.0 (see `LICENSE` and `NOTICE`). Copyright 2026 Jayakrishnan B. Superlinked has permission to republish this project as an example.
