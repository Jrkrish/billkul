# Connect Billkul to real WhatsApp

Billkul uses Meta's **WhatsApp Cloud API** with Meta's free **test number**. Phones play the roles:
- **Supplier phone** (e.g. Gupta Traders): sends the deal voice note and the bill PDF, answers Billkul's questions.
- **Owner phone** (optional): forwards the challan photo, gets "bill checked" alerts. Without it, the owner uses the approval screen only.

Only numbers you add as recipients in Meta's dashboard can receive messages from the test number.

## 1. Meta app (done by the account owner)
1. Go to developers.facebook.com, log in, **My Apps → Create app**, choose the WhatsApp / "connect with customers" use case, and accept Meta's terms.
2. In the app: **WhatsApp → API Setup**. Note the **Phone number ID** of the test number.
3. Under **To**, add each phone that will take part and confirm it with the code Meta sends.
4. **Token:** the temporary token on that page expires quickly. For a week of work, create a permanent one: business.facebook.com → Business settings → **System users** → add an admin system user → assign the app and the WhatsApp account → **Generate token** with `whatsapp_business_messaging` and `whatsapp_business_management`.
5. **App secret:** App settings → Basic → App secret. Billkul uses it to check that every webhook call really comes from Meta.

## 2. Settings
Copy `whatsapp.env.example` to `whatsapp.env` and fill it in. `WA_VERIFY_TOKEN` is any random string you choose. `WA_CONTACTS` maps each phone (digits with country code) to a supplier id from `data/seed/suppliers.csv` or to `owner`. `whatsapp.env` is in `.gitignore`.

## 3. Run and expose only the webhook
```
uv run python -m billkul.server
```
This starts the approval screen on 127.0.0.1:8765 and the webhook on 127.0.0.1:8766. Expose **only 8766** with a tunnel, for example:
```
cloudflared tunnel --url http://127.0.0.1:8766
```
A quick tunnel gets a new https address each time it starts; update the callback URL when it changes.

## 4. Point Meta at the webhook
App → **WhatsApp → Configuration → Webhook**: callback URL `https://<tunnel address>/webhook`, verify token = your `WA_VERIFY_TOKEN`, **Verify and save**. Then subscribe to the **messages** field.

## 5. Try it
From the supplier phone, send a voice note with the deal. Billkul answers in Hindi with what it still needs. Send the challan photo (from either phone) and the bill PDF. The bill appears on the approval screen; if the rate is unclear, the supplier gets the question in Hindi and can answer by text or voice.

## Rules Billkul keeps
- Every outgoing message is checked by Qwen3Guard first; a message that fails is not sent.
- A question to the supplier commits no money, so it goes out at once. A message about paying or holding money goes out only after a person presses **Approve**.
- Free-form messages work inside the 24-hour window after the other person last wrote, which is how this flow runs: the supplier writes first.
- Phone numbers and tokens stay in `whatsapp.env`; webhook calls without Meta's signature are refused.

## Twilio WhatsApp Sandbox (alternative while a Meta account is under review)
Set `WA_PROVIDER=twilio` in `whatsapp.env`. The case logic, receipts, questions and approval are the same.
1. Create a Twilio account at twilio.com (free trial). In the console, copy **Account SID** and **Auth Token** into `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN`.
2. Open **Messaging → Try it out → Send a WhatsApp message**. From each phone that takes part, send the `join <code>` message shown there to the sandbox number. A join lasts **3 days**; join again before a demo.
3. Start Billkul and the tunnel. Put the tunnel's https address in `WA_PUBLIC_URL` (Twilio signs that exact address; Billkul checks the `X-Twilio-Signature` on every call).
4. In **Sandbox settings**, set "When a message comes in" to `https://<tunnel address>/webhook`, method POST, and save.
5. Free-form replies work for 24 hours after the phone's last message, which is how this flow runs.
