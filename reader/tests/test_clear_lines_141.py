"""Regression tests for clear lines that previously fell to cannot_verify (#141)."""

from __future__ import annotations

import pytest

from reader.arabic import normalize_unit
from reader.schema import FACT_NAMES, RawFactExtraction
from reader.verifier import _numeric_matches_quote, _values_match, verify_dual_readings


def _verified(
    facts_a: dict[str, RawFactExtraction],
    facts_b: dict[str, RawFactExtraction] | None = None,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
) -> dict:
    base_a = {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
    base_a.update(facts_a)
    base_b = (
        dict(base_a)
        if facts_b is None
        else {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
    )
    if facts_b is not None:
        base_b.update(facts_b)
    return {
        fact.fact: fact
        for fact in verify_dual_readings(
            base_a,
            base_b,
            promise_mode=promise_mode,
            source_text_corpus=source_text_corpus,
        )
    }


# --- 1. Whole-line plain Hinglish daily hours & weekly days off ---


@pytest.mark.parametrize("promise_mode", [False, True])
@pytest.mark.parametrize(
    ("value", "unit", "quote"),
    [
        (8, "hours/day", "Duty roz 8 ghante"),
        (8, "hours/day", "Duty roz 8 ghante."),
        (9, "hours/day", "Har din 9 ghante kaam"),
        (10, "hours/day", "Roz 10 ghante duty"),
        (8, "hours/day", "roz 8 ghante"),
    ],
)
def test_hinglish_daily_hours_whole_line_pass(promise_mode: bool, value: int, unit: str, quote: str) -> None:
    assert _numeric_matches_quote("daily_hours", value, unit, quote, promise_mode=promise_mode)


@pytest.mark.parametrize("promise_mode", [False, True])
@pytest.mark.parametrize(
    ("value", "unit", "quote"),
    [
        (10, "hours/day", "Duty roz 8 ghante"),
        (8, "hours/day", "Hafte mein 8 ghante"),
        (8, "hours/day", "Mahine mein 8 ghante"),
        (8, "hours/day", "Duty roz 8 din"),
        (8, "hours/day", "Roz 8 rupaye"),
        (25, "hours/day", "Duty roz 25 ghante"),
        # Every fault reported in PR #143 review:
        (2, "hours/day", "Roz 2 ghante overtime"),
        (8, "hours/day", "Duty roz 8 ghante nahi, 12 ghante"),
        (8, "hours/day", "Duty ke baad roz 8 ghante aaraam"),
        (1, "hours/day", "Roz 1 ghanta khana, baaki duty"),
        (8, "hours/day", "Roz 8 ghante aaram"),
        (8, "hours/day", "Roz 8 ghante aram"),
    ],
)
def test_hinglish_daily_hours_refused(promise_mode: bool, value: int, unit: str, quote: str) -> None:
    assert not _numeric_matches_quote("daily_hours", value, unit, quote, promise_mode=promise_mode)


@pytest.mark.parametrize("promise_mode", [False, True])
@pytest.mark.parametrize(
    ("value", "unit", "quote"),
    [
        (1, "days/week", "Hafte mein 1 chutti"),
        (1, "days/week", "Hafte mein 1 chutti."),
        (1, "days/week", "Hafte mein 1 chutti hai"),
        (1, "days/week", "Hafte mein 1 chutti milegi!"),
        (1, "days/week", "Har hafte 1 din chutti"),
        (2, "days/week", "Har hafte 2 chutti"),
    ],
)
def test_hinglish_weekly_days_off_whole_line_pass(promise_mode: bool, value: int, unit: str, quote: str) -> None:
    assert _numeric_matches_quote("days_off", value, unit, quote, promise_mode=promise_mode)


@pytest.mark.parametrize("promise_mode", [False, True])
@pytest.mark.parametrize(
    ("value", "unit", "quote"),
    [
        (1, "days/week", "Mahine mein 1 chutti"),
        (1, "days/week", "Har mahine 1 chutti"),
        (1, "days/week", "Saal mein 1 chutti"),
        (1, "days/week", "Do hafte mein 1 chutti"),
        (1, "days/week", "2 hafte mein 1 chutti"),
        (6, "days/week", "Hafte mein 6 din kaam"),
        (1, "days/week", "Hafte mein 6 din kaam"),
        (1, "days/week", "महीने में 1 छुट्टी"),
        # Every fault reported in PR #143 review:
        (1, "days/week", "Hafte mein 1 chutti nahi milegi"),
        (2, "days/week", "Hafte mein 6 din duty, mahine ki 2 chutti"),
        (1, "days/week", "Paanch hafte mein 1 chutti"),
        (1, "days/week", "Hafte mein 1 chutti?"),
    ],
)
def test_hinglish_weekly_days_off_refused(promise_mode: bool, value: int, unit: str, quote: str) -> None:
    assert not _numeric_matches_quote("days_off", value, unit, quote, promise_mode=promise_mode)


def test_hinglish_pasted_text_requires_whole_clause_in_corpus() -> None:
    # Cropped out of a negated line -> refused.
    cropped_off = _verified(
        {"days_off": RawFactExtraction("days_off", "read", 1, "days/week", "Hafte mein 1 chutti", 1)},
        promise_mode=True,
        source_text_corpus="Hafte mein 1 chutti nahi milegi",
    )["days_off"]
    assert cropped_off.status == "cannot_verify"

    cropped_hours = _verified(
        {"daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "Duty roz 8 ghante", 1)},
        promise_mode=True,
        source_text_corpus="Duty roz 8 ghante nahi, 12 ghante",
    )["daily_hours"]
    assert cropped_hours.status == "cannot_verify"

    # Full line present on its own line in pasted text -> accepted.
    full = _verified(
        {
            "daily_hours": RawFactExtraction("daily_hours", "read", 8, "hours/day", "Duty roz 8 ghante", 1),
            "days_off": RawFactExtraction("days_off", "read", 1, "days/week", "Hafte mein 1 chutti", 1),
        },
        promise_mode=True,
        source_text_corpus="Salary 2000 SAR\nDuty roz 8 ghante\nHafte mein 1 chutti",
    )
    assert full["daily_hours"].status == "read"
    assert full["days_off"].status == "read"


# --- 2 & 3. 'each week' scope and days-off units ---


@pytest.mark.parametrize(
    "raw_unit",
    [
        "days off per week",
        "day off per week",
        "day off each week",
        "days off each week",
        "day off every week",
        "days off every week",
        "day per week",
        "days each week",
        "day each week",
    ],
)
def test_days_off_week_units_normalize_to_days_per_week(raw_unit: str) -> None:
    assert normalize_unit(raw_unit) == "days/week"


@pytest.mark.parametrize(
    "raw_unit",
    [
        "days off per month",
        "day off each month",
        "days/month",
        "days off every 2 weeks",
    ],
)
def test_non_weekly_days_off_units_are_not_normalized_to_days_per_week(raw_unit: str) -> None:
    assert normalize_unit(raw_unit) != "days/week"


@pytest.mark.parametrize(
    ("unit", "quote"),
    [
        ("days/week", "1 day off each week"),
        ("days/week", "1 day off every week"),
        ("days/week", "Weekly rest: 1 day off each week"),
        ("day off each week", "Weekly rest: 1 day off each week"),
        ("days off per week", "Weekly rest: 1 day off"),
        ("day off per week", "1 day off each week"),
    ],
)
def test_each_week_days_off_pass_through_verifier(unit: str, quote: str) -> None:
    result = _verified(
        {"days_off": RawFactExtraction("days_off", "read", 1, unit, quote, 1)},
    )["days_off"]
    assert (result.status, result.value, result.unit) == ("read", 1, "days/week")


@pytest.mark.parametrize(
    ("value", "unit", "quote"),
    [
        (1, "days/week", "1 day off each month"),
        (1, "days/week", "1 day off per month"),
        (1, "days/week", "1 day off every 2 weeks"),
        (1, "days/week", "1 day off"),
        (1, "day off each month", "1 day off each month"),
        # Fault reported in PR #143 review:
        (2, "days/week", "2 days off a month, 6 days duty each week"),
        (1, "days/week", "1 day off a year, work each week"),
        (1, "days/week", "1 day off a fortnight, work every week"),
    ],
)
def test_non_weekly_day_off_lines_stay_refused(value: int, unit: str, quote: str) -> None:
    result = _verified(
        {"days_off": RawFactExtraction("days_off", "read", value, unit, quote, 1)},
    )["days_off"]
    assert result.status == "cannot_verify"


def test_mixed_weekly_day_off_unit_spellings_agree() -> None:
    result = _verified(
        {"days_off": RawFactExtraction("days_off", "read", 1, "days/week", "Weekly rest: 1 day off each week", 1)},
        {"days_off": RawFactExtraction("days_off", "read", 1, "day off each week", "Weekly rest: 1 day off each week", 1)},
    )["days_off"]
    assert (result.status, result.value, result.unit) == ("read", 1, "days/week")


# --- 4. AC / A/C / A.C. job title agreement ---


@pytest.mark.parametrize(
    ("title_a", "title_b"),
    [
        ("AC Technician", "A/C Technician"),
        ("AC Technician", "A.C. Technician"),
        ("A/C Technician", "A / C Technician"),
        ("A/C Tech", "AC Tech"),
    ],
)
def test_ac_title_punctuation_variants_agree(title_a: str, title_b: str) -> None:
    assert _values_match("job_title", title_a, None, title_b, None)
    result = _verified(
        {"job_title": RawFactExtraction("job_title", "read", title_a, None, f"Position: {title_a}", 1)},
        {"job_title": RawFactExtraction("job_title", "read", title_b, None, f"Position: {title_b}", 1)},
    )["job_title"]
    assert result.status == "read"


@pytest.mark.parametrize(
    ("title_a", "title_b"),
    [
        ("AC Technician", "A/C Technician Helper"),
        ("AC Technician", "AC Mechanic"),
        ("A/C Technician", "Electrician"),
        ("Waiter", "Waitress"),
        ("Security Guard", "Security Officer"),
    ],
)
def test_distinct_job_titles_still_disagree(title_a: str, title_b: str) -> None:
    assert not _values_match("job_title", title_a, None, title_b, None)
