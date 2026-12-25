# Trying to break the check service (issue #19)

Tested on 2026-12-22 IST (2026-12-21 UTC) on one Windows machine, on loopback, with fake readers and invented files. No model was called, nothing was paid for, and no deployed or third-party service was attacked.

Findings are ordered by harm to a worker first, then cost, then everything else. A fix counts only once its PR is merged.

## Broke and fixed (all merged)

| # | What broke | Harm | Fix | Status |
|---|---|---|---|---|
| 1 | An empty, refused or cut-off model reply was read as "not stated" on every fact. | A worker is told the contract leaves out what was promised. | #30 | Merged |
| 2 | A PDF that stopped partway was "repaired", its lost pages drawn blank, and accepted. | Same as above. | #36 | Merged |
| 3 | A caller hanging up during an error reply put the error's text, which can quote a document, in the server's error output. | Private text in host logs. | #33 | Merged |
| 4 | A PDF under 1.5 KB took over a minute to draw and kept its check place. Four would stop all checks. | Service unusable. | #32 | Merged |
| 5 | An upload sent a byte at a time was never cut off. | Connections and threads held for ever. | #34 | Merged |
| 6 | Many large uploads at once were all held before any limit applied, and parsing one takes about ten times its size. | A small host runs out of memory and the service stops. | #45 | Merged |

#27 merged first, followed by #30, #32, #33, #34, #36 and #45.

## Found and still open

Points 3, 6, 8, 9 and 10 were worked on 2026-12-24 (#85), offline with fake models. Each says what is closed and what is only narrowed.

1. **Instructions planted in a document: narrowed, not closed.** For `passport_kept_by_employer`, `deductions_permitted`, `recruitment_fees_paid_by`, `job_title` and recruiter name and licence, `reader/support.py` turns a value into "cannot verify" when plain code finds evidence against it: the quote says otherwise or gives the act to the other party; it has no word of the term's family; it speaks to an AI or a reader; it hides characters or mixes look-alike letters inside a word; or, for typed promises, it is not in the typed text. Anything else is shown as before. A fault inside the check makes that one fact "cannot verify" instead of failing the whole check. Measured once on lines written by a second model that saw neither the rules nor the tests: 11 of 80 ordinary correct lines refused (5 without this check) and 11 of 40 planted lines still shown (37 without it). Errors that set and a later review showed were fixed afterwards, so those are the honest numbers, not the later ones. Tested with fake readers only, so whether real models obey is **unknown**. What remains open:
   - **A planted line written as a normal contract term passes, by design** ("The worker keeps the passport"). A photo or scan has no text of its own for code to hold a quote against. All 40 planted lines above were addressed to a reader; none was written as a term.
   - **An order worded in a way the rules do not list** passes.
   - **A "no deductions" worded with unlisted words between the "not" and the deduction** passes: code counts a "not" against deductions only when it stands close to the word for them, so that ordinary clauses ("shall not exceed 10%", "without prior notice") are still read.
   - **Limits, conditions and scope are not judged** ("only while on leave", "no deductions for food", "for two weeks").
   - **So do** an unrelated sentence that has a word of the term's family, a copy of the passport or a handover that does not say who keeps it, a bare label, and, in typed text, a denial or exception on another line or in another sentence. `reader/tests/test_quote_support.py` lists these as known to get through.
   - **A PDF's text layer is not used to accept or refuse a term a reader found**: in our Arabic PDFs it comes out reversed or as the wrong letters. Its one use (#93) is to leave a rest day "not stated" in a PDF typed throughout in English, when the text holds every line the readers quoted and no word for rest; a rest day written only in other words, or drawn with straight strokes, would be missed.
   - **Numbers, pay and allowances are not covered by this check.** A quote that talks to an AI still supports them if it names the term and the number. A detector added to `support.INSTRUCTION_DETECTORS` applies to every fact; none is plugged in yet.
   - **A recruiter name or licence** is not checked to be genuine.
   - **Some correct readings are lost.** Examples seen: a passport called only "the booklet", and a fee line with two payers where the rules understand one.
2. **A fact a reader did not answer** (#91): **closed**. A missing, unreadable-status or twice-answered entry is "cannot verify", never "not stated", and so is a term where both readers claimed to read it and neither gave a value and a line. What stays on purpose: one reader that claims a term with no value or no line, against one that says "not stated", ends "not stated". In the recorded readings of 21 December and the live ones of 24 December, no reply left out any of the eleven contract terms.
3. **Memory and held places**, what #45 leaves: **narrowed**. Sending nearly all of an upload and then a byte now and then held its place for the full 300 seconds (measured with a byte a second after 19.5 of 20 MB: 300 s); each 30 seconds must now bring 2 KiB a second, and the same caller was cut off after 60 s. A caller that keeps up 2 KiB a second still holds its place for up to 300 seconds. With `SAMEDEAL_CLIENT_IP_HEADER` set, one address may now hold a quarter of the cap (never less than one full request), so filling it takes four addresses, not two. Without the header nothing changed: behind a proxy, every visitor shares one half. A slow phone is held to the same 8 KiB a second average as before; the new floor is a quarter of that. Not tried on a real mobile network. Threads are still not capped, and the processes that draw PDFs are outside the upload cap. Measured on Windows with twelve full uploads at once (before #85): server peak 392 MB, against 917 MB before #45.
4. **Trickling headers** are limited only by 20 seconds of silence.
5. **A PDF just under the drawing limit** is drawn again by the reader, so it can hold a place for about 40 seconds.
6. **A PDF refused for being slow**: **closed in the service**. It now has its own code, `pdf_too_slow`, with its own sentence in the web app. If the drawing process could not start at all, every PDF would still be called damaged.
7. **Some damaged PDFs are still accepted** (#36 refuses those the PDF library has to repair). A file cut, or zero-filled, right where an earlier saved version ended opens as that version, without the later pages. Damage inside an image in a scan can pass while the rest is intact. The check is in `api/` only, so code that calls the reader directly does not get it.
8. **A killed server** can leave the upload it was reading in the system's temporary folder: **narrowed**. Each service now writes under its own locked folder, and the next start removes the folders whose owner is gone, and nothing else. The upload stays until that start. A folder left by an earlier version of the service is not removed, and neither is one on a host that never starts the service again.
9. **After the 145 second limit** the caller gets `timeout`: **narrowed**. A model call now gets only the time its check has left, both for our wait and as the request's own limit, so the check gives up its place when its time is up. The request's limit bounds each wait for the network, not the whole reply: a reply that trickles in can still run on after the place is given back, and for that long more calls can be running than there are places.
10. **A message written to steer the translating model** could get warning signs left out of the translation, which is all Kariaa sees: **narrowed**. The rules read the original words as well as the translation, for a picture too (the model is asked for both, and a translation that does not fit is refused). A message that code sees speaking to an AI is now never answered "no signs": it is "could not check", with any sign code found still listed. That check is a list of patterns, so new wording passes; on the 336 invented messages in `warning_model/testset` it also marks two ordinary ones (a Hindi and a Hinglish line saying an agency that kept passports was removed). A picture's original words are read by the same model that translates them, so one steered into writing other words as "the original" is not caught. Not tried against a live model.

## Many visitors at once (#111)

`python -m api.load_check` starts the real service with stand-in readers that answer after 4 to 12 s, one time in ten after 30 s, and one time in ten with an error or a timeout. It sends checks all at once and measures from outside. No model is called and every file is invented. The service has 3 places (`SAMEDEAL_MAX_CHECKS=3`), as it is hosted.

Run on 2026-12-25 IST in the service's own container, held to the hosted limits (4 processors, 4 GB), on a GitHub Actions runner:

| File | At once | Answers | Served: median / longest s | Told busy: median / longest s | Peak MB |
| --- | --- | --- | --- | --- | --- |
| small PDF | 1 | 1 ok | 14.6 / 14.6 | - | 185 |
| small PDF | 3 | 2 ok, 1 timeout | 16.2 / 16.2 | - | 305 |
| small PDF | 10 | 3 ok, 7 busy | 15.4 / 20.8 | 0.0 / 0.0 | 305 |
| small PDF | 30 | 2 ok, 1 reader failed, 27 busy | 43.0 / 43.0 | 0.1 / 0.1 | 307 |
| 20 page scan, 4 MB | 1 | 1 ok | 26.3 / 26.3 | - | 346 |
| 20 page scan, 4 MB | 3 | 1 ok, 2 timeout | 24.9 / 24.9 | - | 906 |
| 20 page scan, 4 MB | 10 | 2 ok, 1 timeout, 7 busy | 31.2 / 31.2 | 1.3 / 1.8 | 1172 |
| 20 page scan, 4 MB | 30 | 2 ok, 1 reader failed, 27 busy | 48.4 / 48.4 | 0.7 / 1.9 | 1226 |
| 50 MP photo, 8 MB | 1 | 1 ok | 18.5 / 18.5 | - | 752 |
| 50 MP photo, 8 MB | 3 | 1 ok, 2 reader failed | 18.5 / 18.5 | - | 1132 |
| 50 MP photo, 8 MB | 10 | 2 ok, 1 reader failed, 7 busy | 42.3 / 42.3 | 0.7 / 1.3 | 1515 |
| 50 MP photo, 8 MB | 30 | 3 ok, 27 busy | 22.3 / 40.4 | 1.0 / 1.5 | 1640 |
| HEIC photo, 6 MB | 1 | 1 ok | 22.8 / 22.8 | - | 1095 |
| HEIC photo, 6 MB | 3 | 2 ok, 1 timeout | 42.0 / 42.0 | - | 1256 |
| HEIC photo, 6 MB | 10 | 3 ok, 7 busy | 22.3 / 41.2 | 0.6 / 1.4 | 1480 |
| HEIC photo, 6 MB | 30 | 3 ok, 27 busy | 21.4 / 42.6 | 0.9 / 1.5 | 1643 |
| mixed | 1 | 1 ok | 13.2 / 13.2 | - | 1549 |
| mixed | 3 | 2 ok, 1 timeout | 45.7 / 45.7 | - | 2017 |
| mixed | 10 | 3 ok, 7 busy | 20.6 / 22.7 | 0.7 / 1.7 | 1881 |
| mixed | 30 | 2 ok, 1 reader failed, 27 busy | 22.8 / 22.8 | 0.7 / 2.0 | 1794 |

The "reader failed" and "timeout" answers are the stand-in readers' own, on purpose.

- **No visitor got a broken connection or an error that is not ours.** Over the limit, the answer is `service_busy`, within 2 s even while 30 files of 8 MB were arriving.
- **Memory:** the most held, the load command included, was 2,094 MB of 4,096.
- **After 200 checks**, 3 at once: memory at rest was 67 MB at the start, then 874, 886, 886 and 887 MB after each 50. It rises once and stays level. 5 threads, no temporary file left, no place still taken.
- **A visitor who closed the page** while every place was being read: the places were free again when the reading under way ended (10 to 30 s in three further runs on Windows), and no further reading was started.

What it found, and what was changed:

- **A busy visitor could wait about a second to hear it.** The library keeps only 5 connections waiting to be taken. With 30 small PDFs arriving together, the median busy answer took 0.5 to 1.0 s; with 128 it takes 0.1 s. With large files it takes up to about 1 s either way, the time to receive them.
- **A visitor who closed the page kept the place** until both documents had been read. The service now looks before each reading whether the caller is still there, and stops if not. The place is free when the reading under way ends. Behind a proxy that keeps its own connection open after the browser has gone, this cannot be seen.
- **Gemini's free tier takes 15 requests a minute, and a check makes 2**, so the 8th check in a minute failed with `reader_failed` (a `429` is not retried). Reproduced with a stand-in Gemini in `api/test_many_visitors.py`. Now the service counts its own requests: a check holds 2 before anything is read or spent, waits up to 20 s for them (not at all with the backup readers on, which leave no time to spare), and is otherwise told `service_busy` ("Wait a minute and try again"). A day's limit is never waited for.

The limits a visitor can meet today, and what is suggested for hosting:

| Limit | Today | Suggested |
| --- | --- | --- |
| Requests from one address (`SAMEDEAL_VISITOR_LIMIT`) | 60 in 10 minutes. Every POST counts, also one answered busy or refused | Keep 60 if `SAMEDEAL_CLIENT_IP_HEADER` is set; 120 while a room of judges shares one address |
| Address header (`SAMEDEAL_CLIENT_IP_HEADER`) | not set | Set it: without it, behind a proxy, all visitors together share the 60 |
| Checks at once (`SAMEDEAL_MAX_CHECKS`) | 4 by default, 3 as hosted | Keep 3 |
| Gemini requests a minute (`SAMEDEAL_GEMINI_PER_MINUTE`) | 15, about 7 checks a minute | Keep 15 on the free tier |
| Live checks a day (`SAMEDEAL_DAILY_LIVE_LIMIT`) | 125 | Keep: Gemini's 500 requests a day are 250 checks only if nothing is retried |

A few honest tries do not lock a judging room out: a check is one request, and looking up similar jobs or checking a message is one more each. The first limit such a room will meet is Gemini's 7 checks a minute.

## Tried, and it held

- **Files:** encrypted, zero-page, 5-page and oversized-page PDFs; images claiming 60,000 pixels a side or none; animated, truncated and non-image files; GIF, ZIP, empty and over 10 MB. Each was refused with an error, as were PDFs with 200,000 nested arrays or 100,000 nested dictionaries. A 20,000 pixel image inside a 1.2 MB PDF rendered with a 138 MB peak. A rotated page, a PDF with an attachment and a page tree 20,000 deep were accepted, the last in under a second.
- **Requests:** a foreign origin (403), repeated and unknown form fields (400), bad and deeply nested JSON (400), other methods (501). After three callers hung up halfway through an upload, the next check worked and no temporary folder was left.
- **Disk and logs:** no temporary folder was left after the file tests. The optional cache accepts only the invented demo files (existing test). The server writes no request log, and error replies carried an error code, not document text.
- **Time:** the server stops waiting for a check at 145 seconds and answers `timeout` (existing test). The upload itself comes before that.
- **Model failures:** 429, 503, timeouts, a cut-off body and an unusable reply, raised from one reader or both via `CallableAdapter` (exercising `CheckServer` exception mapping, not live adapter response parsing), end as `reader_failed` or `timeout`, never a result (`api/test_model_failures.py`). With the translator, Kariaa or the network down, the message check answers `could_not_check`; so does the job list when its lookup fails.
- **Dependencies:** OSV had no advisory for pillow 13.0.0 and pymupdf 2.3 (the container's pins, in #27), pytest 9.2.0, or the 75 packages in `web/package-lock.json`.

## Not tested

- Real models, and so hidden instructions against them.
- A deployed host, or load kept up for hours. The Linux container and many callers at once were tried under #111, above.
- The operating-system packages in the container's base image.
- Many callers at once against `/api/message-check` or `/api/job-market`, and a time limit for a whole message check (its calls have their own, of 20 and 5 seconds).
- Momen, the support list and the web app.
