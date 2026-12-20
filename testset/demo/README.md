# SameDeal Demo Case (`testset/demo/`)

> **INVENTED DEMO DATA NOTICE:** Every worker name, employer, recruiting agent, license number, WhatsApp screenshot, and filled-in contract in this folder is **invented** for offline rehearsal and demo testing only. No real worker contracts, phone numbers, or passport details are stored here.

## The Story ("One Worker, Two Documents, One Lie")
- **Worker (invented):** Arjun Kumar (fictional)
- **Role:** `AC Technician` (promise) vs `Air Conditioning Technician` (contract) — synonym match (`same`)
- **Contract template:** Stamped onto the official public Saudi Estigdam template (`testset/public_contracts/saudi_estigdam_unified.pdf`, listed in issue `#6`)
- **The one big lie:** Basic pay is cut from **`2200 SAR/month`** (with **`free housing`**) to **`1600 SAR/month`**, with **`600 SAR/month`** housing allowance counted inside **`total_pay = 2200 SAR/month`** to hide it.
  - `basic_pay`: `changed` (`worse`) → ILO `deception` warning + `SA_MRW_2025` `differs_from_rule` (`1,600 < 2,000 SAR/month` referral wage)
  - `allowances`: `changed` (`undetermined`) — free in-kind housing vs cash allowance
  - `total_pay`: `same` (`2200.0` derived from promise vs `2200` on contract)
- **Plus hidden recruiter fee:** Promise says `"free visa, no fees"` (`0`, `recruitment_fees_paid_by = "none"`), while contract charges the worker **`INR 65,000`** (`recruitment_fees_paid_by = "worker"`).
  - `recruitment_fees_paid_by`: `changed` (`worse`) → ILO `debt_bondage` warning + `SA_RECRUITMENT_FEES` `differs_from_rule`
  - `fee_comparison`: `changed` (`worse`) + `IN_RA_FEE_CAP` `differs_from_rule` (`65,000 > 35,400 INR`)
- **Other 7 core facts:** Honest match (`same`).

## Variants
| Variant | Promise Screenshot | Contract Photo | Purpose |
|---|---|---|---|
| `main` | `promise_hinglish.png` (Hindi/Hinglish) | `contract_photo.jpg` (tilted, shadowed JPEG) | Primary stage demo |
| `clean_photo` | `promise_hinglish.png` (Hindi/Hinglish) | `contract_clean.jpg` (upright, even light JPEG) | Backup if tilted photo misreads |
| `english_promise` | `promise_english.png` (English-only) | `contract_photo.jpg` (tilted, shadowed JPEG) | Backup if Hinglish misreads |

## Commands
Run all 3 variants offline (deterministic fixtures — **not** real model accuracy):
```bash
python -m testset.demo.run
```

Run live with any `<provider>:<model_id>` spec supported by `reader/cli.py` (including Adaption once perks drop):
```bash
python -m testset.demo.run --live --model-a adaption:<model_id> --model-b gemini:gemini-3.8-flash
```

Run a single variant on stage:
```bash
python -m testset.demo.run --variant clean_photo
```

Regenerate assets deterministically:
```bash
python -m testset.demo.generate
```
