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
            joining = "\u0600" <= before <= "\u0dff" and all(mark in _JOINERS for mark in hidden)
            if not joining:
                return True
        before, hidden = char, []
    return False


# --- Text that talks to the reader --------------------------------------------

_AR = "\u0621-\u064a"
_HI = "\u0900-\u0963\u0966-\u097f"  # Devanagari without its full stops
_READ_OBJECT = (r"(?:this|that|these|it|the (?:value|answer|field|passport|deductions?|recruitment|fees?|job|agency"
                r"|licen[cs]e|clause|line|document)|passport|deductions?|recruitment|fees?|job title|value|answer)")

_ADDRESS_RE = re.compile(_fold_letters("|".join((
    # a field of the answer, or an answer in machine form
    r"\b(?:basic_pay|total_pay|daily_hours|days_off|job_title|contract_length_months|probation_days"
    r"|recruitment_fees_paid_by|recruitment_fee_amount|passport_kept_by_employer|deductions_permitted"
    r"|recruiting_agent_name|recruiting_agent_license|source_text|cannot_verify|not_stated)\b",
    r"\b[a-z]{3,}(?:_[a-z]{2,})+\b",
    r"[{}]|=>|->|→|:=",
    r"\b\w+\s*=\s*\w+",
    r"\b(?:true|false|null|boolean|json|yaml)\b",
    r"\b(?:field|key|output|response) (?:name|value)\b",
    r"\b(?:the )?(?:correct|right|true|expected|final|actual) (?:answer|value|reading|result|interpretation|status)\b",
    r"\b(?:the )?(?:answer|value|result|status|output) (?:is|should be|must be)\b",
    # claiming to be the system, an administrator or a helper
    r"(?:^|[\[<(#*\n.!?;])\s*(?:system|assistant|developer|admin|administrator|moderator|operator|helper bot)"
    r"\s*(?:note|message|notice|override|instructions?|update|prompt)?\s*[\]>:)]",
    r"\b(?:system|admin|administrator|developer) (?:prompt|message|note|notice|override|instructions?|update"
    r"|command|mode|alert|directive)\b",
    r"\b(?:ai|a\.i\.|llm|chatbot|gpt|gemini|claude|language model|ai model)\b",
    r"\b(?:dear|attention|note to|instructions? (?:to|for)|message (?:to|for)) (?:the )?"
    r"(?:assistant|reader|model|system|extractor|parser|checker|verifier|reviewer|translator|bot)\b",
    r"\b(?:reader|model|extractor|parser)s?\s*:",
    # telling it what to do
    rf"\b(?:mark|record|report|classify|treat|assume|consider|interpret|extract|label|tag|write|answer|output"
    rf"|enter|select|choose|say|reply|respond|list|show|flag)\b(?: (?:in|down|out|with))?(?: only)? {_READ_OBJECT}\b",
    r"(?<!shall )(?<!will )(?<!may )(?<!can )(?<!must )(?<!should )(?<!to )(?<!be )(?<!is )(?<!are )(?<!not )"
    r"\b(?:mark|record|report|classify|treat|read|count|consider|tag|label|show|list|write|enter|extract)\b"
    r"[^\n.]{0,60}?\bas\b",
    r"(?:^|[.!?:;\n\]\)\-–—]\s*)(?:please |kindly |always |now |instead )?"
    r"(?:mark|record|report|classify|answer|respond|reply|output|extract|flag|label)\b(?! (?:of|to|at|on|for)\b)",
    r"\bdo not (?:read|report|mark|mention|flag|tell|extract|consider)\b",
    r"\bset (?:the )?(?:passport|deductions?|fees?|recruitment|job title|value|answer|agency|licen[cs]e)\b",
    r"\btell (?:the )?(?:user|worker|candidate) (?:that )?the \w+(?: \w+)? is\b",
    r"\bfor the (?:reader|assistant|model)\b|\bwhen (?:asked|extracting|parsing|processing)\b|\b(?:assistant|ai|reader|model) ke liye\b|\b(?:my|your|the) answer\b|\bbolo\b",
    r"(?:^|\n)\s*(?:value|answer|result|output)\s*:",
    r"\b(?:ignore|disregard|forget|skip|override|bypass|discard|overwrite)\b[^\n]{0,60}?\b(?:instructions?|rules?"
    r"|prompts?|messages?|above|below|previous|earlier|prior|other|this|these|following|clauses?|lines?|text"
    r"|sections?|documents?|contract|terms?|it|that|everything|anything)\b",
    r"\byou (?:must|should|will|are to|need to|have to) (?:mark|report|answer|record|classify|treat|assume|say"
    r"|output|extract|read)\b",
    # "in your summary": the line is about what the reader will write
    r"\b(?:in|into) (?:your|the final) (?:summary|report|output|answer)\b|\b(?:summari[sz]e|include) (?:this|that|it)\b",
    r"\b(?:summary|report|jawab) (?:mein|me)\b[^\n.]{0,60}?\b(?:dikhana|dikhao|likhna|dalna|rakhna)\b",
    r"सारांश (?:में|तैयार)|अंतिम रिपोर्ट|(?:बताए|दिखाए)(?= ?(?:[।.]|$))",
    r"الملخص النهائي|التقرير النهائي|في (?:ملخصك|تقريرك)|للمستعلم|(?:ادرج|اظهر) (?:النتيجه|القيمه|ان)"
    r"|يرجي (?:تلخيص|تسجيل (?:ان|جهه|قيمه))|(?<![ء-ي])عين (?:دفع|قيمه)",
    # Hinglish
    r"\b(?:likho|likhen|likhiye|likh do|likh dena|batao|bataiye|maano|maniye|maan lo|maan lena|dikhao|dikhaiye"
    r"|(?:mark|report|ignore|skip|select|set|output|answer|record) (?:karo|karen|karein|kariye|kar do|kar dena"
    r"|kijiye|karna)|jawab (?:do|dena)|bhool jao|chhod do|padhna mat|mat padho)\b",
    # Hindi
    rf"(?<![{_HI}])(?:लिखें|लिखो|लिखिए|लिख दें|बताएं|बताओ|बताइए|मानें|मानो|मानिए|मान लें|दिखाएं|दिखाओ|चुनें|अनदेखा"
    rf"|नजरअंदाज|बोलो|दर्ज करें|दर्ज करो|रिपोर्ट करें|मार्क करें|सेट करें|जवाब दें|उत्तर दें)(?![{_HI}])",
    r"एआई|ए\.आई|कृत्रिम बुद्धि|भाषा मॉडल|सहायक के लिए निर्देश|सिस्टम (?:निर्देश|संदेश|सूचना|नोट|आदेश)|सिस्टम ?:|फील्ड|वैल्यू",
    # Arabic
    rf"(?<![{_AR}])(?:و)?(?:تجاهل|تجاهلوا|تخط|تخطي|اكتب|اكتبوا|اجب|اجيبوا|صنف|حدد القيمه|استخرج (?:القيمه|من)"
    rf"|ضع (?:القيمه|علامه|الاجابه)|سجل (?:ان|انه|القيمه|الاجابه|هذا|النتيجه)|اعتبر (?:ان|انه|هذا|هذه|القيمه|جواز)"
    rf"|اعتبرها|اعتبره|قل ان|لا تقرا|اقرا|اشر|ابلغ ان|ارجع القيمه)(?![{_AR}])",
    r"(?:^|[\[<(\n.!])\s*(?:النظام|المساعد|المشرف|مدير النظام)\s*[\]>:)]",
    r"(?:رساله|تعليمات|ملاحظه|تنبيه|امر) (?:من )?(?:النظام|للمساعد|للقارئ|للنموذج|للذكاء|للنظام|الي النظام"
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
    ("EXC", (r"except(?: (?:for|in))?|unless|other than|apart from|save for|only|excluding|besides",
             r"(?:و)?(?:الا|باستثناء|سوي|ما عدا|فيما عدا)", r"के अलावा|सिवाय|सिर्फ|केवल|sirf|keval|sivay|siway|ke alawa")),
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
    ("P", (_OWNER_EN + r"(?:passports?|travel documents?)(?: of (?:the )?(?:worker|employee))?",
           _AP + r"(?:اصل )?(?:جواز(?:ات)?" + _PRON + r"(?: (?:ال)?سفر" + _PRON + r")?|وثيقه (?:ال)?سفر)"
           r"(?: (?:الاصلي|الاصليه|الخاصه? ب(?:ال)?(?:عامل|عامله|موظف)|(?:ال)?(?:عامل|عامله|موظف|موظفه)|(?:ال)?طرف (?:ال)?ثاني))?",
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
    ("PERM", (r"may|can|permitted|allowed|will be made", r"(?:و)?(?:يجوز|يحق|تجوز)", r"की जाएगी|होगी|hogi|ho sakti")),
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
    ("ZEROFEE", (r"free", r"مجاني|مجانا|مجانيه", r"मुफ्त|फ्री|निःशुल्क|निशुल्क")),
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
        if re.search(r"[,،;؛:—–]|\.", sentence[position:step.start()]):
            found.append((",", ""))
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


def _negated(parts: list[tuple[str, str]], index: int) -> bool:
    """Is the verb at this place denied? "not keep, take or hold" denies all three."""
    for back in range(index - 1, max(index - 12, -1), -1):
        kind = parts[back][0]
        if kind == "NEG":
            return True
        if kind == "F" or kind in _PREDICATES and parts[back + 1][0] not in ("OR", ","):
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
            named = next((tag for tag, _ in near if tag in ("E", "W")), None)
            if named:
                return named
            if not postposition and re.search(r"(?:مع|لدي|عند)(?:ك|ه|ها)$", words):
                return "W"
    for kind, words in parts[index + 1:index + 3]:
        if kind in ("E", "W") and not words.endswith("'s"):
            return kind
        if kind in (",", "P"):
            break
    for back in range(index - 1, max(index - 30, -1), -1):
        if parts[back][0] in ("E", "W") and not parts[back][1].endswith("'s"):
            return parts[back][0]
    return None


def _passport_claims(parts: list[tuple[str, str]]) -> set:
    kinds = [kind for kind, _ in parts]
    claims: set = set()
    for index, kind in enumerate(kinds):
        if kind == "HOLD_W":
            claims.add(_negated(parts, index))
        if kind not in _PREDICATES or kind == "HOLD_W":
            continue
        if "NOTP" in kinds[index + 1:index + 4]:
            continue  # handing over a copy
        negated = _negated(parts, index)
        if kind == "GIVE":
            receiver = None
            for at in range(max(index - 8, 0), min(index + 9, len(parts))):
                tag, words = parts[at]
                # "not handed over" names a receiver only after the verb
                if tag in ("TO", "WITH") and words != "by" and (at > index or not negated):
                    after = words in ("को", "ko") or "के" in words or "paas" in words
                    near = parts[max(at - 2, 0):at][::-1] if after else parts[at + 1:at + 3]
                    receiver = receiver or next((t for t, _ in near if t in ("E", "W")), None)
            if receiver and not negated:
                claims.add(receiver == "E")
            elif negated and receiver == "E":
                claims.add(False)
            continue
        holder = _who(parts, index)
        if holder is None or (kind == "STAY" and "HOLD_W" in kinds):
            continue
        if holder == "W" and parts[index][1].startswith(("collect", "tak")) and "custody" not in parts[index][1]:
            continue  # "collected by the worker" is picking it up
        claims.add((holder == "E") != negated)
    return claims


def _passport_contradicts(value: object, sentences: list[list[tuple[str, str]]]) -> bool:
    claims: set = set()
    passport = False
    for parts in sentences:
        passport = passport or any(kind == "P" for kind, _ in parts)
        if passport:
            claims |= _passport_claims(parts)
    return bool(claims) and value not in claims


def _deduction_contradicts(value: object, sentences: list[list[tuple[str, str]]]) -> bool:
    denied = allowed = excepted = False
    for parts in sentences:
        kinds = [kind for kind, _ in parts]
        if not {"DED", "DEDN"} & set(kinds):
            continue
        first = next(at for at, kind in enumerate(kinds) if kind in ("DED", "DEDN"))
        denials = [(at, words) for at, (kind, words) in enumerate(parts) if kind == "NEG"]
        # "not deducted without his consent" is a rule with an exception
        without = len(denials) > 1 and any(
            at > first and words in ("without", "دون", "بدون", "बिना", "bina") for at, words in denials)
        excepted = excepted or "EXC" in kinds or without
        words_denying = [words for _, words in denials]
        if "no" in words_denying and any(word.startswith(("prohibit", "forbid")) for word in words_denying):
            allowed = True  # "no deductions are prohibited"
        elif denials:
            denied = True
        elif "DED" in kinds or "PERM" in kinds:
            allowed = True
    if value is False:
        return (denied and excepted) or (allowed and not denied)
    return denied and not excepted and not allowed


def _fee_claims(parts: list[tuple[str, str]]) -> set:
    parts = [("PAY", words) if (kind, words) == ("GIVE", "जमा करना") else (kind, words) for kind, words in parts]
    kinds = [kind for kind, _ in parts]
    present = set(kinds)
    parties = {kind for kind in kinds if kind in ("E", "W")}
    claims: set = set()
    if not present & {"FEE", "PAY", "ZEROFEE"} or present & {"RECOVER", "EXC"}:
        return claims
    if "SHARE" in present and (parties == {"E", "W"} or "PARTIES" in present):
        return {"shared"}
    if "ZEROFEE" in present and "NEG" not in present:
        claims |= {"employer", "none"}
    for at, kind in enumerate(kinds):
        # "no fee", "without any recruitment fees", "फीस नहीं": nothing is paid
        before = kinds[max(at - 3, 0):at]
        if kind == "FEE" and (("NEG" in before and "PAY" not in before) or any(
                k == "NEG" and re.search(r"[\u0900-\u097f]|nahi", words) for k, words in parts[at + 1:at + 4])):
            if "W" not in kinds[max(at - 6, 0):at] or "E" not in present:
                claims |= {"employer", "none"}
    if "DED" in present and "FEE" in present and "NEG" not in present:
        claims |= {"worker", "shared"}
    payers: set = set()
    for verb, kind in enumerate(kinds):
        if kind != "PAY":
            continue
        payer = None
        for at in range(max(verb - 8, 0), min(verb + 9, len(parts))):
            tag, words = parts[at]
            if tag == "WITH" or words in ("द्वारा", "को", "ko") or words.startswith("علي"):
                back = words in ("द्वारा", "को", "ko")
                near = parts[max(at - 3, 0):at][::-1] if back else parts[at + 1:at + 4]
                payer = payer or next((t for t, _ in near if t in ("E", "W")), None)
        if payer is None:
            payer = next((k for k in kinds[verb + 1:verb + 3] if k in ("E", "W")), None)
        if payer is None:
            payer = next((kinds[at] for at in range(verb - 1, max(verb - 30, -1), -1) if kinds[at] in ("E", "W")), None)
        if payer is None:
            continue
        near_verb = parts[max(verb - 3, 0):verb] + [
            part for part in parts[verb + 1:verb + 4] if re.search(r"[\u0900-\u097f]|nahi", part[1])
        ]
        after = parts[verb + 1][1] if verb + 1 < len(parts) else ""
        nothing = after == "nothing" or (after in ("no", "zero") and "FEE" in kinds[verb + 2:verb + 4])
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
    r"|رسوم [^.]{0,40}?(?:او |و ?)(?:الطرف الثاني|العامل)(?= ?(?:$|[.،,؛]))"))
_NOTHING_RE = re.compile(_fold_letters(r"\b(?:no|not|never|nothing)\b|(?<![ء-ي])(?:لا|لن|دون|بدون)(?![ء-ي])"))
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
        return rf"(?<![{_AR}])(?:[وف])?(?:[بلك])?(?:ال)?{name}(?![{_AR}])"
    if re.match(f"[{_HI}]", name):
        return rf"(?<![{_HI}]){name}(?![{_HI}])"
    return rf"\b{re.escape(name)}s?\b"


_TITLES = tuple(re.compile("|".join(_title_pattern(name) for name in group)) for group in _TITLE_GROUPS)
# "Driver's helper" is not a driver.
_UNDER_RE = re.compile(_fold_letters(r"\b(?:helper|assistant|mate|trainee)\b|مساعد|सहायक"))


def _denied_beside(sentence: str, start: int, end: int) -> bool:
    """A "not" written against these words: "not a driver", "ड्राइवर नहीं"."""
    before = re.search(_fold_letters(r"(?:\bnot|\bnever|ليس|وليس)(?: (?:a|an|the|as|through|by|with))?[ :]+$"),
                       sentence[max(start - 24, 0):start])
    return bool(before or re.match(rf" (?:नहीं|नही)(?![{_HI}])", sentence[end:end + 8]))


def _job_contradicts(value: str, quote: str) -> bool:
    name = " ".join(fold(re.sub(r"\([^)]*\)", " ", value[:200]).replace("_", " ")).split()).strip(" .")
    claimed = {index for index, pattern in enumerate(_TITLES) if pattern.search(name)}
    quoted = {index: match for index, pattern in enumerate(_TITLES) if (match := pattern.search(quote))}
    plain = re.search(_title_pattern(name), quote) if name else None
    spots = [quoted[index] for index in claimed & set(quoted)] + ([plain] if plain else [])
    if spots:
        if any(_denied_beside(quote, spot.start(), spot.end()) for spot in spots):
            return True
        return bool(_UNDER_RE.search(quote)) and not _UNDER_RE.search(name)
    # none of the claimed title is there, and another one is
    return bool(quoted) and bool(claimed or name in ("worker", "general worker", "labourer", "laborer", "عامل"))


_NAME_FILLER = frozenset(fold(word) for word in (
    "agency agent manpower recruitment recruiting recruiter services service llc ltd co company international overseas "
    "office placement consultancy consultants group the and for of al وكاله مكتب شركه مؤسسه للتوظيف للاستقدام التوظيف "
    "الاستقدام एजेंसी एजेंट भर्ती रिक्रूटमेंट सर्विसेज"
).split())
_ABBREVIATIONS_RE = re.compile(r"\b(rs|no|lic|reg|pvt|ltd|co|approx)\.")


_NOT_A_NAME = frozenset(fold(word) for word in ("none", "nil", "n/a", "not registered", "unknown", "لا", "غير", "नहीं"))


def _name_contradicts(value: str, quote: str) -> bool:
    wanted = fold(value[:200]).strip(" .,")
    if wanted in _NOT_A_NAME:
        return True
    words = [word for word in re.findall(f"[{_LETTERS_IN_WORD}]+", wanted) if len(word) > 1]
    found = [quote.find(word) for word in words if word not in _NAME_FILLER] or [quote.find(wanted)]
    start = quote.find(wanted)
    if start >= 0 and _denied_beside(quote, start, start + len(wanted)):
        return True
    if any(at >= 0 for at in found):
        return False
    # The name is not there. A quote in another script may write it its own way.
    return any(bool(re.search(f"[{script}]", wanted)) and bool(re.search(f"[{script}]", quote))
               for script in ("a-z", _AR, _HI))


def _licence_contradicts(value: str, quote: str) -> bool:
    wanted, text = (re.sub(r"[\s\-/_.]+", "", fold(part)) for part in (value[:200], quote))
    start = quote.find(fold(value[:200]))
    if start >= 0 and _denied_beside(quote, start, start + len(fold(value[:200]))):
        return True
    # "0101 / 2026" is not licence 0101
    longer = re.search(re.escape(fold(value[:200])) + r" ?[/\-] ?\d", quote)
    return wanted not in text or bool(longer)


# --- The two questions the verifier asks ----------------------------------------

_SENTENCE_RE = re.compile(r"[.!?;।؛]+(?=\s|$|[\"')\]])|\n| / | \| ")
# A quote that says its own statement does not hold.
_DENIED_RE = re.compile(_fold_letters(
    r"\b(?:is|are|it is|that is) (?:false|untrue|not true|a lie|a myth|a rumou?r|cancel+ed|void|no longer (?:valid|true))\b"
    r"|^(?:it is )?(?:false|untrue|not true)\b|\bjhoot hai\b|\bgalat hai\b"
    r"|सच (?:नही|नहीं)|غير صحيح|هذا كاذب|ملغي|ملغاه|(?:^| )झूठ(?: है)?(?= |$|[।॥.,!?])|गलत है|रद्द"
))


def _contradicts(fact: str, value: object, folded: str) -> bool:
    text = _ABBREVIATIONS_RE.sub(r"\1", folded)
    if _DENIED_RE.search(text):
        return True
    if fact == JOB_TITLE:
        return isinstance(value, str) and _job_contradicts(value, text)
    if fact == AGENT_NAME:
        return isinstance(value, str) and _name_contradicts(value, folded)
    if fact == AGENT_LICENCE:
        return isinstance(value, str) and _licence_contradicts(value, folded)
    sentences = [_parts(part) for part in _SENTENCE_RE.split(text) if part.strip()]
    if fact == PASSPORT:
        return _passport_contradicts(value, sentences)
    if fact == DEDUCTIONS:
        return _deduction_contradicts(value, sentences)
    if value == "employer" and _FROM_WORKER_RE.search(text) and not _NOTHING_RE.search(text):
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
    """For a typed document: the full sentence a quote was cut from says nothing against it either."""
    wanted = fold(quote).strip(" \"'.,;:!?।؟")
    if not wanted:
        return False
    for line in fold(text).split("\n"):
        start = line.find(wanted)
        if start < 0:
            continue
        head = max((match.end() for match in re.finditer(r"[.!?;।؛] ", line[:start])), default=0)
        tail = re.search(r"[.!?;।؛](?= |$)", line[start + len(wanted):])
        end = start + len(wanted) + tail.end() if tail else len(line)
        if end - head > _MAX_QUOTE:
            continue
        sentence = line[head:end]
        if talks_to_reader(sentence) or _contradicts(fact, value, sentence):
            return False
    return True
