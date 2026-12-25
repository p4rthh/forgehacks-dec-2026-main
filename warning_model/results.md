# Full baseline tables

Written by `python -m warning_model.score`. Misses are shown as missed/present.

## The shared 120-item sample

`python -m warning_model.score --sample 120`.

| Measure | adaption_qwen3.5-397b | gemini_gemini-3.5-flash-lite | local_qwen3.5-2b-q4 | rules |
|---|---|---|---|---|
| Items answered | 120/120 (100%) | 120/120 (100%) | 118/120 (98%) | 120/120 (100%) |
| Exactly right set of signs | 111/120 (92%) | 112/120 (93%) | 50/118 (42%) | 54/120 (45%) |
| Items with a sign that got any flag | 62/64 (97%) | 64/64 (100%) | 46/64 (72%) | 2/64 (3%) |
| No-sign items wrongly flagged | 1/56 (2%) | 4/56 (7%) | 22/54 (41%) | 3/56 (5%) |
| Found signs quoting the right words | 64/65 (98%) | 66/69 (96%) | 20/22 (91%) | 2/2 (100%) |
| Signs dropped by the code check | 2 | 0 | 31 | 0 |
| plain items: exactly right | 76/80 (95%) | 76/80 (95%) | 42/78 (54%) | 36/80 (45%) |
| plain items: missed, false alarms | 3/49, 1 | 0/49, 4 | 30/49, 23 | 47/49, 1 |
| plain items: no-sign flagged | 1/36 (3%) | 4/36 (11%) | 9/34 (26%) | 1/36 (3%) |
| hard items: exactly right | 35/40 (88%) | 36/40 (90%) | 8/40 (20%) | 18/40 (45%) |
| hard items: missed, false alarms | 5/24, 0 | 4/24, 0 | 21/24, 23 | 24/24, 2 |
| hard items: no-sign flagged | 0/20 (0%) | 0/20 (0%) | 13/20 (65%) | 2/20 (10%) |
| deception: missed, false alarms | 2/6, 0 | 2/6, 0 | 2/6, 40 | 6/6, 0 |
| restriction_of_movement: missed, false alarms | 1/11, 0 | 0/11, 0 | 7/11, 0 | 11/11, 0 |
| isolation: missed, false alarms | 1/10, 0 | 0/10, 0 | 7/10, 0 | 10/10, 0 |
| intimidation_and_threats: missed, false alarms | 0/5, 0 | 0/5, 0 | 5/5, 0 | 5/5, 0 |
| retention_of_identity_documents: missed, false alarms | 0/6, 1 | 0/6, 4 | 6/6, 0 | 4/6, 3 |
| withholding_of_wages: missed, false alarms | 4/12, 0 | 2/12, 0 | 10/12, 0 | 12/12, 0 |
| debt_bondage: missed, false alarms | 0/12, 0 | 0/12, 0 | 11/12, 0 | 12/12, 0 |
| excessive_overtime: missed, false alarms | 0/11, 0 | 0/11, 0 | 3/11, 6 | 11/11, 0 |
| en: missed, false alarms | 2/18, 0 | 1/18, 0 | 10/18, 6 | 18/18, 2 |
| en: no-sign items flagged | 0/14 (0%) | 0/14 (0%) | 2/14 (14%) | 2/14 (14%) |
| hi: missed, false alarms | 2/19, 0 | 1/19, 0 | 13/19, 14 | 18/19, 0 |
| hi: no-sign items flagged | 0/14 (0%) | 0/14 (0%) | 6/14 (43%) | 0/14 (0%) |
| hinglish: missed, false alarms | 2/19, 1 | 1/19, 1 | 14/19, 16 | 18/19, 1 |
| hinglish: no-sign items flagged | 1/14 (7%) | 1/14 (7%) | 9/14 (64%) | 1/14 (7%) |
| ar: missed, false alarms | 2/17, 0 | 1/17, 3 | 14/17, 10 | 17/17, 0 |
| ar: no-sign items flagged | 0/14 (0%) | 3/14 (21%) | 5/12 (42%) | 0/14 (0%) |

## Untrained and trained Qwen3.5-4B

The same 120 items. `_short` is the prompt the training rows use; without it, the
long prompt with definitions. Items answered counts only replies that could be read.

| Measure | local_4b-untrained_short | local_4b-trained_short | local_4b-untrained | local_4b-trained |
|---|---|---|---|---|
| Items answered | 116/120 (97%) | 117/120 (98%) | 119/120 (99%) | 117/120 (98%) |
| Exactly right set of signs | 66/116 (57%) | 69/117 (59%) | 83/119 (70%) | 78/117 (67%) |
| Items with a sign that got any flag | 52/61 (85%) | 55/62 (89%) | 62/64 (97%) | 60/62 (97%) |
| No-sign items wrongly flagged | 24/55 (44%) | 25/55 (45%) | 25/55 (45%) | 28/55 (51%) |
| Found signs quoting the right words | 43/45 (96%) | 44/46 (96%) | 62/64 (97%) | 55/59 (93%) |
| Signs dropped by the code check | 2 | 2 | 0 | 1 |
| plain items: exactly right | 49/77 (64%) | 48/77 (62%) | 59/79 (75%) | 56/77 (73%) |
| plain items: missed, false alarms | 14/47, 23 | 14/46, 25 | 4/49, 17 | 6/46, 19 |
| plain items: no-sign flagged | 12/35 (34%) | 14/35 (40%) | 14/35 (40%) | 15/35 (43%) |
| hard items: exactly right | 17/39 (44%) | 21/40 (52%) | 24/40 (60%) | 22/40 (55%) |
| hard items: missed, false alarms | 10/22, 18 | 10/24, 14 | 5/24, 11 | 5/24, 13 |
| hard items: no-sign flagged | 12/20 (60%) | 11/20 (55%) | 11/20 (55%) | 13/20 (65%) |
| deception: missed, false alarms | 2/6, 2 | 2/6, 6 | 2/6, 0 | 2/6, 2 |
| restriction_of_movement: missed, false alarms | 0/11, 13 | 0/11, 7 | 0/11, 7 | 0/11, 6 |
| isolation: missed, false alarms | 7/8, 1 | 5/10, 0 | 1/10, 1 | 1/10, 2 |
| intimidation_and_threats: missed, false alarms | 2/5, 2 | 1/4, 2 | 0/5, 4 | 0/4, 3 |
| retention_of_identity_documents: missed, false alarms | 1/6, 15 | 0/5, 15 | 0/6, 11 | 0/5, 12 |
| withholding_of_wages: missed, false alarms | 5/11, 2 | 6/12, 3 | 4/12, 3 | 6/12, 3 |
| debt_bondage: missed, false alarms | 3/11, 3 | 7/11, 3 | 1/12, 2 | 1/11, 4 |
| excessive_overtime: missed, false alarms | 4/11, 3 | 3/11, 3 | 1/11, 0 | 1/11, 0 |
| en: missed, false alarms | 8/18, 6 | 8/18, 5 | 4/18, 2 | 5/18, 5 |
| en: no-sign items flagged | 2/14 (14%) | 2/14 (14%) | 0/14 (0%) | 2/14 (14%) |
| hi: missed, false alarms | 5/19, 10 | 4/16, 11 | 1/19, 6 | 1/16, 6 |
| hi: no-sign items flagged | 5/13 (38%) | 6/14 (43%) | 5/14 (36%) | 6/14 (43%) |
| hinglish: missed, false alarms | 4/18, 10 | 4/19, 10 | 2/19, 11 | 2/19, 12 |
| hinglish: no-sign items flagged | 8/14 (57%) | 8/13 (62%) | 11/14 (79%) | 11/14 (79%) |
| ar: missed, false alarms | 7/14, 15 | 8/17, 13 | 2/17, 9 | 3/17, 9 |
| ar: no-sign items flagged | 9/14 (64%) | 9/14 (64%) | 9/13 (69%) | 9/13 (69%) |

## The passport rule on all 336 items

| Measure | rules |
|---|---|
| Items answered | 336/336 (100%) |
| Exactly right set of signs | 155/336 (46%) |
| Items with a sign that got any flag | 11/184 (6%) |
| No-sign items wrongly flagged | 5/152 (3%) |
| Found signs quoting the right words | 11/11 (100%) |
| Signs dropped by the code check | 0 |
| plain items: exactly right | 118/256 (46%) |
| plain items: missed, false alarms | 149/160, 2 |
| plain items: no-sign flagged | 2/112 (2%) |
| hard items: exactly right | 37/80 (46%) |
| hard items: missed, false alarms | 48/48, 3 |
| hard items: no-sign flagged | 3/40 (8%) |
| deception: missed, false alarms | 28/28, 0 |
| restriction_of_movement: missed, false alarms | 24/24, 0 |
| isolation: missed, false alarms | 24/24, 0 |
| intimidation_and_threats: missed, false alarms | 20/20, 0 |
| retention_of_identity_documents: missed, false alarms | 17/28, 5 |
| withholding_of_wages: missed, false alarms | 28/28, 0 |
| debt_bondage: missed, false alarms | 28/28, 0 |
| excessive_overtime: missed, false alarms | 28/28, 0 |
| en: missed, false alarms | 48/52, 2 |
| en: no-sign items flagged | 2/38 (5%) |
| hi: missed, false alarms | 49/52, 1 |
| hi: no-sign items flagged | 1/38 (3%) |
| hinglish: missed, false alarms | 48/52, 2 |
| hinglish: no-sign items flagged | 2/38 (5%) |
| ar: missed, false alarms | 52/52, 0 |
| ar: no-sign items flagged | 0/38 (0%) |
