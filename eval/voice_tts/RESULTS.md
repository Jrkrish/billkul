# Set F spoken by synthetic Hindi voices, through Billkul's voice path

**Error analysis, not a test. Synthetic voices (Kokoro v1.0, open model, 2 female and 2 male Hindi voices), not people:** the best case of clean, clearly spoken numbers. If they come out right, it shows the pipeline reads a clearly spoken "X sau Y"; it does not show native suppliers will get the same. The 12 lines are set F's scripts, written in Devanagari by hand with prices in words (`lines_devanagari.json`), each checked for the "sau" sound before generating. Same path as Billkul: speech-to-text (Whisper on SIE), deal extraction, decision. Audio not committed.

Under the voice-rate rule a hold note with no purchase history asks even when the rate is heard perfectly, so "decided right" can move only on the pay notes (6 of 12). Rate read right is the headline.

| | Developer, set F (12) | Synthetic, clean (48) | Synthetic, WhatsApp quality (48) |
| --- | --- | --- | --- |
| **Rate read right** | 1/12 | 35/48 | 36/48 |
| Quantity read right | 9/12 | 45/48 | 44/48 |
| Decided right, no question | 0/12 | 15/48 | 16/48 |
| Asked first | 12/12 | 33/48 | 32/48 |
| **Decided wrong without asking** | 0/12 | 0/48 | 0/48 |

How Whisper wrote each spoken price ("X sau Y" prices only; F04 is 96):

| | Developer, set F | Synthetic, clean | Synthetic, WhatsApp quality | Native people (FLEURS, clean) |
| --- | --- | --- | --- | --- |
| right digits | 0/11 | 25/44 | 26/44 | 22/27 |
| words with सौ, true value among the reader's candidates | 0/11 | 5/44 | 4/44 | 0/27 |
| words with सौ, true value not among them | 1/11 | 7/44 | 6/44 | 0/27 |
| words, 'sau' misspelled (सा, साव, सो, साथ, नौसो, आट्चो...) | 10/11 | 6/44 | 8/44 | 4/27 |
| wrong digits or missing | 0/11 | 1/44 | 0/44 | 1/27 |

## What it shows (4 Dec 2026)

- Clearly spoken, the same 12 lines are mostly read right (35 of 48 rates), against 1 of 12 in the developer's recordings. Compressing to WhatsApp's bitrate changed nothing (36 of 48); the phone microphone and room were not tested. Synthetic voices are the best case, so this shows how much clear speech matters, not what a real supplier will get.
- Even clean speech exposed three faults in Billkul's own reading, all caught by the owner question (0 decided wrong):
  - "sau" glued to the next number (सौबीस, सौसाथ, सौपचास): the number reader does not split it (F03, F08, F12).
  - "saath" (60) written साथ, which the reader also takes as "saat" (7): बीस सौ साथ read as 207 or 2007 (F09).
  - when Whisper cut "rate" to "रे", the extraction model returned 640 / 14 boxes = 45.71 as the rate (F10, 3 voices); Billkul's number check flagged it as not in the text, and the owner was asked.
- Fixing these touches the number reader and the extractor, frozen until after 7 Dec; no fresh set is left to test a fix fairly.

## By voice (rate read right)

| Voice | clean | WhatsApp quality |
| --- | --- | --- |
| hf_alpha | 10/12 | 10/12 |
| hf_beta | 7/12 | 7/12 |
| hm_omega | 9/12 | 10/12 |
| hm_psi | 9/12 | 9/12 |

## Every clip

| voice | quality | line | true rate | heard | rate read | outcome |
| --- | --- | --- | --- | --- | --- | --- |
| hf_alpha | clean | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सो चालीस. | 2340 | right |
| hf_alpha | clean | F02 | 1480 | अग्रवाल जी, रेट 1480, पेपसोडेंट 12 पेटी. | 1480 | asked |
| hf_alpha | clean | F03 | 1260 | गुपताजी पेराशूट नारियल तेल 18 पेटी, रेट 1260. | 1260 | right |
| hf_alpha | clean | F04 | 96 | गुपता जी क्लिनिक प्लस 40 लडी, 96 वाला रेट. | 96 | asked |
| hf_alpha | clean | F05 | 2870 | अगरवाल जी होलिक साथ पेटी, रेट अठाई सौसत्तर | 2870 | asked |
| hf_alpha | clean | F06 | 365 | गुपता जी इप्पी नूडल्स 12 वाला 25 पेटी, रेट 365। | 365 | asked |
| hf_alpha | clean | F07 | 445 | जैन जी मोनाको बिस्कित 30 कार्टन 445 रेट | 445 | right |
| hf_alpha | clean | F08 | 1720 | गुपताजी तूर दाल सोलह पेटी, रेट सत्रह सौबीस. | 17.0 | asked |
| hf_alpha | clean | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सो साथ. | 2007 | asked |
| hf_alpha | clean | F10 | 640 | अग्रवाल जी लाइपपई साबुन 14 पेटी 640 रेट | 640 | asked |
| hf_alpha | clean | F11 | 6350 | मेहताजी रेट तिरसट सो पचास, अमूल घी तीन पेटी. | 6350 | right |
| hf_alpha | clean | F12 | 1150 | गुपता जी कुलगेट नो पेटी, रेट 1150. | 1150 | asked |
| hf_alpha | WhatsApp quality | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सो चालीस. | 2340 | right |
| hf_alpha | WhatsApp quality | F02 | 1480 | अग्रवाल जी, रेट 1480, पेपसोडेंट 12 पेटी. | 1480 | asked |
| hf_alpha | WhatsApp quality | F03 | 1260 | गुपताजी पेराशूट नारियल तेल 18 पेटी, रेट 1260. | 1260 | right |
| hf_alpha | WhatsApp quality | F04 | 96 | गुपता जी, क्लिनिक प्लस 40 लडी, 96 वाला रेट. | 96 | asked |
| hf_alpha | WhatsApp quality | F05 | 2870 | अग्रवाल जी होल्लिक साथ पेटी, रेट अठ्ठाई सो सत्तर. | 2870 | right |
| hf_alpha | WhatsApp quality | F06 | 365 | गुप्ता जी इप्पी नूडल्स बारह वाला पच्चीस पेटी, रेट 365। | 365 | asked |
| hf_alpha | WhatsApp quality | F07 | 445 | जैन जी, मोनाको बिस्कित 30 कार्टन, 445 रेट. | 445 | right |
| hf_alpha | WhatsApp quality | F08 | 1720 | गुपताजी तूर दाल सोलह पेटी, रेट सत्रह सौबीस. | 17.0 | asked |
| hf_alpha | WhatsApp quality | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सो साथ. | 2007 | asked |
| hf_alpha | WhatsApp quality | F10 | 640 | अग्रवाल जी लाइपपई साबुन 14 पेटी 640 रेट | 640 | asked |
| hf_alpha | WhatsApp quality | F11 | 6350 | मेहताजी रेट तिरसट सो पचास, अमूल घी तीन पेटी. | 6350 | right |
| hf_alpha | WhatsApp quality | F12 | 1150 | गुपता जी कुलगेट नो पेटी, रेट 1150. | 1150 | asked |
| hf_beta | clean | F01 | 2340 | गुपता जी वाग बकरी चाई पांच पेटी भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hf_beta | clean | F02 | 1480 | अग्रवाल जी रेट 1480, पेपसोडेंट 12 पेती. | 1480 | asked |
| hf_beta | clean | F03 | 1260 | गुपता जी पेराशूट नारियल तेल अठारह पेती, रेट बारह सौसाथ। | 12.0 | asked |
| hf_beta | clean | F04 | 96 | गुपता जी क्लिनिक प्लस 40 लड़ी, 96 वाला रेट. | 96 | asked |
| hf_beta | clean | F05 | 2870 | अग्रवाल जी होरलिक साथ पेटी, रेड अठाई सो सत्तर. | 870 | asked |
| hf_beta | clean | F06 | 365 | गुपता जी यिप्पी नूडल्स बारह वाला पचीस पेटी, रेट 365। | 365 | asked |
| hf_beta | clean | F07 | 445 | जैन जी मोनाको बिस्कित 30 कार्टन 445 रेट | 445 | right |
| hf_beta | clean | F08 | 1720 | गुप्ताजी तूर दाल सोला पेटी, रेट सत्रा सौबीस. | 1720 | asked |
| hf_beta | clean | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सौ साथ. | 207 | asked |
| hf_beta | clean | F10 | 640 | अग्रवाल जी लाइपबोई साबुन 14 पेती 640 रे। | 45.71 | asked |
| hf_beta | clean | F11 | 6350 | मेहताजी रेट 6350, अमूल घीतीन पेती. | 6350 | right |
| hf_beta | clean | F12 | 1150 | गुपताजी कोलगेट नौपेटी, रेट ग्यारह सौपचास. | 11.0 | asked |
| hf_beta | WhatsApp quality | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेती भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hf_beta | WhatsApp quality | F02 | 1480 | अग्रवाल जी रेट 1480, पेपसोडेंट 12 पेती. | 1480 | asked |
| hf_beta | WhatsApp quality | F03 | 1260 | गुपता जी पेराशूट नारियल तेल अठारह पेती, रेट बारह सौसाथ। | 12.0 | asked |
| hf_beta | WhatsApp quality | F04 | 96 | गुपता जी क्लिनिक प्लस 40 लड़ी, 96 वाला रेट. | 96 | asked |
| hf_beta | WhatsApp quality | F05 | 2870 | अग्रवाल जी होरलिक साथ पेटी, रेड अठाई सो सतर. | 870 | asked |
| hf_beta | WhatsApp quality | F06 | 365 | गुपता जी यिप्पी नूडल्स 12 वाला 25 पेटी, रेट 365. | 365 | asked |
| hf_beta | WhatsApp quality | F07 | 445 | जैन जी मोनाको बिस्कित 30 कार्टन 445 रेट | 445 | right |
| hf_beta | WhatsApp quality | F08 | 1720 | गुप्ताजी तूर दाल सोला पेटी, रेड 1720 | 1720 | asked |
| hf_beta | WhatsApp quality | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सो साथ. | 2007 | asked |
| hf_beta | WhatsApp quality | F10 | 640 | अग्रवाल जी लाइपबोई साबुन 14 पेती 640 रे। | 45.71 | asked |
| hf_beta | WhatsApp quality | F11 | 6350 | मेहताजी रेट 6350, अमूल घीतीन पेती. | 6350 | right |
| hf_beta | WhatsApp quality | F12 | 1150 | गुपताजी कोलगेट नौपेटी, रेट ग्यारह सौपचास. | 11.0 | asked |
| hm_omega | clean | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hm_omega | clean | F02 | 1480 | अग्रवाल जी, रेट 1480, पेपसोडेंट 12 पेटी. | 1480 | asked |
| hm_omega | clean | F03 | 1260 | गुपता जी, पेराशूट नारियल तेल 18 पेटी, रेट 1260. | 1260 | right |
| hm_omega | clean | F04 | 96 | गुपता जी क्लिनिक प्लस 40 लड़ी, छियाम वे वाला रेट. | None | asked |
| hm_omega | clean | F05 | 2870 | अगरवाल जी होरलिक साथ पेडी रेट अठाई सौसतर | 2870 | asked |
| hm_omega | clean | F06 | 365 | गुपता जी यिपी नूरल्स बारहवाला 25 पेटी, रेट 365। | 365 | asked |
| hm_omega | clean | F07 | 445 | जेन जी मोनाको बिस्कित 30 कार्टन 445 रेट | 445 | right |
| hm_omega | clean | F08 | 1720 | गुपता जी तूर दाल 16 पेटी, रेट 1720. | 1720 | asked |
| hm_omega | clean | F09 | 2060 | मेहता जी सफोला गोल्द 11 पेटी, रेट B 160. | 160 | asked |
| hm_omega | clean | F10 | 640 | अग्रवाल जी लाइप बोई साबुन 14 पेटी 640 रे। | 45.71 | asked |
| hm_omega | clean | F11 | 6350 | मेहताजी रेट 6350, अमूल घी 3 पेटी. | 6350 | right |
| hm_omega | clean | F12 | 1150 | गुपता जी कुलगेट नो पेटी, रेट 1150. | 1150 | asked |
| hm_omega | WhatsApp quality | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hm_omega | WhatsApp quality | F02 | 1480 | अग्रवाल जी, रेट 1480, पेप सोडेंट 12 पेटी. | 1480 | asked |
| hm_omega | WhatsApp quality | F03 | 1260 | गुपता जी, पेराशूट नारियल तेल 18 पेटी, रेट 1260. | 1260 | right |
| hm_omega | WhatsApp quality | F04 | 96 | गुपता जी, क्लिनिक प्लस 40 लड़ी, छियामवे वाला रेट. | 96.0 | asked |
| hm_omega | WhatsApp quality | F05 | 2870 | अगरवाल जी होरलिक साथ पेडी रेट अठाई सौसतर | 2870 | asked |
| hm_omega | WhatsApp quality | F06 | 365 | गुपता जी इपी नूरल्स बारहवाला पचीस पेटी, रेट 365. | 365 | asked |
| hm_omega | WhatsApp quality | F07 | 445 | जेन जी मुनाको बिस्कित 30 कार्टन 445 रेट | 445 | right |
| hm_omega | WhatsApp quality | F08 | 1720 | गुपता जी तूर दाल 16 पेटी, रेट 1720. | 1720 | asked |
| hm_omega | WhatsApp quality | F09 | 2060 | मेहता जी सफोला गोल्द ग्यारह पेटी, रेट बी सौ साथ. | 160 | asked |
| hm_omega | WhatsApp quality | F10 | 640 | अगरवाल जी, लाइप बोई साबुन 14 पेटी 640 रे. | 45.71 | asked |
| hm_omega | WhatsApp quality | F11 | 6350 | मेहता जी, रेट 6350, अमूल घी 3 पेटी. | 6350 | right |
| hm_omega | WhatsApp quality | F12 | 1150 | गुपता जी कुलगेट नो पेटी, रेट 1150. | 1150 | asked |
| hm_psi | clean | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hm_psi | clean | F02 | 1480 | अगरवाल जी, रेट 1480, पेपसोडेंट 12 पेटी. | 1480 | asked |
| hm_psi | clean | F03 | 1260 | गुपताजी, पैराशूट नारियल तेल, 18 पेटी, रेट 1260. | 1260 | right |
| hm_psi | clean | F04 | 96 | गुपता जी, क्लिनिक प्लस 40 लड़ी, 56 वाला रेट. | 56 | asked |
| hm_psi | clean | F05 | 2870 | अगरवाल जी, होरलिक साथ पेटी, रेट अठाई सौसतर. | 2870 | asked |
| hm_psi | clean | F06 | 365 | गुपता जी, इप्पी नूडल्स बारह वाला, 25 पेटी, रेट 365. | 365 | asked |
| hm_psi | clean | F07 | 445 | जैन जी, मोनाको बिस्कित 30 कार्टन, 445 रेट. | 445 | right |
| hm_psi | clean | F08 | 1720 | गुपताजी तूर दाल सोलह पेटी, रेट 1720. | 1720 | asked |
| hm_psi | clean | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सौ साथ. | 207 | asked |
| hm_psi | clean | F10 | 640 | अगरवाल जी लाइप बोई साबुन 14 पेटी 640 रे | 45.71 | asked |
| hm_psi | clean | F11 | 6350 | मेहताजी, रेट तिरसट सो पचास, अमूल घी तीन पेटी. | 6350 | right |
| hm_psi | clean | F12 | 1150 | गुपताजी, कोलगेट नो पेटी, रेट ग्यारह सो पचास. | 1150 | asked |
| hm_psi | WhatsApp quality | F01 | 2340 | गुपता जी वाग बकरी चाय पांच पेटी भेजो, रेट तेई सौ चालीस. | 2340 | right |
| hm_psi | WhatsApp quality | F02 | 1480 | अगरवाल जी, रेट 1480, पेपसोडेंट 12 पेटी. | 1480 | asked |
| hm_psi | WhatsApp quality | F03 | 1260 | गुपता जी, पैराशूट नारियल तेल, 18 पेटी, रेट 1260. | 1260 | right |
| hm_psi | WhatsApp quality | F04 | 96 | गुपता जी, क्लिनिक प्लस 40 लड़ी, 26 वाला रेट. | 26 | asked |
| hm_psi | WhatsApp quality | F05 | 2870 | अगरवाल जी, होरलिक साथ पेटी, रेट अठाई सौसतर. | 2870 | asked |
| hm_psi | WhatsApp quality | F06 | 365 | गुपता जी, इप्पी नूडल्स बारह वाला, 25 पेटी, रेट 365. | 365 | asked |
| hm_psi | WhatsApp quality | F07 | 445 | जैन जी, मोनाको बिस्कित 30 कार्टन, 445 रेट. | 445 | right |
| hm_psi | WhatsApp quality | F08 | 1720 | गुपताजी तूर दाल सोलह पेटी, रेट 1720. | 1720 | asked |
| hm_psi | WhatsApp quality | F09 | 2060 | मेहताजी सफोला गोल्ड ग्यारह पेटी, रेट बीस सौ साथ. | 207 | asked |
| hm_psi | WhatsApp quality | F10 | 640 | अगरवाल जी, लाइप बोई साबुन 14 पेटी, 640 रे। | 45.71 | asked |
| hm_psi | WhatsApp quality | F11 | 6350 | मेहताजी, रेट तिरसट सो पचास, अमूल घी तीन पेटी. | 6350 | right |
| hm_psi | WhatsApp quality | F12 | 1150 | गुपता जी, कोलगेट नो पेटी, रेट ग्यारह सो पचास. | 1150 | asked |
