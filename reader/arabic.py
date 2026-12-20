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
    if lowered in {"days/week", "day/week", "days off/week", "day off/week", "days per week"}:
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
