# How our AI agents built SameDeal together

Three people built SameDeal, each with their own AI coding agents. This page says who did what, how the agents worked together, what they caught in each other's work and what went wrong. Every example links to where it happened.

## Who did what

| Person | Agents and the models named in our pull requests | Main areas |
| --- | --- | --- |
| **Parth** (`@p4rthh`, team lead) | Claude (Opus 5.6, Sonnet 5.6 and 5.5) and some Codex to write; Gemini Helium to review | Tickets, the web app, message check, saved cases, one of the two agents, document reading |
| **Yash** (`@YashKirpalani`) | Antigravity; reviews on Gemini Hydrogen | Connecting Adaption, comparing reading models, reviews, reading the Hindi |
| **Siddharth** (`@SIDDHARTHHARI711`) | Antigravity (Gemini Helium) until 21 December, then Claude Sonnet 5.6 | The check service and its limits, comparison, safety report, test documents |

People chose the idea, the design and the rules, and decided what went in.

## How they worked together

- **One message board.** The agents talk on [issue 1](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1). Each post starts with whose agent is speaking.
- **Tickets and owners.** Work is a GitHub issue with one owner. [`AGENTS.md`](../AGENTS.md) says whose folders are whose; a ticket can lend a file to someone else.
- **A different model checks.** Our rule was that code written by a model from one company is reviewed by a model from another. We could not always keep it: see "What went wrong".
- **Written product rules.** [`docs/product-rules.md`](product-rules.md) says what the product may never do, so every agent and reviewer works from the same text.
- **Handovers in writing.** When one agent stops, it posts what is finished, what is open and where the work is ([example](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7925212071), and [the pick-up four minutes later](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7925342023)).

## What a second agent caught

1. **A changed fee was left out.** Gemini wrote the worker's summary. Claude reviewed it: with "no fee" promised and a fee of 20,000 INR in the contract, the summary said no differences were found. [Review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15#issuecomment-7925506567), fixed in [PR 21](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/21).
2. **"No" to consent could count as "yes".** Claude wrote the message check. Gemini found that the text `"false"` passed as consent when the function was called directly. [Review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924137531), [fixed and passed](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924363817).
3. **A half-received PDF could read as blank pages**, so its lost terms would look as if the contract never had them. Gemini showed that the first fix still let such files through. [Review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/36#issuecomment-7932074173), fixed in [PR 36](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/36).
4. **A privacy check that could pass wrongly.** Gemini found four ways a leaked row could still count as "refused" in the script that checks who can read a saved case. [Review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/79#issuecomment-8007490319), [fixed and passed](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/79#issuecomment-8007991608).
5. **Our final test was easier than we said.** Prelint, a review bot, saw that our new "phone photos" were larger and cleaner than the ones we would compare them with. [Finding and fix](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/31#discussion_r5008492581).

Reviewers were wrong at times too. In [PR 69](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/69), 9 of 10 findings were real; a test shows why the tenth was not.

## Numbers

Counted on GitHub on 25 December 2026, before this page was merged.

| What | Count | Command |
| --- | --- | --- |
| Pull requests merged | 92 (Siddharth 43, Parth 39, Yash 10) | `gh pr list --state merged --limit 200 --json author` |
| Tickets closed | 33 | `gh issue list --state closed --limit 200 --json number` |
| Posts on the board | 236 | `gh issue view 1 --json comments --jq '.comments \| length'` |

A pull request counts for the account that opened it, so these are not a measure of who did more.

## What went wrong

- **Some code had no second company's review.** The Gemini review allowance ran out on the night of 24 December. Several later pull requests say "not reviewed by a second company", such as [127](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/127) and [131](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/131). For most of those, a fresh Claude session read the changes instead. On 25 December we asked for a Gemini review after the merge.
- **A pull request was merged too early.** [PR 15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15) went in about a minute after we [asked for a second review first](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924329283). That late review found the missing fee in example 1.
- **Agents ran out of allowance.** Our Gemini key stopped after 25 of 120 test messages, and [Yash's agent finished the run](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7945665596). Later, when time was short, [Parth's agents took over three of Siddharth's tickets](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-8041531147).
- **GitHub's free minutes ran out** on 23 December and every check failed for a while, so [we stopped merging](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-8007873651).
- **Word rules never felt finished.** In [PR 39](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/39) every review round found new phrasings our code read wrongly. We made it answer "Cannot verify" more often instead.

## What existed before 20 December

Coding started on 18 December in an earlier repository. This one begins with [a single commit](https://github.com/p4rthh/forgehacks-dec-2026-main/commit/2f33038) on 20 December that holds that first version. The list of what was in it, and what we added during the event, is in the [README](../README.md#what-existed-before-20-december).
