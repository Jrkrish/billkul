# Every set, run again on today's code: expected against real

**Error analysis on sets already seen, current code (run the night of 3–4 Dec 2026). Not a test:** every set here was seen while building, so these numbers are not claims. The fair results stay in `docs/RESULTS.md`. `uv run python eval/all_sets.py`.

Right = decided with no question, exact status and amount (or asked when a question was expected). Asked first = Billkul asked a question, so no money moved. Wrong = decided with no question and got it wrong. For each item, "reading right" means every number and item was read correctly; an "asked first" with right reading is a needless question.

| Set | What | Right | Asked first (reading wrong: saved) | Asked first (reading right: needless) | **Wrong without asking** | ₹ overpaid | Fresh model calls |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | text, 26 deals | 26/26 | 0 | 0 | **0/26** | ₹0.00 | 0 |
| B | text, 16 deals | 16/16 | 0 | 0 | **0/16** | ₹0.00 | 0 |
| C | text, 16 deals (hold-out on 1 Dec) | 14/16 | 1 | 1 | **0/16** | ₹0.00 | 0 |
| D | voice, 24 notes | 9/24 | 9 | 6 | **0/24** | ₹0.00 | 0 |
| E | voice, 12 notes | 4/12 | 5 | 3 | **0/12** | ₹0.00 | 0 |
| F | voice, 12 notes | 0/12 | 11 | 1 | **0/12** | ₹0.00 | 0 |

## Voice notes: what would change the outcome (simulated)

| | Today (real) | Owner types the true rate when asked | Rate read right (most a reader fix could do) | One earlier bill at the true rate (best case) | Rate read right + one earlier bill |
| --- | --- | --- | --- | --- | --- |
| Right, no question | 13/48 | 41/48 | 20/48 | 24/48 | 36/48 |
| Asked first | 35/48 | 7/48 | 28/48 | 24/48 | 12/48 |
| Wrong without asking | 0/48 | 0/48 | 0/48 | 0/48 | 0/48 |

Only the first column is real; the rest are simulations on the same readings, no model calls. Owner types the true rate: only the rate question is answered, other questions stay open. Rate read right: the note's rate replaced by the truth, nothing else changed. Under today's rule a voice rate with no earlier bill is still confirmed when the bill shows a different rate, so this helps only the notes whose bill is correct (22 of 48 are pay notes). One earlier bill: every note gets a bill from the same supplier at exactly the agreed rate, which is the best case. It cannot show the new risk history brings: the agreed rate changed since the last bill and a mishearing lands on the old rate, so a wrong rate passes without a question.

Quantity is under-measured here: in these sets the challan and the bill always carry the spoken quantity, so a quantity read wrong or left blank seldom shows up as a wrong decision.

## What this shows

- **No set decided wrong without asking** on today's code: text 56/58 right, the rest asked; voice 0/48 wrong.
- **On voice, the rate is the problem.** 23 of 48 notes read the rate wrong. In 20 of those, checked by eye, speech-to-text heard "sau" (hundred) but spelled it सा (11), साव (2), सव (1), सो (1), साथ (3), merged it into साहसी (1) or lost it (1), and the hundreds were dropped or garbled. 2 had wrong digits written by speech-to-text, 1 a misheard number word. In 6 notes the true rate was among the sound reader's own candidates but was not picked (N01, E06, F07, T08, T11, T12).
- **10 questions were needless:** everything was read right, but with no earlier bill from that supplier nothing could confirm the rate.
- **Simulated, best case:** a perfect rate reader alone takes right-with-no-question from 13 to 20 of 48; one earlier bill at the agreed rate alone, to 24; both together, to 36. One tap by the owner (typing the rate) gets 41.
- **What one tap does not fix:** product names heard wrong (N01, T04, E06, E05, F11), and two deal-reading misses by the extractor: N06's "...wala rate" read as rate-to-be-told-later, F07's rate phrase read as a quantity of 400.

## Where it broke

What was read wrong, for every item that was not right (voice: every field read wrong; text: the first paper read wrong).

| Where | Asked first | Wrong without asking | ₹ overpaid |
| --- | --- | --- | --- |
| voice: rate read wrong | 15 | 0 | ₹0.00 |
| voice: needless question (voice_rate) | 10 | 0 | ₹0.00 |
| voice: qty + rate read wrong | 6 | 0 | ₹0.00 |
| text: needless question (match) | 1 | 0 | ₹0.00 |
| text: deal reading | 1 | 0 | ₹0.00 |
| voice: item + qty + rate read wrong | 1 | 0 | ₹0.00 |
| voice: item read wrong | 1 | 0 | ₹0.00 |
| voice: qty read wrong | 1 | 0 | ₹0.00 |
| voice: item + rate read wrong | 1 | 0 | ₹0.00 |

## How the voice rates were misread

| How | Notes | Which |
| --- | --- | --- |
| 'sau' (hundred) lost or spelled सा / साव / सव / सो / साथ, so the hundreds were dropped or garbled | 20 | N01, N06, N09, T08, T11, T12, E06, E01, E02, E05, F01, F02, F03, F05, F06, F07, F08, F09, F11, F12 |
| speech-to-text wrote the wrong digits | 2 | T02, T05 |
| the number word itself was misheard | 1 | F04 |

## Set A (text, 26 deals)

| id | expected | real | outcome | what was read wrong | questions asked |
| --- | --- | --- | --- | --- | --- |
| e01 | hold_and_claim ₹315.00 | hold_and_claim ₹315.00 | right | — | — |
| e02 | hold_and_claim ₹268.80 | hold_and_claim ₹268.80 | right | — | — |
| e03 | hold_and_claim ₹750.00 | hold_and_claim ₹750.00 | right | — | — |
| e04 | hold_and_claim ₹4,484.00 | hold_and_claim ₹4,484.00 | right | — | — |
| e05 | hold_and_claim ₹247.80 | hold_and_claim ₹247.80 | right | — | — |
| e06 | needs_answer | needs_answer | right | deal terms: freight_by want supplier got not_mentioned | rate:SKU-MAG-12 |
| e07 | pay | pay | right | — | — |
| e08 | needs_answer | needs_answer | right | — | rate:SKU-TSL-1K |
| e09 | pay | pay | right | — | — |
| e10 | pay | pay | right | — | — |
| e11 | needs_answer | needs_answer | right | — | charge:HAMMALI |
| e12 | pay | pay | right | — | — |
| e13 | pay | pay | right | — | — |
| e14 | pay | pay | right | deal terms: freight_by want buyer got supplier | — |
| e15 | pay | pay | right | — | — |
| e16 | needs_answer | needs_answer | right | — | rate_later:SKU-FOR-15L |
| e17 | hold_and_claim ₹3,964.80 | hold_and_claim ₹3,964.80 | right | — | — |
| e18 | needs_answer | needs_answer | right | deal: None want [10, 1450] got None | new_item:EVEREST GARAM MSL 100G |
| e19 | pay | pay | right | — | — |
| e20 | pay | pay | right | — | — |
| e21 | hold_and_claim ₹265.50 | hold_and_claim ₹265.50 | right | — | — |
| e22 | hold_and_claim ₹710.00 | hold_and_claim ₹710.00 | right | — | — |
| e23 | needs_answer | needs_answer | right | — | charge:PACKING |
| e24 | needs_answer | needs_answer | right | — | rate:SKU-PGB-800 |
| e25 | hold_and_claim ₹1,856.00 | hold_and_claim ₹1,856.00 | right | — | — |
| e26 | hold_and_claim ₹3,450.00 | hold_and_claim ₹3,450.00 | right | — | — |

## Set B (text, 16 deals)

| id | expected | real | outcome | what was read wrong | questions asked |
| --- | --- | --- | --- | --- | --- |
| b01 | hold_and_claim ₹2,926.40 | hold_and_claim ₹2,926.40 | right | — | — |
| b02 | pay | pay | right | — | — |
| b03 | needs_answer | needs_answer | right | — | rate_later:SKU-CDM-55 |
| b04 | hold_and_claim ₹800.00 | hold_and_claim ₹800.00 | right | deal: SKU-AAS-10K want [20, 468] got [10, 468]; deal: SKU-AAS-5K want [30, 240] got [5, 240] | — |
| b05 | pay | pay | right | — | — |
| b06 | needs_answer | needs_answer | right | deal: SKU-LAY-50 want [20, 485] got [2, 485] | charge:Loading / Handling Chg |
| b07 | pay | pay | right | — | — |
| b08 | hold_and_claim ₹169.92 | hold_and_claim ₹169.92 | right | — | — |
| b09 | needs_answer | needs_answer | right | bill line: TATA SALT 1KG want SKU-TSL-1K got no match; bill line: TATA SALT LITE 1KG want SKU-TSL-LS got SKU-TSL-1K | match:billed:TATA SALT LITE 1KG; rate:SKU-TSL-1K |
| b10 | pay | pay | right | — | — |
| b11 | hold_and_claim ₹1,375.50 | hold_and_claim ₹1,375.50 | right | — | — |
| b12 | pay | pay | right | — | — |
| b13 | hold_and_claim ₹84.00 | hold_and_claim ₹84.00 | right | — | — |
| b14 | needs_answer | needs_answer | right | deal: None want [5, 1380] got None | new_item:SANTOOR SANDAL 100G |
| b15 | pay | pay | right | — | — |
| b16 | hold_and_claim ₹627.00 | hold_and_claim ₹627.00 | right | — | — |

## Set C (text, 16 deals (hold-out on 1 Dec))

| id | expected | real | outcome | what was read wrong | questions asked |
| --- | --- | --- | --- | --- | --- |
| c01 | hold_and_claim ₹84.00 | needs_answer | asked | — | match:billed:MAGGI MSL NDL 12*70G |
| c02 | needs_answer | needs_answer | right | deal: None want [2, 1150] got None | match:agreed:patanjali dant kanti; new_item:PTJL DANT KANTI 200G |
| c03 | pay | pay | right | — | — |
| c04 | pay | pay | right | — | — |
| c05 | needs_answer | needs_answer | right | deal terms: freight_by want buyer got supplier | rate_later:SKU-SGR-50K |
| c06 | hold_and_claim ₹4,851.00 | hold_and_claim ₹4,851.00 | right | — | — |
| c07 | pay | pay | right | — | — |
| c08 | hold_and_claim ₹2,423.40 | hold_and_claim ₹2,423.40 | right | — | — |
| c09 | needs_answer | needs_answer | right | deal terms: freight_by want buyer got not_mentioned | ordered:SKU-PGS-100; freight |
| c10 | pay | pay | right | deal: SKU-AAS-5K want [30, 245] got [None, 245]; deal: SKU-AAS-10K want [10, 485] got [None, 485] | — |
| c11 | needs_answer | needs_answer | right | — | rate:SKU-TSL-1K |
| c12 | hold_and_claim ₹3,162.40 | hold_and_claim ₹3,162.40 | right | — | — |
| c13 | hold_and_claim ₹450.00 | hold_and_claim ₹450.00 | right | — | — |
| c14 | hold_and_claim ₹141.60 | needs_answer | asked | deal: SKU-PGB-800 want [30, 436] got [None, 436] | match:received:Parle G bda |
| c15 | needs_answer | needs_answer | right | — | charge:HAMMALI CHGS; freight |
| c16 | pay | pay | right | — | — |

## Set D (voice, 24 notes)

| id | said (script) | heard (speech-to-text) | expected qty, rate | read qty, rate | item | expected | real | outcome | owner types rate | one earlier bill |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| N01 | Gupta ji, Maggi barah wala bees peti bhej dijiye, chaar sau pandrah wala rate. | गुप्ताजी मैगी परा वाला बी स्पेटी बेच दीजिये चार सव पन्रा वाला रेट। | 20, 415 | 4, 158 | ✗ none | hold_and_claim ₹224.00 | needs_answer (pair) | asked | asked | asked |
| N02 | Gupta ji, Tata Tea Gold paanch peti bhejna, rate paanch sau bees. | गुप्ता जी, टाटा टी गोल्ड, पांच पेटी बेजना, रेट पांच साव बीश | 5, 520 | 5, 520.0 | ✓ | pay | pay | right | right | right |
| N03 | Mehta ji, Fortune tel pandrah litre wala barah tin, rate ikkees sau pachaas. | मेता जी फाच्चून टिल पंडरा लिटर वारा बारा टिन रेट इक्कीस सा पचास | 12, 2150 | 12.0, 2150 | ✓ | hold_and_claim ₹504.00 | needs_answer (voice_rate) | asked | right | right |
| N04 | Agrawal ji, Surf Excel ek kilo pandrah peti, gyarah sau assi ka rate. | अगर्वाल्जी सर्फेक्सल एक किलो पानरा पेटी गयारा सा असी कारेट | 15, 1180 | 15.0, 1180.0 | ✓ | pay | pay | right | right | right |
| N05 | Gupta ji, Aashirvaad aata das kilo wala tees katta, chaar sau pachpan rate. | गुप्ताजी आशिर्वात हाटा दस किलो वाला टीस कटा चार सा पच्पान्रेट | 30, 455 | 30.0, 455.0 | ✓ | hold_and_claim ₹300.00 | needs_answer (voice_rate) | asked | right | right |
| N06 | Gupta ji, Parle-G bada pachchees carton, chaar sau adtees wala rate. | गुप्ता जी पार्ले जी बड़ा पक्चीस कार्टून चार सा अटीस वाला रेट। | 25, 438 | 25.0, None | ✓ | pay | needs_answer (rate_later) | asked | asked | asked |
| N07 | Gupta ji, Lifebuoy sabun das peti, chhah sau chaalis rate. | गुप्ता जी लाइफ बाई सबून दस पेटी छा सो चालीस रेट | 10, 640 | 10, 640.0 | ✓ | hold_and_claim ₹236.00 | needs_answer (voice_rate) | asked | right | right |
| N08 | Khan bhai, cheeni pachaas kilo wali chhah bori, do hazaar pachaas rate. | कानबाई चीनी पच्चास किलो वाली चा बोरी दो हसार पच्चास रेट | 6, 2050 | 6.0, 2050 | ✓ | pay | pay | right | right | right |
| N09 | Gupta ji, Red Label chai ek kilo aath peti, chaar sau assi rate. | गुप्ताजी, रेड लेबल, चाई, एक किलो, आथ, पेटी, चार, सो, सी, रेट | 8, 480 | 8.0, 407 | ✓ | hold_and_claim ₹84.00 | needs_answer (deal_rate, voice_rate) | asked | right | asked |
| N10 | Gupta ji, Haldiram bhujia barah carton, gyarah sau pachaas rate. | गुप्ता जी हल्दीराम भूजिया बरा कार्टूं गयरा सा पचास रेट | 12, 1150 | 12.0, 1150.0 | ✓ | pay | pay | right | right | right |
| N11 | Gupta ji, Amul ghee ek litre chaar peti, rate baasath sau. | हित्ता जी हमुल गी एक लिटर चार पेटी रेट बाशाच सौ | 4, 6200 | 4, 6200.0 | ✓ | hold_and_claim ₹448.00 | needs_answer (voice_rate) | asked | right | right |
| N12 | Gupta ji, Dairy Milk saat carton, attharah sau wala rate. | गुप्ता जी डाइरी मिल्क साथ कार्टून अत्तारा सा वालारेट | 7, 1800 | 7, 1800.0 | ✓ | pay | pay | right | right | right |
| T01 | Gupta ji, Tata namak das bori, two fifty five rate. | गुप्ताजी ताटा नमक दस बोरी 255 रेट्ट | 10, 255 | 10, 255 | ✓ | hold_and_claim ₹100.00 | hold_and_claim ₹100.00 | right | right | right |
| T02 | Gupta ji, Tata namak das bori, do sau pachpan wala rate. | गुप्ता जी ताटा नमक 10 बोरी 205 वला रेट | 10, 255 | 10, 205 | ✓ | hold_and_claim ₹100.00 | needs_answer (voice_rate) | asked | right | asked |
| T03 | Gupta ji, Maggi barah wala pandrah peti, chaar sau attharah rate. | गुप्ता जी मागी बरा वाला पंडरा पेटी चार सा अतारा रेट | 15, 418 | 15.0, 418.0 | ✓ | pay | pay | right | right | right |
| T04 | Gupta ji, Maggi barah wala pachaas peti, chaar sau attharah rate. | गुप्ता जी मैगी बरा वाला पच्चास पेटी चार सा अतारा रेट | 50, 418 | 50, 418.0 | ✗ SKU-MAG-04 | hold_and_claim ₹392.00 | needs_answer (match, ordered) | asked | asked | asked |
| T05 | Gupta ji, Kurkure chaudah carton, chaar sau chaalis rate. | गुप्ता जी कुरकुरे 16 कार्टान 444 रेट | 14, 440 | 16, 444 | ✓ | pay | needs_answer (voice_rate) | asked | right | asked |
| T06 | Gupta ji, Kurkure chaalis carton, chaar sau chaalis rate. | गुप्ता जी कुरकुरे 40 कर्टन 440 रिष्ट | 40, 440 | 40, 440 | ✓ | hold_and_claim ₹448.00 | needs_answer (voice_rate) | asked | right | right |
| T07 | Gupta ji, Lux sabun solah peti, saat sau bees rate. | कुपताजी लक्स सबून सौला पिटी साथ सा वीस रेट | 16, 720 | 16.0, 720 | ✓ | pay | pay | right | right | right |
| T08 | Gupta ji, Lux sabun saath peti, saat sau bees rate. | गुपताजी लक्स सबुन साथ पेटी साथ सा वीश रेट | 60, 720 | None, 20 | ✓ | hold_and_claim ₹1,416.00 | needs_answer (deal_rate, voice_rate) | asked | right | asked |
| T09 | Gupta ji, Wheel powder ten peti, eight sixty rate. | गुपताजी वील पाउडर 1050 860 रेट | 10, 860 | None, 860 | ✓ | pay | pay | right | right | right |
| T10 | Gupta ji, Colgate do sau gram pachpan peti, terah sau pachaas rate. | गुपता जी कोल्गेट 200 ग्राम 55 पेटी 1350 रेट | 55, 1350 | 55, 1350 | ✓ | hold_and_claim ₹1,947.00 | needs_answer (voice_rate) | asked | right | right |
| T11 | Mehta ji, Saffola Gold ek litre nau peti, unnees sau nabbe rate. | मेता जी सफोला गोल्ड एक लीटर नाव पेटी निस सा नबेरेट | 9, 1990 | 9, 1998 | ✓ | pay | needs_answer (deal_rate, voice_rate) | asked | right | asked |
| T12 | Mehta ji, Fortune tel pandrah litre wala barah tin, ikkees sau nabbe rate. | मेता जी फाचियोन तेल 15 लिटर वाला बारा टिन इकी सा नब्बी रेट | 12, 2190 | 12.0, 290 | ✓ | hold_and_claim ₹504.00 | needs_answer (deal_rate, voice_rate) | asked | right | asked |

## Set E (voice, 12 notes)

| id | said (script) | heard (speech-to-text) | expected qty, rate | read qty, rate | item | expected | real | outcome | owner types rate | one earlier bill |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E12 | Khan bhai, cheeni pachaas kilo wali das bori, rate do hazaar pachaas. | कान बाई चीनी पच्छास किलो वाली दस बोरी रेट दो हजार पच्छास | 10, 2050 | 10, 2050 | ✓ | hold_and_claim ₹525.00 | hold_and_claim ₹525.00 | right | right | right |
| E06 | Gupta ji, Vim bar pandrah peti, rate chhah sau pachpan. | गुप्ताजी विम्बार फैन्ट्रा पेटी रे चा सा पच्चपन्द | 15, 655 | None, 55 | ✓ | pay | needs_answer (match, voice_rate) | asked | asked | asked |
| E01 | Gupta ji, rate saat sau pachaas, Tata Tea Gold teen peti bhejo. | गुपता जी रेट साथ साथ पचास टाटा टी गोल्ड तीन पेटी बेजो | 3, 750 | 3, 150 | ✓ | hold_and_claim ₹31.50 | needs_answer (deal_rate, voice_rate) | asked | right | asked |
| E02 | Gupta ji, Rin powder pachees peti, nau sau assi wala rate. | कुप्ताजी रिन पावडर पच्छीश पेटी ना सा असी वाल रेट | 25, 980 | 25, 50 | ✓ | pay | needs_answer (deal_rate, voice_rate) | asked | right | asked |
| E08 | Gupta ji, Lay's chips bees carton, paanch sau das rate. | गुपता जी लेस चिप्स पीस का टन पांच सा दस रेट | 20, 510 | None, 510.0 | ✓ | pay | pay | right | right | right |
| E05 | Gupta ji, Good Day kaju chaalis carton, teen sau saath rate. | गुप्ता जी गुड़े कजू चालीस कार्टूं टीन सा साथ रेट | 40, 360 | 40, 37 | ✓ | hold_and_claim ₹566.40 | needs_answer (match, deal_rate, voice_rate) | asked | asked | asked |
| E11 | Agrawal ji, Surf Excel ek kilo bees peti, rate gyarah sau nabbe. | अगर्वाल जी सर्फेक्सल एक किलो बीस पेटी रेट गयरा सा नब्बे | 20, 1190 | 20, 1190.0 | ✓ | pay | pay | right | right | right |
| E03 | Gupta ji, Dettol sabun chhah peti, rate aath sau tees. | गुपता जी टेट्टाल साबुन चा पेटी रेट आत सा तीस | 6, 830 | 6.0, 830.0 | ✓ | hold_and_claim ₹141.60 | needs_answer (voice_rate) | asked | right | right |
| E04 | Gupta ji, Bournvita aath peti bhej dena, rate solah sau bees. | गुप्ताजी बोन वीटा हाथ पेटी बेच देना रेट 1620 | 8, 1620 | None, 1620 | ✓ | pay | pay | right | right | right |
| E07 | Gupta ji, Nescafe do peti, rate tees sau chaalis. | गुप्ता जी निस्केफ दो पेटी रेट तीस सो चॉलीश | 2, 3040 | 2, 3040.0 | ✓ | hold_and_claim ₹236.00 | needs_answer (voice_rate) | asked | right | right |
| E10 | Gupta ji, Maggi barah wala tees peti, chaar sau baais rate. | गुप्ता जी, मैगी, बारा, वाला, तीस, पेटी, चार, सा, बाइस, रेट | 30, 422 | 30, 422.0 | ✓ | hold_and_claim ₹100.80 | needs_answer (voice_rate) | asked | right | right |
| E09 | Mehta ji, Dhara sarson tel nau peti, rate unnees sau pachaas. | मेता जी दारा सार्शन तिल ना पेटी रेट उनिस सा पचास | 9, 1950 | None, 1950 | ✓ | hold_and_claim ₹378.00 | needs_answer (voice_rate) | asked | right | right |

## Set F (voice, 12 notes)

| id | said (script) | heard (speech-to-text) | expected qty, rate | read qty, rate | item | expected | real | outcome | owner types rate | one earlier bill |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| F01 | Gupta ji, Wagh Bakri chai paanch peti bhejo, rate teis sau chaalis. | गुपता जी वाक बक्री चाई पांच पेती बेजो एट तीस सा चालीश | 5, 2340 | 5, 140 | ✓ | pay | needs_answer (voice_rate) | asked | right | asked |
| F02 | Agrawal ji, rate chaudah sau assi, Pepsodent barah peti. | आगर्वाल जी रेट चौदा साहसी एपसेडन्ट बारा पेटी | 12, 1480 | 12.0, 14.0 | ✓ | hold_and_claim ₹566.40 | needs_answer (voice_rate) | asked | right | asked |
| F03 | Gupta ji, Parachute nariyal tel athaarah peti, rate barah sau saath. | गुप्ताजी पाराचूट नारियल तेल अतारा बेटी रेट बरा साथ | 18, 1260 | 18.0, 12.0 | ✓ | pay | needs_answer (voice_rate) | asked | right | asked |
| F04 | Gupta ji, Clinic Plus chaalis ladi, chhiyanve wala rate. | गुपता जी क्लिनेक वेस्फ 40 लडी चीया ये अलारेट | 40, 96 | 40, None | ✓ | hold_and_claim ₹141.60 | needs_answer (deal_rate) | asked | right | asked |
| F05 | Agrawal ji, Horlicks saat peti, rate atthais sau sattar. | अगर्वाल जी हार्लिक्स साथ पेट्टी रेट अताइस साथ सटार | 7, 2870 | None, 28.0 | ✓ | pay | needs_answer (voice_rate) | asked | right | asked |
| F06 | Gupta ji, Yippee noodles barah wala pachees peti, rate teen sau painsath. | लूपता जी इपी नूडल्स बारा वाला पच्ची स्पेटी रेट तीन साव पैन साथ | 25, 365 | None, 300.75 | ✓ | hold_and_claim ₹196.00 | needs_answer (voice_rate) | asked | right | asked |
| F07 | Jain ji, Monaco biscuit tees carton, chaar sau paintaalis rate. | जेन जी मोनाको बिस्केट थीज कार्टान चार सा पैंतली सेट | 30, 445 | 400, None | ✓ | pay | needs_answer (deal_qty, deal_rate) | asked | asked | asked |
| F08 | Gupta ji, toor dal solah peti, rate satrah sau bees. | गुपनर जी तूर डाल 16 पिटी रेट 17 साथ बी | 16, 1720 | 16, 17 | ✓ | hold_and_claim ₹640.00 | needs_answer (voice_rate) | asked | right | asked |
| F09 | Mehta ji, Safola Gold gyarah peti, rate bees sau saath. | मेता जी सफ़ोलो गोल गयरा पेटी रेट बीच साव सौट | 11, 2060 | 11.0, 2016.0 | ✓ | pay | needs_answer (voice_rate) | asked | right | asked |
| F10 | Agrawal ji, Lifebuoy sabun chaudah peti, chhah sau chaalis rate. | अगर्वाल जी, लाइफ बाई, सबून, चौदा, पेटी, चा, सा, चालीस रेट | 14, 640 | 14, 640.0 | ✓ | hold_and_claim ₹247.80 | needs_answer (voice_rate) | asked | right | right |
| F11 | Mehta ji, rate tirsath sau pachaas, Amul ghee teen peti. | मैता जी रेट तुरुष्षात सा पच्चास हमुलगी तीन पेट | 3, 6350 | 3, 3750 | ✗ SKU-RLB-1K | pay | needs_answer (ordered) | asked | asked | asked |
| F12 | Gupta ji, Colgate nau peti, rate gyarah sau pachaas. | गुक्ता जी कोल्गेट ना प्रेटी रेट गयरा सा बच्छा | 9, 1150 | 9, 1100.0 | ✓ | hold_and_claim ₹424.80 | needs_answer (voice_rate) | asked | right | asked |
