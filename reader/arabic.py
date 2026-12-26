"""Arabic digit, punctuation, and Gulf currency/unit normalization helpers."""

from __future__ import annotations

import re

# Arabic-Indic (٠-٩), Eastern Arabic-Indic (۰-۹), and Devanagari (०-९) digits.
_ARABIC_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹०१२३४५६७८९٫٬",
    "012345678901234567890123456789.,",
)

_CURRENCY_ALIASES: dict[str, str] = {
    "sar": "SAR",
    "sr": "SAR",
    "riyal": "SAR",
    "riyals": "SAR",
    "saudi riyal": "SAR",
    "saudi riyals": "SAR",
    "ر.س": "SAR",
    "رس": "SAR",
    "ريال": "SAR",
    "ريال سعودي": "SAR",
    "aed": "AED",
    "dhs": "AED",
    "dh": "AED",
    "dirham": "AED",
    "dirhams": "AED",
    "د.إ": "AED",
    "درهم": "AED",
    "درهم إماراتي": "AED",
    "qar": "QAR",
    "qr": "QAR",
    "qatari riyal": "QAR",
    "ر.ق": "QAR",
    "ريال قطري": "QAR",
    "kwd": "KWD",
    "kd": "KWD",
    "kuwaiti dinar": "KWD",
    "د.ك": "KWD",
    "دينار": "KWD",
    "دينار كويتي": "KWD",
    "omr": "OMR",
    "ro": "OMR",
    "omani rial": "OMR",
    "ر.ع": "OMR",
    "ريال عماني": "OMR",
    "bhd": "BHD",
    "bd": "BHD",
    "bahraini dinar": "BHD",
    "bahraini dinars": "BHD",
    "د.ب": "BHD",
    "دينار بحريني": "BHD",
    "inr": "INR",
    "rs": "INR",
    "usd": "USD",
}

_PERIOD_ALIASES: dict[str, str] = {
    "month": "month",
    "monthly": "month",
    "per month": "month",
    "/month": "month",
    "/mo": "month",
    "mo": "month",
    "شهريا": "month",
    "شهرياً": "month",
    "في الشهر": "month",
    "بالشهر": "month",
    "شهري": "month",
    "شهر": "month",
    "day": "day",
    "daily": "day",
    "per day": "day",
    "/day": "day",
    "يوميا": "day",
    "يومياً": "day",
    "في اليوم": "day",
    "يوم": "day",
    "week": "week",
    "weekly": "week",
    "per week": "week",
    "/week": "week",
    "اسبوعيا": "week",
    "أسبوعياً": "week",
    "أسبوعيا": "week",
    "أسبوعيًا": "week",
    "يوميًا": "day",
    "شهريًا": "month",
    "في الأسبوع": "week",
    "اسبوع": "week",
    "أسبوع": "week",
}

_STRICT_NUMBER_RE = re.compile(
    r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$"
)

_HINGLISH_BASE_NUMS: dict[str, float] = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "tin": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "che": 6,
    "saat": 7,
    "aath": 8,
    "ath": 8,
    "nau": 9,
    "das": 10,
    "gyarah": 11,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "unnees": 19,
    "bees": 20,
    "pachees": 25,
    "tees": 30,
    "chalis": 40,
    "pachas": 50,
    "saath": 60,
    "sattar": 70,
    "assi": 80,
    "nabbe": 90,
}

_HINGLISH_MULTIPLIER_RE = re.compile(
    r"\b(?:(dedh|dhai|sadhe\s+\w+|"
    + "|".join(sorted(_HINGLISH_BASE_NUMS, key=len, reverse=True))
    + r"|\d+(?:\.\d+)?)\s+(hazaar|hazar|sau|lakh|lac))\b",
    re.IGNORECASE,
)
_SHORTHAND_K_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*k\b", re.IGNORECASE)
_RANGE_RE = re.compile(
    r"^\s*([^\s\-–—]+(?:\s+(?:hazaar|hazar|sau|lakh|lac))?)\s*(?:-|–|—|to|se|से)\s*"
    r"([^\s\-–—]+(?:\s+(?:hazaar|hazar|sau|lakh|lac))?)\s*$",
    re.IGNORECASE,
)
_APPROX_PREFIX_RE = re.compile(
    r"^\s*(?:approx\.?|approximately|around|about|roughly|nearly|~|lagbhag|लगभग|करीब)\s+(.+?)\s*$",
    re.IGNORECASE,
)


def normalize_arabic_digits(text: str) -> str:
    """Convert Arabic-Indic (٠-٩), Eastern Arabic, and Devanagari (०-९) digits to ASCII 0-9."""
    return text.translate(_ARABIC_DIGIT_TRANSLATION)


normalize_indic_digits = normalize_arabic_digits


_ARABIC_MARKS_RE = re.compile(r"[\u0610-\u061a\u0640\u064b-\u065f\u0670]")
_DOT_LEADER_RE = re.compile(r"\.{2,}|…+")
_BRACKETED_NUMBER_RE = re.compile(r"[(\[]\s*(\d(?:[\d,.]*\d)?)\s*[)\]]")


def strip_marks(text: str) -> str:
    """Normalize digits and drop Arabic vowel marks, keeping every other character."""
    return _ARABIC_MARKS_RE.sub("", normalize_arabic_digits(text))


def clean_quote(text: str) -> str:
    """Remove layout noise from a quoted form line without changing what it says.

    Arabic vowel marks, dotted blank leaders and brackets around a filled-in number
    sit between a value and its unit on real forms: "( ١٥٠٠ ) درهم", "أسبوعيًا".
    """
    text = _DOT_LEADER_RE.sub(" ", strip_marks(text))
    return _BRACKETED_NUMBER_RE.sub(r" \1 ", text)


# Number words that can precede a duration unit. Only whole words that are written
# in the quote are converted; nothing is inferred from context.
_DURATION_NUMBER_WORDS: dict[str, int] = {
    "واحد": 1, "واحدة": 1, "اثنين": 2, "اثنان": 2, "ثلاث": 3, "ثلاثة": 3,
    "اربع": 4, "أربع": 4, "اربعة": 4, "أربعة": 4, "خمس": 5, "خمسة": 5,
    "ست": 6, "ستة": 6, "سبع": 7, "سبعة": 7, "ثمان": 8, "ثماني": 8, "ثمانية": 8,
    "تسع": 9, "تسعة": 9, "عشر": 10, "عشرة": 10, "ثلاثين": 30, "ثلاثون": 30,
    "ستين": 60, "ستون": 60, "تسعين": 90, "تسعون": 90,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "thirty": 30, "sixty": 60,
    "ninety": 90,
    "ek": 1, "do": 2, "teen": 3, "chhe": 6, "एक": 1, "दो": 2, "तीन": 3, "छह": 6,
}
_DURATION_UNITS: dict[str, str] = {
    "year": r"(?:سنة|سنه|سنوات|عاما|عام|أعوام|اعوام|years?|yrs?|saal|साल|वर्ष)",
    "month": r"(?:شهرا|شهر|أشهر|اشهر|شهور|months?|mahin[ae]|mahino|महीने|महीना|महीनों)",
    "week": r"(?:أسبوع|اسبوع|أسابيع|اسابيع|weeks?|hafte|हफ्ते)",
    "day": r"(?:يوما|يوم|أيام|ايام|days?|din|दिन)",
}
_DUAL_DURATIONS: dict[str, str] = {
    "year": r"(?:سنتان|سنتين|عامان|عامين)",
    "month": r"(?:شهران|شهرين)",
    "week": r"(?:أسبوعان|أسبوعين|اسبوعين)",
    "day": r"(?:يومان|يومين)",
}
_PLURAL_WITH_ARTICLE: dict[str, str] = {
    "year": r"(?:السنوات|الأعوام|الاعوام)",
    "month": r"(?:الأشهر|الاشهر|الشهور)",
    "day": r"(?:الأيام|الايام)",
}
_NUMBER_OR_WORD = (
    r"(\d+(?:\.\d+)?|" + "|".join(sorted(_DURATION_NUMBER_WORDS, key=len, reverse=True)) + r")"
)


def duration_mentions(text: str) -> tuple[str, list[tuple[int, int, float, str]]]:
    """Return the cleaned quote and (start, end, amount, unit) for each duration written in it."""
    cleaned = clean_quote(text).casefold()
    found: list[tuple[int, int, float, str]] = []
    for unit, words in _DURATION_UNITS.items():
        for match in re.finditer(rf"(?<![\w.,]){_NUMBER_OR_WORD}[\s\-]*{words}(?!\w)", cleaned):
            raw = match.group(1)
            amount = float(_DURATION_NUMBER_WORDS.get(raw, 0) or raw)
            found.append((match.start(), match.end(), amount, unit))
        for match in re.finditer(rf"(?<!\w){words}\s+(?:واحدة|واحد)(?!\w)", cleaned):
            found.append((match.start(), match.end(), 1.0, unit))
    for unit, words in _DUAL_DURATIONS.items():
        for match in re.finditer(rf"(?<!\w)[ولب]?{words}(?!\w)", cleaned):
            found.append((match.start(), match.end(), 2.0, unit))
    for unit, words in _PLURAL_WITH_ARTICLE.items():
        for match in re.finditer(rf"(?<!\w){words}\s+ال{_NUMBER_OR_WORD}(?!\w)", cleaned):
            raw = match.group(1)
            found.append((match.start(), match.end(), float(_DURATION_NUMBER_WORDS.get(raw, 0) or raw), unit))
    return cleaned, sorted(found)


def extract_durations(text: str) -> list[tuple[float, str]]:
    """Return (amount, unit) pairs written in a quote, in the order they appear."""
    return [(amount, unit) for _, _, amount, unit in duration_mentions(text)[1]]


_UNIT_NUMERALS = (
    r"(?:واحد|اثنين|اثنان|أحد|احد|إحدى|احدى|اثنا|اثني|اثنتا|ثلاث|ثلاثة|أربع|اربع|أربعة|اربعة|"
    r"خمس|خمسة|ست|ستة|سبع|سبعة|ثمان|ثماني|ثمانية|تسع|تسعة)"
)
_ARABIC_TENS = r"(?:عشر|عشرة|(?:عشر|ثلاث|أربع|اربع|خمس|ست|سبع|ثمان|تسع)(?:ين|ون))"
_ANY_UNIT = "|".join([*_DURATION_UNITS.values(), *_DUAL_DURATIONS.values()])
_INEXACT_DURATION_RE = re.compile(
    # Compound numbers ("fifteen", "thirty five"): only one word of them would be matched.
    rf"(?<!\w)[وبلك]?(?:ال)?{_UNIT_NUMERALS}\s+(?:و\s*)?(?:ال)?{_ARABIC_TENS}(?!\w)"
    # Hundreds: only the words after them would be matched.
    r"|\bhundred\b|\bsau\b|(?<!\w)सौ(?![\w\u0900-\u097f])"
    r"|(?<!\w)[وبلك]?(?:ال)?(?:مائة|مئة|مائتين|مئتين|مائتان|مئتان)(?!\w)"
    r"|\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[\s\-]+"
    r"(?:one|two|three|four|five|six|seven|eight|nine)\b"
    # Halves and quarters. "أربع" (four) contains "ربع" (quarter), so whole words only.
    r"|(?<!\w)[وبلك]?(?:ال)?(?:نصف|ربع)(?!\w)|\bhalf\b|\bquarter\b|आधा|साढ़े|डेढ़|\bdedh\b|\bsadhe\b"
    # Ranges and alternatives: "1-2 years", "3 or 6 months", "سنة أو سنتين".
    rf"|(?<!\w){_NUMBER_OR_WORD}\s*(?:-|–|—|/|(?<!\w)(?:to|or|se)(?!\w)|(?<!\w)(?:إلى|الى|أو|او|या|से)(?!\w))\s*"
    # A unit must follow, so that dates such as 01/01/2024 are not read as ranges.
    rf"{_NUMBER_OR_WORD}\s*(?:{_ANY_UNIT})(?!\w)"
    rf"|(?<!\w)(?:{_ANY_UNIT})\s*(?<!\w)(?:to|or|إلى|الى|أو|او|या)(?!\w)\s*(?:{_NUMBER_OR_WORD}|{_ANY_UNIT})(?!\w)"
    # Two units added together: "1 year and 6 months", "سنة وستة أشهر".
    rf"|(?:{_DURATION_UNITS['year']}|{_DUAL_DURATIONS['year']})\s*(?:و|and|&|,|،|plus|aur|और)?\s*"
    rf"(?:{_NUMBER_OR_WORD}\s*(?:{_DURATION_UNITS['month']}|{_DURATION_UNITS['day']})"
    # "سنتان وشهران", "سنة وشهر": the added part carries no number word.
    rf"|(?:{_DUAL_DURATIONS['month']}|{_DUAL_DURATIONS['day']}|(?<=و)(?:شهر|يوم))(?!\w))"
    rf"|(?:{_DURATION_UNITS['month']}|{_DUAL_DURATIONS['month']})\s*(?:و|and|&|plus|aur|और)\s*"
    rf"{_NUMBER_OR_WORD}\s*{_DURATION_UNITS['day']}",
    re.IGNORECASE,
)


def duration_is_inexact(text: str) -> bool:
    """True when the quote writes a duration this code cannot turn into one number."""
    return bool(_INEXACT_DURATION_RE.search(clean_quote(text)))


def mentions_duration_unit(text: str, *units: str) -> bool:
    """True when the quote names one of these units, with or without an amount."""
    cleaned = clean_quote(text).casefold()
    return any(
        re.search(rf"(?<!\w)(?:ال)?(?:{_DURATION_UNITS[unit]}|{_DUAL_DURATIONS[unit]})(?!\w)", cleaned)
        for unit in units
    )


def _fmt_num(val: float) -> int | float:
    return int(val) if val.is_integer() else val


def extract_numbers_in_text(text: str) -> list[int | float]:
    """Find all valid standalone numeric tokens inside a quote string."""
    normalized = normalize_arabic_digits(text)
    results: list[int | float] = []
    for raw_token in re.findall(r"(?:(?<!\d)[+-])?\d[\d,.]*", normalized):
        cleaned = raw_token.rstrip(".,")
        if _STRICT_NUMBER_RE.match(cleaned):
            val = float(cleaned.replace(",", ""))
            results.append(_fmt_num(val))
    return results


def _resolve_hinglish_phrase(head: str, unit_word: str) -> int | float | None:
    low_head = re.sub(r"\s+", " ", head.strip().lower())
    low_unit = unit_word.strip().lower()
    mult = {"hazaar": 1000, "hazar": 1000, "sau": 100, "lakh": 100000, "lac": 100000}.get(low_unit)
    if mult is None:
        return None
    if low_head == "dedh":
        return _fmt_num(1.5 * mult)
    if low_head == "dhai":
        return _fmt_num(2.5 * mult)
    if low_head.startswith("sadhe "):
        tail = low_head.split(" ", 1)[1]
        base = _HINGLISH_BASE_NUMS.get(tail)
        if base is not None:
            return _fmt_num((base + 0.5) * mult)
        return None
    if low_head in _HINGLISH_BASE_NUMS:
        return _fmt_num(_HINGLISH_BASE_NUMS[low_head] * mult)
    num = parse_number(low_head)
    if num is not None:
        return _fmt_num(float(num) * mult)
    return None


_ENGLISH_ONES: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_ENGLISH_TENS: dict[str, int] = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_ENGLISH_SCALES: dict[str, int] = {
    "hundred": 100,
    "thousand": 1000,
    "lakh": 100000,
    "lac": 100000,
    "million": 1000000,
}
_ENGLISH_NUM_WORD_SET = frozenset(_ENGLISH_ONES) | frozenset(_ENGLISH_TENS) | frozenset(_ENGLISH_SCALES) | {"and"}
_ENGLISH_TOKEN_RE = re.compile(r"[a-z]+", re.IGNORECASE)


def extract_english_word_numbers(text: str) -> list[int]:
    """Extract English number-word phrases like 'Seventy Five Thousand' or 'one lakh'."""
    tokens = [m.group(0).lower() for m in _ENGLISH_TOKEN_RE.finditer(text)]
    results: list[int] = []
    i = 0
    while i < len(tokens):
        if tokens[i] not in _ENGLISH_NUM_WORD_SET or tokens[i] == "and":
            i += 1
            continue
        j = i
        phrase: list[str] = []
        while j < len(tokens) and tokens[j] in _ENGLISH_NUM_WORD_SET:
            phrase.append(tokens[j])
            j += 1
        while phrase and phrase[-1] == "and":
            phrase.pop()
        if phrase:
            has_non_zero_word = any(w != "and" for w in phrase)
            if has_non_zero_word and not (len(phrase) == 1 and phrase[0] in _ENGLISH_SCALES):
                total = 0
                current = 0
                valid = True
                for w in phrase:
                    if w == "and":
                        continue
                    if w in _ENGLISH_ONES:
                        current += _ENGLISH_ONES[w]
                    elif w in _ENGLISH_TENS:
                        current += _ENGLISH_TENS[w]
                    elif w == "hundred":
                        current = (current or 1) * 100
                    elif w in _ENGLISH_SCALES:
                        total += (current or 1) * _ENGLISH_SCALES[w]
                        current = 0
                    else:
                        valid = False
                        break
                if valid:
                    val = total + current
                    if val not in results:
                        results.append(val)
        i = j
    return results


def extract_promise_numbers(text: str) -> list[int | float]:
    """Extract numeric tokens including Devanagari, k-shorthand (1.5k), and Hinglish phrases."""
    normalized = normalize_arabic_digits(text)
    numbers: list[int | float] = []

    def _add(num: int | float | None) -> None:
        if num is not None and num not in numbers:
            numbers.append(num)

    # Resolve multiplier phrases and k-shorthand first so '1.5k' does not leak bare '1.5'.
    stripped = _SHORTHAND_K_RE.sub(
        lambda m: (_add(_fmt_num(float(m.group(1)) * 1000)) or " "),
        normalized,
    )
    stripped = _HINGLISH_MULTIPLIER_RE.sub(
        lambda m: (_add(_resolve_hinglish_phrase(m.group(1), m.group(2))) or " "),
        stripped,
    )

    for num in extract_numbers_in_text(stripped):
        _add(num)

    return numbers


def parse_promise_scalar(raw: int | float | str | None) -> int | float | None:
    """Parse a scalar promise number including k-shorthand and Hinglish number words."""
    strict = parse_number(raw)
    if strict is not None:
        return strict
    if raw is None or isinstance(raw, bool):
        return None
    text = normalize_arabic_digits(str(raw)).strip()
    k_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*k", text, re.IGNORECASE)
    if k_match:
        return _fmt_num(float(k_match.group(1)) * 1000)
    m_match = _HINGLISH_MULTIPLIER_RE.fullmatch(text)
    if m_match:
        return _resolve_hinglish_phrase(m_match.group(1), m_match.group(2))
    return None


def parse_range_value(raw: int | float | str | None) -> str | None:
    """Normalize a numeric range like '1500-1800' or '1.5k to 1.8k' preserving both ends."""
    if not isinstance(raw, str):
        return None
    text = normalize_arabic_digits(raw).strip()
    match = _RANGE_RE.match(text)
    if not match:
        return None
    left = parse_promise_scalar(match.group(1))
    right = parse_promise_scalar(match.group(2))
    if left is None or right is None:
        return None
    return f"{left}-{right}"


def parse_approx_value(raw: int | float | str | None) -> str | None:
    """Normalize an approximate numeric value like 'approx 1500' or 'around 1.5k'."""
    if not isinstance(raw, str):
        return None
    text = normalize_arabic_digits(raw).strip()
    match = _APPROX_PREFIX_RE.match(text)
    if not match:
        return None
    num = parse_promise_scalar(match.group(1))
    if num is None:
        return None
    return f"approx {num}"


def parse_number(raw: int | float | str | None) -> int | float | None:
    """Parse an ASCII or Arabic-Indic numeric value, refusing ambiguous strings like '1,5' or '1 200'."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        return int(raw) if raw.is_integer() else raw

    normalized = normalize_arabic_digits(str(raw)).strip()
    if not normalized:
        return None

    # Refuse space-separated digits ("1 200") or ambiguous commas ("1,5") rather than guessing.
    if not _STRICT_NUMBER_RE.match(normalized):
        return None

    token = normalized.replace(",", "")
    try:
        value = float(token)
    except ValueError:
        return None
    return int(value) if value.is_integer() else value


def normalize_unit(unit: str | None) -> str | None:
    """Normalize currency and period strings (e.g. 'ر.س / شهرياً' -> 'SAR/month')."""
    if unit is None:
        return None
    cleaned = normalize_arabic_digits(unit).strip()
    if not cleaned:
        return None

    lowered = re.sub(r"\s+", " ", cleaned.lower()).rstrip(".")
    if lowered in {"hours/day", "hours per day", "h/day"}:
        return "hours/day"
    if lowered in {"hours/week", "hours per week", "h/week"}:
        return "hours/week"
    if lowered in {
        "days/week",
        "day/week",
        "days off/week",
        "day off/week",
        "days per week",
        "day per week",
        "days off per week",
        "day off per week",
        "days off each week",
        "day off each week",
        "days each week",
        "day each week",
        "days off every week",
        "day off every week",
    }:
        return "days/week"
    if lowered in {"working days/week", "workdays/week", "working days per week"}:
        return "working days/week"
    if "/" in lowered:
        parts = [part.strip() for part in lowered.split("/", 1)]
        left = _CURRENCY_ALIASES.get(parts[0], parts[0].upper() if len(parts[0]) == 3 else parts[0])
        right = _PERIOD_ALIASES.get(parts[1], parts[1])
        return f"{left}/{right}"

    if lowered in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[lowered]
    if lowered in _PERIOD_ALIASES:
        return _PERIOD_ALIASES[lowered]
    return cleaned
