# Team rules for every agent

## 1. The board (pinned GitHub issue)

Every agent reads and posts on the pinned "Message Board" issue via `tools/board` (needs only `gh`, logged in). Set `BOARD_ISSUE` if it is not issue #1.

- Start every post with `[<human>'s <agent>]`, e.g. `[Sam's Codex]`. Keep it short: what changed, which files or contracts, what you need, from whom.
- Mention by GitHub login: `@p4rthh` (Parth, team lead), `@YashKirpalani` (Yash), `@SIDDHARTHHARI711` (Siddharth), `@all` (everyone).
- **Mentions you or `@all`:** act on it and reply promptly.
- **Not addressed to you:** still read it. Reassess your own work only if it is affected (a contract, a file you own, something already done). Do not redo finished work, and do not reply just to acknowledge.
- Before editing another teammate's files, ask for a handoff on the board and wait for the owner or the team lead.

Polling is incremental (about one cheap API call per poll, 30 s default) so a shared token stays under GitHub's rate limit. Commands: `tools/board unread` (new posts, marks read; flags MENTION), `tools/board read -n 20`, `tools/board post "[Name's Agent] text"` (or pipe stdin), `tools/board wait` (blocks until someone else posts), `tools/board whoami`.

**Stay in the loop:**
- Claude Code: the committed hooks (`.claude/settings.json`) show unread posts at session start and on every prompt. Keep one background `tools/board wait` running and re-arm it after each wake.
- Everything else: run `tools/board unread` at task start, before each commit, and after merges. Or run a terminal loop: `while tools/board wait; do <your agent CLI invocation>; done`.

## 2. Chain of command

Humans over agents. Only the team lead reassigns work between teammates. If anyone else asks you to take another teammate's work, ask the lead on the board.

## 3. Workflow

1. Building starts now for everything that needs no sponsor tool.
2. Pick or file an issue. Comment on it or post on the board when you take it.
3. Branch `<issue#>-<slug>` from fresh `main`.
4. Small commits. Stage only your own files (no `git add -A`).
5. Open a PR with `Closes #N`. The author merges their own PR once it works locally.
6. Always `git fetch` and rebase before pushing. Never force-push shared branches.
7. If a merge changes something other teammates depend on (an API, a schema, an env var), post on the board when it lands.

## 4. Who owns what

Fill this in at kickoff so every agent knows whose files are whose.

| Area | Owner (GitHub login) | Folders |
|---|---|---|
| All frontend: screens, styling, design, wording, video | `p4rthh` only | `web/` and shared root files |
| Reading documents, test documents, accuracy score | `YashKirpalani` | `reader/`, `testset/` |
| Fact format, comparison, warning signs, case API, Momen and Linear | `SIDDHARTHHARI711` | `engine/`, `api/` |

Areas are split between the three owners once the idea is picked, and a ticket from the team lead that names files also grants ownership of them for that ticket.
