# Full baseline tables

Written by `python -m warning_model.score`. Misses are shown as missed/present.

## The shared 120-item sample

`python -m warning_model.score --sample 120`. `gemini-3.5-flash-lite` has answered only 25 of them,
all English or Arabic and none hard, so its column cannot be compared with the others.

| Measure | adaption_qwen3.5-397b | gemini_gemini-3.5-flash-lite | local_qwen3.5-2b-q4 | rules |
|---|---|---|---|---|
| Items answered | 120/120 (100%) | 25/120 (21%) | 118/120 (98%) | 120/120 (100%) |
| Exactly right set of signs | 111/120 (92%) | 25/25 (100%) | 50/118 (42%) | 54/120 (45%) |
| Items with a sign that got any flag | 62/64 (97%) | 16/16 (100%) | 46/64 (72%) | 2/64 (3%) |
| No-sign items wrongly flagged | 1/56 (2%) | 0/9 (0%) | 22/54 (41%) | 3/56 (5%) |
| Found signs quoting the right words | 64/65 (98%) | 17/17 (100%) | 20/22 (91%) | 2/2 (100%) |
| Signs dropped by the code check | 2 | 0 | 31 | 0 |
| plain items: exactly right | 76/80 (95%) | 25/25 (100%) | 42/78 (54%) | 36/80 (45%) |
| plain items: missed, false alarms | 3/49, 1 | 0/17, 0 | 30/49, 23 | 47/49, 1 |
| plain items: no-sign flagged | 1/36 (3%) | 0/9 (0%) | 9/34 (26%) | 1/36 (3%) |
| hard items: exactly right | 35/40 (88%) | 0/0 | 8/40 (20%) | 18/40 (45%) |
| hard items: missed, false alarms | 5/24, 0 | 0/0, 0 | 21/24, 23 | 24/24, 2 |
| hard items: no-sign flagged | 0/20 (0%) | 0/0 | 13/20 (65%) | 2/20 (10%) |
| deception: missed, false alarms | 2/6, 0 | 0/1, 0 | 2/6, 40 | 6/6, 0 |
| restriction_of_movement: missed, false alarms | 1/11, 0 | 0/1, 0 | 7/11, 0 | 11/11, 0 |
| isolation: missed, false alarms | 1/10, 0 | 0/3, 0 | 7/10, 0 | 10/10, 0 |
| intimidation_and_threats: missed, false alarms | 0/5, 0 | 0/1, 0 | 5/5, 0 | 5/5, 0 |
| retention_of_identity_documents: missed, false alarms | 0/6, 1 | 0/0, 0 | 6/6, 0 | 4/6, 3 |
| withholding_of_wages: missed, false alarms | 4/12, 0 | 0/4, 0 | 10/12, 0 | 12/12, 0 |
| debt_bondage: missed, false alarms | 0/12, 0 | 0/3, 0 | 11/12, 0 | 12/12, 0 |
| excessive_overtime: missed, false alarms | 0/11, 0 | 0/4, 0 | 3/11, 6 | 11/11, 0 |
| en: missed, false alarms | 2/18, 0 | 0/12, 0 | 10/18, 6 | 18/18, 2 |
| en: no-sign items flagged | 0/14 (0%) | 0/9 (0%) | 2/14 (14%) | 2/14 (14%) |
| hi: missed, false alarms | 2/19, 0 | 0/0, 0 | 13/19, 14 | 18/19, 0 |
| hi: no-sign items flagged | 0/14 (0%) | 0/0 | 6/14 (43%) | 0/14 (0%) |
| hinglish: missed, false alarms | 2/19, 1 | 0/0, 0 | 14/19, 16 | 18/19, 1 |
| hinglish: no-sign items flagged | 1/14 (7%) | 0/0 | 9/14 (64%) | 1/14 (7%) |
| ar: missed, false alarms | 2/17, 0 | 0/5, 0 | 14/17, 10 | 17/17, 0 |
| ar: no-sign items flagged | 0/14 (0%) | 0/0 | 5/12 (42%) | 0/14 (0%) |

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
