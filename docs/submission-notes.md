# Facts for the submission page

Plain facts for the Devpost page, to be reworded. Every number names the file it comes from. All test documents and messages are invented.

**Demo link:** https://samedeal.vercel.app. **Video:** to be added.

## What each part does

| Part | What it does | Where |
| --- | --- | --- |
| Reader | Reads an offer and a contract twice each, with models from two companies; keeps the quoted line and page | `reader/`, `api/reading_service.py` |
| Comparison | Plain code: same, changed, missing or "Cannot verify" for 11 terms, and whether a change is worse | `engine/compare.py` |
| Warning signs and published rules | Plain code, each with its source | `engine/warnings.py`, `engine/corridor_rules.py` |
| Message check | Looks for warning signs in a recruiter's message, typed or a picture | `api/scam_check.py`, `warning_model/` |
| Similar jobs | Searches jobs found online for the same title and country, after consent | `api/job_market.py` |
| Second look (off unless switched on) | For a fact left unclear, gives the worker the next step. No model on a real upload; on invented test documents one picks from a list code allows | `agent/` |
| Saved cases | Sign-in, private cases, sharing with a support group | `web/src/lib/momen/`, `docs/momen.md` |
| Draft brief | For a support group helper, on a shared case. Code writes every sentence; a model picks what goes in only for the invented sample cases | `case_agent/` |
| Guard | Code decides whether each agent's model call, tool call and search may happen | `agent_guard/` |
| Web app | The screens, in English and Hindi | `web/` |

Linear was planned for the support group's queue and is not used.

## Hard problems, and what we did

- **Two AI readers can be wrong in the same way.** The readers come from two companies, and code checks a value against the line quoted for it. When that does not hold, the term is "Cannot verify" (`reader/support.py`).
- **A document can carry instructions written for an AI.** Code turns several kinds of such lines into "Cannot verify". This is narrowed, not closed (`docs/service-safety.md`, point 1).
- **A model that writes sentences can reverse a claim**, such as who keeps the passport. In the draft brief the model never writes a sentence (`case_agent/README.md`).
- **A message can hold phone numbers and ID numbers.** Typed text has numbers and emails removed before it leaves. Names can remain, and a picture goes as it is (`docs/product-rules.md`, rule 12).
- **Model providers get busy.** Server errors are retried inside a fixed time limit. A failed reading is an error, never "not stated" (`api/README.md`).
- **Many visitors at once.** The service counts the free model's requests a minute, makes a check wait or says it is busy before anything is read, and stops reading for a visitor who has left (`docs/service-safety.md`, "Many visitors at once").

## Measured numbers

### Final run on `testset/fresh`

Run once on 25 December on `4bd57bd` with the service's two readers: 12 invented contracts, 132 facts, **71 right (53.8%)**, **61 "Cannot verify" (46.2%)**, **0 wrong in 132**, and no failed calls.

Right / "Cannot verify", 33 facts each:

| Form style | Right | "Cannot verify" |
| --- | --- | --- |
| Typed | 21 | 12 |
| Stamped | 17 | 16 |
| Phone photo | 15 | 18 |
| Handwriting style | 18 | 15 |

**Limits:** these are invented contracts, not real workers' papers; the stamps, handwriting and photo effects are computer-made; the values are new, but the five form layouts are the same as in `testset/hard`; and it is a small set. Read this as "0 wrong in 132", not a promise about future papers.

In the live product test of 25 December on `4bd57bd`, **28 of 28 steps passed** (saved cases were not part of it).

### Reading a contract

Two runs on 20 invented hard cases, with the pair the service uses (Gemini Flash-Lite and DeepSeek), replayed with no model call. **Before → now**: the checks changed on 24 December ("before" is the checks of PR 39 in the first row and those just before PR 119 in the second) (`api/README.md`, "How the backup was chosen"; cases and readings in `testset/hard/`).

| Run | Terms | Right | "Cannot verify" | Wrong with no warning | Wrong with a warning |
| --- | --- | --- | --- | --- | --- |
| Saved readings of 21 December | 220 | 116 → 117 | 102 → 103 | 1 → 0 | 1 → 0 |
| Live readings of 24 December (one case failed to read) | 209 | 104 | 100 → 104 | 4 → 0 | 1 |

So the service often says "Cannot verify". **Do not read "0" as a promise.** The new rules were built by looking at these same 20 papers, so the new numbers are not held out: on a new paper the service can still give a wrong value with no warning. With the same prompt and the same checks, those just before the new rules, the readings of 21 December gave 1 such error in 220 terms and those of 24 December 4 in 209 (the same papers, less the one that failed). These are typed, stamped and photographed invented forms, not real contracts, and the handwriting is a font.

### The second look at a disagreement

- Live, with an older reader pair: 3 of 119 disputed contract terms settled, all in one case, and all 3 needed a third model, which a real upload never gets (`agent/README.md`).
- Replaying recorded answers from that older reader pair: 7 of 125 disputed terms can be settled with the third model and 0 with the two readers alone (`agent/README.md`).
- What it is for is the next step it gives the worker, not settling terms.

### Message check

A live run on 22 December (`docs/message-check-live-validation.md`):

| | 20 saved messages, run 1 | Same, run 2 | 10 new messages |
| --- | --- | --- | --- |
| Expected warning signs found | 22 of 32 | 22 of 32 | 9 of 11 |
| Signs not expected | 7 | 8 | 1 |
| Could not check | 3 of 20 | 2 of 20 | 3 of 10 |

The 10 misses on the saved messages are urgency, chat-only and no-interview signs, which only Kariaa looked for then. SameDeal now has narrow rules of its own for them; they have not been measured on a live run (`docs/message-check-limits.md`).

### Warning-sign models

120 invented clauses and messages in English, Hindi, Hinglish and Arabic; "exactly right" means the whole set of signs (`warning_model/results.md`):

| Model | Exactly right | Texts with no sign that were flagged |
| --- | --- | --- |
| `qwen3.5-397b` on Adaption (the one the app uses) | 111 of 120 | 1 of 56 |
| `gemini-3.5-flash-lite` | 112 of 120 | 4 of 56 |
| Rules alone, no model | 54 of 120 | 3 of 56 |
| Qwen 2B on a laptop | 50 of the 118 it answered | 22 of 54 |

**Training a small model did not clearly help** (PR 63). Out of 120 texts, Qwen 4B got 66 exactly right of the 116 it answered before training and 69 of the 117 it answered after, with the short prompt, and 83 of 119 before and 78 of 117 after with the long one. All four runs flagged about half of the texts that show no sign (`warning_model/results.md`). The app keeps the large model.

### Planted instructions

Lines written by a second model that had seen neither the rules nor the tests (`docs/service-safety.md`, point 1), measured once, with fake readers:

- 11 of 40 planted lines were still shown (37 without the check).
- 11 of 80 ordinary correct lines were refused (5 without the check).

## Limits

- No legal advice. The product never says a job, contract or recruiter is safe, legal or a scam (`docs/product-rules.md`).
- Not measured on real workers' contracts, real handwriting or real recruiter messages.
- Many terms come out "Cannot verify" with the current pair of readers.
- A promise in English or Hindi only; results in English or Hindi.
- Saved cases keep choices and numbers, not documents or quotes. There is no password reset (`docs/momen.md`).
- What is still open in the service: `docs/service-safety.md`, "Found and still open".

## What is next

- Real pen-written forms and, with consent and care for privacy, real layouts.
- Fewer "Cannot verify" answers without more wrong ones.
- The open points in the safety report.
