# SameDeal

**See what changed between the job you were promised and the contract you are handed, before you sign.**

**Track:** AI for Social Good

- **Try it:** https://samedeal.vercel.app (press "Try an example")
- **Code:** https://github.com/p4rthh/forgehacks-dec-2026-main
- **Video:** https://youtu.be/_puciGhMn7g

## The problem

This example is invented. Arjun gets a WhatsApp message about a job in Saudi Arabia: AC technician, 2,200 riyals a month, free housing, no fees.

Then comes the contract, partly in Arabic. The contract's total still says 2,200. But basic pay is now 1,600. The other 600 is housing money, though housing was to be free. And Arjun must pay a new fee of 65,000 rupees.

SameDeal is for workers going from India to the Gulf, and the support group helpers beside them.

## How it works

**The worker** adds the offer (text, picture or PDF, in Hindi or English) and the contract (photo or PDF; Arabic is fine). No account is needed.

SameDeal checks 11 terms, such as pay, hours, fees and who keeps the passport. Each is the same, changed, not stated or "Cannot verify". In English or Hindi, each change sits beside the original words, with warning signs and official Government of India contacts.

The worker can save and share the result, and check a recruiter's message before answering.

**The helper** sees only the cases a worker chose to share: what changed, warning signs, country, date, and the recruiter if the worker added one. Cases naming the same recruiter or licence are marked as a possible match. Code drafts a short brief for the helper to edit and approve. For a real case, no model chooses what goes in. Code writes every sentence, because a model can reverse a claim, such as who keeps the passport. SameDeal never gives the helper the documents.

## AI reads. Plain code decides.

Reading a phone photo needs AI, but AI can be confidently wrong.

1. Two AI models from different companies (Google's Gemini and DeepSeek) each read the documents and quote the lines they used.
2. If the readings disagree, or code finds that a quote does not support its value, the answer is "Cannot verify".
3. Plain code, never AI, decides what changed and whether it is worse for the worker.
4. Plain code adds the contract's warning signs.

For recruiter messages, a sign from the model we run on Adaption counts only if code finds its quoted words in the message.

## What is new

SameDeal holds the contract against the promise, even a chat message. And it would rather say "Cannot verify" than guess.

## Why it matters

A worker who cannot read the contract can see what changed, and ask about it before signing or flying. A support group can see the changes without collecting anyone's papers.

We have not yet tested it with real workers or a support group.

## Tools we used

- **Adaption** runs the second reading of each document, and checks and translates recruiter messages. We also tried fine-tuning a small warning-sign model there. It did not clearly help, so the app does not use it.
- **Momen** handles sign-in, saved cases and the support group's list. A saved case holds choices and numbers, never a document. A recruiter's name and licence are saved only if the worker agrees to share them.
- **Kariaa** double-checks a recruiter's message and looks up pay advertised for similar jobs, only with consent.

## Three people and their coding agents

Each of us worked with our own AI coding agents: Claude, Codex and Gemini between us. They shared one message board (a GitHub issue), took one-owner tickets and followed written product rules.

Our rule: one company's model reviews another's code. Claude found a bug in summary code Gemini wrote: it could miss a new fee and report no differences. We could not always keep the rule ([build notes](https://github.com/p4rthh/forgehacks-dec-2026-main/blob/main/docs/how-we-built-it.md)). The board tool comes from [hackathon-agent-board](https://github.com/azizu06/hackathon-agent-board).

## What was hard

- **Two readers can be wrong in the same way.** So code also checks that the quoted line supports the value, though it cannot check a photo really holds that line.
- **A document can hide instructions for an AI.** Code catches several kinds, not all.
- **Word checks never felt finished.** Reviews kept finding misreadings, so we chose "Cannot verify" more often.

## How well it works

We tested reading once, on 25 December, on **12 invented contracts** kept aside. Of **132 facts**, **71** came out right, **61** "Cannot verify", and **0 wrong in 132** ([all numbers and their files](https://github.com/p4rthh/forgehacks-dec-2026-main/blob/main/docs/submission-notes.md)).

The limits: a small set. Stamps, handwriting and photo effects are computer-made. The values were new, but the five form layouts were the same as in earlier tests. Almost half the answers were "Cannot verify", and the next paper could go worse.

A live product test on 25 December passed 28 of 28 steps (without saved cases; we then checked save, share on and off, and delete by hand there).

## What it does not do

- It gives no legal advice, and never says that a job, contract or recruiter is safe, legal or a scam.
- "No difference found" does not mean there is no problem.
- It is not measured on real contracts, handwriting or recruiter messages.
- The message check can miss a sign, or flag a harmless line.
- Documents go to AI services to be read; our service does not keep them.
- With consent, typed messages are sent with emails and long numbers removed, but names can remain. A message picture is sent with nothing removed.
- One of us read the changed Hindi wording. Nobody outside the team has reviewed it.

## What is next

- Tests on real form layouts and pen handwriting, with consent and care for privacy.
- Fewer "Cannot verify" answers, without more wrong ones.
- Closing the open points in [our service safety report](https://github.com/p4rthh/forgehacks-dec-2026-main/blob/main/docs/service-safety.md).

## What existed before 20 December

We started before the event, so here is the line between the two. We picked the idea from 16 December and wrote a first version from 18 December to the early morning of 20 December (IST), before submissions opened. All of it is in [the first commit](https://github.com/p4rthh/forgehacks-dec-2026-main/commit/2f33038) of this repository. Every later commit was made during the event.

**Before the event**

- a basic web app in English and Hindi: upload, reading, result and support group screens, with invented cases
- a first contract reader and a first offer reader
- the first code that compares the two, with warning signs and a first set of published India-to-Gulf rules
- a check service that ran on our own computers
- invented test documents, including 24 hard contracts

It was not online, and had no accounts, no way to save a case in the app and no message check.

**Added during the event**

- **Reading:** the reader reworked around measured errors, now with Gemini and DeepSeek. On 20 of the same 24 hard contracts (all but the four small 640 px photos), wrong values shown with no warning went from 29 of 220 to 1 ([PR 39](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/39)); we built the changes by looking at those contracts
- **A final test:** 12 new invented contracts kept aside and run once
- **Recruiter messages:** a check for warning signs, typed or as a picture
- **Similar jobs:** pay advertised for the same job, through Kariaa
- **Accounts:** sign-in, saved cases and sharing with a support group, through Momen
- **Support groups:** a draft brief that a helper edits and approves
- **Next steps:** what to ask for when an answer is "Cannot verify" (built, but not switched on or shown on the live site)
- **Uploads:** more photo types, longer PDFs, and a clear message when a file cannot be read
- **A live service:** hosting, limits, privacy and safety checks
- **Design:** every screen redone, with the fox detective
- **An experiment:** fine-tuning a small warning-sign model, which did not clearly help, so we left it out
