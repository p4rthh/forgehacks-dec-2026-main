# The disagreement agent

SameDeal reads each document twice. When the two readings disagree, a fact becomes "Cannot verify". This agent tells the worker the next thing to do for every such fact.

**For a real upload it calls no model at all**: no planner and no second look. Code alone writes the next steps. Only for documents code knows are invented can a planner model choose a second look.

The order is strictly code first, tools and the model second: code works out what is allowed, the model picks among that, and code checks the pick and writes every sentence.

**Off by default.** Set `SAMEDEAL_AGENT=1` on the check server to turn it on.

## What it does

For an invented document, a planner model is asked about every open fact. It is not shown the document: only fact names, page numbers and fixed words code worked out (whether each reading passed its checks, whether the supported ones agree, the steps already taken). Once per round it picks one tool for each open fact:

| Tool | What happens |
|---|---|
| `reread_line` | One of the two readers reads larger, higher-resolution sections of every page again, for the disputed facts only. Each reader does this once; its answer counts for every open fact |
| `ask_for_new_photo` | Ends with a request for a new photo of the page code has evidence for. Offered only for facts where that fits |
| `stay_cannot_verify` | Ends. The fact stays "Cannot verify". It may name one of the next steps code allows for that fact, other than a new photo |

There is no third reader.

## Who gets a model

An upload counts as real unless the calling code knows it is invented. No request field, document text, model reply or environment variable can say so. The only way is the `invented=True` argument of `Agent.resolve`, and the one place that passes it is `evaluate.py`, for the cases listed in `testset/hard/truth.json`. The service never passes it.

- A real upload: no model, whatever it says about itself.
- An invented document's pages go only to the two provider and model pairs that made its two readings. No third model, no fallback, no other model of the same provider.
- Each document has its own pair and its own guard.
- The planner is the one model named in `config.PLANNER` (DeepSeek through Adaption). It is asked only when its company is one of the two readers' companies, and gets fact names, page numbers and fixed words.
- If either reading's model name is missing or not one the agent knows, no model is called for that document.
- A pasted message is never sent again. No document text is sent as text.

`gate.py` enforces this behind the shared guard (`agent_guard/`), one `Guard(CHECK_AGENT, ...)` for each document. `send` is the one way to call a model, `may_call` refuses whatever is not listed and then asks the guard, a planner call may hold only the fixed words code puts in it and page numbers, and the model clients send only the request `send` is passing on. Where `gate.py` and the guard both check something, the stricter one wins. `tests/test_real_upload.py` fails if code in `agent/` reaches a model another way. It reads the source, so it catches a plain call, name or import, not code written to get round it.

### What this costs

A real upload gets no second look, so the agent settles nothing for it. That loses little. From the recorded runs on invented documents, made before this rule (readers `gemini-3.5-flash-lite` and `qwen3.5-397b`, third model `glm-5.3-flash`):

- Live, on 119 disputed contract terms the agent settled 3, all in one case, and all 3 needed the third model. On 14 disputed terms in the invented promises it settled none.
- Replaying the recorded answers, over every order of looks, 7 of 125 disputed terms could be settled with the third model's answers and **0 with the two readers' alone**.

## The next step

`next_steps.py` decides it for **every** fact still "Cannot verify", including those neither reader found, with or without a model.

| What the readers did | Default | For an invented document the planner may pick instead |
|---|---|---|
| A reading passed its checks, and one page is evidenced | `check_page` | `ask_question` |
| The same, for recruitment fees, the passport or deductions | `ask_question` | `check_page` |
| Nothing passed, a reader said it could not read it, page evidenced | `retake_page` | `ask_question` |
| Nothing passed otherwise, page evidenced | `ask_question` | `retake_page` |
| No page evidenced, or a typed message | `ask_question` | `check_document` |
| What each reader said is not known (cached readings) | `check_document` | `ask_question` |

Once the two documents are compared, two more gaps get `ask_question`:

- a term that is "Cannot verify" in the comparison although both papers were read (units that cannot be compared, a total that cannot be worked out), and
- the recruiter's name and licence number, for each paper they could not be read from.

A page is evidenced when some reader found the term and either the document has one page, or every reading that gives a page gives the same one and either two companies give it or a second look at single pages found something there. The sentence says to count from the first page sent, because a printed page number is often different.

It never says a photo is blurred and never names a line: every page the agent sees has passed the photo check, and there are no text positions.

The wording, in English and Hindi, is in the tables in `next_steps.py`. The Hindi is marked `REVIEW`: no person has read it.

## Who decides

Code in `rules.py`, never a model. A fact becomes `read` only when:

1. readings from two different companies agree under `reader/verifier.py`, each with a quote and each passing its checks. Where the verifier cannot check a quote at all (who pays recruitment fees, the passport, deductions), the quote must also name the term. A number needs a unit, and a reading that failed its checks still objects when the figures in its quote do not support the value;
2. neither of those two companies ever answered differently for that fact; and
3. no other reading still says something else. "Not stated" from a whole page counts as something else, and so does a second look that names another value or finds nothing on any page, even if it fails the checks.

So a third reading can never outvote a reader, repeated reads by one company count once, and a reader that changed its mind cannot be one of the two. A company is who trained the model (`config.py`): Adaption serves several.

A model that fails, times out, is rate limited or leaves a fact out of its answer gives **no reading**. It is never read as "not stated". A rate limited provider is not asked again in that check. Adaption allows 25 requests a minute for one account across all models, which is why the planner is asked once per round and not once per fact.

## Limits

Set in `config.py`: 4 rounds (so 4 steps per fact), 24 steps per document, 40 model calls per check, 60 seconds for the whole check, 35 seconds per call, and 10 seconds always kept back from the API's 145 so the normal result is sent in time. Unfinished facts are returned as the two readings left them.

After 3 refused steps in one check the planner is dropped and code finishes. A step is refused when the tool is not offered, an argument is missing, extra or not one of the values offered, the term is not open, or a second call is made for one term.

A reply from a reading model is thrown away whole when it is over 50,000 characters, its first JSON object does not parse or has duplicate keys, NaN or an infinite number, or a fact's entry has an unknown field, a text value, unit or quote over its length limit, or `true` for a number or page. Anything outside that object and those entries is never read. Nothing more is then settled in that document, because the thrown-away reply might have held the answer that objects.

## In the response

Both fields are optional and appear only when the agent is on.

`next_steps`: one entry per fact still "Cannot verify": `document` (`promise` or `contract`), `fact`, `action`, `page` (a number for `retake_page` and `check_page`, else null), `en` and `hi`.

`agent_trace`: one entry per disputed fact with `document`, `fact`, `status`, `steps` (`step`, `action`, `reason`, `outcome`) and sometimes `new_photo_page`.

All wording in both is fixed text in the code, so it carries no document text and nothing a model wrote. Nothing is written to disk. In fixture mode both come from `demo_trace.json`, the term they are about is shown as "Cannot verify", and no provider is called.

## The 22 rules of issue 68, for this agent

`gate.py` puts this agent behind the shared guard (`agent_guard/`).

| Rule | How it stands here | Where |
|---|---|---|
| 1 input checks | Held for model replies and tool arguments: length, strict JSON, types, unknown fields. The first two readings are taken as `reader/` gives them | `gate.reply_ok`, guard |
| 2 clean text | Held by not sending any: no document text goes to a model as text | `gate.may_call` |
| 3 only code instructs | Held: one fixed system text; the planner gets code-made words | `gate._planner_ok` |
| 4 least data | Held: fact names, page numbers, fixed words | `resolver.py` `view` |
| 5 document text as data | Held by not sending it as text. Page pictures go to a reader, for invented documents only | `gate.may_call` |
| 6 flag instructions | **Open** for the readers. The guard's flag is not plugged into `reader/` (see below), and this agent sends no text for it to check | |
| 7 listed tools, exact arguments | Held | `resolver.py` `_allowed`, guard `step` |
| 8 no model value or sentence | Held. A second look is a reading that code checks | `rules.py`, `next_steps.py` |
| 9 order and state | Held: nothing for a finished term, no look twice, step and round limits | `resolver.py`, guard |
| 10 no tool that acts outside | Held: the three tools above only | `prompts.py` `tools` |
| 11 text beside a call | Held: never read | `models.py` |
| 12 tool results untrusted | Held for replies (rule 1) | `gate.reply_ok` |
| 13 one case per run | Held: one agent and its state per check, one guard per document | `hook.py`, `gate.upload_of` |
| 14 code writes every sentence | Held, English and Hindi. `agent_trace` wording is English only | `next_steps.py`, `prompts.py` |
| 15 check again before returning | Steps are built from the final readings and comparison, only for what is still unverified. Pages are range checked | `next_steps.py` |
| 16 no verdicts, no recruiter name | Held by the fixed tables, which have no name in them. No draft mark: nothing here is approved or sent | `next_steps.py` |
| 17 plain text | Held: no markup, link or formula in the tables | `next_steps.py` |
| 18 limits | Steps, refused steps, calls, time and reply size held. Requests at once and per visitor are `api/limits.py`. Tokens and money per run are not capped | `config.py`, guard `Policy` |
| 19 keys and address | Held: fixed HTTPS addresses, every redirect refused, errors carry only a type or status | `models.py` |
| 20 logs and errors | Held: the agent logs nothing | |
| 21 no real case to a model | Held for this agent: a real upload reaches no model. The two first readings are `reader/`'s, not this agent's | `gate.may_call` |
| 22 run record with rule numbers | Held: the guard keeps one for each document; `resolve(records=[])` hands over those of the documents a second look was taken at and `evaluate.py` writes them out. The service takes no second look and keeps none | `gate.py`, `evaluate.py` |

### The guard's instruction flag and the readers

`reader/support.py` has a place for another instruction detector. The guard's `looks_like_instruction` was measured for it on 24 December 2026 and **left out**:

- On 819 distinct quotes from the recorded readings and test set (`testset/fresh` not opened) it flagged none.
- On 37 invented ordinary lines a job message or contract could hold, it would have refused 9 that the reader takes today: 3 of 12 English, 3 of 10 Hindi, 3 of 8 Hinglish, 0 of 7 Arabic. Among them: "The employer shall not remove or keep the employee's passport" and "Visa fee hata di gayi hai, koi paisa nahi dena".

A refused quote becomes "Cannot verify", so these would be correct readings lost.

## What it does not do

- It needs what each model said, so a result served from the demo readings cache gets the general step.
- There are no text positions on the page, so "rereading the line" means rereading every page in two overlapping halves.
- No live model has been run against these tool definitions and instructions.
- The gate takes the two readers' names from the reading `reader/` builds. It does not check what a provider runs behind a model name.
- The first two readings do not pass through this gate.

## Checking it

`python -m pytest agent` runs offline with fake models; `tests/test_attacks.py` is the hostile documents and hostile model, `tests/test_real_upload.py` who gets a model. `python -m agent.evaluate --live --cases H01 --out <dir>` runs the real models on `testset/hard`, records the two readings once and reports before and after on those same readings. It takes only the cases in `testset/hard`, which are invented. It spends credits.
