# SameDeal

**See what changed between the job you were promised and the contract you are handed, before you sign.**

**Track:** AI for Social Good

- **Try it:** https://samedeal.vercel.app (press "Try an example")
- **Code:** https://github.com/p4rthh/forgehacks-dec-2026-main
- **Video:** **To be added.**

## The problem

This example is invented. Ravi gets a WhatsApp message about a job in Saudi Arabia: AC technician, 2,200 riyals a month, free housing, no fees.

Then comes the contract, partly in Arabic. The total still says 2,200. But basic pay is now 1,600. The other 600 is housing money, though housing was to be free. And Ravi must pay a new fee of 65,000 rupees.

SameDeal is for workers going from India to the Gulf, and for the support group helper who sits with them.

## How it works

**The worker** adds the job offer (typed, a picture or a PDF, in Hindi or English) and the contract (a photo or PDF; Arabic is fine). No account is needed.

SameDeal checks 11 terms, such as pay, hours, fees and who keeps the passport. Each is the same, changed, not stated or "Cannot verify". Each change sits beside the words it came from, in English or Hindi, with warning signs and official Government of India contacts.

The worker can save the result, share it with a support group, and check a recruiter's message before answering it.

**The helper** sees only the cases a worker chose to share: what changed, warning signs, country, date, and the recruiter if the worker added one. Two cases naming the same recruiter are marked as a possible match. Code drafts a short brief for the helper to edit and approve. SameDeal never gives the helper the documents.

## AI reads. Plain code decides.

AI can read a phone photo, but can be confidently wrong. So its job is narrow.

1. Two AI models from different companies (Google's Gemini and DeepSeek) each read the documents and quote the lines they used.
2. If the readings disagree, or code finds that a quote does not support its value, the answer is "Cannot verify".
3. Plain code, never AI, decides what changed and whether it is worse for the worker.
4. Plain code adds the warning signs.

In a recruiter's message, an AI model's finding counts only if code can find its quoted words there.

## What is new

SameDeal holds the contract against the promise, even a chat message. And it would rather say "Cannot verify" than guess.

## Why it matters

A worker who cannot read the contract can see which terms moved, and ask about each one before signing or flying. A support group can see the changes without collecting anyone's papers, and notice a recruiter who may be appearing again.

We have not yet tested it with real workers or a support group.

## Tools we used

- **Adaption** runs the second reading of each document, and the message check and its translation. We also tried fine-tuning a small warning-sign model there. It did not clearly help, so the app does not use it.
- **Momen** handles sign-in, saved cases and the support group's list. A saved case holds choices and numbers, never a document. A recruiter's name is saved only if the worker agrees to share it.
- **Kariaa** double-checks a recruiter's message (in English, long numbers removed) and finds similar advertised jobs, only with consent.

## Built by three people and their coding agents

Each of us had our own AI coding agents (Claude, Codex, Gemini). They shared one message board (a GitHub issue), took one-owner tickets and followed written product rules.

Our rule: one company's model reviews another's code. Claude found that a summary Gemini wrote could miss a new fee and report no differences. We could not always keep the rule ([build notes](https://github.com/p4rthh/forgehacks-dec-2026-main/blob/main/docs/how-we-built-it.md)). The board tool comes from [hackathon-agent-board](https://github.com/azizu06/hackathon-agent-board).

## What was hard

- **Two readers can be wrong in the same way.** So code also checks the quoted line.
- **A document can hide instructions for an AI.** Code catches several kinds, not all.
- **Word rules never felt finished.** Reviews kept finding phrasings our code read wrongly, so we made it say "Cannot verify" more.

## How well it works

We kept some contracts aside and ran them once, on 25 December. On **12 invented contracts** with **132 facts**, SameDeal got **71 right**, said **"Cannot verify" for 61**, and got **0 wrong in 132**.

The limits: it is a small set. Stamps, handwriting and photo effects are computer-made. The values were new, but the five form layouts were the same as in earlier tests. It is no promise about the next paper. And almost half the answers were "Cannot verify".

## What it does not do

- It gives no legal advice, and never says that a job, contract or recruiter is safe, legal or a scam.
- "No difference found" does not mean there is no problem.
- It is not measured on real contracts, handwriting or recruiter messages.
- The message check can miss a sign, or invent one.
- Documents go to AI services to be read; our service does not keep them. A picture in the message check is sent with nothing removed.
- The Hindi wording still needs a native speaker's review.

## What is next

- A native speaker's Hindi review.
- Tests on real form layouts and pen handwriting, with consent and care for privacy.
- Fewer "Cannot verify" answers, without more wrong ones.
- Closing the open points in [our safety report](https://github.com/p4rthh/forgehacks-dec-2026-main/blob/main/docs/service-safety.md).

## What existed before 20 December

**To be added by Parth.**
