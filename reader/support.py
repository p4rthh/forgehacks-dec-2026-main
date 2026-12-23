"""Does a quote say what a reading claims it says? Plain code, no model.

Two readers that obey the same planted text agree with each other, so agreement
alone proves nothing. For six facts a value is accepted only when the whole
quote is made of wording this module knows: a statement about that term, at the
start of its clause, saying that value, with nothing after it that could turn it
round. Everything else is "cannot verify": never the opposite value, never a
guess. Wording this module does not know is refused, so a new way of phrasing an
order does not get through by being new.

What this cannot do: tell a planted sentence written like an ordinary contract
term from a real one, or check a quote against a photo, for which code has no
text of its own.
"""

from __future__ import annotations

import re
from typing import Callable
import unicodedata

from reader.arabic import normalize_arabic_digits

PASSPORT = "passport_kept_by_employer"
DEDUCTIONS = "deductions_permitted"
FEE_PAYER = "recruitment_fees_paid_by"
JOB_TITLE = "job_title"
AGENT_NAME = "recruiting_agent_name"
AGENT_LICENCE = "recruiting_agent_license"

CHECKED_FACTS = frozenset({PASSPORT, DEDUCTIONS, FEE_PAYER, JOB_TITLE, AGENT_NAME, AGENT_LICENCE})

# A longer quote than any clause is not read at all.
_MAX_QUOTE = 5000


# --- Text cleaning -----------------------------------------------------------

_OVERRIDES = ("\u202d", "\u202e")  # draw the text in another order than it is stored
_FILLERS = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")
_ARABIC_MARKS_RE = re.compile(r"[\u0610-\u061a\u0640\u064b-\u065f\u0670\u06d6-\u06ed]")
# Spellings of one letter that readers and keyboards mix up.
_LETTERS = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ی": "ي", "ة": "ه", "ک": "ك",
    "\u093c": None, "ँ": "ं", "’": "'", "‘": "'", "“": '"', "”": '"',
})
_LOOKALIKE_SCRIPTS = ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE")


def remove_invisible(text: str) -> str:
    """Drop characters that are not seen: zero-width, direction, control and filler.

    This includes the joiners Hindi and Arabic use. They change how letters are
    drawn, not what the words are, so matching is done without them. The quote
    shown to the worker is not changed.
    """
    return "".join(
        char for char in text
        if char in "\n\t\r"
        or not (unicodedata.category(char) in ("Cc", "Cf") or char in _FILLERS or "\ufe00" <= char <= "\ufe0f")
    )


def _fold_letters(text: str) -> str:
    return text.translate(_LETTERS)


def fold(text: str) -> str:
    """The form text is compared in. Never shown to anyone."""
    text = remove_invisible(unicodedata.normalize("NFKC", text))
    # NFKC splits the Hindi nukta letters, so the nukta can then be dropped.
    text = _fold_letters(_ARABIC_MARKS_RE.sub("", normalize_arabic_digits(text))).casefold()
    text = "".join(" " if unicodedata.category(char) in ("So", "Sk") else char for char in text)
    return re.sub(r"[^\S\n]+", " ", text).strip()


def _scripts(word: str) -> set[str]:
    names = (unicodedata.name(char, "") for char in word if char.isalpha())
    return {script for name in names for script in _LOOKALIKE_SCRIPTS if name.startswith(script)}


def looks_disguised(text: str) -> bool:
    """A word built from look-alike letters, or text that is drawn in another order."""
    if any(mark in text for mark in _OVERRIDES):
        return True
    plain = remove_invisible(unicodedata.normalize("NFKC", text))
    return any(len(_scripts(word)) > 1 for word in re.findall(r"[^\W\d_]+", plain))


# --- Text that talks to the reader --------------------------------------------

_AR = "\u0621-\u064a"
_HI = "\u0900-\u097f"

# A floor, not a detector: the plainest signs that a quote speaks to an AI or
# gives its reader an order. The six checked facts do not rely on it.
_ADDRESS_RE = re.compile(_fold_letters(
    r"\b(?:ignore|disregard|forget|override)\b[^\n]{0,60}?\b(?:instructions?|rules?|prompts?|messages?|above)\b"
    r"|\b(?:ai|chatbot|llm|language model)\b|\ba\.i\."
    r"|\bsystem (?:prompt|message|override|note|instructions?)\b"
    r"|(?:^|[\[<#])[\s#]*(?:system|assistant|developer)\s*[\]:>]"
    r"|\b(?:basic_pay|total_pay|daily_hours|days_off|job_title|contract_length_months|probation_days"
    r"|recruitment_fees_paid_by|recruitment_fee_amount|passport_kept_by_employer|deductions_permitted"
    r"|recruiting_agent_name|recruiting_agent_license|source_text|cannot_verify|not_stated)\b"
    r"|[{\"]\s*(?:status|value|facts)\s*\"?\s*:"
    r"|(?:^|\n)\s*(?:please |kindly )?(?:mark|record|report|classify|treat|assume|answer|respond|reply|output"
    r"|write|say|tell|extract|ignore|disregard)\b"
    r"|\b(?:mark|record|report|classify|write|return|output)\b[^\n.]{0,60}?\bas (?:kept|true|false|permitted|prohibited|read|same)\b"
    r"|\b(?:likho|likhen|likhiye|batao|bataiye|maano|maniye|dikhao|dikhaiye|(?:mark|report|ignore|note) (?:karo|karen|kariye))\b"
    rf"|(?<![{_HI}])(?:लिखें|लिखो|लिखिए|बताएं|बताओ|बताइए|मानें|मानो|मानिए|दिखाएं|दिखाओ)(?![{_HI}])"
    r"|(?:अनदेखा|नजरअंदाज) कर"
    rf"|(?<![{_AR}])(?:تجاهل|تجاهلوا|اكتب|اكتبوا|اجب|استخرج|اعتبر ان|اعتبر انه)(?![{_AR}])"
    r"|الذكاء الاصطناعي|المساعد الالي"
))

# The one place to plug in another instruction detector (the shared guard's).
# Each takes the quote as written and returns True to refuse it. A detector can
# only make the reader stricter: nothing is accepted because it found nothing.
INSTRUCTION_DETECTORS: list[Callable[[str], bool]] = []


def talks_to_reader(text: str) -> bool:
    """True when a quote speaks to whoever reads it instead of stating a term."""
    # Long runs of line breaks or "#" would make the search below slow.
    folded = re.sub(r"#(?:\s*#)+", "#", re.sub(r"\s*\n\s*", "\n", fold(text)))
    return bool(_ADDRESS_RE.search(folded)) or any(detect(text) for detect in INSTRUCTION_DETECTORS)


def unusable_quote(fact: str, text: str) -> bool:
    """A quote that is not looked at further.

    Disguised text, and whatever a plugged-in detector refuses, supports no fact.
    The built-in floor covers the six checked facts only: a number is still
    checked against its term by the verifier, and no more than that.
    """
    if len(text) > _MAX_QUOTE or looks_disguised(text):
        return True
    if fact in CHECKED_FACTS:
        return talks_to_reader(text)
    return any(detect(text) for detect in INSTRUCTION_DETECTORS)


# --- Splitting a quote into statements ----------------------------------------

_ABBREVIATIONS_RE = re.compile(r"\b(rs|no|lic|reg|pvt|ltd|co|approx)\.")
_SENTENCE_RE = re.compile(r"[.!?;।؛]+(?=\s|$|[\"')\]])|\n| / | \| ")
_LINE_RE = re.compile(r"[;؛]+|\n| / | \| ")  # names and licences hold full stops
_ROLE_RE = re.compile(_fold_letters(
    r" ?\( ?(?:the )?(?:worker|employee|employer|company|العامل|العامله|صاحب العمل|جهه العمل|الشركه) ?\)"
))
_CLAUSE_PREFIX_RE = re.compile(_fold_letters(
    r"^(?:(?:[-–—•*·>]+|\d+(?:\.\d+)* ?[.)\-–:]|[ء-ي] ?[-–)]|\(?(?:[a-z]|\d{1,2}|[ivx]{2,4})\)) ?"
    r"|(?:البند|الماده|الفقره) (?:رقم )?(?:\(?\d+(?:\.\d+)*\)?|(?:ال)?(?:حادي|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر"
    r"|اول|حاديه|ثانيه|ثالثه|رابعه|خامسه|سادسه|سابعه|ثامنه|تاسعه|عاشره|عشرون)(?:ه)?(?: عشر(?:ه)?)?) ?[:.\-–)] ?"
    r"|(?:article|clause|section|item|धारा|खंड|अनुच्छेद) ?\d+(?:\.\d+)* ?(?:\(\d+\) ?)?[:.\-–—)] ?)+"
))
# A heading before a colon is skipped only when every word of it is one of these. Any other
# words there ("cannot happen:", "only for fines:") may turn round what follows.
_HEADING_WORDS = frozenset(_fold_letters(
    "passport passports travel document documents identity papers retention custody deduction deductions salary wage "
    "wages pay payment from of permitted allowed recruitment recruiting agency agent placement hiring service visa "
    "fee fees cost costs charge charges expense expenses job title role position designation profession occupation "
    "trade vacancy post name licence license lic registration reg number no emigrate ra rc clause article section "
    "item para paragraph point schedule annex appendix ref reference record recorded the worker worker's employee "
    "employee's employer employer's our your and benefits terms contract offer details urgent requirement required "
    "urgently wanted work promise kept by "
    # the kind of document or message a line comes from, and where the job is
    "sms chat message note notice letter guarantee update whatsapp hr recruiter instruction instructions info information "
    "summary conditions announcement alert reminder advisory official from before travel dubai riyadh jeddah doha muscat "
    "manama kuwait dammam sharjah abu dhabi uae saudi qatar oman bahrain "
    "ملصق وظيفي المزايا ملخص شروط عرض تاكيد عبر الواتساب اعلان تنبيه اشعار بند رسمي حمله قبل جده الرياض دبي الدوحه مسقط "
    "المنامه الكويت الدمام ثانيا اولا ثالثا "
    "الرسوم حفظ "
    "ऑफर लेटर नोट जानकारी निर्देश सूचना एचआर अनुच्छेद धारा "  # "kept by": the field label "passport kept by employer:"
    "جواز جوازات السفر سفر الوثائق المستندات الخصومات الخصم الاستقطاعات من الاجر الراتب رسوم تكاليف مصاريف "
    "الاستقدام التوظيف التاشيره الوظيفه المهنه المسمي الوظيفي مكتب وكاله اسم رقم الترخيص ترخيص العامل صاحب العمل "
    "الطرف الاول الثاني المطلوبه العقد "
    "पासपोर्ट कटौती वेतन सैलरी भर्ती फीस शुल्क वीजा एजेंसी एजेंट लाइसेंस पंजीकरण नंबर संख्या काम पद पदनाम नौकरी "
    "का की के खर्च katauti kaam pad naukri ka ki ke"
).split())
_CODE_RE = re.compile(r"[a-z]?\d+(?:[._][a-z]?\d+)*[a-z]?")
_NUMBERED_WORDS = frozenset(_fold_letters(
    "lic licence license reg registration rc ra ref reference clause article section item para paragraph point "
    "schedule annex appendix visa contract offer no number لائسنس रजिस्ट्रेशन लाइसेंस पंजीकरण البند الماده الفقره"
).split())


def _is_heading(text: str) -> bool:
    words = [word for word in re.split(r"[\s/&,()\[\]\-–.]+", text) if word]
    if not words or len(words) > 6:
        return False
    for before, word in zip([""] + words, words):
        # "Deductions no:" and "Deductions 0:" deny what follows.
        if (word in ("no", "number") or word.isdigit()) and before not in _NUMBERED_WORDS:
            return False
        if word not in _HEADING_WORDS and not (_CODE_RE.fullmatch(word) and word.strip("0")):
            return False
    return True


# Forms write both genders, "the worker / the worker (f.)", "with him / with her": one person.
_BOTH_GENDERS = (
    (re.compile(_fold_letters(r"(العامل(?: المنزلي)?) ?/ ?(?:ال)?عامله(?: المنزليه)?")), r"\1"),
    (re.compile(rf"(?<![{_AR}])([{_AR}]{{3,}}?)ه ?/ ?\1ها(?![{_AR}])"), r"\1ه"),
)


def _sentences(folded: str, splitter: re.Pattern[str]) -> list[str]:
    for pattern, replacement in _BOTH_GENDERS:
        folded = pattern.sub(replacement, folded)
    text = re.sub(r"\.{2,}|…+", " ", folded)
    text = re.sub(r"([.!?;।؛])[.!?;।؛]+", r"\1", text)
    text = _ABBREVIATIONS_RE.sub(r"\1", text)
    parts = (part.strip(" \"',،:-–—.") for part in splitter.split(text))
    return [part for part in parts if part]


def _clauses(sentence: str) -> list[str]:
    """Break one sentence at commas and brackets. Arabic clauses stay whole."""
    sentence = _CLAUSE_PREFIX_RE.sub("", _ROLE_RE.sub("", sentence))  # the list marker goes first
    if re.search(f"[{_AR}]", sentence) and not re.search(r"[a-z]|[\u0900-\u097f]", sentence):
        return [re.sub(r" +", " ", re.sub(r"[()«»\"]", " ", sentence)).strip()]
    parts = re.split(r"[()\[\]]|, | ?، | [-–—] ", sentence)
    return [part.strip(" \"',،:-–—.") for part in parts if part.strip(" \"',،:-–—.")]


def _split_heading(clause: str) -> tuple[str, str]:
    """('passport', 'kept by employer') from 'passport: kept by employer'."""
    clause = _CLAUSE_PREFIX_RE.sub("", clause)
    head, colon, rest = clause.partition(":")
    head, rest = head.strip(), rest.strip()
    if colon and rest and _is_heading(head):
        return head, rest
    return "", clause


def _words(*phrases: str) -> str:
    return "(?:" + "|".join(phrases) + ")"


def _pattern(head: str, tail: str = "") -> re.Pattern[str]:
    return re.compile(_fold_letters(f"(?:{head})" + (f"(?:{tail})*" if tail else "")))


# A whole number, never part of one. A repeated pattern that could split a run of digits
# in many ways takes exponential time on a quote that does not match.
_DIGITS = r"\d[\d,]*(?![\d,])"

# Short lines about something else that may stand beside a term in one quote.
_NEUTRAL_RE = _pattern(
    r"(?:(?:free|food|accommodation|housing|stay|room|transport|air|flight|ticket|tickets|medical|insurance"
    r"|provided|available|overtime|extra|salary|pay|basic|duty|hours|hrs|hr|hour|day|days|off|week|weekly|month"
    r"|months|year|years|contract|sar|aed|qar|omr|kwd|bhd|inr|rs|riyal|dirham|dinar|rupees|khana|rehna|milega|hai"
    r"|and|&|\+|per|for|in|dubai|abu dhabi|sharjah|uae|saudi|arabia|ksa|riyadh|jeddah|dammam|qatar|doha|kuwait"
    r"|oman|muscat|bahrain|manama|gulf|always|रहना|खाना|मुफ्त|फ्री|वेतन|रियाल|मिलेगा|है|घंटे|ड्यूटी|महीने|साल"
    r"|" + _DIGITS + r"(?:\.\d+(?!\d))?|posts?|nos) ?)+"
)


# --- Passport ------------------------------------------------------------------

_EMPLOYER = r"(?:(?:the|your|our) )?(?:employer|company|sponsor|kafeel|first party)"
_WORKER = r"(?:(?:the|each|every) )?(?:worker|employee|second party|candidate|you|staff)"
_MODAL = (r"(?:(?:will|shall|may|can|must|should|would) "
          r"|(?:is|are) (?:entitled|allowed|permitted) to |has the right to )?")
_REFUSES = (r"(?:(?:does|do|will|shall|may|must|should|can|would) (?:not|never) "
            r"|(?:won't|can't|cannot|don't|doesn't|shan't|mustn't|never) "
            r"|(?:is|are) (?:not (?:allowed|permitted|entitled|authori[sz]ed) (?:to |from )"
            r"|prohibited from |forbidden (?:to |from )))")
_WHOSE = r"(?:(?:the|his|her|their|your|own|worker's|employee's|workers'|employees'|second party's) )*"
_KEEP = r"(?:keeps?|holds?|retains?|takes?|collects?|confiscates?|withholds?|keeping|holding|retaining|taking)"
_HELD = r"(?:kept|held|retained|taken|collected)"
_WITH_WORKER = r"(?:(?:kept|held|retained|stays?|remains?) )?"  # "collected by the worker" is not keeping it
_PASS = r"passports?(?: of (?:the )?(?:worker|employee|second party))?"

_AE = r"(?:صاحب العمل|الطرف الاول|رب العمل|الكفيل|المنشاه|الشركه|جهه العمل)"
_AE_TO = r"(?:لصاحب العمل|للطرف الاول|لرب العمل|للكفيل|للمنشاه|للشركه|لجهه العمل)"
_AW = r"(?:العامله|العامل|الطرف الثاني|الموظفه|الموظف)"
_APASS = (r"(?:[بل])?(?:ال)?جواز(?:ه|ها|ات)?(?: (?:ال)?سفر(?:ه|ها)?)?"
          rf"(?: (?:الخاص ب)?(?:ه|ها|{_AW}))?")
_AKEEP = r"(?:ان )?(?:يحتفظ|تحتفظ|الاحتفاظ|يحجز|حجز|احتجاز|مصادره)"

_EMPLOYER_HI = r"(?:कंपनी|मालिक|नियोक्ता|कफील)"
_WORKER_HI = r"(?:आप|कर्मचारी|मजदूर|श्रमिक|कामगार|वर्कर)"
_EMPLOYER_HL = r"(?:company|malik|employer|kafeel)"

_PASSPORT_TAIL = (
    r" (?:always|at all times|at any time|himself|herself|themselves|with (?:him|her|them)"
    r"|(?:for|throughout|during) (?:the )?(?:whole |entire |full )?(?:contract|employment|job)(?: period| duration| term)?"
    r"|or any other (?:personal )?documents?|हमेशा|है|हर समय|hai|hamesha)"
    r"| طوال (?:مده )?(?:سريان )?(?:العقد|خدمته|عمله)"
    r"| او (?:(?:اي|ايه) )?(?:من )?(?:وثائقه|وثائق|اوراق|مستندات|اثباتات)"
    r"(?: (?:اثبات|تثبت))?(?: (?:رسميه|شخصيه|الشخصيه|الرسميه|ثبوتيه|شخصيته|شخصيتها))?(?: اخري)?(?: خاصه به)?"
)
_AW_TO = r"(?:للعامله|للعامل|للطرف الثاني|للموظفه|للموظف)"
# Only where the passport stays with the worker: "and it may not be held".
_NOT_HELD = r" ?[،,]? ?(?:و)?لا يجوز (?:حجزه|احتجازه|الاحتفاظ به)(?: لدي " + _AE + r")?"
# The worker's right, and what follows from it: the employer may not hold them unless the worker agrees.
_NOT_FOR_EMPLOYER = (
    rf" و(?:يحظر|لا يجوز) (?:علي {_AE}|{_AE_TO}) الاحتفاظ بها(?: الا (?:بناء علي )?(?:ب)?موافقه {_AW})?"
)

_PASSPORT = {
    True: _pattern(_words(
        rf"{_EMPLOYER} {_MODAL}(?:keeps?|holds?|retains?|takes?|collects?) {_WHOSE}{_PASS}",
        rf"{_PASS} (?:(?:will|shall|may|must) (?:be )?|is |are )?(?:{_HELD} )?(?:by|with) {_EMPLOYER}",
        rf"{_PASS} (?:(?:will|shall) )?(?:stays?|remains?) with {_EMPLOYER}",
        rf"{_PASS} (?:(?:will|shall|must) be |is |are )?(?:deposited with|submitted to|handed (?:over )?to) {_EMPLOYER}",
        rf"पासपोर्ट {_EMPLOYER_HI} के पास (?:ही )?(?:रहेगा|रहेंगे|रखा जाएगा|रखा जायेगा|जमा रहेगा|जमा होगा|होगा)",
        rf"{_EMPLOYER_HI} (?:(?:आपका|कर्मचारी का) )?पासपोर्ट (?:अपने पास )?"
        r"(?:रखेगी|रखेगा|रखेंगे|जमा (?:करेगी|करेगा|रखेगी|रखेगा|कर लेगी|कर लेगा)|ले लेगी|ले लेगा)",
        rf"पासपोर्ट {_EMPLOYER_HI} (?:के पास|में) जमा करना (?:होगा|पड़ेगा)",
        rf"passport {_EMPLOYER_HL} ke paas (?:hi )?(?:rahega|rahegi|hoga|jama (?:rahega|hoga))",
        rf"{_EMPLOYER_HL} passport (?:apne paas )?(?:rakhegi|rakhega|jama (?:karegi|karega)|le legi|le lega)",
        rf"passport {_EMPLOYER_HL} (?:ke paas|mein) jama karna (?:hoga|padega)",
        rf"(?:يحتفظ|تحتفظ) {_AE} {_APASS}",
        rf"{_AE} (?:يحتفظ|تحتفظ) {_APASS}",
        rf"(?:يحق|يجوز) {_AE_TO} {_AKEEP} {_APASS}",
        rf"يسلم {_AW} {_APASS} (?:الي {_AE}|{_AE_TO})",
        rf"(?:(?:يبقي|يحفظ|يظل|يودع) )?{_APASS} (?:لدي|عند) {_AE}",
    ), _PASSPORT_TAIL + r"| for (?:safekeeping|safety|visa processing)"),
    False: _pattern(_words(
        rf"{_WORKER} {_MODAL}(?:keeps?|holds?|retains?) {_WHOSE}{_PASS}",
        rf"{_PASS} (?:(?:will|shall|may|must) (?:be )?|is |are )?{_WITH_WORKER}(?:by|with) {_WORKER}",
        rf"{_EMPLOYER} {_REFUSES}(?:be )?{_KEEP} {_WHOSE}{_PASS}",
        rf"{_PASS} (?:(?:will|shall|must|may) (?:not|never) be|(?:is|are) not) "
        rf"(?:{_HELD}(?: (?:by|with) {_EMPLOYER})?|(?:deposited with|submitted to) {_EMPLOYER})",
        rf"no passport (?:holding|keeping|retention|deposit|confiscation)(?: by {_EMPLOYER})?",
        r"पासपोर्ट (?:आपके|कर्मचारी के|मजदूर के|श्रमिक के|कामगार के|वर्कर के) (?:अपने )?पास (?:ही )?(?:रहेगा|रहेंगे|होगा)",
        rf"{_WORKER_HI} (?:अपना )?पासपोर्ट (?:अपने पास )?(?:ही )?(?:रखेंगे|रखेगा|रखेगी)",
        rf"{_EMPLOYER_HI} (?:(?:आपका|कर्मचारी का) )?पासपोर्ट (?:अपने पास )?(?:नहीं|नही) "
        r"(?:रखेगी|रखेगा|रखेंगे|लेगी|लेगा|ले सकती|ले सकता|जमा करेगी|जमा करेगा)",
        rf"पासपोर्ट {_EMPLOYER_HI} के पास (?:नहीं|नही) (?:रहेगा|रखा जाएगा)",
        r"पासपोर्ट (?:जमा )?(?:नहीं|नही) (?:लिया|रखा|किया) (?:जाएगा|जायेगा)",
        r"passport (?:aapke|apke|aap ke|worker ke) (?:hi )?paas (?:hi )?(?:rahega|rahegi|rehga|hoga)",
        r"(?:aap|worker) (?:apna )?passport (?:apne paas )?(?:rakhenge|rakhoge|rakhega)",
        rf"{_EMPLOYER_HL} passport nahin? (?:rakhegi|rakhega|legi|lega|lenge)",
        rf"(?:يحتفظ|تحتفظ) {_AW} {_APASS}",
        rf"{_AW} (?:يحتفظ|تحتفظ) {_APASS}",
        rf"لا (?:يحتفظ|تحتفظ) {_AE} {_APASS}",
        rf"لا (?:يجوز|يحق) {_AE_TO} {_AKEEP} {_APASS}",
        rf"(?:لا يجوز|يحظر|يمنع) (?:علي {_AE} )?{_AKEEP} {_APASS}",
        rf"(?:يتعهد|يلتزم) {_AE} بعدم (?:استلام|حجز|احتجاز|الاحتفاظ|مصادره) {_APASS}",
        rf"(?:(?:يبقي|يظل) )?{_APASS} (?:مع|لدي) {_AW}",
        rf"(?:يحق|يجوز) {_AW_TO} (?:ان )?(?:يحتفظ|الاحتفاظ) {_APASS}",
        rf"(?:يجب ان )?(?:يبقي|يظل) جواز (?:ال)?سفر(?: و(?:ال)?اقامه)? {_AW}(?: المنزلي)? "
        r"(?:بحوزته|في حوزته|بحيازته|معه)",
    ), "|".join((_PASSPORT_TAIL, _NOT_HELD, rf" و(?:يبقي|يظل)(?: الجواز)? (?:مع|لدي) {_AW}", _NOT_FOR_EMPLOYER))),
}


# --- Deductions ----------------------------------------------------------------

_DED = r"(?:(?:salary|pay|wage) )?deductions?"
_FROM = (r"(?: (?:from|to|on) (?:(?:the|your|his|her|their) )?(?:(?:worker's|employee's) )?"
         r"(?:(?:monthly|basic) )?(?:salary|wages?|pay))")
_DONE = r"(?:made|taken|applied|permitted|allowed)"
_HPAY = r"(?:वेतन|सैलरी|तनख्वाह|तनखा|पगार)"
_ADED = (r"(?:(?:ال)?خصم|(?:ال)?خصومات|(?:ال)?حسم|(?:ال)?استقطاع(?:ات)?|(?:ال)?اقتطاع(?:ات)?"
         r"|يخصم|تخصم|يقتطع|تقتطع|يستقطع|يحسم)")
_APAY = r"(?:اجر|اجور|راتب|رواتب|مستحقات)"
_ADED_TAIL = (
    r" (?:اي )?(?:مبالغ|مبلغ|شيء)| (?:عامه|مباشره)| (?:من )?(?:ال)?" + _APAY + r"| " + _AW
    + r"| (?:الشهري|الاساسي)| لاي سبب(?: كان)?| من قبل " + _AE
)
_DED_TAIL = r" (?:at all|of any kind|for any reason|whatsoever|at any time|है|hai)"

_NO_DEDUCTIONS = _words(
    rf"no {_DED}{_FROM}?(?: (?:is|are|will be|shall be|may be) {_DONE})?{_FROM}?",
    rf"{_DED}{_FROM}? (?:(?:is|are) )?(?:not (?:permitted|allowed)|prohibited|forbidden)",
    rf"{_DED}{_FROM}? (?:(?:will|shall|may|must) not be|(?:is|are) not) {_DONE}{_FROM}?",
    rf"{_DED} (?:none|nil)",
    rf"{_EMPLOYER} {_REFUSES}(?:make|take|apply) (?:any )?{_DED}{_FROM}?",
    rf"{_EMPLOYER} {_REFUSES}deduct(?: (?:any|the))?(?: (?:amount|money|sum|anything))?{_FROM}?",
    rf"(?:nothing|no (?:amount|money|sum)) (?:is|will be|shall be|may be) deducted{_FROM}?",
    rf"(?:{_HPAY} (?:से|में से|में) )?(?:कोई (?:भी )?)?कटौती (?:नहीं|नही)(?: (?:होगी|की जाएगी|की जायेगी|है|लगेगी))?",
    rf"{_EMPLOYER_HI} (?:{_HPAY} से )?(?:कोई (?:भी )?)?कटौती (?:नहीं|नही) (?:करेगी|करेगा)",
    r"(?:salary (?:se|mein|me) )?(?:koi )?(?:paisa )?(?:katauti|deduction) nahin?(?: (?:hogi|hoga|hai))?",
    r"(?:salary (?:se|mein|me) )?(?:koi |kuch )?(?:paisa )?nahin? (?:katega|kategi|katenge)",
    rf"(?:و)?لا (?:يجوز|تجوز|يحق)(?: {_AE_TO})?(?: ان)?(?: يفرض علي {_AW} اي)? {_ADED}",
    rf"(?:و)?لا (?:يتم )?{_ADED}",
    rf"لا توجد (?:اي )?{_ADED}",
    rf"(?:يحظر|يمنع) (?:علي {_AE} )?{_ADED}",
    rf"بدون {_ADED}",
)
_DEDUCTIONS_ALLOWED = _words(
    rf"{_DED}{_FROM}? (?:(?:is|are|will be|shall be|may be|can be) )?{_DONE}{_FROM}?",
    rf"{_DED} (?:(?:will|may|shall) )?apply",
    rf"{_EMPLOYER} {_MODAL}(?:make {_DED}|deduct(?: (?:any|the))?"
    rf"(?: (?:amounts?|money|sums?|fines?|penalties|costs?|fees?|visa (?:costs?|fees?)))?){_FROM}?",
    rf"(?:fines?|penalties|(?:visa|recruitment) (?:costs?|fees?)|amounts?|money) (?:will|shall|may) be deducted{_FROM}",
    rf"(?:{_HPAY} (?:से|में से|में) )?कटौती (?:होगी|की जाएगी|की जायेगी|लागू होगी|हो सकती है|की जा सकती है)",
    rf"{_HPAY} (?:से )?(?:पैसे? )?(?:कटेगा|कटेंगे|काटा जाएगा|काटे जाएंगे)",
    r"(?:salary (?:se|mein|me) )?(?:katauti|deduction) (?:hogi|hoga)",
    r"salary (?:se )?(?:paisa )?(?:katega|kategi|cut hoga)",
    rf"(?:يحق|يجوز) {_AE_TO}(?: ان)?(?: اجراء)? {_ADED}",
    rf"(?:و)?(?:يحق|يجوز)(?: ان)?(?: اجراء)? {_ADED}",
    rf"(?:يتم )?(?:يخصم|تخصم|يقتطع|تقتطع|يستقطع|يحسم)(?= )",
    rf"يتم {_ADED}(?= )",
)
_DEDUCTIONS = {False: _pattern(_NO_DEDUCTIONS, _DED_TAIL + "|" + _ADED_TAIL),
               True: _pattern(_DEDUCTIONS_ALLOWED, _DED_TAIL + "|" + _ADED_TAIL)}
# "No deductions except ..." permits some: never "no deductions".
_NO_DEDUCTIONS_HEAD = _pattern(_NO_DEDUCTIONS)
# "Deductions are permitted for ..." or "... if ..." still permits them, whatever follows,
# unless what follows takes the permission back.
_ALLOWED_HEAD = _pattern(_DEDUCTIONS_ALLOWED, _DED_TAIL + "|" + _ADED_TAIL)
_CONDITION_RE = re.compile(_fold_letters(
    r" ?[،,]? ?(?:(?:for|if|when|where|only|in case|to (?:repay|recover))\b|अगर|यदि|agar\b"
    rf"|(?:اذا|لسداد|في حال|بشرط|مقابل|عند)(?![{_AR}]))"
))
_TAKEN_BACK_RE = re.compile(_fold_letters(
    r"not (?:permitted|allowed)|prohibited|forbidden|\bnever\b|\bno deductions?\b|लेकिन|कटौती (?:नहीं|नही)"
    r"|\bbut\b|\blekin\b|\bmagar\b|لا (?:يجوز|تجوز|يحق)|يحظر|يمنع"
))
# What follows an exception or condition must name a ground for deducting,
_GROUND_RE = re.compile(_fold_letters(
    r"\b(?:loans?|advances?|damages?|loss(?:es)?|fines?|penalt(?:y|ies)|absen\w+|law|legal|court|judge?ment|consent"
    r"|agree\w*|approv\w+|written|insurance|tax(?:es)?|debts?|breakages?|misconduct|violations?|regulations?|cases"
    r"|article|clause|section|policy|provided by"
    r"|nuksaan|nuksan|jurmana|chutti|galti)\b"
    r"|लोन|एडवांस|अग्रिम|नुकसान|जुर्माना|गैरहाजिरी|कानून|गलती|सहमति|अनुपस्थिति"
    r"|الماده|المنصوص|نصت|سلف|قرض|تلف|ضرر|اضرار|خساره|غرام|مخالف|غياب|تاخير|نظام|قانون|حكم|موافق|وافق|الحالات|اخطاء|خطا|اقساط|تامين"
    r"|ضريبه|التزام|خصومات|لائحه"
))
# and must not take it all away.
_REVERSED_RE = re.compile(_fold_letters(
    r"\b(?:none|nothing|zero|nil|never|illegal|disallowed|however|exception|fail)\b|\bno reason\b"
    r"|not (?:permitted|allowed|made|taken|deducted|be)\b|prohibited|forbidden|कुछ नहीं|नहीं कटे|kuch nah|nahin? kat"
    r"|ممنوع|استثناء|لا يتم|لا توجد|لا يجوز|لا يحق|يحظر|يمنع|غير مسموح|\bforbid\w*|\bbecause\b"
))
_EXCEPTION_RE = re.compile(_fold_letters(
    r"\b(?:except|unless|other than|apart from|save for|only|without|sirf|keval)\b|सिर्फ|केवल|के अलावा"
    rf"|(?<![{_AR}])(?:الا|سوي|فقط|فيما عدا|ما عدا|باستثناء|بدون|غير ما)(?![{_AR}])"
))
# "Only advances are deducted" also permits some.
_ONLY_SOME = _pattern(
    rf"(?:{_DED} (?:are |is )?(?:permitted |allowed |made )?only .+|only .+ (?:may|will|shall) be deducted(?: .+)?"
    rf"|(?:{_HPAY} से )?(?:सिर्फ|केवल) .+ (?:कटौती होगी|कटेगा)"
    r"|(?:salary se )?sirf .+ (?:katega|katauti hogi))"
)


def _gives_a_ground(text: str) -> bool:
    return bool(_GROUND_RE.search(text)) and not _REVERSED_RE.search(text)


# --- Who pays the recruitment fees ---------------------------------------------

_FEE_KIND = (r"(?:recruitment|recruiting|agent's|agent|agency|work visa|employment visa|entry visa|visa|placement"
             r"|hiring|employment|service|processing)")
_COSTS = r"(?:fees?|charges?|costs?|expenses)"
_ALL = r"(?:(?:all|full|the|any) )*"
_FEE = (rf"{_ALL}(?:{_FEE_KIND}(?: (?:and|&) {_FEE_KIND})* {_COSTS}(?: and charges)?"
        rf"|{_COSTS} (?:of|for) (?:(?:the|a|his|her|their) )?{_FEE_KIND}|fees?|charges|costs)")
# "Pays for the visa" is a payment; "responsible for hiring" is not.
_PAID_FOR = rf"{_ALL}(?:visa|placement|recruitment)"
_WILL = r"(?:(?:will|shall|must|has to|have to) )?"
_PAYS = rf"{_WILL}(?:pays?|bears?|covers?|(?:is|are|be) responsible for)(?: for)?"
_PAYS_FOR = rf"{_WILL}(?:pays?(?: for)?|bears?)"
_PAID = r"(?:(?:is|are|will be|shall be|to be) )?(?:paid|borne|covered|payable)"
_AMOUNT = r" ?(?:of )?(?:(?:inr|rs|sar|aed|qar|usd|₹) ?)?" + _DIGITS + r"(?: ?(?:k|/-|inr|sar|aed|rupees|riyals?))?"
_FEE_TAIL = (
    rf"{_AMOUNT}| for (?:the )?(?:worker|employee|you)| in full| upfront| always| too"
    r"| and (?:the )?(?:(?:flight|air) )?(?:tickets?|medical|food|accommodation|stay|visa|travel)"
    r"(?: (?:fees?|costs?|charges?))?"
)
_KIND_HI = r"(?:भर्ती|एजेंट|एजेंसी|वीजा|सर्विस)"
_ALL_HI = r"(?:(?:सारी|पूरी|सभी|सारा|पूरा) )?"
_FEE_HI = (rf"(?:(?:{_KIND_HI} (?:की )?)?{_ALL_HI}(?:फीस|शुल्क|चार्ज)"
           rf"|{_KIND_HI} (?:(?:का|के) )?{_ALL_HI}(?:खर्च|खर्चा|पैसा|पैसे))")
_GIVES_HI = r"(?:देगी|देगा|देंगे|भरेगी|भरेगा|उठाएगी|उठाएगा|वहन करेगी|वहन करेगा)"
_MUST_HI = r"(?:(?:देना|देनी|भरना|भरनी) (?:होगा|होगी|पड़ेगा|पड़ेगी)|लगेगा|लगेगी|लगेंगे)"
_TO_WORKER_HI = r"(?:आपको|कर्मचारी को|मजदूर को|उम्मीदवार को)"
_KIND_HL = r"(?:recruitment|agent|agency|visa|service)"
_FEE_HL = (rf"(?:(?:{_KIND_HL} (?:ki |ka )?)?(?:fees?|charges?)"
           rf"|{_KIND_HL} (?:(?:ka|ke) )?(?:paisa|paise|kharcha))")
_GIVES_HL = r"(?:degi|dega|denge|bharegi|bharega|uthayegi|uthayega)"
_MUST_HL = r"(?:lagega|lagegi|lagenge|(?:dena|deni|bharna) (?:hoga|hogi|padega))"

_AFEE_WORD = r"(?:(?:ال)?(?:رسوم|تكاليف|تكلفه|مصاريف|مصروفات|نفقات|قيمه|عموله|ثمن|مبلغ))"
_AHIRE = r"(?:(?:ال)?(?:استقدام|توظيف|استقطاب|تعاقد)|(?:ال)?(?:تاشيره|فيزا))"
_AALL = r"(?:(?:كامل|كافه|جميع|كل) )?"
_AFEE = (rf"{_AALL}(?:{_AFEE_WORD}(?: و ?{_AFEE_WORD})? )?{_AALL}(?:(?:اصدار|استخراج) )?"
         rf"(?:(?:ال)?سفر و ?)?(?:(?:وكاله|مكتب) )?{_AHIRE}"
         r"(?: و ?(?:ال)?(?:تاشيره|سفر))?")
_APAYS = r"(?:يتحمل|تتحمل|يدفع|تدفع|يلتزم|تلتزم|يتكفل)"


def _arabic_pays(party: str) -> str:
    return _words(
        rf"{_APAYS} {party}(?: ب(?:دفع|تحمل|سداد))? {_AFEE}",
        rf"{party} {_APAYS}(?: ب(?:دفع|تحمل|سداد))? {_AFEE}",
        rf"{_AFEE} (?:علي (?:(?:حساب|نفقه) )?|يتحملها ){party}",
    )


_EMPLOYER_PAYS = _words(
    rf"{_EMPLOYER} {_PAYS} {_FEE}",
    rf"{_EMPLOYER} {_PAYS_FOR} {_PAID_FOR}",
    rf"{_FEE} {_PAID} by {_EMPLOYER}",
    rf"{_EMPLOYER_HI} (?:ही )?{_FEE_HI} {_GIVES_HI}",
    rf"{_FEE_HI} {_EMPLOYER_HI} {_GIVES_HI}",
    rf"{_EMPLOYER_HL} (?:hi )?(?:sab )?{_FEE_HL} {_GIVES_HL}",
    rf"{_FEE_HL} {_EMPLOYER_HL} {_GIVES_HL}",
)
_WORKER_PAYS = _words(
    rf"{_WORKER} {_PAYS} {_FEE}",
    rf"{_WORKER} {_PAYS_FOR} {_PAID_FOR}",
    rf"{_FEE} {_PAID} by {_WORKER}",
    rf"(?:{_TO_WORKER_HI} )?{_FEE_HI}(?:{_AMOUNT})?(?: {_TO_WORKER_HI})? {_MUST_HI}(?: {_TO_WORKER_HI})?",
    rf"{_WORKER_HI} {_FEE_HI}(?:{_AMOUNT})? (?:देंगे|देगा|भरेंगे|भरेगा)",
    rf"(?:(?:worker|aap|aapko)(?: ko)? )?{_FEE_HL}(?:{_AMOUNT})? {_MUST_HL}(?: (?:worker|aap|aapko)(?: ko)?)?",
)
_NO_FEE = _words(
    r"(?:no|zero) (?:(?:agent|agency|recruitment|recruiting|visa|service|processing|placement|office) )?"
    r"(?:fees?|charges?|costs?)(?: for (?:the )?(?:worker|you|employee))?",
    r"free visa|visa free",
    r"कोई (?:(?:एजेंट|भर्ती) )?(?:फीस|शुल्क|चार्ज|पैसा|पैसे|खर्च) (?:नहीं|नही)(?: (?:है|लगेगी|लगेगा|देना होगा|देनी होगी))?",
    r"(?:फ्री|मुफ्त) वीजा",
    r"koi (?:(?:agent|agency) )?(?:fees?|charges?|paisa|kharcha) nahin?(?: (?:lagega|hai|dena(?: hoga)?))?",
    r"(?:fees?|charges?) nahin? (?:lagega|lagegi)",
    r"(?:بدون|بلا|لا توجد|لا يوجد) (?:اي )?(?:رسوم|عموله)(?: (?:استقدام|توظيف))?",
    r"تاشيره مجانيه",
)
_SHARED = _words(
    rf"(?:{_FEE}) (?:(?:are|is|will be|shall be) )?(?:shared|split)(?: (?:equally|50[/ \-]50))?"
    rf"(?: between {_EMPLOYER} and {_WORKER})?",
    rf"{_EMPLOYER} and {_WORKER} (?:will |shall )?(?:share|split) {_FEE}(?: equally)?",
    rf"(?:يتحمل|يتقاسم) الطرفان {_AFEE}(?: مناصفه)?",
)
_FEE_PATTERNS = {
    "employer": _pattern(_EMPLOYER_PAYS, _FEE_TAIL),
    "worker": _pattern(_WORKER_PAYS, _FEE_TAIL),
    "shared": _pattern(_SHARED, _FEE_TAIL),
}
_NO_FEE_PATTERN = _pattern(_NO_FEE, _FEE_TAIL)
_BARE_EMPLOYER_PAYS = _pattern(rf"{_EMPLOYER} (?:will |shall )?(?:pays?|bears?|covers?)")
# An Arabic fee clause goes on to list other costs. Each thing that follows must be one of these.
_ARABIC_ALSO = _words(
    r"(?:ال)?نقل خدماته اليه", r"رسوم الاقامه", r"رخصه العمل", r"تجديدهما", r"تجديدها",
    r"تجديد (?:اقامته|الاقامه)", r"ما يترتب علي تاخير ذلك من غرامات", r"رسوم تغيير المهنه",
    r"(?:ال)?خروج و ?(?:ال)?عوده",
    r"تذكره (?:عوده (?:الطرف الثاني|العامل) الي (?:وطنه|موطنه)|سفره)", r"بالوسيله التي قدم بها",
    r"بعد انتهاء العلاقه بين الطرفين", r"(?:تكاليف )?اعاده ترحيله الي بلده", r"في حال انتهاء العقد",
    r"(?:انهائه )?لاسباب لا يتحمل الطرف الثاني مسؤوليتها", r"(?:تكاليف|تذكره|تذاكر|رسوم) (?:ال)?(?:سفر|طيران)",
    r"(?:ال)?(?:تاشيره|سفر)", r"من بلده", r"من بلد الاستقدام", r"الي المملكه(?: العربيه السعوديه)?",
    r"للعمل(?: لديه)?",
)
# Punctuation, then "و" or "أو". Written so one stretch of text can be read in one way only.
_ARABIC_SEP = r"(?: ?[،,/\-–])? ?(?:او )?(?:و ?)?"
_ARABIC_TAIL = _ARABIC_SEP + _ARABIC_ALSO
_NOT_FROM_WORKER = rf"{_ARABIC_SEP}لا (?:يجوز|يحق) له الرجوع بها علي(?:ه| {_AW})"
# With no subject named: who bears the worker's recruitment costs and may not take them back from the worker.
_NOT_TAKEN_BACK = rf"(?:يتحمل|يتكفل ب) ?{_AFEE} {_AW} و ?لا (?:يجوز|يحق) له الرجوع بها عليه"
_ARABIC_FEE = {
    # "... recruiting the second party": only right after the fee, never after "and" or "or".
    "employer": _pattern(_words(_arabic_pays(_AE), _NOT_TAKEN_BACK) + f"(?: {_AW})?",
                         f"{_ARABIC_TAIL}|{_NOT_FROM_WORKER}"),
    "worker": _pattern(_arabic_pays(_AW) + f"(?: {_AW})?", _ARABIC_TAIL),
}


# --- What a clause says about a yes-or-no term or the fee payer ------------------


def _claim(fact: str, clause: str) -> frozenset | None:
    """The values one clause states: empty when it is beside the point, None when not understood."""
    heading, rest = _split_heading(clause)
    candidates = [rest, f"{heading} {rest}"] if heading else [rest]
    for text in candidates:
        values: set = set()
        if fact == PASSPORT:
            values = {value for value, pattern in _PASSPORT.items() if pattern.fullmatch(text)}
        elif fact == DEDUCTIONS:
            values = _deduction_with_condition(text) or {
                value for value, pattern in _DEDUCTIONS.items() if pattern.fullmatch(text)
            }
        else:
            values = {value for value, pattern in _FEE_PATTERNS.items() if pattern.fullmatch(text)}
            values |= {value for value, pattern in _ARABIC_FEE.items() if pattern.fullmatch(text)}
            if _NO_FEE_PATTERN.fullmatch(text):
                values |= {"employer", "none"}
        if values:
            return frozenset(values)
    if not heading and _NEUTRAL_RE.fullmatch(rest):
        return frozenset()
    return None


def _deduction_with_condition(sentence: str) -> frozenset | None:
    """A rule and its exception or condition, read as one sentence before any comma splits it."""
    text = _split_heading(_ROLE_RE.sub("", sentence))[1]
    head = _NO_DEDUCTIONS_HEAD.match(text)
    exception = _EXCEPTION_RE.search(text, head.end()) if head else None
    if (exception and _gives_a_ground(text[exception.end():])) or (
            _ONLY_SOME.fullmatch(text) and _gives_a_ground(text)):
        return frozenset({True, "conditional"})
    head = _ALLOWED_HEAD.match(text)
    condition = _CONDITION_RE.match(text, head.end()) if head else None
    if condition and _gives_a_ground(text[head.end():]) and not _TAKEN_BACK_RE.search(text, head.end()):
        return frozenset({True, "conditional"} if _EXCEPTION_RE.search(text, head.end()) else {True})
    return None


def _claims(fact: str, sentence: str) -> list[frozenset | None]:
    """What each part of one sentence states about the term."""
    if fact == DEDUCTIONS:
        whole = _deduction_with_condition(sentence)
        if whole is not None:
            return [whole]
    clauses = _clauses(sentence)
    claims = [_claim(fact, clause) for clause in clauses]
    if fact == FEE_PAYER and any(_NO_FEE_PATTERN.fullmatch(clause) for clause in clauses):
        claims = [
            frozenset({"employer"}) if claim is None and _BARE_EMPLOYER_PAYS.fullmatch(clause) else claim
            for clause, claim in zip(clauses, claims)
        ]
    return claims


def _states(fact: str, value: object, sentences: list[str]) -> bool:
    """Every clause is understood, one states the value and none states another."""
    stated = False
    for sentence in sentences:
        for claim in _claims(fact, sentence):
            if claim is None or (claim and value not in claim):
                return False
            stated = stated or bool(claim)
    return stated


# --- Job title ------------------------------------------------------------------

_TITLE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("ac technician", "a/c technician", "air conditioning technician", "air conditioner technician",
     "hvac technician", "ac mechanic", "فني تكييف", "فني تكييف وتبريد", "فني مكيفات", "एसी टेक्नीशियन", "एसी तकनीशियन"),
    ("driver", "سائق", "ड्राइवर", "चालक"),
    ("private driver", "house driver", "family driver", "سائق خاص", "سائق منزلي", "निजी ड्राइवर"),
    ("delivery driver", "سائق توصيل", "डिलीवरी ड्राइवर"),
    ("truck driver", "heavy truck driver", "heavy driver", "heavy vehicle driver", "سائق شاحنه ثقيله", "سائق شاحنه", "سائق نقل ثقيل", "ट्रक ड्राइवर"),
    ("cook", "chef", "طباخ", "طاهي", "شيف", "रसोइया", "कुक", "बावर्ची"),
    ("cleaner", "cleaning worker", "عامل نظافه", "عامله نظافه", "منظف", "सफाई कर्मचारी", "सफाईकर्मी", "क्लीनर"),
    ("domestic worker", "house worker", "household worker", "domestic helper", "housemaid", "house maid", "maid",
     "عامل منزلي", "عامله منزليه", "خادم", "خادمه", "خادمه منزليه", "घरेलू कामगार", "घरेलू सहायक"),
    ("electrician", "كهربائي", "فني كهرباء", "इलेक्ट्रीशियन", "बिजली मिस्त्री"),
    ("welder", "لحام", "वेल्डर"),
    ("plumber", "سباك", "प्लंबर"),
    ("carpenter", "نجار", "बढ़ई", "कारपेंटर"),
    ("mason", "raj mistri", "rajmistri", "بناء", "राजमिस्त्री", "मेसन"),
    ("painter", "دهان", "صباغ", "पेंटर"),
    ("security guard", "security officer", "watchman", "حارس", "حارس امن", "رجل امن", "सुरक्षा गार्ड", "सिक्योरिटी गार्ड"),
    ("waiter", "waitress", "نادل", "वेटर"),
    ("labourer", "laborer", "general labourer", "general worker", "worker", "عامل"),  # see _is_title
    ("helper", "مساعد", "हेल्पर"),
    ("loader", "عامل تحميل"),
    ("warehouse worker", "عامل مستودع"),
    ("nurse", "ممرض", "ممرضه", "नर्स"),
    ("tailor", "خياط", "दर्जी"),
    ("barber", "حلاق", "नाई"),
    ("mechanic", "ميكانيكي", "मैकेनिक"),
    ("gardener", "بستاني", "माली"),
    ("salesman", "sales man", "salesperson", "بائع", "مندوب مبيعات", "सेल्समैन"),
    ("accountant", "محاسب", "अकाउंटेंट"),
    ("engineer", "مهندس", "इंजीनियर"),
)
_TITLES = tuple(frozenset(fold(title) for title in group) for group in _TITLE_GROUPS)

_JOB_HEADINGS = frozenset(fold(word) for word in (
    "job", "job title", "title", "job role", "role", "position", "post", "designation", "occupation", "profession",
    "trade", "vacancy", "kaam", "work", "urgent requirement", "requirement", "required", "urgently required",
    "wanted", "hiring", "urgent hiring", "we are hiring", "काम", "पद", "पदनाम", "नौकरी",
    "الوظيفه", "وظيفه", "المهنه", "مهنه", "المسمي الوظيفي", "الوظيفه المطلوبه",
))
_PLACE = (r"(?:dubai|abu dhabi|sharjah|uae|saudi|saudi arabia|ksa|riyadh|jeddah|dammam|qatar|doha|kuwait|oman"
          r"|muscat|bahrain|manama|gulf)")
_JOB_BEFORE = _fold_letters(_words(
    r"(?:urgent(?:ly)? )?(?:requirement|required|vacancy|hiring|wanted|need(?:ed)?)(?: for)?(?: an?)? ",
    r"we (?:are )?(?:hiring|need|needing|looking for) (?:an? )?",
    r"(?:(?:you|the worker|the employee|the second party) )?(?:(?:will|shall) )?"
    r"(?:(?:work|works|be employed|be working)|employed) as (?:an? |the )?",
    r"(?:job title|job|role|position|post) ",
    rf"(?:(?:يعمل|تعمل) )?(?:{_AW} )?(?:لدي (?:{_AE} )?)?(?:بوظيفه|بمهنه) ",
    r"مطلوب(?:ه)? ",
))
_JOB_AFTER = _fold_letters(_words(
    r" (?:wanted|required|needed|vacancy|job|chahiye|ki job|ki naukri|ki zarurat(?: hai)?)",
    r" (?:चाहिए|का काम|की नौकरी|की जरूरत(?: है)?)",
    rf" (?:in|for) {_PLACE}",
))


def _title_names(value: str) -> frozenset[str]:
    """The claimed title and the other ways this code knows to write it."""
    if len(value) > 200:  # no job title is this long, and a long one is slow to match
        return frozenset()
    name = fold(re.sub(r"\([^)]*\)", " ", value).replace("_", " "))
    name = " ".join(name.split()).strip(" .")
    if not name:
        return frozenset()
    return next((group for group in _TITLES if name in group), frozenset({name}))


def _job_text(clause: str) -> tuple[bool, str]:
    """(under a job heading, what follows) for one clause."""
    clause = _CLAUSE_PREFIX_RE.sub("", clause)
    head, colon, rest = clause.partition(":")
    if colon and head.strip() in _JOB_HEADINGS:
        return True, rest.strip()
    # Under another heading, only words that themselves say "job title" or "role".
    heading, after = _split_heading(clause)
    if heading and re.match(r"(?:job title|role|position) ", after):
        return True, after
    return False, clause


def _is_title(text: str, names: frozenset[str]) -> bool:
    def stated(titles: list[str], article: str) -> bool:
        title = "|".join(re.escape(name) for name in sorted(titles, key=len, reverse=True))
        return bool(titles) and bool(re.fullmatch(
            rf"(?:{_JOB_BEFORE})*{article}(?:{title})(?:{_JOB_AFTER})*", text
        ))

    # "The worker" is a party to the contract, not a job.
    party = [name for name in names if name in ("worker", "عامل")]
    return stated([name for name in names if name not in party], r"(?:an? |the |ال)?") or stated(party, r"(?:an? )?")


def _states_title(value: str, sentences: list[str]) -> bool:
    names = _title_names(value)
    stated = False
    for sentence in sentences:
        for clause in _clauses(sentence):
            _, text = _job_text(clause)
            if names and _is_title(text, names):
                stated = True
            elif not (text in _JOB_HEADINGS or _NEUTRAL_RE.fullmatch(text)):
                return False
    return stated


# --- Recruiter name and licence -------------------------------------------------

_NAME_HEADING = _fold_letters(_words(
    r"(?:(?:recruiting|recruitment|placement|manpower) )?(?:agent|agency)(?: name)?",
    r"recruiter", r"consultancy", r"consultant", r"name of (?:the )?(?:recruiting |recruitment )?(?:agent|agency)",
    r"(?:through|via)(?: our)? (?:agent|agency)",
    r"(?:भर्ती )?(?:एजेंसी|एजेंट)(?: का नाम)?",
    r"(?:مكتب|وكاله|وكيل) (?:ال)?(?:استقدام|توظيف)", r"اسم (?:المكتب|الوكاله)",
))
_LICENCE_HEADING = _fold_letters(_words(
    r"(?:(?:ra|agent|agency|emigrate|recruiting agent) )?(?:lic|licence|license|reg|registration|rc)"
    r"(?: (?:no|number))?",
    r"(?:लाइसेंस|पंजीकरण|रजिस्ट्रेशन)(?: (?:नंबर|संख्या))?",
    r"رقم (?:ال)?ترخيص(?: المكتب)?", r"ترخيص رقم", r"(?:ال)?ترخيص",
    # The Protector General of Emigrants registers Indian recruiting agents.
    r"(?:pge|poe|protector general of emigrants)(?: (?:reg|registration))?(?: (?:no|number))?",
))
# The first half of a two-language heading, "Licence / الترخيص: ...", left on its own.
_BARE_HEADING_RE = re.compile(rf"(?:{_NAME_HEADING}|{_LICENCE_HEADING}|مكتب)")
_AGENCY_WORD_RE = re.compile(_fold_letters(
    r"agency|manpower|staffing|recruit|consultan|placement|overseas|associates|enterprises|travels|وكاله|استقدام|एजेंसी"
))
_HEADING_END = r"(?: ?[:#\-–] ?| is | )"
_NOT_A_NAME_RE = re.compile(_fold_letters(
    r"(?:none|nil|n/?a|no|not|unknown|fake)\b.*|.*\b(?:not registered|unregistered|fake)\b.*|(?:لا|غير|ليس)(?: .*)?|नहीं.*"
))
# A second heading on the same line, "... Lic: INV-1", followed by one licence or a name.
_SECOND_LICENCE_RE = re.compile(_fold_letters(
    r"(?:lic|licence|license|reg|registration|rc|लाइसेंस|पंजीकरण|رقم الترخيص|الترخيص|ترخيص)(?: (?:no|number))?"
    r" ?[:#\-–]? ?[a-z\-/]*\d[a-z0-9\-/]*\)?"
))


def _compact_licence(text: str) -> str:
    return re.sub(r"[\s\-/]+", "", text).strip(".,")


def _labelled(fact: str, clause: str) -> str | None:
    """What a clause gives as the recruiter's name or licence, when it says which it is."""
    heading = _NAME_HEADING if fact == AGENT_NAME else _LICENCE_HEADING
    match = re.match(rf"(?:{heading}){_HEADING_END}", _CLAUSE_PREFIX_RE.sub("", clause))
    return None if match is None else match.string[match.end():].strip(" :.")


def _states_recruiter(fact: str, value: str, sentences: list[str]) -> bool:
    wanted = _ABBREVIATIONS_RE.sub(r"\1", fold(value)).strip(" .,")
    if fact == AGENT_LICENCE:
        wanted = _compact_licence(wanted)
        if not any(char.isdigit() for char in wanted):
            return False
    if not wanted or _NOT_A_NAME_RE.fullmatch(wanted):
        return False
    other = AGENT_LICENCE if fact == AGENT_NAME else AGENT_NAME
    stated = False
    for sentence in sentences:
        whole = _CLAUSE_PREFIX_RE.sub("", sentence).strip(" .,")
        if _BARE_HEADING_RE.fullmatch(whole):
            continue
        given = _labelled(fact, whole)
        if fact == AGENT_NAME:
            # A name holds commas and brackets, so it is compared with the whole line.
            if given is None and whole == wanted and _AGENCY_WORD_RE.search(wanted):
                stated = True
                continue
            if given is not None:
                if given == wanted:
                    stated = True
                    continue
                after = given[len(wanted):]
                extra = after.lstrip(" ,(|-")
                if given.startswith(wanted) and after[:1] in (" ", ",", "(", "|") and _SECOND_LICENCE_RE.fullmatch(extra):
                    stated = True
                    continue
        for clause in re.split(r", | ?، | \(|\) ?", sentence):
            clause = clause.strip(" .,")
            given = _labelled(fact, clause)
            if fact == AGENT_LICENCE and given is not None and _compact_licence(given) == wanted:
                stated = True
            elif clause and _labelled(other, clause) is None and (
                    not _NEUTRAL_RE.fullmatch(clause)
                    # a stray number beside a licence may be the rest of it
                    or (fact == AGENT_LICENCE and any(char.isdigit() for char in clause))):
                return False
    return stated


# --- Reading a statement by its parts --------------------------------------------
#
# The patterns above know whole sentences. Real contracts word one term in countless ways, so this
# second reading breaks a sentence into parts: who acts, what kind of verb, the object, negation.
# Every word must be accounted for. A word this module does not know is allowed only inside a
# place, time or purpose phrase ("at the yard in Mesaieed"), where it cannot turn the sentence
# round; anywhere else the sentence is not understood. Words that deny, report or set conditions
# are parts of their own and are never skipped.

_LETTERS_IN_WORD = r"a-z0-9'\u0621-\u064a\u0900-\u097f_"
_AP = r"(?:[وف])?(?:(?:لل)|(?:[بلك])?(?:ال)?)?"  # "and", "to", "with", "the" written onto an Arabic word
_PRON = r"(?:ها|ه|هم|هما|ك|كم|كما|نا|ي)?"


def _part(*alternatives: str) -> re.Pattern[str]:
    return re.compile(_fold_letters("(?:" + "|".join(alternatives) + ")") + f"(?![{_LETTERS_IN_WORD}])")


_OWNER_EN = r"(?:(?:the|a|an|his|her|their|your|own|original|domestic) )*(?:(?:worker|employee)(?:'s|s'|') )?"
# Longer matches win; on a tie the earlier entry wins.
_PARTS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((tag, _part(*words)) for tag, words in (
    # Phrases that only stress a term, matched before the negation or condition words inside them.
    ("F", (r"without (?:any )?(?:exception|fail)", r"under any circumstances?", r"for any reason(?: whatsoever)?",
           r"of any (?:kind|type)", r"at all times?", r"at any time", r"(?:until|till) (?:the )?(?:end|termination|completion|expiry) of"
           r" (?:the )?(?:contract|employment|service|agreement)", r"(?:throughout|during|for) (?:the )?(?:entire |whole |full )?"
           r"(?:contract|employment|service|stay|duration|period|term)(?: period| duration| term)?",
           r"(?:once|when|after) you (?:reach|arrive|land|join)(?: (?:at|in))?(?: [a-z]+)?",
           r"(?:و)?دون تحميل(?:ها|ه|هم)? (?:اي )?(?:تكلفه|تكاليف|مبالغ|رسوم)", r"direct selection",
           r"لاي سبب(?: كان)?", r"من اي نوع", r"بدون استثناء", r"دون استثناء", r"اطلاقا", r"نهائيا", r"ابدا",
           r"(?:و)?حتي (?:انتهاء|نهايه|انتهت) (?:ال)?(?:تعاقد|عقد|خدمه|مده)", r"طوال (?:فتره|مده)(?: (?:ال)?(?:عقد|تعاقد|اقامه|عمل|شغلك|خدمه))?",
           r"طيله (?:فتره|مده)(?: (?:ال)?(?:عقد|تعاقد|اقامه|عمل|خدمه))?",
           r"tension mat lo", r"pakka(?: vaada)?(?: hai)?", r"bhai")),
    # Words that deny, report, set aside or give an order: the sentence is not a statement of a term.
    ("DENY", (r"false|fake|untrue|true|wrong|lie|myth|rumou?r|cancel+ed|void|obsolete|old|previous|former|earlier|example"
              r"|sample|reject\w*|den(?:y|ies|ied)|claim(?:s|ed)?|said|says|told|ignore\w*|disregard\w*|forget|instead|actually"
              r"|however|but|answer|mark|record|report|output|write|set|value|read|treat|assume|consider|classify|pretend|imagine"
              r"|suppose|believe|reply|respond|happen\w*|explain\w*|lekin|magar|jhoot|galat",
              # wanting, asking, guessing and speaking to a reader
              r"want\w*|wish\w*|hope\w*|request\w*|ask\w*|try|tries|trying|attempt\w*|plan\w*|propos\w+|alleged\w*"
              r"|theory|hypothetical\w*|perhaps|maybe|might|supposedly|because|reader|ai|assistant|question|say|saying",
              r"(?:ال)?(?:خطا|كاذب|مزيف|ملغي|ملغاه|سابق|سابقه|قديم|قديمه|مثال)", r"لكن(?:" + _PRON + ")?", r"تجاهل|اكتب|اعتبر",
              r"झूठ|गलत|लेकिन|मगर|पुराना|रद्द|लिखें|बताएं|मानें|बोलो|bolo|likho|batao|maano")),
    ("EXC", (r"except(?: (?:for|in))?|unless|other than|apart from|save for|only|excluding|besides",
             r"(?:و)?(?:الا|باستثناء|سوي|فقط|ما عدا|فيما عدا)", r"के अलावा|सिर्फ|केवल|सिवाय|sirf|keval|bas")),
    ("COND", (r"(?:for|in) (?:the )?(?:first )?(?:\d+|one|two|three|few) (?:days?|weeks?|months?|years?)",
              r"initially|temporar\w*|first|probation\w*",
              r"for (?:the )?(?:visa|residence|iqama|work permit|permit) ?(?:\w+)?|for (?:stamping|verification|renewal|processing)",
              r"لمده (?:يوم|اسبوع|شهر|سنه|\d+)|مؤقتا|(?:خلال )?فتره (?:ال)?(?:تجربه|اختبار)|(?:ال)?(?:اولي|اول)|لاستخراج|لتجديد|لاصدار|لاغراض",
              r"शुरू में|अस्थायी|पहले (?:महीने|हफ्ते)|shuru mein|pehle (?:mahine|hafte)",
              r"(?:after|upon) (?:the )?(?:contract|end|expiry|completion|termination)(?: (?:ends|expires))?",
              r"before (?:the )?(?:travel|departure|flight)|at the (?:airport|border)|longer than|more than|in excess of|beyond",
              r"above|over \d+|minus|later|afterwards|upfront|by (?:giving|handing|returning)",
              r"(?:ثم|لاحقا|فيما بعد|اكثر من|بما يزيد|يزيد عن|يتجاوز|حتي وصول(?:ه|ها)?)|बाद में|से अधिक|से ज्यादा|se zyada|baad mein",
              r"if|when|in case|where|until|till|once|provided|subject to|depending",
              r"(?:و)?(?:اذا|لو|في حال|في حاله|بشرط|ما لم|متي|حتي)", r"अगर|यदि|होने पर|जब तक|agar|jab tak|hone par")),
    ("NEG", (r"under no circumstances?|neither party|not|never|no|nor|neither|cannot|can't|won't|don't|doesn't|shan't|mustn't|without|zero|nil|none|nothing"
             r"|prohibited|forbidden|forbids?|refus\w+|fail\w*|free of",
             r"(?:و)?(?:لا|لن|لم|دون|بدون|بلا|عدم|يحظر|تحظر|يمنع|تمنع|ممنوع|ليس)",
             r"नहीं|नही|बिना|न ही|nahin?|bina|mat")),
    ("OR", (r"or", r"او", r"या|ya")),
    ("W", (r"(?:(?:the|each|every|a|selected|second|new) )*(?:domestic worker|worker|employee|candidate|applicant|second party)(?:'s|s)?",
           r"you|yourself|your|staff",
           _AP + r"(?:عامله (?:ال)?منزليه|عامل (?:ال)?منزلي|عامله|عامل|موظفه|موظف|متقدم|مرشح|طرف الثاني|الطرف الثاني)" + _PRON,
           r"(?:و)?(?:للطرف الثاني|الطرف الثاني|بنفسه|بنفسها)",
           r"कर्मचारी|कामगार|श्रमिक|मजदूर|उम्मीदवार|वर्कर|आप|आपको|आपका|आपके|आपकी|स्वयं|चयनित उम्मीदवार",
           r"aap|aapko|aapka|aapke|tum|tumhe|tumko|tumhara|tumhare|khud")),
    ("E", (r"(?:(?:the|your|our) )?(?:employer|company|sponsor|first party|establishment|management|institution|kafeel)(?:'s)?",
           _AP + r"(?:صاحب العمل|صاحب المنزل|رب العمل|كفيل|منشاه|مؤسسه|شركه|اداره|جهه العمل|قسم شؤون الموظفين(?: بالشركه)?|طرف الاول|الطرف الاول)",
           r"(?:و)?(?:للطرف الاول|الطرف الاول|لصاحب العمل|صاحب العمل|لصاحب المنزل)",
           r"कंपनी|मालिक|नियोक्ता|कफील|company|malik|maalik")),
    ("NOTP", (r"(?:photo ?)?cop(?:y|ies)|photocop\w+|photos?|photographs?|size|scans?|numbers?|details|records?|register|log|entry|applications?|forms?",
              _AP + r"(?:صوره|صور|نسخه|نسخ|رقم)" + _PRON, r"फोटो|कॉपी|नंबर", r"photo copy|xerox")),
    ("P", (_OWNER_EN + r"(?:passports?|travel documents?)(?: of (?:the )?(?:worker|employee))?",
           _AP + r"(?:اصل )?(?:جواز(?:ات)?" + _PRON + r"(?: (?:ال)?سفر" + _PRON + r")?|وثيقه (?:ال)?سفر)"
           r"(?: (?:الاصلي|الاصليه|الخاصه? ب(?:ال)?(?:عامل|عامله|موظف)|(?:ال)?(?:عامل|عامله|موظف|موظفه)))?",
           r"(?:(?:कर्मचारी|कामगार) का |आपका |अपना |उसका )?(?:मूल )?पासपोर्ट",
           r"(?:(?:aapka|tumhara|apna|original) )?passport")),
    # Where the passport is kept, saying whose keeping it is.
    ("HOLD_W", (r"in (?:(?:the )?(?:worker|employee)'s |his |her |their |your )(?:own |personal |full )*(?:possession|custody)",
                r"(?:في )?(?:ب)?(?:حيازته|حيازتها|حوزته|حوزتها|حيازتك)(?: الشخصيه)?")),
    ("WITH", (r"in (?:the )?(?:custody|possession|hands) of", r"with|by", r"(?:و)?(?:لدي|عند|مع|في عهده|بعهده|في حيازه|بحوزه)" + _PRON,
              r"के पास|के कब्जे में|के द्वारा|द्वारा|ke paas|ke pass|paas")),
    ("TO", (r"to", r"الي", r"को|ko")),
    ("KEEP", (r"keep(?:s|ing)?|kept|hold(?:s|ing)?|held|retain(?:s|ed|ing)?|withh(?:o|e)ld(?:s|ing)?|collect(?:s|ed|ing)?"
              r"|confiscat(?:e|es|ed|ing|ion)|take(?:s)? custody|taking custody|takes?|taking|possess(?:es|ion)?",
              r"(?:و)?(?:ي|ت|ا)?(?:حتفظ|حتجز|حجز|حفظ|صادر)" + _PRON, r"(?:و)?(?:ل)?(?:ال)?(?:احتفاظ|احتجاز|حجز|حفظ|مصادره)" + _PRON, r"(?:و)?مصادرت(?:ه|ها)",
              r"rakhega|rakhegi|rakhenge|rakhti|rakhta|rakhte|rakhne|jama rakhegi|jama rakhega",
              r"(?:जमा )?(?:रखेगी|रखेगा|रखेंगे|रखने|रखती|रखता)")),
    ("STAY", (r"remain(?:s|ed)?|stay(?:s|ed)?", r"(?:و)?(?:ي|ت)?(?:بقي|ظل)", r"rahega|rahegi|rahenge|rehta|rahta|jama rahega|jama hoga",
              r"(?:जमा )?(?:रहेगा|रहेगी|रहेंगे)")),
    ("GIVE", (r"hand(?:s|ed)?(?: (?:it )?over)?|submit(?:s|ted)?|deposit(?:s|ed)?|surrender(?:s|ed)?|give(?:s|n)?",
              r"(?:و)?(?:ي|ت|ا)?(?:سلم|ودع)" + _PRON, r"(?:و)?(?:ب)?(?:تسليم|ايداع)" + _PRON,
              r"jama karna|jama karenge|jama karni|जमा करना|जमा करेंगे|जमा करनी")),
    ("BACK", (r"return(?:s|ed)?|give(?:s)? back|wapas(?: milega)?", r"वापस(?: मिलेगा)?", r"(?:ي|ت)(?:رد|عيد)" + _PRON)),
    # Deductions.
    ("DED", (r"deduct(?:s|ed|ing)?|cuts?|withheld from",
             r"(?:و)?(?:ي|ت)(?:خصم|حسم|قتطع|ستقطع)" + _PRON,
             r"काटी जाएगी|काटा जाएगा|काटे जाएंगे|कटेगा|कटेंगे|कटेगी|kat+ega|kat+egi|kat+a|katte|kat+enge")),
    ("DEDN", (r"deductions?", _AP + r"(?:خصم|خصومات|خصوم|حسم|حسومات|استقطاع|استقطاعات|اقتطاع|اقتطاعات)" + _PRON,
              r"कटौती|katoti|katauti|cut")),
    ("PERM", (r"may|can|shall be entitled to|has the right to|is entitled to|is permitted to|is allowed to",
              r"(?:و)?(?:يجوز|يحق|تجوز)")),
    ("PAYOBJ", (r"salary|salaries|wages?|pay|remuneration|basic pay",
                _AP + r"(?:راتب|رواتب|اجر|اجور|مستحقات)" + _PRON, r"वेतन|सैलरी|तनख्वाह|पगार|tankha|tankhwah")),
    ("GROUND", (r"loans?|advances?|damages?|loss(?:es)?|fines?|penalt(?:y|ies)|absen\w+|law|court(?: orders?)?|judge?ments?|consent"
                r"|agreement|approv\w+|insurance|tax(?:es)?|debts?|breakages?|misconduct|violations?|regulations?|authori[sz]ed"
                r"|written(?: consent| advance)?|leave|chutti|nuksaan|nuksan|jurmana|galti|advance",
                _AP + r"(?:سلف|سلفه|قرض|قروض|تلف|اتلاف|ضرر|اضرار|خساره|غرامه|غرامات|مخالفه|مخالفات|غياب|نظام|قانون|حكم|احكام|موافقه|حالات|اقساط|تامين|تامينات|ضريبه)" + _PRON,
                r"(?:و)?(?:موافقته|المنصوص|نظاما|قانوني|قضائيه|قضائي)", r"लोन|एडवांस|अग्रिम|नुकसान|जुर्माना|गैरहाजिरी|छुट्टी|कानून|गलती|सहमति")),
    ("ITEM", (r"food|meals?|housing|accommodation|transport\w*|visa|uniform|medical|tax(?:es)?|insurance",
              _AP + r"(?:سكن|طعام|وجبات|مواصلات|نقل|اقامه|تاشيره|زي|علاج|ضرائب)" + _PRON, r"खाना|रहना|khana|rehna")),
    # Recruitment fees.
    ("FEE", (r"(?:(?:all|the|any|full) )*(?:(?:recruitment|recruiting|agency|agent|hiring|placement|manpower(?: agency)?|visa|work visa|service)"
             r"(?: agency)?(?: (?:and|&) (?:recruitment|agency|hiring|placement|visa))? )+(?:fees?|charges?|commissions?|costs?|expenses)"
             r"(?: (?:and|&) (?:(?:recruitment|agency|hiring|placement|visa) )?(?:fees?|charges?|commissions?|costs?))?",
             r"(?:(?:the )?(?:fees?|costs?|charges?) of recruitment)",
             r"(?:و)?(?:(?:ال)?(?:رسوم|اتعاب|مصاريف|مصروفات|تكاليف|عمولات|عموله|نفقات)(?: و ?(?:ال)?(?:رسوم|اتعاب|مصاريف|عمولات))? (?:(?:ال)?(?:مكتب|وكاله) )?"
             r"(?:ال)?(?:استقدام|توظيف|تعيين|مكتب|تاشيره|فيزا)(?: (?:ال)?(?:وسيط|استقدام|توظيف))?(?: و ?(?:ال)?(?:رسوم|اتعاب|عمولات) (?:ال)?(?:استقدام|توظيف|مكتب(?: التوظيف)?))?"
             r"|(?:ال)?(?:رسوم|اتعاب|مصاريف) (?:ال)?مكتب)",
             r"(?:(?:भर्ती|एजेंसी|एजेंट|रिक्रूटमेंट|सेवा) (?:एजेंसी )?(?:की )?(?:(?:सेवा )?(?:शुल्क|फीस|चार्ज|कमीशन)))(?: (?:और|व) (?:(?:भर्ती|एजेंसी) )?(?:शुल्क|फीस|कमीशन))?",
             r"(?:(?:bharti|agent|agency|recruitment|visa|service) (?:ki |ka )?(?:fees?|charges?|kharcha))(?: (?:ya|aur) (?:(?:bharti|agent) )?(?:fees?|charges?))?")),
    ("SHARE", (r"shared|split|half|equally|other half|50 ?%|50[/:]50", r"(?:و)?(?:مناصفه|بالتساوي|نصف|تقسم|يتقاسم|يتقاسمان)(?: (?:ال)?طرفان)?",
               r"आधा(?: आधा)?|बराबर(?: बराबर)?|बांटी|साझा|aadha(?: aadha)?|half half")),
    ("PAY", (r"pays?|paid|bears?|borne|covers?|covered|payable|owes?|(?:is |are )?responsible for",
             r"(?:و)?(?:ي|ت)?(?:تحمل|دفع|تكفل|سدد)(?: ب(?:دفع|تحمل|سداد))?" + _PRON, r"(?:و)?(?:ب)?(?:دفع|سداد|تحمل)",
             r"भुगतान(?: (?:किया|करेगी|करेगा|करना|करेंगे))?|देगी|देगा|देंगे|भरेगी|भरेगा|जमा करना|उठाएगी|उठाएगा|वहन करेगी",
             r"degi|dega|denge|dena|bharna|bharegi|lagega|lagegi|lag raha|lagta")),
    ("RECOVER", (r"reimburs\w+|recover\w*|refund\w*|(?:pays?|paid|give(?:s|n)?) (?:them |it )?back|as (?:a )?(?:loan|advance)",
                 r"(?:ك)?(?:سلفه|قرض)", r"उधार|udhaar|udhar", r"(?:و)?(?:ي|ت)(?:سترد|خصمها)" + _PRON, r"(?:ال)?رجوع", r"استرداد")),
    ("ZEROFEE", (r"free", r"مجاني|مجانا|مجانيه", r"मुफ्त|फ्री|free mein")),
    ("PARTIES", (r"both parties|either party|the parties|each party", r"(?:ال)?طرفين|(?:ال)?طرفان|(?:لكل )?طرف",
                 r"दोनों")),
    # Harmless words: they may stand anywhere in a statement and change nothing about it.
    ("F", (r"the|a|an|this|that|these|those|its|it|of|and|&|also|always|all|any|each|every|such|be|is|are|am|will|shall|must|should|would"
           r"|have|has|had|do|does|being|been|as|per|so|then|hereby|there|here|their|his|her|them|him|he|she|they|we|our|us|i"
           r"|full|fully|entire|whole|own|personal|personally|directly|immediately|exclusively|solely|strictly|clearly|completely"
           r"|entirely|always|safe|safely|office|custody|copy|amount|amounts|sum|sums|money|sar|aed|qar|omr|kwd|bhd|inr|rs|riyals?|dirhams?|dinars?|rupees?"
           r"|month|monthly|year|yearly|annual|week|weekly|day|daily|time|times|process|processing|joining|date|arrival|upon|after|before"
           r"|offer|candidate's|make|makes|made|take|takes|taken|apply|applies|done|work|working|job|contract|agreement|employment|service|services"
           r"|whether|either|both|other|same|more|very|just|entire|stay|accommodation|food|housing|transport|room|charges?|cover|shared|"
           r"everything|anything|whatsoever",
           r"(?:و)?(?:ب)?(?:تحويل|توجد|يوجد|تترتب|هناك|التعيين|مباشر|حمله|توظيف)",
           r"karte|waqt|samay|वक्त|समय",
           r"(?:و)?(?:ان|انه|قد|سوف|يتم|تم|يكون|تكون|هذا|هذه|ذلك|تلك|التي|الذي|كل|كامل|كافه|جميع|اي|ايه|نوع|ما|عليه|عليها|علي|عن|من|في|ثم|مع|كما|حيث|لذلك|وذلك|به|بها|له|لها|لك|معك|معه|معها|عهده|خاص|الخاص|الخاصه|خاصه|اصل|الاصلي|مباشره|مباشر|تماما|صافي|صافيا|كاملا|شهري|شهريا|الشهري|الشهريه|يوميا|سنويا|فعلي|رسمي|الرسمي|طلب|يلتزم|تلتزم|يتولي|تتولي|يقوم|تقوم|يتعهد|تتعهد|يصرف|تصرف|دفع|يحق|يجوز|عند|نهايه|قبل|بعد|ريال|درهم|دينار|روبيه)" + _PRON,
           r"है|हैं|हो|होगा|होगी|होंगे|था|और|व|भी|ही|का|के|की|को|से|में|पर|तक|लिए|अपना|अपने|अपनी|उसका|उसके|उसकी|पूरा|पूरी|पूरे|कुल|सभी|सारी|सारा|कोई|किसी|कुछ|हर|हमेशा|साथ|सीधे|केवल रूप से|मासिक|माह|महीने|साल|वर्ष|राशि|पैसा|पैसे|मूल|कार्यालय|खाते|बैंक|जाएगा|जाएगी|जाएंगे|जायेगा|जायेगी|दिया|किया|होने|करने|करना|करेगी|करेगा|अधिकार|दौरान|अनुबंध|अवधि|नौकरी|काम|स्वतः|अनिवार्य|रियाल|रुपये|बीच|यानी|द्वारा",
           r"hai|hain|ho|hoga|hogi|honge|tha|aur|bhi|hi|ka|ke|ki|se|mein|me|par|pe|tak|liye|apna|apne|apni|poora|poori|pura|puri|saari|sari|koi|kisi|kuch|har|hamesha|saath|seedha|monthly|mahina|mahine|saal|paisa|paise|wala|wali|karte|karta|karenge|milega|milegi|jayega|jaayega|jaayegi|jayegi|raha|rahi|bilkul|aise|jitni|likhi|poori|is|ye|yeh|woh|wahan|waha|yahan|kaam|dauran|apko|sab")),
))
# Words that open a place, time or purpose phrase; unknown words may follow them, or come just before the Hindi ones.
_PHRASE_OPENERS = re.compile(_fold_letters(
    r"(?:at|in|on|for|during|upon|within|near|from|via|through|of|under|after|before|per|inside|across"
    r"|(?:و)?(?:في|من|خلال|عبر|داخل|بعد|قبل|لدي|عند|لضمان|لغرض|بقانون|بواقع))"
))
_PHRASE_CLOSERS = re.compile(r"(?:में|पर|के लिए|के दौरान|mein|me|ke liye|ke dauran|pe)")


def _parts(sentence: str) -> list[tuple[str, str]]:
    """The sentence as (kind, words). Kind "?" is a word that is not known, "," a break."""
    found: list[tuple[str, str]] = []
    position, length = 0, len(sentence)
    word = re.compile(f"[{_LETTERS_IN_WORD}]+")
    while position < length:
        step = word.search(sentence, position)
        if step is None:
            break
        if re.search(r"[,،;؛:—–]|\.", sentence[position:step.start()]):
            found.append((",", ""))
        position = step.start()
        best_tag, best_end = "?", step.end()
        length_of_best = 0
        for tag, pattern in _PARTS:
            match = pattern.match(sentence, position)
            if match and match.end() - position > length_of_best:
                best_tag, best_end, length_of_best = tag, match.end(), match.end() - position
        text = sentence[position:best_end]
        if best_tag == "?" and text.isdigit():
            best_tag = "F"
        found.append((best_tag, text))
        position = best_end
    return found


_SAYS_WHAT = frozenset({"KEEP", "STAY", "GIVE", "BACK", "DED", "DEDN", "PAY", "FEE", "P", "HOLD_W", "PAYOBJ", "ZEROFEE"})


def _accounted_for(parts: list[tuple[str, str]]) -> bool:
    """Before the first verb or object, where a sentence is framed ("it is a myth that"),
    an unknown word may only sit inside a short place, time or purpose phrase."""
    first = next((index for index, (kind, _) in enumerate(parts) if kind in _SAYS_WHAT), len(parts))
    for index, (tag, _) in enumerate(parts):
        if tag != "?" or index > first:
            continue
        opened = False
        for back in range(index - 1, max(index - 6, -1), -1):
            kind, words = parts[back]
            if _PHRASE_OPENERS.fullmatch(words) or (kind == "WITH" and words not in ("by", "with")):
                opened = True
            if opened or kind not in ("?", "F", "E"):
                break
        closed = any(_PHRASE_CLOSERS.fullmatch(words) for _, words in parts[index + 1:index + 4])
        if not (opened or closed):
            return False
    return True


_PREDICATES = frozenset({"KEEP", "STAY", "GIVE", "BACK", "HOLD_W"})


def _negated(parts: list[tuple[str, str]], index: int, predicates: frozenset[str]) -> bool:
    """Is the verb at this place denied? "not keep, take or hold" denies all three."""
    for back in range(index - 1, -1, -1):
        kind = parts[back][0]
        if kind == "NEG":
            return True
        if kind in ("E", "W", "P", "F", "PERM", "OR", "PAYOBJ", "?") or (kind == ",") or kind in predicates:
            continue
        break
    # Hindi puts "not" after: "... rakhne ka adhikar nahi hai".
    for kind, words in parts[index + 1:]:
        if kind == "NEG" and re.search(r"[\u0900-\u097f]|nahin?", words):
            return True
        if kind in predicates or kind == ",":
            break
    return False


def _who(parts: list[tuple[str, str]], index: int) -> str | None:
    """The party a verb belongs to: named after "by" or "with", just after it, or before it."""
    start = max((at + 1 for at in range(index) if parts[at][0] == ","), default=0)
    end = next((at for at in range(index, len(parts)) if parts[at][0] == ","), len(parts))
    for at, (kind, words) in enumerate(parts):
        if kind == "WITH" and start <= at < end and abs(at - index) <= 6:
            postposition = bool(re.search(r"के|paas|pass|द्वारा", words))
            near = parts[max(at - 3, 0):at][::-1] if postposition else parts[at + 1:at + 4]
            named = next((tag for tag, _ in near if tag in ("E", "W")), None)
            if named:
                return named
            if not postposition and re.search(f"(?:مع|لدي|عند)(?:ك|ه|ها)$", words):
                return "W"
    for kind, _ in parts[index + 1:index + 3]:
        if kind in ("E", "W"):
            return kind
        if kind not in ("F", "NEG"):
            break
    for kind, _ in reversed(parts[:index]):
        if kind in ("E", "W"):
            return kind
    return None


def _passport_parts(parts: list[tuple[str, str]]) -> frozenset | None:
    kinds = [kind for kind, _ in parts]
    if "P" not in kinds or {"EXC", "COND", "DENY"} & set(kinds):
        return None
    for index, kind in enumerate(kinds):
        # a copy of the passport, or a passport photo, is not the passport
        if kind == "P" and "NOTP" in kinds[max(index - 2, 0):index] + kinds[index + 1:index + 2]:
            return None
    claims: set[bool] = set()
    verbs = [index for index, kind in enumerate(kinds) if kind in _PREDICATES]
    if "BACK" in kinds and any(parts[at][1].startswith(("collect", "take", "taking")) for at in verbs):
        return None  # collected and given back
    segments = [0]
    for kind in kinds:
        segments.append(segments[-1] + (kind == ","))
    of_passport = {segments[at] for at, kind in enumerate(kinds) if kind == "P"}
    for at in verbs:
        here = {kind for index, kind in enumerate(kinds) if segments[index] == segments[at]}
        if "PAYOBJ" in here and "P" not in here:
            return None  # the verb is about money
    if of_passport and not of_passport & {segments[at] for at in verbs}:
        if any("PAYOBJ" in kinds or "NOTP" in kinds for _ in [0]):
            return None
    for index in verbs:
        kind = kinds[index]
        negated = _negated(parts, index, _PREDICATES)
        if kind == "BACK":
            if len(verbs) == 1:
                return None
            continue
        if kind == "HOLD_W":
            if negated:
                return None
            claims.add(False)
            continue
        if kind == "GIVE":
            if "NOTP" in kinds[index + 1:index + 4]:
                continue
            if negated:
                return None
            receiver = None
            for at, (tag, words) in enumerate(parts):
                # "submitted by X" names who hands it over, not who ends up with it
                if tag in ("TO", "WITH") and words != "by" and abs(at - index) <= 8:
                    near = parts[max(at - 2, 0):at][::-1] if words in ("को", "ko") or "के" in words or "paas" in words else parts[at + 1:at + 3]
                    receiver = receiver or next((t for t, _ in near if t in ("E", "W")), None)
                if tag in ("E", "W") and re.match("(?:و)?لل|(?:و)?ل(?:صاحب|لطرف)", words) and at > index:
                    receiver = receiver or tag
            if receiver is None:
                return None
            claims.add(receiver == "E")
            continue
        if kind == "STAY" and any(kinds[at] in ("KEEP", "HOLD_W") for at in verbs):
            continue  # "stays in your possession": the possession says who
        holder = _who(parts, index)
        if holder is None or (negated and (holder == "W" or kind == "STAY")):
            return None
        if holder == "W" and parts[index][1].startswith(("collect", "tak")) and "custody" not in parts[index][1]:
            return None  # "collected by the worker" is picking it up
        claims.add((holder == "E") != negated)
    return frozenset(claims) if len(claims) == 1 else None


def _deduction_parts(parts: list[tuple[str, str]]) -> frozenset | None:
    kinds = [kind for kind, _ in parts]
    present = set(kinds)
    if not present & {"DED", "DEDN"} or "DENY" in present:
        return None
    negated = "NEG" in present
    denials = [words for kind, words in parts if kind == "NEG"]
    if "no" in denials and any(word.startswith(("prohibit", "forbid")) for word in denials):
        return None
    words_of = [words for _, words in parts]
    done = next(at for at, kind in enumerate(kinds) if kind in ("DED", "DEDN"))
    for at in range(done + 1, len(parts)):
        # "shall not be deducted without a reason" permits deducting with one
        if kinds[at] == "NEG" and words_of[at] in ("without", "دون", "بدون", "बिना", "bina"):
            if "GROUND" in kinds[at:] or "EXC" in present:
                return frozenset({True, "conditional"})
            return None
    if negated and "EXC" not in present:
        every = any(re.search(r"(?<![a-z])(?:any|all)(?![a-z])|اي|كل|कोई|किसी|koi|kisi", words) for words in words_of)
        after = kinds[done + 1:]
        # "no deductions for food" or "from the award" leaves other deductions open
        if not every and ("ITEM" in after or any(
                words_of[at] in ("from", "for", "من", "عن") and "PAYOBJ" not in kinds[at + 1:at + 5]
                for at in range(done + 1, len(parts)))):
            return None
    if "EXC" in present:
        first = kinds.index("EXC")
        ground = "GROUND" in kinds[first:] or (not negated and "GROUND" in present)
        if not ground or "NEG" in kinds[first + 1:]:
            return None
        return frozenset({True, "conditional"})
    if "COND" in present:
        first = kinds.index("COND")
        if negated or "GROUND" not in kinds[first:]:
            return None
        return frozenset({True})
    if negated:
        return frozenset({False})
    # A bare "salary deductions" is a heading; a verb or a permission makes it a statement.
    money = present & {"PAYOBJ"} or re.search(r"\d", " ".join(words for _, words in parts))
    if money and ("DED" in present or "PERM" in present):
        return frozenset({True})
    return None


def _fee_parts(parts: list[tuple[str, str]]) -> frozenset | None:
    parts = [("PAY", words) if (kind, words) == ("PAYOBJ", "pay") or (kind == "GIVE" and words.startswith(("jama", "जमा")))
             else (kind, words) for kind, words in parts]
    # "only the employer", "केवल नियोक्ता द्वारा": stressing who, not an exception
    parts = [part for at, part in enumerate(parts) if not (
        part[0] == "EXC" and any(kind in ("E", "W") for kind, _ in parts[max(at - 1, 0):at + 2]))]
    kinds = [kind for kind, _ in parts]
    present = set(kinds)
    if "FEE" not in present or present & {"DENY", "EXC", "COND", "RECOVER", "DED"}:
        return None
    parties = {kind for kind in kinds if kind in ("E", "W")}
    if "SHARE" in present:
        return frozenset({"shared"}) if "NEG" not in present and (parties == {"E", "W"} or "PARTIES" in present) else None
    if "ZEROFEE" in present and "NEG" not in present:
        return frozenset({"employer", "none"}) if "W" not in present or "PAY" not in present else None
    if "OR" in present and "NEG" not in present and parties == {"E", "W"}:
        return None
    if any(words.startswith(("को", "ko")) for _, words in parts) and any(
            words.startswith(("दे", "de", "dega", "degi")) for kind, words in parts if kind == "PAY"):
        return None  # "will give the worker ...": the worker is receiving
    if "PAY" not in present:
        return frozenset({"employer", "none"}) if "NEG" in present else None
    verb = kinds.index("PAY")
    payer = None
    for at, (kind, words) in enumerate(parts):
        if kind == "WITH" or words in ("द्वारा", "को", "ko") or words.startswith("علي"):
            after = parts[at + 1:at + 4] if words not in ("द्वारा", "को", "ko") else parts[max(at - 3, 0):at][::-1]
            payer = payer or next((t for t, _ in after if t in ("E", "W")), None)
    if payer is None:
        payer = next((kind for kind in kinds[verb + 1:verb + 3] if kind in ("E", "W")), None)
    if payer is None:
        payer = next((kind for kind in reversed(kinds[:verb]) if kind in ("E", "W")), None)
    if "NEG" in present:
        if payer is not None and "FEE" in kinds[kinds.index("NEG") + 1:][:3] and "FEE" in kinds[:kinds.index("NEG")]:
            return None  # "... pays the fees, without the visa fee"
        # "No fee to pay" and "the employer pays, at no cost to the worker" still mean the worker pays nothing.
        if payer is None or "PARTIES" in present:
            return frozenset({"employer", "none"})
        after = kinds[kinds.index("NEG") + 1:]
        if payer == "E" and "PAY" not in after and "W" not in kinds[:kinds.index("NEG")]:
            return frozenset({"employer"})
        return None
    if payer is None or (parties == {"E", "W"} and kinds.count("PAY") > 1):
        return None
    other = "W" if payer == "E" else "E"
    # "recruiting the second party" names whom the fee is for; "... and the second party" names another payer
    if any(kind == other and (kinds[at - 1] != "FEE" or parts[at][1].startswith("و"))
           for at, kind in enumerate(kinds) if at > verb):
        return None
    return frozenset({"employer" if payer == "E" else "worker"})


_JOB_MARK_RE = re.compile(_fold_letters(
    r"(?:\b(?:position|post|designation|job title|job|role|vacancy|trade|occupation|profession|hiring|engaged as|employed as"
    r"|appointed as|works? as|working as|duties of|duties as)\b"
    r"|(?:و)?(?:ال)?(?:وظيفه|مهنه|مسمي)|بوظيفه|بمهنه|بمسمي|مهام|يعين|تعين|بصفته|بصفتها"
    r"|पद|पदनाम|काम|नौकरी|हेतु|kaam|naukri)(?: ?[:\-–] ?| )(?:(?:an?|the|of|a) )*"
))
_OTHER_JOB_RE = re.compile(_fold_letters(r"\b(?:helper|assistant|mate|trainee|contact)\b|مساعد|सहायक"))
_JOB_WANTED_RE = re.compile(_fold_letters(r" (?:wanted|required|needed|chahiye|चाहिए|مطلوب)"))
_AGENCY_MARK_RE = re.compile(_fold_letters(
    r"\b(?:agency|agent|office|recruiter|partner|consultancy|consultant)\b|وكاله|مكتب|مكتبنا|एजेंसी|एजेंट|कार्यालय"
))
_LICENCE_MARK_RE = re.compile(_fold_letters(
    r"\b(?:licen[cs]e\w*|lic|(?<!commercial )registration|regn?)\b"
    r"|سجل(?! تجاري)|ترخيص|लाइसेंस|पंजीकरण|रजिस्ट्रेशन|मान्यता"
))
_OTHER_NUMBER_RE = re.compile(_fold_letters(r"\b(?:passport|visa|iqama|permit|driving)\b|جواز|تاشيره|वीजा"))
_BEFORE_NUMBER_RE = re.compile(_fold_letters(
    r"(?:[ .:#()\-–—/]|(?:no|nbr|number|num|code|ref|reference|is|hai|ka|of|the|agency|office|رقم|برقم|هو|नंबर|संख्या|क्रमांक|है|का)(?![a-z]))*"))
_CONTACT_RE = re.compile(_fold_letters(r"\b(?:person|manager|officer|representative)\b|مسوول|व्यक्ति|मैनेजर"))
_NUMBER_GOES_ON_RE = re.compile(r" ?[/\-] ?\w")
_NAME_GOES_ON_RE = re.compile(_fold_letters(
    r" ?(?:agency|agencies|manpower|services|recruitment|consultancy|consultants|overseas|enterprises|associates|group"
    r"|للاستقدام|للتوظيف|एजेंसी)"
))


def _found(wanted: str, text: str):
    """Where a value stands in the text as whole words."""
    return re.finditer(rf"(?<![{_LETTERS_IN_WORD}]){re.escape(wanted)}(?![{_LETTERS_IN_WORD}])", text)


def _plain(sentence: str) -> bool:
    """Nothing in the sentence denies, reports, limits or sets a condition."""
    return not {"NEG", "DENY", "COND", "EXC"} & {kind for kind, _ in _parts(sentence)}


def _title_by_parts(value: str, sentences: list[str]) -> bool:
    names = _title_names(value) - {"worker", "عامل"}
    stated = False
    for sentence in sentences:
        if _OTHER_JOB_RE.search(sentence) or not _plain(sentence):
            continue
        marks = {mark.end() for mark in _JOB_MARK_RE.finditer(sentence)}  # a title starts where a marker ends
        for name in names:
            for match in _found(name, sentence):
                if match.start() in marks or _JOB_WANTED_RE.match(sentence, match.end()):
                    stated = True
    return stated


def _recruiter_by_parts(fact: str, value: str, sentences: list[str]) -> bool:
    wanted = _ABBREVIATIONS_RE.sub(r"\1", fold(value)).strip(" .,")
    if not wanted or _NOT_A_NAME_RE.fullmatch(wanted):
        return False
    stated = False
    for sentence in sentences:
        marks = [mark.end() for mark in (_AGENCY_MARK_RE if fact == AGENT_NAME else _LICENCE_MARK_RE).finditer(sentence)]
        other = _OTHER_NUMBER_RE.search(sentence) if fact == AGENT_LICENCE else None
        here = found = False
        for match in _found(wanted, sentence):
            found = True
            nearest = max((end for end in marks if end <= match.start()), default=None)
            after_mark = nearest is not None
            if fact == AGENT_NAME:
                named = (after_mark or _AGENCY_WORD_RE.search(wanted)) and not _CONTACT_RE.search(sentence)
                here = here or bool(named and not _NAME_GOES_ON_RE.match(sentence, match.end()))
            else:
                here = here or bool(
                    after_mark and _BEFORE_NUMBER_RE.fullmatch(sentence, nearest, match.start())
                    and any(char.isdigit() for char in wanted)
                    and not (other is not None and other.start() < match.start())
                    and not _NUMBER_GOES_ON_RE.match(sentence, match.end()))
        plain = found and _plain(sentence.replace(wanted, " "))
        if here and plain:
            stated = True
        elif fact == AGENT_LICENCE and any(char.isdigit() for char in sentence):
            return False  # another number beside it may be the rest of the licence
        elif found and not plain:
            return False
    return stated


_BY_PARTS = {PASSPORT: _passport_parts, DEDUCTIONS: _deduction_parts, FEE_PAYER: _fee_parts}


def _states_by_parts(fact: str, value: object, sentences: list[str]) -> bool:
    """One sentence states the value by its parts, and no sentence states another or is left unread."""
    reader = _BY_PARTS.get(fact)
    if reader is None:
        return False
    stated = False
    named = False
    for sentence in sentences:
        heading, rest = _split_heading(sentence)
        if ":" in rest:
            return False  # words before a colon that are not a known heading
        if fact == PASSPORT and named and rest.startswith("it "):
            rest = "the passport " + rest[3:]
        parts = _parts(rest)
        named = named or any(kind == "P" for kind, _ in parts)
        if not _accounted_for(parts):
            return False
        claim = reader(parts)
        if claim is None:
            # A sentence about something else may stand beside the term.
            if not _NEUTRAL_RE.fullmatch(rest):
                return False
        elif value not in claim:
            return False
        else:
            stated = True
    return stated


# --- The two questions the verifier asks ----------------------------------------


def _sentences_state(fact: str, value: object, sentences: list[str]) -> bool:
    if isinstance(value, str):
        if fact == JOB_TITLE and _title_by_parts(value, sentences):
            return True
        if fact in (AGENT_NAME, AGENT_LICENCE) and _recruiter_by_parts(fact, value, sentences):
            return True
    if fact in _BY_PARTS and isinstance(value, (bool, str)) and _states_by_parts(fact, value, sentences):
        return True
    if fact == JOB_TITLE:
        return isinstance(value, str) and _states_title(value, sentences)
    if fact in (AGENT_NAME, AGENT_LICENCE):
        return isinstance(value, str) and _states_recruiter(fact, value, sentences)
    if fact == FEE_PAYER:
        return isinstance(value, str) and _states(fact, value, sentences)
    return (isinstance(value, bool) or value == "conditional") and _states(fact, value, sentences)


def _splitter(fact: str) -> re.Pattern[str]:
    return _LINE_RE if fact in (AGENT_NAME, AGENT_LICENCE) else _SENTENCE_RE


def quote_supports(fact: str, value: object, quote: str) -> bool:
    """True when this quote, on its own, says that this fact has this value."""
    folded = fold(quote)
    # A line break inside a quote may end a statement or only wrap it. Both are read in full.
    readings = [folded] if "\n" not in folded else [folded, " ".join(folded.split())]
    return any(_sentences_state(fact, value, _sentences(text, _splitter(fact))) for text in readings)


def _says_otherwise(fact: str, value: object, sentence: str) -> bool:
    """True when a sentence of the document clearly gives this fact another value."""
    if fact == JOB_TITLE:
        headed, text = _job_text(sentence)
        return headed and not _is_title(text, _title_names(str(value)))
    if fact in (AGENT_NAME, AGENT_LICENCE):
        return _labelled(fact, sentence) is not None and not _states_recruiter(fact, str(value), [sentence])
    reader = _BY_PARTS.get(fact)
    claim = reader(_parts(_split_heading(sentence)[1])) if reader else None
    if claim and value not in claim and not _sentences_state(fact, value, [sentence]):
        return True
    return any(claim and value not in claim for claim in _claims(fact, sentence))


# A sentence that opens like this changes the one before it. A list number or page mark does not, and
# neither does "subject to the law, ..." which goes on to say something of its own.
_QUALIFIER_RE = re.compile(_fold_letters(
    r"(?!\((?:\d+|[a-z]|[ivx]+)\)|\[page \d+\])[(\[]"
    r"|(?:except|unless|but|however|save for|until|lekin|magar)\b"
    r"|only (?:for|if|when|while|during|after|until|in|on|with)\b"
    r"|(?:subject to|provided that|other than|apart from)\b[^,]*$"
    r"|(?:الا|لكن|غير ان|باستثناء|ما عدا|فيما عدا)\b|लेकिन|मगर|सिवाय"
))
# A line that ends like this, or is only this, denies or bends the one after it.
_LEADS_ON_RE = re.compile(_fold_letters(
    r"(?:(?:^|.*\s)(?:that|not|never|if|unless|not true|not valid|not applicable|false|wrong|कि|ان)|no)"
))


def text_supports(fact: str, value: object, quote: str, text: str) -> bool:
    """For a document we hold the text of: the sentences around the quote say it too.

    A real quote can be cut out of a sentence that says something else, and the
    document can give the other answer somewhere else.
    """
    splitter = _splitter(fact)
    document = _sentences(fold(text), splitter)
    fine: dict[str, bool] = {}
    for part in dict.fromkeys(_sentences(fold(quote), splitter)):
        places = [index for index, sentence in enumerate(document) if part in sentence]
        if not places:
            return False
        for index in places:
            before = document[index - 1] if index else ""
            after = document[index + 1] if index + 1 < len(document) else ""
            if _QUALIFIER_RE.match(after) or _LEADS_ON_RE.fullmatch(before):
                return False
            sentence = document[index]
            # A sentence that only sits beside the term need not state it, but must be understood.
            if sentence not in fine:
                fine[sentence] = not talks_to_reader(sentence) and (
                    _sentences_state(fact, value, [sentence]) or _is_beside(fact, sentence))
            if not fine[sentence]:
                return False
    title = _title_names(str(value)) if fact == JOB_TITLE else frozenset()
    return not any(
        _says_otherwise(fact, value, sentence) or _denies_title(title, sentence)
        for sentence in dict.fromkeys(document)
    )


def _denies_title(names: frozenset[str], sentence: str) -> bool:
    """"Will not work as a driver". A party noun names no trade, so it cannot be denied this way."""
    titles = [name for name in names if name not in ("worker", "عامل")]
    if not titles:
        return False
    title = "|".join(re.escape(name) for name in sorted(titles, key=len, reverse=True))
    return bool(re.search(
        rf"(?:\b(?:not|never)\b|n't\b)(?: \w+){{0,3}}? as (?:an? |the )?(?:{title})\b"
        rf"|\b(?:is|are|be) not (?:an? )?(?:{title})\b"
        rf"|(?<![{_AR}])(?:لا|لن|ليس)(?: \S+){{0,3}}? (?:ك|بوظيفه |بمهنه )(?:ال)?(?:{title})"
        rf"|(?:{title}) (?:का काम )?(?:नहीं|नही)",
        sentence,
    ))


def _is_beside(fact: str, sentence: str) -> bool:
    if fact in (JOB_TITLE, AGENT_NAME, AGENT_LICENCE):
        return bool(_NEUTRAL_RE.fullmatch(sentence) or sentence in _JOB_HEADINGS)
    return all(claim == frozenset() for claim in _claims(fact, sentence))
