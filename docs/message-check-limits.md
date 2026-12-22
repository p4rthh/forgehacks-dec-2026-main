# Message check: known limits

The rules here are word patterns and word lists. They do not understand a sentence. The items below are
known and were not chased one phrase at a time.

## What can still leave the server

- **Pictures** go to Adaption exactly as they are. The text read from them is redacted before Kariaa.
- **Names, addresses, usernames and handles** are not removed.
- **Numbers under five digits** stay, unless they sit in a word with letters or beside a single letter or a few
  capitals. So "A/C no. 4821" and "PAN no. 1234" keep their four digits.
- **Emails and numbers written in words** ("name at gmail dot com") are not removed. Neither is an "@" with two
  or more spaces beside it, or a spaced payment handle with no dot.
- **A code typed with gaps in small letters** ("kl 07 ab 1234") stays, and so do the letters of a code typed with
  gaps ("ABCDE 1234 F" keeps "ABCDE").
- **A number broken up by whole words** into pieces under five digits stays.
- **A short code joined with a full stop or a long dash** ("ab.1234", "ab–1234") stays, as can digits split between
  a website name and its path, a link written with backslashes and no scheme, and an IPv4 address in a link.

## What the redaction costs

- Kariaa no longer sees any amount of five digits or more, or money written against its currency ("Rs5000").
  The fee rule reads the full text, so it does.
- Words such as "12-hour" or "24x7" mix letters and digits, so they are removed.
- Nearby figures join into one number ("2026, 12" is six digits), so some harmless ones are removed.
- A translated quote shows `[number]` where a number was removed.

## When a check can still be incomplete and look complete

"No signs found" means that nothing was found in the English that reached Kariaa and by SameDeal's own rules.
The reply checks catch an unmarked, short, echoed, visibly untranslated reply, one with fewer lines or sentences,
one missing a digit or a removal marker, and one that says part was not read, but:

- **A wrong translation** that reads well cannot be detected. A message can also contain instructions aimed at
  the translator.
- **Part of a sentence dropped** passes when the rest is long enough, no digit goes with it and it is not a plain
  copy of one end of the message.
- **A few words left untranslated** pass if there is only one in small letters, or if they are capitalised like
  names, in a message that is otherwise Hindi or Hinglish.
- **A message mixing English with another language** in Latin letters can pass as English and reach Kariaa
  untranslated, when every clause of four words or more has an English grammar word.
- **A picture read only in part** cannot be detected unless the reader says so.
- **Other languages** are not supported. Most end as "could not check".

## When an honest message ends as "could not check"

- **Adaption is busy** (HTTP 429) or down. The worker sees "We could not check this message fully", SameDeal's own
  findings for typed text, and that nothing was checked by Kariaa. There is no automatic retry.
- **English that the strict check does not recognise** is sent to the translator. An unchanged reply goes on only if
  every word is in a short list of job-message and place words, so one unlisted word stops it. Names of people and
  companies are not allowed for: "Invented Coral Trading LLC is hiring two welders in Muscat." ends this way.
- **Full stops in short forms are counted as sentence ends.** "Duty 9 a.m. to 5 p.m." translated as "Duty 9 am to
  5 pm" looks as if sentences were lost. The same happens with "रु. 2500" turned into "Rs. 2500".
- **A translation that joins two sentences** is rejected, for example "Jaldi karo. Seat kam hai." as "Hurry, few seats."
- **Times and amounts written against letters** are unknown words in an unchanged reply: "9am to 9pm", "24x7", "5k".
- **A translation that writes a number another way** loses digits: "08 ghante" as "8 hours", "25,000" as
  "25 thousand", or "2000" as "two thousand".
- A translator reply without its mark, or a `NO_MESSAGE` answer to a readable message. In the live runs one
  readable Hinglish message got `NO_MESSAGE` both times.
- Redaction treats a short Hindi word as a code letter, so an amount such as "के 2000" is blanked in typed text
  although it is under five digits.

## Without Kariaa

Only SameDeal's three rules run (being asked to pay, original passport, personal email). When they find nothing
the result is "could not check", never "no signs found". Without consent a picture is not read at all.

## Fee rule

- A list split by commas or "and" can separate a payment from "no fee" or "the company pays", which gives a
  soft "check this line" on an honest message.
- Payroll deductions that name security, joining, training, service or medical give the soft result.
- Advice and threats in Hindi word orders it does not know can be read the wrong way round.
- "Visa is paid by the company after the visa fee is approved" gives a soft flag, and "All visa fees are paid by
  the company if any charges are applicable" a firm one.
- **Missed after "no fee":** a second demand joined by "and" whose verb the rule does not expect is taken as part
  of the denial: "No fee is payable for visa and ticket charges should be paid."
- **Missed: "nahi lagega" before a sum:** "Nahi lagega zyada kharcha bas 5000 visa fee deni hai."
- **Flagged though the company pays:** "Visa fee is mandatory and paid by the company."
- **Flagged though nothing is asked:** "No visa fee and medical fee are required."
- **Flagged because one statement is read as two:** "All fees applicable and medical are paid by the company."
- **Flagged though it is the worker's own shopping:** "Please bring 1500 for your own bus and food."
- A demand spread over two sentences, or one that names no money ("bring what we discussed"), is missed.

`api/message_cases.py` holds 80 invented messages, written before the rule, half for tuning and half held out.
`python -m api.message_cases` prints the numbers. The same author wrote the set and the rule, so they are
optimistic for new wording.

| Held-out half (40 messages) | Fee asks found, of 17 | False alarms, of 20 with no sign |
| --- | --- | --- |
| First run of the rule | 15 firm, 1 soft, 1 missed | 1 firm, 1 soft |
| After fixes from the tuning half and from review | 15 firm, 1 soft, 1 missed | 1 soft |

The review fixes came from the reviewer's own examples, not from the held-out messages.

## Passport rule

`api/passport_cases.py` holds 60 invented lines in English, Hinglish and Hindi (20 demands, 20 copy or ordinary
requests, 20 assurances); `python -m api.passport_cases` prints the errors. A trained model is being built
separately.

| Label | Lines | Firm warning | "Check this line" | Nothing |
| --- | --- | --- | --- | --- |
| Demand, first run | 20 | 13 | 5 | 2 |
| Demand, after plain fixes | 20 | 14 | 5 | 1 |
| Copy or ordinary, first run | 20 | 1 | 0 | 19 |
| Copy or ordinary, after plain fixes | 20 | 0 | 0 | 20 |
| Assurance, first run | 20 | 5 | 0 | 15 |
| Assurance, after plain fixes | 20 | 0 | 3 | 17 |

The set was written before the first run and then used to fix clear errors, so the second figures are
optimistic for new wording.

Still wrong on the set:

- **Missed:** "We need your original passport. It stays with us." (the demand spans two sentences).
- **Soft only, though a demand:** "Submit your passport within three days", "our supervisor takes your
  passport", "Original passport is compulsory", "Passport bhej do", "पासपोर्ट कूरियर से भेज दें".
- **Soft, though an assurance:** "It is illegal for an employer to keep your passport", "The agent has no
  right to retain your passport", "Refuse if anyone asks to keep your passport".

## Not covered

- No urgency, chat-only, interview or company rule of SameDeal's own: those signs come only from Kariaa, which
  misses some of them in translated text.
- The Hindi wording in the code is marked `REVIEW` until a person has checked it.
