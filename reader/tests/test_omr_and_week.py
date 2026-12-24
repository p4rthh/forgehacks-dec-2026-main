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


def test_with_only_such_a_salary_read_nobody_may_claim_there_is_no_total():
    pay = _verified(basic_pay=(130, "OMR/month", "راتبا شهريا وقدره (130 ريالا عمانيا فقط)"))
    assert (pay["basic_pay"].status, pay["total_pay"].status) == ("read", "cannot_verify")


@pytest.mark.parametrize("quote", ["Salary: OMR 130 per month", "الأجر الشهري 130 ريال عماني"])
def test_pay_that_was_read_before_leaves_the_total_as_before(quote):
    assert _verified(basic_pay=(130, "OMR/month", quote))["total_pay"].status == "not_stated"


def test_beside_a_read_allowance_the_total_is_left_to_be_added_up():
    facts = _verified(basic_pay=(130, "OMR/month", "راتبا شهريا وقدره 130 ريالا عمانيا"),
                      allowances=(20, "OMR/month", "بدل طعام 20 ريال عماني"))
    assert (facts["allowances"].status, facts["total_pay"].status) == ("read", "not_stated")


@pytest.mark.parametrize("quote", ["1 يوم راحة كل اسبوعين", "1 يوم راحة كل أسبوعين", "1 يوم راحة في الاسبوعين"])
def test_a_fortnight_is_not_a_week(quote):
    assert _verified(days_off=(1, "days/week", quote))["days_off"].status == "cannot_verify"


@pytest.mark.parametrize("name,value,unit,quote", [
    ("days_off", 1, "days/week", "1 يوم راحة في الاسبوع"),
    ("days_off", 1, "days/week", "الراحة الاسبوعية: 1"),
    ("daily_hours", 48, "hours/week", "48 ساعة في الاسبوع"),
    ("daily_hours", 48, "hours/week", "48 ساعة اسبوعيا"),
])
def test_the_week_written_without_its_hamza(name, value, unit, quote):
    fact = _verified(**{name: (value, unit, quote)})[name]
    assert (fact.status, fact.value) == ("read", value)


@pytest.mark.parametrize("quote", [
    "أيام العمل لا تقل عن 5 أيام في الاسبوع", "أيام العمل لا تقل عن 5 أيام في الأسبوع",
])
def test_a_least_number_of_working_days_gives_no_days_off(quote):
    assert _verified(days_off=(2, "days/week", quote))["days_off"].status == "cannot_verify"
