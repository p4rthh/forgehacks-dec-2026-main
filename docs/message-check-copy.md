# Recruiter message check wording

Use these strings when the recruiter-message check screen is designed.

## Before sending

**Check this message for warning signs?** If you agree, SameDeal sends your message to two outside services.

- **Adaption** runs the AI models. It receives a picture exactly as it is, with nothing removed, to read it and put it into English. It receives every typed message, with the items below removed, to look for warning signs and, if we cannot tell it is English (for example Hindi or Hinglish), to put it into English.
- **Kariaa** receives the English words to look for warning signs.

Before any typed words are sent, we remove email addresses, everything in a link except the website name, every number of five digits or more, and codes that mix letters and digits. That includes pay and fee amounts: Kariaa sees words such as "fee" but not the figure.

Names, addresses and other personal details may remain in what is sent.

Buttons: **Send and check my message** / **Check only with SameDeal rules (nothing is sent)**

Note under the second button: SameDeal's own rules look only for six signs: being asked to pay, your original passport being asked for, a personal email address, being rushed, a chat app being the only contact given, and a job offered without an interview. For a picture, nothing is read unless you agree, so these rules find nothing.

## Result headings

- `signs_found`: **Things to check in this message**
- `no_signs_found`: **No signs found in this message**
- `no_signs_in_translation`: **We spotted no signs in the translation, but parts may be missing**
- `could_not_check`: **We could not check this message fully**

## Under every result

- Always show `privacy_notice`: **Removing phone numbers, emails and ID numbers does not remove names or every personal detail. Names may remain in text sent to Adaption and Kariaa. A picture is sent to Adaption as it is.**
- For an empty result, always show `no_signs_notice`. It is **No signs found does not mean this job is genuine or safe.**, or for `no_signs_in_translation` **We spotted no signs in the translation, but parts may be missing. No signs found does not mean this job is genuine or safe.**
- When `consent_given` is true and `model_status` is `could_not_check`, add: **This check was only partial: our AI model could not check this message.**
- When `kariaa_status` is `not_sent`, add: **Only SameDeal's own rules ran. Nothing was checked by Kariaa.**
- When `kariaa_status` is `not_sent` and `consent_given` is true, also add: **Your message may already have been sent to Adaption to put it into English.**
- When `kariaa_status` is `could_not_check`, add: **Kariaa could not check this message, so this is not a complete check. SameDeal's own rules are below.**

## Each warning

- Say **SameDeal found this sign** or **Kariaa found this sign**, by `origin`.
- Show `quote` as written. For `english_translation`, label it **From the English translation**. A translated line shows `[number]` where a number was removed. For a picture, `original_message` means the words read from it.
- For `no_line`, show no quote. Say **This sign is about something missing from the message.**
- When `kind` is `missing_information`, show it under its own heading, **Not in this message**, not with the warning signs. A result can be `no_signs_found` and still list one.
- Never call a recruiter or a job a scam. Describe the sign.

| `code` | Suggested wording |
| --- | --- |
| `original_passport_demand` | Someone asks to take or keep your passport. |
| `passport_line_to_check` | Check this line about your passport. |
| `upfront_fee_demand` | You are asked to pay money. |
| `fee_line_to_check` | Check this line about a payment. |
| `personal_email_address` | The message uses a personal email address. |
| `debt_bondage` | You may have to pay money or repay a debt. |
| `retention_of_identity_documents` | Someone else may keep your passport or ID. |
| `withholding_of_wages` | Some of your pay may be held back or cut. |
| `excessive_overtime` | The hours or days off look very heavy. |
| `restriction_of_movement` | You may not be free to go out or go home. |
| `isolation` | You may be cut off from your family or other people. |
| `intimidation_and_threats` | The message threatens you. |
| `deception` | The real job or terms may differ from what is shown. |
| `upfront_fee` | You are asked to pay money first. |
| `urgency_pressure` | You are being rushed. |
| `no_company_named` | No company name or website was found. |
| `im_only_contact` | The only contact given is a chat app. |
| `hiring_without_interview` | A job is offered without an interview. |
| any other | Kariaa noted a warning sign here. |
