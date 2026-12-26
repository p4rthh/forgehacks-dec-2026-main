// Every word the app shows, in English and Hindi. Edit wording here only.
// Source words from the documents are never translated.
//
// HINDI NEEDS A NATIVE SPEAKER'S REVIEW. Every Hindi line marked "REVIEW" was
// added with the engine-output update and is an unreviewed draft. Do not show
// it to workers until a native Hindi speaker has checked it.

import type {
  ComparisonStatus,
  FactName,
  Indicator,
  RetakeDocument,
  RetakeReason,
  ServiceProblem,
} from "@/lib/api/types";
import type { PayComparisonStatus, PayReason } from "@/lib/job-market";
import type { ScamCheckCode, ScamCheckOrigin, ScamCheckState } from "@/lib/message-check";

export type Lang = "en" | "hi";

/** What a result row can be. Each one is worded separately. */
export const ROW_KINDS = [
  "worse",
  "better",
  "undetermined",
  "same",
  "rounding",
  "disagree",
  "unreadable",
  "uncomparable",
  "notSaved",
  "omitted",
  "neither",
  "contractOnly",
] as const;
export type RowKind = (typeof ROW_KINDS)[number];

/** The one sentence the wording rule allows here, as in api/scam_check.py. */
const NO_SIGNS = "No signs found does not mean this job is genuine or safe.";

const en = {
  appName: "SameDeal",
  languageLabel: "Language",
  nav: {
    label: "Main",
    check: "New check",
    message: "Check a message",
    cases: "Cases",
    login: "Log in",
    logout: "Log out",
    openMenu: "Open menu",
    closeMenu: "Close menu",
  },
  /** The home page. */
  home: {
    navLabel: "Main",
    how: "How it works",
    what: "What we check",
    groups: "For support groups",
    login: "Log in",
    openMenu: "Open menu",
    closeMenu: "Close menu",
    tryNow: "Try now",
    /** `\n` marks the line breaks. The last line stands alone: the scan ends on it. */
    headline: "Is it the\nsame deal?\nAsk AI.",
    line: "Add your job offer and your contract. See what changed, in your language, before you sign.",
    tryExample: "Try an example",
    /** "How it works": three steps, each with one plain line. */
    steps: [
      { title: "Add the offer", line: "A WhatsApp message, poster or typed note, in Hindi or English." },
      { title: "Add the contract", line: "A photo or PDF. Arabic is fine." },
      { title: "See what changed", line: "Each change, next to the words in both documents." },
    ],
    /** What the big phone shows. The same invented case as "Try an example": testset/demo. */
    film: {
      /** An invented friend, in the chat. */
      friend: "Asha",
      asks: "What did they offer?",
      offer: ["AC Technician", "2,200 SAR a month", "No fees"],
      noFees: "No fees",
      pay: "Pay a month",
      fee: "Fee",
      invented: "Invented example",
      /** For screen readers, in place of the moving picture. */
      told: "In this invented example the offer says 2,200 SAR a month and no fees. The contract says 1,600 SAR a month and a fee of 65,000 INR.",
    },
    /** "What we check". The names of the terms are in `facts`, the values in components/home/example-terms.ts. */
    checks: {
      line: "AI reads both papers. Plain code, not AI, decides what changed.",
      offer: "The offer",
      contract: "The contract",
      /** After a total that the offer does not print: the check adds it up. */
      addedUp: "added up",
      same: "Same",
      changed: "Changed",
      tally: (changed: number, same: number) => `${changed} changed, ${same} the same`,
    },
    /** "For support groups". What is and is not shared is in docs/momen.md. */
    share: {
      line: "A worker can choose to share a case with a group that can help.",
      control: "Sharing is off until the worker turns it on. They can turn it off again.",
      on: "Share this case",
      keeps: "The group never sees",
      keepsItems: ["The offer and the contract", "The worker's name", "Passport details", "Phone numbers"],
      sees: "The group sees",
      seesItems: ["What changed", "Warning signs", "Country and date", "The recruiter's name and licence"],
    },
    /** The last screen: one line, one button. */
    finale: "Check before you sign.",
    gotMessage: { ask: "Got a message from a recruiter?", link: "Check it first." },
    footer: { label: "More", message: "Check a message", check: "New check" },
  },
  /** The login screen. */
  login: {
    titleIn: "Log in",
    titleUp: "Make an account",
    why: "An account is only for saving or sharing a check. Checking needs no account.",
    username: "Username",
    usernameHelp: "Make one up. Do not use your real name or phone number.",
    password: "Password",
    show: "Show",
    hide: "Hide",
    showLabel: "Show password",
    hideLabel: "Hide password",
    noResetTitle: "Write your password down.",
    noReset: "We cannot reset it. If you forget it, you cannot open your saved checks again.",
    submitIn: "Log in",
    submitUp: "Make my account",
    sending: "One moment…",
    done: "You are in",
    needOne: "New here? Make an account",
    haveOne: "I have an account. Log in",
    skip: "Check without an account",
    alreadyTitle: "You are logged in",
    alreadyText: "You stay logged in until you close this tab, for one day at most.",
    goOn: "Go on",
    logOut: "Log out",
    notConnected: "This copy of SameDeal has no accounts, so nothing can be saved. Checking still works.",
    problems: {
      empty: "Write your username and your password.",
      taken: "Someone already uses this username. Choose another one.",
      wrong: "The username or the password is not right. Try again.",
      unreachable: "We could not connect. Check your internet and try again.",
      failed: "Something went wrong and you are not logged in. Try again.",
    },
  },
  invented: "Invented example. Not a real person, employer or contract.",
  loading: "Loading…",
  loadError: "Something went wrong. Go back and try again.",
  notAdvice: "SameDeal shows differences between two documents. It is not legal advice.",

  upload: {
    title: "Is it the job you were promised?",
    offerTitle: "The offer",
    offerPlaceholder: "Paste the message, or type what you were promised",
    promiseTextLabel: "Promise text",
    addImage: "Add a picture",
    addOfferFile: "Add a picture or PDF",
    promiseImageLabel: "Picture or PDF of the promise",
    contractTitle: "The contract",
    contractHelp: "A photo or a PDF, up to 20 pages. Arabic is fine.",
    contractLabel: "Photo or PDF of the contract",
    takePhoto: "Take a photo",
    chooseFile: "Choose a file",
    remove: "Remove",
    removeFile: (name: string) => `Remove ${name}`,
    fileSize: (bytes: number) =>
      bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`,
    submit: "Compare",
    privacy: "To read your papers we send them to AI services from two companies. We do not keep them.",
    emptyPromise: "Paste or type what was promised, or add a picture or PDF of it.",
    emptyContract: "Add a photo or PDF of the contract.",
    wrongOfferFile: "The offer can be a picture (PNG, JPG, HEIC, WebP or GIF) or a PDF. That file is something else. Save a Word file as a PDF first.",
    oneFile: "Only one file fits here. If the contract has several pages, put them in one PDF.",
    wrongContractFile: "The contract can be a picture (PNG, JPG, HEIC, WebP or GIF) or a PDF. That file is something else. Save a Word file as a PDF first.",
    notConnectedNotice:
      "This copy of SameDeal is not connected to a service that reads documents. Only the invented example works.",
    notConnected:
      "Reading your own documents is not connected yet. Nothing was read or sent. You can try the invented example.",
    tryExample: "Try an example",
    exampleSubmit: "Compare these two",
    exampleClear: "Use my own papers",
  },

  /**
   * Every reason the checking service can refuse or fail. One message per error code in api/README.md,
   * then the three things only this app can tell. Each says what the person can do about it.
   * The code and HTTP status are added underneath for whoever runs the service (`details`).
   */
  problems: {
    unreachable:
      "Could not reach the checking service. It may be switched off, or it may not allow this website. Nothing was shown.",
    unknown:
      "The checking service refused the request for a reason this app does not know. Nothing was shown. Try again. If it keeps happening, tell whoever runs the service.",
    badReply: "The service sent a reply this app cannot understand. Nothing was shown.",

    invalid_request_length:
      "The files did not arrive complete. Nothing was read. Check your internet connection and try again.",
    invalid_multipart:
      "The documents were sent in a form the service could not read. Nothing was read. Try again. If it keeps happening, tell whoever runs the service.",
    empty_request: "Nothing was sent. Add the promise and the contract, then try again.",
    missing_contract_file: "The contract is missing. Add a photo or PDF of the contract, then try again.",
    exactly_one_promise_required:
      "Send one promise only: either paste the text or add one picture or PDF, not both.",
    empty_file: "A file is empty. Choose the file again, or take a new photo.",
    empty_promise_text: "The promise text is empty. Write or paste what was promised.",
    invalid_promise_text:
      "The promise text could not be read as text. Paste it again, or add a picture of it instead.",
    text_too_long: "The text is too long. It can have 20,000 characters at most. Paste only the part about the job.",
    origin_refused: "The checking service does not allow this website. Ask whoever runs it to allow this address.",
    cors_preflight_refused:
      "The checking service refused this website's request before it was sent. Ask whoever runs it to allow this address.",
    not_found: "This app is looking for the checking service at the wrong address. Tell whoever runs it.",
    payload_too_large:
      "The files together are too large. Each file can be 10 MB at most. Use smaller files.",
    file_too_large:
      "A file is too large. Each file can be 10 MB at most. For a scanned PDF, scan all the pages again in black and white or at a lower quality, and check that the small print can still be read.",
    image_size_limit:
      "A picture is too big in size (over 50 megapixels). Take the photo at a smaller picture size, then try again.",
    unsupported_media_type:
      "The service did not accept the way the files were sent. Tell whoever runs it.",
    unsupported_file_type:
      "This type of file is not accepted. Use a PDF, or a PNG, JPG, HEIC, WebP or GIF picture (not animated).",
    office_file:
      "This is a Word or other office file, which cannot be read here. Open it, save it as a PDF, and add the PDF.",
    invalid_image:
      "A picture could not be opened. It may be damaged. Take the photo again, or save it again as PNG or JPG.",
    invalid_pdf:
      "The PDF could not be opened. It may be damaged or empty. Open it and save it as a new PDF (Print, then Save as PDF), or add a photo of the pages instead.",
    pdf_too_slow: "The PDF took too long to open. Use another PDF, or add a photo of the pages instead.", // REVIEW
    password_protected_pdf:
      "The PDF is locked with a password. Open it with the password, save a copy without one (Print, then Save as PDF), and add that copy. Or add a photo of the pages.",
    too_many_pages: "The PDF has too many pages. It can have 20 pages at most. Save only the pages of the job terms as a new PDF.",
    not_a_contract:
      "We found no job terms (pay, hours, housing, contract length) in the contract file. Check that it is the job contract or offer letter, not another file, and that the whole page shows.",
    no_terms_in_promise:
      "We found no job terms in the promise. Write or add what you were promised, such as the job, the pay, the hours or the housing.",
    needs_retake:
      "A photo is not clear enough to read. Take the photo again, closer and in good light.",
    rate_limited: "Too many checks from this connection. Wait a few minutes and try again.", // REVIEW
    daily_limit_reached: "The checking service has reached its limit for today. Try again tomorrow.", // REVIEW
    reader_failed: "The service could not read the documents. Try again, or use clearer photos.",
    reader_not_connected: "The checking service is running but cannot read documents yet. Nothing was read.",
    service_busy: "The checking service is busy right now. Wait a minute and try again.",
    timeout: "The check took too long and was stopped. Try again.",

    retakeDocument: {
      promise: "Promise",
      contract: "Contract",
    } satisfies Record<RetakeDocument, string>,
    /** Our own sentence for each reason a photo is sent back. An unknown reason shows the service's English. */
    retakeReason: {
      too_small:
        "The picture is too small to read. Use the original photo, not a forwarded copy, or take the photo closer so that the page fills it.",
      too_dark: "The photo is too dark to read. Take it again in brighter light.",
      glare: "Light on the page hides words. Take it again without the flash, away from lamps.",
      blurry: "The photo is blurry. Hold the phone still and take it again.",
      cut_off: "Part of the page is outside the photo. Take it again with all four edges inside.",
      page_missing:
        "A page seems to be missing. Put all the pages of the contract in one PDF. If this is the only page, check that the signatures at its end are in the photo and that it is not upside down. If you were sent the contract as a PDF file, upload that file instead of a photo.",
    } satisfies Record<RetakeReason, string>,
    retakeItem: (documentLabel: string, page: number, reason: string) =>
      `${documentLabel}, Page ${page}: ${reason}`,
    details: (status: number | null, code: string | null) =>
      `For whoever runs the service: ${[status === null ? null : `HTTP ${status}`, code].filter(Boolean).join(", ")}`,
  } satisfies Record<ServiceProblem, string> & {
    retakeDocument: Record<RetakeDocument, string>;
    retakeReason: Record<RetakeReason, string>;
    retakeItem: unknown;
    details: unknown;
  },

  progress: {
    title: "Reading both papers",
    sendingTitle: "Sending your papers",
    sending: (percent: number) => `${percent}% sent`,
    sendingHelp: "On slow internet this takes longer. Keep this page open.",
    reading: "Each paper is read twice, separately. Where the two readings disagree, we do not guess.",
    time: "This can take up to two and a half minutes.",
    elapsed: (clock: string) => `${clock} so far`,
    done: "Done. Opening the result.",
    gone: "This check is not in this browser any more. Checks are not kept: closing or reloading the page clears them.",
    newCheck: "Start a new check",
  },

  result: {
    title: "What changed",
    promised: "Promised",
    contract: "Contract",
    notStated: "Not written in this document",
    notRecorded: "Not recorded",
    nothingFound: "nothing found",
    readingsDiffer: (a: string, b: string) => `Reading 1: ${a}. Reading 2: ${b}.`,
    clearerPhoto: "Ask for a clearer photo of this part.",
    unreadableSide: "This part could not be read.",
    disagreeSide: "The two readings did not match.",
    notSavedSide: "This part could not be checked. Saved cases do not keep the reason.",
    workedOut: "Worked out by us, not printed",
    workedOutHelp: "No total is printed in this document. We added the basic pay and the cash allowances written in it.",
    page: (n: number) => `Page ${n}`,
    status: {
      changed: "Changed",
      missing: "Not stated",
      cannot_verify: "Cannot verify",
      same: "Same",
    } satisfies Record<ComparisonStatus, string>,
    /** The short label on each row. */
    kind: {
      worse: "Changed: worse",
      better: "Changed: better",
      undetermined: "Changed",
      same: "Same",
      rounding: "Same, after conversion",
      disagree: "Cannot verify",
      unreadable: "Cannot verify",
      uncomparable: "Cannot verify",
      notSaved: "Cannot verify",
      omitted: "Not in the contract",
      neither: "Not stated",
      contractOnly: "Only in the contract",
    } satisfies Record<RowKind, string>,
    /** One plain sentence in the opened row. */
    explain: {
      worse: "The contract is worse for the worker than the promise.",
      better: "The contract is better for the worker than the promise.",
      undetermined: "The two are different. We cannot tell which is better for the worker.",
      same: "The promise and the contract say the same.",
      rounding: "The promise and the contract say the same, apart from currency conversion.",
      disagree: "We read this part twice and the readings did not match, so we do not guess.",
      unreadable: "This part could not be read from the document, so we do not guess.",
      uncomparable: "Both documents were read, but the two values cannot be compared as written, so we do not guess.",
      notSaved: "This part could not be checked, so we do not guess.",
      omitted: "This was promised. The contract does not say it.",
      neither: "Neither document says this.",
      contractOnly: "The contract says this. It was not in the promise.",
    } satisfies Record<RowKind, string>,
    /** In the closed row, where a value would stand. */
    short: {
      notWritten: "Not written",
      cannotVerify: "Cannot verify",
      feeNoPayer: (amount: string) => `${amount}, not clear who pays`,
      feeCannotVerify: "amount: cannot verify",
      noPayer: "Does not say who pays",
    },
    /** When only one of the two papers says who pays the recruitment fees. The other one says nothing, which is not a no. */
    onePayer: {
      onlyPromise: "Only in the promise",
      promise: (who: string) => `The promise says who pays: ${who}. The contract does not say.`,
      contract: (who: string) => `The contract says who pays: ${who}. The promise does not say.`,
    },
    rounding: (percent: string, date: string, allowance: string) =>
      `In the contract the amount is ${percent} compared with the promise, at exchange rates of ${date}. A difference up to ${allowance} is treated as currency rounding, not a change.`,
    less: (amount: string) => `${amount} less than promised.`,
    more: (amount: string) => `${amount} more than promised.`,
    /** When nothing has changed. Never "all good": only some terms are checked. */
    noChange: "No differences found in the terms we could compare",
    noChangeNote: "This does not mean there is no problem. Look at every term below, and at any warning signs.",
    nothingCompared: "We could not compare any of the terms",
    nothingComparedNote: "This says nothing about the contract itself. The rows below say why.",
    everyTerm: "Every term",
    everyTermHelp: "Open a row to see the exact words.",
    sameCount: (n: number) => (n === 1 ? "1 term is the same" : `${n} terms are the same`),
    startOver: "Check other papers",
  },

  /** Checking one recruiter message (/message). The exact words come from docs/message-check-copy.md: change both. */
  message: {
    title: "Check a message from a recruiter",
    lead: "See the lines to look at before you answer.",
    sheet: "The message",
    placeholder: "Paste the message here",
    textLabel: "Message text",
    next: "Next",
    nothingSent: "Nothing is sent yet. You choose on the next screen.",
    tryExample: "Try an example",
    /** Invented. Never translated: it stands for what a worker received. */
    example:
      "Urgent hiring! Drivers for Dubai, salary 2500 AED a month.\nFree visa, food and room.\nPay a registration fee of Rs 5000 today to hold your seat.\nGive your original passport to our agent.\nSend your CV to invented.recruiter@gmail.com",
    change: "Change the message",
    empty: "Paste the message, or add a picture of it.",
    wrongFile: "The message can be a picture (PNG, JPG, HEIC, WebP or GIF). That file is something else.",
    oneFile: "Only one picture fits here.",

    consent: {
      title: "Check this message for warning signs?",
      intro: "If you agree, SameDeal sends your message to two outside services.",
      adaption:
        "runs the AI models. It receives a picture exactly as it is, with nothing removed, to read it and put it into English. It receives every typed message, with the items below removed, to look for warning signs and, if we cannot tell it is English (for example Hindi or Hinglish), to put it into English.",
      kariaa: "receives the English words to look for warning signs.",
      removed:
        "Before any typed words are sent, we remove email addresses, everything in a link except the website name, every number of five digits or more, and codes that mix letters and digits. That includes pay and fee amounts: Kariaa sees words such as \"fee\" but not the figure.",
      remains: "Names, addresses and other personal details may remain in what is sent.",
      agree: "Send and check my message",
      refuse: "Check only with SameDeal rules (nothing is sent)",
      refuseNote:
        "SameDeal's own rules look only for six signs: being asked to pay, your original passport being asked for, a personal email address, being rushed, a chat app being the only contact given, and a job offered without an interview. For a picture, nothing is read unless you agree, so these rules find nothing.",
    },

    checking: "Checking this message",
    checkingTime: "This can take up to two and a half minutes, or longer on slow internet. Keep this page open.",
    stop: "Stop waiting",

    state: {
      signs_found: "Things to check in this message",
      no_signs_found: "No signs found in this message",
      no_signs_in_translation: "We spotted no signs in the translation, but parts may be missing",
      could_not_check: "We could not check this message fully",
    } satisfies Record<ScamCheckState, string>,
    /** The service sends these two in English. They are worded here for the other language. */
    noSigns: NO_SIGNS,
    noSignsInTranslation: `We spotted no signs in the translation, but parts may be missing. ${NO_SIGNS}`,
    privacy:
      "Removing phone numbers, emails and ID numbers does not remove names or every personal detail. Names may remain in text sent to Adaption and Kariaa. A picture is sent to Adaption as it is.",
    modelFailed: "This check was only partial: our AI model could not check this message.",
    kariaaNotSent: "Only SameDeal's own rules ran. Nothing was checked by Kariaa.",
    maybeSent: "Your message may already have been sent to Adaption to put it into English.",
    kariaaFailed: "Kariaa could not check this message, so this is not a complete check. SameDeal's own rules are below.",

    found: {
      SameDeal: "SameDeal found this sign",
      Kariaa: "Kariaa found this sign",
    } satisfies Record<ScamCheckOrigin, string>,
    fromTranslation: "From the English translation",
    fromPicture: "Read from the picture",
    picture: "Your picture",
    noLine: "This sign is about something missing from the message.",
    missing: "Not in this message",
    otherLines: "Other lines",
    source: "Source",
    again: "Check another message",
    compare: "Compare an offer with a contract",
    sign: {
      original_passport_demand: "Someone asks to take or keep your passport.",
      passport_line_to_check: "Check this line about your passport.",
      upfront_fee_demand: "You are asked to pay money.",
      fee_line_to_check: "Check this line about a payment.",
      personal_email_address: "The message uses a personal email address.",
      debt_bondage: "You may have to pay money or repay a debt.",
      retention_of_identity_documents: "Someone else may keep your passport or ID.",
      withholding_of_wages: "Some of your pay may be held back or cut.",
      excessive_overtime: "The hours or days off look very heavy.",
      restriction_of_movement: "You may not be free to go out or go home.",
      isolation: "You may be cut off from your family or other people.",
      intimidation_and_threats: "The message threatens you.",
      deception: "The real job or terms may differ from what is shown.",
      upfront_fee: "You are asked to pay money first.",
      urgency_pressure: "You are being rushed.",
      no_company_named: "No company name or website was found.",
      im_only_contact: "The only contact given is a chat app.",
      hiring_without_interview: "A job is offered without an interview.",
    } satisfies Record<ScamCheckCode, string>,
    otherSign: "Kariaa noted a warning sign here.",

    /** Where the words in `problems` speak of a contract. Every other code uses those. */
    problems: {
      service_not_connected:
        "This copy of SameDeal is not connected to a service that checks messages. Nothing was read or sent.",
      unsupported_file_type: "This type of file is not accepted. Use a PNG, JPG, HEIC, WebP or GIF picture (not animated).",
      file_too_large: "The picture is too large. It can be 10 MB at most. Use a screenshot of the message instead.",
      office_file: "This is a Word or other office file. Add a picture of the message, or paste its text.",
      empty_request: "Nothing was sent. Add the message, then try again.",
      empty_message_text: "The message is empty. Paste the message, or add a picture of it.",
      invalid_message_text: "The message could not be read as text. Paste it again, or add a picture of it instead.",
      invalid_multipart: "The message was sent in a form the service could not read. Nothing was read. Try again.",
      payload_too_large: "The message or picture is too large. A picture can be 10 MB at most.",
      image_size_limit: "The picture is too big in size (over 50 megapixels). Use a smaller picture, then try again.",
    } as Record<string, string>,
  },

  /** Keeping, sharing and saving a result. */
  keep: {
    title: "Keep this result",
    lost: "This result is only in this browser tab. If you close or reload the page, it is lost.",
    share: "Share",
    copy: "Copy",
    copied: "Copied",
    copyFailed: "Copying did not work. Select the text and copy it yourself.",
    print: "Print or save as PDF",
    summaryLabel: "Summary of the result",
    save: "Save to my account",
    saveHelp: "Saving is your choice. It keeps the terms and amounts, never your papers or their words.",
    country: "Country of the job",
    chooseCountry: "Choose a country",
    saving: "Saving…",
    saved: "Saved. Only you can see it, until you choose to share it.",
    openSaved: "Open the saved check",
    saveFailed: "It was not saved. Try again.",
    saveUnreachable: "It was not saved: the account service could not be reached. Try again.",
    signInAgain: "You are logged out. Log in again to save.",
  },

  /** The text that is shared, copied or printed. The headings match receipt/summary.py. */
  summary: {
    title: "SameDeal: what changed",
    changed: "Changed from the promise",
    omitted: "Promised, but not in the contract",
    contractOnly: "Only in the contract, not in the promise",
    neither: "Not mentioned in either document",
    cannotVerify: "Could not verify (we do not guess)",
    same: "The same",
    warnings: "Warning signs to look into (not proof)",
    help: "Helpline for Indian workers abroad",
  },

  /** Similar jobs, looked up through Kariaa. */
  jobs: {
    title: "Pay for similar jobs",
    intro: "See what employers advertise for the same job.",
    job: "Job title, in English",
    jobHelp: "Write the title only: no names or numbers.",
    country: "Country",
    consent: "This sends the job title and the country to Kariaa, an outside job search service. Your pay goes only to SameDeal, to compare it. Your papers are not sent.",
    agree: "Agree and look",
    looking: "Looking. This can take a minute.",
    again: "Look for another job",
    yourPay: (pay: string) => `Your contract: ${pay}`,
    range: (low: string, high: string) => `${low} to ${high}`,
    rangeLabel: (n: number) => (n === 1 ? "Advertised in 1 listing" : `Advertised in ${n} listings`),
    status: {
      below_typical_range: "The basic pay in your contract is below what these listings advertise.",
      within_typical_range: "The basic pay in your contract is within what these listings advertise.",
      above_typical_range: "The basic pay in your contract is above what these listings advertise.",
      not_enough_data: "There was not enough to compare the pay.",
      could_not_check: "Advertised pay could not be checked. Try again later.",
    } satisfies Record<PayComparisonStatus, string>,
    reason: {
      consent_needed: "Nothing was looked up, because sending the job title was not agreed.",
      no_english_job_title: "The job title must be in English.",
      too_few_listings: "Too few listings were found for this job.",
      too_few_links: "Too few of the listings could be opened and checked.",
      different_jobs_in_listings: "The listings found were for different jobs.",
      no_pay_given: "There was no basic pay to compare.",
      period_differs: "The pay is given for different periods, such as a month and a year.",
      currency_differs: "The pay is given in different currencies.",
    } satisfies Record<PayReason, string>,
    listings: "Listings found online",
    noListings: "No similar jobs were found.",
    listingsFailed: "Similar jobs could not be looked up. Try again later.",
    invented: "Invented listing",
    signs: "Warning signs in this listing",
    open: "Open the listing",
    posted: (date: string) => `Posted ${date}`,
    failed: {
      unreachable: "The service could not be reached. Try again.",
      invalid_job_title: "That job title cannot be sent. Use a short title in English, without names or numbers.",
      rate_limited: "Too many searches from this connection. Wait a few minutes and try again.",
      daily_limit_reached: "The service has reached its limit for today. Try again tomorrow.",
      service_busy: "The service is busy. Wait a minute and try again.",
      other: "The search did not work. Try again.",
    },
  },

  countries: {
    SA: "Saudi Arabia",
    AE: "United Arab Emirates",
    QA: "Qatar",
    KW: "Kuwait",
    OM: "Oman",
    BH: "Bahrain",
    IN: "India",
  },

  warning: {
    title: "Warning sign",
    notProof: "This is a sign to look into. It is not proof.",
    ilo: "ILO indicator of forced labour (2025 edition)",
    explainedUnder: (sign: string, term: string) => `The warning sign "${sign}" is explained under ${term}.`,
    source: "Source",
    quoteLabel: "From the ILO text",
    page: (n: number) => `Page ${n}`,
    indicator: {
      deception: {
        name: "Deception",
        text: "What was promised is different from what is written.",
      },
      retention_of_identity_documents: {
        name: "Retention of identity documents",
        text: "The contract lets the employer keep the worker's passport or identity papers.",
      },
      withholding_of_wages: {
        name: "Withholding of wages",
        text: "Pay is held back or not paid in full.",
      },
      debt_bondage: {
        name: "Debt bondage",
        text: "The worker has to pay recruitment fees or related costs.",
      },
      excessive_overtime: {
        name: "Excessive overtime",
        text: "Working hours are longer than the promise.",
      },
    } satisfies Record<Indicator, { name: string; text: string }>,
  },

  nextSteps: {
    title: "What you can do next",
    intro:
      "Before you sign or travel, ask the recruiter or employer to explain each part that changed or is missing, and to answer in writing. Keep a copy of both documents.",
    contactsTitle: "Official Government of India contacts for workers abroad",
    checked: "Details taken from Ministry of External Affairs pages on 18 December 2026. Check them before you rely on them.",
    helpline: {
      name: "Helpline for Indian workers abroad (Ministry of External Affairs)",
      text: "Free from India, any time, in Hindi and 10 other languages.",
      overseas: "From abroad (you pay for the call):",
    },
    madad: {
      name: "MADAD portal",
      text: "Register a complaint with the Indian embassy or consulate. For workers who are already abroad.",
    },
    emigrate: {
      name: "eMigrate portal",
      text: "Check that a recruiting agent is registered, or make a complaint against one.",
    },
    open: "Open",
    call: "Call",
    notLegal: "These are places to ask for help. SameDeal cannot say that a contract is safe or legal.",
  },

  facts: {
    basic_pay: "Basic pay",
    allowances: "Allowances",
    total_pay: "Total pay",
    daily_hours: "Hours a day",
    days_off: "Days off",
    job_title: "Job",
    contract_length_months: "Contract length",
    probation_days: "Probation period",
    recruitment_fees_paid_by: "Who pays recruitment fees",
    passport_kept_by_employer: "Employer keeps passport",
    deductions_permitted: "Pay deductions",
  } satisfies Record<FactName, string>,

  /** Words the engine and the saved cases use as values. Lower case. */
  values: {
    employer: "Employer",
    worker: "Worker",
    shared: "Shared between worker and employer",
    recruiter: "Recruiter",
    none: "No one",
    conditional: "Only in some cases",
    "free housing": "Free housing",
    "free accommodation": "Free housing",
    "housing provided at no cost": "Free housing",
    as_labour_law_allows: "Allowed as labour law permits",
    yes: "Yes",
    no: "No",
  },

  units: {
    money: (n: string, currency: string, period: "month" | "year") =>
      `${n} ${currency} a ${period}`,
    currencyNotRecorded: (n: string) => `${n} (currency not recorded)`,
    unitNotRecorded: (n: string) => `${n} (unit not recorded)`,
    "hours/day": (n: string) => `${n} hours a day`,
    "hours/week": (n: string) => `${n} hours a week`,
    "days/week": (n: string) => `${n} a week`,
    "working days/week": (n: string) => `${n} working days a week`,
    months: (n: string) => `${n} months`,
    days: (n: string) => `${n} days`,
  },

  cases: {
    /** Worker: my cases. */
    mineTitle: "Your saved checks",
    newCheck: "Start a new check",
    emptyTitle: "Nothing saved yet",
    emptyText: "After a check you can save the result here. Only you can see it, until you choose to share it.",
    privateMark: "Only you can see this",
    sharedMark: "Shared with the support group",
    logInTitle: "Log in to see your cases",
    logInText: "Saved checks are private, so they need your account. Making a new check does not.",
    errorTitle: "Your cases did not open",
    errorOffline: "We could not connect. Check your internet and try again. Nothing was lost.",
    errorOther: "Something went wrong on our side. Nothing was lost.",
    tryAgain: "Try again",

    /** Support group: shared cases. */
    sharedTitle: "Shared cases",
    sharedIntro: "Checks that workers chose to share with your group. The newest is first.",
    demoIntro: "What a support group sees when workers share their checks. This copy has no accounts, so these are invented.",
    noneSharedTitle: "No one has shared a case yet",
    noneSharedText: "A case appears here as soon as a worker shares it, and leaves when they stop sharing.",
    columnChange: "What changed",
    columnWarnings: "Warning signs",
    columnCountry: "Country",
    columnDate: "Saved",
    columnRecruiter: "Recruiter",
    possibleMatch: "Possible match",
    matchNote: "A possible match means another shared case names the same recruiter or licence. It is something to check, not proof.",
    countryUnknown: "Not recorded",

    /** Both lists and the case page. */
    notWritten: "Not written",
    noChange: "No change in the terms compared",
    noChangeNote: "This does not mean there is no problem.",
    unread: (n: number) => (n === 1 ? "1 term could not be checked" : `${n} terms could not be checked`),
    unreadNote: "We found no change in the rest. Clearer photos may show more.",
    nothingCompared: "Nothing could be compared",
    nothingComparedNote: "No term was found in both the promise and the contract.",
    changes: (n: number) => `${n} changed`,
    warnings: (n: number) => (n === 1 ? "1 warning sign" : `${n} warning signs`),
    warningsWord: (n: number): string => (n === 1 ? "warning sign" : "warning signs"),
    status: { new: "New", in_progress: "In progress", closed: "Closed" },

    /** One case. */
    backMine: "All your checks",
    backShared: "All shared cases",
    notFound: "Case not found",
    notFoundText: "It may have been deleted, or it is no longer shared with you.",
    caseTitle: (id: string) => `Case ${id}`,
    savedOn: (date: string) => `Saved ${date}`,
    allTerms: "Every term",
    savedNote: "We saved the answers only. Your documents and their words were not kept.",
    savedNoteStaff: "Only the answers are saved. Ask the worker for the documents before you act on them.",
    statusTitle: "Your group's progress",
    statusGone: "The worker has stopped sharing this case.",
    statusFailed: "The change was not saved. Try again.",
    recruiterTitle: "Recruiter, private to your group",
    recruiterNone: "The worker did not add a recruiter.",
    recruiterNoName: "No name given",
    licence: (number: string) => `Licence ${number}`,
    recruiterPrivate: "Do not publish this name.",

    sharing: {
      title: "Who can see this",
      nowPrivate: "Only you",
      nowShared: "You and the support group",
      theySee: "The support group sees",
      theyWouldSee: "If you share, the support group sees",
      seen: ["What was promised and what changed", "Warning signs, country and date", "The recruiter, if you add one"],
      neverSee: "They never see",
      unseen: ["Your username", "Your documents, photos or their words"],
      addRecruiter: "Add the recruiter, if you want",
      addRecruiterNote: "It helps the group notice when several workers met the same recruiter. No phone or passport numbers.",
      recruiterName: "Recruiter's name",
      recruiterLicence: "Licence number",
      switch: "Share with the support group",
      onMeans: "You can stop sharing at any time.",
      offMeans: "Turn it off and the group can no longer open the case. The recruiter details are deleted.",
      problems: {
        number: "The recruiter details look like they hold a phone or passport number. Remove it, then share.",
        failed: "That did not work and nothing changed. Try again.",
        signedOut: "You are logged out. Log in again to change this.",
      },
    },

    remove: {
      button: "Delete this case",
      question: "Delete this case for good?",
      means: "It cannot be brought back.",
      meansShared: "It cannot be brought back, and the support group loses it too.",
      keep: "Keep it",
      confirm: "Delete it",
      busy: "Deleting…",
      failed: "It was not deleted. Try again.",
    },

    brief: {
      title: "Brief",
      jump: "Go to the brief",
      none: "There is no draft brief for this case. The tool that writes drafts is not connected to this site yet.",
      draft: "Draft. Check it before you use it.",
      edit: "Edit",
      doneEditing: "Done",
      emptyPart: "Nothing here. This part is left out.",
      openSource: "source",
      yourName: "Your name",
      nameNeeded: "Write your name. A person has to approve the brief.",
      approve: "Approve this brief",
      approvedBy: (name: string) => `Approved by ${name}`,
      copy: "Copy the text",
      copied: "Copied",
      copyFailed: "It could not be copied. Select the text and copy it yourself.",
      notSent: "Nothing is sent from here. Your edits and approval stay on this screen and are gone when you leave it.",
    },
  },
};

export type Copy = typeof en;

const hi: Copy = {
  appName: "SameDeal",
  languageLabel: "भाषा",
  nav: {
    label: "मुख्य", // REVIEW
    check: "नई जाँच", // REVIEW
    message: "संदेश जाँचें", // REVIEW
    cases: "मामले", // REVIEW
    login: "प्रवेश", // REVIEW
    logout: "बाहर निकलें", // REVIEW
    openMenu: "सूची खोलें", // REVIEW
    closeMenu: "सूची बंद करें", // REVIEW
  },
  home: {
    navLabel: "मुख्य", // REVIEW
    how: "यह कैसे काम करता है", // REVIEW
    what: "हम क्या जाँचते हैं", // REVIEW
    groups: "सहायता समूहों के लिए", // REVIEW
    login: "प्रवेश", // REVIEW
    openMenu: "सूची खोलें", // REVIEW
    closeMenu: "सूची बंद करें", // REVIEW
    tryNow: "अभी आज़माएँ", // REVIEW
    headline: "क्या यह वही\nसौदा है?\nAI से पूछें।", // REVIEW
    line: "अपनी नौकरी का प्रस्ताव और अपना अनुबंध जोड़ें। दस्तख़त करने से पहले, अपनी भाषा में देखें कि क्या बदला।", // REVIEW
    tryExample: "एक उदाहरण देखें", // REVIEW
    steps: [
      { title: "प्रस्ताव जोड़ें", line: "WhatsApp संदेश, प्रचार-परचा या लिखी हुई जानकारी, हिंदी या अंग्रेज़ी में।" }, // REVIEW
      { title: "अनुबंध जोड़ें", line: "तस्वीर या PDF। अरबी में भी चलेगा।" }, // REVIEW
      { title: "देखें क्या बदला", line: "हर बदलाव, दोनों दस्तावेज़ों के शब्दों के साथ।" }, // REVIEW
    ],
    film: {
      friend: "आशा", // REVIEW
      asks: "क्या प्रस्ताव मिला?", // REVIEW
      offer: ["AC Technician", "2,200 SAR हर महीने", "कोई शुल्क नहीं"], // REVIEW
      noFees: "कोई शुल्क नहीं", // REVIEW
      pay: "हर महीने का वेतन", // REVIEW
      fee: "शुल्क", // REVIEW
      invented: "काल्पनिक उदाहरण", // REVIEW
      told: "इस काल्पनिक उदाहरण में प्रस्ताव में लिखा है: 2,200 SAR हर महीने और कोई शुल्क नहीं। अनुबंध में लिखा है: 1,600 SAR हर महीने और 65,000 INR का शुल्क।", // REVIEW
    },
    checks: {
      line: "AI दोनों काग़ज़ पढ़ता है। क्या बदला, यह AI नहीं, सीधा कोड तय करता है।", // REVIEW
      offer: "प्रस्ताव", // REVIEW
      contract: "अनुबंध", // REVIEW
      addedUp: "जोड़कर", // REVIEW
      same: "वही", // REVIEW
      changed: "बदला", // REVIEW
      tally: (changed, same) => `${changed} बदले, ${same} वही`, // REVIEW
    },
    share: {
      line: "कामगार चाहे तो अपना मामला ऐसे समूह को दिखा सकता है जो मदद कर सके।", // REVIEW
      control: "जब तक कामगार चालू न करे, कुछ साझा नहीं होता। वह इसे फिर बंद भी कर सकता है।", // REVIEW
      on: "यह मामला साझा करें", // REVIEW
      keeps: "समूह को कभी नहीं दिखता", // REVIEW
      keepsItems: ["प्रस्ताव और अनुबंध", "कामगार का नाम", "पासपोर्ट की जानकारी", "फ़ोन नंबर"], // REVIEW
      sees: "समूह को दिखता है", // REVIEW
      seesItems: ["क्या बदला", "चेतावनी के संकेत", "देश और तारीख़", "भर्ती एजेंट का नाम और लाइसेंस"], // REVIEW
    },
    finale: "दस्तख़त से पहले जाँचें।", // REVIEW
    gotMessage: { ask: "भर्ती एजेंट का संदेश आया है?", link: "पहले उसे जाँचें।" }, // REVIEW
    footer: { label: "और", message: "संदेश जाँचें", check: "नई जाँच" }, // REVIEW
  },
  login: {
    titleIn: "प्रवेश करें", // REVIEW
    titleUp: "खाता बनाएँ", // REVIEW
    why: "खाता सिर्फ़ जाँच को सहेजने या साझा करने के लिए है। जाँच के लिए खाता नहीं चाहिए।", // REVIEW
    username: "उपयोगकर्ता नाम", // REVIEW
    usernameHelp: "कोई भी नाम बना लें। अपना असली नाम या फ़ोन नंबर न लिखें।", // REVIEW
    password: "गुप्त शब्द (पासवर्ड)", // REVIEW
    show: "दिखाएँ", // REVIEW
    hide: "छिपाएँ", // REVIEW
    showLabel: "गुप्त शब्द दिखाएँ", // REVIEW
    hideLabel: "गुप्त शब्द छिपाएँ", // REVIEW
    noResetTitle: "अपना गुप्त शब्द लिखकर रख लें।", // REVIEW
    noReset: "भूलने पर हम इसे दोबारा नहीं बना सकते। भूल गए, तो अपनी सहेजी हुई जाँचें फिर नहीं खोल पाएँगे।", // REVIEW
    submitIn: "प्रवेश करें", // REVIEW
    submitUp: "मेरा खाता बनाएँ", // REVIEW
    sending: "एक पल…", // REVIEW
    done: "आपका प्रवेश हो गया", // REVIEW
    needOne: "नए हैं? खाता बनाएँ", // REVIEW
    haveOne: "मेरा खाता है। प्रवेश करें", // REVIEW
    skip: "बिना खाते के जाँचें", // REVIEW
    alreadyTitle: "आपने प्रवेश कर लिया है", // REVIEW
    alreadyText: "यह पन्ना बंद करने तक आपका खाता खुला रहेगा, ज़्यादा से ज़्यादा एक दिन।", // REVIEW
    goOn: "आगे बढ़ें", // REVIEW
    logOut: "बाहर निकलें", // REVIEW
    notConnected: "SameDeal के इस संस्करण में खाते नहीं हैं, इसलिए कुछ सहेजा नहीं जा सकता। जाँच फिर भी काम करती है।", // REVIEW
    problems: {
      empty: "अपना उपयोगकर्ता नाम और गुप्त शब्द लिखें।", // REVIEW
      taken: "यह नाम कोई और इस्तेमाल कर रहा है। दूसरा चुनें।", // REVIEW
      wrong: "उपयोगकर्ता नाम या गुप्त शब्द सही नहीं है। फिर कोशिश करें।", // REVIEW
      unreachable: "संपर्क नहीं हो पाया। अपना इंटरनेट देखें और फिर कोशिश करें।", // REVIEW
      failed: "कुछ गड़बड़ हुई और प्रवेश नहीं हो सका। फिर कोशिश करें।", // REVIEW
    },
  },
  invented: "काल्पनिक उदाहरण। कोई असली व्यक्ति, कंपनी या अनुबंध नहीं।",
  loading: "लोड हो रहा है…",
  loadError: "कुछ गड़बड़ हुई। वापस जाकर फिर कोशिश करें।",
  notAdvice: "SameDeal दो दस्तावेज़ों के बीच का अंतर दिखाता है। यह कानूनी सलाह नहीं है।",

  upload: {
    title: "क्या यह वही नौकरी है जिसका वादा था?", // REVIEW
    offerTitle: "प्रस्ताव", // REVIEW
    offerPlaceholder: "संदेश यहाँ डालें, या जो वादा किया गया था उसे लिखें", // REVIEW
    promiseTextLabel: "वादे में लिखी हुई बात",
    addImage: "तस्वीर जोड़ें",
    addOfferFile: "तस्वीर या PDF जोड़ें", // REVIEW
    promiseImageLabel: "वादे की तस्वीर या PDF", // REVIEW
    contractTitle: "अनुबंध",
    contractHelp: "तस्वीर या PDF, ज़्यादा से ज़्यादा 20 पन्ने। अरबी में भी चलेगा।", // REVIEW
    contractLabel: "अनुबंध की तस्वीर या PDF",
    takePhoto: "तस्वीर लें", // REVIEW
    chooseFile: "दस्तावेज़ चुनें", // REVIEW
    remove: "हटाएँ", // REVIEW
    removeFile: (name) => `${name} हटाएँ`, // REVIEW
    fileSize: (bytes) =>
      bytes < 1_000_000 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`,
    submit: "तुलना करें",
    privacy: "आपके कागज़ पढ़ने के लिए हम उन्हें दो कंपनियों की AI सेवाओं को भेजते हैं। हम उन्हें अपने पास नहीं रखते।", // REVIEW
    emptyPromise: "जो वादा किया गया था, उसे यहाँ डालें या लिखें, या उसकी तस्वीर या PDF जोड़ें।", // REVIEW
    emptyContract: "अनुबंध की तस्वीर या PDF जोड़ें।", // REVIEW
    wrongOfferFile: "प्रस्ताव के लिए तस्वीर (PNG, JPG, HEIC, WebP या GIF) या PDF चाहिए। यह किसी और तरह का दस्तावेज़ है। Word फ़ाइल को पहले PDF में सहेजें।", // REVIEW
    oneFile: "यहाँ एक ही दस्तावेज़ आ सकता है। अनुबंध के कई पन्ने हों तो उन्हें एक PDF में रखें।", // REVIEW
    wrongContractFile: "अनुबंध के लिए तस्वीर (PNG, JPG, HEIC, WebP या GIF) या PDF चाहिए। यह किसी और तरह का दस्तावेज़ है। Word फ़ाइल को पहले PDF में सहेजें।", // REVIEW
    notConnectedNotice:
      "SameDeal का यह संस्करण दस्तावेज़ पढ़ने वाली सुविधा से जुड़ा नहीं है। सिर्फ़ काल्पनिक उदाहरण काम करता है।", // REVIEW
    notConnected:
      "आपके अपने दस्तावेज़ पढ़ने की सुविधा अभी जुड़ी नहीं है। कुछ भी पढ़ा या भेजा नहीं गया। आप काल्पनिक उदाहरण देख सकते हैं।",
    tryExample: "एक उदाहरण देखें", // REVIEW
    exampleSubmit: "इन दोनों की तुलना करें",
    exampleClear: "अपने कागज़ इस्तेमाल करें", // REVIEW
  },

  problems: {
    unreachable:
      "जाँच व्यवस्था तक नहीं पहुँच सके। हो सकता है वह बंद हो, या इस वेबसाइट को अनुमति न देती हो। कुछ नहीं दिखाया गया।", // REVIEW
    unknown:
      "जाँच व्यवस्था ने किसी अनजानी वजह से यह अनुरोध स्वीकार नहीं किया। कुछ नहीं दिखाया गया। फिर कोशिश करें। बार-बार हो तो इसे चलाने वाले को बताएँ।", // REVIEW
    badReply: "सेवा से सही जवाब नहीं मिला। कुछ नहीं दिखाया गया।", // REVIEW

    invalid_request_length:
      "दस्तावेज़ पूरे नहीं पहुँचे। कुछ भी पढ़ा नहीं गया। इंटरनेट जाँचें और फिर कोशिश करें।", // REVIEW
    invalid_multipart:
      "दस्तावेज़ ऐसे रूप में भेजे गए जिसे सेवा पढ़ नहीं सकी। कुछ भी पढ़ा नहीं गया। फिर कोशिश करें। बार-बार हो तो इसे चलाने वाले को बताएँ।", // REVIEW
    empty_request: "कुछ भी भेजा नहीं गया। वादा और अनुबंध जोड़ें, फिर कोशिश करें।", // REVIEW
    missing_contract_file: "अनुबंध नहीं जुड़ा है। अनुबंध की तस्वीर या PDF जोड़ें, फिर कोशिश करें।", // REVIEW
    exactly_one_promise_required: "सिर्फ़ एक वादा भेजें: या तो लिखी हुई बात डालें, या एक तस्वीर या PDF जोड़ें, दोनों नहीं।", // REVIEW
    empty_file: "एक फ़ाइल खाली है। फ़ाइल फिर से चुनें, या नई तस्वीर लें।", // REVIEW
    empty_promise_text: "वादे की लिखी हुई बात खाली है। जो वादा किया गया था, उसे लिखें या यहाँ डालें।", // REVIEW
    invalid_promise_text:
      "वादे की लिखी हुई बात पढ़ी नहीं जा सकी। उसे फिर से डालें, या उसकी तस्वीर जोड़ें।", // REVIEW
    text_too_long: "लिखी हुई बात बहुत लंबी है। ज़्यादा से ज़्यादा 20,000 अक्षर हो सकते हैं। सिर्फ़ नौकरी वाला हिस्सा डालें।", // REVIEW
    origin_refused: "जाँच व्यवस्था इस वेबसाइट को अनुमति नहीं देती। इसे चलाने वाले से यह पता जोड़ने को कहें।", // REVIEW
    cors_preflight_refused:
      "जाँच व्यवस्था ने इस वेबसाइट का अनुरोध आगे बढ़ने से पहले ही रोक दिया। इसे चलाने वाले से यह पता जोड़ने को कहें।", // REVIEW
    not_found: "यह ऐप जाँच व्यवस्था को ग़लत पते पर ढूँढ रहा है। इसे चलाने वाले को बताएँ।", // REVIEW
    payload_too_large:
      "सभी फ़ाइलें मिलाकर बहुत बड़ी हैं। हर फ़ाइल ज़्यादा से ज़्यादा 10 MB की हो सकती है। छोटी फ़ाइलें इस्तेमाल करें।", // REVIEW
    file_too_large:
      "एक फ़ाइल बहुत बड़ी है। हर फ़ाइल ज़्यादा से ज़्यादा 10 MB की हो सकती है। स्कैन की हुई PDF हो, तो सभी पन्ने श्वेत-श्याम या कम गुणवत्ता पर दोबारा स्कैन करें, और देखें कि छोटे अक्षर अभी भी पढ़े जा सकते हैं।", // REVIEW
    image_size_limit:
      "एक तस्वीर आकार में बहुत बड़ी है (50 मेगापिक्सल से ज़्यादा)। छोटे आकार की तस्वीर लें और फिर कोशिश करें।", // REVIEW
    unsupported_media_type:
      "जिस तरह दस्तावेज़ भेजे गए, सेवा ने उसे स्वीकार नहीं किया। इसे चलाने वाले को बताएँ।", // REVIEW
    unsupported_file_type:
      "इस तरह का दस्तावेज़ नहीं चलता। PDF, या PNG, JPG, HEIC, WebP या GIF तस्वीर (स्थिर तस्वीर, हिलने-डुलने वाली नहीं) इस्तेमाल करें।", // REVIEW
    office_file:
      "यह Word या ऐसी ही कोई दफ़्तर की फ़ाइल है, जो यहाँ पढ़ी नहीं जा सकती। इसे खोलें, PDF में सहेजें, और वह PDF जोड़ें।", // REVIEW
    invalid_image:
      "एक तस्वीर खुल नहीं सकी। हो सकता है वह ख़राब हो। तस्वीर फिर से लें, या उसे PNG या JPG में फिर से सहेजें।", // REVIEW
    invalid_pdf:
      "PDF खुल नहीं सका। वह ख़राब या खाली हो सकता है। उसे खोलकर नई PDF में सहेजें (छापें, फिर PDF के रूप में सहेजें), या पन्नों की तस्वीर जोड़ें।", // REVIEW
    pdf_too_slow: "PDF खुलने में बहुत ज़्यादा समय लगा। दूसरा PDF इस्तेमाल करें, या पन्नों की तस्वीर जोड़ें।", // REVIEW
    password_protected_pdf:
      "PDF गुप्त शब्द से बंद है। गुप्त शब्द से उसे खोलें, बिना गुप्त शब्द वाली प्रति सहेजें (छापें, फिर PDF के रूप में सहेजें), और वह प्रति जोड़ें। या पन्नों की तस्वीर जोड़ें।", // REVIEW
    too_many_pages: "PDF में बहुत ज़्यादा पन्ने हैं। ज़्यादा से ज़्यादा 20 पन्ने हो सकते हैं। सिर्फ़ नौकरी की शर्तों वाले पन्ने एक नई PDF में सहेजें।", // REVIEW
    not_a_contract:
      "अनुबंध वाली फ़ाइल में नौकरी की कोई शर्त (वेतन, घंटे, रहने की जगह, अनुबंध की अवधि) नहीं मिली। देखें कि यह नौकरी का अनुबंध या प्रस्ताव-पत्र ही है, कोई और फ़ाइल नहीं, और पूरा पन्ना दिख रहा है।", // REVIEW
    no_terms_in_promise:
      "वादे में नौकरी की कोई शर्त नहीं मिली। जो वादा किया गया था, वह लिखें या जोड़ें, जैसे काम, वेतन, घंटे या रहने की जगह।", // REVIEW
    needs_retake:
      "तस्वीर साफ़ नहीं है, इसलिए पढ़ी नहीं जा सकी। तस्वीर फिर से लें, थोड़ा पास से और अच्छी रोशनी में।", // REVIEW
    rate_limited: "इस संपर्क से बहुत ज़्यादा जाँच हुई हैं। कुछ मिनट रुककर फिर कोशिश करें।", // REVIEW
    daily_limit_reached: "जाँच व्यवस्था की आज की सीमा पूरी हो गई है। कल फिर कोशिश करें।", // REVIEW
    reader_failed: "सेवा दस्तावेज़ नहीं पढ़ सकी। फिर कोशिश करें, या और साफ़ तस्वीर इस्तेमाल करें।", // REVIEW
    reader_not_connected: "जाँच व्यवस्था चल रही है, पर अभी दस्तावेज़ नहीं पढ़ सकती। कुछ भी पढ़ा नहीं गया।", // REVIEW
    service_busy: "जाँच व्यवस्था अभी व्यस्त है। एक मिनट रुककर फिर कोशिश करें।", // REVIEW
    timeout: "जाँच में बहुत देर लगी और उसे रोक दिया गया। फिर कोशिश करें।", // REVIEW

    retakeDocument: {
      promise: "वादा",
      contract: "अनुबंध",
    },
    retakeReason: {
      too_small:
        "तस्वीर पढ़ने के लिए बहुत छोटी है। आगे भेजी हुई प्रति की जगह असली तस्वीर लें, या पास से तस्वीर लें ताकि पन्ना पूरी तस्वीर भर दे।", // REVIEW
      too_dark: "तस्वीर में इतना अंधेरा है कि पढ़ा नहीं जा सकता। ज़्यादा रोशनी में फिर से लें।", // REVIEW
      glare: "पन्ने पर पड़ी चमक ने शब्द छिपा दिए हैं। बिना फ़्लैश के, लैंप से दूर, फिर से तस्वीर लें।", // REVIEW
      blurry: "तस्वीर धुंधली है। फ़ोन को स्थिर रखकर फिर से लें।", // REVIEW
      cut_off: "पन्ने का कुछ हिस्सा तस्वीर से बाहर है। चारों किनारे अंदर रखकर फिर से लें।", // REVIEW
      page_missing:
        "लगता है कोई पन्ना छूट गया है। अनुबंध के सभी पन्ने एक PDF में रखें। अगर यही अकेला पन्ना है, तो देखें कि आख़िर के दस्तख़त तस्वीर में हैं और तस्वीर उलटी नहीं है। अगर अनुबंध आपको PDF फ़ाइल के रूप में भेजा गया था, तो तस्वीर की जगह वही फ़ाइल डालें।", // REVIEW
    },
    retakeItem: (documentLabel, page, reason) => `${documentLabel}, पन्ना ${page}: ${reason}`, // REVIEW
    details: (status, code) =>
      `इसे चलाने वाले के लिए: ${[status === null ? null : `HTTP ${status}`, code].filter(Boolean).join(", ")}`, // REVIEW
  },

  progress: {
    title: "दोनों कागज़ पढ़े जा रहे हैं", // REVIEW
    sendingTitle: "कागज़ भेजे जा रहे हैं", // REVIEW
    sending: (percent) => `${percent}% भेजा गया`, // REVIEW
    sendingHelp: "इंटरनेट धीमा हो तो ज़्यादा समय लगता है। यह पन्ना खुला रखें।", // REVIEW
    reading: "हर कागज़ दो बार, अलग-अलग पढ़ा जाता है। जहाँ नतीजे मेल नहीं खाते, हम अंदाज़ा नहीं लगाते।", // REVIEW
    time: "इसमें ढाई मिनट तक लग सकते हैं।", // REVIEW
    elapsed: (clock) => `अब तक ${clock}`, // REVIEW
    done: "पूरा हुआ। नतीजा खुल रहा है।", // REVIEW
    gone: "यह जाँच अब इस ब्राउज़र में नहीं है। जाँच रखी नहीं जाती: पन्ना बंद करने या फिर से खोलने पर वह मिट जाती है।", // REVIEW
    newCheck: "नई जाँच शुरू करें", // REVIEW
  },

  result: {
    title: "क्या बदला",
    promised: "वादा",
    contract: "अनुबंध",
    notStated: "इस दस्तावेज़ में नहीं लिखा",
    notRecorded: "दर्ज नहीं", // REVIEW
    nothingFound: "कुछ नहीं मिला",
    readingsDiffer: (a, b) => `पहली बार: ${a}। दूसरी बार: ${b}।`,
    clearerPhoto: "इस हिस्से की साफ़ तस्वीर माँगें।",
    unreadableSide: "यह हिस्सा पढ़ा नहीं जा सका।", // REVIEW
    disagreeSide: "दोनों बार के नतीजे मेल नहीं खाए।", // REVIEW
    notSavedSide: "इस हिस्से की जाँच नहीं हो सकी। सहेजे गए मामलों में वजह नहीं रखी जाती।", // REVIEW
    workedOut: "हमने जोड़ा है, छपा हुआ नहीं", // REVIEW
    workedOutHelp: "इस दस्तावेज़ में कुल रकम नहीं छपी है। हमने इसमें लिखे मूल वेतन और नक़द भत्ते जोड़े हैं।", // REVIEW
    page: (n) => `पन्ना ${n}`,
    status: {
      changed: "बदला",
      missing: "नहीं लिखा", // REVIEW
      cannot_verify: "पुष्टि नहीं हो सकी",
      same: "वही",
    },
    kind: {
      worse: "बदला: वादे से बुरा", // REVIEW
      better: "बदला: वादे से बेहतर", // REVIEW
      undetermined: "बदला", // REVIEW
      same: "वही",
      rounding: "वही, मुद्रा बदलने पर", // REVIEW
      disagree: "पुष्टि नहीं हो सकी", // REVIEW
      unreadable: "पुष्टि नहीं हो सकी", // REVIEW
      uncomparable: "पुष्टि नहीं हो सकी", // REVIEW
      notSaved: "पुष्टि नहीं हो सकी", // REVIEW
      omitted: "अनुबंध में नहीं", // REVIEW
      neither: "नहीं लिखा", // REVIEW
      contractOnly: "सिर्फ़ अनुबंध में", // REVIEW
    },
    explain: {
      worse: "अनुबंध कामगार के लिए वादे से बुरा है।", // REVIEW
      better: "अनुबंध कामगार के लिए वादे से बेहतर है।", // REVIEW
      undetermined: "दोनों अलग हैं। हम नहीं बता सकते कि कामगार के लिए कौन-सा बेहतर है।", // REVIEW
      same: "वादा और अनुबंध एक ही बात कहते हैं।", // REVIEW
      rounding: "मुद्रा बदलने के अंतर को छोड़कर वादा और अनुबंध एक ही बात कहते हैं।", // REVIEW
      disagree: "हमने इस हिस्से को दो बार पढ़ा और नतीजे मेल नहीं खाए, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      unreadable: "यह हिस्सा दस्तावेज़ से पढ़ा नहीं जा सका, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      uncomparable:
        "दोनों दस्तावेज़ पढ़े गए, पर जिस तरह वे लिखे हैं, उन दोनों बातों की तुलना नहीं हो सकती, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      notSaved: "इस हिस्से की जाँच नहीं हो सकी, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      omitted: "इसका वादा किया गया था। अनुबंध में यह नहीं लिखा।", // REVIEW
      neither: "किसी भी दस्तावेज़ में यह नहीं लिखा।", // REVIEW
      contractOnly: "अनुबंध में यह लिखा है। वादे में नहीं था।", // REVIEW
    },
    short: {
      notWritten: "नहीं लिखा", // REVIEW
      cannotVerify: "पुष्टि नहीं हो सकी", // REVIEW
      feeNoPayer: (amount) => `${amount}, कौन देगा यह साफ़ नहीं`, // REVIEW
      feeCannotVerify: "रकम: पुष्टि नहीं हो सकी", // REVIEW
      noPayer: "कौन देगा, यह नहीं लिखा", // REVIEW
    },
    onePayer: {
      onlyPromise: "सिर्फ़ वादे में", // REVIEW
      promise: (who) => `वादे में लिखा है कि शुल्क कौन देगा: ${who}। अनुबंध में नहीं लिखा कि कौन देगा।`, // REVIEW
      contract: (who) => `अनुबंध में लिखा है कि शुल्क कौन देगा: ${who}। वादे में नहीं लिखा कि कौन देगा।`, // REVIEW
    },
    rounding: (percent, date, allowance) =>
      `अनुबंध की रकम ${date} के भाव के हिसाब से वादे से ${percent} है। मुद्रा बदलते समय हिसाब बराबर करने पर ${allowance} तक का छोटा अंतर बदलाव नहीं माना जाता।`, // REVIEW
    less: (amount) => `वादे से ${amount} कम।`, // REVIEW
    more: (amount) => `वादे से ${amount} ज़्यादा।`, // REVIEW
    noChange: "जिन शर्तों की तुलना हो सकी, उनमें कोई अंतर नहीं मिला", // REVIEW
    noChangeNote: "इसका मतलब यह नहीं कि कोई समस्या नहीं है। नीचे हर शर्त देखें, और अगर चेतावनी के संकेत हों तो उन्हें भी।", // REVIEW
    nothingCompared: "किसी भी शर्त की तुलना नहीं हो सकी", // REVIEW
    nothingComparedNote: "इससे अनुबंध के बारे में कुछ पता नहीं चलता। वजह नीचे की पंक्तियों में है।", // REVIEW
    everyTerm: "हर शर्त", // REVIEW
    everyTermHelp: "ठीक वही शब्द देखने के लिए पंक्ति खोलें।", // REVIEW
    sameCount: (n) => (n === 1 ? "1 शर्त वही है" : `${n} शर्तें वही हैं`), // REVIEW
    startOver: "दूसरे कागज़ जाँचें", // REVIEW
  },

  message: {
    title: "भर्ती करने वाले का संदेश जाँचें", // REVIEW
    lead: "जवाब देने से पहले देखें कि किन पंक्तियों पर ध्यान देना है।", // REVIEW
    sheet: "संदेश", // REVIEW
    placeholder: "संदेश यहाँ डालें", // REVIEW
    textLabel: "संदेश में लिखी हुई बात", // REVIEW
    next: "आगे", // REVIEW
    nothingSent: "अभी कुछ भी भेजा नहीं गया है। अगले पन्ने पर आप चुनेंगे।", // REVIEW
    tryExample: "एक उदाहरण देखें", // REVIEW
    example: en.message.example,
    change: "संदेश बदलें", // REVIEW
    empty: "संदेश यहाँ डालें, या उसकी तस्वीर जोड़ें।", // REVIEW
    wrongFile: "संदेश के लिए तस्वीर (PNG, JPG, HEIC, WebP या GIF) चाहिए। यह किसी और तरह का दस्तावेज़ है।", // REVIEW
    oneFile: "यहाँ एक ही तस्वीर आ सकती है।", // REVIEW

    consent: {
      title: "इस संदेश में चेतावनी के संकेत जाँचें?", // REVIEW
      intro: "अगर आप सहमत हैं, तो SameDeal आपका संदेश दो बाहरी सेवाओं को भेजता है।", // REVIEW
      adaption:
        "AI मॉडल चलाता है। तस्वीर उसे वैसी ही मिलती है जैसी वह है, उसमें से कुछ भी हटाया नहीं जाता, ताकि वह उसे पढ़े और अंग्रेज़ी में बदले। हर लिखा हुआ संदेश उसे मिलता है, नीचे लिखी चीज़ें हटाकर, ताकि वह चेतावनी के संकेत ढूँढे और, अगर हम पक्का न कह सकें कि वह अंग्रेज़ी है (जैसे हिन्दी या हिंग्लिश), तो उसे अंग्रेज़ी में बदले।", // REVIEW
      kariaa: "को अंग्रेज़ी शब्द मिलते हैं, ताकि वह चेतावनी के संकेत ढूँढे।", // REVIEW
      removed:
        "लिखे हुए शब्द भेजने से पहले हम ईमेल पते, लिंक में वेबसाइट के नाम के अलावा सब कुछ, पाँच या ज़्यादा अंकों की हर संख्या, और अक्षर और अंक मिले हुए कोड हटा देते हैं। इसमें वेतन और शुल्क की रकम भी आती है: Kariaa को \"शुल्क\" जैसे शब्द दिखते हैं, पर रकम नहीं।", // REVIEW
      remains: "जो भेजा जाता है उसमें नाम, पते और दूसरी निजी जानकारी रह सकती है।", // REVIEW
      agree: "भेजें और मेरा संदेश जाँचें", // REVIEW
      refuse: "सिर्फ़ SameDeal के नियमों से जाँचें (कुछ भी नहीं भेजा जाता)", // REVIEW
      refuseNote:
        "SameDeal के अपने नियम सिर्फ़ छह संकेत ढूँढते हैं: पैसे माँगना, आपका असली पासपोर्ट माँगना, निजी ईमेल पता, जल्दबाज़ी कराना, संपर्क के लिए सिर्फ़ एक चैट ऐप देना, और बिना इंटरव्यू के नौकरी देना। तस्वीर आपकी सहमति के बिना पढ़ी नहीं जाती, इसलिए उसमें इन नियमों को कुछ नहीं मिलता।", // REVIEW
    },

    checking: "यह संदेश जाँचा जा रहा है", // REVIEW
    checkingTime: "इसमें ढाई मिनट तक लग सकते हैं, इंटरनेट धीमा हो तो और ज़्यादा। यह पन्ना खुला रखें।", // REVIEW
    stop: "इंतज़ार बंद करें", // REVIEW

    state: {
      signs_found: "इस संदेश में ध्यान देने वाली बातें", // REVIEW
      no_signs_found: "इस संदेश में कोई संकेत नहीं मिला", // REVIEW
      no_signs_in_translation: "अनुवाद में हमें कोई संकेत नहीं दिखा, पर कुछ हिस्से छूटे हो सकते हैं", // REVIEW
      could_not_check: "हम यह संदेश पूरी तरह नहीं जाँच सके", // REVIEW
    },
    noSigns: "कोई संकेत न मिलने का मतलब यह नहीं कि यह नौकरी असली या सुरक्षित है।", // REVIEW
    noSignsInTranslation:
      "अनुवाद में हमें कोई संकेत नहीं दिखा, पर कुछ हिस्से छूटे हो सकते हैं। कोई संकेत न मिलने का मतलब यह नहीं कि यह नौकरी असली या सुरक्षित है।", // REVIEW
    privacy:
      "फ़ोन नंबर, ईमेल और पहचान संख्या हटाने से नाम या हर निजी जानकारी नहीं हटती। Adaption और Kariaa को भेजे गए शब्दों में नाम रह सकते हैं। तस्वीर Adaption को वैसी ही भेजी जाती है जैसी वह है।", // REVIEW
    modelFailed: "यह जाँच अधूरी थी: हमारा AI मॉडल यह संदेश नहीं जाँच सका।", // REVIEW
    kariaaNotSent: "सिर्फ़ SameDeal के अपने नियम चले। Kariaa ने कुछ नहीं जाँचा।", // REVIEW
    maybeSent: "हो सकता है कि आपका संदेश अंग्रेज़ी में बदलने के लिए Adaption को पहले ही भेजा जा चुका हो।", // REVIEW
    kariaaFailed: "Kariaa यह संदेश नहीं जाँच सका, इसलिए यह जाँच पूरी नहीं है। SameDeal के अपने नियमों के नतीजे नीचे हैं।", // REVIEW

    found: {
      SameDeal: "यह संकेत SameDeal को मिला", // REVIEW
      Kariaa: "यह संकेत Kariaa को मिला", // REVIEW
    },
    fromTranslation: "अंग्रेज़ी अनुवाद से", // REVIEW
    fromPicture: "तस्वीर से पढ़ा हुआ", // REVIEW
    picture: "आपकी तस्वीर", // REVIEW
    noLine: "यह संकेत किसी ऐसी बात के बारे में है जो संदेश में नहीं है।", // REVIEW
    missing: "इस संदेश में नहीं है", // REVIEW
    otherLines: "दूसरी पंक्तियाँ", // REVIEW
    source: "स्रोत", // REVIEW
    again: "दूसरा संदेश जाँचें", // REVIEW
    compare: "प्रस्ताव की अनुबंध से तुलना करें", // REVIEW
    sign: {
      original_passport_demand: "कोई आपका पासपोर्ट लेना या रखना चाहता है।", // REVIEW
      passport_line_to_check: "अपने पासपोर्ट के बारे में यह पंक्ति जाँचें।", // REVIEW
      upfront_fee_demand: "आपसे पैसे माँगे जा रहे हैं।", // REVIEW
      fee_line_to_check: "भुगतान के बारे में यह पंक्ति जाँचें।", // REVIEW
      personal_email_address: "संदेश में निजी ईमेल पता है।", // REVIEW
      debt_bondage: "आपको पैसे देने या क़र्ज़ चुकाना पड़ सकता है।", // REVIEW
      retention_of_identity_documents: "कोई और आपका पासपोर्ट या पहचान पत्र रख सकता है।", // REVIEW
      withholding_of_wages: "आपके वेतन का कुछ हिस्सा रोका या काटा जा सकता है।", // REVIEW
      excessive_overtime: "काम के घंटे या छुट्टी के दिन बहुत भारी लगते हैं।", // REVIEW
      restriction_of_movement: "हो सकता है आप बाहर जाने या घर लौटने के लिए आज़ाद न हों।", // REVIEW
      isolation: "आप अपने परिवार या दूसरे लोगों से कट सकते हैं।", // REVIEW
      intimidation_and_threats: "संदेश में आपको धमकी दी गई है।", // REVIEW
      deception: "असली नौकरी या शर्तें दिखाई गई बातों से अलग हो सकती हैं।", // REVIEW
      upfront_fee: "आपसे पहले पैसे देने को कहा जा रहा है।", // REVIEW
      urgency_pressure: "आपसे जल्दबाज़ी कराई जा रही है।", // REVIEW
      no_company_named: "किसी कंपनी का नाम या वेबसाइट नहीं मिली।", // REVIEW
      im_only_contact: "संपर्क के लिए सिर्फ़ एक चैट ऐप दिया गया है।", // REVIEW
      hiring_without_interview: "बिना इंटरव्यू के नौकरी दी जा रही है।", // REVIEW
    },
    otherSign: "Kariaa ने यहाँ एक चेतावनी संकेत देखा।", // REVIEW

    problems: {
      service_not_connected:
        "SameDeal का यह संस्करण संदेश जाँचने वाली सुविधा से जुड़ा नहीं है। कुछ भी पढ़ा या भेजा नहीं गया।", // REVIEW
      unsupported_file_type: "इस तरह की फ़ाइल नहीं चलती। PNG, JPG, HEIC, WebP या GIF तस्वीर (स्थिर तस्वीर, हिलने-डुलने वाली नहीं) इस्तेमाल करें।", // REVIEW
      file_too_large: "तस्वीर बहुत बड़ी है। वह ज़्यादा से ज़्यादा 10 MB की हो सकती है। उसकी जगह संदेश का स्क्रीनशॉट लगाएँ।", // REVIEW
      office_file: "यह Word या ऐसी ही कोई दफ़्तर की फ़ाइल है। संदेश की तस्वीर जोड़ें, या उसमें लिखी हुई बात डालें।", // REVIEW
      empty_request: "कुछ भी भेजा नहीं गया। संदेश जोड़ें, फिर कोशिश करें।", // REVIEW
      empty_message_text: "संदेश खाली है। संदेश यहाँ डालें, या उसकी तस्वीर जोड़ें।", // REVIEW
      invalid_message_text: "संदेश पढ़ा नहीं जा सका। उसे फिर से डालें, या उसकी तस्वीर जोड़ें।", // REVIEW
      invalid_multipart: "संदेश ऐसे रूप में भेजा गया जिसे सेवा पढ़ नहीं सकी। कुछ भी पढ़ा नहीं गया। फिर कोशिश करें।", // REVIEW
      payload_too_large: "संदेश या तस्वीर बहुत बड़ी है। तस्वीर ज़्यादा से ज़्यादा 10 MB की हो सकती है।", // REVIEW
      image_size_limit: "तस्वीर आकार में बहुत बड़ी है (50 मेगापिक्सल से ज़्यादा)। छोटी तस्वीर इस्तेमाल करें, फिर कोशिश करें।", // REVIEW
    },
  },

  keep: {
    title: "यह नतीजा अपने पास रखें", // REVIEW
    lost: "यह नतीजा सिर्फ़ ब्राउज़र के इस पन्ने में है। पन्ना बंद करने या फिर से खोलने पर यह मिट जाएगा।", // REVIEW
    share: "साझा करें", // REVIEW
    copy: "प्रतिलिपि बनाएँ", // REVIEW
    copied: "प्रतिलिपि बन गई", // REVIEW
    copyFailed: "प्रतिलिपि नहीं बन सकी। लिखा हुआ चुनकर ख़ुद प्रतिलिपि बनाएँ।", // REVIEW
    print: "छापें या PDF में सहेजें", // REVIEW
    summaryLabel: "नतीजे का सारांश", // REVIEW
    save: "मेरे खाते में सहेजें", // REVIEW
    saveHelp: "सहेजना आपकी मर्ज़ी है। इसमें शर्तें और रकम रखी जाती हैं, आपके कागज़ या उनके शब्द कभी नहीं।", // REVIEW
    country: "नौकरी का देश", // REVIEW
    chooseCountry: "देश चुनें", // REVIEW
    saving: "सहेजा जा रहा है…", // REVIEW
    saved: "सहेज लिया। जब तक आप साझा न करें, इसे सिर्फ़ आप देख सकते हैं।", // REVIEW
    openSaved: "सहेजी हुई जाँच खोलें", // REVIEW
    saveFailed: "सहेजा नहीं जा सका। फिर कोशिश करें।", // REVIEW
    saveUnreachable: "सहेजा नहीं जा सका: खाता सेवा तक नहीं पहुँच सके। फिर कोशिश करें।", // REVIEW
    signInAgain: "आप खाते से बाहर आ गए हैं। सहेजने के लिए फिर से प्रवेश करें।", // REVIEW
  },

  summary: {
    title: "SameDeal: क्या बदला", // REVIEW
    changed: "वादे से बदला हुआ", // REVIEW
    omitted: "वादा था, पर अनुबंध में नहीं", // REVIEW
    contractOnly: "सिर्फ़ अनुबंध में, वादे में नहीं था", // REVIEW
    neither: "किसी भी दस्तावेज़ में नहीं लिखा", // REVIEW
    cannotVerify: "पुष्टि नहीं हो सकी (हम अंदाज़ा नहीं लगाते)", // REVIEW
    same: "वही", // REVIEW
    warnings: "जाँचने लायक चेतावनी संकेत (सबूत नहीं)", // REVIEW
    help: "विदेश में भारतीय कामगारों का सहायता नंबर", // REVIEW
  },

  jobs: {
    title: "ऐसी ही नौकरियों का वेतन", // REVIEW
    intro: "देखें कि इसी काम के लिए कंपनियाँ विज्ञापन में कितना वेतन लिखती हैं।", // REVIEW
    job: "काम का नाम, अंग्रेज़ी में", // REVIEW
    jobHelp: "सिर्फ़ काम का नाम लिखें: किसी व्यक्ति का नाम या फ़ोन नंबर न लिखें।", // REVIEW
    country: "देश", // REVIEW
    consent: "इससे काम का नाम और देश Kariaa को भेजे जाते हैं, जो नौकरी खोजने की एक बाहरी सेवा है। आपका वेतन तुलना के लिए सिर्फ़ SameDeal को जाता है। आपके कागज़ नहीं भेजे जाते।", // REVIEW
    agree: "सहमत हूँ, खोजें", // REVIEW
    looking: "खोज रहे हैं। इसमें एक मिनट लग सकता है।", // REVIEW
    again: "दूसरा काम खोजें", // REVIEW
    yourPay: (pay) => `आपका अनुबंध: ${pay}`, // REVIEW
    range: (low, high) => `${low} से ${high}`, // REVIEW
    rangeLabel: (n) => (n === 1 ? "1 विज्ञापन में लिखा वेतन" : `${n} विज्ञापनों में लिखा वेतन`), // REVIEW
    status: {
      below_typical_range: "आपके अनुबंध का मूल वेतन इन विज्ञापनों में लिखे वेतन से कम है।", // REVIEW
      within_typical_range: "आपके अनुबंध का मूल वेतन इन विज्ञापनों में लिखे वेतन के बीच में है।", // REVIEW
      above_typical_range: "आपके अनुबंध का मूल वेतन इन विज्ञापनों में लिखे वेतन से ज़्यादा है।", // REVIEW
      not_enough_data: "वेतन की तुलना के लिए काफ़ी जानकारी नहीं मिली।", // REVIEW
      could_not_check: "विज्ञापनों का वेतन जाँचा नहीं जा सका। बाद में फिर कोशिश करें।", // REVIEW
    },
    reason: {
      consent_needed: "कुछ नहीं खोजा गया, क्योंकि काम का नाम भेजने की सहमति नहीं दी गई।", // REVIEW
      no_english_job_title: "काम का नाम अंग्रेज़ी में होना चाहिए।", // REVIEW
      too_few_listings: "इस काम के बहुत कम विज्ञापन मिले।", // REVIEW
      too_few_links: "बहुत कम विज्ञापन खोलकर जाँचे जा सके।", // REVIEW
      different_jobs_in_listings: "जो विज्ञापन मिले वे अलग-अलग कामों के थे।", // REVIEW
      no_pay_given: "तुलना के लिए मूल वेतन नहीं था।", // REVIEW
      period_differs: "वेतन अलग-अलग समय के लिए लिखा है, जैसे महीना और साल।", // REVIEW
      currency_differs: "वेतन अलग-अलग मुद्राओं में लिखा है।", // REVIEW
    },
    listings: "इंटरनेट पर मिले विज्ञापन", // REVIEW
    noListings: "ऐसी कोई नौकरी नहीं मिली।", // REVIEW
    listingsFailed: "ऐसी नौकरियाँ खोजी नहीं जा सकीं। बाद में फिर कोशिश करें।", // REVIEW
    invented: "काल्पनिक विज्ञापन", // REVIEW
    signs: "इस विज्ञापन में चेतावनी के संकेत", // REVIEW
    open: "विज्ञापन खोलें", // REVIEW
    posted: (date) => `${date} को डाला गया`, // REVIEW
    failed: {
      unreachable: "सेवा तक नहीं पहुँच सके। फिर कोशिश करें।", // REVIEW
      invalid_job_title: "काम का यह नाम भेजा नहीं जा सकता। अंग्रेज़ी में छोटा नाम लिखें, बिना किसी व्यक्ति के नाम या संख्या के।", // REVIEW
      rate_limited: "इस संपर्क से बहुत ज़्यादा खोज हुई हैं। कुछ मिनट रुककर फिर कोशिश करें।", // REVIEW
      daily_limit_reached: "सेवा की आज की सीमा पूरी हो गई है। कल फिर कोशिश करें।", // REVIEW
      service_busy: "सेवा अभी व्यस्त है। एक मिनट रुककर फिर कोशिश करें।", // REVIEW
      other: "खोज नहीं हो सकी। फिर कोशिश करें।", // REVIEW
    },
  },

  countries: {
    SA: "सऊदी अरब", // REVIEW
    AE: "संयुक्त अरब अमीरात", // REVIEW
    QA: "क़तर", // REVIEW
    KW: "कुवैत", // REVIEW
    OM: "ओमान", // REVIEW
    BH: "बहरीन", // REVIEW
    IN: "भारत", // REVIEW
  },

  warning: {
    title: "चेतावनी का संकेत",
    notProof: "यह जाँचने लायक संकेत है। यह सबूत नहीं है।", // REVIEW
    ilo: "ILO का जबरन काम कराने का संकेत (2025 संस्करण)", // REVIEW
    explainedUnder: (sign, term) => `चेतावनी का संकेत "${sign}" यहाँ समझाया गया है: ${term}।`, // REVIEW
    source: "स्रोत",
    quoteLabel: "ILO के मूल दस्तावेज़ से", // REVIEW
    page: (n) => `पन्ना ${n}`, // REVIEW
    indicator: {
      deception: {
        name: "धोखा", // REVIEW
        text: "जो वादा किया गया था, वह लिखे हुए से अलग है।", // REVIEW
      },
      retention_of_identity_documents: {
        name: "पहचान के दस्तावेज़ रोक लेना", // REVIEW
        text: "अनुबंध कंपनी को कामगार का पासपोर्ट या पहचान के कागज़ रखने देता है।", // REVIEW
      },
      withholding_of_wages: {
        name: "वेतन रोकना", // REVIEW
        text: "वेतन रोका जाता है या पूरा नहीं दिया जाता।", // REVIEW
      },
      debt_bondage: {
        name: "कर्ज़ की बँधुआ मज़दूरी", // REVIEW
        text: "कामगार को भर्ती का शुल्क या उससे जुड़े खर्च देने पड़ते हैं।", // REVIEW
      },
      excessive_overtime: {
        name: "तय समय से बहुत ज़्यादा काम", // REVIEW
        text: "काम के घंटे वादे से ज़्यादा हैं।", // REVIEW
      },
    },
  },

  nextSteps: {
    title: "आप आगे क्या कर सकते हैं", // REVIEW
    intro:
      "दस्तख़त करने या यात्रा करने से पहले, एजेंट या कंपनी से हर बदले हुए या छूटे हुए हिस्से को समझाने और लिखित में जवाब देने को कहें। दोनों दस्तावेज़ों की एक प्रति अपने पास रखें।", // REVIEW
    contactsTitle: "विदेश में काम करने वालों के लिए भारत सरकार के आधिकारिक संपर्क", // REVIEW
    checked:
      "जानकारी 18 दिसंबर 2026 को विदेश मंत्रालय के पन्नों से ली गई है। भरोसा करने से पहले उसे जाँच लें।", // REVIEW
    helpline: {
      name: "विदेश में भारतीय कामगारों का सहायता नंबर (विदेश मंत्रालय)", // REVIEW
      text: "भारत से मुफ़्त, किसी भी समय, हिंदी और 10 अन्य भाषाओं में।", // REVIEW
      overseas: "विदेश से (फ़ोन करने का खर्च आपका):", // REVIEW
    },
    madad: {
      name: "मदद (MADAD) पोर्टल", // REVIEW
      text: "भारतीय दूतावास या वाणिज्य दूतावास में शिकायत दर्ज करें। जो पहले से विदेश में हैं उनके लिए।", // REVIEW
    },
    emigrate: {
      name: "ई-माइग्रेट (eMigrate) पोर्टल", // REVIEW
      text: "देखें कि भर्ती एजेंट पंजीकृत है या नहीं, या उसकी शिकायत करें।", // REVIEW
    },
    open: "खोलें", // REVIEW
    call: "फ़ोन करें", // REVIEW
    notLegal: "ये मदद माँगने की जगहें हैं। SameDeal यह नहीं कह सकता कि कोई अनुबंध सुरक्षित या कानूनी है।", // REVIEW
  },

  facts: {
    basic_pay: "मूल वेतन",
    allowances: "भत्ते",
    total_pay: "कुल वेतन",
    daily_hours: "रोज़ के घंटे",
    days_off: "छुट्टी के दिन",
    job_title: "काम",
    contract_length_months: "अनुबंध की अवधि",
    probation_days: "परीक्षण अवधि",
    recruitment_fees_paid_by: "भर्ती का शुल्क कौन देगा",
    passport_kept_by_employer: "पासपोर्ट मालिक रखेगा",
    deductions_permitted: "वेतन से कटौती",
  },

  values: {
    employer: "कंपनी",
    worker: "कामगार",
    shared: "कामगार और कंपनी दोनों", // REVIEW
    recruiter: "भर्ती एजेंट", // REVIEW
    none: "कोई नहीं", // REVIEW
    conditional: "सिर्फ़ कुछ हालात में", // REVIEW
    "free housing": "मुफ़्त रहने की जगह", // REVIEW
    "free accommodation": "मुफ़्त रहने की जगह", // REVIEW
    "housing provided at no cost": "मुफ़्त रहने की जगह", // REVIEW
    as_labour_law_allows: "श्रम कानून के अनुसार कटौती हो सकती है",
    yes: "हाँ",
    no: "नहीं",
  },

  units: {
    money: (n, currency, period) => `${n} ${currency} हर ${period === "month" ? "महीने" : "साल"}`,
    currencyNotRecorded: (n) => `${n} (मुद्रा दर्ज नहीं)`, // REVIEW
    unitNotRecorded: (n) => `${n} (इकाई दर्ज नहीं)`, // REVIEW
    "hours/day": (n) => `रोज़ ${n} घंटे`,
    "hours/week": (n) => `हफ़्ते में ${n} घंटे`, // REVIEW
    "days/week": (n) => `हफ़्ते में ${n}`,
    "working days/week": (n) => `हफ़्ते में ${n} काम के दिन`, // REVIEW
    months: (n) => `${n} महीने`,
    days: (n) => `${n} दिन`,
  },

  cases: {
    mineTitle: "आपकी सहेजी हुई जाँचें", // REVIEW
    newCheck: "नई जाँच शुरू करें", // REVIEW
    emptyTitle: "अभी कुछ सहेजा नहीं गया है", // REVIEW
    emptyText: "जाँच के बाद आप नतीजा यहाँ सहेज सकते हैं। जब तक आप साझा न करें, इसे सिर्फ़ आप देख सकते हैं।", // REVIEW
    privateMark: "इसे सिर्फ़ आप देख सकते हैं", // REVIEW
    sharedMark: "सहायता समूह के साथ साझा है", // REVIEW
    logInTitle: "अपने मामले देखने के लिए प्रवेश करें", // REVIEW
    logInText: "सहेजी हुई जाँचें निजी हैं, इसलिए आपका खाता चाहिए। नई जाँच के लिए नहीं चाहिए।", // REVIEW
    errorTitle: "आपके मामले नहीं खुले", // REVIEW
    errorOffline: "संपर्क नहीं हो पाया। अपना इंटरनेट देखें और फिर कोशिश करें। कुछ मिटा नहीं है।", // REVIEW
    errorOther: "हमारी तरफ़ कुछ गड़बड़ हुई। कुछ मिटा नहीं है।", // REVIEW
    tryAgain: "फिर कोशिश करें", // REVIEW

    sharedTitle: "साझा किए गए मामले", // REVIEW
    sharedIntro: "वे जाँचें जो कामगारों ने आपके समूह के साथ साझा कीं। सबसे नई सबसे ऊपर है।", // REVIEW
    demoIntro: "कामगार जाँच साझा करें तो सहायता समूह को यह दिखता है। इस संस्करण में खाते नहीं हैं, इसलिए ये बनाए हुए उदाहरण हैं।", // REVIEW
    noneSharedTitle: "अभी किसी ने मामला साझा नहीं किया है", // REVIEW
    noneSharedText: "कामगार के साझा करते ही मामला यहाँ दिखता है, और साझा करना बंद करते ही हट जाता है।", // REVIEW
    columnChange: "क्या बदला", // REVIEW
    columnWarnings: "चेतावनी संकेत", // REVIEW
    columnCountry: "देश", // REVIEW
    columnDate: "सहेजा गया", // REVIEW
    columnRecruiter: "भर्ती एजेंट", // REVIEW
    possibleMatch: "शायद वही एजेंट", // REVIEW
    matchNote: "इसका मतलब है कि किसी और साझा मामले में भी यही एजेंट या लाइसेंस लिखा है। यह जाँचने की बात है, सबूत नहीं।", // REVIEW
    countryUnknown: "दर्ज नहीं", // REVIEW

    notWritten: "नहीं लिखा है", // REVIEW
    noChange: "मिलाई गई शर्तों में कोई बदलाव नहीं", // REVIEW
    noChangeNote: "इसका मतलब यह नहीं कि कोई समस्या नहीं है।", // REVIEW
    unread: (n: number) => (n === 1 ? "1 शर्त जाँची नहीं जा सकी" : `${n} शर्तें जाँची नहीं जा सकीं`), // REVIEW
    unreadNote: "बाकी में कोई बदलाव नहीं मिला। साफ़ तस्वीर से और पता चल सकता है।", // REVIEW
    nothingCompared: "कुछ भी मिलाया नहीं जा सका", // REVIEW
    nothingComparedNote: "ऐसी कोई शर्त नहीं मिली जो वादे और अनुबंध दोनों में लिखी हो।", // REVIEW
    changes: (n: number) => `${n} बदले`, // REVIEW
    warnings: (n: number) => `${n} चेतावनी संकेत`, // REVIEW
    warningsWord: (_n: number) => "चेतावनी संकेत", // REVIEW
    status: { new: "नया", in_progress: "काम चल रहा है", closed: "बंद" }, // REVIEW

    backMine: "आपकी सभी जाँचें", // REVIEW
    backShared: "सभी साझा मामले", // REVIEW
    notFound: "मामला नहीं मिला", // REVIEW
    notFoundText: "शायद इसे मिटा दिया गया है, या यह अब आपके साथ साझा नहीं है।", // REVIEW
    caseTitle: (id: string) => `मामला ${id}`, // REVIEW
    savedOn: (date: string) => `${date} को सहेजा गया`, // REVIEW
    allTerms: "हर शर्त", // REVIEW
    savedNote: "हमने सिर्फ़ जवाब सहेजे हैं। आपके दस्तावेज़ और उनके शब्द नहीं रखे गए।", // REVIEW
    savedNoteStaff: "सिर्फ़ जवाब सहेजे जाते हैं। कोई कदम उठाने से पहले कामगार से दस्तावेज़ माँगें।", // REVIEW
    statusTitle: "मामले की स्थिति", // REVIEW
    statusGone: "कामगार ने यह मामला साझा करना बंद कर दिया है।", // REVIEW
    statusFailed: "बदलाव सहेजा नहीं गया। फिर कोशिश करें।", // REVIEW
    recruiterTitle: "भर्ती एजेंट, सिर्फ़ आपके समूह के लिए", // REVIEW
    recruiterNone: "कामगार ने एजेंट का नाम नहीं जोड़ा।", // REVIEW
    recruiterNoName: "नाम नहीं दिया", // REVIEW
    licence: (number: string) => `लाइसेंस ${number}`, // REVIEW
    recruiterPrivate: "यह नाम कहीं प्रकाशित न करें।", // REVIEW

    sharing: {
      title: "इसे कौन देख सकता है", // REVIEW
      nowPrivate: "सिर्फ़ आप", // REVIEW
      nowShared: "आप और सहायता समूह", // REVIEW
      theySee: "सहायता समूह को दिखता है", // REVIEW
      theyWouldSee: "साझा करने पर सहायता समूह को दिखेगा", // REVIEW
      seen: ["क्या वादा था और क्या बदला", "चेतावनी संकेत, देश और तारीख़", "भर्ती एजेंट, अगर आप जोड़ें"], // REVIEW
      neverSee: "उन्हें कभी नहीं दिखता", // REVIEW
      unseen: ["आपका उपयोगकर्ता नाम", "आपके दस्तावेज़, तस्वीरें या उनके शब्द"], // REVIEW
      addRecruiter: "चाहें तो भर्ती एजेंट का नाम जोड़ें", // REVIEW
      addRecruiterNote: "इससे समूह को पता चलता है कि कई कामगार एक ही एजेंट से मिले। फ़ोन या पासपोर्ट नंबर न लिखें।", // REVIEW
      recruiterName: "एजेंट का नाम", // REVIEW
      recruiterLicence: "लाइसेंस संख्या", // REVIEW
      switch: "सहायता समूह के साथ साझा करें", // REVIEW
      onMeans: "आप कभी भी साझा करना बंद कर सकते हैं।", // REVIEW
      offMeans: "बंद करने पर समूह यह मामला नहीं खोल पाएगा। एजेंट की जानकारी मिटा दी जाएगी।", // REVIEW
      problems: {
        number: "एजेंट की जानकारी में फ़ोन या पासपोर्ट नंबर जैसा कुछ है। उसे हटाएँ, फिर साझा करें।", // REVIEW
        failed: "यह नहीं हो पाया और कुछ नहीं बदला। फिर कोशिश करें।", // REVIEW
        signedOut: "आप खाते से बाहर हैं। इसे बदलने के लिए फिर प्रवेश करें।", // REVIEW
      },
    },

    remove: {
      button: "यह मामला मिटाएँ", // REVIEW
      question: "क्या इसे हमेशा के लिए मिटाना है?", // REVIEW
      means: "यह वापस नहीं लाया जा सकता।", // REVIEW
      meansShared: "यह वापस नहीं लाया जा सकता, और सहायता समूह के पास से भी हट जाएगा।", // REVIEW
      keep: "रहने दें", // REVIEW
      confirm: "मिटा दें", // REVIEW
      busy: "मिटाया जा रहा है…", // REVIEW
      failed: "यह मिटाया नहीं जा सका। फिर कोशिश करें।", // REVIEW
    },

    brief: {
      title: "संक्षिप्त विवरण", // REVIEW
      jump: "संक्षिप्त विवरण पर जाएँ", // REVIEW
      none: "इस मामले का कोई मसौदा नहीं है। मसौदा लिखने वाली सुविधा अभी इस साइट से जुड़ी नहीं है।", // REVIEW
      draft: "मसौदा। इस्तेमाल से पहले जाँच लें।", // REVIEW
      edit: "बदलें", // REVIEW
      doneEditing: "हो गया", // REVIEW
      emptyPart: "यहाँ कुछ नहीं है। यह हिस्सा छोड़ दिया जाएगा।", // REVIEW
      openSource: "स्रोत", // REVIEW
      yourName: "आपका नाम", // REVIEW
      nameNeeded: "अपना नाम लिखें। विवरण को किसी व्यक्ति की मंज़ूरी चाहिए।", // REVIEW
      approve: "इस विवरण को मंज़ूर करें", // REVIEW
      approvedBy: (name: string) => `${name} ने मंज़ूर किया`, // REVIEW
      copy: "लिखे हुए की प्रतिलिपि बनाएँ", // REVIEW
      copied: "प्रतिलिपि बन गई", // REVIEW
      copyFailed: "प्रतिलिपि नहीं बन सकी। लिखा हुआ चुनकर ख़ुद प्रतिलिपि बनाएँ।", // REVIEW
      notSent: "यहाँ से कुछ भेजा नहीं जाता। आपके बदलाव और मंज़ूरी इसी पन्ने पर रहते हैं और इसे छोड़ने पर हट जाते हैं।", // REVIEW
    },
  },
};

export const COPY: Record<Lang, Copy> = { en, hi };

/** Each language named in itself, for the language switch. */
export const LANGUAGE_NAMES: Record<Lang, string> = { en: "English", hi: "हिन्दी" };
