# Hard Contract Reading Dataset (`testset/hard`)

24 multi-page Arabic contract test cases across 5 Gulf countries (Saudi Arabia, Qatar, Kuwait, Oman, UAE), with ground truth and 72 recorded model readings. This folder is data-only input for [issue #35](https://github.com/p4rthh/forgehacks-dec-2026/issues/35), which builds the offline end-to-end scorer/test.

## Slices (4 cases each, 24 total)

| Slice | Cases | Description |
|---|---|---|
| `printed` | `H01`–`H04` | Unfilled public contracts as published (including real scans `saudi_mea_scan` and `kuwait_visa20_scan`) |
| `typed_fill` | `H05`–`H08` | Public layouts filled with invented typed Arabic values and mixed Western/Eastern Arabic digits |
| `handwriting_style` | `H09`–`H12` | Invented values rendered in handwriting fonts (`ArefRuqaa-Regular.ttf`, `PatrickHand-Regular.ttf`) |
| `stamped` | `H13`–`H16` | Filled forms with bilingual ink stamps and cursive signatures overlapping or touching values |
| `phone_photo_1280` | `H17`–`H20` | Simulated phone photos (tilt, fold crease, glare, blur, warm cast), 1280px long side, JPEG |
| `phone_photo_640` | `H21`–`H24` | Same degradations at 640px long side, heavy JPEG compression |

## Synthetic Data Notice

- All names, IDs, and filled contract values are **invented** and placed on public contract templates (no real worker data or PII).
- On bilingual templates, the English column is masked out with white so readers only see Arabic.
- `handwriting_style` uses handwriting fonts, which are cleaner and more uniform than real human handwriting.

## File Layout

- `cases/H01`–`H24/page_*.png` — 64 rendered contract page images across the 24 cases
- `truth.json` — Ground truth for all 24 cases (11 scored facts each, plus `"not stated"` for absent facts)
- `raw_outputs/<prefix>_<case_id>.json` — 72 recorded model readings (24 cases × 3 runs)
- `results.csv` — Per-case, per-field comparison table (`claude_run1`, `claude_run2`, `gemini_run1`, Setup A & B verdicts)
- `report.md` — Summary report of the recorded benchmark run
- `method.md` — Pre-registered method, schema rules, and pass bars

## Recorded Readings Prefix Mapping

| Prefix | `results.csv` column | Model & run |
|---|---|---|
| `A1_` | `claude_run1` | `claude-opus-5-5` Run 1 (direct Arabic JSON extraction) |
| `A2_` | `claude_run2` | `claude-opus-5-5` Run 2 (transcribe/translate Arabic to English, then JSON) |
| `G1_` | `gemini_run1` | `gemini-4-hydrogen-medium` |

> Note: the Gemini readings use the prefix `G1_` (not `B1_`). In `results.csv`, Setup A pairs `A1_` + `A2_`, and Setup B pairs `A1_` + `G1_`.
