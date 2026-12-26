# SameDeal check API

From the repository root, install the reader dependencies and run the service in fixture mode.

```powershell
python -m pip install -r reader/requirements.txt
$env:SAMEDEAL_FAKE_READERS = '1'
python -m api.check_server
```

The service binds to loopback on port 8766 unless `HOST` or `PORT` says otherwise (see Hosting below). Set `NEXT_PUBLIC_SAMEDEAL_API_URL=http://127.0.0.1:8766` in the web app. `SAMEDEAL_CHECK_PORT` or `PORT` changes the port. `SAMEDEAL_ALLOWED_ORIGINS` is a comma-separated list of exact origins and defaults to `http://localhost:3000`. Browser requests from any other origin are refused. Local command-line requests can omit the Origin header.

The endpoint accepts multipart `POST /api/checks` with one `promise_text` UTF-8 field or a `promise_file` picture or PDF, plus a `contract_file` picture or PDF. A picture is PNG, JPEG, HEIC/HEIF, WebP or GIF; an animated one or an image sequence is refused. Uploads may be at most 10 MiB each. PDFs may have at most 20 pages. A PDF with up to 1,024 stray bytes before or after it (a mail program's note, a byte mark) is read without them; one that is damaged or cut short is refused (`invalid_pdf`), and one locked with a password says so (`password_protected_pdf`). Word and other office files return `office_file`: they have no pages to draw, so the person is asked to save a PDF. A picture over 20 megapixels is made smaller, up to 52 megapixels; a larger one is refused. A PDF page is drawn at 200 dpi, or smaller so that one page stays under 20 megapixels and all pages together under 80. HEIC, HEIF, WebP, GIF and large pictures are turned into JPEG in a separate process one at a time and with a 20-second limit (`api/convert.py`). A photo with a longer side below 900 pixels returns HTTP 422 with error and needs_retake fields plus low_resolution details before either reader starts. The service checks the file contents, writes a temporary file only while its reader runs, and deletes it on both success and failure.

`POST /api/message-check` is separate from a contract check. It accepts multipart `message_text` UTF-8 or a picture as `message_file` (the same kinds), and a required `consent` field of `true` or `false`. It returns `MessageCheckResult` (`api/scam_check.py`).

- Without consent nothing leaves the machine. Local passport-retention, fee and personal-email rules still run on typed text.
- With consent, an AI model on Adaption (`qwen3.5-397b`) reads the redacted message for warning signs, using the prompt, labels and quote check of [`warning_model/`](../warning_model/README.md). A sign counts only when plain code finds its quoted words in the message, or in the words read from the picture; the model writes nothing the worker sees. The local rules are the backup.
- Kariaa receives redacted English. A picture goes to Adaption as it is, to be read and put into English in one call, and a typed message that does not positively read as English is translated there first, redacted. A reply that is unmarked, far shorter than the message, or has words left untranslated is not sent to Kariaa.
- `state` is one of:
  - `signs_found`: at least one warning sign.
  - `no_signs_found`: typed text that passed the strict English check, was checked as typed by both the model and Kariaa, and showed no sign. Nothing else can produce it.
  - `no_signs_in_translation`: the same for anything that was translated and for every picture. No sign was spotted in the translation, but parts may be missing. `no_signs_notice` says so.
  - `could_not_check`: translation or Kariaa failed, or nothing was found without both the model and Kariaa checking (no consent, fixture mode, or a failed model call). Signs found anyway are listed.
- `model_status` and `kariaa_status` are `not_sent`, `checked` or `could_not_check`. `model_status` is `could_not_check` when the call fails, the reply cannot be read, or it names a sign it cannot quote. `partial` is true unless both are `checked`.
- Redaction removes emails, link paths/queries, every word mixing letters and digits, and every number of 5 or more digits (any script, any separator except whole words), pay and fees included: neither the model nor Kariaa sees amounts in typed text. Names may remain. Known limits: `docs/message-check-limits.md`.
- `passport_line_to_check` and `fee_line_to_check` (severity `low`) are raised instead of `original_passport_demand` and `upfront_fee_demand` when the rule cannot tell. For a picture, the local rules run on the words read from it.
- Model signs have `origin: "SameDeal"`, severity `high` or `elevated`, and the codes `debt_bondage` (fees and loans), `retention_of_identity_documents`, `withholding_of_wages`, `excessive_overtime`, `restriction_of_movement`, `isolation`, `intimidation_and_threats` and `deception`. The first two and `deception` carry an ILO `source`; the others have none yet. A model sign that a local rule already shows on the same line is left out.
- Each warning has a `kind`: `warning_sign`, or `missing_information` (`no_company_named`). Missing information alone is not a sign.
- `quote` is always the worker's own line or its translation (`quote_source`). A sign about something missing has an empty quote and `quote_source: "no_line"`.
- Both no-signs states carry a notice that this does not mean the job is genuine or safe. Every result carries `privacy_notice`.

Set `SAMEDEAL_FAKE_SCAM_CHECK=1` for the no-network demo/CI mode: local rules only, `kariaa_status: "not_sent"`.

Responses use `CheckResult` (with optional `rule_flags` from published India-to-Gulf corridor rules and optional `recruiter_facts` carrying `recruiting_agent_name`, `recruiting_agent_license`, `recruitment_fee_amount` as read plus `fee_comparison` when recruiter facts are included; live mode enables `include_recruiter_facts=True`). Document text is blank and comparison facts carry their source quotes. The endpoint keeps no case record, raw text or quotes from ordinary uploads on disk and sends `Cache-Control: no-store`. The local support-group store is a separate call and applies its own field allowlist.

Fixture mode always returns an explicitly invented result from the stored test set. It makes zero provider calls and does not treat uploaded inputs as fixture evidence. For live mode, remove `SAMEDEAL_FAKE_READERS` from the environment. It needs `GEMINI_API_KEY` and `ADAPTION_API_KEY`, read through `reader/env.py`. Without them requests return `reader_not_connected` with HTTP 503. The original sample server still runs separately with `python -m api.sample_server`.

`POST /api/job-market` is separate from a contract check. It accepts JSON (`{"job_title","country","city"?,"monthly_pay"?,"currency"?,"consent"?}`, max 4 KiB; unknown fields are refused) and sends Kariaa only the English job title and place (`sent_to_kariaa`). Only a real JSON `consent: true` counts as consent; `"true"`, `1`, a missing field or any other value means no. Without consent, nothing is sent to Kariaa and the cache is not used: it returns a normal HTTP 200 result with `sent_to_kariaa: null`, `pay.status: "not_enough_data"`, `pay.reason: "consent_needed"`, `jobs.status: "not_enough_data"`, and the `nothing_sent` and `consent_needed` notices. Hindi/Arabic or blank titles send nothing and return `not_enough_data` (`no_english_job_title`). Pay is compared in plain code only when currency and period match and at least three matching listings are returned; otherwise status is `not_enough_data`. Up to five similar jobs are returned and labelled as found online, not checked by us. Failures or timeouts return `could_not_check`. Set `SAMEDEAL_FAKE_JOB_MARKET=1` (or `SAMEDEAL_FAKE_READERS=1`) for no-network fixture mode; invented demo mode sends nothing, so it returns `sent_to_kariaa: null` with the `nothing_sent` notice and keeps working without consent.

`POST /api/case-brief` returns a **draft** brief about one shared case for a support group helper, in English and Hindi (`case_agent/`). It accepts JSON (`application/json`, max 256 KiB): `{"case": {...}, "matches": [...]}` as described under "Input" in [`case_agent/README.md`](../case_agent/README.md). `matches` may be left out and holds at most 30 cases.

- **Who writes it.** A model helps only when every case in the request is one of the invented cases stored in `case_agent/samples.py`; code checks the values itself, so `invented: true` alone is not enough. Any other case is written by code alone and nothing is sent anywhere (`run.outcome: "code_only"`). Fixture mode and a service without `ADAPTION_API_KEY` always write by code. `run.guard` lists what the [guard](../agent_guard/README.md) allowed and refused, by rule number and with no text from the case.
- **The reply** is the brief: `case_id`, `case_date`, `invented`, `status: "draft"`, `approved_by: null`, `notice_en`, `notice_hi`, `sections` (each line has `en`, `hi`, `ids` and `by`), `stats` and `run`. A person edits and approves it; the service cannot send or file it.
- **Nothing is stored or logged:** no case, brief or recruiter name. The recruiter is only compared, never written into the brief.
- **Refusals:** unknown fields anywhere, duplicate JSON keys, NaN and Infinity, and numbers or text out of bounds.
- **Limits:** the visitor limit counts every request. A run that uses the model also counts toward a daily limit of its own (`SAMEDEAL_DAILY_BRIEF_LIMIT`, apart from the one for checks) and takes one of `SAMEDEAL_MAX_CHECKS` places of its own; when either is used up, code writes the brief instead of an error, with `run.outcome: "limit_reached"`.
- **Invented or not:** `invented` in the reply and the "Invented example" notice are true only for the stored samples, whatever the request says.
- **Longest it can take:** 150 seconds with the model (30 per model call), after which code finishes it. A code-written brief takes well under a second.

| HTTP | Error codes |
| --- | --- |
| 400 | `invalid_request_length`, `invalid_multipart`, `empty_request`, `missing_contract_file`, `exactly_one_promise_required`, `empty_file`, `empty_promise_text`, `invalid_promise_text` |
| 400 (message check) | `exactly_one_message_and_consent_required`, `invalid_consent`, `empty_message_text`, `invalid_message_text` |
| 400 (case brief) | `empty_request`, `invalid_json`, `unexpected_field`, `invalid_case` |
| 400 (job market) | `invalid_json`, `unexpected_field`, `unsupported_country`, `invalid_city`, `invalid_pay`, `invalid_currency`, `invalid_job_title` |
| 403 | `origin_refused`, `cors_preflight_refused` |
| 404 | `not_found` |
| 413 | `payload_too_large`, `file_too_large`, `image_size_limit`, `text_too_long` |
| 415 | `unsupported_media_type`, `unsupported_file_type`, `office_file` |
| 422 | `invalid_image`, `invalid_pdf`, `password_protected_pdf`, `pdf_too_slow` (took too long to open and draw; not the same as damaged), `too_many_pages`, `needs_retake`, `not_a_contract`, `no_terms_in_promise` |
| 429 | `rate_limited`, `daily_limit_reached` |
| 502 / 503 / 504 | `reader_failed` / `reader_not_connected` or `service_busy` / `timeout` |

What is not one of the requests above gets one of these codes too, never a page from the Python library: a method the service does not serve, 404 `not_found`; an over-long request line or header, or too many headers, 414 or 431 `payload_too_large`; a request that cannot be read as HTTP, 400 `invalid_request_length`. The `Server` header says `samedeal` and no version.

A comparison is only returned when both documents hold something to compare. `no_terms_in_promise`: neither reader found any term in the promise. `not_a_contract`: neither found a single term in the contract file apart from a job title, as with a CV, a photo of something else or a blank page. A term a reader saw but could not settle counts as found. Promise and message text can have 20,000 characters at most.

Run the offline checks with `python -m unittest api.test_check_server api.test_live_readers api.test_scam_check api.test_job_market api.test_limits api.test_case_brief case_agent.test_case_agent engine.test_compare -v`.

## Live readers

Each document is read twice, by models from two different companies. Both calls of a pair run at the same time. The pairs are named in one place, `PRIMARY_READERS` and `BACKUP_READERS` in [`reading_service.py`](reading_service.py).

| Pair | Reading A (straight from the document) | Reading B (through English) |
| --- | --- | --- |
| Primary | `gemini:gemini-3.5-flash-lite` | `adaption:deepseek-v4.1-flash-1017`, `reasoning_effort: none` |
| Backup | `adaption:deepseek-v4.1-flash-1017`, `reasoning_effort: none` | `adaption:glm-5.3-flash`, `reasoning_effort: none` |

**Retries.** A call that fails with HTTP 500, 502, 503 or 504, or loses its connection, is tried up to twice more — after 1 second, then after 3 seconds — for both providers. A 503 that came back within 10 seconds gets a third retry, after another 10 seconds: an overloaded model often answers a little later. All of it happens inside the same 45 seconds (35 seconds with the backup on, and the same 145 seconds for the whole check), and a retry that cannot start in time does not start. So retries do not lengthen the worst case: two documents take 90 seconds of reading at most with the backup off. A 429, a timeout, a refusal or a bad reply is never retried. The last failure is treated like a first.

A message check with consent retries the same failures only once, after 1 second, for its Adaption and Kariaa calls; a certificate error is not retried. A second failure is handled as a single failure was before, and never ends in a no-signs state. An Adaption call waits up to 20 seconds and a Kariaa exchange up to 15 (three requests of 5), so a check takes at most 55 seconds without retries and 113 with every call retried. A retry is skipped unless it and the calls after it fit in the 145 seconds a check has. These limits bound each wait for the network, so a reply that trickles in can take longer. The job-market lookup does not retry.

**The backup pair is off by default.** A failed Gemini call then returns the usual error (`reader_failed` or `timeout`). It stays off because it misses the 2% bar (below); `SAMEDEAL_BACKUP_READERS=1` turns it on, and that is the team lead's decision. Turned on, a document is read again by the backup pair when the Gemini call returns HTTP 429, 500, 502, 503 or 504, cannot connect, or passes the time limit. The primary pair is then dropped whole, its Adaption call with it, and nothing from it is used. Any other Gemini failure, or an Adaption failure while Gemini answers, is an error (`reader_failed`, `timeout`, or `reader_not_connected` for a missing key): a failed call is never a reading and never "not stated". If Adaption is down there is no valid pair. Each switch to the backup is printed to the service's error output.

### How the backup was chosen

Replay of saved readings of `testset/hard` (cases H01 to H20, 220 facts), with no model call. "Silent" is wrong with no warning. Each cell is **before → now**: "before" is the checks of [PR 39](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/39), "now" is the checks of 24 December after [PR 122](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/122). One number with no arrow did not change. The times are from the readings of 21 December.

| Reading A + reading B | Right | Cannot verify | Silent | Wrong with warning | Slowest call A / B |
| --- | --- | --- | --- | --- | --- |
| Primary, for comparison: Gemini Flash-Lite + DeepSeek | 116 → 117 | 102 → 103 | 1 → 0 | 1 → 0 | 11.9 s / 24.3 s |
| **Backup: DeepSeek + GLM** | **62 → 63** | **151 → 152** | **5** | **2 → 0** | 16.6 s / 24.5 s |
| GLM + DeepSeek | 62 → 63 | 149 → 150 | 8 → 6 | 1 | 28.6 s / 24.3 s |
| DeepSeek + Qwen | 79 | 131 | 8 | 2 | 16.6 s / 78.4 s |
| GLM + Qwen | 54 → 53 | 154 → 157 | 12 → 10 | 0 | 28.6 s / 78.4 s |

The primary pair was read a second time, live, on 24 December (19 of the 20 cases, 209 facts; one call failed; the service's default page pictures; `testset/hard/live_readings_2026-12-24/`). "Before" here is the checks as they stood that evening, before the rules against silent errors ([PR 119](https://github.com/p4rthh/forgehacks-dec-2026-main/pull/119)):

| Readings of 24 December | Right | Cannot verify | Silent | Wrong with warning |
| --- | --- | --- | --- | --- |
| Gemini Flash-Lite + DeepSeek | 104 | 100 → 104 | 4 → 0 | 1 |

**The new numbers are not held out.** The rules of 24 December were built by looking at these same 20 papers and these readings, so they say how the checks do on papers they were fitted to, not how they will do on a new one. The two runs also show how much the readers vary: with the same prompt, and the checks as they stood just before PR 119, the readings of 21 December gave 1 silent error in 220 facts and those of 24 December 4 in 209 (the same papers, less the one that failed).

**The backup is much weaker than the primary, and no pair without Gemini meets the 2% bar for silent errors on these cases.** DeepSeek + GLM is closest at 5 of 220 (2.3%); on the even-numbered cases alone it has 1 of 110. All five of its silent errors are both models answering "not stated" for a term that is there. DeepSeek + Qwen reads more, but is wrong more often and once passed the 35-second limit.

### Time limits

Each model call has 45 seconds from start to finish with the backup off (the default), or 35 seconds with the backup on, and one check has 145 seconds. With the backup off, the worst case is 45 seconds a document, 90 in total. With it on, in the worst case each document waits the full 35-second limit for its first pair, then the full 35-second limit for the backup (four steps of 45 would be 180 seconds, past 145):

| Step (backup on) | Seconds |
| --- | --- |
| Promise: primary pair, both calls at once, Gemini times out | 35 |
| Promise: backup pair, both calls at once | 35 |
| Contract: primary pair, Gemini times out | 35 |
| Contract: backup pair | 35 |
| Total, out of 145 | **140** |

The 5 seconds left cover checking and drawing the pages; a four-page contract took about 1.1 seconds to check and 1.5 seconds each time it was drawn. A check that still passes 145 seconds returns `timeout`, and no backup call is started after that.

### Provider limits

- **Gemini free tier, 500 requests a day on Flash-Lite:** one check makes two (promise and contract), and each can be retried up to twice, or three times after a quick 503, so up to eight. In the very worst case 500 requests a day guarantees **62 full checks a day** (250 if nothing is ever retried). The default `SAMEDEAL_DAILY_LIVE_LIMIT` stays at **125**, which is no longer a guarantee if every call needs all its retries (up to 1,000 requests). The count restarts with the service, and anything else using the same key spends the same 500.
- **Gemini free tier, 15 requests a minute on Flash-Lite:** about **7 checks a minute**, fewer when calls are retried. The service counts them itself (`SAMEDEAL_GEMINI_PER_MINUTE`): a check holds its 2 before anything is read, waits up to 20 s for them (not at all with the backup readers on), and is otherwise answered `service_busy`. So the worker waits or is told to try again, and no check is turned away half way through. It cannot see other use of the same key, or a second instance.
- **Adaption, 25 requests a minute on the account:** a normal contract check makes 2, about 12 checks a minute, or up to 8 if both need all their retries. A message check makes 1 (typed English) or 2 (anything translated, and every picture), or up to twice that if calls are retried. With the backup on, a check that falls back makes up to 6, or 24 with all the retries. Past the limit a check returns `reader_failed`. The Gemini count above keeps checks to about 15 of these a minute, which leaves about 10 for message checks and case briefs; nothing counts Adaption's own.


## Live timing, retakes and repeated demos

The socket has a 20-second idle limit while receiving the upload. The upload as a whole may take 30 seconds plus one second for every 8 KiB received, and never more than 300 seconds. After the first 30 seconds, each further 30 seconds must also bring at least 2 KiB a second, so bytes sent now and then do not hold a place. The web app gives up sooner, at 180 seconds. Once the upload is complete, the API allows up to 145 seconds for the check and returns HTTP 504 with error timeout if it exceeds the budget. Each model call has 45 seconds from start to finish with the backup off, or 35 seconds with it on (see Live readers). In-progress calls are limited to four. A model call gets only the time its check has left, and an expired check starts none. An upload is written to the service's own temporary folder and deleted once read; a killed service's folder is cleared at the next start.

A low-resolution retake response is:

```json
{"error":"needs_retake","needs_retake":true,"issues":[{"code":"low_resolution","document":"contract","page":1,"message":"Retake the photo with at least 900 pixels on its longer side.","details":{"reason":"too_small","width":640,"height":480,"min_long_side":900}}]}
```

The response names which photo needs replacement and leaves the comparison unevaluated. The same HTTP 422 `needs_retake` shape is also returned when the offline quality check or either document reader sets `quality.needs_retake` (for `blurry`, `too_dark`, `glare`, `cut_off`, `page_missing`, or `too_small` in `details.reason`), before invoking the engine or making further reader calls.

Set `SAMEDEAL_CACHE_READINGS=1` before launching the live server to enable the gitignored local cache in `api/.readings-cache/`. It reuses live readings only for byte-matched invented fixtures in the repository. The cache key includes the input hash, document side, model identities and reader code digest. Ordinary uploads bypass the cache and fixture mode never incurs provider calls.

## Page pictures sent to the models

One setting, `SAMEDEAL_MODEL_IMAGE`, says how a page is given to the models: `png` (the default), `jpeg:<quality>` or `jpeg:<quality>:<longest side in pixels>`, each optionally followed by `+ultra_high`, which asks Gemini to look at each picture with 2,240 tokens instead of its usual 1,120 ([Google's page](https://ai.google.dev/gemini-api/docs/media-resolution)). Under the default, a PDF of more than four pages goes as JPEG at quality 90 and the same size in pixels, so that the request stays within what a provider takes. Do not change the default without a live comparison on the hard set: `python -m testset.compare_images` says what that sends and costs, and sends it only with `--live --out <folder>`. It also times a 10-page and a 20-page contract against the real providers.

With the model calls faked, a grainy 20-page scan took 14 seconds and 0.5 GB on its own, and 24 seconds and 1.4 GB with three at once; the largest request was 15 MB. How long real providers take to read 20 pages has not been measured, and each model call still has 45 seconds.

## Disagreement agent

Set `SAMEDEAL_AGENT=1` to let the agent in [`agent/`](../agent/README.md) tell the worker what to do next about each fact left as "Cannot verify". It is off by default, and with it off the reply is the same as without the agent. With it on, a response may carry the optional `next_steps` field. **The agent calls no model for a real upload**: no planner and no second look; code writes every step from fixed sentences. Besides the terms of each document, a step is given for a term the comparison could not compare and for a recruiter name or licence number that could not be read (`fact` is then the recruiter fact's name). `agent_trace` and second looks are for documents code knows are invented. In fixture mode no provider is called: the response carries an invented trace and next step, and the contract term they are about is shown as "Cannot verify".

A team member authorized to use the live providers can run the following command. It starts the service itself, sends invented pair 1 (text), pair 3 (poster) and pair 5 (screenshot), and prints for each pair that is read the duration, the models called, every fact against the truth (a total pay the code worked out gets its own line, checked as basic pay plus stated cash allowances, and is not counted as a reading) and the credits used, estimated from token counts. It stops before the next pair at 10 credits. It spends credits and is excluded from CI.

```powershell
python -m api.live_smoke --live
python -m api.live_smoke --live --gemini-off --pairs 1
```

Pair 3's contract is a glare photo that the service must send back (`needs_retake`), so no model reads that pair. The second command proves the backup pair: it turns the backup on for that run and answers every Gemini call with a 503 without sending it. `--port 8766` uses a service that is already running instead, without the model and credit lines.

## Whole-product test

`python -m api.product_test` fakes a busy model (429, 503), a timeout, a cut-off reply and Kariaa down: nothing is sent and no key is needed.
Add `--live` to also try every address on the real services with invented data, the agent off and on; it needs both keys and spends credits.
It stops by itself at 3 Adaption credits (estimated) or 120 outside calls, both set in [`product_test.py`](product_test.py).
The report starts with any value shown with confidence that is wrong, then PASS, SLOW or FAIL for each step, and holds no document text.
It ends with the steps to try saved cases by hand. Exit code 1 means a step failed or did not run.

## Hosting

`Dockerfile` (repository root) builds the service with pinned versions and runs it as a non-root user. CI builds it, starts it in fixture mode, calls `/healthz` and sends one sample check.

```powershell
docker build -t samedeal-check .
```

```powershell
docker run --rm -p 127.0.0.1:8766:8766 -e SAMEDEAL_FAKE_READERS=1 -e SAMEDEAL_FAKE_SCAM_CHECK=1 samedeal-check
```

`GET /healthz` returns `{"status":"ok"}`, and `HEAD /healthz` the same without the body. It reads nothing, calls no model and is not counted by any limit.

At start the service prints one line: live or fixture for each part, the allowed origins, the visitor address header, the limits, and whether each key is set (never its value). Each refused or failed POST or preflight then prints `request failed: route=… status=… code=…`, with the exception's class name when there is one, and no text from the request, the reply or the exception. `SIGTERM` stops it cleanly.

| Variable | Default | Meaning |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (the container sets `0.0.0.0`) | Address to listen on |
| `PORT` | `SAMEDEAL_CHECK_PORT`, else `8766` | Port; most hosts set it themselves |
| `SAMEDEAL_ALLOWED_ORIGINS` | `http://localhost:3000` | Exact origins of the web app, comma-separated, no trailing slash |
| `SAMEDEAL_VISITOR_LIMIT` | `60` | Requests one visitor may send in 10 minutes, over all four POST endpoints (`rate_limited`) |
| `SAMEDEAL_MAX_CHECKS` | `4` | Checks running at once; job-market lookups and model-written case briefs each have the same number of places of their own |
| `SAMEDEAL_MAX_UPLOAD_MB` | `80` | Upload data held at once, over all four POST endpoints, in MiB (at least 21). One address may hold half of it, or a quarter when `SAMEDEAL_CLIENT_IP_HEADER` is set, and always one full request. An upload over the budget is read, thrown away and answered `service_busy`. Forms are also parsed one at a time, because parsing one takes about ten times its size in memory |
| `SAMEDEAL_DAILY_LIVE_LIMIT` | `125` | Live checks in one UTC day, all visitors together; `0` turns live checks off (`daily_limit_reached`) |
| `SAMEDEAL_GEMINI_PER_MINUTE` | `15` | Gemini requests in any 60 seconds, all checks together: the free tier's limit. A check holds 2 before anything is read, waits up to 20 s for them (not at all with the backup on), and is otherwise answered `service_busy` with nothing read or counted. A retry is made only while the minute has room. A `429` is never waited for or tried again. Raise it on a paid key |
| `SAMEDEAL_DAILY_BRIEF_LIMIT` | `25` | Model-written case briefs in one UTC day; `0` leaves every brief to code |
| `SAMEDEAL_BACKUP_READERS` | not set | `1` lets the backup pair read a document when Gemini is down (see Live readers) |
| `SAMEDEAL_SOURCES_DATASET_ID` | not set | Adaption dataset of the official passages, for the case brief's hosted search |
| `SAMEDEAL_CLIENT_IP_HEADER` | not set | The one header the host's proxy writes the visitor's address in |
| `KARIAA_API_KEY` | not set | Optional Kariaa API key (`kra_…`), sent as `Authorization: Bearer` to avoid the 10-searches/hour unkeyed limit on `search_jobs`; never logged or returned |

- **Set `SAMEDEAL_CLIENT_IP_HEADER` behind a proxy.** Without it every visitor appears to have the proxy's address and shares one limit. Name only a header the host's own documentation says its proxy writes (Railway: `X-Real-IP`). Only the last entry is read. Never set it when the service is reachable without that proxy, because a sender could then type any address.
- **The daily limit counts** a contract check that reaches a reader, a message check with consent, and a job-market lookup that sends a title (model-written case briefs have their own count). It does not count refused uploads, cached readings or fixture mode. A check that fails at the provider still counts.
- **Counts are kept in memory.** A restart or a sleep starts them again, and two instances count separately: run one instance, and also set a spending limit with each provider.
- **The browser must send uploads straight to this service**, not through the web host. Build the web app with `NEXT_PUBLIC_SAMEDEAL_API_URL` set to the service's HTTPS address and list the web app's origin in `SAMEDEAL_ALLOWED_ORIGINS`.
- **Allowed origins stop other websites, not scripts:** a request with no `Origin` header is accepted, so the limits above are what protects the credits.
- Keys are set as the host's secret variables (`reader/env.py` reads them). Never put them in the image or the repository; `.dockerignore` leaves `.env` files out.

### Check a deployed service

```powershell
python -m api.deploy_check --service https://<service> --site https://<site>
```

It only gets the two addresses and prints one line per check, `PASS`, `FAIL` or `NOT CHECKED`; the exit code is 1 on any `FAIL`. It looks at https, the health address, the allowed origins, uploads just under and over 10 MiB, bad input, the per-visitor limit and whether the site was built for this service. It takes about a minute, longer on a slow line.

- **By default it spends nothing:** every upload it sends is refused before a model reads it, so the model keys are not tried. `--one-check` adds one real contract check on the invented papers.
- **It uses up your allowance.** The limit is tried by reaching it, so that address is refused for up to 10 minutes. If the service counts the proxy's address instead of the visitor's, everyone is. `--no-limit-probe` leaves it out; `--visitor-limit` says what `SAMEDEAL_VISITOR_LIMIT` was set to, if not 60.
- **One thing it cannot see:** from one machine, the proxy's address and yours look alike. While yours is refused, try one check from another network. The service's start-up line also says which `client_ip_header` it was given.

### Many visitors at once

```powershell
python -m api.load_check
```

It starts the service itself with stand-in readers that answer after 4 to 12 s, sometimes 30 s and sometimes with an error, sends 1, 3, 10 and 30 checks at once with a small PDF, a 20 page scan, a 50 megapixel photo, a HEIC photo and all of them mixed, and then 200 checks one after another. It prints the waiting times, the answers, the most memory held and what was left behind. No model is called. It takes about 20 minutes; `--quick` takes a few. The results are in [docs/service-safety.md](../docs/service-safety.md#many-visitors-at-once-111).
