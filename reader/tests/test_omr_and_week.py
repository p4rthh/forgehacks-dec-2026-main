"""Omani, Qatari and Bahraini money with the "-an" ending, and the week without its hamza (#93)."""

from __future__ import annotations

import pytest

from reader.schema import FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _verified(**read) -> dict:
    facts = {name: RawFactExtraction(fact=name, status="not_stated") for name in FACT_NAMES}
    for name, (value, unit, quote) in read.items():
        facts[name] = RawFactExtraction(fact=name, status="read", value=value, unit=unit, source_text=quote)
    return {fact.fact: fact for fact in verify_dual_readings(facts, dict(facts))}


@pytest.mark.parametrize("unit,quote", [
    ("OMR/month", "راتبا شهريا وقدره (130 ريالا عمانيا فقط)"),
    ("OMR/month", "راتبا شهريا وقدره 130 ريالاً عمانياً"),
    ("QAR/month", "راتبا شهريا وقدره 130 ريالا قطريا"),
    ("BHD/month", "راتبا شهريا وقدره 130 دينارا بحرينيا"),
])
def test_pay_written_with_the_an_ending_is_read(unit, quote):
    pay = _verified(basic_pay=(130, unit, quote))["basic_pay"]
    assert (pay.status, pay.value, pay.unit) == ("read", 130, unit)


def test_it_is_not_taken_for_saudi_money():
    assert _verified(basic_pay=(130, "SAR/month", "راتبا شهريا وقدره 130 ريالا عمانيا"))["basic_pay"].status == "cannot_verify"


@pytest.mark.parametrize("quote", [
    "راتبا شهريا وقدره (130 ريالا عمانيا فقط)",  # the whole salary, and no total line read
    "Salary: OMR 130 per month",
])
def test_with_only_a_salary_read_nobody_may_claim_there_is_no_total(quote):
    assert _verified(basic_pay=(130, "OMR/month", quote))["total_pay"].status == "cannot_verify"


@pytest.mark.parametrize("quote", ["Basic salary: OMR 130 per month", "الأجر الأساسي 130 ريالا عمانيا"])
def test_beside_a_line_that_calls_itself_basic_a_missing_total_stays_missing(quote):
    assert _verified(basic_pay=(130, "OMR/month", quote))["total_pay"].status == "not_stated"


@pytest.mark.parametrize("name,value,unit,quote", [
    ("days_off", 1, "days/week", "1 يوم راحة في الاسبوع"),
    ("days_off", 1, "days/week", "الراحة الاسبوعية: 1"),
    ("daily_hours", 48, "hours/week", "48 ساعة في الاسبوع"),
    ("daily_hours", 48, "hours/week", "48 ساعة اسبوعيا"),
])
def test_the_week_written_without_its_hamza(name, value, unit, quote):
    fact = _verified(**{name: (value, unit, quote)})[name]
    assert (fact.status, fact.value) == ("read", value)
