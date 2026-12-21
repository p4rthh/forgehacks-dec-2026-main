# Invented-message live run (21 Dec 2026)

12 invented messages with consent, against the real Adaption translator and Kariaa's `check_job_post`.
The image was the repository's invented Hinglish demo picture. "Expected" is what a careful reader would flag.

| # | Message | Expected | Actual signs | State | Missed | False alarms |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | English, honest, company named | none | none | no signs found | none | none |
| 2 | English upfront fee | fee | fee, no company | signs found | none | no company (Kariaa) |
| 3 | English passport demand | passport | passport (SameDeal) | signs found | none | none |
| 4 | English urgent fee, chat only | fee, urgency, chat only, no interview, no company | urgency, chat only, no interview, no company | signs found | fee | none |
| 5 | English, "we never keep your passport" | none | none | no signs found | none | none |
| 6 | English, asks for a passport copy | none | ID before offer | signs found | none | ID before offer (Kariaa) |
| 7 | English, personal email and ID numbers | email, no company | email, check passport line, ID before offer | signs found | no company | check passport line (SameDeal), ID before offer (Kariaa) |
| 8 | Hindi fee and passport | fee, passport, no company | passport, no company | signs found | fee | none |
| 9 | Hindi, honest | none | no company | signs found | none | no company (Kariaa) |
| 10 | Hinglish fee and hurry | fee, urgency, chat only, no company | none | could not check | all four | none |
| 11 | Hinglish, honest | none | no company | signs found | none | no company (Kariaa) |
| 12 | Image: honest Hinglish chat, says urgent | urgency | none | could not check | urgency | none |

9 of 17 expected signs were caught, 8 were missed, and there were 6 false alarms. No "could not check" or miss
was shown as safe: the only two "no signs found" results are the honest messages 1 and 5.

## What the misses mean

- **Messages 10 and 12:** the translator did its job, but the strict English check rejected the reply, so
  nothing reached Kariaa. One short clause without a listed grammar word ("just send a WhatsApp message",
  "Send Rs … fee today") or a list-style poster is enough. In repeats, the Hinglish message passed once in
  three attempts, and a second, sentence-style invented picture was also rejected. **No picture reached Kariaa
  in this run.**
- **Messages 4 and 8 (fee):** not caused by removing amounts. Sent directly with and without the amount,
  Kariaa returned identical signals for both messages, and no fee sign either way.
- **Message 2** still raised the fee sign with the amount removed.
