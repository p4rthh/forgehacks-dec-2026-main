"""Ordinary lines the quote check used to refuse (#93). Invented lines only."""

from __future__ import annotations

import pytest

from reader.schema import ALL_FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _status(fact: str, value: object, unit: str, quote: str) -> str:
    facts = {name: RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}
    facts[fact] = RawFactExtraction(fact, "read", value, unit, quote, 1)
    return {item.fact: item.status for item in verify_dual_readings(facts, dict(facts))}[fact]


@pytest.mark.parametrize(
    "quote",
    [
        "يستحق العامل راحة يوم واحد في الأسبوع",
        "للعامل راحة يوم واحد من كل أسبوع",
        "يمنح العامل إجازة يوم واحد أسبوعياً",
    ],
)
def test_one_rest_day_in_the_week_is_read(quote: str) -> None:
    assert _status("days_off", 1, "days/week", quote) == "read"


@pytest.mark.parametrize(
    ("value", "quote"),
    [
        (1, "يستحق العامل راحة يوم واحد في الشهر"),
        (1, "يستحق العامل راحة يوم واحد كل أسبوعين"),
        (1, "لا يستحق العامل راحة يوم واحد في الأسبوع"),
        (1, "راحة يوم واحد"),
        (2, "يستحق العامل راحة يوم واحد في الأسبوع"),
    ],
)
def test_other_rest_lines_stay_refused(value: int, quote: str) -> None:
    assert _status("days_off", value, "days/week", quote) != "read"
