# Safety rails in full

The README keeps a short version. Every rail below is in the code.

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

