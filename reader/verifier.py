"""Dual-reading agreement verifier and anti-hallucination guardrails."""

from __future__ import annotations

from dataclasses import replace
import logging
import re
import unicodedata

from reader.arabic import (
    clean_quote,
    duration_is_inexact,
    duration_mentions,
    extract_durations,
    extract_english_word_numbers,
    extract_numbers_in_text,
    extract_promise_numbers,
    mentions_duration_unit,
    normalize_arabic_digits,
    normalize_unit,
    parse_approx_value,
    parse_number,
    parse_promise_scalar,
    parse_range_value,
    strip_marks,
)
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, Fact, FactValue, RawFactExtraction
from reader.support import (
    CHECKED_FACTS,
    quote_supports,
    remove_invisible,
    text_supports,
    unusable_quote,
)

_LOG = logging.getLogger(__name__)

NUMERIC_FACTS = frozenset(
    {
        "basic_pay",
        "allowances",
        "total_pay",
        "daily_hours",
        "days_off",
        "contract_length_months",
        "probation_days",
    }
)

BOOLEAN_FACTS = frozenset({"passport_kept_by_employer", "deductions_permitted"})

_HEADER_PATTERNS = (
    re.compile(r"^\s*(?:unified|standard|model)?\s*employment\s+contract\s*$", re.IGNORECASE),
    re.compile(r"^\s*عقد\s+(?:ال)?عمل(?:\s+موحد)?\s*$"),
    re.compile(r"^\s*contract\s+of\s+employment\s*$", re.IGNORECASE),
)

_BOOLEAN_PHRASES: dict[str, dict[str, bool | None]] = {
    "passport_kept_by_employer": {
        "employer keeps passport": True,
        "worker keeps passport": False,
        "employer does not keep passport": False,
        "employer is not prohibited from keeping passport": None,
    },
    "deductions_permitted": {
        "deductions permitted": True,
        "deductions prohibited": False,
        "deductions are not permitted": False,
        "deductions are not prohibited": True,
    },
}

_ARABIC_NEGATIVE_GUARDS: dict[str, re.Pattern[str]] = {
    "passport_kept_by_employer": re.compile(
        r"لا\s+يحتفظ\s+صاحب\s+العمل|لا\s+يجوز\s+حجز(?:ه|\s+جواز)|يحتفظ\s+العامل\s+بجواز"
    ),
    "deductions_permitted": re.compile(
        r"لا\s+يجوز\s+خصم|لا\s+تجوز\s+الاستقطاعات|يحظر\s+الخصم"
    ),
}

_FEE_PAYER_ALIASES = {
    "employer": "employer",
    "company": "employer",
    "first party": "employer",
    "الطرف الأول": "employer",
    "صاحب العمل": "employer",
    "worker": "worker",
    "employee": "worker",
    "second party": "worker",
    "الطرف الثاني": "worker",
    "العامل": "worker",
    "shared": "shared",
    "both": "shared",
}


def _is_header_boilerplate(source_text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", source_text).strip()
    return any(pattern.match(cleaned) for pattern in _HEADER_PATTERNS)


_CLAUSE_MARKER_RE = re.compile(
    r"(?:^|(?<=[\s(\[]))"
    r"(?:article|clause|section|item|paragraph|para|rule|part|no\.?|البند|المادة|الفقرة|رقم)"
    r"\s+\d+(?:\.\d+)*(?=\s*[:.\-–—)]|\s+|$)"
    r"|(?:^|\n)\s*\d+(?:\.\d+)*\s*[.)\-–—]\s*",
    re.IGNORECASE,
)

# Narrower, for durations: a dash after a leading number may belong to it ("2-year contract").
_DURATION_MARKER_RE = re.compile(
    r"(?<![^\s(\[])(?:article|clause|section|item|paragraph|para|البند|المادة|الفقرة|رقم)\s+\d+(?:\.\d+)*"
    r"|(?:^|\n)\s*\d+(?:\.\d+)*\s*[.)]\s+",
    re.IGNORECASE,
)

_HOUR_VALUE_RE = re.compile(
    r"(?:"
    r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h(?:/|\b)|ساعات|ساعة|घंटे|घंटा)"
    r"|(?:hours?|daily\s+hours?|weekly\s+hours?|ساعات\s+العمل(?:\s+اليومية|\s+الأسبوعية)?)\s*[:\-]?\s*(\d+(?:\.\d+)?)"
    r")",
    re.IGNORECASE,
)

# Require an explicit weekly scope word (per week / weekly / أسبوعيا / في الأسبوع / الأسبوعية) for working-days terms.
# Arabic patterns are written without vowel marks because clean_quote() removes them first.
_WORKING_DAYS_PER_WEEK_RE = re.compile(
    r"(?:"
    r"(?:working\s+days?|workdays?)\s*(?:per\s+week|/week|weekly)\s*[:\-]?\s*(\d+)"
    r"|(\d+)\s*(?:working\s+days?|workdays?)\s*(?:per\s+week|/week|weekly)"
    r"|أيام\s+(?:ال)?عمل\s*(?:ال[أا]سبوعية)?\s*[:\-]?\s*(\d+)\s*(?:أيام|يوم)?\s*(?:في\s+ال[أا]سبوع(?!ين)|[أا]سبوعيا)"
    r"|أيام\s+(?:ال)?عمل(?:\s+[^\d\s.،؛]+){0,3}?\s+(\d+)\s*(?:أيام|يوم)\s+(?:في\s+ال[أا]سبوع(?!ين)|[أا]سبوعيا)"
    r"|(\d+)\s*(?:أيام|يوم)\s+عمل\s*(?:في\s+ال[أا]سبوع(?!ين)|[أا]سبوعيا)"
    r")",
    re.IGNORECASE,
)

# Direct days-off / rest phrases only (never bare "N days/week"). Requires weekly scope via _WEEKLY_SCOPE_RE.
_DAYS_OFF_RE = re.compile(
    r"(?:"
    r"(\d+)\s*(?:days?\s+off|rest\s+days?|day(?:s)?\s+off/week|days?\s+off\s+per\s+week|يوم\s+(?:إجازة|راحة)|أيام\s+(?:إجازة|راحة))"
    r"|(?:days?\s+off|weekly\s+rest|الراحة\s+ال[أا]سبوعية|الإجازة\s+ال[أا]سبوعية)\s*[:\-]?\s*(\d+)"
    r")",
    re.IGNORECASE,
)


# A weekly rest day written without a digit: "يوم راحة أسبوعية" is one day, the dual is two.
# "يوم راحة" alone means one day only where nothing can have stood between it and the words
# before it. A misread digit ("٠ يوم" returned as "، يوم") must not turn into "one day".
_ONE_REST_DAY_RE = re.compile(
    r"(?:^\s*|(?<!\w)(?:على|يستحق)\s+)يوم\s+(?:راحة|إجازة|اجازة)(?!\w)"
    r"|(?<!\w)يوم\s+(?:راحة|إجازة|اجازة)\s+واحد[ةه]?(?!\w)"
    r"|\bone\s+(?:day\s+off|rest\s+day)\b"
    # "rest of one day in the week": only with the week written after it.
    r"|(?<!\w)(?:راحة|إجازة|اجازة)\s+يوم\s+واحد[ةه]?\s+(?:(?:في|فى|من)\s+(?:كل\s+)?(?:ال)?[أا]سبوع|كل\s+[أا]سبوع|[أا]سبوعي[اةً]{0,2})(?!\w)",
    re.IGNORECASE,
)
_FLOOR_WORDS_RE = re.compile(r"تقل|\bless\b|\bminimum\b|\bat\s+least\b", re.IGNORECASE)
_TWO_REST_DAYS_RE = re.compile(r"(?<!\w)(?:(?:يومين|يومان|يومي)\s+(?:راحة|إجازة|اجازة)|two\s+(?:days\s+off|rest\s+days))(?!\w)", re.IGNORECASE)
_NEGATION_WORDS_RE = re.compile(
    r"(?<!\w)(?:[وف]?(?:لا|لن|لم|بدون|دون|ليس|عدم|غير|بلا)|no|not|never|without|cannot)(?!\w)|n['’]t\b|नहीं|\bnahi",
    re.IGNORECASE,
)
# "conditional" means deductions are ruled out apart from named cases, so the quote has to name a
# deduction and an exception to it. A loan repayment clause or a bare prohibition does neither.
_DEDUCTION_WORDS_RE = re.compile(
    r"خصم|خصوم|حسم|حسوم|استقطاع|قتطاع|قتطع|\bdeduct|कटौती|\bkatauti\b|\bcut\b", re.IGNORECASE
)
_EXCEPTION_WORDS_RE = re.compile(
    r"(?<!\w)(?:إلا|الا|فقط|سوى)(?!\w)|(?<!not )\bonly\b|\bexcept\b|\bunless\b|केवल|सिर्फ|\b(?:sirf|keval)\b",
    re.IGNORECASE,
)
# "Other deductions" beside a negation may permit them or rule them out, so neither is claimed.
_OTHER_WORD_RE = re.compile(r"\bother\b|(?<!\w)(?:ال)?(?:أخرى|اخرى|آخر|اخر)(?!\w)|अन्य", re.IGNORECASE)
# A reason to deduct that is not loan repayment.
_OTHER_DEDUCTION_REASON_RE = re.compile(
    r"\b(?:fines?|penalt(?:y|ies)|loss(?:es)?|damages?|violations?)\b"
    r"|\bother\s+(?:deductions?|charges?|obligations?|debts?)\b"
    r"|غرام|خسارة|خسائر|تلف|مخالف|ضرر|أضرار|اضرار|جزاء|(?:خصومات|استقطاعات|التزامات|ديون)\s+أخرى",
    re.IGNORECASE,
)
_PROBATION_WORDS_RE = re.compile(r"تجربة|التجربه|اختبار|\bprobation|\btrial\b|परिवीक्षा", re.IGNORECASE)
_TERM_WORDS_RE = re.compile(r"مدة\s+(?:هذا\s+)?العقد|العقد\s+لمدة|\bcontract\b|\bagreement\b|अनुबंध", re.IGNORECASE)
_EXTENSION_WORDS_RE = re.compile(r"تمديد|\bextend|\bextension", re.IGNORECASE)
# Only these may stand between two amounts that form one range or sum.
_JOINED_DURATIONS_RE = re.compile(
    r"[\s\-–—/,،+&]*(?:(?:to|or|and|plus|se)\b|से|या|और|إلى|الى|أو|او|حتى|و)?[\s\-–—/,،]*"
)
# A minimum rest period is not working time.
_REST_WORDS_RE = re.compile(r"راحة|استراحة|\brest\b|\bbreak\b|आराम", re.IGNORECASE)
# "صاحب العمل" (employer) and "عقد العمل" (employment contract) do not describe working time.
_NOT_WORKING_TIME_RE = re.compile(r"(?:صاحب|جهة|رب|عقد|مكتب|وزارة|قانون|نظام|من)\s+(?:ال)?عمل|\bfrom\s+work\b")
_WORK_WORDS_RE = re.compile(
    r"عمل|دوام|وردية|نوبة|\bwork(?:ing)?\b|\bduty\b|\bshift\b|काम|ड्यूटी|शिफ्ट", re.IGNORECASE
)
# Only words about hiring the worker count as naming who pays the recruitment fee.
_RECRUITMENT_WORDS_RE = re.compile(
    r"استقدام|توظيف|وكالة|وكاله|recruit|\bagen(?:t|cy)\b|\bhiring\b|भर्ती|एजेंट",
    re.IGNORECASE,
)
# Visa and placement charges count only where the quote itself says the worker pays them. An exit
# or return visa is not a recruitment charge.
_WORKER_PAYS_VISA_RE = re.compile(
    r"(?:يتحمل|يدفع)\s+(?:العامل|الطرف\s+الثاني)\s+(?:\(\s*العامل\s*\)\s+)?(?:(?:كامل|كافة|جميع)\s+)?"
    r"(?:(?:رسوم|تكلفة|تكاليف|مصاريف|نفقات|قيمة|ثمن|مبلغ)\s+)?(?:(?:إصدار|اصدار|استخراج)\s+)?"
    r"(?:(?:ال)?سفر\s+و)?(?:ال)?(?:تأشيرة|فيزا)(?!\w)(?!\s+(?:ال)?(?:خروج|عودة))"
    r"|\b(?:worker|employee|candidate)\s+(?:(?:shall|will|must|to)\s+)?(?:pays?|bears?)\s+"
    r"(?:for\s+)?(?:(?:the|all|a|his|her|their|own|full)\s+){0,2}(?:(?:costs?|fees?)\s+(?:of|for)\s+(?:(?:the|a|his|her|their)\s+)?)?"
    r"(?:(?:work|employment|entry)\s+)?(?:visa|placement)\b(?![\s\-]+(?:renewal|extension))",
    re.IGNORECASE,
)
# Taking back a loan or advance, usually in instalments, is not a general permission to deduct pay.
_LOAN_WORDS_RE = re.compile(
    r"قرض|(?<!\w)[وبلكف]{0,2}(?:ال|لل)?سلف(?:ة|ه)?(?!\w)|[أا]قساط|\bloans?\b|\binstall?ments?\b|\badvance\s+(?:pay|salary|payment)|कर्ज|उधार|किस्त",
    re.IGNORECASE,
)
# Every employment contract form has a line for these, so silence from both readers
# means the line was not read, not that the contract omits the term.
_ALWAYS_ON_CONTRACT_FORMS = ("basic_pay", "job_title", "contract_length_months")
_BRACKETS_RE = re.compile(r"\(([^()]*)\)")

# A ceiling on the week's hours, as the law words it and forms print it. It is not the hours agreed.
_CEILING_RE = re.compile(
    r"(?<!\w)و?[أا]?لا\s+(?:يجوز\s+[أا]ن\s+)?(?:تزيد|يزيد|تتجاوز|يتجاوز|تتعدى|يتعدى)(?!\w)"
    r"|(?<!\w)و?[بكل]?(?:ال)?حد\s+(?:ال)?(?:أقصى|اقصى)"
    r"|\b(?:(?:not|never)\s+(?:to\s+)?|cannot\s+)(?:exceed(?:ing)?|(?:be\s+)?(?:more|longer)\s+than)\b"
    r"|\bno(?:\s+\w+)?\s+(?:more|longer)\s+than\b|\bmax(?:imum)?\b|\bat\s+most\b|\bup\s+to\b(?=\W*\d)"
    r"|अधिकतम|अधिक\s+से\s+अधिक|(?:ज\u093c?|\u095b)्यादा\s+से\s+(?:ज\u093c?|\u095b)्यादा"
    r"|से\s+(?:अधिक|(?:ज\u093c?|\u095b)्यादा)\s+(?:नहीं|न(?![\u0900-\u097f]))",
    re.IGNORECASE,
)


def _duration_matches_quote(fact_name: str, parsed: int | float, quote: str) -> bool | None:
    """Check a months/days duration against the units written in the quote.

    Returns None when the quote writes no amount with a unit, so the plain
    number check applies.
    """
    if duration_is_inexact(quote) or _APPROX_WORDS_RE.search(clean_quote(quote)):
        return False
    scale = {"month": 1, "year": 12} if fact_name == "contract_length_months" else {"day": 1, "month": 30}
    # Clause numbers ("البند 2 - سنة") are not amounts. Ranges were checked on the whole quote above.
    text, mentions = duration_mentions(_DURATION_MARKER_RE.sub(" ", clean_quote(quote)))
    for (_, end, amount, unit), (start, _, next_amount, next_unit) in zip(mentions, mentions[1:]):
        same = unit in scale and next_unit in scale and scale[unit] * amount == scale[next_unit] * next_amount
        if not same and _JOINED_DURATIONS_RE.fullmatch(text[end:start]):
            return False
    # "may be extended by two months": the first amount belongs to the extension, not the period.
    lead = text[: mentions[0][0]] if mentions else text
    if _EXTENSION_WORDS_RE.search(lead):
        return False
    durations = [(amount, unit) for _, _, amount, unit in mentions]
    # A clause stating both the term and the probation period: order does not say which is which.
    other = _PROBATION_WORDS_RE if fact_name == "contract_length_months" else _TERM_WORDS_RE
    if other.search(clean_quote(quote)) and len({scale[u] * n for n, u in durations if u in scale}) > 1:
        return False
    if durations:
        # The first amount in a usable unit is the base period; later ones are usually extensions.
        for amount, unit in durations:
            if unit in scale:
                return parsed == scale[unit] * amount
        return False
    unstated = ("year",) if fact_name == "contract_length_months" else ("month", "year", "week")
    return False if mentions_duration_unit(quote, *unstated) else None


def _is_rest_only(text: str) -> bool:
    return bool(_REST_WORDS_RE.search(text)) and not _WORK_WORDS_RE.search(_NOT_WORKING_TIME_RE.sub(" ", text))


def _strip_clause_markers(text: str) -> str:
    return _CLAUSE_MARKER_RE.sub(" ", text)


def _matched_numbers(pattern: re.Pattern[str], text: str) -> list[int | float]:
    values: list[int | float] = []
    for match in pattern.finditer(text):
        raw = next((g for g in match.groups() if g is not None), None)
        if raw is None:
            continue
        num = float(raw)
        values.append(int(num) if num.is_integer() else num)
    return values


_DAILY_SCOPE_RE = re.compile(
    r"\b(?:per\s+day|/day|daily)\b|يوميا|في\s+اليوم|اليومية|रोज़|रोज|प्रतिदिन",
    re.IGNORECASE,
)
_WEEKLY_SCOPE_RE = re.compile(
    r"\b(?:per\s+week|/week|weekly|(?:each|every)\s+week)\b"
    r"|[أا]سبوعيا|في\s+ال[أا]سبوع(?!ين)|كل\s+[أا]سبوع(?!ين)|ال[أا]سبوعية|[أا]سبوعية",
    re.IGNORECASE,
)
_NON_WEEKLY_PERIOD_RE = re.compile(
    r"\b(?:per\s+month|/month|monthly|this\s+month|a\s+month|(?:each|every)\s+month"
    r"|per\s+year|/year|yearly|annually|a\s+year|(?:each|every)\s+year"
    r"|a\s+fortnight|fortnightly|(?:each|every)\s+fortnight)\b"
    r"|شهريا|في\s+الشهر|سنويا|في\s+السنة",
    re.IGNORECASE,
)
# Whole-line plain Hinglish shapes only; anything extra stays "cannot verify".
_HINGLISH_DAILY_HOURS_RE = re.compile(
    r"(?:duty\s+)?(?:roz|har\s+din)\s+(\d+(?:\.\d+)?)\s*ghante(?:\s+(?:duty|kaam))?",
    re.IGNORECASE,
)
_HINGLISH_WEEKLY_DAYS_OFF_RE = re.compile(
    r"(?:hafte\s+mein|har\s+hafte)\s+(\d+)\s+(?:din\s+)?chutti(?:\s+(?:hai|milegi))?",
    re.IGNORECASE,
)
_PROMISE_DUTY_HOUR_RE = re.compile(
    r"(?:\b(?:duty|ड्यूटी)\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*(?:hrs?|hours?|ghante|घंटे|घंटा)\b"
    r"|\b(\d+(?:\.\d+)?)\s*(?:hrs?|hours?|ghante|घंटे|घंटा)\s+(?:duty|ड्यूटी)\b)",
    re.IGNORECASE,
)
_PROMISE_FREE_HOUSING_VALUES = frozenset(
    {
        "free housing",
        "free accommodation",
        "housing provided at no cost",
        "free food & stay",
        "free food and stay",
        "free food & accommodation",
        "free food and accommodation",
        "free room & board",
        "free room and board",
        "free room and food",
        "free stay",
        "free stay & food",
        "khana rehna free",
        "food & stay free",
    }
)
# Exact full phrases only; longer or mixed text ("no allowances except food") falls through unchanged.
_NO_ALLOWANCES_PHRASES = frozenset(
    {
        "no allowances",
        "no allowance",
        "without allowances",
        "zero allowances",
        "कोई भत्ता नहीं",
        "कोई भत्ते नहीं",
        "बिना भत्ते",
        "बिना भत्ता",
        "भत्ता नहीं",
        "भत्ते नहीं",
        "لا توجد بدلات",
        "لا يوجد بدل",
        "لا يوجد بدلات",
        "بدون بدلات",
        "بلا بدلات",
        "لا بدلات",
    }
)
_NO_ALLOWANCES_VALUES = _NO_ALLOWANCES_PHRASES | frozenset({"none", "nil", "zero", "0", "0.0"})
_WHOLE_CLAUSE_DELIMS = (".", "\n", ";", "!", "?", "؛", "।")


def _normalize_no_allowances_text(text: str) -> str:
    return re.sub(r"\s+", " ", strip_marks(text)).strip().rstrip(".।!?;؛:").strip().casefold()


def _is_zero_or_no_allowances_value(value: FactValue) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value == 0
    if isinstance(value, str):
        return _normalize_no_allowances_text(value) in _NO_ALLOWANCES_VALUES
    return False


def _quote_is_whole_clause_in_corpus(quote: str, corpus: str) -> bool:
    norm_q = _normalize_no_allowances_text(quote)
    norm_c = re.sub(
        r"[ \t\f\v]+",
        " ",
        strip_marks(corpus).replace("\r\n", "\n").replace("\r", "\n"),
    ).strip().casefold()
    if not norm_q:
        return False
    # Split only on sentence/line delimiters so ", except ..." stays part of the clause.
    clause_re = re.compile("[" + "".join(re.escape(d) for d in _WHOLE_CLAUSE_DELIMS) + "]")
    return any(_normalize_no_allowances_text(part) == norm_q for part in clause_re.split(norm_c))
_PROMISE_FREE_HOUSING_QUOTE_RE = re.compile(
    r"\b(?:"
    r"free\s+(?:food\s*(?:&|and)\s*)?(?:housing|accommodation|stay|room|board|lodging)"
    r"|(?:food\s*(?:&|and)\s*)?(?:housing|accommodation|stay|room)\s+(?:is\s+)?(?:free|provided\s+(?:free|at\s+no\s+cost))"
    r"|housing\s+provided\s+at\s+no\s+cost"
    r"|khana\s+rehna\s+free|rehna\s+free|मुफ्त\s+रहना"
    r")\b"
    r"|(?:يوفر\s+(?:صاحب\s+العمل\s+)?السكن\s+مجاناً|(?:السكن|سكن)\s+(?:مجاني|مجاناً|بالمجان))",
    re.IGNORECASE,
)
_PAID_HOUSING_RE = re.compile(
    r"\b(?:"
    r"(?:no|not|without)\s+free\s+(?:housing|accommodation|stay|room|board|lodging)"
    r"|(?:accommodation|housing|stay|room)\s+(?:is\s+)?(?:paid\s+by\s+(?:the\s+)?worker|not\s+free|deducted)"
    r"|(?<!at\s)(?<!no\s)(?<!without\s)(?<!zero\s)(?<!at\sno\s)\b(?:cost|costs|charge|charges|rent|fee)"
    r")\b"
    r"|لا\s+يوفر\s+السكن|السكن\s+غير\s+مجاني|على\s+حساب\s+العامل",
    re.IGNORECASE,
)

# Order specific multi-word Gulf currencies (QAR, OMR, BHD) before generic SAR riyal/ريال and KWD dinar/دينار.
_CURRENCY_QUOTE_PATTERNS: dict[str, str] = {
    "QAR": r"(?:\bqar\b|\bqr\b|\bqatari\s+riyals?\b|ر\.?ق|ريالا?\s+قطري)",
    "OMR": r"(?:\bomr\b|\bro\b|\bomani\s+rials?\b|ر\.?ع|ريالا?\s+عماني)",
    "BHD": r"(?:\bbhd\b|\bbd\b|\bbahraini\s+dinars?\b|د\.?ب|دينارا?\s+بحريني)",
    "AED": r"(?:\baed\b|\bdhs?\b|\bdirhams?\b|د\.?إ|درهم(?:\s+إماراتي)?)",
    "KWD": r"(?:\bkwd\b|\bkd\b|\bkuwaiti\s+dinars?\b|د\.?ك|دينار(?:\s+كويتي)?)",
    "INR": r"(?:\binr\b|\brs\.?(?=\s|\d|$)|\brupees?\b|\brupaye\b|\brupiye\b|\brupya\b|रुपये|रुपए|रुपया|₹)",
    "USD": r"(?:\busd\b|\$)",
    "SAR": r"(?:\bsar\b|\bsr\b|\bsaudi\s+riyals?\b|\briyals?\b|ر\.?س|ريال(?:\s+سعودي)?)",
}
_ANY_CURRENCY_RE = re.compile("|".join(_CURRENCY_QUOTE_PATTERNS.values()), re.IGNORECASE)
_NAMED_CURRENCY_RE = re.compile(
    "|".join(f"(?P<{curr}>{pat})" for curr, pat in _CURRENCY_QUOTE_PATTERNS.items()),
    re.IGNORECASE,
)
_AMT_EXPR = (
    r"(?:dedh\s+haza?ar|dhai\s+haza?ar|[a-z]+\s+(?:haza?ar|sau|lakh|lac)"
    r"|\d[\d,]*(?:\.\d+)?(?:\s*k|\s+(?:haza?ar|sau|lakh|lac))?)"
)
_RANGE_OR_AMT = rf"{_AMT_EXPR}(?:\s*(?:-|–|—|to|se|से)\s*{_AMT_EXPR})?"
_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:no|not|never|without|none|neither|nahi|nahin|mat)\b|नहीं|बिना|لا|ليس|غير",
    re.IGNORECASE,
)


# The amount may be spelled out again in words, in brackets or before the currency.
_PAY_FORM_LINE_RE = re.compile(
    r"(?:أجر|اجر|راتب)[^\d]*\d[\d,]*(?:\.\d+)?\s*(?:\([^\d()]*\)\s*)?فقط\s*"
    rf"(?:[^\d\s.،؛()%]+\s+){{0,6}}?(?:{_ANY_CURRENCY_RE.pattern})"
)


def _target_currency_from_unit(norm_unit: str | None) -> str | None:
    if not norm_unit:
        return None
    head = norm_unit.split("/", 1)[0].strip().upper()
    return head if head in _CURRENCY_QUOTE_PATTERNS else None


def _currency_bound_numbers(norm_quote: str, target_currency: str) -> list[int | float] | None:
    """Bind each amount in `norm_quote` to a single currency; prefer full multi-word currency tokens."""
    curr_tokens = [(m.lastgroup, m.span()) for m in _NAMED_CURRENCY_RE.finditer(norm_quote) if m.lastgroup]
    if not curr_tokens:
        return None

    by_currency: dict[str, list[int | float]] = {c: [] for c in _CURRENCY_QUOTE_PATTERNS}
    claimed_amt_spans: list[tuple[int, int]] = []
    # Also mark every matched currency span so suffix amounts cannot match inside another currency name.
    token_owner_by_start = {span[0]: curr for curr, span in curr_tokens}

    def _overlaps(span: tuple[int, int]) -> bool:
        return any(not (span[1] <= s or span[0] >= e) for s, e in claimed_amt_spans)

    # Pass 1: suffix-bound amounts where the currency token at match.start(curr) is the full token owner.
    suffix_re = re.compile(
        rf"({_RANGE_OR_AMT})\s*(?:per\s+(?:month|year)|/(?:month|year))?\s*({_ANY_CURRENCY_RE.pattern})",
        re.IGNORECASE,
    )
    for match in suffix_re.finditer(norm_quote):
        amt_span = match.span(1)
        curr_start = match.start(2)
        owner_curr = token_owner_by_start.get(curr_start)
        if owner_curr is None or _overlaps(amt_span):
            continue
        claimed_amt_spans.append(amt_span)
        for n in extract_promise_numbers(match.group(1)):
            if n not in by_currency[owner_curr]:
                by_currency[owner_curr].append(n)

    # Pass 2: prefix-bound amounts using exact matched currency tokens.
    prefix_re = re.compile(rf"({_ANY_CURRENCY_RE.pattern})\s*[:\-]?\s*({_RANGE_OR_AMT})", re.IGNORECASE)
    for match in prefix_re.finditer(norm_quote):
        curr_start = match.start(1)
        owner_curr = token_owner_by_start.get(curr_start)
        amt_span = match.span(2)
        if owner_curr is None or _overlaps(amt_span):
            continue
        claimed_amt_spans.append(amt_span)
        for n in extract_promise_numbers(match.group(2)):
            if n not in by_currency[owner_curr]:
                by_currency[owner_curr].append(n)

    return by_currency.get(target_currency, [])


def _quote_in_corpus(quote: str, corpus: str) -> bool:
    """Verify quote is a token-bounded span in corpus without cropping enclosing negation or grouped numbers."""
    # Unseen characters are dropped first: one inside "not" must not hide it.
    quote, corpus = remove_invisible(quote), remove_invisible(corpus)
    norm_q = re.sub(r"\s+", " ", normalize_arabic_digits(quote)).strip().casefold()
    # Preserve line breaks in corpus so prior-line negations (e.g. "No agent fee\nWorker keeps...") stay separate.
    norm_c = re.sub(r"[ \t\f\v]+", " ", normalize_arabic_digits(corpus).replace("\r\n", "\n").replace("\r", "\n")).strip().casefold()
    if not norm_q:
        return False

    prefix_boundary = r"(?<!\w)(?<!\d[,.])" if norm_q[0].isalnum() else ""
    suffix_boundary = r"(?!\w)(?![,.]\d)" if norm_q[-1].isalnum() else ""
    escaped_parts = [re.escape(part) for part in norm_q.split(" ")]
    flex_q = r"\s+".join(escaped_parts)
    pattern = re.compile(f"{prefix_boundary}{flex_q}{suffix_boundary}")

    for match in pattern.finditer(norm_c):
        # Check enclosing clause prefix up to nearest sentence/line delimiter for cropped negation.
        start = match.start()
        clause_start = 0
        for delim in (".", "\n", ";", "!", "?", "،", "؛"):
            idx = norm_c.rfind(delim, 0, start)
            if idx != -1 and idx + 1 > clause_start:
                clause_start = idx + 1
        enclosing_prefix = norm_c[clause_start:start]
        if _NEGATION_PREFIX_RE.search(enclosing_prefix):
            continue
        return True
    return False
_QUOTE_RANGE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?(?:\s*k|\s+(?:hazaar|hazar|sau))?)\s*(?:-|–|—|to|se|से)\s*"
    r"(\d+(?:\.\d+)?(?:\s*k|\s+(?:hazaar|hazar|sau))?)\b",
    re.IGNORECASE,
)
_QUOTE_APPROX_RE = re.compile(
    r"\b(?:approx\.?|approximately|around|about|roughly|nearly|lagbhag|लगभग|करीब)\s+(?:\w+\s+){0,2}?(\d+(?:\.\d+)?(?:\s*k|\s+(?:hazaar|hazar|sau))?)\b|~\s*(\d+(?:\.\d+)?(?:\s*k)?)",
    re.IGNORECASE,
)
_APPROX_WORDS_RE = re.compile(
    r"\b(?:approx\.?|approximately|around|about|roughly|nearly|lagbhag|takriban)\b|~|लगभग|करीब|تقريبا|حوالي|نحو",
    re.IGNORECASE,
)
_VAGUE_CLAIM_RE = re.compile(
    r"\b(?:good\s+salary|best\s+(?:company|salary|pay)|handsome\s+(?:salary|package)|accha\s+pagar|achha\s+salary|good\s+package|flexible\s+hours)\b",
    re.IGNORECASE,
)


_PCT_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%")
_NO_FEE_PROMISE_RE = re.compile(
    r"(?:"
    r"\b(?:"
    r"no\s+(?:agent|agency|recruitment|recruiting|visa|service|processing|office)?\s*(?:fees?|charges?|cost)"
    r"|zero\s+(?:agent|agency|recruitment|recruiting|visa|service|processing)?\s*(?:fees?|charges?)"
    r"|free\s+visa|visa\s+(?:is\s+|bilkul\s+)?free|fee[\s\-]free|without\s+(?:any\s+)?fees?"
    r"|free\s+of\s+(?:cost|charge)|company\s+(?:pays?|bears?|covers?)|employer\s+(?:pays?|bears?|covers?)"
    r"|koi\s+(?:agent\s+)?(?:fee|fees|charge|charges|paisa|paise|kharcha)\s+nahi(?:n)?"
    r"|(?:fee|fees|charge|paisa|paise)\s+nahi(?:n)?(?:\s+lagega|\s+dena)?"
    r"|muft\s+visa|bilkul\s+free|company\s+(?:bharegi|degi)"
    r")\b"
    r"|फ्री\s+वी[ज़ज]ा|मुफ्त\s+वी[ज़ज]ा|कोई\s+(?:एजेंट\s+)?(?:फीस|शुल्क|चार्ज|पैसा|पैसे|खर्च)\s+नहीं"
    r"|नि[ः]?शुल्क|फीस\s+नहीं|कंपनी\s+(?:देगी|भरेगी)"
    r"|بدون\s+رسوم|لا\s+توجد\s+رسوم|تأشيرة\s+مجانية"
    r")",
    re.IGNORECASE,
)
_NEGATED_FREE_RE = re.compile(
    r"\b(?:not|no|never|isn't|is\s+not|without)\s+(?:a\s+)?(?:free\s+visa|visa\s+free|free\s+of\s+(?:cost|charge)|zero\s+fee)\b"
    r"|\b(?:free\s+visa|visa\s+free)\s+nahi(?:n)?\b"
    r"|फ्री\s+वी[ज़ज]ा\s+नहीं|मुफ्त\s+वी[ज़ज]ा\s+नहीं",
    re.IGNORECASE,
)
_FEE_EXCEPTION_RE = re.compile(
    r"(?:"
    r"\b(?:but|except|excluding|lekin|magar|alag|separate(?:ly)?|extra|plus|additional)\b"
    r"|\b(?:only\s+pay|must\s+pay|have\s+to\s+pay|pay\s+for|paid\s+by\s+(?:the\s+)?worker|worker\s+pays?|worker\s+to\s+pay|you\s+pay|candidate\s+pays?)\b"
    r"|\b(?:khud\s+(?:dena|bharna)|apna\s+kharch|(?<!nahi\s)(?<!nahin\s)lagega|(?<!nahi\s)(?<!nahin\s)dena\s+(?:hoga|padega)|bharna\s+hoga)\b"
    r"|लेकिन|मगर|अलग|सिर्फ|अतिरिक्त|खुद\s+(?:देना|भरना)|(?<!नहीं\s)देना\s+(?:होगा|पड़ेगा)|(?<!नहीं\s)लगेगा|भरना\s+होगा"
    r")",
    re.IGNORECASE,
)


def _normalize_license_for_compare(value: str) -> str:
    """Normalize licence strings for dual-reading agreement (digits, strip spaces/dashes/slashes, uppercase)."""
    normalized = normalize_arabic_digits(value)
    return re.sub(r"[\s\-/]+", "", normalized).upper()


def _normalize_job_title_for_compare(value: str) -> str:
    """Fold only spelling/punctuation differences like 'AC' vs 'A/C' / 'A.C.'."""
    title = re.sub(r"\s+", " ", normalize_arabic_digits(value).strip().lower()).rstrip(".")
    title = re.sub(r"\ba\s*/\s*c(?=\s|$)", "ac", title)
    title = re.sub(r"\ba\.\s*c\.?(?=\s|$)", "ac", title)
    return re.sub(r"\s+", " ", title).strip()


def _extract_fee_numbers_in_quote(norm_quote: str) -> list[int | float]:
    """Extract numeric, Hinglish, Devanagari, and English word amounts from a fee quote."""
    nums = list(extract_promise_numbers(norm_quote))
    for w_num in extract_english_word_numbers(norm_quote):
        if w_num not in nums:
            nums.append(w_num)
    return nums


def _is_grounded_zero_fee(
    norm_quote: str,
    target_currency: str | None,
    *,
    promise_mode: bool,
) -> bool:
    """Verify a zero recruitment_fee_amount is explicit and not a partial-free trap."""
    if _NEGATED_FREE_RE.search(norm_quote) or _FEE_EXCEPTION_RE.search(norm_quote):
        return False

    stripped_pct = _PCT_TOKEN_RE.sub(" ", norm_quote)
    quote_nums = _extract_fee_numbers_in_quote(stripped_pct)
    if any(n != 0 for n in quote_nums):
        return False

    if 0 in quote_nums:
        if target_currency is not None:
            bound = _currency_bound_numbers(norm_quote, target_currency)
            if bound is not None and 0 not in bound:
                return False
        return True

    return promise_mode and bool(_NO_FEE_PROMISE_RE.search(norm_quote))


def _fee_number_matches_quote(
    parsed: int | float,
    norm_unit: str | None,
    norm_quote: str,
    *,
    promise_mode: bool,
) -> bool:
    """Verify recruitment_fee_amount number is grounded in its own source_text quote."""
    if parsed < 0:
        return False
    target_currency = _target_currency_from_unit(norm_unit)
    if parsed == 0:
        return _is_grounded_zero_fee(norm_quote, target_currency, promise_mode=promise_mode)

    quote_nums = _extract_fee_numbers_in_quote(norm_quote)
    if parsed not in quote_nums:
        return False

    if target_currency is not None:
        bound_nums = _currency_bound_numbers(norm_quote, target_currency)
        if bound_nums is not None:
            if parsed in bound_nums:
                return True
            eng_nums = extract_english_word_numbers(norm_quote)
            if not bound_nums and parsed in eng_nums:
                curr_tokens = [m.lastgroup for m in _NAMED_CURRENCY_RE.finditer(norm_quote) if m.lastgroup]
                return target_currency in curr_tokens
            return False
    return True


def _normalize_recruitment_fee_extraction(
    raw: RawFactExtraction,
    quote: str,
    norm_unit: str | None,
    *,
    promise_mode: bool,
) -> RawFactExtraction:
    """Ground recruitment_fee_amount against its own source_text quote."""
    norm_quote = _strip_clause_markers(normalize_arabic_digits(quote))
    if norm_unit and norm_unit.isupper() and len(norm_unit) == 3:
        fee_unit: str | None = norm_unit
    elif norm_unit:
        fee_unit = norm_unit.upper()
    else:
        fee_unit = None

    def _cannot_verify() -> RawFactExtraction:
        return RawFactExtraction(
            fact=raw.fact,
            status="cannot_verify",
            value=None,
            unit=fee_unit,
            source_text=quote,
            page=raw.page,
        )

    value = raw.value
    if promise_mode:
        range_val = parse_range_value(value)
        if range_val is not None:
            lo_s, hi_s = range_val.split("-", 1)
            lo = parse_number(lo_s)
            hi = parse_number(hi_s)
            if (
                lo is None
                or hi is None
                or not _fee_number_matches_quote(lo, fee_unit, norm_quote, promise_mode=True)
                or not _fee_number_matches_quote(hi, fee_unit, norm_quote, promise_mode=True)
            ):
                return _cannot_verify()
            return RawFactExtraction(
                fact=raw.fact, status="read", value=range_val, unit=fee_unit, source_text=quote, page=raw.page
            )

        approx_val = parse_approx_value(value)
        if approx_val is not None:
            num = parse_number(approx_val.split(" ", 1)[1])
            if (
                num is None
                or not _QUOTE_APPROX_RE.search(norm_quote)
                or not _fee_number_matches_quote(num, fee_unit, norm_quote, promise_mode=True)
            ):
                return _cannot_verify()
            return RawFactExtraction(
                fact=raw.fact, status="read", value=approx_val, unit=fee_unit, source_text=quote, page=raw.page
            )

        parsed = parse_promise_scalar(value if not isinstance(value, bool) else None)
        if parsed is None:
            return _cannot_verify()

        for r_match in _QUOTE_RANGE_RE.finditer(norm_quote):
            r_lo = parse_promise_scalar(r_match.group(1))
            r_hi = parse_promise_scalar(r_match.group(2))
            if r_lo is not None and r_hi is not None and parsed in (r_lo, r_hi) and r_lo != r_hi:
                return _cannot_verify()

        for a_match in _QUOTE_APPROX_RE.finditer(norm_quote):
            raw_approx_tok = next((g for g in a_match.groups() if g is not None), None)
            if raw_approx_tok is not None and parse_promise_scalar(raw_approx_tok) == parsed:
                return _cannot_verify()
    else:
        parsed = parse_number(value if not isinstance(value, bool) else None)
        if parsed is None:
            return _cannot_verify()

    if not _fee_number_matches_quote(parsed, fee_unit, norm_quote, promise_mode=promise_mode):
        return _cannot_verify()

    return RawFactExtraction(
        fact=raw.fact,
        status="read",
        value=parsed,
        unit=fee_unit,
        source_text=quote,
        page=raw.page,
    )


def _numeric_matches_quote(
    fact_name: str,
    parsed: int | float,
    norm_unit: str | None,
    quote: str,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
) -> bool:
    """Verify extracted number binds to the requested term/unit in the quote and respects bounds."""
    norm_quote = _strip_clause_markers(clean_quote(quote))
    trimmed_quote = clean_quote(quote).strip().rstrip(".।!").strip()

    if fact_name == "daily_hours":
        has_daily = bool(_DAILY_SCOPE_RE.search(norm_quote))
        has_weekly = bool(_WEEKLY_SCOPE_RE.search(norm_quote))
        has_non_daily_period = bool(_NON_WEEKLY_PERIOD_RE.search(norm_quote))
        if _is_rest_only(norm_quote):
            return False
        if norm_unit == "hours/week":
            if not (0 < parsed <= 168) or not has_weekly or (has_daily and not has_weekly):
                return False
            hour_nums = _matched_numbers(_HOUR_VALUE_RE, norm_quote)
            return parsed in hour_nums
        if norm_unit in (None, "hours/day"):
            if not (0 < parsed <= 24) or (has_weekly and not has_daily):
                return False
            hinglish_match = _HINGLISH_DAILY_HOURS_RE.fullmatch(trimmed_quote)
            if hinglish_match is not None:
                if source_text_corpus is not None and not _quote_is_whole_clause_in_corpus(quote, source_text_corpus):
                    return False
                return float(hinglish_match.group(1)) == parsed
            if promise_mode and not has_non_daily_period:
                duty_nums = _matched_numbers(_PROMISE_DUTY_HOUR_RE, norm_quote)
                if parsed in duty_nums:
                    return True
            if not has_daily:
                return False
            hour_nums = _matched_numbers(_HOUR_VALUE_RE, norm_quote)
            return parsed in hour_nums
        return False

    if fact_name == "days_off":
        if not (0 <= parsed <= 7):
            return False
        if norm_unit in (None, "days/week"):
            hinglish_match = _HINGLISH_WEEKLY_DAYS_OFF_RE.fullmatch(trimmed_quote)
            if hinglish_match is not None:
                if source_text_corpus is not None and not _quote_is_whole_clause_in_corpus(quote, source_text_corpus):
                    return False
                return float(hinglish_match.group(1)) == parsed
        has_weekly = bool(_WEEKLY_SCOPE_RE.search(norm_quote))
        has_non_weekly = bool(_NON_WEEKLY_PERIOD_RE.search(norm_quote))
        if not has_weekly or has_non_weekly:
            return False
        working_nums = _matched_numbers(_WORKING_DAYS_PER_WEEK_RE, norm_quote)
        if norm_unit == "working days/week":
            return parsed in working_nums
        if norm_unit in (None, "days/week"):
            days_off_nums = _matched_numbers(_DAYS_OFF_RE, norm_quote)
            if parsed in days_off_nums and parsed not in working_nums:
                return True
            # "Working days not less than 5" leaves at most 2 days off, not 2.
            if not _FLOOR_WORDS_RE.search(norm_quote) and any(0 <= wd <= 7 and (7 - wd) == parsed for wd in working_nums):
                return True
            if not extract_numbers_in_text(norm_quote) and not _NEGATION_WORDS_RE.search(norm_quote):
                # Matched before dot leaders are removed: a stray mark may be a misread digit.
                if parsed == 1 and _ONE_REST_DAY_RE.search(_strip_clause_markers(strip_marks(quote))):
                    return True
                if parsed == 2 and _TWO_REST_DAYS_RE.search(norm_quote):
                    return True
            return False
        return False

    if fact_name in {"contract_length_months", "probation_days"}:
        # The number is stored in months or days, so a unit naming anything else is refused.
        others = ("year", "week", "day") if fact_name == "contract_length_months" else ("year", "month", "week")
        if norm_unit and mentions_duration_unit(norm_unit, *others):
            return False
        matched = _duration_matches_quote(fact_name, parsed, quote)
        if matched is not None:
            return matched

    target_currency = _target_currency_from_unit(norm_unit)
    if fact_name in {"basic_pay", "allowances", "total_pay"} and target_currency is not None:
        bound_nums = _currency_bound_numbers(norm_quote, target_currency)
        if bound_nums is not None:
            if parsed in bound_nums:
                return True
            # One other layout is understood: the printed pay line "أجرا ... 2100 فقط ... ريال".
            # The quote must hold one number and name no other currency.
            line = _PAY_FORM_LINE_RE.search(norm_quote)
            currencies = {m.lastgroup for m in _NAMED_CURRENCY_RE.finditer(norm_quote)}
            return (
                not bound_nums
                and line is not None
                and currencies == {target_currency}
                and set(extract_numbers_in_text(norm_quote)) == {parsed}
            )

    quote_nums = extract_promise_numbers(norm_quote) if promise_mode else extract_numbers_in_text(norm_quote)
    return parsed in quote_nums


def _boolean_reading(fact_name: str, value: FactValue) -> bool | None:
    """The true/false a model sent, in any of the spellings the verifier accepts."""
    if isinstance(value, bool):
        return value
    if not isinstance(value, str):
        return None
    low = re.sub(r"\s+", " ", normalize_arabic_digits(value).strip().lower()).rstrip(".")
    if low in _BOOLEAN_PHRASES.get(fact_name, {}):
        return _BOOLEAN_PHRASES[fact_name][low]
    if low in {"true", "yes", "1", "permitted", "kept"}:
        return True
    if low in {"false", "no", "0", "prohibited", "not permitted", "not kept"}:
        return False
    return None


def _normalize_single_extraction(
    raw: RawFactExtraction,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
) -> RawFactExtraction:
    """One reading after every code check. A check that breaks refuses its own fact, not the whole request."""
    try:
        return _checked_extraction(raw, promise_mode=promise_mode, source_text_corpus=source_text_corpus)
    except Exception as error:
        # The type only: an error message can carry words from the worker's document.
        _LOG.error("quote check failed for %s: %s", raw.fact, type(error).__name__)
        return RawFactExtraction(fact=raw.fact, status="cannot_verify", source_text=raw.source_text, page=raw.page)


def _checked_extraction(
    raw: RawFactExtraction,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
) -> RawFactExtraction:
    """One reading after every code check, refused when its own quote speaks against the value."""
    written = (raw.source_text or "").strip()
    if raw.status != "read" or not written:
        return _ground_extraction(raw, promise_mode=promise_mode, source_text_corpus=source_text_corpus)

    refused = RawFactExtraction(fact=raw.fact, status="cannot_verify", source_text=written, page=raw.page)
    if not remove_invisible(written).strip() or unusable_quote(raw.fact, written):
        return refused
    # The checks read the quote without unseen characters; the worker sees it as written.
    checked = _ground_extraction(
        replace(raw, source_text=remove_invisible(written)),
        promise_mode=promise_mode,
        source_text_corpus=source_text_corpus,
    )
    if checked.source_text is not None:
        checked.source_text = written
    if checked.status == "read" and raw.fact in CHECKED_FACTS:
        supported = quote_supports(raw.fact, checked.value, written) and (
            source_text_corpus is None or text_supports(raw.fact, checked.value, written, source_text_corpus)
        )
        if not supported:
            refused.unit = checked.unit
            return refused
    return checked


def _ground_extraction(
    raw: RawFactExtraction,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
) -> RawFactExtraction:
    """Enforce quote grounding, header guards, conditional deductions, and digit normalization."""
    if raw.status != "read":
        return RawFactExtraction(
            fact=raw.fact,
            status=raw.status,
            value=None,
            unit=None,
            source_text=raw.source_text,
            page=raw.page,
        )

    quote = (raw.source_text or "").strip()
    if not quote:
        return RawFactExtraction(fact=raw.fact, status="not_stated", page=raw.page)

    if source_text_corpus is not None and not _quote_in_corpus(quote, source_text_corpus):
        # Codex finding #2: pasted-text quotes must be attributable to the cleaned input.
        return RawFactExtraction(
            fact=raw.fact,
            status="cannot_verify",
            value=None,
            unit=normalize_unit(raw.unit),
            source_text=quote,
            page=raw.page,
        )

    if raw.fact == "job_title" and (raw.from_header or _is_header_boilerplate(quote)):
        return RawFactExtraction(fact=raw.fact, status="not_stated", page=raw.page)

    if raw.fact == "deductions_permitted":
        cleaned = clean_quote(quote)
        if all(
            words.search(cleaned) for words in (_OTHER_WORD_RE, _DEDUCTION_WORDS_RE, _NEGATION_WORDS_RE)
        ):
            return RawFactExtraction(fact=raw.fact, status="cannot_verify", source_text=quote, page=raw.page)

    claims_conditional = raw.conditional_only or str(raw.value).strip().lower() == "conditional"
    if raw.fact == "deductions_permitted" and claims_conditional:
        cleaned = clean_quote(quote)
        if not (_DEDUCTION_WORDS_RE.search(cleaned) and _EXCEPTION_WORDS_RE.search(cleaned)):
            return RawFactExtraction(fact=raw.fact, status="cannot_verify", source_text=quote, page=raw.page)
        return RawFactExtraction(
            fact=raw.fact,
            status="read",
            value="conditional",
            unit=None,
            source_text=quote,
            page=raw.page,
            conditional_only=True,
        )

    norm_unit = normalize_unit(raw.unit)
    value = raw.value

    if raw.fact == "allowances" and _normalize_no_allowances_text(quote) in _NO_ALLOWANCES_PHRASES:
        if source_text_corpus is not None and not _quote_is_whole_clause_in_corpus(quote, source_text_corpus):
            return RawFactExtraction(
                fact=raw.fact,
                status="cannot_verify",
                value=None,
                unit=norm_unit,
                source_text=quote,
                page=raw.page,
            )
        if _is_zero_or_no_allowances_value(value):
            return RawFactExtraction(
                fact=raw.fact,
                status="read",
                value=0,
                unit=norm_unit,
                source_text=quote,
                page=raw.page,
            )

    if raw.fact == "allowances" and isinstance(value, str):
        low_allow = re.sub(r"\s+", " ", value.strip().lower())
        if low_allow in _PROMISE_FREE_HOUSING_VALUES:
            if _PROMISE_FREE_HOUSING_QUOTE_RE.search(quote) and not _PAID_HOUSING_RE.search(quote):
                return RawFactExtraction(
                    fact=raw.fact,
                    status="read",
                    value="free housing",
                    unit=None,
                    source_text=quote,
                    page=raw.page,
                )
            return RawFactExtraction(
                fact=raw.fact,
                status="cannot_verify",
                value=None,
                unit=None,
                source_text=quote,
                page=raw.page,
            )

    if raw.fact == "recruitment_fee_amount":
        return _normalize_recruitment_fee_extraction(raw, quote, norm_unit, promise_mode=promise_mode)

    if raw.fact in NUMERIC_FACTS:
        if promise_mode:
            norm_quote = _strip_clause_markers(normalize_arabic_digits(quote))
            quote_nums = extract_promise_numbers(norm_quote)
            rest_day_in_words = _ONE_REST_DAY_RE.search(strip_marks(quote)) or _TWO_REST_DAYS_RE.search(
                clean_quote(quote)
            )
            if not quote_nums and not extract_durations(quote) and not rest_day_in_words:
                # Vague claims ("good salary", "best company") or non-numeric phrases -> not_stated.
                return RawFactExtraction(fact=raw.fact, status="not_stated", page=raw.page)

            range_val = parse_range_value(value)
            if range_val is not None:
                lo_s, hi_s = range_val.split("-", 1)
                lo = parse_number(lo_s)
                hi = parse_number(hi_s)
                if lo is None or hi is None or lo not in quote_nums or hi not in quote_nums:
                    return RawFactExtraction(
                        fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                    )
                target_currency = _target_currency_from_unit(norm_unit)
                if raw.fact in {"basic_pay", "allowances", "total_pay"} and target_currency is not None:
                    bound_nums = _currency_bound_numbers(norm_quote, target_currency)
                    if bound_nums is not None and (lo not in bound_nums or hi not in bound_nums):
                        return RawFactExtraction(
                            fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                        )
                if raw.fact == "daily_hours":
                    limit = 168 if norm_unit == "hours/week" else 24
                    if not (0 < lo <= limit and 0 < hi <= limit):
                        return RawFactExtraction(
                            fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                        )
                return RawFactExtraction(
                    fact=raw.fact, status="read", value=range_val, unit=norm_unit, source_text=quote, page=raw.page
                )

            approx_val = parse_approx_value(value)
            if approx_val is not None:
                num = parse_number(approx_val.split(" ", 1)[1])
                if num is None or not _QUOTE_APPROX_RE.search(norm_quote) or not _numeric_matches_quote(
                    raw.fact, num, norm_unit, quote, promise_mode=True, source_text_corpus=source_text_corpus
                ):
                    return RawFactExtraction(
                        fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                    )
                return RawFactExtraction(
                    fact=raw.fact, status="read", value=approx_val, unit=norm_unit, source_text=quote, page=raw.page
                )

            parsed = parse_promise_scalar(value if not isinstance(value, bool) else None)
            if parsed is None:
                if isinstance(value, str) and _VAGUE_CLAIM_RE.search(value):
                    return RawFactExtraction(fact=raw.fact, status="not_stated", page=raw.page)
                return RawFactExtraction(
                    fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                )

            # Never pick one end of a stated range (e.g. 1500 from "1500-1800 riyal").
            for r_match in _QUOTE_RANGE_RE.finditer(norm_quote):
                r_lo = parse_promise_scalar(r_match.group(1))
                r_hi = parse_promise_scalar(r_match.group(2))
                if r_lo is not None and r_hi is not None and parsed in (r_lo, r_hi) and r_lo != r_hi:
                    return RawFactExtraction(
                        fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                    )

            # A converted duration ("about 2 years" -> 24) must not lose its qualifier either.
            if raw.fact in {"contract_length_months", "probation_days"} and (
                _QUOTE_APPROX_RE.search(norm_quote) or _APPROX_WORDS_RE.search(clean_quote(quote))
            ):
                return RawFactExtraction(
                    fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                )

            # Refuse stripping "approx"/"around" from an approximate number.
            for a_match in _QUOTE_APPROX_RE.finditer(norm_quote):
                raw_approx_tok = next((g for g in a_match.groups() if g is not None), None)
                if raw_approx_tok is not None and parse_promise_scalar(raw_approx_tok) == parsed:
                    return RawFactExtraction(
                        fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                    )

            if not _numeric_matches_quote(
                raw.fact, parsed, norm_unit, quote, promise_mode=True, source_text_corpus=source_text_corpus
            ):
                return RawFactExtraction(
                    fact=raw.fact, status="cannot_verify", value=None, unit=norm_unit, source_text=quote, page=raw.page
                )
            value = parsed
        else:
            parsed = parse_number(value if not isinstance(value, bool) else None)
            if parsed is None:
                return RawFactExtraction(
                    fact=raw.fact,
                    status="cannot_verify",
                    value=None,
                    unit=norm_unit,
                    source_text=quote,
                    page=raw.page,
                )
            if not _numeric_matches_quote(
                raw.fact, parsed, norm_unit, quote, promise_mode=False, source_text_corpus=source_text_corpus
            ):
                # Review fix #4 + Codex review: require verbatim quote number (or explicit working-days/week for days_off).
                return RawFactExtraction(
                    fact=raw.fact,
                    status="cannot_verify",
                    value=None,
                    unit=norm_unit,
                    source_text=quote,
                    page=raw.page,
                )
            value = parsed
    elif raw.fact in BOOLEAN_FACTS:
        if isinstance(value, str):
            low = re.sub(r"\s+", " ", normalize_arabic_digits(value).strip().lower()).rstrip(".")
            phrase_map = _BOOLEAN_PHRASES.get(raw.fact, {})
            if low in phrase_map:
                value = phrase_map[low]
            elif low in {"true", "yes", "1", "permitted", "kept"}:
                value = True
            elif low in {"false", "no", "0", "prohibited", "not permitted", "not kept"}:
                value = False
            elif low == "conditional":
                value = "conditional"
        neg_guard = _ARABIC_NEGATIVE_GUARDS.get(raw.fact)
        if value is True and neg_guard is not None and neg_guard.search(quote):
            value = None
        if value is True and raw.fact == "deductions_permitted":
            cleaned = clean_quote(quote)
            # A loan repayment clause permits deductions in general only if it also names another reason.
            if _LOAN_WORDS_RE.search(cleaned) and (
                not _OTHER_DEDUCTION_REASON_RE.search(cleaned)
                or _EXCEPTION_WORDS_RE.search(cleaned)
                or _NEGATION_WORDS_RE.search(cleaned)
            ):
                value = None
        if not isinstance(value, bool) and value != "conditional":
            return RawFactExtraction(
                fact=raw.fact,
                status="cannot_verify",
                value=None,
                unit=None,
                source_text=quote,
                page=raw.page,
            )
    elif raw.fact == "recruitment_fees_paid_by" and isinstance(value, str):
        key = re.sub(r"\s+", " ", normalize_arabic_digits(value).strip().lower())
        value = _FEE_PAYER_ALIASES.get(key, key)
        cleaned = clean_quote(quote)
        worker_pays_visa = (
            value == "worker" and _WORKER_PAYS_VISA_RE.search(cleaned) and not _NEGATION_WORDS_RE.search(cleaned)
        )
        if not promise_mode and not (_RECRUITMENT_WORDS_RE.search(quote) or worker_pays_visa):
            return RawFactExtraction(
                fact=raw.fact, status="cannot_verify", source_text=quote, page=raw.page
            )
    elif isinstance(value, str):
        value = re.sub(r"\s+", " ", normalize_arabic_digits(value).strip())

    if value is None:
        return RawFactExtraction(fact=raw.fact, status="not_stated", page=raw.page)

    return RawFactExtraction(
        fact=raw.fact,
        status="read",
        value=value,
        unit=norm_unit,
        source_text=quote,
        page=raw.page,
    )


def _values_match(fact_name: str, val_a: FactValue, unit_a: str | None, val_b: FactValue, unit_b: str | None) -> bool:
    if fact_name in NUMERIC_FACTS:
        if val_a != val_b:
            return False
        if unit_a and unit_b and unit_a != unit_b:
            return False
        # Require unit agreement on pay and schedule fields so weekly/daily units never silently mismatch.
        if fact_name in {"basic_pay", "allowances", "total_pay", "daily_hours", "days_off"} and (unit_a != unit_b):
            return False
        return True

    if fact_name == "recruiting_agent_license":
        if isinstance(val_a, str) and isinstance(val_b, str):
            return _normalize_license_for_compare(val_a) == _normalize_license_for_compare(val_b)
        return val_a == val_b

    if fact_name == "recruitment_fee_amount":
        if val_a != val_b:
            return False
        return (unit_a or "").strip().upper() == (unit_b or "").strip().upper()

    if fact_name == "job_title" and isinstance(val_a, str) and isinstance(val_b, str):
        return _normalize_job_title_for_compare(val_a) == _normalize_job_title_for_compare(val_b)

    if isinstance(val_a, str) and isinstance(val_b, str):
        return val_a.strip().lower() == val_b.strip().lower()

    return val_a == val_b


def _empty_claim(raw: RawFactExtraction) -> bool:
    """The model said it read the fact, and gave no value or no line for it."""
    return raw.status == "read" and (raw.value is None or not (raw.source_text or "").strip())


def verify_dual_readings(
    reading_a_map: dict[str, RawFactExtraction],
    reading_b_map: dict[str, RawFactExtraction],
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
    include_recruiter_facts: bool = False,
    page_text: str | None = None,
) -> list[Fact]:
    """Compare direct-original and via-English readings across the 11 core facts (and optionally the 3 recruiter facts)."""
    verified: list[Fact] = []
    fact_list = ALL_FACT_NAMES if include_recruiter_facts else FACT_NAMES

    for fact_name in fact_list:
        # A reading with no entry for a fact did not answer it: only the model can say "not stated".
        raw_a = reading_a_map.get(fact_name) or RawFactExtraction(fact=fact_name, status="cannot_verify")
        raw_b = reading_b_map.get(fact_name) or RawFactExtraction(fact=fact_name, status="cannot_verify")

        norm_a = _normalize_single_extraction(raw_a, promise_mode=promise_mode, source_text_corpus=source_text_corpus)
        norm_b = _normalize_single_extraction(raw_b, promise_mode=promise_mode, source_text_corpus=source_text_corpus)

        # Two empty claims drop to "not stated" above, yet neither model said that.
        neither_said_so = _empty_claim(raw_a) and _empty_claim(raw_b)
        if norm_a.status == "not_stated" and norm_b.status == "not_stated" and not neither_said_so:
            verified.append(
                Fact(
                    fact=fact_name,
                    status="not_stated",
                    value=None,
                    unit=None,
                    source_text=None,
                    page=None,
                    reading_a=None,
                    reading_b=None,
                )
            )
            continue

        if norm_a.status != "read" or norm_b.status != "read":
            verified.append(
                Fact(
                    fact=fact_name,
                    status="cannot_verify",
                    value=None,
                    unit=norm_a.unit or norm_b.unit,
                    source_text=norm_a.source_text or norm_b.source_text,
                    page=norm_a.page or norm_b.page,
                    reading_a=norm_a.value,
                    reading_b=norm_b.value,
                )
            )
            continue

        conditional_disagreement = fact_name == "deductions_permitted" and {
            _boolean_reading(fact_name, raw_a.value),
            _boolean_reading(fact_name, raw_b.value),
        } == {True, False}
        if not conditional_disagreement and _values_match(
            fact_name, norm_a.value, norm_a.unit, norm_b.value, norm_b.unit
        ):
            verified.append(
                Fact(
                    fact=fact_name,
                    status="read",
                    value=norm_a.value,
                    unit=norm_a.unit or norm_b.unit,
                    source_text=norm_a.source_text or norm_b.source_text,
                    page=norm_a.page or norm_b.page,
                    reading_a=norm_a.value,
                    reading_b=norm_b.value,
                )
            )
        else:
            verified.append(
                Fact(
                    fact=fact_name,
                    status="cannot_verify",
                    value=None,
                    unit=norm_a.unit or norm_b.unit,
                    source_text=norm_a.source_text or norm_b.source_text,
                    page=norm_a.page or norm_b.page,
                    reading_a=norm_a.value,
                    reading_b=norm_b.value,
                )
            )

    by_name = {fact.fact: fact for fact in verified}
    if not promise_mode:
        silent_in_both = {
            name
            for name in _ALWAYS_ON_CONTRACT_FORMS
            if all(
                (raw := reading.get(name)) is None or raw.status == "not_stated"
                for reading in (reading_a_map, reading_b_map)
            )
        }
        _refuse_silent_form_lines(by_name, silent_in_both)
        _refuse_weekly_ceiling(by_name, (reading_a_map, reading_b_map))
        printed = _trusted_text(page_text, (reading_a_map, reading_b_map))
        _refuse_silent_rest_day(by_name, (reading_a_map, reading_b_map), printed)
        _refuse_bracketed_length(by_name, (reading_a_map, reading_b_map))
        _refuse_unverified_total(by_name)
    return verified


# Any of these in a contract's text, and a rest day nobody read may still be written there.
_REST_DAY_TEXT_RE = re.compile(
    r"\b(?:rest(?:s|ed|ing)?|off|offs|week ?offs?|day ?offs?|holidays?|weeks?|weekly|weekends?|fortnight\w*"
    r"|sabbath|vacations?|seven(?:th)?|7th|(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
    r"|mon|tue|tues|thu|thur|thurs|fri|sat|sun"
    r"|(?:work(?:ing)?|duty)[ -]?days?|days? (?:of )?(?:work|duty)|days (?:a|per|each|every|in)"
    r"|(?:every|each) (?:\d+|six|eight|ten|fourteen) days?|after (?:\d+|six) days"
    r"|rest ?days?|off ?days?|wk|bi-?weekly|monthly leave|leave (?:per|a|in a) month|mo ?- ?(?:th|fr|sa))\b"
    r"|\bdays? ?/"
)
_ENGLISH_WORD_RE = re.compile(r"\b(?:the|and|of|to|is|be|for|will|shall|per|with|by)\b")


def _plain(text: str) -> str:
    text = strip_marks(remove_invisible(unicodedata.normalize("NFKC", text)))
    return " ".join(text.split()).casefold()


def _is_latin(text: str) -> bool:
    """No letter of another script and no sign of a font that could not be read."""
    text = text.replace("\uf0b7", " ").replace("\uf0a7", " ")  # the bullets Word's symbol fonts leave
    return all(
        unicodedata.name(char, "").startswith("LATIN") if char.isalpha()
        else char.isspace() or unicodedata.category(char) not in {"Cc", "Co", "Cn"} and char != "\ufffd"
        for char in text
    )


def _trusted_text(page_text: str | None, readings: tuple[dict[str, RawFactExtraction], ...]) -> str | None:
    """The document's own text, only when it can be searched for a word and believed.

    A text layer can be reversed or in the wrong letters (our Arabic PDFs are, and Hindi
    loses marks), and a search for a word finds nothing in it. So only English is trusted:
    Latin letters throughout, a common English word on every page, every line the readers
    quoted found in it, and one of those lines three words or longer.
    """
    if not page_text:
        return None
    raw_pages = page_text.split("\f")
    pages = [_plain(page) for page in raw_pages]
    printed = " ".join(pages)
    quotes = [
        quote for reading in readings for raw in reading.values()
        if raw.status != "not_stated" and (quote := _plain(raw.source_text or "").strip(" .\"'"))
    ]
    # Letters are judged as extracted: tidying drops the control codes a broken font leaves.
    if not all(map(_is_latin, raw_pages)) or not all(map(_ENGLISH_WORD_RE.search, pages)):
        return None
    if not any(len(quote.split()) >= 3 for quote in quotes) or any(quote not in printed for quote in quotes):
        return None
    return printed


def _refuse_silent_form_lines(facts: dict[str, Fact], silent_in_both: set[str]) -> None:
    for name in silent_in_both:
        fact = facts[name]
        # A contract may state one combined salary and no separate basic line.
        if name == "basic_pay" and facts["total_pay"].status == "read":
            continue
        fact.status = "cannot_verify"


def _quotes(name: str, readings: tuple[dict[str, RawFactExtraction], ...]) -> list[str]:
    return [(raw.source_text or "").strip() if (raw := reading.get(name)) else "" for reading in readings]


def _is_ceiling_on(quote: str, value: FactValue) -> bool:
    """Whether a ceiling in this line is about this number.

    "Not more than 8 a day or 48 a week" caps 48. "48 a week (not more than 8 a day)" does not:
    a number before a ceiling counts only with no punctuation or other number between them.
    A line that writes its numbers in words is taken as capped.
    """
    text = clean_quote(quote)
    if not re.search(r"\d", text):
        return bool(_CEILING_RE.search(text))
    for found in _CEILING_RE.finditer(text):
        before = re.search(r"(\d+(?:\.\d+)?)[^\d(),;.،؛]{0,30}$", text[:found.start()])
        near = re.findall(r"\d+(?:\.\d+)?", text[found.end():]) + ([before[1]] if before else [])
        if any(float(number) == value for number in near):
            return True
    return False


def _refuse_weekly_ceiling(facts: dict[str, Fact], readings: tuple[dict[str, RawFactExtraction], ...]) -> None:
    """"Not more than 48 hours a week" on both readers' lines: a limit, not the hours agreed.

    The result would otherwise set a legal maximum against the promised day and call it better.
    One reader quoting a line without a ceiling is enough to keep the answer.
    """
    hours = facts["daily_hours"]
    if hours.status != "read" or "week" not in (hours.unit or ""):
        return
    if all(_is_ceiling_on(quote, hours.value) for quote in _quotes("daily_hours", readings)):
        hours.status, hours.value = "cannot_verify", None


def _refuse_silent_rest_day(
    facts: dict[str, Fact], readings: tuple[dict[str, RawFactExtraction], ...], printed: str | None = None,
) -> None:
    """No rest day from either reader, though one of them found the working-hours line.

    Forms write the weekly rest with the working hours, so the line was likely missed.
    With no hours line either, the contract may well say nothing about rest, and so it
    may when its own text (`printed`) has no word for one.
    """
    if printed is not None:
        # Read without brackets, "every (7) days", and with words broken over a line put back together.
        open_text = " ".join(re.sub(r"[()\[\]]", " ", printed).split())
        if not any(map(_REST_DAY_TEXT_RE.search, (open_text, open_text.replace("- ", "")))):
            return
    rest = facts["days_off"]
    found = any(
        (raw := reading.get("daily_hours")) and raw.status != "not_stated" and (raw.source_text or "").strip()
        for reading in readings
    )
    if rest.status == "not_stated" and found:
        rest.status = "cannot_verify"


def _is_bracketed_words(quote: str) -> bool:
    """A duration in brackets written in words, "(two years)", "(سنتان)", with no digits for it."""
    text, mentions = duration_mentions(quote)
    if any(char.isdigit() for start, end, _, _ in mentions for char in text[start:end]):
        return False  # "(24) months (two years)": the line gives the number too
    if duration_mentions(_BRACKETS_RE.sub(" ", clean_quote(quote)))[1]:
        return False  # "two years (renewable for one year)": stated outside the brackets
    return any(duration_mentions(inner)[1] for inner in _BRACKETS_RE.findall(clean_quote(quote)))


def _refuse_bracketed_length(facts: dict[str, Fact], readings: tuple[dict[str, RawFactExtraction], ...]) -> None:
    """The length both readers give is a word in brackets, as the standard form words its usual term.

    A reader that cannot make out a handwritten blank answers with that usual term,
    so the two can agree on words that are not on the page.
    """
    length = facts["contract_length_months"]
    if length.status == "read" and all(map(_is_bracketed_words, _quotes("contract_length_months", readings))):
        length.status, length.value = "cannot_verify", None


def _is_unitless_zero_allowance(allowance: Fact) -> bool:
    return (
        allowance.status == "read"
        and allowance.unit is None
        and isinstance(allowance.value, (int, float))
        and not isinstance(allowance.value, bool)
        and allowance.value == 0
    )


# Pay read only since the "-an" ending was accepted: "130 ريالا عمانيا".
_ACCUSATIVE_MONEY_RE = re.compile(r"ريالا\s+(?:قطري|عماني)|دينارا\s+بحريني")


def _refuse_unverified_total(facts: dict[str, Fact]) -> None:
    """A total with no printed line is only as good as the pay lines behind it.

    The engine adds up basic pay and cash allowances in code. When a part is
    unverified, or the parts cannot be added, "not stated" would be a claim
    nobody checked, so a contract's total is "cannot verify". No total is filled
    in here, on either side.
    """
    total, basic, allowances = facts["total_pay"], facts["basic_pay"], facts["allowances"]
    if total.status != "not_stated":
        return
    parts_unverified = "cannot_verify" in (basic.status, allowances.status)
    cannot_add = (
        basic.status == "read"
        and allowances.status == "read"
        and allowances.value != "free housing"
        and not _is_unitless_zero_allowance(allowances)
        and basic.unit != allowances.unit
    )
    # Such a line was "cannot verify" before, and so was the total beside it. With only that line
    # read it may be the whole salary, so nobody may claim there is no total.
    newly_read = (basic.status == "read" and allowances.status == "not_stated"
                  and _ACCUSATIVE_MONEY_RE.search(strip_marks(basic.source_text or "")))
    if parts_unverified or cannot_add or newly_read:
        total.status = "cannot_verify"
