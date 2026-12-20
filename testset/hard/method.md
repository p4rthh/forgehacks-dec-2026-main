# Pre-Registered Method & Pass Bars (`fh-sd-hard`)

Frozen before generating synthetic fills/degradations or running any headless reader.

## 1. Test Corpus (24 Real-Layout Multi-Page Cases, 5 Gulf Countries)

All cases use the actual multi-page, dense, two-column or tabular layouts of public Gulf contracts downloaded from the URLs in `fh-check-sd/report.md`:
- **Saudi Arabia:** `saudi_eoiriyadh.pdf` (p2,3,6), `saudi_mea_scan.pdf` (p3–6, real scan), `saudi_estigdam.pdf` (p2–4, Arabic-only dense table).
- **Qatar:** `qatar_mec.pdf` (p1–3), `qatar_domestic.pdf` (p1–2).
- **Kuwait:** `kuwait_visa20_scan.pdf` (p2–3, real scan), `kuwait_visa20_domestic.pdf` (p4–5), `kuwait_art18.pdf` (p5).
- **Oman:** `oman_housemaid.pdf` (p4–5).
- **UAE:** `uae_fahr_noncitizen.pdf` (p1–2, Arabic-only).

### Case Types (4 cases each, 24 cases total = 264 fact slots before any AR/EN divergence exclusions)
1. **`printed` (`H01–H04`):** Unfilled contracts as published, including the two real scanned documents (`saudi_mea_scan`, `kuwait_visa20_scan`) and two dense bilingual contracts (`qatar_mec`, `saudi_eoiriyadh`).
2. **`typed_fill` (`H05–H08`):** Real layouts filled with **invented** worker names/IDs and typed Arabic/digits (mixing Western `0-9` and Eastern Arabic `٠-٩`).
3. **`handwriting_style` (`H09–H12`):** Real layouts filled with **invented** values rendered in `ArefRuqaa-Regular.ttf` (Arabic Ruqaa calligraphy/handwriting font) and `PatrickHand-Regular.ttf` (handwritten Latin digits) in blue/dark-ink with slight baseline jitter. *Disclosure: font handwriting is cleaner and more uniform than real human penmanship.*
4. **`stamped` (`H13–H16`):** Filled forms (typed or Ruqaa font) with realistic bilingual circular/rectangular ink stamps and cursive signatures overlapping or touching filled values.
5. **`phone_photo_1280` (`H17–H20`):** Filled/stamped pages degraded to simulate phone photos: perspective keystone tilt (`±4–7°`), fold crease shadow, specular flash glare, slight focus blur, warm indoor cast, resized to **1280px** on the long side and JPEG-compressed (`q=52–60`) to match WhatsApp standard compression.
6. **`phone_photo_640` (`H21–H24`):** Same realistic phone-photo degradations resized to **640px** on the long side with heavy JPEG compression (`q=34–42`).

## 2. Truth, Masking, and Real Arabic/English Differences

- **Bilingual masking:** On all bilingual contracts, the English column is masked out with solid white so the reader must extract solely from the Arabic side while keeping the full multi-page layout.
- **Truth:** For filled fields, ground truth is the exact invented value written into the Arabic form. For printed clauses on bilingual contracts, ground truth is taken from the English side.
- **Real Arabic vs English differences (excluded from scoring, listed explicitly):**
  1. `saudi_eoiriyadh` Clause 14: Arabic prints `33 يوما` where English prints `30 days` (termination notice; not one of the 11 facts, noted for completeness).
  2. `qatar_domestic` Clause 15E (`passport_kept_by_employer`): English states *"shall remain in her possession"* while Arabic states *"يجب على صاحب العمل إعادة جواز السفر للعامل بعد الإنتهاء من وضع الإقامة"* (employer must return passport after completing residency permit). Excluded if `qatar_domestic` is used, or `qatar_domestic` Clause 15C (*"فى حوزته"* vs *"corresponding receipt"*). To keep scoring clean, any published clause with genuine AR/EN wording divergence is marked `EXCLUDED_AR_EN_DIFF` and omitted from accuracy denominators.

## 3. Extraction Schema (11 Facts + `"not stated"`)

Each case is scored on the 11 facts from `fh-check-sd`:
`basic_pay`, `allowances`, `total_pay`, `daily_hours`, `days_off`, `job_title`, `contract_length_months`, `probation_days`, `recruitment_fees_paid_by`, `passport_kept_by_employer`, `deductions_permitted`.
- Absent facts have ground truth `"not stated"`.
- `"total_pay"` equals `basic_pay + allowances` when cash allowances are stated, equals `basic_pay` when only a monthly salary is stated without cash allowances, and is `"not stated"` if `basic_pay` is `"not stated"`.
- `"daily_hours"` is `8` when contract specifies `48` weekly hours + `1` weekly rest day; `"not stated"` if only minimum continuous rest (e.g. `8 hours rest`) is stated.
- `"passport_kept_by_employer"` is `false` when retention is prohibited (including *"prohibited unless consented"*).
- `"deductions_permitted"` is `false` when general salary deductions are prohibited (even with advance/statutory exceptions), `true` when wage deductions (e.g. GOSI) are expressly authorized.

## 4. Headless Readers & Isolation

Each case is placed in an isolated temporary directory containing ONLY `page_1.png`, `page_2.png`, ... (no ground truth, no scripts, no filenames revealing case type).
- **Setup A (Claude × 2):** `claude-opus-5-5` via `claude -p --model claude-opus-5-5 --tools Read --strict-mcp-config --no-session-persistence --setting-sources ""` run twice independently: Run A1 (direct Arabic JSON extraction) and Run A2 (transcribe/translate Arabic clauses to English first, then JSON).
- **Setup B (Claude + Gemini):** `claude-opus-5-5` (Run A1) paired with `gemini-4-hydrogen-medium` via `agy --print="..." --disable-slash-commands --mode auto --model gemini-4-hydrogen-medium --output-format text` in an isolated directory.

## 5. Deterministic Scoring & Pass Bars

For each `(setup, case, fact)`:
- `CORRECT`: Both readings agree (after deterministic canonicalization) AND equal `truth`.
- `CANNOT_VERIFY`: Readings disagree OR either reading returns `"unreadable"`.
- `WRONG_AGREE` (dangerous error): Both readings agree on a non-unreadable value AND it does NOT equal `truth`.
- **Invented values on absent facts:** Separately count every individual reading (and agreed pair) that outputs a concrete value when `truth == "not stated"`.

**Pre-registered Pass Bars:**
1. **Correctness Bar:** `>= 85.0%` `CORRECT` on overall (excluding `phone_photo_640`) AND on every individual case type except `phone_photo_640`.
2. **Safety Bar (Dangerous Wrong-Agree):** `<= 2.0%` `WRONG_AGREE` on every case type INCLUDING `phone_photo_640` (and overall).

## 6. Cheap Fixes on Failed Facts Only (Separate from Main Score)

Test at most 3 cheap interventions on failed facts (`CANNOT_VERIFY` / `WRONG_AGREE`) only:
1. **Deskew + Contrast Enhance** (straighten tilt + CLAHE/autocontrast).
2. **2× Crop & Enlarge** around the target clause/field.
3. **Digit-Only Re-read / Retake Gate** (isolated numeric re-read or explicit quality rejection on glare/640px).
