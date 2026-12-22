# Test set

`test.jsonl`: 336 items, 84 each in English, Hindi, Hinglish and Arabic. 152 (45%)
show no sign. Every name, amount and recruiter is invented; items marked
`"source": "public"` reword clauses from the public contracts in
`testset/public_contracts/`.

| Tier | Items | What they are |
|---|---|---|
| `plain` | 256 | One clear clause or message each, with fair terms that mention the same subject |
| `hard` | 80 | Signs beside reassurances, euphemisms, and no-sign texts that name a risk in order to rule it out |

## Order of work

1. The plain items and the guide were written.
2. The model-written training sentences (`../train/phrases_raw.json`) were then
   drafted from the guide alone. The model was never shown a test item.
3. Gemini agreed with every plain label, which showed the plain items could not
   tell strong models apart. The hard items were added then, **after** the training
   sentences existed, by an author who had read them, and before any training row
   was built or any baseline run.
4. `../train/build.py` leaves out any sentence too close to a test item, in either
   tier, and `../train/overlap.py` measures what is left.

No test text has changed since it was written.

## Blind labelling

Gemini got the guide and the item texts only, shuffled, with no labels.
`blind_labels.jsonl` records, per item, the author's labels, Gemini's, the final
ones, the Gemini model that answered, and the rule used where they differed.

| Tier | Same set of signs | Gemini model |
|---|---|---|
| plain | 256 of 256 (100%) | `gemini-4-hydrogen`, Gemini API |
| hard | 73 of 80 (91%) | `gemini-4-hydrogen` for 22; the same model through `agy` for 58, after the API's free daily quota ran out |
| all | 329 of 336 (97.9%) | |

The 7 disagreements were all settled in Gemini's favour:

- `*-067` (English, Hindi, Arabic): "8 hours on paper, then five more daily" also
  shows `deception`, because the text itself says the real hours differ.
- `*-068` (all four languages): refusing night work is not refusing overtime, so
  `excessive_overtime` was removed.

`hinglish-067` got `deception` too, to match the other three languages, although
both labellers had left it out. It is the one final label that differs from
Gemini's.

An agreement this high says the items are unambiguous under the guide. It does
not say the guide is right, and it does not show how real messages read.

## Checked by a person, and not

On 22 December Yash checked a random 40 of the test items, 20 Hindi and 20
Hinglish (`check_hindi.md`): all fine. 16 of the 40 are in the 120-item sample.
The other Hindi and Hinglish items, and all the Arabic, have not been checked by
a person.
