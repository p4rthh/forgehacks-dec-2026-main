# SameDeal

SameDeal shows a migrant worker what changed between the job they were promised and the contract they are handed, before they sign or fly. It is for workers going from India to the Gulf, and for the helper at a support group who sits with them.

## The problem

The promise comes as a WhatsApp message, a poster or a few typed lines in Hindi or English. The contract comes later, often in Arabic. A lower basic pay, a fee that was never mentioned or a kept passport can sit on a page the worker cannot read.

## How it works

```mermaid
flowchart TD
    O["Job offer<br/>(typed, or a picture)"] --> R
    C["Contract<br/>(photo or PDF)"] --> R
    R["Each document is read twice by AI,<br/>by models from two different companies"] --> A{"Do the two readings<br/>agree, and does the<br/>quoted line support them?"}
    A -- no --> V["Cannot verify"]
    A -- yes --> K["Code compares 11 terms:<br/>same, changed, missing"]
    V --> K
    K --> W["Code adds warning signs<br/>and published rules"]
    W --> S["Result in English or Hindi,<br/>each change beside the words it came from"]
    S --> G["The worker may save it and share it<br/>with a support group"]
    G --> B["Draft brief for the helper to check and edit"]
```

The 11 terms are basic pay, allowances, total pay, daily hours, days off, job title, contract length, probation, who pays the recruitment fee, who keeps the passport and what may be deducted.

## What is code and what is AI

| Part | AI | Plain code |
| --- | --- | --- |
| Reading the offer and contract | Reads each one twice and quotes the line | Checks the quote; says "Cannot verify" when the readings do not hold up |
| Comparing | None | Decides what is same, changed or missing, and what is worse |
| Warning signs on a contract, published rules | None | All of it, with the source shown |
| Checking a recruiter's message | Looks for warning signs and translates | Removes numbers and emails from typed text first; keeps a sign only if its words are really there |
| Next step for a fact left "Cannot verify" (off unless switched on) | None on a real upload; on invented test documents it picks a second look from a list | Works out what is allowed and writes every sentence |
| Draft brief for a support group | None for a real case; on the invented sample cases it picks what goes in | Writes every sentence and checks it against the saved case |
| The guard in front of both agents | None | Decides whether each model call and tool call may happen ([`agent_guard`](agent_guard/README.md)) |

No AI writes the comparison, and no AI decides what changed.

## Tools from sponsors

| Tool | What it does here |
| --- | --- |
| **Adaption** | Runs AI models: the second reading of each document, the message check and its translation, and, for invented test cases only, the steps the two agents pick. We also tried fine-tuning a small warning-sign model there; it did not clearly help, so the app does not use it |
| **Momen** | Sign-in, saved cases and the list a support group sees. Only choices and numbers are saved, never a document; a recruiter's name and licence only if the worker agrees to share them |
| **Kariaa** | A second check of an English recruiter message, with numbers removed, and a search for similar jobs online, both only after consent |

The first reading of each document uses Google's Gemini.

## Run it with invented data and no keys

You need Python 3.12 or newer. Run the commands from the repository root. Where Windows (PowerShell) and macOS or Linux differ, both are shown; on macOS and Linux, `python` may be called `python3`.

```
python -m pip install -r reader/requirements.txt
```

The demo case: one worker, two documents, one changed deal. It prints each term and what code made of it.

```
python -m testset.demo.run
```

The whole product, with a busy model, a timeout, a cut-off reply and a missing service faked. It sends nothing:

```
python -m api.product_test
```

Invented offers and contracts to upload yourself are in [`samples/`](samples/). A deployed service and site can be checked from outside with `python -m api.deploy_check` (see [`api/README.md`](api/README.md)).

The check service, answering with stored invented results. It listens on `http://127.0.0.1:8766`.

```powershell
# Windows (PowerShell)
$env:SAMEDEAL_FAKE_READERS = '1'; $env:SAMEDEAL_FAKE_SCAM_CHECK = '1'; python -m api.check_server
```

```sh
# macOS and Linux
SAMEDEAL_FAKE_READERS=1 SAMEDEAL_FAKE_SCAM_CHECK=1 python -m api.check_server
```

The web app (needs Node 22). Without a service address it walks the invented example: open `http://localhost:3000` and press "Try an example".

```
cd web
npm install
npm run dev
```

To send uploads to the local service, set `NEXT_PUBLIC_SAMEDEAL_API_URL=http://127.0.0.1:8766` before `npm run dev` (`$env:NEXT_PUBLIC_SAMEDEAL_API_URL = '...'` in PowerShell, `export NEXT_PUBLIC_SAMEDEAL_API_URL=...` on macOS and Linux). Real documents need your own `GEMINI_API_KEY` and `ADAPTION_API_KEY`: see [`api/README.md`](api/README.md).

## Tests

```
python -m pytest
```

All offline: fake models, invented documents, no keys. The web app's own tests are in [`web/README.md`](web/README.md). CI runs them when the code they cover changes.

## What it does not do

- It gives no legal advice, and never says that a job, contract or recruiter is safe, legal or a scam.
- "No difference found" does not mean there is no problem.
- It says "Cannot verify" often. That is the choice: a wrong value shown with confidence is worse than none.
- It has been measured on invented, mostly typed documents, not on real workers' contracts or real handwriting.
- It reads a promise in English or Hindi, and shows results in English or Hindi.
- The message check can miss a sign and can raise one that is not there.
- A picture sent to the message check goes to the AI provider as it is, with nothing removed.
- A saved case keeps no document, and there is no password reset.

Measured numbers, with the file each one comes from, are in [`docs/submission-notes.md`](docs/submission-notes.md). The rules the product follows are in [`docs/product-rules.md`](docs/product-rules.md). How our agents worked together: [docs/how-we-built-it.md](docs/how-we-built-it.md).

In the final run on 12 invented contracts (`testset/fresh`, 132 facts, 25 December on `4bd57bd`), the service got 71 right (53.8%), 61 "Cannot verify" (46.2%) and 0 wrong in 132, with no failed calls. This is a small set of invented papers with computer-made stamps, handwriting and photo effects, using new values on the same five form layouts as `testset/hard`.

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

## Demo and video

Demo: https://samedeal.vercel.app

**Video:** https://youtu.be/_puciGhMn7g (2:54, narrated with AI-generated voices)

## Credit

The team's message board (`tools/board`, its hooks in `.claude/`) comes from [azizu06/hackathon-agent-board](https://github.com/azizu06/hackathon-agent-board). That repository publishes no licence (checked on 24 December 2026).
