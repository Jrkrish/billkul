# Billkul

- **Workflow:** A purchase manager at an Indian MSME (a kirana wholesaler or a small manufacturer) agrees the deal with a supplier on a call or in a WhatsApp chat: rate, quantity, credit days, who pays transport. There is no purchase order. When the goods and the bill arrive, someone checks them by hand, from memory, or doesn't check at all.
- **Input:** Sent on **WhatsApp** (Meta Cloud API): the agreement as a Hindi/Hinglish **voice note** or **chat**, a **photo of the handwritten delivery challan** (what arrived), and the supplier's **tax invoice PDF** (what was billed).
- **Action:** Produces a **payment voucher**, or **holds the overcharge and drafts a debit note** asking the supplier for a GST credit note, plus a **message in the supplier's language, followed by an English copy**, each passed by a guard model. Everything is JSON, and an approved debit note is posted straight into TallyPrime when it is running (tested: `eval/tally/`). Receipts and questions go out on WhatsApp at once; anything about money is sent only after a person approves it on the approval screen.
- **Proof:** Every rupee is computed in plain Python from quoted evidence. On the newest frozen hold-out ([set C](eval/setC/RESULTS.md), 16 independently written deals) Billkul made the right call on **14/16**, got the exact amount on **9/11**, overpaid **₹0** and never paid a bill it should have asked about; one LLM call managed 12/16 and 5/11 and would have overpaid ₹2,678.60. The whole loop has run **live on real WhatsApp**, with the approved debit note posted into TallyPrime. Voice is the weak spot: a rate heard only in a voice note is now confirmed by the owner, and that fix has no fair test yet. Details under [Results](#results) and [Live on WhatsApp](#live-on-whatsapp).

Superlinked has permission to republish this project as an example.

<p align="center"><img src="docs/img/banner.svg" alt="Billkul: a voice note, a handwritten challan and a bill PDF go in; pay, hold or ask comes out. 8 SIE models do the reading, Python decides every rupee, a person approves." width="100%"></p>

<p align="center">
  <a href="https://github.com/Jrkrish/billkul/actions/workflows/tests.yml"><img src="https://github.com/Jrkrish/billkul/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-1f4e8c" alt="License: Apache 2.0"></a>
  <img src="https://img.shields.io/badge/python-3.12-1f4e8c" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Superlinked%20SIE-8%20models-2f6b3a" alt="Superlinked SIE: 8 models">
  <img src="https://img.shields.io/badge/WhatsApp-Meta%20Cloud%20API%20%7C%20Twilio-25D366" alt="WhatsApp: Meta Cloud API or Twilio">
  <img src="https://img.shields.io/badge/books-TallyPrime-4a5060" alt="Books: TallyPrime">
</p>

<p align="center"><b>Infer-a-Thon 2026 · Track 1: Agentic Businesses in India</b></p>

<p align="center"><a href="https://youtu.be/2rp_FxOy6J0"><b>Demo video</b></a> · <a href="https://medium.com/@jayakrishxn/the-purchase-order-is-a-voice-note-227e3ce4041b"><b>Write-up</b></a> · <a href="#quick-start">Quick start</a> · <a href="#what-it-does">What it does</a> · <a href="#how-it-works">How it works</a> · <a href="#results">Results</a> · <a href="#live-on-whatsapp">Live on WhatsApp</a> · <a href="#configuration">Configuration</a> · <a href="#documentation">Docs</a> · <a href="#honest-limits">Limits</a></p>

<table>
  <tr>
    <td width="58%" align="center"><a href="https://youtu.be/2rp_FxOy6J0"><img src="docs/img/video_thumb.jpg" alt="Play the 3-minute Billkul demo on YouTube"></a><br><sub><b>Watch the 3-minute demo:</b> a live WhatsApp bill, the check, the approval, TallyPrime and the results.</sub></td>
    <td width="42%" align="center"><a href="https://spaces.geekroom.co.in/hackathons/infer-a-thon-superlinked"><img src="docs/img/infer-a-thon-pass.jpg" alt="Infer-a-thon with Superlinked participant pass, pass holder Jayakrishnan B"></a><br><sub><b>Participant pass:</b> Infer-a-thon with Superlinked, run by Geek Room, December 2026. Opens the hackathon page.</sub></td>
  </tr>
</table>

**Billkul theek? Check before you pay.** An agent for Indian small businesses that checks a supplier's bill against the deal agreed on a phone call or WhatsApp and against what actually arrived. It then prepares the payment, or holds part of it with a debit note and a polite message to the supplier in Hindi.

![Billkul's approval screen: the agreed, received and billed figures side by side, the decision to hold ₹1,836.80, every check with its quote, and the three papers](docs/img/screen.png)

The one thing Billkul does differently: **the deal is a Hinglish voice note on real WhatsApp, the numbers in it are read by plain code (for a one-item voice deal, by how they sound), and whenever Billkul is not sure, of an item, a rate or a spoken number, it asks a person or the supplier instead of guessing.** No money message leaves until a person approves.

---

## Quick start

Needs [uv](https://docs.astral.sh/uv/). **No key needed to look around:** the 9 demo results are committed, so the full approval screen works straight after cloning.

```bash
git clone https://github.com/Jrkrish/billkul.git
cd billkul
uv sync
uv run python -m billkul.server                  # approval screen at http://127.0.0.1:8765
```

To check new bills, add an SIE Serverless key ([console.superlinked.com](https://console.superlinked.com)):

```bash
echo SIE_API_KEY=your_key > .env                 # git-ignored; never commit it
uv run python -m scripts.warmup                  # wake every model first (a cold model can take minutes)
uv run python -m billkul.pipeline cases/case01   # one deal end to end -> cases/case01/out/result.json
uv run python eval/run_eval.py                   # the measured comparison under Results
```

`case01` is committed with the owner's answer (₹420) already given, so it shows the hold; `case01h` and `case01h2` show the question before it. Answering a question or re-running a deal needs a key. Model answers are cached in `.cache/`, and a fresh run can differ (on 3 Dec a re-run of case01 asked to confirm the item before holding).

## Why this exists

In Indian B2B trade, deals are made on WhatsApp and phone calls in mixed Hindi and English, and the rules live in the owner's head. ONDC describes the typical retailer as ordering "through sales rep visits, phone calls, WhatsApp, separate brand apps and handwritten notes". When the bill comes, ₹440 instead of the agreed ₹420, 40 boxes billed when 38 arrived, or freight added that the supplier promised to pay, it is caught from memory or not at all. Accounts-payable tools match a bill against a formal purchase order. Here there isn't one: the "PO" is a voice note.

**Closest product:** [Peakflo's WhatsApp procurement capture](https://peakflo.co/blog/whatsapp-based-fnb-procurement-invoice-automation). It collects POs, invoices and delivery notes over WhatsApp and matches invoices to a PO **that already lives in Peakflo**. Billkul handles the case with **no PO at all**:
- the terms are read from a Hinglish voice note or chat, including a price that changes mid-call;
- the handwritten challan is read from a photo;
- "same rate as last time" is resolved from purchase history, or asked about;
- the reply goes to the supplier in Hindi, with a debit note.

**What already exists** (public pages read, 5–6 Dec 2026): bill-matching tools such as Zoho BillPay, RazorpayX and Peakflo match a bill against a purchase order entered first; WhatsApp bill-capture tools only collect the bill; Superlinked's own cookbook recipe for checking a delivery takes the order from an ERP. The sell-side "WhatsApp order desk" is well covered too (Snapdo/Chat2Cash, ZöTok and others). None of the pages read checks a bill against a deal that was only spoken or chatted. That is the gap Billkul fills, on the buying side.

## What it does

Five demo cases, all in `cases/`:

| Case | Inputs | What Billkul decides |
| --- | --- | --- |
| Maggi: rate and quantity wrong | voice note + handwritten challan + PDF | **Asks the owner to confirm ₹420** (heard only in the voice note, no recent bill to compare), then **holds ₹1,836.80**: 2 boxes short (₹880) + ₹20 over the agreed rate on 38 boxes (₹760) + 12% GST. Pays ₹17,875.20 by the agreed 30 days, not the bill's 15 |
| Parle-G: price haggled down | voice note ("440 bola tha… 430 final") + challan + PDF | **Pay ₹12,685** at the final ₹430 |
| Tata salt: "same rate as last time" | voice note + challan + PDF | **Asks**: history has ₹255 (a 2-day scheme rate) and ₹265. The Hindi question goes to the supplier; answering ₹255 turns it into a ₹100 hold |
| Fortune oil: freight | WhatsApp chat + challan + PDF | **Hold ₹500**: freight billed although "gaadi bhada aapka" |
| Surf + an unknown besan | WhatsApp chat + challan + PDF | **Asks the owner**: "KWALITY BESAN 500G" is **not in the catalogue** (no match), and its rate was "to be told later" |

The voice notes are real recordings (read from Roman-script scripts), and the `*h` cases use **real handwritten challan photos** taken on a phone. These were read correctly 4/4. Other challans and all bills are synthetic.

<table>
  <tr><td width="50%"><img src="docs/img/gallery_decision.png" alt="The decision: hold Rs 100, pay Rs 2,550, with agreed, received and billed side by side and every check with its quote"><br><sub><b>The decision.</b> Agreed, received and billed side by side; every check carries its quote.</sub></td>
      <td width="50%"><img src="docs/img/gallery_papers.png" alt="The three papers and the guarded Hindi message, with the WhatsApp log"><br><sub><b>The papers and the message.</b> Voice note, challan photo, bill PDF; the Hindi message with every check it passed.</sub></td></tr>
  <tr><td width="50%"><img src="docs/img/gallery_trace.png" alt="How Billkul checked this: every SIE call with step, model, time and credits"><br><sub><b>Every SIE call.</b> Step, model, time and credits for one live bill: 20 calls, 815 credits, $0.0082.</sub></td>
      <td width="50%"><img src="docs/img/gallery_tally.png" alt="TallyPrime debit note created by Billkul after the owner approved"><br><sub><b>Into the books.</b> The approved debit note posted to TallyPrime (Educational Mode): 1 voucher, 0 errors.</sub></td></tr>
</table>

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

**A bill's life on WhatsApp** (the states in `billkul/whatsapp.py`):

```mermaid
stateDiagram-v2
    [*] --> collecting: first paper arrives
    collecting --> checking: deal and challan and bill are all in
    checking --> waiting_supplier: question for the supplier
    checking --> ready: decided and waiting for the owner
    waiting_supplier --> checking: supplier answers
    ready --> done: owner approves then the message goes out and the debit note posts to Tally
    checking --> error: a step failed and the owner is told
```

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

Set F was recorded on the WhatsApp mic, and 8 of its 12 prices are four digits. Speech-to-text dropped "sau" (hundred), so ₹1,260 became 12, and with no purchase history nothing caught it. **Fix, made after seeing F:** a rate heard only in a voice note never decides money alone; unless the bill or a recent bill shows the same rate, the owner types the agreed rate. Re-scored with the fix (**not a fair test**): decided wrong without asking 0/24 (set D), 0/12 (E), 0/12 (F); decided right with no question falls to 9/24, 4/12 and 0/12. One speaker: a small sample.

**Model choice** ([eval/BAKEOFF.md](eval/BAKEOFF.md), 6 Dec): three steps were swapped for a smaller SIE model, one at a time, on Billkul's own sets, with the pass rule written before any run ([eval/BAKEOFF_RULE.md](eval/BAKEOFF_RULE.md)).

| Step | Today | Smaller model | Bills decided on its own | Overpaid |
| --- | --- | --- | --- | --- |
| Extraction | Qwen3.8-27B: 55 of 90 | Qwen3.5-4B: 46 of 90 | fewer | ₹0 both |
| Catalogue rerank | Qwen3-Reranker-4B: 42 of 42 | Qwen3-Reranker-0.6B: 41; R3-rerank-0.6b: 37 | fewer | ₹0 both |
| Handwriting OCR | LightOnOCR-3-4B: 42 of 42 | LightOnOCR-2-1B: 41, and more credits | fewer | ₹0 both |

The smaller models were as safe but asked the owner more often, so no model changed. Not swapped: speech (no Hindi alternative on the account), the guard (no smaller drop-in), the Hindi reply and translation (no labels to score them).

**Speed:** with warm models a full bill, Hindi reply included, took **30 s** (6 Dec, sample bill, 17 SIE calls, cache off: [eval/timing/warm_bill.json](eval/timing/warm_bill.json)). The live runs on 4 Dec took 233 to 393 s from cold, almost all of it two models waking up; the approval server now wakes them in the background as papers arrive (not yet timed live).

### Two fixes on 12 Dec 2026: before and after

Both faults were found by tests of the product version (`product` branch, still on the developer's laptop) on 11 Dec, and the same fixes were made here. Each has a test that failed first: `tests/test_slip_count.py` and `tests/test_half_gst.py`.

**1. A size in an item's name was read as the count.** When a printed delivery slip is photographed, the photo reader gives the table one cell per line, so an item's line holds only its name. A check meant to correct the model then took the size in the name for the count. Three demo bills, each with a new photographed printed slip (made on the computer), same models:

| Slip says | Count read before | Count read after |
| --- | --- | --- |
| TATA SALT IODISED 1KG: 10 bags | 1 | **10** |
| FORTUNE SOYABEAN OIL 15 LTR TIN: 10 tins | 15 | **10** |
| SURF EXCEL EASY WASH 1KG: 12 cartons | 1 | **12** |
| BESAN 500G: 20 packets | 500 | **20** |

Before, Billkul worked out ₹2,385 to hold on the salt bill and ₹15,316.40 on the Surf bill for goods that had all arrived; after, ₹0 on both (each still asks its usual question). The oil bill held ₹500 for freight both times: 15 is more than the 10 billed, so the wrong count did no harm there. Handwritten slips are written one line per item and were already read right.

**2. Half the GST rate.** A till receipt prints "CGST 9%" and "SGST 9%", and the model gave 9 as the GST rate of each line, so a claim got half its GST. 2.5%, 9% and 14% are never a whole GST rate on goods, only one half of 5%, 18% and 28%, so such a rate is now made whole. On a made-up till receipt with four lines at 18%: read as 9% before, **18%** after.

**What did not change:** the decision on every deal of sets A to F (106 deals; the results above are as they were), the 9 demo bills and the spoken-price bill. Offline tests: 270 before, 281 after.

Each stage scored on its own, item matching layer by layer, voice set D, the earlier sets A and B and how to read all of it: [docs/RESULTS.md](docs/RESULTS.md).

## Live on WhatsApp

The whole loop has run on real WhatsApp (Meta Cloud API test number, the developer's phone playing the supplier): a Hinglish voice note, a handwritten challan photo and the bill PDF in; Hindi receipts at once; the bill checked (**hold ₹100, pay ₹2,550**); a person approved; the Hindi credit-note request arrived on the phone, and the debit note was posted into TallyPrime. The first live attempts on 2 Dec found faults: speech-to-text misheard the deal twice (a person caught both before approval), and the approved message was sent twice. All are fixed and covered by tests ([docs/LIVE_RUNS.md](docs/LIVE_RUNS.md)).

<p align="center"><img src="docs/img/whatsapp_live.png" alt="Real WhatsApp chat on 4 Dec 2026: the supplier's voice note, Billkul's Hindi receipt, the question 255 or 265, the answer 255, and the money message" width="380"></p>

<sub>A real chat on 4 Dec 2026 with Meta's test number; the developer's phone plays the supplier. The voice note, the Hindi receipt, the question "Rs 255 or Rs 265?", the answer, and the message about the Rs 100 credit note.</sub>

**Run it on your own number:** copy `whatsapp.env.example` to `whatsapp.env` and fill it in ([docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md)), start the server (it also starts the webhook on 127.0.0.1:8766), expose only that port with a tunnel, then run `uv run python -m scripts.meta_webhook` to point Meta at it. Reading the deal back to the supplier is built and off by default (`WA_READBACK=1`). After WhatsApp's 24-hour window, an approved template goes out and the full message follows on the next reply ([docs/TEMPLATES.md](docs/TEMPLATES.md)).

## Configuration

Set in `.env` or the shell; the WhatsApp settings go in `whatsapp.env`. Both files are git-ignored, and a model call needs `.env` (or `BILLKUL_ENV`) to exist.

| Variable | Default | What it does |
| --- | --- | --- |
| `SIE_API_KEY` | none | SIE Serverless key, in `.env` or the file `BILLKUL_ENV` names; never printed or logged |
| `SIE_BASE_URL` | Serverless | Point Billkul at your own SIE (supported by the client, not tried) |
| `SIE_REMOTE` | unset | `forbid` keeps every call on Superlinked's own capacity, with no relay partner; cold starts then wait |
| `BILLKUL_ENV` | `./.env` | Path to another file holding the key |
| `BILLKUL_CACHE` | `on` | `off` makes every model call fresh |
| `BILLKUL_PREWARM` | `1` | `0` stops the approval server waking models in the background |
| `BILLKUL_WARM_EVERY` | `120` | Seconds before the same model is woken again |
| `TALLY_URL` | unset | A running TallyPrime's HTTP server, e.g. `http://127.0.0.1:9000`; approved debit notes are posted to it |
| `TALLY_DATE` | unset | `YYYYMMDD` voucher date, for Tally's Educational Mode |
| `FFMPEG` | `ffmpeg` on PATH | Used only to remux AAC voice files |
| `WA_*`, `TWILIO_*` | see example | Provider (`meta` or `twilio`), tokens, contacts, templates: [whatsapp.env.example](whatsapp.env.example) |

**Privacy:** live chats, voice notes, logs and the model-answer cache stay on the machine and are git-ignored (`cases/wa_*`, `runs/`, `.cache/`). Superlinked's [data-handling page](https://superlinked.com/docs/cloud/data-handling) says SIE Serverless does not train on or store request content; its compute provider may keep a payload for up to 7 days, with no zero-retention promise. `SIE_REMOTE=forbid` keeps calls away from relay partners (it does not change that retention); running SIE yourself is supported by the client, not tried.

## Tests

```bash
uv run python -m unittest discover -s tests -p "test_*.py"   # offline: no key, no network (what CI runs)
uv run python -m tests.wa_e2e                                # WhatsApp loop against a fake Meta API (needs SIE: a key or the cache)
PROVIDER=twilio uv run python -m tests.wa_e2e                # the same loop as Twilio
```

281 offline tests; [GitHub Actions](https://github.com/Jrkrish/billkul/actions/workflows/tests.yml) runs them on every push. Many pin a failure first found in an eval set or on live WhatsApp.

## Repository layout

```text
billkul/
├── billkul/              the package
│   ├── readers.py        voice, chat, photo, PDF → text (SIE)
│   ├── extract.py        typed records with evidence checks; invoice table parse + fallback
│   ├── match.py          catalogue matching with confidence and "no match"
│   ├── decide.py         the call, in plain Python; answerable questions
│   ├── numbers.py        Hindi/Hinglish number words read by code, and by sound for voice notes
│   ├── sounds.py         a misheard product name paired with its catalogue item by sound
│   ├── memory.py         purchase history, approved rates, open debit-note claims
│   ├── reply.py          the guarded message to the supplier, with number and role checks
│   ├── readback.py       reading a voice deal back to the supplier (off by default)
│   ├── whatsapp.py       WhatsApp in and out (Meta Cloud API or Twilio), the 24-hour window
│   ├── warm.py           wakes the slow SIE models in the background
│   ├── tally.py          debit note → TallyPrime import XML
│   ├── sie.py            every SIE call: client, cache, credits
│   ├── pipeline.py       one deal end to end
│   └── server.py         approval screen (standard library only)
├── web/index.html        the approval screen's page
├── data/seed/            catalogue (40 items with Hindi and invoice-style names), suppliers, history, rules
├── cases/                5 demo deals + 4 with real handwritten challans
├── eval/                 baselines, test sets A–F, scorers, bake-off, timing, FROZEN.txt
├── tests/                offline tests + the WhatsApp end-to-end test
├── scripts/              warm-up, Meta webhook, Tally import, case and eval tools
└── docs/                 results, live runs, safety, WhatsApp setup, templates
```

## Documentation

| Document | What is in it |
| --- | --- |
| [The write-up on Medium](https://medium.com/@jayakrishxn/the-purchase-order-is-a-voice-note-227e3ce4041b) | The story behind Billkul: the problem, the design, the live runs and the results |
| [docs/RESULTS.md](docs/RESULTS.md) | Every test set, each stage on its own, matching layer by layer, how to read the numbers |
| [docs/LIVE_RUNS.md](docs/LIVE_RUNS.md) | What going live on WhatsApp found, attempt by attempt |
| [docs/SAFETY.md](docs/SAFETY.md) | Every safety rail on money and messages |
| [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md) | Meta or Twilio, the tunnel and the webhook |
| [docs/TEMPLATES.md](docs/TEMPLATES.md) | The templates for after WhatsApp's 24-hour window |
| [eval/README.md](eval/README.md) | How Billkul was measured: freeze first, independent deals, baselines |
| [eval/STAGES.md](eval/STAGES.md) | Each stage scored on its own |
| [eval/BAKEOFF.md](eval/BAKEOFF.md) | Smaller models, one swap at a time |
| [eval/FROZEN.txt](eval/FROZEN.txt) | Code hashes taken before each test set existed |

## Roadmap

- [x] Full loop live on real WhatsApp (Meta Cloud API; Twilio tested against a fake)
- [x] Approved debit note posted into TallyPrime
- [x] Multilingual replies to suppliers (Hindi, Tamil, then an English copy)
- [x] Approved bills feed the next bill's purchase history; a repeated bill number is flagged
- [x] After the 24-hour window: template, then the queued message (templates still to be created in WhatsApp Manager)
- [x] Background warming of the slow models
- [ ] Time background warming on a live bill
- [ ] A fluent Hindi speaker reviews the supplier messages
- [ ] Multilingual voice and chat input beyond Hindi and Hinglish
- [ ] A read-only Tally reader for purchase history
- [ ] A red-team table for the guard model
- [ ] A pilot with 3 to 5 distributors through a CA (planned for January)

## Honest limits

- Synthetic suppliers, catalogue, bills and most challans. The voice notes and 4 challans are real, role-played by one speaker.
- **Spoken numbers and product names are the weakest input:** on set F Billkul decided 9 of 12 voice deals wrong without asking. With the fix it asks the owner on almost every voice deal that has no purchase history, and the fix has no fair test yet. Phone-call audio is untested; voice arrives as WhatsApp voice notes.
- Model output can differ between runs, even at temperature 0.
- Two bill lines matched to one catalogue item overwrite each other (seen once, in set B; Billkul asked first, so no money moved).
- From cold, a live bill took 4 to 7 minutes on SIE Serverless.
- Live WhatsApp runs on Meta's test number and the laptop needs a tunnel; the templates for after the 24-hour window are not yet created in WhatsApp Manager.
- Tally: Billkul's debit note imported into TallyPrime (Educational Mode, plain ledgers, 1 voucher created, 0 errors; `eval/tally/`). GST tax lines and stock items in Tally are not tested.

## Contributing

Issues and pull requests are welcome. Run the offline tests first. Never commit `.env`, `whatsapp.env`, `.cache/`, `runs/` or `cases/wa_*`: live chats hold real voice notes and phone numbers, and all of them are git-ignored.

## Licence and acknowledgements

Apache 2.0 (see `LICENSE` and `NOTICE`). Copyright 2026 Jayakrishnan B. Superlinked has permission to republish this project as an example.

Built on [Superlinked SIE](https://superlinked.com) and patterns from its [cookbook](https://github.com/superlinked/cookbook). The models are by OpenAI (Whisper), LightOn, IBM (Docling), Qwen, BAAI and Tencent, served on SIE. Speech accuracy was also measured on Google FLEURS (CC BY 4.0, not included).
