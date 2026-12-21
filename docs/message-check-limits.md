# Message check: known limits

## What can still leave the server

- **Pictures** go to Adaption exactly as they are. Only the text read from them is redacted, before Kariaa.
- **Names, addresses, usernames and handles** are not removed.
- **Emails written in words** ("name at gmail dot com") and **numbers written in words** are not removed.
- **Numbers under five digits** stay, unless they sit in a word with letters or beside a single letter or a few capitals.
- **A code typed with gaps in small letters** ("kl 07 ab 1234") stays.
- **A number broken up by whole words** into pieces under five digits stays.
- **A short code joined with a full stop or a long dash** ("ab.1234", "ab–1234") stays, as can digits split between
  a website name and its path.

## What the redaction costs

- Kariaa no longer sees any amount of five digits or more, or money written against its currency ("Rs5000").
  It has to flag a fee from the words alone.
- Words such as "12-hour" or "24x7" mix letters and digits, so they are removed.
- Nearby figures join into one number ("2026, 12" is six digits), so some harmless ones are removed.
- A translated quote shows `[number]` where a number was removed.

## Language

- **Many good translations are rejected.** The strict English check also applies to the translator's reply,
  so a short clause without a listed grammar word, or a list-style poster, ends as "could not check". In the
  live run this stopped the Hinglish fee message and every picture (`message-check-live-validation.md`).
  A likely fix is to require grammar words per clause only of typed text, not of a marked translation; that
  changes what reaches Kariaa, so it needs its own review.
- Deciding what is already English uses a word list that wants two different English grammar words. Short or
  clipped English ("Dubai driver job. Urgent.")
  is sent to the translator, comes back unchanged, and ends as "could not check".
- A message mixing English with another language in Latin letters could pass as English if every clause
  has English grammar words. It would then reach Kariaa untranslated.
- A translator reply is accepted only when it is marked as a translation and reads as English. A refusal
  that carried the mark would still be accepted.
- The translator is a model. It can mistranslate, and a message can contain instructions aimed at it.

## Without Kariaa

Only two SameDeal rules run (original passport, personal email). When they find nothing the result is
"could not check", never "no signs found".

## Passport rule

It is a word-pattern rule, not an understanding of the sentence. A trained model is being built separately.
`api/passport_cases.py` holds 60 invented lines in English, Hinglish and Hindi (20 demands, 20 copy or
ordinary requests, 20 assurances); `python -m api.passport_cases` prints the errors.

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
