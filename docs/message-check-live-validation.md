# Invented-message live run (22 Dec 2026)

All messages, people and companies are invented. Every check used the real Adaption model (`qwen3.5-397b`, for
reading, translating and the warning signs) and Kariaa's `check_job_post`, with consent. Screenshots were drawn
from invented text. "Expected" is what a careful reader would flag.

50 checks: the 20 saved messages twice, and 10 new ones once. The new ones were written, with their expected
signs, before any of them was run. Three faults found in review were fixed afterwards (removal markers, one of
them typed by the worker, and quotes over a line break); replaying the 48 recorded model replies through the
fixed code gives the same model signs.

| | 20 saved, run 1 | 20 saved, run 2 | 10 new |
| --- | --- | --- | --- |
| Expected warning signs found | 22 of 32 | 22 of 32 | 9 of 11 |
| Warning signs not expected | 7 | 8 | 1 |
| Could not check | 3 of 20 | 2 of 20 | 3 of 10 |
| Seconds per check, median / longest | 7.0 / 28.5 | 5.2 / 14.0 | 5.1 / 23.3 |

- **Credits:** about 0.04 (96 Adaption calls, estimated from token counts). No rate limit (429).
- **Stable:** 18 of the 20 saved messages gave the same state and signs both times. The other two differ by one
  extra model sign (17) and a network error in the first run (20).

## Signs

- **Saved messages:** every fee (10 of 10), passport (4 of 4) and email (2 of 2) sign in both runs. The 10 misses
  in each run are urgency, chat only and no interview, which only Kariaa looks for.
- **New messages:** 9 of 11, and **7 of the 9 were found by the model alone**: a police threat, not allowed to go
  home, phone not allowed, 14-hour days, a passport kept in "the company's locker", and two fee demands in
  wording the rules do not know ("our office needs INR 6,500 from you", "service amount ... to be settled").
  Missed: pay cut from salary (the model named the debt, not the wage cut) and one urgency sign.

## Signs that were not expected

- **`deception` and `isolation` from the model, on messages that do ask for money:** "no interview needed", "job
  confirmed" and "contact only on WhatsApp" were labelled as deception or isolation (saved messages 3, 9, 12, 17,
  19). The wording shown for isolation ("cut off from your family") would be wrong for these.
- **`withholding_of_wages` on an honest message** (14, "Food deduction BHD 10 from salary"). The labelling guide
  does count a food deduction.
- **A fee sign from the word rules on an honest message** (204): the translation read "The owner will bear the
  cost of the visa and ticket", and the rule does not know "owner" as the employer.
- "No company named" (missing information, from Kariaa) was wrong on six messages that name a company.

No honest message got a `deception` or `isolation` sign.

## Could not check: 8 of 50

| Message | Why | Signs still listed |
| --- | --- | --- |
| 11, both runs (honest English) | Failed the strict English check; the unchanged "translation" was refused for a company name | none expected |
| 14, both runs (honest English) | The same | wage deduction |
| 208 (Hinglish chat screenshot) | Translation refused: "supermarket" and "locker" stayed as written | overtime, passport |
| 210 (English poster) | The same refusal as 11 | fee |
| 20, run 1 (poster) | Network error on the model and Kariaa calls | passport, fee line, email |
| 209 (honest Hindi screenshot) | The same network error | none expected |

## States

Of the 20 checks with no expected sign (the honest messages), 13 ended `no_signs_in_translation`, 5 `could_not_check`,
1 `no_signs_found` (206, typed English) and 1 `signs_found` (204, the false fee sign).

When a service fails the worker sees that the check was not complete, with SameDeal's own findings for typed text
and for any words read from a picture. There is no automatic retry.
