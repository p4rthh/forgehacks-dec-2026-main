# Recruiter message check wording

Use these strings when the recruiter-message check screen is designed.

## Before sending

**Check this message for warning signs?** If you agree, SameDeal sends your message to two outside services.

- **Adaption** receives a picture exactly as it is, with nothing removed. It also receives a typed message that we cannot tell is English (for example Hindi or Hinglish), to put it into English.
- **Kariaa** receives the English words to look for warning signs.

Before any typed words are sent, we remove phone numbers, email addresses, passport, Aadhaar, visa and other ID numbers, any other long number, and everything in a link except the website name. Pay and fee amounts stay where we can tell that is what they are; some may be removed too.

Names, addresses and other personal details may remain in what is sent.

Buttons: **Send and check my message** / **Check only with SameDeal rules (nothing is sent)**

Note under the second button: SameDeal's own rules look only for two signs: someone asking to hold your original passport, and a personal email address.

## Result headings

- `signs_found`: **Signs found in this message**
- `no_signs_found`: **No signs found in this message**
- `could_not_check`: **We could not check this message fully**

## Under every result

- Always show `privacy_notice`: **Removing phone numbers, emails and ID numbers does not remove names or every personal detail. Names may remain in text sent to Kariaa. A picture is sent to Adaption as it is.**
- For an empty result, always show `no_signs_notice`: **No signs found does not mean this job is genuine or safe.**
- When `kariaa_status` is `not_sent`, add: **Only SameDeal's own rules ran. Nothing was checked by Kariaa.** (`not_sent` also covers a failed translation, where the message may already have reached Adaption.)
- When `kariaa_status` is `could_not_check`, add: **Kariaa could not check this message, so this is not a complete check. SameDeal's own rules are below.**

## Each warning

- Say **SameDeal found this sign** or **Kariaa found this sign**, by `origin`.
- Show `quote` as written. For `english_translation`, label it **From the English translation**.
- For `no_line`, show no quote. Say **This sign is about something missing from the message.**
- Never call a recruiter or a job a scam. Describe the sign.

| `code` | Suggested wording |
| --- | --- |
| `original_passport_demand` | Someone asks to take or keep your passport. |
| `personal_email_address` | The message uses a personal email address. |
| `upfront_fee` | You are asked to pay money first. |
| `urgency_pressure` | You are being rushed. |
| `no_company_named` | No company name or website was found. |
| `im_only_contact` | The only contact given is a chat app. |
| `hiring_without_interview` | A job is offered without an interview. |
| any other | Kariaa noted a warning sign here. |
