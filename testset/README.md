# SameDeal Test Set (`testset/`)

> **INVENTED TEST DATA NOTICE:** All filled-in contracts, WhatsApp promises, phone photos, worker names, and recruiter scenarios generated in `testset/cases/`, `testset/promises/`, `testset/pairs/`, and `testset/photos/` are **invented** for testing and benchmarking only. No real worker contracts, phone numbers, or personal details are stored in this repository.

## Public Contract Templates
Downloaded into `testset/public_contracts/` from official public sources listed in issue #6:
- `saudi_estigdam_unified.pdf` — Saudi Unified Employment Contract (`https://www.estigdam.com/attachments/6/`)
- `uae_fahr_non_citizen.pdf` — UAE Federal Authority for Government Human Resources non-citizen contract (`https://www.fahr.gov.ae/portal/userfiles/assets/documents/b8de69d7.pdf`)

## Generate Invented Contract, Promise, Pair, & Photo Cases
Generate 24 Arabic-only contract cases (`clean_page`, `scan`, `photo`), 24 paired promise cases (`text`, `screenshot`, `poster`), 20 whole-check promise+contract pairs, and 46 phone-like demo form photos:
```bash
python -m testset.generator --count 24
python -m testset.promise_generator --count 24
python -m testset.pair_generator
python -m testset.photo_generator
```

## Run Checking Logic Tests (Offline Fixtures)
Runs `DocumentReaderPipeline` / `read_promise`, full `POST /api/checks` (`--kind pairs`), and offline photo retake checks (`--kind photos`) against deterministic fixtures (**not** real model accuracy):
```bash
python -m testset.score --kind contracts
python -m testset.score --kind promises
python -m testset.score --kind pairs
python -m testset.score --kind photos
python -m testset.score --kind all
```

## Record & Score Real Model Outputs
Record real readings per model slot (for example Gemini on `reading_a` and Claude on `reading_b`, or Adaption later):
```bash
python -m testset.record_readings --slot reading_a --model gemini:gemini-3.8-flash --out-dir testset/recorded_readings
python -m testset.record_readings --slot reading_b --model claude:claude-sonnet-5-5 --out-dir testset/recorded_readings
python -m testset.score --kind all --readings-dir testset/recorded_readings
```
Or run both live models in one pass:
```bash
python -m testset.score --kind all --live --model-a gemini:gemini-3.8-flash --model-b claude:claude-sonnet-5-5
```
