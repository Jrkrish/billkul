# Voice set D: real WhatsApp voice notes, one speaker

24 notes scored. Labels were hashed in eval/FROZEN.txt before recording. Speaker: the developer, not a fluent Hindi speaker.

| | before (2 Dec morning) | after (numbers read by code) | after + Whisper prompt |
| --- | --- | --- | --- |
| Quantity heard right | 11/24 | 11/24 | 8/24 |
| Rate heard right | 7/24 | 7/24 | 5/24 |
| Decided right, no question | 9/24 | 8/24 | 4/24 |
| Asked first (safe) | 7/24 | 10/24 | 15/24 |
| **Decided wrong without asking** | 8/24 | 6/24 | 5/24 |

Natural half / tricky half (decided wrong without asking): before 6/12 and 2/12, after 5/12 and 1/12, prompt 3/12 and 2/12

## Every note

| # | line | truth qty, rate | before | after | prompt | heard (plain) |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | N01 | 20, 415 | 4, 158 → asked | 4, 158 → asked | 20, 450 → asked | गुप्ताजी मैगी परा वाला बी स्पेटी बेच दीजिये चार सव पन्रा वाला रेट। |
| 2 | N02 | 5, 520 | 5, 570 → right | 5, 570 → asked | 5, 5 → silent_wrong | गुप्ता जी, टाटा टी गोल्ड, पांच पेटी बेजना, रेट पांच साव बीश |
| 3 | N03 | 12, 2150 | 1, 2150 → asked | None, 2150 → asked | None, 2150 → asked | मेता जी फाच्चून टिल पंडरा लिटर वारा बारा टिन रेट इक्कीस सा पचास |
| 4 | N04 | 15, 1180 | 12, 50 → asked | 12, 50 → asked | None, 80 → asked | अगर्वाल्जी सर्फेक्सल एक किलो पानरा पेटी गयारा सा असी कारेट |
| 5 | N05 | 30, 455 | 4, 55 → silent_wrong | 4, 55 → silent_wrong | None, 55 → asked | गुप्ताजी आशिर्वात हाटा दस किलो वाला टीस कटा चार सा पच्पान्रेट |
| 6 | N06 | 25, 438 | 408, None → asked | 408, None → asked | None, 48 → asked | गुप्ता जी पार्ले जी बड़ा पक्चीस कार्टून चार सा अटीस वाला रेट। |
| 7 | N07 | 10, 640 | 10, 644 → silent_wrong | 10, 644 → silent_wrong | 10, 40 → silent_wrong | गुप्ता जी लाइफ बाई सबून दस पेटी छा सो चालीस रेट |
| 8 | N08 | 6, 2050 | 4, 2050 → right | None, 2050 → right | None, 2050 → asked | कानबाई चीनी पच्चास किलो वाली चा बोरी दो हसार पच्चास रेट |
| 9 | N09 | 8, 480 | 1, 407 → silent_wrong | 1, 407 → asked | 1, 407 → asked | गुप्ताजी, रेड लेबल, चाई, एक किलो, आथ, पेटी, चार, सो, सी, रेट |
| 10 | N10 | 12, 1150 | 1, 50 → silent_wrong | 12.0, 50 → silent_wrong | None, 50 → silent_wrong | गुप्ता जी हल्दीराम भूजिया बरा कार्टूं गयरा सा पचास रेट |
| 11 | N11 | 4, 6200 | 4, 2700 → silent_wrong | 4, 2700 → silent_wrong | 4, 100 → asked | हित्ता जी हमुल गी एक लिटर चार पेटी रेट बाशाच सौ |
| 12 | N12 | 7, 1800 | 7, 800 → silent_wrong | 7, 800 → silent_wrong | None, None → asked | गुप्ता जी डाइरी मिल्क साथ कार्टून अत्तारा सा वालारेट |
| 13 | T01 | 10, 255 | 10, 255 → right | 10, 255 → right | 10, 255 → right | गुप्ताजी ताटा नमक दस बोरी 255 रेट्ट |
| 14 | T02 | 10, 255 | 10, 205 → asked | 10, 205 → asked | 10, 2550 → asked | गुप्ता जी ताटा नमक 10 बोरी 205 वला रेट |
| 15 | T03 | 15, 418 | 4, 20 → silent_wrong | 4, 20 → asked | 4, None → asked | गुप्ता जी मागी बरा वाला पंडरा पेटी चार सा अतारा रेट |
| 16 | T04 | 50, 418 | 50, 400 → asked | 50, 400 → asked | 50, 400 → asked | गुप्ता जी मैगी बरा वाला पच्चास पेटी चार सा अतारा रेट |
| 17 | T05 | 14, 440 | 16, 444 → right | 16, 444 → right | None, 444 → right | गुप्ता जी कुरकुरे 16 कार्टान 444 रेट |
| 18 | T06 | 40, 440 | 40, 440 → right | 40, 440 → right | 40, 440 → right | गुप्ता जी कुरकुरे 40 कर्टन 440 रिष्ट |
| 19 | T07 | 16, 720 | 20, 720 → right | None, 720 → right | None, 20 → silent_wrong | कुपताजी लक्स सबून सौला पिटी साथ सा वीस रेट |
| 20 | T08 | 60, 720 | 7, 20 → silent_wrong | None, 20 → silent_wrong | None, 20 → silent_wrong | गुपताजी लक्स सबुन साथ पेटी साथ सा वीश रेट |
| 21 | T09 | 10, 860 | None, 860 → right | None, 860 → right | None, 860 → right | गुपताजी वील पाउडर 1050 860 रेट |
| 22 | T10 | 55, 1350 | 55, 1350 → right | 55, 1350 → right | None, 130 → asked | गुपता जी कोल्गेट 200 ग्राम 55 पेटी 1350 रेट |
| 23 | T11 | 9, 1990 | 9, 1998 → right | 9, 1998 → right | None, 190 → asked | मेता जी सफोला गोल्ड एक लीटर नाव पेटी निस सा नबेरेट |
| 24 | T12 | 12, 2190 | 12, 290 → asked | None, 290 → asked | None, 287 → asked | मेता जी फाचियोन तेल 15 लिटर वाला बारा टिन इकी सा नब्बी रेट |
