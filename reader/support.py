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
    r"|(?:البند|الماده|الفقره) (?:رقم )?(?:\d+(?:\.\d+)*|(?:ال)?(?:حادي|ثاني|ثالث|رابع|خامس|سادس|سابع|ثامن|تاسع|عاشر"
    r"|اول|حاديه|ثانيه|ثالثه|رابعه|خامسه|سادسه|سابعه|ثامنه|تاسعه|عاشره|عشرون)(?:ه)?(?: عشر(?:ه)?)?) ?[:.\-–)] ?"
    r"|(?:article|clause|section|item|धारा|खंड) ?\d+(?:\.\d+)* ?[:.\-–)] ?)+"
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
    "urgently wanted work promise kept by "  # "kept by": the field label "passport kept by employer:"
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
    ("truck driver", "heavy driver", "heavy vehicle driver", "سائق شاحنه", "سائق نقل ثقيل", "ट्रक ड्राइवर"),
    ("cook", "chef", "طباخ", "طاهي", "شيف", "रसोइया", "कुक", "बावर्ची"),
    ("cleaner", "cleaning worker", "عامل نظافه", "عامله نظافه", "منظف", "सफाई कर्मचारी", "सफाईकर्मी", "क्लीनर"),
    ("domestic worker", "house worker", "household worker", "domestic helper", "housemaid", "house maid", "maid",
     "عامل منزلي", "عامله منزليه", "خادم", "خادمه", "خادمه منزليه", "घरेलू कामगार", "घरेलू सहायक"),
    ("electrician", "كهربائي", "فني كهرباء", "इलेक्ट्रीशियन", "बिजली मिस्त्री"),
    ("welder", "لحام", "वेल्डर"),
    ("plumber", "سباك", "प्लंबर"),
    ("carpenter", "نجار", "बढ़ई", "कारपेंटर"),
    ("mason", "بناء", "राजमिस्त्री", "मेसन"),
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
    r"agency|manpower|recruit|consultan|placement|overseas|associates|enterprises|travels|وكاله|استقدام|एजेंसी"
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


# --- The two questions the verifier asks ----------------------------------------


def _sentences_state(fact: str, value: object, sentences: list[str]) -> bool:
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
