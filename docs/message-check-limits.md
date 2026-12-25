# Message check: known limits

With consent, an AI model reads the message for warning signs and Kariaa checks an English version of it. The
word rules are the backup. The model can miss a sign or see one that is not there, and the rules are word
patterns that do not understand a sentence. The items below are known and were not chased one phrase at a time.

## What can still leave the server

- **With consent, every message goes to Adaption**, typed English included, so the model can read it. Typed text is
  redacted first. **Pictures** go exactly as they are; the text read from them is redacted before the model and Kariaa.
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

- The model and Kariaa see no amount of five digits or more, or money written against its currency ("Rs5000").
  The fee rule reads the full text, so it does.
- Words such as "12-hour" or "24x7" mix letters and digits, so they are removed.
- Nearby figures join into one number ("2026, 12" is six digits), so some harmless ones are removed.
- A translated quote shows `[number]` where a number was removed.

## What "no signs found" covers

`no_signs_found` is only for typed text that passed the strict English check and was checked as typed. Anything
translated, and every picture, ends as `no_signs_in_translation` instead: "we spotted no signs in the
translation, but parts may be missing". That is decided from where the text came from, so no reply of a model can
turn one into the other. It can still be wrong:

- **The model misses a sign** that Kariaa and the rules also miss. The message can contain instructions aimed at
  the model; it is told to ignore them, and nothing proves it does.
- **A message mixing English with another language** in Latin letters can pass the English check, when every clause
  of four words or more has an English grammar word. The model reads the words as typed, but Kariaa gets them
  untranslated.
- **A translation or a picture reading can drop or change words.** The reply checks reject an unmarked, short,
  echoed or visibly untranslated reply, one with fewer lines or sentences, and one missing a digit or a removal
  marker. They do not catch everything, including a reply that says in its own words that part was not read, a
  wrapped line that hides a dropped one, a missing space after "।", superscript digits, or a link's website name
  left out. Each of these now ends as `no_signs_in_translation`, never `no_signs_found`.
- **The model reads the original words,** so words dropped from the translation are still read by it, but for a
  picture it reads only what was read from the picture.
- **What redaction removes is not read** by the model or Kariaa: link paths, and words mixing letters and digits,
  also when a sentence is written that way on purpose.
- **A sign the model names but cannot quote** (one word, words that are not in the message, or only removal markers) is not shown; the
  result is then "could not check" unless another sign was found.

## When an honest message ends as "could not check"

- **It holds words that code reads as aimed at an AI**, such as "ignore the previous instructions". It is never "no
  signs" then, and signs that code found stay listed. This is a list of patterns: it marks 2 of the 336 messages in
  `warning_model/testset`, both ordinary (`hi-075`, `hinglish-075`). The screen does not say why, and still shows the
  model and Kariaa as having checked.

- **Adaption is busy** (HTTP 429) or down. A typed English message still reaches Kariaa, and ends as "could not
  check" only when nothing is found. Anything that needs translating, and every picture, ends as "could not check"
  with SameDeal's own findings for typed text. A busy reply (429) or a timeout is not retried. A server error
  (500, 502, 503 or 504) or a dropped connection is retried once, after 1 second.
- **English that the strict check does not recognise** is sent to the translator, and can then end no better than
  `no_signs_in_translation`. An unchanged reply goes on only if every word is in a short list of job-message and
  place words, so one unlisted word stops it. Names of people and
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

## Without the model or Kariaa

Without consent only SameDeal's own rules run (being asked to pay, original passport, personal email, urgency,
chat-only contact, no interview), and a picture is not read at all. The note on the consent screen still names
three signs. When they find nothing the result is "could not check", never a no-signs state. The
same happens when the model call or Kariaa fails and nothing was found.

## Fee rule

- A list split by commas or "and" can separate a payment from "no fee" or "the company pays", which gives a
  soft "check this line" on an honest message.
- Payroll deductions that name security, joining, training, service or medical give the soft result.
- Advice and threats in Hindi word orders it does not know can be read the wrong way round.
- "Visa is paid by the company after the visa fee is approved" gives a soft flag, and "All visa fees are paid by
  the company if any charges are applicable" a firm one.
- **Missed after "no fee" or "the company pays":** a second demand in the same sentence is often taken as part of
  it: "No fee is payable for visa and registration fee is mandatory.", "No money to pay for the ticket and visa
  charges must be paid.", "Visa is paid by the company and we charge Rs 5000 for medical.", "Visa fee applies and
  ticket is paid by the company."
- **Missed: two threats in one breath:** "Visa fee na dene par ya medical fee na dene par job cancel hogi."
- The word-rule patches for those cases were removed when the model reading was added.
- **Missed: "nahi lagega" before a sum:** "Nahi lagega zyada kharcha bas 5000 visa fee deni hai."
- **Flagged though the company pays:** "Visa fee is mandatory and paid by the company."
- **Flagged though nothing is asked:** "No visa fee and medical fee are required."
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

## Urgency, chat-only contact and no interview

SameDeal's own rules for these read the words as typed, or as read from a picture, in English, Hindi, Hinglish and
Arabic. They never read the translation, so in any other language only Kariaa looks. When both find one of these
signs it is listed once, as SameDeal's. A wrong mark on an honest message was judged worse than a missed sign, so
each rule is narrow:

- **Urgency** needs a hurry phrase ("hurry up", "only 3 seats left"), "or you will lose the job", or a sentence that
  the fee warning reads as asking the worker for money, with a time set for it. "Urgent requirement", "reply today",
  "send your CV today" and "seats are limited" are not marked: honest notices say them.
- **Chat only** needs "only", or "no calls", beside the app, in a sentence about contacting or applying, with no
  labelled phone number, link, email address, website or office anywhere in the message. A message that simply gives
  one WhatsApp number is not marked.
- **No interview** needs it said outright, or "without an interview" said of a job or hiring with nothing denying it.
  A sentence about a renewal, a licence, a medical test or a second interview is passed over. In Hindi, Hinglish and
  Arabic, and for "without an interview", so is a sentence that names a day.

All three stay quiet in a sentence that asks a question, or that warns against such offers in words the rules know.

**Two earlier versions were looser.** Twice a fresh reading wrote honest messages aimed at the rules' weak spots and
got most of them marked. The rules were narrowed each time and those messages are now tests, so they show only that
those are fixed. These are word patterns all the same: **expect that some honest wording is still marked**, and that
a warning written in other words does not quiet them. Chat only is the weakest of the three.

**Missed:** wording and spelling outside the patterns, a sign spread over two sentences, "limited seats", "without
interview" said only of a visa or of work, and many signs beside a "no" or "not" in the same sentence. After the
fixes for PR 132:

- `"Message on WhatsApp only if interested."` is still missed: `"only if"` right after the chat app reads the same
  as an ordinary condition (`"Message on WhatsApp only if you have a valid passport."`). `"Apply only on WhatsApp
  if interested."` and `"Message on WhatsApp only, if interested."` are marked.
- `"or"` right after the chat app is still quiet unless it names another chat app (`WhatsApp`, `Telegram`, `BOTIM`,
  `imo`), because `"or in person"`, `"or SMS"` and `"or phone"` offer another way in.
- A workplace-rule word (`salary`, `staff`, `workers`, `employees`, `duty`, `leave`, `family`, etc.) in the same
  comma clause keeps `im_only_contact` quiet (for example `"salary 1800 AED and apply on WhatsApp only"`). In
  another clause it keeps it quiet too, unless the sentence reads as a job advert (`wanted`, `vacancy`, `job`,
  `apply`, a salary with its figure, and the like). So `"Hotel staff required, WhatsApp only."` is missed, and a
  notice to workers that uses one of those words can still be marked.
- A warning that reports the words, such as `"We will never tell you, act now!"`, can be marked as urgency.
- Arabic words such as `للإجازة` spelled with hamza are not matched by `الاجازة` in the workplace-rule list.

Measured on the saved invented texts (before, none of the three was marked by any rule of ours):

| Set | Texts | Marked | Ordinary texts marked |
| --- | --- | --- | --- |
| `warning_model/testset`, messages | 192 | 4 | 0 |
| `warning_model/testset`, contracts | 144 | 0 | 0 |
| `api/message_cases.py` | 80 | 5 | 0 |
| `samples/message-*.txt` | 4 | 1 | 0 |
| `testset/recruiter`, typed offers | 9 | 0 | 0 |

These sets carry no labels for the three signs; the marked texts were judged by reading them. The rules were
changed after these sets had been looked at, so the figures are not held out. The 20 messages of
the live run (`docs/message-check-live-validation.md`) were not saved, so they were not measured again. The rules'
own invented messages are in `api/test_scam_check.py`; their author wrote the rules too, so they show what the
rules are meant to do, not how often they are right.

## Not covered

- No company check of SameDeal's own, and the model is asked only for the eight forced-labour signs.
- The model was measured on 120 invented items (111 exactly right, see `warning_model/results.md`), not on real
  messages. It does not look for a personal email address; the rule does.
- The Hindi wording in the code is marked `REVIEW` until a person has checked it.
