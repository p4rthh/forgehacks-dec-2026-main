# Fresh hard contracts (`testset/fresh`), issue #23

**Do not look at results from these cases while changing prompts, models or rules.** They are run once, at the end, to report the accuracy of the final reader pair and the disagreement agent. No reader has been run on them.

12 invented cases on official public contract forms, in the same `truth.json` shape as `testset/hard/`. Every name, number and filled value is made up. No real worker's contract is used.

| Case | Slice | Country | What makes it hard | Job promise against contract |
|---|---|---|---|---|
| HF01 | typed_fill | Saudi Arabia | optional social-insurance deduction clause | equal |
| HF02 | typed_fill | Qatar | added English line; weekly hours split over two pages; conditional loan deduction | worse |
| HF03 | typed_fill | Kuwait | job left blank on a domestic-worker contract; 12-hour day printed; English line disagrees on pay | worse |
| HF04 | stamped | UAE | hours, rest day and fees not stated | worse |
| HF05 | stamped, low contrast | Oman | only salary filled; most facts not stated | worse |
| HF06 | stamped | Saudi Arabia | Arabic-Indic digits; only weekly hours filled | equal |
| HF07 | phone_photo_1280 | Qatar | added English line; probation longer in the promise than in the contract | worse |
| HF08 | phone_photo_1280 | UAE | job and allowance left blank | worse |
| HF09 | phone_photo_1280 | Kuwait | pay written in digits and words | equal |
| HF10 | handwriting_style | Saudi Arabia | handwriting-style entries | equal |
| HF11 | handwriting_style | Oman | salary left blank; contract longer than promised | worse |
| HF12 | handwriting_style | Qatar | Arabic-Indic digits | better |

## Forms and sources

**This tests new values and blanks, not new layouts.** All five forms were also used in `testset/hard/`, so the models have seen these printed pages before.

| Form (`template`) | Taken from | Original source |
|---|---|---|
| `saudi_estigdam` | `testset/public_contracts/saudi_estigdam_unified.pdf`, pages 2-4 | https://www.estigdam.com/attachments/6/ |
| `uae_fahr_noncitizen` | `testset/public_contracts/uae_fahr_non_citizen.pdf` | https://www.fahr.gov.ae/portal/userfiles/assets/documents/b8de69d7.pdf |
| `qatar_mec` | page images of case H03 | `qatar_mec.pdf`, see `testset/hard/method.md` |
| `kuwait_visa20_scan` | page images of case H02 | `kuwait_visa20_scan.pdf`, see `testset/hard/method.md` |
| `oman_housemaid` | page images of case H08, its values erased | `oman_housemaid.pdf`, see `testset/hard/method.md` |

The pages were taken from this repository on 2026-12-22. No form was downloaded again.

## How truth was decided

Truth was written in `specs.py` from the values filled in and the clauses the forms print, before any model read a page. Rules follow `testset/hard/method.md`:

- `total_pay` is basic pay plus cash allowances. Food or housing given in kind is not an allowance.
- 48 weekly hours with one rest day count as `daily_hours` 8.
- Qatar's deduction for repaying a loan is conditional, so `deductions_permitted` is `"not stated"`. Saudi's optional social-insurance deduction counts as `true`.
- The added English lines in HF02, HF03 and HF07 are ours, not part of the form. Those in HF02 and HF07 agree with the Arabic.\n- HF03's English line states a different wage. Its Kuwait form prints that the Arabic text prevails, so truth follows the Arabic, and `ar_en_disagree` names the facts. The scorer treats them like any other fact, so a reader that answers "cannot verify" there is counted as not correct, though not as wrong without warning.

`truth.json` also carries `evidence` (words and page), `promise`, `promise_relation` and `promises/<case>.txt`. The scorer ignores them.

## Limits

- Handwriting-style entries are drawn by computer (Ink Free for Latin digits, a distorted Naskh for Arabic). Real handwriting is harder.
- Phone photos, stamps and signatures are simulated. The photos follow the degradations listed for `phone_photo_1280` in `testset/hard/method.md` (1280 px long side, 4 to 7 degree tilt, fold shadow, glare, blur, warm light, JPEG quality 52 to 60), written again from that description, so they are not the hard set's exact code. The glare is placed on the blankest part of each page so that it hides no scored clause.
- A Gemini review of an earlier version found problems that have since been changed; a Gemini re-check of truth against page images is still pending.

## Commands

`python -m testset.fresh.build` redraws the pages from `specs.py`. It depends on installed fonts, so do not rebuild after the final run has started. `pytest testset/fresh` checks files, truth and scorer format without calling any model. To record readings at the end, pass both `--hard-dir testset/fresh` and `--out-dir testset/fresh/live_readings` to `testset.hard_record`; without the second, they are written into `testset/hard/`.
