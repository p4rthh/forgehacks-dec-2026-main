// Every word the app shows, in English and Hindi. Edit wording here only.
// Source words from the documents are never translated.
//
// HINDI NEEDS A NATIVE SPEAKER'S REVIEW. Every Hindi line marked "REVIEW" was
// added with the engine-output update and is an unreviewed draft. Do not show
// it to workers until a native Hindi speaker has checked it.

import type {
  CaseStatus,
  ComparisonStatus,
  FactName,
  Indicator,
  ReadingState,
  RetakeDocument,
  ServiceProblem,
} from "@/lib/api/types";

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

const en = {
  appName: "SameDeal",
  languageLabel: "Language",
  nav: {
    label: "Main",
    check: "New check",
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
    login: "Login",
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
  },
  invented: "Invented example. Not a real person, employer or contract.",
  loading: "Loading…",
  loadError: "Something went wrong. Go back and try again.",
  notAdvice: "SameDeal shows differences between two documents. It is not legal advice.",

  upload: {
    title: "Is it the same job you were promised?",
    intro: "Add the job promise and the contract. We show what changed, next to the words in each document.",
    promiseTitle: "1. The promise",
    promiseHelp: "A WhatsApp message, poster or typed note, in Hindi or English.",
    pasteText: "Paste text",
    addImage: "Add a picture",
    promiseTextLabel: "Promise text",
    promiseImageLabel: "Picture of the promise",
    contractTitle: "2. The contract",
    contractHelp: "A photo or PDF. Arabic is fine.",
    contractLabel: "Photo or PDF of the contract",
    submit: "Compare",
    reading: "Reading your documents. This can take a minute.",
    emptyPromise: "Write or paste what was promised.",
    notConnectedNotice:
      "This copy of SameDeal is not connected to a service that reads documents. Only the invented example works.",
    notConnected:
      "Reading your own documents is not connected yet. Nothing was read or sent. You can try the invented example.",
    tryExample: "Try the example",
    exampleWorker: "Worker",
    examplePromise: "The promise (WhatsApp message)",
    exampleContract: "The contract (Arabic)",
    exampleSubmit: "Compare these two",
    exampleClear: "Use my own documents",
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
      "Send one promise only: either paste the text or add one picture, not both.",
    empty_file: "A file is empty. Choose the file again, or take a new photo.",
    empty_promise_text: "The promise text is empty. Write or paste what was promised.",
    invalid_promise_text:
      "The promise text could not be read as text. Paste it again, or add a picture of it instead.",
    origin_refused: "The checking service does not allow this website. Ask whoever runs it to allow this address.",
    cors_preflight_refused:
      "The checking service refused this website's request before it was sent. Ask whoever runs it to allow this address.",
    not_found: "This app is looking for the checking service at the wrong address. Tell whoever runs it.",
    payload_too_large:
      "The files together are too large. Each file can be 10 MB at most. Use smaller files.",
    file_too_large: "A file is too large. Each file can be 10 MB at most.",
    image_size_limit:
      "A picture or PDF page is too big in size (over 20 megapixels). Take the photo at a smaller picture size, then try again.",
    unsupported_media_type:
      "The service did not accept the way the files were sent. Tell whoever runs it.",
    unsupported_file_type:
      "This type of file is not accepted. Use a PNG or JPG picture (not animated) for the promise, and a PNG, JPG or PDF for the contract.",
    invalid_image:
      "A picture could not be opened. It may be damaged. Take the photo again, or save it again as PNG or JPG.",
    invalid_pdf:
      "The contract PDF could not be opened. It may be damaged, empty or locked with a password. Use another PDF, or add a photo of the contract instead.",
    too_many_pages: "The contract PDF has too many pages. It can have 4 pages at most.",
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
    retakeItem: (documentLabel: string, page: number, reason: string) =>
      `${documentLabel}, Page ${page}: ${reason}`,
    details: (status: number | null, code: string | null) =>
      `For whoever runs the service: ${[status === null ? null : `HTTP ${status}`, code].filter(Boolean).join(", ")}`,
  } satisfies Record<ServiceProblem, string> & {
    retakeDocument: Record<RetakeDocument, string>;
    retakeItem: unknown;
    details: unknown;
  },

  progress: {
    title: "Reading both documents twice",
    intro: "The two readings are done separately. Where they disagree, we do not guess.",
    readingA: "Reading 1: straight from the original language",
    readingB: "Reading 2: through an English translation",
    states: { waiting: "Waiting", reading: "Reading…", done: "Done" } satisfies Record<ReadingState, string>,
    seeResult: "See what changed",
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
    page: (n: number) => `Page ${n}`,
    status: {
      changed: "Changed",
      missing: "Missing",
      cannot_verify: "Cannot verify",
      same: "Same",
    } satisfies Record<ComparisonStatus, string>,
    /** The label on each row. */
    kind: {
      worse: "Changed: worse than promised",
      better: "Changed: better than promised",
      undetermined: "Different, direction unclear",
      same: "Same",
      rounding: "Same within currency rounding",
      disagree: "Cannot verify: the two readings disagreed",
      unreadable: "Cannot verify: the text could not be read",
      uncomparable: "Cannot verify: cannot be compared",
      notSaved: "Cannot verify",
      omitted: "Missing: the contract leaves it out",
      neither: "Missing: neither document mentions it",
      contractOnly: "Missing from the promise: only the contract has it",
    } satisfies Record<RowKind, string>,
    /** One plain sentence under the label. */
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
    rounding: (percent: string, date: string, allowance: string) =>
      `In the contract the amount is ${percent} compared with the promise, at exchange rates of ${date}. A difference up to ${allowance} is treated as currency rounding, not a change.`,
    startOver: "Check other documents",
  },

  warning: {
    title: "Warning sign",
    notProof: "This is a sign to look into. It is not proof.",
    ilo: "ILO indicator of forced labour (2025 edition)",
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
    title: "Support group cases",
    intro: "For support group staff. There is no sign-in yet, so only invented cases are shown.",
    empty: "No cases yet.",
    opened: "Opened",
    changes: (n: number) => `${n} changed`,
    warnings: (n: number) => (n === 1 ? "1 warning sign" : `${n} warning signs`),
    status: { new: "New", in_review: "In review" } satisfies Record<CaseStatus, string>,
    back: "All cases",
    notFound: "Case not found.",
    caseTitle: (id: string) => `Case ${id}`,
    recruiterTitle: "Recruiter history (private)",
    recruiterPrivate: "Only for the support group. Do not share or publish. A match is not proof of wrongdoing.",
    recruiter: "Recruiter",
    otherCases: (n: number) => (n === 1 ? "1 other case names this recruiter." : `${n} other cases name this recruiter.`),
    changedIn: "Changed",
    savedNote: "Saved cases keep only a few details. Quotes from the documents and some values are not kept.",
  },
};

export type Copy = typeof en;

const hi: Copy = {
  appName: "SameDeal",
  languageLabel: "भाषा",
  nav: {
    label: "मुख्य", // REVIEW
    check: "नई जाँच", // REVIEW
    cases: "मामले", // REVIEW
    login: "लॉग इन", // REVIEW
    logout: "लॉग आउट", // REVIEW
    openMenu: "मेन्यू खोलें", // REVIEW
    closeMenu: "मेन्यू बंद करें", // REVIEW
  },
  home: {
    navLabel: "मुख्य", // REVIEW
    how: "यह कैसे काम करता है", // REVIEW
    what: "हम क्या जाँचते हैं", // REVIEW
    groups: "सहायता समूहों के लिए", // REVIEW
    login: "लॉग इन", // REVIEW
    tryNow: "अभी जाँचें", // REVIEW
    headline: "क्या यह वही\nसौदा है?\nAI से पूछें।", // REVIEW
    line: "अपनी नौकरी का ऑफ़र और अपना अनुबंध जोड़ें। साइन करने से पहले, अपनी भाषा में देखें कि क्या बदला।", // REVIEW
    tryExample: "एक उदाहरण देखें", // REVIEW
    steps: [
      { title: "ऑफ़र जोड़ें", line: "WhatsApp संदेश, पोस्टर या लिखा हुआ नोट, हिंदी या अंग्रेज़ी में।" }, // REVIEW
      { title: "अनुबंध जोड़ें", line: "फ़ोटो या PDF। अरबी में भी चलेगा।" }, // REVIEW
      { title: "देखें क्या बदला", line: "हर बदलाव, दोनों दस्तावेज़ों के शब्दों के साथ।" }, // REVIEW
    ],
    film: {
      friend: "आशा", // REVIEW
      asks: "क्या ऑफ़र मिला?", // REVIEW
      offer: ["AC Technician", "2,200 SAR हर महीने", "कोई फ़ीस नहीं"], // REVIEW
      noFees: "कोई फ़ीस नहीं", // REVIEW
      pay: "हर महीने का वेतन", // REVIEW
      fee: "फ़ीस", // REVIEW
      invented: "काल्पनिक उदाहरण", // REVIEW
      told: "इस काल्पनिक उदाहरण में ऑफ़र कहता है: 2,200 SAR हर महीने और कोई फ़ीस नहीं। अनुबंध कहता है: 1,600 SAR हर महीने और 65,000 INR की फ़ीस।", // REVIEW
    },
  },
  invented: "काल्पनिक उदाहरण। कोई असली व्यक्ति, कंपनी या अनुबंध नहीं।",
  loading: "लोड हो रहा है…",
  loadError: "कुछ गड़बड़ हुई। वापस जाकर फिर कोशिश करें।",
  notAdvice: "SameDeal दो दस्तावेज़ों के बीच का अंतर दिखाता है। यह कानूनी सलाह नहीं है।",

  upload: {
    title: "क्या यह वही नौकरी है जिसका वादा किया गया था?",
    intro: "नौकरी का वादा और अनुबंध जोड़ें। हम दिखाते हैं कि क्या बदला, हर दस्तावेज़ के शब्दों के साथ।",
    promiseTitle: "1. वादा",
    promiseHelp: "WhatsApp संदेश, पोस्टर या लिखा हुआ नोट, हिंदी या अंग्रेज़ी में।",
    pasteText: "टेक्स्ट चिपकाएँ",
    addImage: "तस्वीर जोड़ें",
    promiseTextLabel: "वादे का टेक्स्ट",
    promiseImageLabel: "वादे की तस्वीर",
    contractTitle: "2. अनुबंध",
    contractHelp: "फ़ोटो या PDF। अरबी में भी चलेगा।",
    contractLabel: "अनुबंध की फ़ोटो या PDF",
    submit: "तुलना करें",
    reading: "आपके दस्तावेज़ पढ़े जा रहे हैं। इसमें एक मिनट लग सकता है।", // REVIEW
    emptyPromise: "जो वादा किया गया था, उसे लिखें या चिपकाएँ।",
    notConnectedNotice:
      "SameDeal की यह कॉपी दस्तावेज़ पढ़ने वाली सेवा से जुड़ी नहीं है। सिर्फ़ काल्पनिक उदाहरण चलता है।", // REVIEW
    notConnected:
      "आपके अपने दस्तावेज़ पढ़ने की सुविधा अभी जुड़ी नहीं है। कुछ भी पढ़ा या भेजा नहीं गया। आप काल्पनिक उदाहरण देख सकते हैं।",
    tryExample: "उदाहरण देखें",
    exampleWorker: "मज़दूर",
    examplePromise: "वादा (WhatsApp संदेश)",
    exampleContract: "अनुबंध (अरबी)",
    exampleSubmit: "इन दोनों की तुलना करें",
    exampleClear: "अपने दस्तावेज़ इस्तेमाल करें",
  },

  problems: {
    unreachable:
      "जाँच सेवा तक नहीं पहुँच सके। हो सकता है वह बंद हो, या इस वेबसाइट को अनुमति न देती हो। कुछ नहीं दिखाया गया।", // REVIEW
    unknown:
      "जाँच सेवा ने अनुरोध ऐसी वजह से नहीं माना जो यह ऐप नहीं जानता। कुछ नहीं दिखाया गया। फिर कोशिश करें। बार-बार हो तो सेवा चलाने वाले को बताएँ।", // REVIEW
    badReply: "सेवा ने ऐसा जवाब भेजा जो यह ऐप समझ नहीं सका। कुछ नहीं दिखाया गया।", // REVIEW

    invalid_request_length:
      "फ़ाइलें पूरी नहीं पहुँचीं। कुछ भी पढ़ा नहीं गया। इंटरनेट जाँचें और फिर कोशिश करें।", // REVIEW
    invalid_multipart:
      "दस्तावेज़ ऐसे रूप में भेजे गए जिसे सेवा पढ़ नहीं सकी। कुछ भी पढ़ा नहीं गया। फिर कोशिश करें। बार-बार हो तो सेवा चलाने वाले को बताएँ।", // REVIEW
    empty_request: "कुछ भी भेजा नहीं गया। वादा और अनुबंध जोड़ें, फिर कोशिश करें।", // REVIEW
    missing_contract_file: "अनुबंध नहीं जुड़ा है। अनुबंध की फ़ोटो या PDF जोड़ें, फिर कोशिश करें।", // REVIEW
    exactly_one_promise_required:
      "वादा सिर्फ़ एक ही भेजें: या तो लिखा हुआ पाठ चिपकाएँ, या एक तस्वीर जोड़ें, दोनों नहीं।", // REVIEW
    empty_file: "कोई फ़ाइल खाली है। फ़ाइल फिर से चुनें, या नई फ़ोटो लें।", // REVIEW
    empty_promise_text: "वादे का पाठ खाली है। जो वादा किया गया था, उसे लिखें या चिपकाएँ।", // REVIEW
    invalid_promise_text:
      "वादे का पाठ पढ़ा नहीं जा सका। उसे फिर से चिपकाएँ, या उसकी तस्वीर जोड़ें।", // REVIEW
    origin_refused: "जाँच सेवा इस वेबसाइट को अनुमति नहीं देती। जो इसे चलाता है, उससे यह पता जोड़ने को कहें।", // REVIEW
    cors_preflight_refused:
      "जाँच सेवा ने इस वेबसाइट का अनुरोध भेजे जाने से पहले ही मना कर दिया। जो इसे चलाता है, उससे यह पता जोड़ने को कहें।", // REVIEW
    not_found: "यह ऐप जाँच सेवा को ग़लत पते पर ढूँढ रहा है। जो इसे चलाता है, उसे बताएँ।", // REVIEW
    payload_too_large:
      "सभी फ़ाइलें मिलाकर बहुत बड़ी हैं। हर फ़ाइल ज़्यादा से ज़्यादा 10 MB की हो सकती है। छोटी फ़ाइलें इस्तेमाल करें।", // REVIEW
    file_too_large: "कोई फ़ाइल बहुत बड़ी है। हर फ़ाइल ज़्यादा से ज़्यादा 10 MB की हो सकती है।", // REVIEW
    image_size_limit:
      "कोई तस्वीर या PDF का पेज आकार में बहुत बड़ा है (20 मेगापिक्सल से ज़्यादा)। छोटे आकार की फ़ोटो लें और फिर कोशिश करें।", // REVIEW
    unsupported_media_type:
      "सेवा ने फ़ाइलें जिस तरह भेजी गईं, उसे नहीं माना। जो इसे चलाता है, उसे बताएँ।", // REVIEW
    unsupported_file_type:
      "इस तरह की फ़ाइल नहीं चलती। वादे के लिए PNG या JPG तस्वीर (चलती हुई नहीं), और अनुबंध के लिए PNG, JPG या PDF इस्तेमाल करें।", // REVIEW
    invalid_image:
      "कोई तस्वीर खुल नहीं सकी। हो सकता है वह ख़राब हो। फ़ोटो फिर से लें, या उसे PNG या JPG में फिर से सहेजें।", // REVIEW
    invalid_pdf:
      "अनुबंध का PDF खुल नहीं सका। वह ख़राब, खाली या पासवर्ड से बंद हो सकता है। दूसरा PDF इस्तेमाल करें, या अनुबंध की फ़ोटो जोड़ें।", // REVIEW
    too_many_pages: "अनुबंध के PDF में बहुत ज़्यादा पेज हैं। ज़्यादा से ज़्यादा 4 पेज हो सकते हैं।", // REVIEW
    needs_retake:
      "फ़ोटो साफ़ नहीं है, इसलिए पढ़ी नहीं जा सकी। फ़ोटो फिर से लें, थोड़ा पास से और अच्छी रोशनी में।", // REVIEW
    rate_limited: "इस कनेक्शन से बहुत ज़्यादा जाँच हुई हैं। कुछ मिनट रुककर फिर कोशिश करें।", // REVIEW
    daily_limit_reached: "जाँच सेवा की आज की सीमा पूरी हो गई है। कल फिर कोशिश करें।", // REVIEW
    reader_failed: "सेवा दस्तावेज़ नहीं पढ़ सकी। फिर कोशिश करें, या ज़्यादा साफ़ फ़ोटो इस्तेमाल करें।", // REVIEW
    reader_not_connected: "जाँच सेवा चल रही है, पर अभी दस्तावेज़ नहीं पढ़ सकती। कुछ भी पढ़ा नहीं गया।", // REVIEW
    service_busy: "जाँच सेवा अभी व्यस्त है। एक मिनट रुककर फिर कोशिश करें।", // REVIEW
    timeout: "जाँच में बहुत देर लगी और उसे रोक दिया गया। फिर कोशिश करें।", // REVIEW

    retakeDocument: {
      promise: "वादा",
      contract: "अनुबंध",
    },
    retakeItem: (documentLabel, page, reason) => `${documentLabel}, पेज ${page}: ${reason}`, // REVIEW
    details: (status, code) =>
      `सेवा चलाने वाले के लिए: ${[status === null ? null : `HTTP ${status}`, code].filter(Boolean).join(", ")}`, // REVIEW
  },

  progress: {
    title: "दोनों दस्तावेज़ दो बार पढ़े जा रहे हैं",
    intro: "दोनों बार अलग-अलग पढ़ा जाता है। जहाँ नतीजे मेल नहीं खाते, हम अंदाज़ा नहीं लगाते।",
    readingA: "पहली बार: सीधे मूल भाषा से",
    readingB: "दूसरी बार: अंग्रेज़ी अनुवाद से",
    states: { waiting: "इंतज़ार में", reading: "पढ़ रहे हैं…", done: "पूरा हुआ" },
    seeResult: "देखें क्या बदला",
  },

  result: {
    title: "क्या बदला",
    promised: "वादा",
    contract: "अनुबंध",
    notStated: "इस दस्तावेज़ में नहीं लिखा",
    notRecorded: "दर्ज नहीं", // REVIEW
    nothingFound: "कुछ नहीं मिला",
    readingsDiffer: (a, b) => `पहली बार: ${a}। दूसरी बार: ${b}।`,
    clearerPhoto: "इस हिस्से की साफ़ फ़ोटो माँगें।",
    unreadableSide: "यह हिस्सा पढ़ा नहीं जा सका।", // REVIEW
    disagreeSide: "दोनों बार के नतीजे मेल नहीं खाए।", // REVIEW
    notSavedSide: "इस हिस्से की जाँच नहीं हो सकी। सहेजे गए मामलों में वजह नहीं रखी जाती।", // REVIEW
    page: (n) => `पेज ${n}`,
    status: { changed: "बदला", missing: "गायब", cannot_verify: "पुष्टि नहीं", same: "वही" },
    kind: {
      worse: "बदला: वादे से बुरा", // REVIEW
      better: "बदला: वादे से बेहतर", // REVIEW
      undetermined: "अलग है, पर कौन बेहतर है साफ़ नहीं", // REVIEW
      same: "वही",
      rounding: "मुद्रा बदलने के गोल-अंतर के भीतर वही", // REVIEW
      disagree: "पुष्टि नहीं: दोनों बार के नतीजे अलग थे", // REVIEW
      unreadable: "पुष्टि नहीं: लिखावट पढ़ी नहीं जा सकी", // REVIEW
      uncomparable: "पुष्टि नहीं: तुलना नहीं हो सकती", // REVIEW
      notSaved: "पुष्टि नहीं", // REVIEW
      omitted: "गायब: अनुबंध में नहीं है", // REVIEW
      neither: "गायब: किसी दस्तावेज़ में नहीं है", // REVIEW
      contractOnly: "वादे में नहीं: सिर्फ़ अनुबंध में है", // REVIEW
    },
    explain: {
      worse: "अनुबंध मज़दूर के लिए वादे से बुरा है।", // REVIEW
      better: "अनुबंध मज़दूर के लिए वादे से बेहतर है।", // REVIEW
      undetermined: "दोनों अलग हैं। हम नहीं बता सकते कि मज़दूर के लिए कौन बेहतर है।", // REVIEW
      same: "वादा और अनुबंध एक ही बात कहते हैं।", // REVIEW
      rounding: "मुद्रा बदलने के अंतर को छोड़कर वादा और अनुबंध एक ही बात कहते हैं।", // REVIEW
      disagree: "हमने इस हिस्से को दो बार पढ़ा और नतीजे मेल नहीं खाए, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      unreadable: "यह हिस्सा दस्तावेज़ से पढ़ा नहीं जा सका, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      uncomparable:
        "दोनों दस्तावेज़ पढ़े गए, पर जैसा लिखा है उसमें दोनों मान की तुलना नहीं हो सकती, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      notSaved: "इस हिस्से की जाँच नहीं हो सकी, इसलिए हम अंदाज़ा नहीं लगाते।", // REVIEW
      omitted: "इसका वादा किया गया था। अनुबंध में यह नहीं लिखा।", // REVIEW
      neither: "किसी भी दस्तावेज़ में यह नहीं लिखा।", // REVIEW
      contractOnly: "अनुबंध में यह लिखा है। वादे में नहीं था।", // REVIEW
    },
    rounding: (percent, date, allowance) =>
      `अनुबंध में रकम वादे से ${percent} है, ${date} की विनिमय दर पर। ${allowance} तक का अंतर मुद्रा बदलने का गोल-अंतर माना जाता है, बदलाव नहीं।`, // REVIEW
    startOver: "दूसरे दस्तावेज़ जाँचें",
  },

  warning: {
    title: "चेतावनी का संकेत",
    notProof: "यह जाँचने लायक संकेत है। यह सबूत नहीं है।", // REVIEW
    ilo: "ILO का जबरन मज़दूरी का संकेतक (2025 संस्करण)", // REVIEW
    source: "स्रोत",
    quoteLabel: "ILO के पाठ से", // REVIEW
    page: (n) => `पेज ${n}`, // REVIEW
    indicator: {
      deception: {
        name: "धोखा", // REVIEW
        text: "जो वादा किया गया था, वह लिखे हुए से अलग है।", // REVIEW
      },
      retention_of_identity_documents: {
        name: "पहचान के दस्तावेज़ रोक लेना", // REVIEW
        text: "अनुबंध कंपनी को मज़दूर का पासपोर्ट या पहचान के कागज़ रखने देता है।", // REVIEW
      },
      withholding_of_wages: {
        name: "वेतन रोकना", // REVIEW
        text: "वेतन रोका जाता है या पूरा नहीं दिया जाता।", // REVIEW
      },
      debt_bondage: {
        name: "कर्ज़ में बँधुआपन", // REVIEW
        text: "मज़दूर को भर्ती की फ़ीस या उससे जुड़े खर्च देने पड़ते हैं।", // REVIEW
      },
      excessive_overtime: {
        name: "बहुत ज़्यादा ओवरटाइम", // REVIEW
        text: "काम के घंटे वादे से ज़्यादा हैं।", // REVIEW
      },
    },
  },

  nextSteps: {
    title: "आप आगे क्या कर सकते हैं", // REVIEW
    intro:
      "दस्तावेज़ पर दस्तख़त करने या यात्रा करने से पहले, एजेंट या कंपनी से हर बदले हुए या गायब हिस्से को समझाने और लिखित में जवाब देने को कहें। दोनों दस्तावेज़ों की एक कॉपी अपने पास रखें।", // REVIEW
    contactsTitle: "विदेश में काम करने वालों के लिए भारत सरकार के आधिकारिक संपर्क", // REVIEW
    checked:
      "जानकारी 18 दिसंबर 2026 को विदेश मंत्रालय के पन्नों से ली गई है। भरोसा करने से पहले उसे जाँच लें।", // REVIEW
    helpline: {
      name: "विदेश में भारतीय कामगारों की हेल्पलाइन (विदेश मंत्रालय)", // REVIEW
      text: "भारत से मुफ़्त, किसी भी समय, हिंदी और 10 अन्य भाषाओं में।", // REVIEW
      overseas: "विदेश से (कॉल का खर्च आपका):", // REVIEW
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
    recruitment_fees_paid_by: "भर्ती की फ़ीस कौन देगा",
    passport_kept_by_employer: "पासपोर्ट मालिक रखेगा",
    deductions_permitted: "वेतन से कटौती",
  },

  values: {
    employer: "कंपनी",
    worker: "मज़दूर",
    shared: "मज़दूर और कंपनी दोनों", // REVIEW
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
    title: "सहायता समूह के मामले",
    intro: "सहायता समूह के कर्मचारियों के लिए। अभी साइन-इन नहीं है, इसलिए सिर्फ़ काल्पनिक मामले दिखाए गए हैं।",
    empty: "अभी कोई मामला नहीं।",
    opened: "खोला गया",
    changes: (n) => `${n} बदलाव`,
    warnings: (n) => `${n} चेतावनी संकेत`,
    status: { new: "नया", in_review: "जाँच में" },
    back: "सभी मामले",
    notFound: "मामला नहीं मिला।",
    caseTitle: (id) => `मामला ${id}`,
    recruiterTitle: "भर्ती एजेंट का इतिहास (निजी)",
    recruiterPrivate: "सिर्फ़ सहायता समूह के लिए। साझा या प्रकाशित न करें। मेल खाना गलती का सबूत नहीं है।",
    recruiter: "भर्ती एजेंट",
    otherCases: (n) => (n === 1 ? "1 और मामले में यही एजेंट है।" : `${n} और मामलों में यही एजेंट है।`),
    changedIn: "बदला",
    savedNote: "सहेजे गए मामलों में सिर्फ़ कुछ जानकारी रखी जाती है। दस्तावेज़ों के उद्धरण और कुछ मान नहीं रखे जाते।", // REVIEW
  },
};

export const COPY: Record<Lang, Copy> = { en, hi };

/** Each language named in itself, for the language switch. */
export const LANGUAGE_NAMES: Record<Lang, string> = { en: "English", hi: "हिन्दी" };
