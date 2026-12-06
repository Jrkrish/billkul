# Messages after WhatsApp's 24-hour window

WhatsApp lets a business send free text only within 24 hours of the person's last message. After that, only an approved template can be sent. Meta refuses the send with error 131047, and Twilio refuses it with 63016. The refusal can come back at once or later, in a delivery report.

Two Billkul messages can arrive late:

- the money message to the supplier after you approve;
- the notifications to you, the owner.

When one is refused, or Billkul's own log shows the 24 hours are over, Billkul does three things:

1. It sends one short approved template that says a message is waiting.
2. It keeps the full message (Hindi or Tamil, then English) in a queue.
3. It sends the queued message as soon as that person writes again, before handling what they wrote.

With no template set up, nothing is sent. The approval screen then says that the message waits until the person writes again.

## Templates to create in WhatsApp Manager

Create both templates with:

- **Category:** Utility.
- **Variables:** positional (`{{1}}`, `{{2}}`, `{{3}}`).
- **Content:** no offers or promotion. A utility template that mixes in promotion is treated as marketing.

### 1. `billkul_bill_update`: to the supplier

The parameters are filled by code:

| Variable | Value | Example |
| --- | --- | --- |
| `{{1}}` | bill number | GT/2026/1051 |
| `{{2}}` | amount to pay | Rs 2,550 |
| `{{3}}` | amount held | Rs 100 |

**English (`en`):**

> Hello, this is about bill {{1}}. Our payment decision is ready: {{2}} will be paid and {{3}} is held. Please reply to this message to receive the full details.

**Hindi (`hi`):** this is a draft. Have a fluent Hindi speaker check it before you submit.

> नमस्ते, यह बिल {{1}} के बारे में है। हमारा भुगतान फ़ैसला तैयार है: {{2}} का भुगतान होगा और {{3}} रोका गया है। पूरी जानकारी पाने के लिए कृपया इस संदेश का जवाब दें।

**Tamil (`ta`):** to be written and checked by a Tamil speaker. It must say the same thing as the English text.

### 2. `billkul_owner_update`: to the owner (English)

| Variable | Value | Example |
| --- | --- | --- |
| `{{1}}` | supplier name | Gupta Traders |
| `{{2}}` | bill number | GT/2026/1051 |
| `{{3}}` | status | hold Rs 100 / pay Rs 2,550 / question open |

> Billkul: bill {{2}} from {{1}} is checked: {{3}}. Please reply to this message to receive the details, then open the approval screen.

## Settings in `whatsapp.env`

These are names of approved templates, not secrets.

**Meta Cloud API:**

```
WA_TEMPLATE_BILL_UPDATE=billkul_bill_update        # one name for every language, or set it per language:
WA_TEMPLATE_BILL_UPDATE_HI=billkul_bill_update
WA_TEMPLATE_BILL_UPDATE_TA=billkul_bill_update
WA_TEMPLATE_BILL_UPDATE_EN=billkul_bill_update
WA_TEMPLATE_OWNER_UPDATE=billkul_owner_update
```

**One name for every language** (`WA_TEMPLATE_BILL_UPDATE`) works only if the template exists in every language your suppliers use. Otherwise Meta refuses the send. A Tamil supplier with no `ta` version gets nothing until they write, though the full message still waits in the queue. Until the Tamil version is approved, set only `WA_TEMPLATE_BILL_UPDATE_HI` and `_EN`.

**Twilio** (Content API template SIDs, which start with `HX`):

```
WA_TEMPLATE_BILL_UPDATE_SID_HI=HX...
WA_TEMPLATE_BILL_UPDATE_SID_TA=HX...
WA_TEMPLATE_BILL_UPDATE_SID_EN=HX...
WA_TEMPLATE_OWNER_UPDATE_SID=HX...
```

## Not yet checked live

- **Where 131047 arrives on this account.** Meta says a refusal comes back in the send response, in a delivery report, or both. Both paths are handled and tested offline.
- **How to check it:** once the test chat has been quiet for more than 24 hours, approve a bill and see which path fires.
- **Test number:** whether Meta approves custom templates on the test number is unknown.
- **Billkul's own estimate of the 24 hours** reads each supplier's messages from their bill logs. Every normal supplier message is logged there. In the developer's test-recording mode (`WA_CAPTURE_DIR`) they are not, so the estimate can be stale there. The refusal itself still triggers the template, and the queue still delivers.

## Sources

- Meta, Service messages ("When the window closes, you can only send pre-approved template messages"), updated 4 Nov 2026.
- Meta, WhatsApp error codes: 131047.
- Meta, Templates overview (positional and named parameters), template categorization (utility must be non-promotional), supported languages (`hi`, `ta`).
- Twilio, error 63016, and the Content API (`ContentSid`, `ContentVariables`).
