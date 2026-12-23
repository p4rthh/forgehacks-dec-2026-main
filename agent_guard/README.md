# agent_guard: code first, then tools and the model

One guard for both agents (#68). Plain Python, standard library only. It calls no model and no
network: it is handed the call to make and decides whether it happens, with what, and what is taken
from the answer. Only what is on a list is allowed. When in doubt, code writes the brief alone, or
the fact stays "Cannot verify".

```
untrusted input -> check, clean, reduce -> model picks ONE allowed step -> check the step
  -> tool runs -> check the result -> ... -> code decides and writes the output
```

`case_agent/` runs behind it. `agent/` has its own gate (`agent/gate.py`) and is wired to this guard
by its owner; this folder does not change it.

## For a caller

```python
from agent_guard import Guard, CHECK_AGENT, CASE_BRIEF

g = Guard(CHECK_AGENT, readers=("adaption:qwen3.5-397b", "gemini:gemini-3.5-flash-lite"))  # one per run
```

| Call | Returns |
|---|---|
| `g.may_call("provider:model")` | `bool`. Ask before every model call; a yes counts toward the limit |
| `g.document_data(text)` | the cleaned text as a JSON data field, or `None`: send nothing |
| `g.reply_ok(answer)` | `bool`. Size and strict JSON; a caller keeps its own field checks |
| `g.step(name, arguments, tools)` | the arguments of a call that may run, or `None` |
| `g.ask(model, tools, timeout)` | one model turn: `[{"id", "name", "arguments"}]`, any text thrown away |
| `g.instruct(Code(...))`, `g.offer(data)`, `g.answer(id, result)` | what the model is sent |
| `g.search(search, query, seconds)` | a hosted search, under the model-call rules |
| `g.refuse(step, rule)` | count something the caller's own check refused |
| `g.dropped` | `True` after 3 refused steps: code finishes |
| `g.record()` | the run record below |

Also: `clean_text`, `looks_like_instruction`, `mixed_scripts`, `plain_text`, `strict_json`,
`check_shape`, `matches_schema`, `bounded`, `Sealed`.

The limits are the frozen `Policy` values in `guard.py`. No request, document or model can change
them.

## The run record (rule 22)

```json
{"version": 1, "agent": "case_brief", "model_calls": 3, "refused": 1, "dropped": false,
 "steps": [{"step": "model_call", "allowed": true, "rule": null},
           {"step": "read_fact", "allowed": true, "rule": null},
           {"step": "unknown", "allowed": false, "rule": 7}]}
```

`step` is a tool name from the agent's list, or `model_call`, `document_text`, `reply`,
`tool_result`, `output_item` or `unknown`. `rule` is the number below. There are no sentences and no
text from a case, a document or a model. The list keeps the first 100 steps; `refused` counts all.

## Rules, code and tests

Tests are in `test_guard.py` unless another file is named. `agent_guard/attacks.py` holds the
invented attacks: 53 texts in English, Hindi, Hinglish and Arabic and 28 hostile model scripts.

| Rule | Code | Test |
|---|---|---|
| 1 type, length, count, nesting | `checks.py`; `api/case_brief.py` for requests | `InputRuleTests`; `api/test_case_brief.py` |
| 2 clean text, mixed look-alikes | `text.py` `clean_text`, `mixed_scripts` | `test_cleaning_keeps_hindi_and_arabic_and_drops_what_hides`, `test_hidden_characters_are_removed_before_text_is_sent` |
| 3 only code instructs | `guard.py` `Code`, `instruct` | `test_only_code_may_instruct_and_data_must_be_on_the_list` |
| 4 model gets choices, numbers, aliases | `guard.py` `_sendable`; `case_agent/agent.py` `_words` | `test_no_attack_in_a_case_reaches_the_model_or_the_brief` |
| 5 document text as a cut-off data field | `guard.py` `document_data` (too long: not sent) | `test_ordinary_text_is_not_flagged_and_is_sent_as_one_data_field` |
| 6 instructions to an AI are flagged | `text.py` `looks_like_instruction` | `TextAttackTests` |
| 7 listed tools, exact arguments, real refs | `guard.py` `step`; `case_agent/agent.py` `_Tools`; `brief.py` `write_section` | `ModelAttackTests` |
| 8 a model sets no value, warning, source or sentence | `case_agent/brief.py` `Builder` | `test_a_hostile_model_changes_nothing`; `case_agent/test_case_agent.py` |
| 9 order and state | `guard.py` `step`; `case_agent` read-before-write | `test_nothing_runs_after_finish_and_a_dropped_model_is_not_asked`, `test_the_same_call_cannot_go_round_for_ever` |
| 10 no tool reaches outside | the tool lists in `guard.py` | `test_the_tool_lists_are_fixed_and_none_reaches_outside` |
| 11 text beside a call is dropped | `guard.py` `ask` | `test_text_beside_a_call_is_thrown_away` |
| 12 tool results are untrusted | `guard.py` `answer`, `search`; `case_agent/sources.py` `look_up` | `ToolResultAttackTests` |
| 13 cases stay apart | `case_agent` aliases; a new `Guard` per run | `CaseSeparationTests` |
| 14 code writes every sentence | `case_agent/brief.py`, `text.py` | `case_agent/test_case_agent.py` |
| 15 output checked again | `case_agent/brief.py` `check_output` | `test_a_sentence_that_does_not_match_the_case_is_removed_just_before_returning`, `OutputTests` |
| 16 no verdict words or recruiter name, draft | `case_agent/text.py`, `check_output` | `case_agent/test_case_agent.py` |
| 17 plain text output | `text.py` `plain_text` | `test_output_text_cannot_act_as_markup_link_or_formula` |
| 18 hard limits | `Policy`, `run_slot`; per visitor in `api/limits.py` | `GuardRuleTests`; `case_agent` `LimitTests`; `api/test_case_brief.py` |
| 19 keys, fixed address, no redirect | `case_agent/sources.py` `open_fixed` | `test_the_fixed_address_is_https_and_a_redirect_is_refused`, `test_a_failed_model_call_leaves_no_key_behind` |
| 20 codes and counts only | `guard.py` `_note`, `record` | `assert_record`, run for every hostile model |
| 21 a real case reaches no model | `guard.py` `model_allowed`, `invented.py` | `test_a_real_case_reaches_no_model_whatever_it_says`, `test_a_real_upload_goes_only_to_the_companies_that_read_it` |
| 22 run record | `guard.py` `record` | `assert_record` |

`OneWayInTests` fails if code in `case_agent/` adds its own way to the network or calls a model
itself. The real model and search are `Sealed`: only the guard can open them.

## What is not covered

- **The instruction flag is a list of patterns.** New wording, other languages, other encodings and
  text inside pictures can pass. Nothing relies on it alone: what a model may see, ask for and write
  is limited by the lists whether or not a text is flagged. The Hindi and Arabic patterns have not
  been checked by a native speaker.
- **Look-alike letters** are watched between Latin, Cyrillic, Greek and Armenian only.
- **`agent/` is not behind this guard until it is wired in.** `OneWayInTests` does not read `agent/`.
- **Invented cases** are only those in `case_agent/samples.py`. The guard knows no invented
  documents for `check_agent`, so there every upload counts as real.
- **Cost** is bounded by the number and size of calls, not counted in money.
- **Per visitor limits** are the service's (`api/limits.py`). The command line has none.
- `python -m case_agent.sources upload`, a developer's command, sends the public passages to the
  hosted search without the guard.
- `open_fixed` uses the machine's proxy settings if it has any.
- **Screens** must still show the text as text. `plain_text` neutralises angle brackets, script
  links and formula starts, not every markup a screen might read.
- All tests use fake models. No attack has been run against a live model.
