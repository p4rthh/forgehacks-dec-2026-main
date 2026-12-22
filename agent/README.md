# The disagreement agent

SameDeal reads each document twice. When the two readings disagree, a fact becomes "Cannot verify". This agent takes those facts, and only those, and chooses what to do next.

**Off by default.** Set `SAMEDEAL_AGENT=1` on the check server to turn it on.

## What it does

A planner model sees every open fact of a document, both readings with their quotes and the steps already taken. Once per round it picks one tool for each open fact:

| Tool | What happens |
|---|---|
| `reread_line` | One reader reads larger, higher-resolution sections of every page again, for the disputed facts only. Each reader does this once; its answer counts for every open fact |
| `try_another_model` | A third model, from a company neither reader belongs to, reads the document |
| `translate_back_and_compare` | Checks whether two quotes say the same thing. Advice only |
| `ask_for_new_photo` | Ends with a request for a clearer photo of one page |
| `stay_cannot_verify` | Ends. The fact stays "Cannot verify" |

## Who decides

Code in `rules.py`, never a model. A fact becomes `read` only when:

1. readings from two different companies agree under `reader/verifier.py`, each with a quote and each passing its checks. Where the verifier cannot check a quote at all (who pays recruitment fees, the passport, deductions), the quote must also name the term. A number needs a unit, and a reading that failed its checks still objects when the figures in its quote do not support the value;
2. neither of those two companies ever answered differently for that fact; and
3. no other reading still says something else. "Not stated" from a whole page counts as something else, and so does a second look that names another value or finds nothing on any page, even if it fails the checks.

So a third reading can never outvote a reader, repeated reads by one company count once, and a reader that changed its mind cannot be one of the two. A company is who trained the model (`config.py`): Adaption serves several.

A model that fails, times out, is rate limited or leaves a fact out of its answer gives **no reading**. It is never read as "not stated". A rate limited provider is not asked again in that check. Adaption allows 25 requests a minute for one account across all models, which is why the planner is asked once per round and not once per fact.

## Limits

Set in `config.py`: 4 rounds (so 4 steps per fact), 24 steps per document, 2 quote comparisons per document, 60 seconds for the whole check, 35 seconds per call, and 10 seconds always kept back from the API's 145 so the normal result is sent in time. Unfinished facts are returned as the two readings left them.

## In the response

`agent_trace` is an optional field: one entry per disputed fact with `document`, `fact`, `status`, `steps` (`step`, `action`, `reason`, `outcome`) and sometimes `new_photo_page`. All of its wording is fixed text in the code, so it carries no document text and nothing a model wrote. Nothing is written to disk. In fixture mode the trace is the invented one in `demo_trace.json` and no provider is called.

## What it does not do

- Recruiter facts are left as they are.
- It needs what each model said, so it does not run on a result served from the demo readings cache.
- There are no text positions on the page, so "rereading the line" means rereading every page in two overlapping halves.

## Checking it

`python -m pytest agent` runs offline with fake models. `python -m agent.evaluate --live --cases H01 --out <dir>` runs the real models on `testset/hard`, records the two readings once and reports before and after on those same readings. It spends credits.
