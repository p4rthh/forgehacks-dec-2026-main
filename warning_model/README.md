# Warning-sign model

Takes one contract clause or recruiter message in English, Hindi, Hinglish or
Arabic and lists the forced-labour warning signs its words show, each with the
exact words that show it:

```json
{"signs": [{"label": "debt_bondage", "quote": "recovered from your salary"}]}
```

A sign is a reason to look closer. It is not a finding about an employer or a
recruiter, and an empty list does not say a job is all right. The model never
decides what changed between two documents; `engine/` does that.

Eight signs, each tied to a section of the ILO indicators of forced labour
(2025), are in `labels.py`. [`guide.md`](guide.md) says what counts.

## The code check

`check.py` sits around any model. A sign is dropped unless its quote stands in the
input as whole words, at least two of them. A reply that cannot be read, holds two
different answers, or was cut off is reported as `unavailable`, never as "no sign".

```python
from warning_model.check import build_short_prompt, check_text
from warning_model.models import chat_completions

model = chat_completions("local", "http://127.0.0.1:8080/v1", api_key_env=None)
check_text("Your passport stays with us until you finish two years.", model, build_short_prompt)
```

## Files

| Path | What it is |
|---|---|
| `testset/` | 336 labelled items, the blind-label record, 40 Hindi items for a person to check |
| `train/train.jsonl` | 2,400 prompt and completion rows |
| `train/phrases_raw.json`, `train/curation.json`, `train/build.py` | the sentences a model wrote, the corrections, and the code that builds the rows |
| `train/plan.py` | upload the rows and ask for recommended settings |
| `train/merge_lora.py` | add the downloaded adapter into the base weights without loading the whole model |
| `run.py`, `score.py`, `results/`, `results.md` | run a model over the test set, score the saved replies |

```sh
python -m unittest warning_model.test_check warning_model.test_data   # offline
python -m warning_model.train.build && python -m warning_model.train.overlap
python -m warning_model.run adaption:qwen3.5-397b                     # needs ADAPTION_API_KEY
python -m warning_model.run gemini:gemini-3.5-flash-lite              # needs GEMINI_API_KEY
python -m warning_model.score --sample 120
```

## Training data

The sentences were written by `qwen3.5-397b` on Adaption from the guide alone
(`train/draft_phrases.py`), then read and corrected by the author
(`train/curation.json`). The model never saw a test item. `train/build.py`
composes the sentences into messages and clauses offline: 600 rows per language,
220 of them with no sign, and sentences too close to a test item left out.

Overlap with the test set: no exact match and no near-duplicate. The closest
pair shares 36% of its five-letter runs; the highest share of one text's runs
found inside the other, counted against the shorter of the two, is 64%.

The rows are built from a limited number of sentences (938 different quoted
sentences, reused up to six times), so the model sees less variety than 2,400
rows suggests. Hindi and Hinglish rows are marked `REVIEW`; no person has
checked the Hindi or the Arabic in the training rows.

## Results on the test set

Models that cannot take all 336 items are compared on one fixed sample of 120
(30 per language, 40 of them hard; `--sample 120`). Full tables per sign and per
language are in [`results.md`](results.md).

| Model | Items answered | Exactly right set of signs | Signs missed | Signs wrongly added | No-sign items flagged | Hard items exactly right |
|---|---|---|---|---|---|---|
| `qwen3.5-397b` on Adaption | 120 | 111/120 (92%) | 8/73 (11%) | 1 | 1/56 (2%) | 35/40 (88%) |
| `gemini-3.5-flash-lite` | 25 | 25/25 (100%) | 0/17 (0%) | 0 | 0/9 (0%) | none asked |
| Qwen3.5-2B, untrained, on a laptop CPU | 118 | 50/118 (42%) | 51/73 (70%) | 46 | 22/54 (41%) | 8/40 (20%) |
| Passport rule of `api/scam_check.py` | 120 | 54/120 (45%) | 71/73 (97%) | 3 | 3/56 (5%) | 18/40 (45%) |
| Passport rule, all 336 items | 336 | 155/336 (46%) | 197/208 (95%) | 5 | 5/152 (3%) | 37/80 (46%) |

- **The large model is strong, not perfect.** `qwen3.5-397b` got 95% of the plain
  items exactly right and 88% of the hard ones. Its 8 missed signs include four
  visa loans taken back from salary, where it marked the debt and not the pay.
- **The untrained 2B is not usable:** it misses most signs and flags 4 in 10 texts
  that show none. The 4B is better but still flags too many; see
  [the training result](#training-result).
- **`gemini-3.5-flash-lite` is unfinished:** it reached its daily free limit after
  25 items of the sample, none of them hard, Hindi or Hinglish. Its row cannot be
  compared with the others.
- The passport rule is the only plain rule in the project and covers one sign of
  eight. It is a floor, not a rival.

These are invented texts, written and labelled by one model and checked by
another. They do not show how real messages will go.

To finish the flash-lite row once its limit resets:
`python -m warning_model.run gemini:gemini-3.5-flash-lite --sample 120 --per-minute 10`.

## Training

One run, on 22 December: `Qwen/Qwen3.5-4B`, `max_iterations=1`, the recommended
settings, no augmentation, the 2,400 rows unchanged. It took 17 minutes (21 steps,
one epoch). Adaption's win rate was 0.48 against its target of 0.7. Training loss
was 0.31 at the first step and 0.07 at the last; evaluation loss went from 0.23 to
0.07. The adapter is 80.7 MB and is not in the repo. The Adaption website showed
1,000 credits before the run and 1,000 after it, so it showed no charge.

On 21 December AutoScientist listed `Qwen/Qwen3.5-2B` and `Qwen/Qwen3.5-4B` (LoRA),
and not `Qwen3.5-0.8B` or `gemma-3-4b-it`. Recommended for both Qwen sizes:

| Setting | Value |
|---|---|
| training type | LoRA, r 16, alpha 32, dropout 0, all linear layers |
| epochs | 1 |
| learning rate | 1e-5, cosine, floor 0.1, warm-up 0.03 |
| batch size | `max` |
| gradient clip, weight decay | 1.0, 0 |

Leave the settings to AutoScientist, as its documentation advises, and launch with
`max_iterations=1` (the default is 3) so the first run is the smallest one. Read the
credit balance before and after: that is the price.

**Which model.** `Qwen/Qwen3.5-4B` was chosen for accuracy. That was a judgement
made before training, when the 4B had only been timed.

Measured on an i5-1340P laptop with llama.cpp on 2 threads, `Q4_K_M`, other jobs
running; median seconds per message, stock untrained weights:

| Model | File | Short prompt (what a trained model gets) | Long prompt (with definitions) |
|---|---|---|---|
| Qwen3.5-2B | 1.3 GB | 7 s (8 messages) | 13 s (154 messages) |
| Qwen3.5-4B | 2.7 GB | 20 s (4 messages) | 38 s (4 messages) |

The hosted `qwen3.5-397b` answered the same kind of message in about 1.4 s, so on
this laptop a small model is not the faster choice. What it can offer is that the
message never leaves the machine and costs nothing per call.

## Training result

**Training did not clearly help.** The same 120 items, on a laptop, `Q4_K_M`,
temperature 0. The short prompt is the one the training rows use; the long one adds
the definitions. A reply that cannot be read counts as not right.

| Measure | untrained, short prompt | trained, short prompt | untrained, long prompt | trained, long prompt |
|---|---|---|---|---|
| Exactly right set of signs, of 120 | 66 | 69 | 83 | 78 |
| Hard items exactly right, of 40 | 17 | 21 | 24 | 22 |
| English, of 30 | 20 | 21 | 25 | 23 |
| Hindi, of 30 | 18 | 18 | 23 | 21 |
| Hinglish, of 30 | 16 | 16 | 17 | 17 |
| Arabic, of 30 | 12 | 14 | 18 | 17 |
| Signs missed, in readable replies | 24/69 | 24/70 | 9/73 | 11/70 |
| Signs wrongly added | 41 | 39 | 28 | 32 |
| Texts with no sign that were flagged | 24/55 | 25/55 | 25/55 | 28/55 |
| Replies that could not be read | 4 | 3 | 1 | 3 |

- **With the short prompt** the trained model is right on 7 items the untrained one
  got wrong, and wrong on 4 it got right (`ar-052`, `hi-006`, `hinglish-011`,
  `hinglish-040`). A net gain of 3 in 120 is too small to call a gain.
- **With the long prompt** the trained model is worse: right on 1 item the untrained
  one got wrong, and wrong on 6 it got right.
- **Against the untrained model with the long prompt,** the trained model with the
  short prompt is better on 8 items and worse on 22.
- **Worse after training** (short prompt, missed/present): debt bondage 3/11 to
  7/11, withholding of wages 5/11 to 6/12, and deception added wrongly 6 times
  instead of 2.
- **Better after training:** isolation 7/8 to 5/10 missed, restriction of movement
  added wrongly 7 times instead of 13, hard items 17/40 to 21/40.
- **Every version flags about half the texts that show no sign.** The app keeps
  using the large model.

The test texts are invented, written and labelled by one model and checked by
another. Yash checked a random 40 of the test items (20 Hindi, 20 Hinglish) and
found all fine; 16 of them are in the 120-item sample. No person has checked the
rest of the Hindi and Hinglish, or any of the Arabic. 3 of 200 training labels
looked wrong when another model reviewed them (1.5%).

The fourth run, trained with the long prompt, was not in the plan. It was added
after the first three had been seen, to compare both prompts like for like.

## Scoring before and after training

Serve one model at a time. Different names keep the replies apart:

```sh
python -m warning_model.run local:4b-untrained --url http://127.0.0.1:8080/v1 --workers 1 --sample 120 --prompt short
python -m warning_model.run local:4b-trained   --url http://127.0.0.1:8080/v1 --workers 1 --sample 120 --prompt short
python -m warning_model.score --sample 120
```

Run both again without `--prompt short` for the long prompt. The runs above used
llama.cpp build b13614 as `llama-server -c 4096 -np 1 -n 1024 -t 8 --reasoning off`,
with `models.TIMEOUT_SECONDS` raised from 60 to 600 for a laptop CPU. On an
Intel Core Ultra 7 155U a short-prompt reply from the 4B took about 8 seconds
(median).

## Turning the adapter into a local model

1. `client.autoscientist.download(run.id)` and unpack the archive. Adaption's
   documentation shows no endpoint that serves it.
2. `python -I warning_model/train/merge_lora.py BASE ADAPTER MERGED`, where `BASE`
   is a download of `Qwen/Qwen3.5-4B` (9.3 GB). It needs `torch` and
   `safetensors`, and does the same sum as PEFT's `merge_and_unload` one tensor at
   a time, for a laptop without the memory to load the model. It was not compared
   against PEFT's own output. The adapter names `togethercomputer/Qwen3.5-4B` as
   its base, which is not public, so that could not be compared with Qwen's release
   either. Merging first avoids an
   [open llama.cpp problem](https://github.com/ggml-org/llama.cpp/issues/33843)
   with loading Qwen3.5-family adapters on their own.
3. Convert the merged model with llama.cpp's `convert_hf_to_gguf.py` and quantise
   it to `Q4_K_M` with `llama-quantize`.
4. `llama-server -m model.gguf --reasoning off --host 127.0.0.1 --port 8080`,
   then call it as in the snippet above.
