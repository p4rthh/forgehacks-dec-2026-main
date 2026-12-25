# SameDeal: draft of the Devpost page

## One line

SameDeal shows a migrant worker what changed between the job they were promised and the contract they are handed, before they sign or fly.

## The problem and who it is for

A worker going from India to the Gulf is often promised a job in a WhatsApp message or a poster. The contract comes later, often in Arabic. A lower pay, a new fee or a kept passport can sit on a page the worker cannot read.

SameDeal is for that worker, and for the helper at a support group who sits with them.

## How it works

1. The worker adds the offer and the contract: typed, photographed or as a PDF.
2. Each document is read twice by AI, using models from two different companies. Each value keeps the line it came from.
3. Plain code compares 11 terms, among them basic pay, total pay, daily hours, days off, the recruitment fee and who keeps the passport. Each is shown as the same, changed, missing or "Cannot verify".
4. Code adds warning signs and published rules, each with its source.
5. The result, in English or Hindi, shows each change beside the words it came from. The worker may save it and share it with a support group, which gets a draft brief to check and edit.

A worker can also check a recruiter's message for warning signs and, after consent, look for similar jobs online.

## How we use AI, and what plain code decides

AI reads documents, translates messages and looks for warning signs in them.

Plain code decides what changed and what is worse. When the two readings disagree, or the quoted line does not support a value, the answer is "Cannot verify".

In the message check, code removes long numbers and email addresses from typed text before it is sent. Names can remain, and a picture is sent as it is.

Two small agents sit behind a guard written in code. On a real case, code writes every sentence and no model chooses what goes in.

## Adaption, Momen and Kariaa

- **Adaption** runs the AI models for the second reading of each document and for the message check and its translation. For invented test cases only, it also runs the model that picks the agents' steps. The first reading uses Google's Gemini.
- **Momen** handles sign-in, saved cases and the list a support group sees. A saved case keeps choices and numbers, never a document.
- **Kariaa** gives a second check of an English recruiter message and searches for similar jobs, both only after consent.

We also tried fine-tuning a small warning-sign model on Adaption. It did not clearly help, so the app does not use it.

## What was hard

- **Two AI readers can be wrong in the same way.** So code also checks each value against the line quoted for it.
- **A document can carry instructions written for an AI.** Code turns several kinds of such lines into "Cannot verify". This is narrowed, not closed.
- **A model that writes sentences can reverse a claim**, such as who keeps the passport. So in the draft brief the model never writes a sentence.
- **Busy models and many visitors.** A failed reading is an error, never "not stated". The service makes a check wait, or says it is busy before anything is read.

## Measured results, and their limits

All documents and messages below are invented.

**Final accuracy run**, run once on 25 December on contracts kept aside for it: 12 contracts, 132 facts. 71 were right (53.8%), 61 were "Cannot verify" (46.2%) and 0 were wrong. No call failed.

| Kind of contract (33 facts each) | Right | "Cannot verify" |
| --- | --- | --- |
| Typed | 21 | 12 |
| Stamped | 17 | 16 |
| Phone photo | 15 | 18 |
| Handwriting style | 18 | 15 |

This is a small set: it shows 0 wrong in 132, no more. Stamps, handwriting and photo effects are computer-made. The values are new, but the five form layouts are the same as in the hard cases we worked on. On a new paper the service can still give a wrong value with no warning.

**Recruiter messages** (20 saved messages, run live twice on 22 December): 22 of 32 expected signs were found each time, with 7 and 8 unexpected ones, and 3 and 2 messages could not be checked. Rules we added afterwards are not yet measured live.

**Fine-tuning:** on 120 texts, the small model got 66 of the 116 it answered exactly right before training and 69 of 117 after, with a short prompt; with a long prompt, 83 of 119 before and 78 of 117 after. The large model the app uses got 111 of 120.

**Instructions planted in documents:** 11 of 40 were still shown (37 without our check).

It has not been measured on real workers' contracts, real handwriting or real recruiter messages. It says "Cannot verify" often. It gives no legal advice.

## What is next

- Real pen-written forms and, with consent and care for privacy, real layouts.
- Fewer "Cannot verify" answers without more wrong ones.
- The open points in our service safety report.

## What existed before 20 December

**To be added by Parth.**
