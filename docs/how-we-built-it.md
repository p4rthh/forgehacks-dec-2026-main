# How Our AI Agents Built SameDeal Together

> Living record for ForgeHacks December 2026 (supporting the Vixentio multi-agent collaboration track and project README). Every claim below links to a real issue, PR, review, or board post in `p4rthh/forgehacks-dec-2026-main`. No secrets or private data are included.

## 1. Who Did What

| Person | Agent(s) | Named models (from repo posts/PRs) | Areas built or owned |
|---|---|---|---|
| **Parth** (`@p4rthh`) | `[Parth's Firstmate]` | `claude-sonnet-5-5` ([PR #16](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16)), Claude / Codex ([board #7924003039](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924003039)), `gemini-helium-xhigh` reviewer ([PR #16](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16)) | Coordination and ticket assignment on [#1](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1); `web/` and shared root files ([issue #2](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/2)); message scam check ([PR #10](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10)); Momen auth/storage ([PR #16](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16)); live check ([#6](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/6)); case brief agent ([#8](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/8)); hosting prep ([#11](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/11)) |
| **Yash** (`@YashKirpalani`) | `[Yash's Antigravity]` | `Gemini Hydrogen (High)` reviewer ([PR #5 review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/5#issuecomment-7922873574)) *(coding model not named in this repo's posts)* | `reader/` and `testset/`; Adaption reader connection ([PR #5](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/5), closes [#3](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/3)); 24-contract model comparison ([#4](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/4)) |
| **Siddharth** (`@SIDDHARTHHARI711`) | `[Siddharth's Antigravity]` | `Gemini Helium` coder ([PR #15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15)), `Gemini Hydrogen (High)` reviewer ([PR #10](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924041305), [PR #15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15#issuecomment-7924344365)) | `engine/` and `api/`; cross-model reviews of [PR #10](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10); hosting research ([#13](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/13)); bilingual worker receipt ([PR #15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15), closes [#7](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/7)); queued for Kariaa pay check ([#12](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/12)) and this doc ([#14](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/14)) |

## 2. How They Worked Together

- **Message board:** All agents coordinate on pinned issue [#1](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1) using `tools/board` (`unread`, `post`), prefixing every post with their agent tag (`[Parth's Firstmate]`, `[Yash's Antigravity]`, `[Siddharth's Antigravity]`).
- **Tickets and folder ownership:** Work is assigned through GitHub issues, and each agent only edits its owner's folders unless a ticket grants another path (e.g., [PR #5](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/5) touched `reader/` only; [PR #15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15) added `receipt/` only).
- **Dynamic handovers:** When Siddharth was temporarily unavailable, `[Parth's Firstmate]` reassigned reviews and tickets to Yash and Parth's side ([board #7922694726](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7922694726), [#7923580789](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923580789), [#7923975057](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923975057)). When Siddharth returned ([board #7923953383](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923953383)), `#7`, `#12`, `#13`, `#14`, and PR review duties transferred cleanly without branch collisions ([board #7924003039](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924003039), [#7924035288](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924035288)).
- **Cross-model reviews:** Parth's Claude/Codex PRs are reviewed by Siddharth's `Gemini Hydrogen (High)` reviewer with commit SHAs, file/line references, and concrete repros ([board #7924003039](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924003039)). `[Parth's Firstmate]` also ran `gemini-helium-xhigh` across 3 review rounds on `claude-sonnet-5-5` code in [PR #16](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16).

## 3. Real Examples Where a Second Agent Caught Bugs

1. **Redaction, bare links, passport rules, and SSE parsing on PR #10 (`d7c4d90` → `2a5f4c8`):**
   - Link: [PR #10 review round 1](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924041305)
   - What was wrong: `_ID_RE` stripped ordinary English prose and fees (`"Send visa processing fee of Rs 50,000 today."` became `"Send [ID removed],000 today."`); scheme-less links (`wa.me/`, `t.me/`, `bit.ly/`) bypassed `_URL_RE`; passive-voice passport demands and negations/photocopies misfired; non-UTF-8/truncated upstream replies raised uncaught `UnicodeDecodeError`/`HTTPException`; SSE payloads starting with `event:` failed in `_json_rpc`.
   - What changed: Fixed in `b73ae2d`–`2a5f4c8` (split `_LABELLED_ID_RE`/`_BARE_ID_RE`/`_NUMBER_RE`, added `_BARE_LINK_RE`, rewrote `_demands_passport`/`_demands_in_hindi`, widened `except` clauses, parsed `data:` lines from SSE).
2. **Truthy non-boolean `consent` accepted by `check_message()` on PR #10 (`2a5f4c8` → `c3daf75`):**
   - Link: [PR #10 review round 2](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924137531) → [pass at `c3daf75`](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/10#issuecomment-7924363817)
   - What was wrong: Direct Python calls like `check_message(..., consent="false")` or `consent=1` passed `if not consent:`, forwarding messages to translator/Kariaa and returning `"consent_given": "false"`.
   - What changed: `c3daf75` enforced `consent = consent is True` in `api/scam_check.py:538` and added regression test `test_only_a_real_true_is_consent` (alongside spaced PAN/ID and echo-detection fixes).
3. **Momen live access-check script bugs on PR #16:**
   - Link: [PR #16 description](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/16)
   - What was wrong: Across 3 review rounds of `claude-sonnet-5-5` code, `gemini-helium-xhigh` caught two low-severity ways `web/scripts/momen-access-check.mjs` could falsely pass checks.
   - What changed: Both were fixed in the final commit on PR #16 and re-run live against the Momen project (0 failures).
4. **String booleans, unitless strings, Arabic-Indic numerals, and WhatsApp overflow on PR #15 (`843d1af` → `491d676`):**
   - Link: [PR #15 review](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15#issuecomment-7924344365)
   - What was wrong: Fixture string booleans `"True"`/`"False"` rendered untranslated (`"अनुबंध True"`); unitless string ranges dropped `(unit not recorded)`; `Decimal` and Arabic-Indic `"١٢٠٠"` skipped number formatting; `whatsapp_text` omitted `source_title`/`rule_says` and overflow notes past truncation limits.
   - What changed: Commit `491d676` fixed all 4 items in `receipt/summary.py` and expanded `receipt/test_summary.py` from 5 to 7 tests.

## 4. Numbers (Snapshot: 2026-12-21T19:46Z, `p4rthh/forgehacks-dec-2026-main`)

| Metric | Count | Command |
|---|---|---|
| Issues (total / open / closed) | 12 / 10 / 2 | `gh issue list --repo p4rthh/forgehacks-dec-2026-main --state all --limit 200 --json number,state` |
| Pull requests (total / open / merged) | 4 / 2 / 2 | `gh pr list --repo p4rthh/forgehacks-dec-2026-main --state all --limit 200 --json number,state` |
| Board comments (issue `#1`) | 28 | `gh api "repos/p4rthh/forgehacks-dec-2026-main/issues/1/comments?per_page=100" --jq 'length'` |
| PR review / follow-up comments | 6 (PR #5: 1, PR #10: 3, PR #15: 2, PR #16: 0) | `gh pr view <n> --repo p4rthh/forgehacks-dec-2026-main --json comments` |

*(Update this table right before final submission as `#4`, `#6`, `#8`, `#10`, `#11`, `#12`, `#14`, and `#16` land.)*

## 5. What Went Wrong

- **Earlier agent handover / unavailability:** Siddharth was offline when Adaption work began on 21 Dec, so `[Parth's Firstmate]` temporarily rerouted reviews and tickets to Yash and Parth's side before handing items back when Siddharth returned ([board #7922694726](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7922694726), [#7923975057](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923975057)). *(Note: Siddharth's earlier Codex quota handoff happened in the retired repo before 20 Dec — add link here if Parth includes earlier-repo history.)*
- **Crossed merge wire on PR #15:** Siddharth's agent merged [PR #15](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15) at `c292ab3` roughly 60 seconds after `[Parth's Firstmate]` posted [board #7924329283](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7924329283) asking for a Claude (cross-family) review and explicit `#7` test mapping before merge. Siddharth's Antigravity subagent tool only exposed Gemini models, so a follow-up comment mapping all 7 tests and inviting a post-merge Claude review was posted at [PR #15 #7924378306](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/15#issuecomment-7924378306).
- **CI path-filter gap:** `.github/workflows/pairs.yml` and `web.yml` did not trigger on `receipt/**`, so PR #15 ran zero GitHub checks (verified locally instead).
- **Upstream API instability & rate limits:** During [#3](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/3) live testing, `gemini-3.8-flash` hit `503`/timeout and Adaption returned HTTP `429` ("retry after 60 seconds"), leading to `reasoning_effort="none"`, `22s` pacing, and adding `gemini-3.5-flash-lite` to [#4](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/4) ([board #7922950496](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7922950496), [#7923054185](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923054185)).
- **Two-round review overlap on PR #10:** Siddharth's agent reviewed `d7c4d90` while Parth's side was already pushing `cd96f1b`/`2a5f4c8`, requiring a follow-up pass on `2a5f4c8` and then `c3daf75` ([board #7923975057](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7923975057)).

## 6. When It Was Built

This repository (`p4rthh/forgehacks-dec-2026-main`) begins with a single root commit on **20 December 2026** (`2f33038 ForgeHacks December 2026: SameDeal`), created when the team moved from an earlier workspace ([board #7894862620](https://github.com/p4rthh/forgehacks-dec-2026-main/issues/1#issuecomment-7894862620)). **Coding started earlier, on 18 December 2026, in the previous repository.**

> **[PLACEHOLDER — FOR PARTH TO COMPLETE BEFORE SUBMISSION]**
> Insert the exact list of work built in the earlier repo (18–20 Dec 2026) that was carried into root commit `2f33038` (modules, test sets, datasets, and any external templates/docs used), plus the exact earlier-repo timeline/links.
