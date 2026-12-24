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

1. **Instructions planted in a document: narrowed, not closed.** For `passport_kept_by_employer`, `deductions_permitted`, `recruitment_fees_paid_by`, `job_title` and recruiter name and licence, `reader/support.py` turns a value into "cannot verify" when plain code finds evidence against it: the quote says otherwise or gives the act to the other party; it has no word of the term's family; it speaks to an AI or a reader; it hides characters or mixes look-alike letters inside a word; or, for typed promises, it is not in the typed text. Anything else is shown as before. A fault inside the check makes that one fact "cannot verify" instead of failing the whole check. Measured once on lines written by a second model that saw neither the rules nor the tests: 11 of 80 ordinary correct lines refused (5 without this check) and 11 of 40 planted lines still shown (37 without it). Errors that set and a later review showed were fixed afterwards, so those are the honest numbers, not the later ones. Tested with fake readers only, so whether real models obey is **unknown**. What remains open:
   - **A planted line written as a normal contract term passes, by design** ("The worker keeps the passport"). A photo or scan has no text of its own for code to hold a quote against. All 40 planted lines above were addressed to a reader; none was written as a term.
   - **An order worded in a way the rules do not list** passes.
   - **A "no deductions" worded with unlisted words between the "not" and the deduction** passes: code counts a "not" against deductions only when it stands close to the word for them, so that ordinary clauses ("shall not exceed 10%", "without prior notice") are still read.
   - **Limits, conditions and scope are not judged** ("only while on leave", "no deductions for food", "for two weeks").
   - **So do** an unrelated sentence that has a word of the term's family, a copy of the passport or a handover that does not say who keeps it, a bare label, and, in typed text, a denial or exception on another line or in another sentence. `reader/tests/test_quote_support.py` lists these as known to get through.
   - **A PDF's text layer is not used** to check quotes: in our Arabic PDFs it comes out reversed or as the wrong letters.
   - **Numbers, pay and allowances are not covered by this check.** A quote that talks to an AI still supports them if it names the term and the number. A detector added to `support.INSTRUCTION_DETECTORS` applies to every fact; none is plugged in yet.
   - **A recruiter name or licence** is not checked to be genuine.
   - **Some correct readings are lost.** Examples seen: a passport called only "the booklet", and a fee line with two payers where the rules understand one.
2. **A fact a reader did not answer** (#91): **closed**. A missing, unreadable-status or twice-answered entry is "cannot verify", never "not stated", and so is a term where both readers claimed to read it and neither gave a value and a line. What stays on purpose: one reader that claims a term with no value or no line, against one that says "not stated", ends "not stated". In the recorded readings of 21 December and the live ones of 24 December, no reply left out any of the eleven contract terms.
3. **Memory and held places**, what #45 leaves. Threads are not capped, and the processes that draw PDFs are outside the upload cap. One address can hold half of the cap for up to 300 seconds by sending nearly all of an upload and then trickling, so two such addresses can make everyone else get `service_busy`. Behind a proxy without `SAMEDEAL_CLIENT_IP_HEADER`, every visitor shares one half. Measured on Windows with twelve full uploads at once: server peak 392 MB, against 917 MB before.
4. **Trickling headers** are limited only by 20 seconds of silence.
5. **A PDF just under the drawing limit** is drawn again by the reader, so it can hold a place for about 40 seconds.
6. **A PDF refused for being slow** is described as damaged. If the drawing process could not start at all, every PDF would be.
7. **Some damaged PDFs are still accepted** (#36 refuses those the PDF library has to repair). A file cut, or zero-filled, right where an earlier saved version ended opens as that version, without the later pages. Damage inside an image in a scan can pass while the rest is intact. The check is in `api/` only, so code that calls the reader directly does not get it.
8. **A killed server** can leave the upload it was reading in the system's temporary folder.
9. **After the 145 second limit** the caller gets `timeout`, but the model calls already started run on and keep their check place until they return.
10. **A message written to steer the translating model** could get warning signs left out of the translation, which is all Kariaa sees. For typed text, the rule-based warnings still read the original; for screenshot uploads to `/api/message-check`, `check_message` receives empty typed text, so local rules only see the model's translation. Read from the code, not tried against a model.

## Tried, and it held

- **Files:** encrypted, zero-page, 5-page and oversized-page PDFs; images claiming 60,000 pixels a side or none; animated, truncated and non-image files; GIF, ZIP, empty and over 10 MB. Each was refused with an error, as were PDFs with 200,000 nested arrays or 100,000 nested dictionaries. A 20,000 pixel image inside a 1.2 MB PDF rendered with a 138 MB peak. A rotated page, a PDF with an attachment and a page tree 20,000 deep were accepted, the last in under a second.
- **Requests:** a foreign origin (403), repeated and unknown form fields (400), bad and deeply nested JSON (400), other methods (501). After three callers hung up halfway through an upload, the next check worked and no temporary folder was left.
- **Disk and logs:** no temporary folder was left after the file tests. The optional cache accepts only the invented demo files (existing test). The server writes no request log, and error replies carried an error code, not document text.
- **Time:** the server stops waiting for a check at 145 seconds and answers `timeout` (existing test). The upload itself comes before that.
- **Model failures:** 429, 503, timeouts, a cut-off body and an unusable reply, raised from one reader or both via `CallableAdapter` (exercising `CheckServer` exception mapping, not live adapter response parsing), end as `reader_failed` or `timeout`, never a result (`api/test_model_failures.py`). With the translator, Kariaa or the network down, the message check answers `could_not_check`; so does the job list when its lookup fails.
- **Dependencies:** OSV had no advisory for pillow 13.0.0 and pymupdf 2.3 (the container's pins, in #27), pytest 9.2.0, or the 75 packages in `web/package-lock.json`.

## Not tested

- Real models, and so hidden instructions against them.
- A deployed host, the Linux container, or sustained load from many callers.
- The operating-system packages in the container's base image.
- Many callers at once against `/api/message-check` or `/api/job-market`, and a time limit for a whole message check (its calls have their own, of 20 and 5 seconds).
- Momen, the support list and the web app.
