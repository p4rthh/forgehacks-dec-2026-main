# SameDeal product rules

SameDeal compares the job a migrant worker was promised with the contract they are handed, and shows what changed ([#2]). These are decisions already made. Each gives the reason, where the code enforces it, and the source. A PR marked "open" is not merged. Where `main` does not yet keep a rule, see "Not settled yet".

## Reading and comparing

1. **Plain code, never AI, decides whether a term changed.** A model's opinion cannot be checked. Code: [`engine/compare.py`](../engine/compare.py). Source: [#2].
2. **A value is shown as read only when two readings from different companies agree on it, each with a quote from the document.** One model's mistake must not reach the worker. Code: [`reader/pipeline.py`](../reader/pipeline.py), [`reader/promise.py`](../reader/promise.py), [`reader/verifier.py`](../reader/verifier.py). Source: [#2], [#28] (open).
3. **An unclear, disputed, failed or cut-off reading is "Cannot verify" or a failed check, never "not stated" or "no differences".** Otherwise a worker is told a term is absent when nobody read it. Code: `verify_dual_readings` in [`reader/verifier.py`](../reader/verifier.py), `_compare_row` in [`engine/compare.py`](../engine/compare.py). Source: [#2], [#30].
4. **A photo too poor to read gets a retake request, not a guess.** Code: [`reader/preprocess.py`](../reader/preprocess.py), [`api/check_server.py`](../api/check_server.py). Source: [API].
5. **When units or values cannot be compared safely, the result is "Cannot verify".** A guessed unit can reverse a result. Amounts in different currencies count as the same when the converted figures differ by no more than 0.5% (2% when one is in rupees) of the promised amount, a difference of exactly that included, because a converted figure is never exact. Code: [`engine/compare.py`](../engine/compare.py). Source: [#2], [#109].
6. **Cash swapped for a benefit, or one benefit for another, is never called better or worse.** A benefit has no known cash value. Code: the allowances row and total pay in [`engine/compare.py`](../engine/compare.py). Source: [#26], [#20].

## What we say

7. **No legal advice, and no verdict words about a contract, job or recruiter ("legal", "illegal", "safe", "scam", "fraud").** We show differences and sources; we cannot judge them. Code: [`receipt/test_summary.py`](../receipt/test_summary.py) checks the take-away summary. Source: [#2], [#15].
8. **"No differences" and "no signs found" never mean safe, and say so.** Only some terms and signs are checked. Code: `clean_note` in [`receipt/summary.py`](../receipt/summary.py), `NO_SIGNS_NOTICE` in [`api/scam_check.py`](../api/scam_check.py). Source: [#15], [#10].
9. **"No signs found" appears only for typed English that an AI model and Kariaa, the outside scam-check service, both checked as typed.** Anything translated, and every picture, says instead that no signs were spotted in the translation and parts may be missing, because words can be lost on the way. Our local rules alone are not a check. Code: `_result` in [`api/scam_check.py`](../api/scam_check.py). Source: [#10], [#29] (open), [limits].
10. **A warning sign names its published source and is something to check, not proof.** An AI model's sign in a recruiter message counts only when plain code finds its quoted words in the message, and the model writes nothing the worker sees. Code: [`engine/warnings.py`](../engine/warnings.py), `_model_warnings` in [`api/scam_check.py`](../api/scam_check.py). Source: [#2], [#15], [#29] (open).

## Privacy

11. **A recruiter's message goes to no outside service without consent.** It is the worker's private message. Code: `check_message` in [`api/scam_check.py`](../api/scam_check.py). Source: [#10].
12. **Typed text is redacted before it leaves, to Adaption or to Kariaa.** Redaction removes emails, link paths and queries, words mixing letters and digits, and numbers of five or more digits. Names can remain, and a picture goes to Adaption (our AI model provider) as it is; every message-check result says so. Code: `redact` in [`api/scam_check.py`](../api/scam_check.py). Source: [API], [limits].
13. **The similar-jobs lookup sends Kariaa only an English job title and a place, and only with consent.** No name or employer. Only a real JSON `consent: true` counts; without it, nothing leaves the machine and the cache is not used. Invented demo mode sends nothing and keeps working without consent. Code: [`api/job_market.py`](../api/job_market.py). Source: [API], [#18], [#51].
14. **The check service keeps no uploads, document text or case record.** Contracts are private. Code: [`api/check_server.py`](../api/check_server.py). A local cache, off by default, holds readings of the repo's invented examples only. Source: [API].
15. **A case saved in Momen (our sign-in and database service) holds only choices, numbers, yes/no values, counts, ids and dates, apart from rule 17: no documents, quotes, contract free text, phone numbers or passport details.** Less stored means less to leak. Code: [`web/src/lib/momen/strip.ts`](../web/src/lib/momen/strip.ts). Source: [momen], [#16].
16. **A saved case is private until the worker turns sharing on.** Code: Momen permissions ([dump](momen/permissions.txt)). Source: [momen].
17. **Recruiter name and licence are kept only for shared cases, readable only by the support group, and deleted when sharing stops.** Code: Momen permissions and `setSharing` in [`web/src/lib/momen/client.ts`](../web/src/lib/momen/client.ts). Source: [momen], [#16].
18. **A recruiter is never named or accused in public; a repeat is only a "possible match".** A matching name is not proof. Code: Momen permissions, [`case_agent/`](../case_agent/README.md). Source: [#2], [momen].
19. **A person edits and approves every case brief; the agent cannot send or file it.** Code: `approve` in [`case_agent/brief.py`](../case_agent/brief.py). The model picks what goes in; code writes every sentence. Source: [#20].

## Data, language and accuracy

20. **The repository, tests and examples hold invented data only, labelled invented. No real worker's contract or details.** Code: [`api/cases.py`](../api/cases.py) refuses other cases; a case reaches a model only when code knows it is an invented sample (`agent_guard/`); the case brief service writes any other by code alone and stores nothing. Source: [#2].
21. **A person reviews every Hindi string before workers see it.** A wrong word can reverse a meaning. Unreviewed strings are marked `REVIEW`, for example in [`web/src/copy.ts`](../web/src/copy.ts); no code blocks them. Source: [#15], [#20], [#29] (open).
22. **At most 2% of facts may be wrong without a warning**, meaning a value or "not stated" shown with confidence that is false. This is the error a worker cannot catch. Code (scoring only): [`testset/hard_score.py`](../testset/hard_score.py). Source: [method], [#25].
23. **Accuracy claims come from held-out or unseen cases, and say when cases were used for tuning.** Tuned cases flatter the result. Not enforced in code. Source: [#28] (open), [#29] (open).
24. **Test sets are described as they are**, for example handwriting fonts are not real handwriting. Not enforced in code. Source: [method], [#10].

## Time limits

25. **A contract check ends within 145 seconds, or returns a timeout.** An upload may sit idle for 20 seconds; after 30 seconds it must average 8 KB/s, and take 300 seconds at most. Each model request has a 45-second timeout with the backup off (35 seconds with it on, so four steps fit 145). A worker must not wait for ever. Code: [`api/check_server.py`](../api/check_server.py), [`api/reading_service.py`](../api/reading_service.py). Source: [API], [#34], [#58].
26. **A case brief run has 150 seconds, 30 per model call; on failure code writes the brief alone.** Code: [`case_agent/agent.py`](../case_agent/agent.py). Source: [case brief].

## Not settled yet

- **Rule 3:** if both readings give a value with no quote, `main` reports "not stated". [#30] fixed replies naming no fact (`{}`) and cut-off Gemini and Claude replies. Whether facts left out of an otherwise complete reply count as "not stated" is undecided.
- **Rule 6:** [#26] keeps equal cash totals as "same" when a benefit is swapped; the allowances row reports the swap.
- **Rule 10:** most message signs from Kariaa carry no source, and neither do the model's signs for wages, overtime, movement, isolation and threats.
- **Rules 8 and 3:** [#21] fixed the take-away summary dropping a changed recruitment fee and saying no differences were found when nothing was read.
- **Rules 15 to 17:** Momen cannot check what the recruiter fields contain, and a worker can overwrite their own shared case. The local demo store ([`api/cases.py`](../api/cases.py)) keeps names without a sharing step.
- **Rule 21:** Hindi strings are still unreviewed.
- **Rule 22:** not met on the hard test set; the pairs in [#25] had 12.3% to 24.1% wrong without warning. Its 20 live promise-and-contract pairs had 1.4%.
- **Rule 22, scope:** [method] counts the 640-pixel photos in the 2% bar; [`testset/hard_score.py`](../testset/hard_score.py) leaves them out. The service refuses photos under 900 pixels.
- **Rule 23:** half of `testset/hard` was used to tune [#28] and the other half has since been seen. The passport-rule numbers in [#10] come from lines used to fix it.
- **Which two readers:** the service uses Gemini Flash-Lite with DeepSeek ([`api/reading_service.py`](../api/reading_service.py)). A backup pair for when Gemini is down, DeepSeek with GLM, is behind `SAMEDEAL_BACKUP_READERS=1` and off by default because it misses the 2% bar of rule 22 ([API]); whether to turn it on is not decided.

[#2]: https://github.com/p4rthh/forgehacks-dec-2026-main/issues/2
[#10]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10
[#15]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15
[#16]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16
[#18]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/18
[#20]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/20
[#21]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/21
[#25]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/25
[#26]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/26
[#28]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/28
[#29]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/29
[#30]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/30
[#34]: https://github.com/p4rthh/forgehacks-dec-2026-main/pull/34
[#51]: https://github.com/p4rthh/forgehacks-dec-2026-main/issues/51
[#58]: https://github.com/p4rthh/forgehacks-dec-2026-main/issues/58
[#109]: https://github.com/p4rthh/forgehacks-dec-2026-main/issues/109
[API]: ../api/README.md
[momen]: momen.md
[limits]: message-check-limits.md
[method]: ../testset/hard/method.md
[case brief]: ../case_agent/README.md
