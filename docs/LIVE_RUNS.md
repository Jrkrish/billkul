# Live on WhatsApp in full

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

40 offline tests (`tests/test_*.py`) pin the number reader, the read-back rules, the Tamil path, pairing by sound, the Tally import, the voice-rate rule, a voice read that must not crash on a missing time stamp and the three live faults (dropped deal line, misheard voice rate, double send) with hand-made deals and a fake catalogue matcher; they need no SIE key or network and run on GitHub Actions on every push. `tests/wa_e2e.py` replays the whole loop against local fakes of Meta's and Twilio's APIs (16 checks each: signatures, unknown numbers, repeat deliveries, the question loop, a vague answer that is asked again, approval, two approvals at the same moment, no double send; with `READBACK=1`, 3 more: the read-back is sent, and the supplier's "haan" is recorded as a confirmation, not as a line of a chat deal). Setup: [WHATSAPP_SETUP.md](WHATSAPP_SETUP.md).

