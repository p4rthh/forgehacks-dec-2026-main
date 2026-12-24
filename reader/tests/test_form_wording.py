"""A form's own printed wording is not this contract's term. Invented lines only."""

from __future__ import annotations

import pytest

from reader.schema import ALL_FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _verified(*, promise: bool = False, **found: RawFactExtraction | tuple) -> dict:
    """Two readers that found the same, or a pair of different readings, and nothing else."""
    maps = []
    for slot in (0, 1):
        facts = {name: RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}
        facts |= {name: item[slot] if isinstance(item, tuple) else item for name, item in found.items()}
        maps.append(facts)
    return {item.fact: item for item in verify_dual_readings(*maps, promise_mode=promise)}


def _read(fact: str, value: object, unit: str | None, quote: str) -> RawFactExtraction:
    return RawFactExtraction(fact, "read", value, unit, quote, 1)


def _week(quote: str, hours: int = 48) -> RawFactExtraction:
    return _read("daily_hours", hours, "hours/week", quote)


@pytest.mark.parametrize(
    "quote",
    [
        "Working hours shall not exceed 48 hours per week",
        "The worker works not more than 48 hours a week",
        "No more than 48 hours per week",
        "Hours of work: up to 48 per week",
        "Maximum 48 hours a week",
        "ولا تزيد ساعات العمل عن (48) ساعة في الأسبوع",
        "لا يجوز أن تزيد ساعات العمل على 48 ساعة أسبوعياً",
        "ساعات العمل بحد أقصى ٤٨ ساعة في الأسبوع",
        "काम के घंटे हफ़्ते में अधिकतम 48 घंटे",
        "हफ़्ते में 48 घंटे से अधिक नहीं",
        "على ألا تزيد ساعات العمل عن 48 ساعة أسبوعياً",
        "ساعات العمل 48 ساعة أسبوعياً كحد أقصى",
        "Working hours not exceeding 48 hours per week",
        "Working hours: 48 hours per week maximum",
        "Working hours shall not exceed 8 hours per day or 48 hours per week",
        "48 hours per week maximum, 8 hours per day maximum",
        "8 ساعات يومياً وبحد أقصى 48 ساعة أسبوعياً",
        "وألا تزيد ساعات العمل عن 48 ساعة أسبوعياً",
    ],
)
def test_a_weekly_ceiling_is_not_the_agreed_hours(quote: str) -> None:
    hours = _verified(daily_hours=_week(quote))["daily_hours"]
    assert (hours.status, hours.value) == ("cannot_verify", None)


@pytest.mark.parametrize(
    "quote",
    [
        "Working hours: 48 hours per week",
        "The worker shall work 48 hours per week",
        "ساعات العمل 48 ساعة في الأسبوع",
        "عدد ساعات العمل الأساسية (48 ساعة أسبوعياً)",
        "Working hours: 48 hours per week (not more than 8 hours per day)",
        "Working hours: 48 hours per week, overtime up to 2 hours a day",
    ],
)
def test_weekly_hours_without_a_ceiling_are_read(quote: str) -> None:
    hours = _verified(daily_hours=_week(quote))["daily_hours"]
    assert (hours.status, hours.value) == ("read", 48)


def test_one_line_without_a_ceiling_keeps_the_answer() -> None:
    pair = (_week("Weekly working hours: 48 hours a week"), _week("Working hours shall not exceed 48 hours per week"))
    assert _verified(daily_hours=pair)["daily_hours"].status == "read"


def test_a_daily_ceiling_and_a_promise_are_left_alone() -> None:
    daily = _read("daily_hours", 12, "hours/day", "Working hours are not more than 12 hours per day")
    assert _verified(daily_hours=daily)["daily_hours"].status == "read"
    assert _verified(promise=True, daily_hours=_week("Working hours shall not exceed 48 hours per week"))["daily_hours"].status == "read"


_HOURS = _read("daily_hours", 8, "hours/day", "Working hours: 8 hours per day")
_SILENT = RawFactExtraction("daily_hours", "not_stated")


@pytest.mark.parametrize(
    "hours",
    [
        _HOURS,
        (_HOURS, _SILENT),
        (_SILENT, _HOURS),
        RawFactExtraction("daily_hours", "cannot_verify", source_text="Hours as the employer decides"),
    ],
)
def test_hours_without_a_rest_day_cannot_verify_the_rest_day(hours: object) -> None:
    assert _verified(daily_hours=hours)["days_off"].status == "cannot_verify"


def test_a_contract_with_neither_still_says_not_stated() -> None:
    assert _verified()["days_off"].status == "not_stated"
    unanswered = RawFactExtraction("daily_hours", "cannot_verify")
    assert _verified(daily_hours=unanswered)["days_off"].status == "not_stated"


def test_a_read_rest_day_and_a_promise_are_left_alone() -> None:
    rest = _read("days_off", 1, "days/week", "Weekly rest: 1 day off per week")
    assert _verified(daily_hours=_HOURS, days_off=rest)["days_off"].status == "read"
    assert _verified(promise=True, daily_hours=_HOURS)["days_off"].status == "not_stated"


def _length(quote: str, months: int = 24) -> RawFactExtraction:
    return _read("contract_length_months", months, "months", quote)


@pytest.mark.parametrize(
    "quote",
    [
        "مدة هذا العقد (سنتان)",
        "مدة العقد ( ثلاث سنوات ) تبدأ من تاريخ الوصول",
        "مدة هذا العقد (.... سنتان ....)",
        "Contract duration: (two years)",
    ],
)
def test_a_length_written_as_bracketed_words_cannot_be_verified(quote: str) -> None:
    months = 36 if "ثلاث" in quote else 24
    length = _verified(contract_length_months=_length(quote, months))["contract_length_months"]
    assert (length.status, length.value) == ("cannot_verify", None)


@pytest.mark.parametrize(
    "quote",
    [
        "مدة هذا العقد سنتان",
        "مدة هذا العقد (24) شهراً",
        "مدة هذا العقد (٢٤) شهراً",
        "Contract duration: two years",
        "Contract period (in months): 24 months",
        "Contract duration: 24 months (two years)",
        "Contract duration: (24) months (two years)",
        "Contract duration: two years (renewable for one year)",
        "مدة هذا العقد (24) شهراً (سنتان)",
    ],
)
def test_a_length_with_digits_or_without_brackets_is_read(quote: str) -> None:
    length = _verified(contract_length_months=_length(quote))["contract_length_months"]
    assert (length.status, length.value) == ("read", 24)


def test_one_line_that_is_not_bracketed_keeps_the_length() -> None:
    pair = (_length("مدة هذا العقد (سنتان)"), _length("مدة هذا العقد هي سنتان"))
    assert _verified(contract_length_months=pair)["contract_length_months"].status == "read"
    assert _verified(promise=True, contract_length_months=_length("Contract (two years)"))[
        "contract_length_months"].status == "read"


def test_a_note_on_a_not_stated_answer_is_not_an_hours_line() -> None:
    for quote in ("not mentioned", "   "):
        silent = RawFactExtraction("daily_hours", "not_stated", source_text=quote)
        assert _verified(daily_hours=silent)["days_off"].status == "not_stated"
