# SameDeal check API

From the repository root, install the reader dependencies and run the service in fixture mode.

```powershell
python -m pip install -r reader/requirements.txt
$env:SAMEDEAL_FAKE_READERS = '1'
python -m api.check_server
```

The service binds to loopback on port 8766. Set `NEXT_PUBLIC_SAMEDEAL_API_URL=http://127.0.0.1:8766` in the web app. `SAMEDEAL_CHECK_PORT` changes the port. `SAMEDEAL_ALLOWED_ORIGINS` is a comma-separated list of exact origins and defaults to `http://localhost:3000`. Browser requests from any other origin are refused. Local command-line requests can omit the Origin header.

The endpoint accepts multipart `POST /api/checks` with one `promise_text` UTF-8 field or `promise_file` PNG/JPEG, plus `contract_file` PNG/JPEG/PDF. Uploads may be at most 10 MiB each. PDFs may have at most four pages. Images and rendered PDF pages are capped at 20 megapixels. A photo with a longer side below 900 pixels returns HTTP 422 with error and needs_retake fields plus low_resolution details before either reader starts. The service checks the file contents, writes a temporary file only while its reader runs, and deletes it on both success and failure.

`POST /api/message-check` is separate from a contract check. It accepts multipart `message_text` UTF-8 or a PNG/JPEG `message_file`, and a required `consent` field of `true` or `false`. It returns `MessageCheckResult` (`api/scam_check.py`).

- Without consent nothing leaves the machine. Local passport-retention and personal-email rules still run.
- With consent, a picture goes to Adaption as it is, and a typed message that does not positively read as English goes there redacted, to be put into English. Kariaa then receives the redacted English text. A reply that is missing or does not read as English is not sent on.
- Redaction removes emails, link paths/queries, every word mixing letters and digits, and every number of 5 or more digits (any script, any separator except whole words), pay and fees included: Kariaa no longer sees amounts. Names may remain. Known limits: `docs/message-check-limits.md`.
- `passport_line_to_check` (severity `low`) is raised instead of `original_passport_demand` when the passport rule cannot tell.
- `state` is `could_not_check` when Kariaa or translation fails, times out or changes its format, and whenever nothing was found without Kariaa (no consent, or fixture mode): the two local rules alone never report `no_signs_found`. Local warnings are kept.
- `quote` is always the worker's own line or its translation (`quote_source`). A sign about something missing has an empty quote and `quote_source: "no_line"`.
- `no_signs_found` carries the notice that this does not mean the job is genuine or safe. Every result carries `privacy_notice`.

Set `SAMEDEAL_FAKE_SCAM_CHECK=1` for the no-network demo/CI mode: local rules only, `kariaa_status: "not_sent"`.

`POST /api/job-market` is separate from a contract check. It accepts JSON (`{"job_title","country","city"?,"monthly_pay"?,"currency"?}`, max 4 KiB; unknown fields are refused) and sends Kariaa only the English job title and place (`sent_to_kariaa`). Hindi/Arabic or blank titles send nothing and return `not_enough_data` (`no_english_job_title`). Pay is compared in plain code only when currency and period match and at least three matching listings are returned; otherwise status is `not_enough_data`. Up to five similar jobs are returned and labelled as found online, not checked by us. Failures or timeouts return `could_not_check`. Set `SAMEDEAL_FAKE_JOB_MARKET=1` (or `SAMEDEAL_FAKE_READERS=1`) for no-network fixture mode.

Responses use `CheckResult` (with optional `rule_flags` from published India-to-Gulf corridor rules and optional `recruiter_facts` carrying `recruiting_agent_name`, `recruiting_agent_license`, `recruitment_fee_amount` as read plus `fee_comparison` when recruiter facts are included; live mode enables `include_recruiter_facts=True`). Document text is blank and comparison facts carry their source quotes. The endpoint keeps no case record, raw text or quotes from ordinary uploads on disk and sends `Cache-Control: no-store`. The local support-group store is a separate call and applies its own field allowlist.

Fixture mode always returns an explicitly invented result from the stored test set. It makes zero provider calls and does not treat uploaded inputs as fixture evidence. For live mode, remove `SAMEDEAL_FAKE_READERS` from the environment. It requires the merged promise reader and backend Gemini and Anthropic configuration through `reader/env.py`. Until available, requests return `reader_not_connected` with HTTP 503. The original sample server still runs separately with `python -m api.sample_server`.

| HTTP | Error codes |
| --- | --- |
| 400 | `invalid_request_length`, `invalid_multipart`, `empty_request`, `missing_contract_file`, `exactly_one_promise_required`, `empty_file`, `empty_promise_text`, `invalid_promise_text` |
| 400 (message check) | `exactly_one_message_and_consent_required`, `invalid_consent`, `empty_message_text`, `invalid_message_text` |
| 400 (job market) | `invalid_json`, `unexpected_field`, `unsupported_country`, `invalid_city`, `invalid_pay`, `invalid_currency`, `invalid_job_title` |
| 403 | `origin_refused`, `cors_preflight_refused` |
| 404 | `not_found` |
| 413 | `payload_too_large`, `file_too_large`, `image_size_limit` |
| 415 | `unsupported_media_type`, `unsupported_file_type` |
| 422 | `invalid_image`, `invalid_pdf`, `too_many_pages`, `needs_retake` |
| 502 / 503 / 504 | `reader_failed` / `reader_not_connected` or `service_busy` / `timeout` |

Run the offline checks with `python -m unittest api.test_check_server api.test_scam_check api.test_job_market engine.test_compare -v`.


## Live timing, retakes and repeated demos

The socket has a 20-second idle limit while receiving the upload. Once the upload is complete, the API allows up to 145 seconds for the check and returns HTTP 504 with error timeout if it exceeds the budget. Each provider request has a 35-second socket timeout. In-progress calls are limited to four, and an expired check starts no further document reads.

A low-resolution retake response is:

```json
{"error":"needs_retake","needs_retake":true,"issues":[{"code":"low_resolution","document":"contract","page":1,"message":"Retake the photo with at least 900 pixels on its longer side.","details":{"width":640,"height":480,"min_long_side":900}}]}
```

The response names which photo needs replacement and leaves the comparison unevaluated. The same HTTP 422 `needs_retake` shape is also returned when the offline quality check or either document reader sets `quality.needs_retake` (for `blurry`, `too_dark`, `glare`, `cut_off`, `page_missing`, or `too_small` in `details.reason`), before invoking the engine or making further reader calls.

Set `SAMEDEAL_CACHE_READINGS=1` before launching the live server to enable the gitignored local cache in `api/.readings-cache/`. It reuses live readings only for byte-matched invented fixtures in the repository. The cache key includes the input hash, document side, model identities and reader code digest. Ordinary uploads bypass the cache and fixture mode never incurs provider calls.

A team member authorized to use the configured live providers can run the following command against a live server. It uses invented pair 1 (text), pair 3 (poster), and pair 5 (screenshot), prints the request duration and fact verdicts, and can incur provider charges. It is excluded from CI.

```powershell
python -m api.live_smoke --live
```
