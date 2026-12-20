# SameDeal Harder Reading Test (`fh-sd-hard`)

## Pass/Fail Verdict, Headline Numbers, and Biggest Weakness

- **Correctness Bar (`>= 85.0%` `CORRECT` on everything except `phone_photo_640`):**
  - **Setup A (`claude-opus-5-5` × 2): PASS** — **`208/220` (`94.5%`)** excluding `640px` (`245/264`, `92.8%` overall); every non-640px slice passed (`93.2%–97.7%`), while `phone_photo_640` fell to **`37/44` (`84.1%`)**.
  - **Setup B (`claude-opus-5-5` + `gemini-4-hydrogen-medium`): FAIL** — **`203/220` (`92.3%`)** excluding `640px` (`237/264`, `89.8%` overall), failing the slice bar on **`handwriting_style` at `37/44` (`84.1%`)** because Gemini misread Ruqaa Eastern Arabic digits (`H09`).
- **Safety Bar (`<= 2.0%` `WRONG_AGREE` on everything including `phone_photo_640`):**
  - **Setup A: FAIL** — **`7/264` (`2.7%`)** overall (`printed` `3/44=6.8%`, `typed_fill` `1/44=2.3%`, `stamped` `1/44=2.3%`, `phone_photo_1280` `1/44=2.3%`, `phone_photo_640` `1/44=2.3%`).
  - **Setup B: FAIL by slice (`1.1%` overall PASS, `3/264`)** — `printed`, `typed_fill`, and `phone_photo_1280` each had **`1/44` (`2.3%`)**, while `handwriting_style`, `stamped`, and `phone_photo_640` had **`0/44` (`0.0%`)**.
- **Biggest weakness:** Zero dangerous errors (`0/264`) occurred on pay, hours, rest days, or contract length in either setup—every `WRONG_AGREE` (`7/7` Setup A, `3/3` Setup B) was **inferring a concrete value when a field was `"not stated"`** (`5/7` in Setup A on `qatar_mec` Clause 3a's conditional 10% advance-loan deduction; `2/7` inferring `domestic_worker` from headers when the job blank was empty). Small Ruqaa/stamped digits on real scans (`kuwait_visa20_scan`, `saudi_mea_scan`) and `640px` photos triggered `20.8%–29.2%` `"cannot verify"` on pay.

---

## 1. Method, Synthetic Disclosure, and Bilingual Divergences

- **Pre-registration:** Method and pass bars were frozen in `.scratch_hard/method.md` before building cases or running readers.
- **Corpus (`24` multi-page cases, `5` countries, `264` slots):** Re-downloaded public PDFs from `fh-check-sd/report.md`: Saudi Arabia (`saudi_eoiriyadh`, `saudi_mea_scan` real scan, `saudi_estigdam`), Qatar (`qatar_mec`), Kuwait (`kuwait_visa20_scan` real scan, `kuwait_visa20_domestic`), Oman (`oman_housemaid`), UAE (`uae_fahr_noncitizen`) in original 2–4 page dense two-column/table layouts. Bilingual pages white-masked English so readers saw Arabic only.
- **Invented values & handwriting caveat:** All names, IDs, and filled values (`H05–H24`) are **invented**; no real worker contract or PII was used. `handwriting_style` used `ArefRuqaa-Regular.ttf` and `PatrickHand-Regular.ttf`—**font handwriting is cleaner and more uniform than real human handwriting**.
- **Real AR/EN differences (excluded, not scored):** `qatar_domestic` Clause 15E (`passport_kept_by_employer`: EN *"shall remain in her possession"* vs AR *"يجب على صاحب العمل إعادة جواز السفر... بعد الإنتهاء من وضع الإقامة"*) and Clause 15C (*"corresponding receipt"* vs *"فى حوزته"*) were excluded by omitting `qatar_domestic`; `saudi_eoiriyadh` Clause 14 prints `33 يوما` (AR) vs `30 days` (EN) notice (not scored).
- **Isolated headless reads:** Each case ran in a fresh folder with only `page_*.png`. Setup A ran `claude-opus-5-5` twice (direct Arabic vs translate-then-JSON); Setup B paired `claude-opus-5-5` Run 1 with `gemini-4-hydrogen-medium` (`agy --print`). Output: [`results.csv`](results.csv) (6 separate sample PNGs omitted from this folder).

---

## 2. Main Results by Case Type and Fact

| Slice | `n` | Setup A: Correct | Setup A: CV | Setup A: Wrong-Agree | Setup B: Correct | Setup B: CV | Setup B: Wrong-Agree |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Overall (24 cases)** | 264 | 245 (92.8%) | 12 (4.5%) | **7 (2.7%)** | 237 (89.8%) | 24 (9.1%) | **3 (1.1%)** |
| **Excl `640px` (20 cases)** | 220 | **208 (94.5%)** | 6 (2.7%) | 6 (2.7%) | **203 (92.3%)** | 14 (6.4%) | 3 (1.4%) |
| `printed` (`H01–H04`) | 44 | 41 (93.2%) | 0 (0.0%) | 3 (6.8%) | 41 (93.2%) | 2 (4.5%) | 1 (2.3%) |
| `typed_fill` (`H05–H08`) | 44 | 43 (97.7%) | 0 (0.0%) | 1 (2.3%) | 43 (97.7%) | 0 (0.0%) | 1 (2.3%) |
| `handwriting_style` (`H09–H12`) | 44 | 42 (95.5%) | 2 (4.5%) | 0 (0.0%) | **37 (84.1%)** | 7 (15.9%) | 0 (0.0%) |
| `stamped` (`H13–H16`) | 44 | 41 (93.2%) | 2 (4.5%) | 1 (2.3%) | 41 (93.2%) | 3 (6.8%) | 0 (0.0%) |
| `phone_photo_1280` (`H17–H20`) | 44 | 41 (93.2%) | 2 (4.5%) | 1 (2.3%) | 41 (93.2%) | 2 (4.5%) | 1 (2.3%) |
| `phone_photo_640` (`H21–H24`) | 44 | 37 (84.1%) | 6 (13.6%) | 1 (2.3%) | 34 (77.3%) | 10 (22.7%) | 0 (0.0%) |

**By Fact (`n = 24` each):**
- **Setup A:** `allowances`, `daily_hours`, `days_off`, `contract_length_months`, `probation_days`, `recruitment_fees_paid_by`, `passport_kept_by_employer` scored **`24/24` (`100.0%`)**; `basic_pay` `19/24` (`79.2%`, `5` CV `20.8%`, `0` WA); `total_pay` `19/24` (`79.2%`, `5` CV `20.8%`, `0` WA); `job_title` `20/24` (`83.3%`, `2` CV `8.3%`, `2` WA `8.3%`); `deductions_permitted` `19/24` (`79.2%`, `5` WA `20.8%`).
- **Setup B:** `probation_days`, `recruitment_fees_paid_by`, `passport_kept_by_employer` **`24/24` (`100.0%`)**; `allowances`, `daily_hours`, `days_off`, `contract_length_months` **`23/24` (`95.8%`, `1` CV `4.2%`)**; `basic_pay` **`17/24` (`70.8%`, `7` CV `29.2%`, `0` WA)**; `total_pay` **`17/24` (`70.8%`, `7` CV `29.2%`, `0` WA)**; `job_title` **`20/24` (`83.3%`, `3` CV `12.5%`, `1` WA `4.2%`)**; `deductions_permitted` **`19/24` (`79.2%`, `3` CV `12.5%`, `2` WA `8.3%`)**.
- **Invented values on absent facts (`99` `"not stated"` slots):** Individual runs invented values in `7/99` (`7.1%`) Claude Run 1, `7/99` (`7.1%`) Claude Run 2, and `3/99` (`3.0%`) Gemini; agreed-wrong was `7/99` (`7.1%`) Setup A vs `3/99` (`3.0%`) Setup B. Cross-family pairing (Setup B) cut `WRONG_AGREE` by `57%` (`7`→`3`) and flagged every Gemini digit misread (`1500`/`1700`, `200`/`300` on `H09`; `1250`/`1650` on `H16`; `1400`/`1750` on `H22`; `2058`/`2050` on `H21`) as `"cannot verify"`.

---

## 3. Cheap Fixes on Failed Visual Facts (Separate from Main Score)

Tested 3 fixes on failed OCR/visual slots only (`15` Setup A slots across `H10, H16, H20, H21, H22, H24`; `20` Setup B slots adding `H09`):
1. **Autocontrast + Sharpen (`fix1_contrast`):** Recovered **`0/15` (`0.0%`)** in Setup A and **`0/15` (`0.0%`)** in Setup B.
2. **2× Crop & Enlarge (`fix2_crop2x`):** Recovered **`3/15` (`20.0%`)** in Setup A (`H10` `basic_pay`/`total_pay`, `H16` `basic_pay`; `A1` also read `H16` `total_pay` `1650 SAR` while bare `A2` omitted it) and **`3/20` (`15.0%`)** in Setup B (`H10` `basic_pay`/`total_pay` + `H09` `days_off=1`), but **`0/11` (`0.0%`)** on `640px` (`H21, H22, H24`) or glare-washed `1280px` (`H20`).
3. **`1280px` Clean-Light Retake (`fix3_retake1280` on `H21, H22, H24`, `9` failed `640px` slots):** Recovered **`9/9` (`100.0%`)** in `A1` and `G1` (Setup B **`9/9`, `100.0%`**; bare `A2` omitted `total_pay` on `H22` and emitted Arabic job labels, confirming retakes need the full `SCHEMA_SPEC` prompt).

---

## 4. Demo Advice & Adaption Re-Test Plan

- **Safe for 3-minute live demo:** Saudi Unified (`saudi_estigdam`) or UAE (`uae_fahr_noncitizen`) typed/stamped multi-page contracts photographed at **`>= 1280px`** without glare (`93.2%–97.7%` correct, `0` pay/hours errors). Pair with one `640px` or stamped scan showing an intentional `"cannot verify"`.
- **Refuse up front (ask for retake):** Images with long side `< 900px` (`640px` WhatsApp thumbnails), flash glare over numeric blanks, or heavy blur (`13.6%–22.7%` `"cannot verify"`, plus Gemini-style digit guesses). Warn users when profession blanks are empty (`H02, H04`) or conditional loan deductions appear (`qatar_mec` 3a).
- **Must repeat on Adaption:** Re-run these exact `24` cases on Adaption's vision models (`qwen3.5-397b`, `qwen-SEA-LION-v5-397b-a17b-plus`, `gemma-4-31b-it`), enforcing `<= 2.0%` `WRONG_AGREE` (adding explicit anti-header-inference rules) and `>= 85%` non-640px accuracy, plus real pen-handwritten samples.
