"""Compare cited facts without guessing missing terms or units."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from api.formats import (
    FACT_NAMES, ComparedFact, CurrencyRounding, DocumentReading, Fact, FactName, FactValue, RecruiterFact,
)

# Local currency units per USD, effective 2026-09-30. Historical comparison only.
# https://fiscaldata.treasury.gov/datasets/treasury-reporting-rates-exchange/treasury-reporting-rates-of-exchange/
FX_DATE = "2026-09-30"
FX_RATES = {code: Decimal(rate) for code, rate in {
    "AED": "3.673", "BHD": "0.377", "INR": "95.83", "KWD": "0.308", "OMR": "0.385",
    "QAR": "3.64", "SAR": "3.75", "USD": "1",
}.items()}
MONEY_FACTS = ("basic_pay", "allowances", "total_pay")
GULF_REFERENCE_CURRENCIES = frozenset({"AED", "BHD", "KWD", "OMR", "QAR", "SAR", "USD"})


def _text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold().strip()
    return " ".join(normalized.split())


def _number(value: FactValue) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    raw = str(value).strip().replace("٫", ".").replace("٬", ",")
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", raw):
        return None
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _read(fact: Fact | RecruiterFact) -> bool:
    return fact["status"] == "read" and bool((fact["source_text"] or "").strip())


def _unverified_fact(name: FactName) -> Fact:
    return {
        "fact": name, "status": "cannot_verify", "value": None, "unit": None,
        "source_text": None, "page": None, "reading_a": None, "reading_b": None,
    }


def _facts(document: DocumentReading) -> dict[FactName, Fact]:
    facts: dict[FactName, Fact] = {}
    for fact in document["facts"]:
        name = fact["fact"]
        if name in facts:
            facts[name] = _unverified_fact(name)
        elif fact["status"] == "read" and not _read(fact):
            facts[name] = {**fact, "status": "cannot_verify", "value": None}
        else:
            facts[name] = fact
    return facts


def _money(fact: Fact) -> tuple[Decimal, str, str] | None:
    amount = _number(fact["value"])
    unit = _text(fact["unit"] or "")
    match = re.fullmatch(r"([a-z]{3})\s*(?:/|per\s+)(month|year)", unit)
    if amount is None or match is None:
        return None
    currency, period = match.groups()
    return amount, currency.upper(), period


def is_free_housing(value: FactValue) -> bool:
    return isinstance(value, str) and _text(value) in (
        "free housing", "free accommodation", "housing provided at no cost",
    )


_BENEFITS = {
    "housing": "housing", "accommodation": "housing", "food": "food", "meals": "food",
    "transportation": "transport", "transport": "transport",
}
_BENEFIT = "(?:" + "|".join(_BENEFITS) + ")"
_BENEFITS_RE = re.compile(
    rf"(?:free )?{_BENEFIT}(?:(?: and | ?& ?| ?, ?){_BENEFIT})*(?: provided)?(?: at no cost)?"
)


def in_kind_benefits(value: FactValue) -> frozenset[str]:
    """Return benefits given instead of cash, or nothing when the wording does not plainly say so."""
    if is_free_housing(value):
        return frozenset({"housing"})
    if not isinstance(value, str):
        return frozenset()
    text = _text(value).rstrip(".")
    free = text.startswith("free ") or text.endswith((" provided", " provided at no cost"))
    if not free or not _BENEFITS_RE.fullmatch(text):
        return frozenset()
    return frozenset(_BENEFITS[word] for word in re.findall(_BENEFIT, text))


def _benefit_hides_direction(promised: Fact, contracted: Fact, direction: int) -> bool:
    """True when differing cash totals cannot show whether pay got better (-1) or worse (1)."""
    if direction == 0:
        return False  # the figure did not move; the allowances row reports the swap
    before = in_kind_benefits(promised["value"]) if _read(promised) else frozenset()
    after = in_kind_benefits(contracted["value"]) if _read(contracted) else frozenset()
    lost, gained = before - after, after - before
    if lost:
        # Less cash with nothing new in return is still a proven loss.
        return bool(gained) or direction < 0
    cash = _money(promised) if _read(promised) else None
    return bool(gained) and cash is not None and cash[0] > 0


def _cash_total(basic: Fact, allowance: Fact) -> tuple[Decimal, str, str] | None:
    """Basic pay plus the cash allowances, or nothing when the two lines do not settle it."""
    if not (_read(basic) and _read(allowance)):
        return None
    base = _money(basic)
    if base is None:
        return None
    amount, currency, period = base
    extra = _money(allowance)
    if extra is not None and extra[1:] == (currency, period):
        return amount + extra[0], currency, period
    # Zero with no currency (e.g. "No allowances") adds nothing to basic pay.
    if allowance["unit"] is None and _number(allowance["value"]) == 0:
        return base
    # Benefits given instead of cash leave the cash total at basic pay.
    return base if in_kind_benefits(allowance["value"]) else None


def _derive_total(facts: dict[FactName, Fact]) -> None:
    """Work out a total the document does not state, or say it cannot be verified.

    A total the reader read or refused is left as it is.
    """
    total = facts.get("total_pay", _unverified_fact("total_pay"))
    if total["status"] != "not_stated":
        return
    basic = facts.get("basic_pay", _unverified_fact("basic_pay"))
    allowance = facts.get("allowances", _unverified_fact("allowances"))
    parts = (basic["status"], allowance["status"])
    if "cannot_verify" not in parts and "not_stated" in parts:
        return  # basic pay alone is not a total: the document may give allowances it does not list
    cash = _cash_total(basic, allowance)
    if cash is None:
        # A part is unverified, or both are there and cannot be added.
        facts["total_pay"] = {**total, "status": "cannot_verify"}
        return
    amount, currency, period = cash
    # A worked-out cash total cites both inputs and has no direct dual-read values.
    facts["total_pay"] = {
        "fact": "total_pay", "status": "read", "value": float(amount),
        "unit": f"{currency}/{period}",
        "source_text": f'{basic["source_text"]}\n{allowance["source_text"]}',
        "page": basic["page"] if basic["page"] == allowance["page"] else None,
        "reading_a": None, "reading_b": None, "worked_out": True,
    }


def within_rounding(
    promised: Decimal, promised_rate: Decimal, contracted: Decimal, contracted_rate: Decimal,
    allowance_percent: Decimal,
) -> bool:
    """Whether two amounts differ by no more than this share of the promised one, once converted.

    Cross-multiplied, so nothing is divided: a difference of exactly the allowance is inside it.
    """
    difference = abs(contracted * promised_rate - promised * contracted_rate)
    return 100 * difference <= allowance_percent * promised * contracted_rate


def _compare_money(promise: Fact, contract: Fact) -> tuple[int | None, CurrencyRounding | None]:
    """Return the contract cash direction and any allowance used for currency conversion."""
    left, right = _money(promise), _money(contract)
    if left is None or right is None:
        return None, None
    a, left_currency, left_period = left
    b, right_currency, right_period = right
    # Both by the year: multiplying keeps a monthly and a yearly figure exact.
    a = a * 12 if left_period == "month" else a
    b = b * 12 if right_period == "month" else b
    if left_currency == right_currency:
        return (b > a) - (b < a), None
    if left_currency not in FX_RATES or right_currency not in FX_RATES:
        return None, None
    left_rate, right_rate = FX_RATES[left_currency], FX_RATES[right_currency]
    if a * right_rate == b * left_rate:
        return 0, None
    currencies = {left_currency, right_currency}
    allowance = None
    if currencies <= GULF_REFERENCE_CURRENCIES:
        allowance = Decimal("0.5")
    elif "INR" in currencies:
        allowance = Decimal("2")
    converted, promised = b * left_rate, a * right_rate  # over the same divisor, so they compare exactly
    if allowance is not None and within_rounding(a, left_rate, b, right_rate, allowance):
        return 0, {
            "rate_date": FX_DATE,
            "allowance_percent": float(allowance),
            "change_percent": float(100 * (converted - promised) / promised),
        }
    return (converted > promised) - (converted < promised), None


def _weekly_days_off(fact: Fact) -> Decimal | None:
    if not _read(fact):
        return None
    value = _number(fact["value"])
    unit = _text(fact["unit"] or "")
    if value is None or value > 7 or value != value.to_integral_value():
        return None
    if unit in ("working days/week", "workdays/week", "working days per week"):
        return 7 - value
    if unit in ("", "days", "day/week", "days/week", "days off/week", "day off/week"):
        return value
    return None


def _hours(fact: Fact) -> tuple[Decimal, str] | None:
    amount = _number(fact["value"])
    unit = _text(fact["unit"] or "")
    if amount is None:
        return None
    if unit in ("", "hours", "hours/day", "h/day", "hours per day") and amount <= 24:
        return amount, "day"
    if unit in ("hours/week", "h/week", "hours per week") and amount <= 168:
        return amount, "week"
    return None


def _to_daily(hours: tuple[Decimal, str], off: Fact) -> Decimal | None:
    amount, period = hours
    if period == "day":
        return amount
    days_off = _weekly_days_off(off)
    if days_off is not None and days_off < 7 and amount <= (7 - days_off) * 24:
        return amount / (7 - days_off)
    return None


def _duration(fact: Fact, name: FactName) -> tuple[Decimal, str] | None:
    amount = _number(fact["value"])
    unit = _text(fact["unit"] or "").rstrip("s")
    if amount is None and not unit and isinstance(fact["value"], str):
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s+(days?|weeks?|months?|years?)", _text(fact["value"]))
        if match:
            amount, unit = Decimal(match[1]), match[2].rstrip("s")
    if amount is None:
        return None
    if unit == "year":
        return 12 * amount, "month"
    if unit == "month" or (not unit and name == "contract_length_months"):
        return amount, "month"
    if unit == "week":
        return 7 * amount, "day"
    if unit in ("", "day"):
        return amount, "day"
    return None


def _boolean(fact: Fact, name: FactName) -> bool | None:
    value = fact["value"]
    if isinstance(value, bool):
        return value
    if not isinstance(value, str):
        return None
    text = _text(value).rstrip(".")
    if text in ("true", "yes"):
        return True
    if text in ("false", "no"):
        return False
    phrases = {
        "passport_kept_by_employer": {
            "employer keeps passport": True, "worker keeps passport": False,
            "employer does not keep passport": False,
            "employer is not prohibited from keeping passport": None,
        },
        "deductions_permitted": {
            "deductions permitted": True, "deductions prohibited": False,
            "deductions are not permitted": False, "deductions are not prohibited": True,
        },
    }
    return phrases[name].get(text)


def normalized_job_title(fact: Fact) -> str | None:
    value = fact["value"]
    if not isinstance(value, str):
        return None
    title = _text(re.sub(r"[-‐‑–]", " ", value)).rstrip(".")
    ac_role = re.fullmatch(
        r"(?:(?:a\.?\s*c\.?|a/c|hvac|air conditioner)\s+tech(?:nician)?"
        r"|aircon(?:\s+tech(?:nician)?)?)(?P<helper>\s+helper)?",
        title,
    )
    if ac_role:
        title = "air conditioning technician" + (" helper" if ac_role["helper"] else "")
    title = re.sub(r"\b(?:house\s?)?maid\b", "domestic worker", title)
    title = re.sub(r"\bhousekeeping\b", "housekeeper", title)
    title = re.sub(r"\bsecurity (?:guard|officer)\b", "security guard", title)
    title = re.sub(r"\bcleaning worker\b", "cleaner", title)
    title = re.sub(r"\bchauffeur(?: driver)?\b", "driver", title)
    title = re.sub(r"\bwaitress\b", "waiter", title)
    return title or None


def fee_payer(fact: Fact) -> str | None:
    value = fact["value"]
    if not isinstance(value, str):
        return None
    return {
        "employee": "worker", "job seeker": "worker", "worker": "worker",
        "employer": "employer", "company": "employer", "recruiter": "recruiter",
        "shared": "shared", "both": "shared", "none": "none", "no fee": "none",
    }.get(_text(value).rstrip("."))


def passport_retained(fact: Fact) -> bool:
    return _read(fact) and _boolean(fact, "passport_kept_by_employer") is True


def worker_pays_fee(fact: Fact) -> bool:
    return _read(fact) and fee_payer(fact) in ("worker", "shared")


def _deduction_restrictions(fact: Fact) -> int | None:
    value = fact["value"]
    if isinstance(value, str) and _text(value).rstrip(".") == "conditional":
        return 1
    permitted = _boolean(fact, "deductions_permitted")
    return None if permitted is None else 2 * int(permitted)


def _ordered_values(
    name: FactName, a: Fact, b: Fact, off_a: Fact, off_b: Fact,
) -> tuple[Decimal | int | None, Decimal | int | None]:
    if name == "daily_hours":
        left, right = _hours(a), _hours(b)
        if left is None or right is None:
            return None, None
        if left[1] == right[1]:
            return left[0], right[0]
        # Prefer weekly totals when the daily clause has a verified work schedule.
        # Comparing averages would hide a longer week with the same shift length.
        daily_off, weekly_off = (off_a, off_b) if left[1] == "day" else (off_b, off_a)
        daily_days_off = _weekly_days_off(daily_off)
        if daily_days_off is not None:
            weekly_hours = right[0] if left[1] == "day" else left[0]
            weekly_days_off = _weekly_days_off(weekly_off)
            if daily_days_off == 7 or (
                weekly_days_off is not None and weekly_hours > (7 - weekly_days_off) * 24
            ):
                return None, None
            if left[1] == "day":
                return left[0] * (7 - daily_days_off), weekly_hours
            return weekly_hours, right[0] * (7 - daily_days_off)
        if left[1] == "day" and right[0] > 7 * left[0]:
            if _weekly_days_off(off_b) is not None and _to_daily(right, off_b) is None:
                return None, None
            # Even seven days at the promised shift length cannot reach this total.
            return 7 * left[0], right[0]
        return _to_daily(left, off_a), _to_daily(right, off_b)
    if name == "days_off":
        return _weekly_days_off(a), _weekly_days_off(b)
    if name in ("contract_length_months", "probation_days"):
        left, right = _duration(a, name), _duration(b, name)
        if left is not None and right is not None and left[1] == right[1]:
            return left[0], right[0]
        return None, None
    if name == "recruitment_fees_paid_by":
        burden = {"none": 0, "employer": 0, "recruiter": 0, "shared": 1, "worker": 2}
        return burden.get(fee_payer(a)), burden.get(fee_payer(b))
    if name == "deductions_permitted":
        return _deduction_restrictions(a), _deduction_restrictions(b)
    return _boolean(a, name), _boolean(b, name)


def _schedule_direction_uncertain(a: Fact, b: Fact, off_a: Fact, off_b: Fact) -> bool:
    left, right = _hours(a), _hours(b)
    if left is None or right is None or left[1] == right[1] == "week":
        return False
    days_a, days_b = _weekly_days_off(off_a), _weekly_days_off(off_b)
    if left[1] != right[1]:
        daily_days_off = days_a if left[1] == "day" else days_b
        if daily_days_off is None:
            # Preserve a verified increase above the promise's maximum possible week.
            return not (left[1] == "day" and right[0] > 7 * left[0])
    if days_a is None or days_b is None or not 0 <= days_b < days_a < 7:
        return False

    work_a, work_b = 7 - days_a, 7 - days_b
    weekly_a = left[0] if left[1] == "week" else left[0] * work_a
    weekly_b = right[0] if right[1] == "week" else right[0] * work_b
    # Compare shifts by cross-multiplying to avoid rounding repeating decimals.
    return weekly_b > weekly_a and weekly_b * work_a < weekly_a * work_b


def _compare_row(
    row: ComparedFact, off_a: Fact, off_b: Fact, perks_a: Fact, perks_b: Fact,
) -> None:
    name, a, b = row["fact"], row["promise"], row["contract"]
    if "cannot_verify" in (a["status"], b["status"]):
        row["status"] = "cannot_verify"
        return
    if not (_read(a) and _read(b)):
        return
    if name in MONEY_FACTS:
        left_in_kind, right_in_kind = in_kind_benefits(a["value"]), in_kind_benefits(b["value"])
        if name == "allowances" and (left_in_kind or right_in_kind):
            # Cash and benefits, or two different benefits, have no known relative value.
            if left_in_kind == right_in_kind:
                direction = 0
            elif (left_in_kind and right_in_kind) or _money(a) is not None or _money(b) is not None:
                row.update(status="changed", change_direction="undetermined")
                return
            else:
                direction = None
        else:
            direction, rounding = _compare_money(a, b)
            if rounding is not None:
                row["currency_rounding"] = rounding
        if direction is not None:
            direction = -direction
            if name == "total_pay" and _benefit_hides_direction(perks_a, perks_b, direction):
                row.update(status="changed", change_direction="undetermined")
                return
    elif name == "job_title":
        left, right = normalized_job_title(a), normalized_job_title(b)
        if left is None or right is None:
            direction = None
        elif left == right:
            direction = 0
        else:
            row.update(status="changed", change_direction="undetermined")
            return
    else:
        left, right = _ordered_values(name, a, b, off_a, off_b)
        direction = None if left is None or right is None else (right > left) - (right < left)
        if name == "days_off" and direction is not None:
            direction = -direction
        if name == "recruitment_fees_paid_by" and direction == 0 and fee_payer(a) != fee_payer(b):
            row.update(status="changed", change_direction="undetermined")
            return
    if direction is None:
        row["status"] = "cannot_verify"
    elif direction != 0 and name == "daily_hours" and _schedule_direction_uncertain(a, b, off_a, off_b):
        row.update(status="changed", change_direction="undetermined")
    elif name == "contract_length_months" and direction < 0:
        row.update(status="changed", change_direction="undetermined")
    elif direction == 0:
        row["status"] = "same"
    else:
        row.update(status="changed", change_direction="worse" if direction > 0 else "better")


def compare(promise: DocumentReading, contract: DocumentReading) -> list[ComparedFact]:
    """Return every canonical fact and keep its original quoted evidence."""
    left, right = _facts(promise), _facts(contract)
    _derive_total(left)
    _derive_total(right)
    off_a = left.get("days_off", _unverified_fact("days_off"))
    off_b = right.get("days_off", _unverified_fact("days_off"))
    perks_a = left.get("allowances", _unverified_fact("allowances"))
    perks_b = right.get("allowances", _unverified_fact("allowances"))
    results: list[ComparedFact] = []
    for name in FACT_NAMES:
        a = left.get(name, _unverified_fact(name))
        b = right.get(name, _unverified_fact(name))
        row: ComparedFact = {"fact": name, "status": "missing", "promise": a, "contract": b}
        _compare_row(row, off_a, off_b, perks_a, perks_b)
        results.append(row)
    return results
