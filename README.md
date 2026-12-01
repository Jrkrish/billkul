# Billkul

**Billkul theek? Check before you pay.** An agent for Indian small businesses that checks a supplier's bill against the deal agreed on a phone call or WhatsApp and against what actually arrived. It then prepares the payment, or holds part of it with a debit note and a polite message to the supplier in Hindi.

- **Workflow:** A purchase manager at an Indian MSME (a kirana wholesaler or a small manufacturer) agrees the deal with a supplier on a call or in a WhatsApp chat: rate, quantity, credit days, who pays transport. There is no purchase order. When the goods and the bill arrive, someone checks them by hand, from memory, or doesn't check at all.
- **Input:** The agreement as a Hindi/Hinglish **voice note** or **WhatsApp chat**, a **photo of the handwritten delivery challan** (what arrived), and the supplier's **tax invoice PDF** (what was billed).
- **Action:** Produces a **payment voucher**, or **holds the overcharge and drafts a debit note** asking the supplier for a GST credit note, plus a **reply in the supplier's language** that has passed a guard model. Everything is JSON, and nothing is paid or sent until a person approves it on the approval screen.
- **Proof:** Every rupee is computed in plain Python from quoted evidence. On a hold-out set of 16 independently generated deals, Billkul made the right call on **16/16** and computed the exact amount to withhold on **12/12**, overpaying ₹0. A one-call LLM baseline (Qwen3.8-27B) managed 12/16 and 5/12. Details, including the first run where Billkul made mistakes, are under [Results](#results).

Superlinked has permission to republish this project as an example.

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
    subgraph IN["1. What comes in"]
        C["WhatsApp chat"]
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
        H["Hy-MT2-1.8B to Hindi"]
        CHK["Every number kept?<br/>Back-translated, roles match?"]
        G2["Qwen3Guard again"]
    end

    APP["7. Approval screen<br/><b>a person decides</b>"]
    OUT["Payment voucher · debit note<br/>Tally XML draft · ledger entry"]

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

    classDef sie fill:#eaf0fa,stroke:#1f4e8c,color:#1d2433
    classDef code fill:#f7f2e4,stroke:#4a5060,color:#1d2433
    classDef person fill:#fbe9e7,stroke:#9e2a1d,color:#1d2433,stroke-width:2px
    classDef input fill:#ffffff,stroke:#9fb0c9,color:#1d2433
    classDef decide fill:#f7f2e4,stroke:#1d2433,color:#1d2433,stroke-width:2px
    classDef outcome fill:#ffffff,stroke:#4a5060,color:#1d2433
    class W,O,D,QA,QC,M,G1,H,G2 sie
    class T,E,CHK,OUT code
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
- Model output counts only if its quoted evidence appears in the source.

**GST note:** a buyer's debit note is a commercial claim. Under Section 34 of the CGST Act only the **supplier** issues the GST credit note, so Billkul holds the amount and asks for one.

## Results
Measured with an independent, synthetic test set. The method protects against grading our own homework:
- A separate helper wrote the deals and their true answers from the business rules alone, without seeing any Billkul code or prompts.
- The baselines and the system code were **hash-frozen before each test set existed** (`eval/FROZEN.txt`).
- A deal that **asks** a question pays nothing yet, so the "overpaid" row counts only real money lost.

**Hold-out set B (16 deals, run after the fixes below; never seen while building):**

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

**Hindi replies on set B:** of the 13 deals that needed a supplier message, **9 passed every check** (guard on English and Hindi, numbers kept, back-translation roles matched) and **4 were blocked for a person to review**. A blocked reply is the safe failure: it is never sent.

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

After the fixes, set A scores 100%/100%, but that is tuned on A and not a fair claim. Set B is the fair one.

**Known error on set B:** "TATA SALT LITE 1KG" was matched to regular Tata Salt. The decision was still right, because that deal had to ask anyway. Left unfixed so set B stays a clean hold-out.

**How to read this honestly:**
- 16 deals is a small sample.
- The test challans are a handwriting-style font, and the bills come from two templates. Real documents will be harder.
- The LLM baselines are an open 27B model on SIE, not a frontier model.
- Billkul costs about 2–3× a single LLM call: roughly ₹0.35 per deal, plus a one-time ~3,100-credit catalogue index. The extra cost buys exact amounts and zero overpayment on this test.
- Full per-deal tables: `eval/setB/RESULTS.md`, `eval/setA_frozen/RESULTS.md`, `eval/setA_after_fixes/RESULTS.md`.

Also measured:
- **Speech:** on 20 Google FLEURS Hindi clips, whisper-large-v3-turbo on SIE scored 21.5% word error rate with no hint and **15.7%** with the `hi` hint (strict scoring).
- **Real voice notes:** on the 3 real deal notes, every number and term was heard correctly. Brand names were misspelt; matching recovers them.
- **Handwriting:** on 4 real handwritten challans (Roman Hinglish), the item, quantity and unit were correct 4/4. Handwritten Devanagari is untested.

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
The first call to a cold model can take a few minutes. Results are cached in `.cache/`.

**Without a key:** the 9 demo results are committed (`cases/*/out/result.json`), so `uv run python -m billkul.server` shows the full approval screen straight after cloning. Answering a question or re-running a deal needs an SIE key.

## Repository
| Path | What |
| --- | --- |
| `billkul/readers.py` | voice, chat, photo, PDF → text (SIE) |
| `billkul/extract.py` | typed records with evidence checks; invoice table parse + fallback |
| `billkul/match.py` | catalogue matching with confidence and "no match" |
| `billkul/decide.py` | the call, in plain Python; answerable questions |
| `billkul/reply.py` | guarded Hindi message with number and role checks |
| `billkul/server.py`, `web/index.html` | approval screen (standard library only) |
| `billkul/tally.py` | debit note → TallyPrime import XML (draft format; test on a copy company) |
| `data/seed/` | catalogue (40 items with Hindi and invoice-style names), suppliers, purchase history, rules |
| `cases/` | 5 demo deals + 4 with real handwritten challans |
| `eval/` | baselines, the independent test set, scorer, `FROZEN.txt` (hashes taken before the test set existed) |

## Honest limits
- Synthetic suppliers, catalogue, bills and most challans. Voice notes and 4 challans are real but role-played.
- Handwritten Hindi script, noisy phone-call audio and long multi-party threads are not tested yet.
- The Tally XML follows Tally's sample format. No official Debit Note sample exists, so import into a copy company first.
- No survey measures how often MSMEs buy without a purchase order; the problem evidence above is qualitative.

## Licence
Apache 2.0 (see `LICENSE` and `NOTICE`). Copyright 2026 Jayakrishnan B. Superlinked has permission to republish this project as an example.
