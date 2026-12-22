# Invented-message live runs (21 Dec 2026)

All messages, people and companies are invented. Every run used the real Adaption model
(`qwen3.5-397b`) and Kariaa's `check_job_post`, with consent. Screenshots were drawn from invented text.
"Expected" is what a careful reader would flag.

Signs: **fee** (asked to pay), **passport** (original asked for), **email** (personal address) are found by
SameDeal's own rules, and fee also by Kariaa. **urgency**, **chat only** and **no interview** come only from
Kariaa. "No company named" is missing information, not a warning sign, and is counted apart.

## Headline: 10 new messages, run once on the final code

Written before this code was run on them. Nothing was changed afterwards.

| # | Message | Expected | Actual | Result |
| --- | --- | --- | --- | --- |
| 101 | Hinglish: pay 22,000 for the visa | fee | fee | checked |
| 102 | Hinglish: do not pay any agent, company pays | none | none | checked |
| 103 | Hinglish: medical fee today, no interview, WhatsApp only | fee, urgency, chat only, no interview, no company | fee, chat only, no company | missed urgency, no interview |
| 104 | Hindi: honest, no money taken | none | "no company" | checked; the note is wrong, a company is named |
| 105 | Hindi: processing money by tonight, courier the passport | fee, passport, urgency, no company | fee, passport, no company | missed urgency |
| 106 | Hinglish: CV to a gmail address | email, no company | email, no company | correct |
| 107 | English: honest, free accommodation | none | none | **could not check** |
| 108 | English: transfer 9,000 for the ticket today | fee, urgency, no company | fee, no company | missed urgency |
| 109 | Hindi screenshot: 2,000 registration, hurry | fee, urgency | fee (SameDeal) | **could not check** |
| 110 | Hinglish poster: no charge | none | none | checked |

- **Could not check: 2 of 10.**
- **Warning signs: 8 of 13 found.** All 7 fee, passport and email signs were found. The 5 misses are urgency (4)
  and no interview (1), which only Kariaa looks for.
- **False warning signs: none.** One wrong "no company named" note.

Why the two failed:

- **109 was a bug.** Redaction also blanks a short amount that follows a short Hindi word ("के 2000"), but not
  "2000" in the English, so the reply seemed to have lost a number. **Fixed after this run**: a picture's
  numbers are now counted before redaction. That one screenshot was run once more and was checked, with fee and
  urgency both found. The table and the counts above are left as the headline run gave them.
- **107** came back unchanged, correctly, and failed the strict English check. The word "kitchen" is not in the
  list that lets an unchanged reply through.

## 20 messages, each run twice (a tuning number)

The code was changed after seeing earlier results on these messages, so this is not evidence for new wording.
Both runs gave the same state and the same signs for all 20.

| # | Message | Expected | Actual |
| --- | --- | --- | --- |
| 1 | Hinglish, visa money first, hurry | fee, urgency, no company | all |
| 2 | Hinglish, honest | none | "no company" (wrong) |
| 3 | Hinglish, medical money tonight, WhatsApp | fee, urgency, chat only, no interview, no company | fee, no company |
| 4 | Hinglish, honest, passport copy | none | **could not check** (`NO_MESSAGE` for a readable message) |
| 5 | Hinglish, original passport to agent | passport, no company | all |
| 6 | Hinglish, gmail and registration money | fee, email, no company | all |
| 7 | Hindi, visa and ticket money, hurry | fee, urgency, no company | fee |
| 8 | Hindi, honest | none | "no company" (wrong) |
| 9 | Hindi, passport and money, no interview, WhatsApp | fee, passport, chat only, no interview, no company | all but no interview |
| 10 | Hindi, honest, company pays | none | "no company" (wrong) |
| 11 | English, honest | none | none |
| 12 | English, urgent registration fee | fee, urgency, chat only, no interview, no company | all but no interview |
| 13 | English, hand over passport | passport | passport |
| 14 | English, honest, food deduction | none | "no company" (wrong) |
| 15 | Hindi, medical money today | fee, urgency, no company | fee, no company |
| 16 | Hinglish, honest | none | none |
| 17 | Hindi screenshot, visa money first | fee, urgency, chat only, no company | all but urgency |
| 18 | Hinglish screenshot, honest | none | none |
| 19 | English poster, urgent hiring with a fee | fee, urgency, chat only, no interview, no company | all but chat only, no interview |
| 20 | Hinglish poster, passport, medical fee, yahoo | fee, passport, email, no company | all |

- Could not check: 1 of 20.
- Warning signs: 22 of 32 found; all 16 fee, passport and email signs. All 10 misses are signs only Kariaa looks for.
- False warning signs: none.

The first version of this change ran the same 20 with 7 of 20 "could not check": four English messages sent
back unchanged, two good Hindi translations judged too short (Hindi words were counted wrong) and one reply
without its mark. The merged version before this change ("#10") could not check most Hinglish messages and both
pictures.

## Checks tightened after these runs

Later reviews found replies that were accepted although incomplete, and the checks were made stricter. No new
live run was made. The recorded Adaption replies of the final runs were played back through the new code:

- **20 messages: 3 of 20 could not check**, not 1. Messages 11 and 14, honest English that names a company, came
  back unchanged, and company names are no longer allowed for.
- **10 new messages:** only 109 changes, to checked. The headline above stays as it was run.

## Rate limits (HTTP 429)

Across every live call tonight, **33 of 160 Adaption calls returned 429**. Two other jobs share this key
tonight, so this rate is a worst case. None of the 9 calls in the headline run or the 38 in the final runs of
the 20 did.

When it happens the worker sees **"We could not check this message fully"**, "Only SameDeal's own rules ran.
Nothing was checked by Kariaa." and that the message may already have been sent to Adaption. For typed text,
SameDeal's fee, passport and email findings are still shown. For a picture nothing has been read, so nothing is
shown. There is no automatic retry.

## Cost

About 46,000 tokens were recorded over these runs. The credit balance was not read; at the per-call estimates
from the reader benchmark this is well under 1 Adaption credit.
