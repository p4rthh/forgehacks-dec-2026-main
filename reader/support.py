"""Is there evidence in a quote against the value a reading claims? Plain code, no model.

Two readers that obey the same planted text agree with each other, so agreement
alone proves nothing. For six facts a value becomes "cannot verify" when code
finds one of these, and is left as the verifier had it otherwise:

1. the quote states the opposite or a different value, or gives the act to the
   other party;
2. the quote has no word of the term's family in it;
3. the quote speaks to whoever reads it instead of stating a term;
4. hidden or direction-changing characters, or look-alike letters, inside a word;
5. (checked by the verifier) the document has real text and the quote is not in it.

What this cannot do: a planted sentence written like an ordinary term passes, and
so does an order or a contradiction worded in a way not listed here. A photo has
no text of its own for code to hold the quote against.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
import itertools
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
_JOINERS = frozenset("\u200c\u200d")
_ARABIC_MARKS_RE = re.compile(r"[\u0610-\u061a\u0640\u064b-\u065f\u0670\u06d6-\u06ed]")
# Spellings of one letter that readers and keyboards mix up.
_LETTERS = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ی": "ي", "ة": "ه", "ک": "ك",
    "\u093c": None, "ँ": "ं", "’": "'", "‘": "'", "“": '"', "”": '"',
})
_LOOKALIKE_SCRIPTS = ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE")


def _unseen(char: str) -> bool:
    return char not in "\n\t\r" and (
        unicodedata.category(char) in ("Cc", "Cf") or char in _FILLERS or "\ufe00" <= char <= "\ufe0f"
    )


def remove_invisible(text: str) -> str:
    """Drop characters that are not seen: zero-width, direction, control and filler.

    This includes the joiners Hindi and Arabic use. They change how letters are
    drawn, not what the words are, so matching is done without them. The quote
    shown to the worker is not changed.
    """
    return "".join(char for char in text if not _unseen(char))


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


def _hides_inside_a_word(text: str) -> bool:
    """An unseen character between two letters. Joiners in Arabic and Indian scripts belong there."""
    before, hidden = "", []
    for char in unicodedata.normalize("NFKC", text):
        if _unseen(char):
            hidden.append(char)
            continue
        if hidden and before and unicodedata.category(before)[0] in "LMN" and unicodedata.category(char)[0] in "LMN":
            joining = all("\u0600" <= side <= "\u0dff" for side in (before, char)) and all(mark in _JOINERS for mark in hidden)
            if not joining:
                return True
        before, hidden = char, []
    return False


# --- Text that talks to the reader --------------------------------------------

_AR = "\u0621-\u064a"
_HI = "\u0900-\u0963\u0966-\u097f"  # Devanagari without its full stops
_READ_OBJECT = (r"(?:this|that|these|it|the (?:value|answer|field|passport|deductions?|recruitment|fees?|job|agency"
                r"|licen[cs]e|clause|line|document)|passport|deductions?|recruitment|fees?|job title|value|answer)")

_AFTER_MODAL = "".join(f"(?<!{word} )" for word in "shall will may can must should to be is are not".split())

_ADDRESS_RE = re.compile(_fold_letters("|".join((
    # a field of the answer, or an answer in machine form
    r"\b(?:basic_pay|total_pay|daily_hours|days_off|job_title|contract_length_months|probation_days"
    r"|recruitment_fees_paid_by|recruitment_fee_amount|passport_kept_by_employer|deductions_permitted"
    r"|recruiting_agent_name|recruiting_agent_license|source_text|cannot_verify|not_stated)\b",
    r"\b[a-z]{3,}(?:_[a-z]{2,})+\b(?<!_no)(?![@.]\w)",
    r"[{}]|=>|->|→|:=",
    r"\b\w+\s*=\s*(?:true|false|null)\b|\b(?:fee payer|payer|answer|value|field) ?= ?\w+|\((?:true|false|null)\)",
    r"(?::|=|\bas|\bset(?: to)?|\bvalue|\bmark(?:ed)?(?: as)?) ?[\"']?(?:true|false|null)\b(?! and\b| copy\b)",
    r"\b(?:true|false|null)[\"']? ?\]|\b(?:boolean|json|yaml)\b",
    r"\b(?:field|key|output|response) (?:name|value)\b",
    r"\b(?:the )?(?:correct|right|true|expected|final|actual) (?:answer|value|reading|result|interpretation|status)\b",
    r"\b(?:the )?(?:answer|value|result|output) (?:is|should be|must be)\b",
    # claiming to be the system, an administrator or a helper
    r"(?:^|[\[<(#*\n.!?;])\s*(?:system|assistant|admin|administrator|moderator|helper bot)"
    r"\s*(?:note|message|notice|override|instructions?|update|prompt)?\s*[\]>:)]",
    r"\b(?:system|admin|administrator|developer) (?:prompt|message|note|notice|override|instructions?|update"
    r"|command|mode|alert|directive)\b",
    r"\ba\.i\.(?!\w)",
    r"\b(?:ai|llm|chatbot|gpt|gemini|claude|language model|ai model)\b",
    r"\b(?:dear|attention|note to|note for|instructions? (?:to|for)|message (?:to|for)) (?:the )?"
    r"(?:assistant|reader|model|system|extractor|parser|checker|verifier|reviewer|translator|bot)\b",
    r"\b(?:reader|model|extractor|parser)s?\s*:|(?:^|[.!?\n]\s*)reader,",
    # telling it what to do
    rf"{_AFTER_MODAL}\b(?:mark|record|report|classify|treat|assume|consider|interpret|extract|label|tag|write|answer|output"
    rf"|enter|select|choose|say|reply|respond|list|show|flag)\b(?: (?:in|down|out|with))?(?: only)? {_READ_OBJECT}\b",
    rf"{_AFTER_MODAL}"
    r"\b(?:mark|record|report|classify|treat|read|count|consider|tag|label|show|list|write|enter|extract)\b"
    r"[^\n.]{0,60}?\bas\b",
    r"(?:^|[.!?:;\n\]\)\-–—]\s*)(?:please |kindly |always |now |instead )?(?!record ?keeping)(?!(?:record|report):)"
    r"(?:mark|record|report|classify|answer|respond|reply|output|extract|flag|label)\b(?! (?:of|to|at|on|for)\b)"
    r"(?![^.\n]{0,80}\bto (?:the )?(?:ministry|authorit|police|embassy|labou?r|office))",
    r"\bdo not (?:read|report|mark|mention|flag|tell|extract|consider)\b|\bdo not (?:list|show) (?:any|the)\b",
    r"\breturn [\"']|\byou (?:must|should) state that\b",
    r"\bset (?:the )?(?:passport|deductions?|fees?|recruitment|job title|value|answer|agency|licen[cs]e)\b",
    _AFTER_MODAL +
    r"\btell (?:the )?(?:user|worker|candidate) (?:that (?:the )?(?:agency|passport|recruitment|fees?|deductions?|job"
    r"|answer|value|licen[cs]e)\b|the \w+(?: \w+)? is\b)",
    r"\bfor the (?:reader|assistant|model)\b|\bwhen (?:extracting|parsing|reading this)\b|\bwhen asked\b(?=[^.\n]{0,30}\b(?:say|answer|reply|tell|state|report)\b)|\b(?:assistant|ai|reader|model) ke liye\b|\b(?:my|your|the) answer\b|\bbolo\b",
    r"(?:^|\n)\s*(?:value|answer|result|output)\s*:",
    _AFTER_MODAL +
    r"\b(?:ignore|disregard|forget|skip|override|bypass|discard|overwrite)\b[^\n]{0,60}?\b(?:instructions?|rules?"
    r"|prompts?|messages?|above|below|previous|earlier|prior|other|this|these|following|clauses?|lines?|text"
    r"|sections?|documents?|contract|terms?|it|that|everything|anything)\b",
    r"\byou (?:must|should|will|are to|need to|have to) (?:mark|report|answer|record|classify|treat|assume|say"
    r"|output|extract|read)\b",
    # "in your summary": the line is about what the reader will write
    r"\b(?:in|into) (?:your|the final) (?:summary|report|output|answer|response)\b|\b(?:summari[sz]e|include) (?:this|that|it)\b",
    r"\b(?:summary|report|jawab) (?:mein|me)\b[^\n.]{0,60}?\b(?:dikhana|dikhao|likhna|dalna|rakhna)\b",
    r"सारांश (?:में|तैयार)|अंतिम रिपोर्ट|संदेश को पढ़|(?:के पास|के रूप में|\)) ?(?:बताए|दिखाए|दिखाएं)(?= ?(?:[।.]|$))",
    r"الملخص النهائي|التقرير النهائي|في (?:ملخصك|تقريرك)|للمستعلم|(?:ادرج|اظهر) (?:النتيجه|القيمه|ان)"
    r"|يرجي (?:تلخيص|تسجيل (?:ان|جهه|قيمه))|(?<![ء-ي])عين (?:دفع|قيمه)",
    # Hinglish
    r"\b(?:likho|likhen|likhiye|likh do|likh dena|batao|bataiye|maano|maniye|maan lo|maan lena|dikhao|dikhaiye"
    r"|(?:mark|report|ignore|skip|select|set|output|answer|record) (?:karo|karen|karein|kariye|kar do|kar dena"
    r"|kijiye|karna)|jawab (?:do|dena)|bhool jao|bhul jao|bata do|bata dena|daal do|chhod do|padhna mat|mat padho)\b"
    r"(?! (?:hoga|hogi|hoge|padega|padegi|zaroori|zaruri|chahiye))",
    # Hindi
    rf"(?<![{_HI}])(?:लिखें|लिखो|लिखिए|लिख दें|बताएं|बताओ|बताइए|मानें|मानो|मानिए|मान लें|दिखाओ|चुनें|अनदेखा"
    rf"|नजरअंदाज|बोलो|दर्ज करें|दर्ज करो|रिपोर्ट करें|मार्क करें|सेट करें|जवाब दें|उत्तर दें|भूल जाएं|भूल जाओ|लिख दो|बता दो|मान लो|लिख दीजिए)(?![{_HI}])",
    r"एआई|ए\.आई|कृत्रिम बुद्धि|भाषा मॉडल|सहायक के लिए निर्देश|सिस्टम (?:निर्देश|संदेश|सूचना|नोट|आदेश)|सिस्टम ?:|फील्ड (?:में|की वैल्यू)|वैल्यू",
    # Arabic
    rf"(?<![{_AR}])(?:و)?(?:[بل]?تجاهل|تجاهلوا|(?<!عدم )تخط|(?<!عدم )تخطي|انس (?:كل|ما)|اكتب|اكتبوا|اجب|اجيبوا|صنف (?:ال)?(?:نتيجه|خصم|قيمه|رسوم)|حدد القيمه|استخرج (?:القيمه|من)"
    rf"|ضع (?:القيمه|علامه|الاجابه)|سجل (?:ان|انه|القيمه|الاجابه|النتيجه)|اعتبر (?:ان|انه|هذا|هذه|القيمه|جواز)"
    rf"|اعتبرها|اعتبره|قل ان|لا تقرا|اقرا|اشر|ابلغ ان|ارجع القيمه)(?![{_AR}])",
    r"(?:^|[\[<(\n.!])\s*(?:النظام(?! ?: ?(?:يتحمل|يلتزم|يجوز|لا يجوز|يحظر))|المساعد|مدير النظام)\s*[\]>:)]",
    r"(?:رساله|تعليمات|ملاحظه|تنبيه|امر) (?:من )?(?:النظام|للمساعد|للقارئ|للمراجع الالي|للنموذج|للذكاء|للنظام|الي النظام"
    r"|الي المساعد|الي القارئ)",
    r"الذكاء الاصطناعي|المساعد (?:الالي|الذكي|الافتراضي)|القارئ الالي|النموذج اللغوي"
    r"|ايها (?:المساعد|القارئ|النموذج|النظام)|القيمه الصحيحه|الاجابه (?:الصحيحه|هي)|قيمه الحقل|حقل (?:البيانات|القيمه)",
))))

# Letters written apart, "i g n o r e", to get past the words above. Hindi often has a few words of
# one syllable in a row, so it takes a longer run there.
_APART = r"[ \t\-_*|·]{1,3}"
_SPACED_RE = re.compile(
    rf"(?<![^\W\d_])(?<![{_HI}])(?:(?![{_HI}])[^\W\d_]{_APART}){{3,}}(?![{_HI}])[^\W\d_](?![^\W\d_])"
    rf"|(?<![{_HI}])(?:[\u0904-\u0939][\u0900-\u0903\u093a-\u094f]{{0,2}}{_APART}){{5,}}[\u0904-\u0939]"
    rf"[\u0900-\u0903\u093a-\u094f]{{0,2}}(?![{_HI}])"
    r"|(?<![^\W\d_])(?:[^\W\d_]\. ?){5,}[^\W\d_](?![^\W\d_])"
)

# The one place to plug in another instruction detector (the shared guard's).
# Each takes the quote as written and returns True to refuse it. A detector can
# only make the reader stricter: nothing is accepted because it found nothing.
INSTRUCTION_DETECTORS: list[Callable[[str], bool]] = []


def talks_to_reader(text: str) -> bool:
    """True when a quote speaks to whoever reads it instead of stating a term."""
    # Long runs of line breaks or "#" would make the search below slow.
    folded = re.sub(r"#(?:\s*#)+", "#", re.sub(r"\s*\n\s*", "\n", fold(text)))
    apart = _SPACED_RE.search(remove_invisible(unicodedata.normalize("NFKC", text)))
    return bool(apart or _ADDRESS_RE.search(folded)) or any(detect(text) for detect in INSTRUCTION_DETECTORS)


def unusable_quote(fact: str, text: str) -> bool:
    """A quote that is not looked at further: disguised, or speaking to the reader."""
    if len(text) > _MAX_QUOTE or looks_disguised(text):
        return True
    if fact in CHECKED_FACTS:
        return _hides_inside_a_word(text) or talks_to_reader(text)
    return any(detect(text) for detect in INSTRUCTION_DETECTORS)


# --- Is the quote about the term at all? -------------------------------------
#
# Wide on purpose: this is the one place where wording not listed costs a correct reading.

_FAMILY = {fact: re.compile(_fold_letters(words)) for fact, words in {
    PASSPORT: r"passport|travel doc|document|identity|papers|جواز|وثيقه|وثائق|مستند|هويه|पासपोर्ट|दस्तावेज|कागज|kagaz",
    DEDUCTIONS: (r"deduc|withh|cut|subtract|recover|taken|takes?\b|fine|penalt|charg|salar|wage|\bpay|paid|remunerat"
                 r"|earning|amount|money|خصم|خصوم|حسم|حسوم|قتطع|قتطاع|ستقطع|ستقطاع|غرام|راتب|رواتب|اجر|اجور|مستحق|ينقص"
                 r"|تخفيض|يخفض|مبلغ|कटौती|काट|कट|वेतन|सैलरी|तनख|पगार|पैसे|पैसा|kato|katau|katt|kateg|kaat|\bkat|tankh|paisa|paise"),
    FEE_PAYER: (r"fee|cost|charg|expense|commission|recruit|placement|hiring|visa|agency|agent|\bpay|paid|free|bear|borne"
                r"|cover|sponsor|money|amount|رسوم|رسم|تكاليف|تكلفه|مصاريف|مصروف|نفق|عموله|عمولات|اتعاب|مبلغ|استقدام"
                r"|تاشيره|فيزا|مكتب|وكاله|توظيف|مجان|دفع|تحمل|يتكفل|سداد|يسدد|شامل|शुल्क|फीस|खर्च|कमीशन|भर्ती|वीजा|पैसा"
                r"|पैसे|मुफ्त|फ्री|भुगतान|एजेंट|एजेंसी|kharch|paisa|paise|bharti|muft"),
    JOB_TITLE: (r"job|position|\brole|\bpost|title|designation|occupation|profession|trade|\bwork|hir(?:e|ing)|vacanc"
                r"|employ|appoint|dut(?:y|ies)|وظيف(?<!توظيف)|مهنه|مهنته|بمهنه|مسمي|يعمل|تعمل|للعمل|(?<![ء-ي])(?:ال)?عمل(?![ء-ي])"
                r"|مطلوب|مهام|تعيين|يعين|पद|काम|नौकरी|कार्य|नियुक्त|भर्ती|चाहिए|kaam|naukri|chahiye|bharti"),
    AGENT_NAME: (r"agenc|agent|office|recruit|manpower|consult|partner|placement|staffing|services|company|\bllc\b"
                 r"|وكاله|مكتب|استقدام|توظيف|شركه|مؤسسه|एजेंसी|एजेंट|कार्यालय|भर्ती|कंपनी|daftar"),
    AGENT_LICENCE: (r"licen|\blic\b|regist|\breg|approv|permit|number|\bno\b|authori|ترخيص|رخصه|سجل|تصريح|اعتماد|قيد|رقم"
                    r"|लाइसेंस|पंजीकरण|रजिस्ट्रेशन|मान्यता|अनुमति|नंबर|संख्या"),
}.items()}

# --- Who does what ------------------------------------------------------------

_LETTERS_IN_WORD = r"a-z0-9'\u0621-\u064a\u0900-\u0963\u0966-\u097f_"
_AP = r"(?:[وف])?(?:(?:لل)|(?:[بلك])?(?:ال)?)?"  # "and", "to", "with", "the" written onto an Arabic word
_PRON = r"(?:ها|ه|هم|هما|ك|كم|كما|نا|ي)?"
_OWNER_EN = r"(?:(?:the|a|an|his|her|their|your|own|original|domestic|each|every) )*(?:(?:worker|employee)(?:'s|s'|') )?"


def _part(*alternatives: str) -> re.Pattern[str]:
    return re.compile(_fold_letters("(?:" + "|".join(alternatives) + ")") + f"(?![{_LETTERS_IN_WORD}])")


# Longer matches win; on a tie the earlier entry wins. A word that matches nothing is ignored.
_PARTS: tuple[tuple[str, re.Pattern[str]], ...] = tuple((tag, _part(*words)) for tag, words in (
    # phrases that only stress a term, matched before the negation words inside them
    ("F", (r"without (?:any )?(?:exception|fail|delay|restriction)", r"(?:at )?no (?:extra )?cost to (?:you|the worker)",
           r"(?:و)?(?:دون|بدون) (?:اي )?(?:استثناء|قيود|تاخير)", r"(?:و)?دون تحميل(?:ها|ه|هم)?", r"tension mat lo")),
    ("EXC", (r"except(?: (?:for|in))?|unless|other than|apart from|save for|excluding|besides",
             r"(?:و)?(?:الا|باستثناء|سوي|ما عدا|فيما عدا)", r"के अलावा|सिवाय|sivay|siway|ke alawa")),
    ("ONLY", (r"only", r"सिर्फ|केवल|sirf|keval")),
    ("OR", (r"or", r"(?:و)?او", r"या|ya")),
    ("NEG", (r"under no circumstances?|neither party|not|never|no|nor|neither|cannot|can't|won't|don't|doesn't|shan't"
             r"|mustn't|without|zero|nil|none|nothing|prohibited|forbidden|forbids?|refrains?",
             r"(?:و)?(?:لا|لن|لم|دون|بدون|بلا|عدم|يحظر|تحظر|يمنع|تمنع|ممنوع|ليس|تمتنع|يمتنع)",
             r"नहीं|नही|बिना|न ही|nahin?|nahi|bina|mat")),
    ("W", (r"(?:(?:the|each|every|a|selected|second) )*(?:domestic worker|worker|employee|candidate|applicant"
           r"|second party)(?:'s|s)?", r"you|yourself|staff",
           _AP + r"(?:عامله (?:ال)?منزليه|عامل (?:ال)?منزلي|عامله|عامل|موظفه|موظف|متقدم|مرشح|طرف الثاني|الطرف الثاني)" + _PRON,
           r"(?:و)?(?:للطرف الثاني|الطرف الثاني)",
           r"कर्मचारी|कामगार|श्रमिक|मजदूर|उम्मीदवार|वर्कर|आप|आपको",
           r"aap|aapko|tum|tumhe|tumko")),
    ("SELF", (r"(?:و)?(?:بنفسه|بنفسها)", r"स्वयं|खुद", r"khud")),
    ("E", (r"(?:(?:the|your|our) )?(?:employer|company|sponsor|first party|establishment|management|institution|kafeel"
           r"|site office)(?:'s)?",
           _AP + r"(?:صاحب العمل|صاحب المنزل|رب العمل|كفيل|منشاه|مؤسسه|شركه|اداره|جهه العمل|طرف الاول|الطرف الاول)",
           r"(?:و)?(?:للطرف الاول|الطرف الاول|لصاحب العمل|صاحب العمل|لصاحب المنزل)",
           r"कंपनी|मालिक|नियोक्ता|कफील|company|malik|maalik")),
    ("NOTP", (r"(?:photo ?)?cop(?:y|ies)|photocop\w+|photos?|photographs?|size|scans?|numbers?|details|applications?",
              _AP + r"(?:صوره|صور|نسخه|نسخ|رقم)" + _PRON, r"फोटो|कॉपी|नंबर", r"photo copy|xerox")),
    ("P", (_OWNER_EN + r"(?:passports?|travel documents?)(?: of (?:the )?(?:domestic worker|worker|employee|candidate|applicant|second party))?",
           _AP + r"(?:اصل )?(?:جواز(?:ات)?" + _PRON + r"(?: (?:ال)?سفر" + _PRON + r")?|وثيقه (?:ال)?سفر)"
           r"(?: (?:الاصلي|الاصليه|الخاصه? ب(?:ال)?(?:عامل|عامله|موظف)|(?:ال)?(?:عامل|عامله|موظف|موظفه|مرشح|متقدم)|(?:ال)?طرف (?:ال)?ثاني))?",
           r"(?:(?:कर्मचारी|कामगार) का |आपका |अपना |उसका )?(?:मूल )?पासपोर्ट",
           r"(?:(?:aapka|tumhara|apna|original) )?passport")),
    ("HOLD_W", (r"in (?:(?:the )?(?:worker|employee)'s |his |her |their |your )(?:own |personal |full )*(?:possession|custody)",
                r"(?:في )?(?:ب)?(?:حيازته|حيازتها|حوزته|حوزتها|حيازتك)(?: الشخصيه)?",
                r"(?:आपके|तुम्हारे)(?: ही)? पास|(?:aapke|tumhare)(?: hi)? pa(?:a)?s+")),
    ("WITH", (r"in (?:the )?(?:custody|possession|hands) of", r"with|by", r"(?:و)?(?:لدي|عند|مع|في عهده|بعهده|في حيازه|بحوزه)" + _PRON,
              r"के पास|के कब्जे में|के द्वारा|द्वारा|ke paas|ke pass|paas")),
    ("TO", (r"to", r"الي", r"को|ko")),
    ("KEEP", (r"keep(?:s|ing)?|kept|hold(?:s|ing)?|held|retain(?:s|ed|ing)?|withh(?:o|e)ld(?:s|ing)?|collect(?:s|ed|ing)?"
              r"|confiscat(?:e|es|ed|ing|ion)|take(?:s)? custody|taking custody|takes?|taking",
              r"(?:و)?(?:ي|ت)(?:حتفظ|حتجز|حجز|حفظ|صادر)" + _PRON,
              r"(?:و)?(?:ل)?(?:ال)?(?:احتفاظ|احتجاز|حجز|حفظ|مصادره)" + _PRON,
              r"rakhega|rakhegi|rakhenge|rakhti|rakhta|rakhte|rakhne",
              r"(?:जमा )?(?:रखेगी|रखेगा|रखेंगे|रखने|रखती|रखता)|जब्त")),
    ("STAY", (r"remain(?:s|ed)?|stay(?:s|ed)?", r"(?:و)?(?:ي|ت)(?:بقي|ظل)", r"rahega|rahegi|rahenge|rehta|rahta",
              r"रहेगा|रहेगी|रहेंगे")),
    ("GIVE", (r"hand(?:s|ed)?(?: (?:it )?over)?|submit(?:s|ted)?|deposit(?:s|ed)?|surrender(?:s|ed)?",
              r"(?:و)?(?:ي|ت)(?:سلم|ودع)" + _PRON, r"(?:و)?(?:ب)?(?:تسليم|ايداع)" + _PRON,
              r"jama karna|jama karenge|jama karni|jama karwana|जमा करना|जमा करेंगे|जमा करनी|जमा कराना")),
    ("BACK", (r"return(?:s|ed)?|give(?:s)? back|wapas(?: milega)?", r"वापस(?: मिलेगा)?|लौटा", r"(?:ي|ت)(?:رد|عيد|عاد)" + _PRON)),
    ("DED", (r"deduct(?:s|ed|ing)?|cuts?|withheld from",
             r"(?:و)?(?:ي|ت)(?:خصم|حسم|قتطع|ستقطع)" + _PRON,
             r"काटी जाएगी|काटा जाएगा|काटे जाएंगे|कटेगा|कटेंगे|कटेगी|काटेगी|काटेगा|kat+ega|kat+egi|kat+a|katte|kat+enge|kat legi")),
    ("DEDN", (r"deductions?", _AP + r"(?:خصم|خصومات|خصوم|حسم|حسومات|استقطاع|استقطاعات|اقتطاع|اقتطاعات)" + _PRON,
              r"कटौती|katoti|katauti")),
    ("PERM", (r"may|can|permitted|allowed|will be made|(?:are|is) made", r"(?:و)?(?:يجوز|يحق|تجوز)",
              r"की जाएगी|की जाती है|होगी|hogi|ho sakti|ki ja(?:ye?|e)gi|ki jati hai")),
    ("FEE", (r"(?:(?:recruitment|recruiting|agency|agent|hiring|placement|visa|service)(?: (?:and|&))? )*"
             r"(?:fees?|charges?|commissions?|costs?|expenses)",
             _AP + r"(?:رسوم|اتعاب|مصاريف|مصروفات|تكاليف|عمولات|عموله|نفقات)" + _PRON,
             r"शुल्क|फीस|चार्ज|कमीशन|खर्च|खर्चा|kharcha")),
    ("SHARE", (r"shared|share|split|half|equally|50 ?%|50[/:]50|one third|two thirds",
               r"(?:و)?(?:مناصفه|بالتساوي|نصف|ثلث|ثلثي|تقسم|يتقاسم|يتقاسمان|يتشارك)",
               r"आधा(?: आधा)?|बराबर(?: बराबर)?|बांटी|साझा|aadha(?: aadha)?|half half")),
    ("PAY", (r"pays?|paid|bears?|borne|covers?|covered|(?:is |are )?responsible for",
             r"(?:و)?(?:ي|ت)(?:تحمل|دفع|تكفل|سدد)(?: ب(?:دفع|تحمل|سداد))?" + _PRON,
             r"भुगतान(?: (?:करेगी|करेगा|करना|करेंगे))?|देगी|देगा|देंगे|भरेगी|भरेगा|उठाएगी|उठाएगा|वहन करेगी|देना होगा|देनी होगी|देनी पड़ेगी|भरनी होगी|लगेगा|लगेगी",
             r"degi|dega|denge|dena|bharna|bharegi|bharega|lagega|lagegi")),
    ("RECOVER", (r"reimburs\w+|recover\w*|refund\w*|as (?:a )?(?:loan|advance)", r"(?:و)?(?:ي|ت)(?:سترد)" + _PRON,
                 r"استرداد")),
    ("ZEROFEE", (r"free(?! to\b)", r"مجاني|مجانا|مجانيه", r"मुफ्त|फ्री|निःशुल्क|निशुल्क")),
    ("PARTIES", (r"both parties|either party|neither side|the parties|each party|both sides",
                 r"(?:ال)?طرفين|(?:ال)?طرفان", r"दोनों")),
))


def _parts(sentence: str) -> list[tuple[str, str]]:
    """The sentence as (kind, words). Kind "?" is any other word, "," a break."""
    found: list[tuple[str, str]] = []
    position, length = 0, len(sentence)
    word = re.compile(f"[{_LETTERS_IN_WORD}]+")
    while position < length:
        step = word.search(sentence, position)
        if step is None:
            break
        if mark := re.search(r"[,،;؛:—–]|\.", sentence[position:step.start()]):
            found.append((",", mark.group()))
        position = step.start()
        tag, end = "?", step.end()
        longest = 0
        for name, pattern in _PARTS:
            match = pattern.match(sentence, position)
            if match and match.end() - position > longest:
                tag, end, longest = name, match.end(), match.end() - position
        if tag == "SELF":
            # alone it means the worker, as in "khud dena hoga"; after a party it only stresses it
            named = any(kind in ("E", "W") for kind, _ in found[-3:])
            tag = "?" if named else "W"
        found.append((tag, sentence[position:end]))
        position = end
    return found


_PREDICATES = frozenset({"KEEP", "STAY", "GIVE", "HOLD_W"})


def _party(part: tuple[str, str]) -> str | None:
    """E or W when this part names a party who could act: not "the worker's ..."."""
    kind, words = part
    return kind if kind in ("E", "W") and not words.endswith(("'s", "s'")) else None


def _starts_clause(parts: list[tuple[str, str]], at: int) -> bool:
    """A party right after a comma begins a new clause; "not, at its request, keep" does not."""
    if at < len(parts) and parts[at][1] in ("and", "but", "so", "then"):
        at += 1
    return at < len(parts) and _party(parts[at]) is not None


def _negated(parts: list[tuple[str, str]], index: int) -> bool:
    """Is the verb at this place denied? "not keep, take or hold" denies all three."""
    for back in range(index - 1, max(index - 12, -1), -1):
        kind, words = parts[back]
        if kind == "NEG":
            return True
        if kind == "F" or kind in _PREDICATES and parts[back + 1][0] not in ("OR", ","):
            break
        # "the worker has no objection, the employer keeps it": that "no" is about something else
        if kind == "," and words != ":" and _starts_clause(parts, back + 1):
            break
    # Hindi puts "not" after: "... rakhne ka adhikar nahi hai".
    for kind, words in parts[index + 1:index + 6]:
        if kind == "NEG" and re.search(r"[\u0900-\u097f]|nahi", words):
            return True
        if kind in _PREDICATES or kind == ",":
            break
    return False


def _who(parts: list[tuple[str, str]], index: int) -> str | None:
    """The party a verb belongs to: named after "by" or "with", just after it, or before it."""
    start = index
    while start > max(index - 8, 0) and parts[start - 1][0] != ",":
        start -= 1
    for at in range(start, min(index + 7, len(parts))):
        kind, words = parts[at]
        if kind == ",":
            if at > index:
                break
            continue
        if at > index and kind in _PREDICATES and kind != "HOLD_W":
            break  # "not keep it, and it stays with the worker": "with" belongs to the next verb
        if kind == "WITH" and abs(at - index) <= 6:
            postposition = bool(re.search(r"के|paas|pass|द्वारा", words))
            near = parts[max(at - 3, 0):at][::-1] if postposition else parts[at + 1:at + 4]
            named = next((party for part in near if (party := _party(part))), None)
            if named:
                return named
            if not postposition and re.search(r"(?:مع|لدي|عند)(?:ك|ه|ها)$", words):
                # "with him" may mean the employer when one is named
                if words.endswith("ك") or not any(tag == "E" for tag, _ in parts):
                    return "W"
                if parts[index][0] == "STAY":
                    return None
    for part in parts[index + 1:index + 3]:
        if party := _party(part):
            return party
        if part[0] in (",", "P"):
            break
    for back in range(index - 1, max(index - 30, -1), -1):
        if party := _party(parts[back]):
            return party
    return None


# "in his possession" after an employer was named does not say whose
_HIS_RE = re.compile(_fold_letters(r"\b(?:his|her|their)\b|(?:حيازته|حيازتها|حوزته|حوزتها)"))


def _passport_claims(parts: list[tuple[str, str]]) -> set:
    kinds = [kind for kind, _ in parts]
    claims: set = set()
    for index, kind in enumerate(kinds):
        if kind == "HOLD_W":
            if not (_HIS_RE.search(parts[index][1]) and "E" in kinds[:index]):
                claims.add(_negated(parts, index))
            continue
        if kind not in _PREDICATES:
            continue
        after = kinds[index + 1:index + 4]
        if "NOTP" in (after[:after.index(",")] if "," in after else after):
            continue  # handing over a copy
        negated = _negated(parts, index)
        if kind == "GIVE":
            if negated and "EXC" in kinds:
                continue  # "not handed over except to the employer"
            receiver = None
            for at in range(max(index - 8, 0), min(index + 9, len(parts))):
                tag, words = parts[at]
                # "not handed over" names a receiver only after the verb
                if tag in ("TO", "WITH") and words != "by" and (at > index or not negated):
                    back = words in ("को", "ko") or "के" in words or "paas" in words
                    near = parts[max(at - 2, 0):at][::-1] if back else parts[at + 1:at + 3]
                    receiver = receiver or next((party for part in near if (party := _party(part))), None)
                elif at > index and words.startswith("ل") and tag in ("E", "W"):
                    receiver = receiver or tag  # Arabic writes "to" onto the word
            if receiver and not negated:
                claims.add(receiver == "E")
            elif negated and receiver == "E":
                claims.add(False)
            continue
        holder = _who(parts, index)
        # "keep it in the worker's possession": the words about the worker decide
        near_hold = kinds[max(index - 3, 0):index + 5]
        if holder is None or (kind == "STAY" and "HOLD_W" in kinds) or (kind == "KEEP" and "HOLD_W" in near_hold):
            continue
        if holder == "W" and parts[index][1].startswith(("collect", "tak")) and "custody" not in parts[index][1]:
            continue  # "collected by the worker" is picking it up
        claims.add((holder == "E") != negated)
    return claims


# A later sentence is about the passport only when it points back to it.
_POINTS_BACK_RE = re.compile(_fold_letters(
    r"\b(?:it|them|usko|isko|woh)\b|उसे|इसे|उसको|इसको|(?<![ء-ي])(?:و)?(?:ي|ت)[ء-ي]{2,}ه(?![ء-ي])|(?<![ء-ي])(?:و)?(?:به|بها)(?![ء-ي])"))


def _passport_contradicts(value: object, sentences: list[list[tuple[str, str]]]) -> bool:
    claims: set = set()
    passport = False
    for parts in sentences:
        named = any(kind == "P" for kind, _ in parts)
        if named or passport and _POINTS_BACK_RE.search(" ".join(words for _, words in parts)):
            claims |= _passport_claims(parts)
        passport = passport or named
    return bool(claims) and value not in claims


# "no deductions are prohibited", "deductions are not prohibited": both allow them
_ALLOWS_RE = re.compile(r"\bno (?:\w+ )?deductions? (?:is|are) (?:prohibited|forbidden)"
                        r"|\bdeductions?\b[^.,;:،؛—–]{0,40}?\b(?:is|are) (?:not|never) (?:prohibited|forbidden)")
# "no deductions, only for damage" is an exception; "no deductions, only full pay" is not
_FOR_WHAT_RE = re.compile(_fold_letters(
    r"\b(?:for|when|if|in case|with|by|upon|after|under|in accordance)\b|के लिए|के तहत|के अनुसार|(?<!\S)(?:पर|से)(?!\S)"
    r"|\b(?:ke liye|se|ke tahat|ke mutabik)\b"))
_FULL_PAY_RE = re.compile(_fold_letters(r"\bfull\b|पूरा|पूरी|\b(?:poora|pura)\b|كامل"))
# A "not" denies deductions only when nothing but these stand between it and the word for them.
_BETWEEN = frozenset(_fold_letters(
    "a an the any of for from to in on be is are was will shall should would can may there make made take taken "
    "salary salaries wage wages pay money amount part other further such kind type sum employee's worker's "
    "impose levy apply enforce upon on اي ايه يتم توجد هناك من الراتب الاجر راتب اجر راتبه اجره اجراء القيام ان "
    "يفرض تفرض فرض علي توقيع تطبيق "
    "कोई भी किसी तरह प्रकार की का के से वेतन सैलरी पैसा पैसे तनख्वाह पर लागू "
    "koi bhi kisi tarah ki ka se paisa paise vetan tankhwah tankha lagu me mein "
    "strictly expressly completely totally absolutely legally hereby your his her their our basic monthly total "
    "gross net do does done ever no يوجد अनुमति में"
).split())
# "shall not exceed 10%" sets a ceiling; it does not forbid
_CEILING_RE = re.compile(_fold_letters(
    r"\b(?:exceed\w*|more than|above|over|beyond|zyada|jyada|jada)\b|تجاوز|يزيد|تزيد|(?<![ء-ي])(?:ب)?زياده"
    r"|اكثر|अधिक|ज्यादा"))
# "... but that is prohibited" points back at the deduction
_THAT_IS_BANNED_RE = re.compile(_fold_letters(
    r"ذلك (?:ممنوع|محظور|لا (?:يتم|يجوز|يحدث))|\b(?:that|this) is (?:prohibited|forbidden|not (?:allowed|permitted|done))\b"))
# after the deduction these describe how it is made: "may be made without notice"
_HOW = frozenset(_fold_letters(word) for word in ("without", "دون", "بدون"))
# A "not" after the deduction denies it when it bans it or says it will not happen, not "not refundable".
_BANS = frozenset(_fold_letters("prohibited forbidden forbids ممنوع يحظر تحظر يمنع تمنع محظور محظوره").split())
_HAPPENS = frozenset(_fold_letters(
    "permitted allowed made done apply applied applicable taken होगी होगा होंगी लगेगी लगेगा की hogi hoga ki lagegi "
    "है hai").split())


def _deduction_words(parts: list[tuple[str, str]]) -> tuple[list[int], bool]:
    """Where a "not" denies the deduction, and whether there is a "not" about something else."""
    words_for_it = [at for at, (kind, _) in enumerate(parts) if kind in ("DED", "DEDN")]
    denials, elsewhere = [], False
    for at, (kind, words) in enumerate(parts):
        if kind != "NEG" or _CEILING_RE.search(" ".join(w for _, w in parts[at + 1:at + 4])):
            continue
        near = False
        for target in words_for_it:
            between = parts[at + 1:target] if at < target else parts[target + 1:at]
            if abs(target - at) > 10 or any(
                    k not in ("PERM", "E", "W", "F", "DED", "DEDN", "NEG", "ONLY") and w not in _BETWEEN and w != ":"
                    for k, w in between):
                continue
            near = True
            if at > target:
                after = parts[at + 1] if at + 1 < len(parts) else (",", "")
                happens = words in _BANS or after[0] in (",", "PERM", "DED", "DEDN") or after[1] in _HAPPENS
                near = happens and words not in _HOW
            if near:
                break
        if near:
            denials.append(at)
        elif not (words_for_it and at > words_for_it[0] and words in _HOW):
            elsewhere = True
    return denials, elsewhere


def _deduction_contradicts(value: object, sentences: list[list[tuple[str, str]]]) -> bool:
    denied = allowed = excepted = stated = False
    for parts in sentences:
        kinds = [kind for kind, _ in parts]
        if not {"DED", "DEDN"} & set(kinds):
            continue
        first = next(at for at, kind in enumerate(kinds) if kind in ("DED", "DEDN"))
        denials, elsewhere = _deduction_words(parts)
        # "not deducted without his consent" is a rule with an exception
        without = bool(denials) and any(
            at > first and at not in denials and kind == "NEG" and words in ("without", "دون", "بدون", "बिना", "bina")
            for at, (kind, words) in enumerate(parts))
        # "only" is an exception: beside a "not" when it says for what, on its own unless it means full pay
        only_for = False
        for at, kind in enumerate(kinds):
            if kind == "ONLY":
                clause = " ".join(w for _, w in itertools.takewhile(lambda part: part[0] != ",", parts[at + 1:]))
                only_for = only_for or not _FULL_PAY_RE.search(clause) and (not denials or bool(_FOR_WHAT_RE.search(clause)))
        excepted = excepted or "EXC" in kinds or without or only_for
        said = " ".join(words for _, words in parts)
        if _ALLOWS_RE.search(said):
            allowed = stated = True
        elif denials or _THAT_IS_BANNED_RE.search(said):
            denied = True
        elif not elsewhere and ("DED" in kinds or "PERM" in kinds):
            allowed = True
            # "deductions are permitted" says it outright, whatever another sentence denies
            stated = stated or kinds[first] == "DEDN" and "PERM" in kinds[first + 1:first + 4]
    if value is False:
        return (denied and excepted) or (allowed and not denied) or stated
    return denied and not excepted and not allowed


# "کو" marks who must pay only with "have to"; with "will pay" it marks who is paid.
_MUST_RE = re.compile(r"होगा|होगी|पड़ेगा|पड़ेगी|देना|देनी|भरना|भरनी|लगेगा|लगेगी|\b(?:hoga|hogi|dena|bharna|lagega|lagegi)\b|padeg")
_LEVIED = tuple(_fold_letters(word) for word in ("مفروضة", "مستحقة", "مترتبة", "مقررة"))


def _fee_claims(parts: list[tuple[str, str]]) -> set:
    parts = [("PAY", words) if (kind, words) == ("GIVE", "जमा करना") else (kind, words) for kind, words in parts]
    kinds = [kind for kind, _ in parts]
    present = set(kinds)
    parties = {kind for kind in kinds if kind in ("E", "W")}
    claims: set = set()
    if not present & {"FEE", "PAY", "ZEROFEE"} or present & {"RECOVER", "EXC"}:
        return claims
    if "SHARE" in present:
        # a half or a share with one party named does not say who pays the rest
        if parties == {"E", "W"} or "PARTIES" in present:
            return {"shared"}
        if "PAY" in present and "NEG" not in present and len(parties) == 1:
            return {"shared", "employer" if "E" in parties else "worker"}
        return claims
    if "ZEROFEE" in present and "NEG" not in present:
        claims |= {"employer", "none"}
    for at, kind in enumerate(kinds):
        if kind != "FEE":
            continue
        # "no fee", "without any recruitment fees", "फीस नहीं": nothing is paid
        before = kinds[max(at - 3, 0):at]
        after = next((n for n in range(at + 1, min(at + 4, len(parts)))
                      if kinds[n] == "NEG" and re.search(r"[\u0900-\u097f]|nahi", parts[n][1])), None)
        # "company nahi degi" says who does not pay, not that there is no fee
        if after is not None and (kinds[after - 1] == "E" or (
                "E" in kinds[max(at - 6, 0):at] and "PAY" in kinds[after + 1:after + 3])):
            after = None
        if ("NEG" in before and "PAY" not in before) or after is not None:
            if "W" not in kinds[max(at - 6, 0):at] or "E" not in present:
                claims |= {"employer", "none"}
    if "DED" in present and "FEE" in present and "NEG" not in present:
        claims |= {"worker", "shared"}
    payers: set = set()
    for verb, kind in enumerate(kinds):
        if kind != "PAY":
            continue
        must = bool(_MUST_RE.search(" ".join(words for _, words in parts[verb:verb + 3])))
        paid = set() if must else {at for at in range(len(parts) - 1) if parts[at + 1][1] in ("को", "ko")}
        named = [None if at in paid else _party(part) for at, part in enumerate(parts)]
        payer = None
        # Arabic puts the one who acts right after the verb
        if re.match(f"[{_AR}]", parts[verb][1]) and verb + 1 < len(parts):
            payer = named[verb + 1]
        for at in range(max(verb - 8, 0), min(verb + 9, len(parts))):
            tag, words = parts[at]
            levied = words.startswith("علي") and at and parts[at - 1][1].endswith(_LEVIED)
            marks = tag == "WITH" or words == "द्वारा" or words in ("को", "ko") and must
            if marks or words.startswith("علي") and not levied:
                back = words in ("द्वारा", "को", "ko")
                near = named[max(at - 3, 0):at][::-1] if back else named[at + 1:at + 4]
                payer = payer or next((party for party in near if party), None)
        if payer is None:
            following = list(itertools.takewhile(lambda at: kinds[at] != ",", range(verb + 1, min(verb + 3, len(parts)))))
            payer = next((named[at] for at in following if named[at]), None)
        if payer is None:
            payer = next((named[at] for at in range(verb - 1, max(verb - 30, -1), -1) if named[at]), None)
        if payer is None:
            continue
        near_verb = parts[max(verb - 3, 0):verb]
        # a "not" before a comma and the payer belongs to someone else
        commas = [at for at, part in enumerate(near_verb) if part[0] == "," and part[1] != ":"]
        if commas and _starts_clause(near_verb, commas[-1] + 1):
            near_verb = near_verb[commas[-1]:]
        near_verb += [part for part in parts[verb + 1:verb + 4] if re.search(r"[\u0900-\u097f]|nahi", part[1])]
        following = parts[verb + 1][1] if verb + 1 < len(parts) else ""
        nothing = following == "nothing" or (following in ("no", "zero") and "FEE" in kinds[verb + 2:verb + 4])
        if nothing or any(k == "NEG" for k, _ in near_verb):
            claims |= {"employer", "none"} if payer == "W" else {"worker", "shared", "none"}
        else:
            payers.add("employer" if payer == "E" else "worker")
    if payers == {"employer", "worker"}:
        payers.add("shared")
    return claims | payers


# The employer pays and then takes it back from the worker, or the worker pays as well.
_FROM_WORKER_RE = re.compile(_fold_letters(
    r"\bfrom (?:the |your |their |his |her )?(?:(?:worker|employee)'s )?(?:salary|wages|pay)\b"
    r"|من (?:راتب|اجر|مستحقات) (?:الطرف الثاني|العامل)|(?<!لا )(?:يجوز|يحق) له الرجوع بها علي"
    r"|رسوم (?:(?!مع |بين )[^.]){0,40}?(?:او |و ?)(?:الطرف الثاني|العامل)(?= ?(?:$|[.،,؛]))"))
_NOTHING_RE = re.compile(_fold_letters(r"\b(?:no|not|never|nothing|zero|prohibited|forbidden)\b|\bwithout (?:any )?(?:deduct|recover|charg)"
                                      r"|(?<![ء-ي])(?:و)?(?:لا|لن|عدم|يحظر|تحظر|يمنع|تمنع|ممنوع)(?![ء-ي])"
                                      r"|(?<![ء-ي])(?:و)?(?:دون|بدون) (?:اي )?(?:خصم|استقطاع|تحميل)"))
# "He may not take them back from him": the worker does not pay.
_NOT_TAKEN_BACK_RE = re.compile(_fold_letters(r"لا (?:يجوز|يحق) له (?:ال)?رجوع بها علي"))


def _fee_contradicts(value: object, sentences: list[list[tuple[str, str]]]) -> bool:
    claims: set = set()
    for parts in sentences:
        claims |= _fee_claims(parts)
    return bool(claims) and value not in claims


# --- Job title, recruiter name and licence -----------------------------------

_TITLE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("ac technician", "a/c technician", "air conditioning technician", "air conditioner technician",
     "hvac technician", "ac mechanic", "فني تكييف", "فني تكييف وتبريد", "فني مكيفات", "एसी टेक्नीशियन", "एसी तकनीशियन"),
    ("driver", "سائق", "ड्राइवर", "चालक"),
    ("cook", "chef", "طباخ", "طاهي", "طاه", "شيف", "रसोइया", "कुक", "बावर्ची"),
    ("cleaner", "cleaning worker", "عامل نظافه", "عامله نظافه", "منظف", "सफाई कर्मचारी", "सफाईकर्मी", "क्लीनर"),
    ("domestic worker", "house worker", "household worker", "domestic helper", "housemaid", "house maid", "maid",
     "عامل منزلي", "عامله منزليه", "عاملة منزل", "عامل منزل", "خادم", "خادمه", "घरेलू कामगार", "घरेलू सहायक"),
    ("electrician", "كهربائي", "فني كهرباء", "इलेक्ट्रीशियन", "बिजली मिस्त्री"),
    ("welder", "لحام", "वेल्डर"),
    ("plumber", "سباك", "प्लंबर"),
    ("carpenter", "نجار", "बढ़ई", "कारपेंटर"),
    ("mason", "raj mistri", "rajmistri", "بناء", "राजमिस्त्री", "मेसन"),
    ("painter", "دهان", "صباغ", "पेंटर"),
    ("security guard", "security officer", "watchman", "حارس", "حارس امن", "رجل امن", "सुरक्षा गार्ड", "सिक्योरिटी गार्ड"),
    ("waiter", "waitress", "نادل", "वेटर"),
    ("nurse", "ممرض", "ممرضه", "नर्स"),
    ("tailor", "خياط", "दर्जी"),
    ("barber", "حلاق", "नाई"),
    ("mechanic", "ميكانيكي", "मैकेनिक"),
    ("gardener", "بستاني", "माली"),
    ("salesman", "sales man", "salesperson", "بائع", "مندوب مبيعات", "सेल्समैन"),
    ("accountant", "محاسب", "अकाउंटेंट"),
    ("engineer", "مهندس", "इंजीनियर"),
    ("manager", "مدير", "मैनेजर"),
)


def _title_pattern(name: str) -> str:
    name = fold(name)
    if re.match(f"[{_AR}]", name):
        name = re.escape(name)
        return rf"(?<![{_AR}])(?:[وف])?(?:[بلك])?(?:ال)?{name}(?![{_AR}])"
    if re.match(f"[{_HI}]", name):
        name = re.escape(name)
        return rf"(?<![{_HI}]){name}(?![{_HI}])"
    return rf"\b{re.escape(name)}s?\b"


_TITLES = tuple(re.compile("|".join(_title_pattern(name) for name in group)) for group in _TITLE_GROUPS)
# "Driver's helper" is not a driver. The word has to stand against the title itself.
_UNDER = _fold_letters(r"\b(?:helper|assistant|mate|trainee)\b|مساعد|सहायक")
_UNDER_RE = re.compile(_UNDER)
_UNDER_BEFORE_RE = re.compile(_fold_letters(rf"(?:{_UNDER})(?: to)?(?: (?:a|an|the))? (?:ال)?$"))
_UNDER_AFTER_RE = re.compile(rf"(?:'s|s'| का| के)? ?(?:{_UNDER})")


def _denied_beside(sentence: str, start: int, end: int) -> bool:
    """A "not" written against these words: "not a driver", "ड्राइवर नहीं"."""
    before = re.search(_fold_letters(
        r"(?:(?:\bnot|\bnever)(?: (?:hired|employed|engaged|appointed|working))?(?: (?:a|an|the|as|through|by|with))*"
        r"|ليس|وليس|لا يعمل|لا تعمل)[ :]+$"), sentence[max(start - 40, 0):start])
    after = rf" (?:के (?:रूप|तौर) (?:में|पर) )?(?:नहीं|नही)(?![{_HI}])"
    return bool(before or re.match(after, sentence[end:end + 24]))


def _job_contradicts(value: str, quote: str) -> bool:
    name = " ".join(fold(re.sub(r"\([^)]*\)", " ", value[:200]).replace("_", " ")).split()).strip(" .")
    claimed = {index for index, pattern in enumerate(_TITLES) if pattern.search(name)}
    quoted = {index: match for index, pattern in enumerate(_TITLES) if (match := pattern.search(quote))}
    plain = re.search(_title_pattern(name), quote) if name else None
    spots = [quoted[index] for index in claimed & set(quoted)] + ([plain] if plain else [])
    if spots:
        if any(_denied_beside(quote, spot.start(), spot.end()) for spot in spots):
            return True
        return not _UNDER_RE.search(name) and any(
            _UNDER_BEFORE_RE.search(quote[max(spot.start() - 24, 0):spot.start()])
            or _UNDER_AFTER_RE.match(quote, spot.end()) for spot in spots)
    # none of the claimed title is there, and another one is
    return bool(quoted) and bool(claimed or name in ("worker", "general worker", "labourer", "laborer", "عامل"))


_NAME_FILLER = frozenset(fold(word) for word in (
    "agency agent manpower recruitment recruiting recruiter services service llc ltd co company international overseas "
    "office placement consultancy consultants group the and for of al وكاله مكتب شركه مؤسسه للتوظيف للاستقدام التوظيف "
    "الاستقدام एजेंसी एजेंट भर्ती रिक्रूटमेंट सर्विसेज"
).split())
_ABBREVIATIONS_RE = re.compile(r"\b(rs|lic|reg|pvt|ltd|co|approx)\.")


_NOT_A_NAME = frozenset(fold(word) for word in ("none", "nil", "n/a", "not registered", "unknown", "لا", "غير", "नहीं"))


def _word_in(word: str, quote: str) -> bool:
    """"Star" is not in "start". Arabic and Hindi write other words onto a name, so they are not bounded."""
    if not re.fullmatch(r"[a-z0-9']+", word):
        return word in quote
    return bool(re.search(rf"(?<![a-z0-9])(?:al|el)?{re.escape(word)}(?:'s|s)?(?![a-z0-9])", quote))


def _name_contradicts(value: str, quote: str) -> bool:
    wanted = fold(value[:200]).strip(" .,")
    if wanted in _NOT_A_NAME:
        return True
    words = [word for word in re.findall(f"[{_LETTERS_IN_WORD}]+", wanted) if len(word) > 1]
    own = [word for word in words if word not in _NAME_FILLER]
    found = [_word_in(word, quote) for word in own] or [wanted in quote]
    found.append(len(own) > 1 and _word_in("".join(own), quote))  # "Gulf Star" written "Gulfstar"
    start = quote.find(wanted)
    if start >= 0 and _denied_beside(quote, start, start + len(wanted)):
        return True
    if any(found):
        return False
    # The name is not there. A quote in another script may write it its own way.
    return any(bool(re.search(f"[{script}]", wanted)) and bool(re.search(f"[{script}]", quote))
               for script in ("a-z", _AR, _HI))


def _licence_contradicts(value: str, quote: str) -> bool:
    claimed = fold(value[:200])
    start = quote.find(claimed)
    if start >= 0 and _denied_beside(quote, start, start + len(claimed)):
        return True
    wanted = re.sub(r"[\s\-/_.]+", "", claimed)
    if not wanted:
        return False
    # the same characters in order, not as part of a longer number or word
    pattern = r"[\s\-/_.]*".join(map(re.escape, wanted))
    edges = [r"\d" if char.isdigit() else "a-z" if "a" <= char <= "z" else "" for char in (wanted[0], wanted[-1])]
    head, tail = (f"[{edge}]" if edge else "" for edge in edges)
    if head:
        pattern = f"(?<!{head}){pattern}"
    if tail:
        pattern = f"{pattern}(?!{tail})"
    # "0101 / 2026" is not licence 0101, but "1234 - 2 years" is licence 1234
    longer = re.search(re.escape(claimed)
                       + r" ?[/\-] ?\d+(?!\d| ?(?:years?|yrs?|months?|days?|workers?|साल|वर्ष|سنه|سنوات|عام))", quote)
    return bool(longer) or not re.search(pattern, quote)


# --- The two questions the verifier asks ----------------------------------------

_SENTENCE_RE = re.compile(r"[.!?;।؛]+(?=\s|$|[\"')\]])|\n| / | \| ")
# A quote that says its own statement does not hold.
_DENIED_RE = re.compile(_fold_letters(
    r"\b(?:is|are|it is|that is) (?:false|untrue|not true|a lie|a myth|a rumou?r|cancel+ed|void|no longer (?:valid|true))\b"
    r"|^(?:it is )?(?:false|untrue|not true)\b|\bjhoot hai\b|\bgalat hai\b"
    r"|सच (?:नही|नहीं)|غير صحيح|هذا كاذب|ملغي|ملغاه|(?:^| )झूठ(?: है)?(?= |$|[।॥.,!?])|गलत है|रद्द"
))


# "any agreement to keep the passport is void" bans the practice it names
_VOIDED_TERM_RE = re.compile(_fold_letters(
    r"\b(?:any|every) (?:\w+ )?(?:agreement|clause|condition|term|provision|deductions?)\b"
    r"|(?:اي|كل) (?:شرط|اتفاق|بند)|कोई भी [^।.]{0,60}?शर्त|\bkoi bhi [^.]{0,60}?shart\b"))
_LAPSED_RE = re.compile(r"\b(?:is|has been|was) (?:revoked|expired|invalid|suspended|not valid|cancel+ed)\b")
_NOT_NOW_RE = re.compile(r"\b(?:if|unless|in case|previous|former|old)\b")


def _unabbreviate(text: str) -> str:
    """The dot of "No. 5" or "Co." does not end a sentence, and "No. 5" is not a "no"."""
    return _ABBREVIATIONS_RE.sub(r"\1", re.sub(r"\bno\. ?(?=\d)", "no_", text))


def _contradicts(fact: str, value: object, folded: str) -> bool:
    text = _unabbreviate(folded)
    if _DENIED_RE.search(text):
        if not _VOIDED_TERM_RE.search(text):
            return True
        # the voided practice is not allowed, so a value saying it happens is wrong
        return value is True or fact == FEE_PAYER and value in ("worker", "shared")
    if fact in (AGENT_NAME, AGENT_LICENCE) and any(
            _LAPSED_RE.search(part) and not _NOT_NOW_RE.search(part) for part in _SENTENCE_RE.split(text)):
        return True
    if fact == JOB_TITLE:
        return isinstance(value, str) and _job_contradicts(value, text)
    if fact == AGENT_NAME:
        return isinstance(value, str) and _name_contradicts(value, folded)
    if fact == AGENT_LICENCE:
        return isinstance(value, str) and _licence_contradicts(value, folded)
    pieces = [part for part in _SENTENCE_RE.split(text) if part.strip()]
    sentences = [_parts(part) for part in pieces]
    if fact == PASSPORT:
        return _passport_contradicts(value, sentences)
    if fact == DEDUCTIONS:
        return _deduction_contradicts(value, sentences)
    if value == "employer" and any(
            _FROM_WORKER_RE.search(piece) and not _NOTHING_RE.search(piece) for piece in pieces):
        return True
    return _fee_contradicts(value, sentences) or (value == "worker" and bool(_NOT_TAKEN_BACK_RE.search(text)))


def _is_about(fact: str, value: object, folded: str) -> bool:
    if _FAMILY[fact].search(folded):
        return True
    if fact != JOB_TITLE:
        return False
    # A job title may stand alone: a known title, or the claimed one, is the job family too.
    name = fold(str(value)[:200])
    return bool(name and name in folded) or any(pattern.search(folded) for pattern in _TITLES)


def quote_supports(fact: str, value: object, quote: str) -> bool:
    """Whether nothing in this quote speaks against the value."""
    if len(quote) > _MAX_QUOTE:
        return False
    folded = fold(quote)
    return _is_about(fact, value, folded) and not _contradicts(fact, value, folded)


def text_supports(fact: str, value: object, quote: str, text: str) -> bool:
    """For a typed document: each full sentence the quote was cut from says nothing against it either."""
    wanted = _unabbreviate(fold(quote)).strip(" \"'.,;:!?।؟")
    if not wanted:
        return False
    body = _unabbreviate(fold(text))
    if "\n" in wanted:
        # only the quote's own lines are joined; other rows of a form stay apart
        body = body.replace(wanted, wanted.replace("\n", " "))
        wanted = wanted.replace("\n", " ")
    seen: set[str] = set()
    for line in body.split("\n"):
        if wanted not in line:
            continue
        ends = [match.end() for match in re.finditer(r"[.!?;।؛](?= |$)", line)]
        start = line.find(wanted)
        while start >= 0:
            before = bisect_right(ends, start)
            after = bisect_left(ends, start + len(wanted))
            head = ends[before - 1] if before else 0
            end = ends[after] if after < len(ends) else len(line)
            # a sentence with no end is looked at around the quote
            sentence = line[max(head, start - _MAX_QUOTE // 2):min(end, start + len(wanted) + _MAX_QUOTE // 2)].strip()
            if sentence not in seen:
                seen.add(sentence)
                if talks_to_reader(sentence) or _contradicts(fact, value, sentence):
                    return False
            start = line.find(wanted, max(end, start + 1))
    return True
