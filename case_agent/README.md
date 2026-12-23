# Case brief agent

Prepares a **draft** brief about one shared case for a support group helper, in English and Hindi.
The helper edits and approves it. The agent has no tool that sends, posts, emails or files anything.

## How it works

A model picks its next step through seven tools: `read_fact`, `read_warning`,
`list_related_cases`, `compare_cases`, `look_up_source`, `write_section`, `finish`.

Every model call, tool call and hosted search goes through [`agent_guard`](../agent_guard/README.md),
which decides whether it may happen. A model is asked only about the invented cases in `samples.py`;
any other case is written by code alone.

**The model never writes a sentence.** It chooses which facts, warnings, sources and questions go
in; code writes every sentence in both languages from the stored case (`text.py`). A check on free
text could pass a reversed claim such as "the worker keeps the passport" when the case says the
opposite. The cost is that the wording is fixed.

Code checks every item and removes, and counts, any that fails:

- the model has read the fact or warning the item is about;
- each value matches the case exactly;
- a cited passage is about that warning and is quoted word for word (the whole stored passage is printed;
  corridor rules support only fee and passport warnings);
- a pattern lists exactly the related cases with the same change;
- a fact that could not be verified appears only as a question for the worker (a warning already
  stored for it is still shown).

Code then adds what the model left out: every warning, every change, a question for every
unverified fact, the pattern, and the two basic documents. Each sentence has `ids` (case, fact,
warning) and `by` (`agent` or `code`).

If the model fails, is rate limited or times out, the brief is built by code alone
(`run.outcome = "model_failed"`). The same happens after 3 refused steps, or when the guard does not
allow a model (`"model_dropped"`). Limits: 60 tool calls, 80 model calls and searches, 150 seconds,
30 seconds per model call, 4 runs at once. `run.guard` is the guard's record of what was allowed.

## Input

One JSON object. A case uses the field names of `SharedCase` and `SavedCaseDetail` in
[`web/src/lib/momen/types.ts`](../web/src/lib/momen/types.ts).

```json
{
  "case": {
    "id": 102,
    "openedOn": "2026-12-15",
    "country": "SA",
    "contractLanguage": "ar",
    "invented": true,
    "status": "new",
    "facts": [],
    "warnings": [],
    "recruiter": { "name": "Invented Gulf Manpower", "licence": "B-0000/INVENTED/101" }
  },
  "matches": []
}
```

| Field | Value |
|---|---|
| `country` | `SA`, `QA`, `KW`, `OM`, `AE` |
| `contractLanguage` | `en`, `hi`, `ar` |
| `status` | `new`, `in_progress`, `closed` |
| `facts`, `warnings` | as `getCase(id)` returns them; no quotes are needed |
| `recruiter` | only when the worker agreed to share it |
| `matches` | the other shared cases from `recruiterMatches(id)`, each loaded in this same shape |

`invented` must be true for `run_agent`, so a model never sees another case. `code_brief(data)`
also takes a case with `invented: false`, takes no model, and writes the whole brief by code
(`run.outcome = "code_only"`). The brief says it is an invented example only when the case and
every case it is linked to are.

The check service offers this as `POST /api/case-brief` ([`api/README.md`](../api/README.md)).
There the model is used only when every case in the request is one of the invented cases in
`samples.py`: code compares the values itself and does not trust the `invented` flag. The same
holds for the "Invented example" notice and `invented` in its reply.

Other fields are ignored (the service refuses them). Values and units that are not numbers,
booleans, listed choices or listed job titles are dropped on the way in.

A worker can overwrite their own shared case, so the engine compares the saved values again. A saved
"same" or "changed" that the values contradict becomes "could not be verified", and a saved "worse"
or "better" that they do not support becomes "not clear which is better".

A related case counts only if it names the same recruiter or licence and was saved on or before
this case. The brief calls it a **possible match** and never names the recruiter. "The same change"
means the same term was changed in the same direction, or left out; where no direction is known,
both sides must be identical.

## Run

```sh
python -m case_agent.run case.json          # prints the brief as JSON
python -m case_agent.run --samples out/     # six invented cases
```

```python
from case_agent.agent import adaption_model, run_agent
from case_agent.brief import approve, as_text

brief = run_agent(data, adaption_model(key))      # status "draft"
print(as_text(brief, "hi"))
approved = approve(brief, "helper's name")        # a person, after editing
```

| Environment variable | Use |
|---|---|
| `ADAPTION_API_KEY` | model calls; without it the code-only brief is made |
| `SAMEDEAL_SOURCES_DATASET_ID` | optional: find passages with Adaption's hosted file search |

The brief is for the support group only. It holds case ids and is not a public result.

## Sources

`look_up_source` takes the number of a warning; code writes the search query. It returns only
passages already in this repo: the ILO indicator quotes in
`engine/warnings.py` and the official rules in `engine/corridor_rules.json`.

With `SAMEDEAL_SOURCES_DATASET_ID` set, it uses Adaption's hosted file search and keeps only
passages that appear word for word in the local source. Without it, or on any failure, a local
word-overlap lookup is used (`run.searches` says which). Upload the passages once with
`python -m case_agent.sources upload`, and again after they change. A hosted search is itself a
model request and counts toward the rate limit.

## Hindi

Every Hindi string is marked `# REVIEW`. None has been checked by a Hindi speaker yet. Quoted
official passages and job titles stay in English.
