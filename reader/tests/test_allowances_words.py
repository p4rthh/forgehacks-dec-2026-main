"""Exact full-phrase 'no allowances' handling in English, Hindi and Arabic. Offline, no model calls."""

from __future__ import annotations

import pytest

from reader.adapters import CallableAdapter
from reader.promise import read_promise
from reader.schema import FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings


def _reading(allowances: RawFactExtraction | None = None) -> dict[str, RawFactExtraction]:
    facts = {n: RawFactExtraction(fact=n, status="not_stated") for n in FACT_NAMES}
    if allowances is not None:
        facts["allowances"] = allowances
    return facts


def _verify_pair(
    raw_a: RawFactExtraction,
    raw_b: RawFactExtraction | None = None,
    *,
    promise_mode: bool = False,
    source_text_corpus: str | None = None,
):
    facts = verify_dual_readings(
        _reading(raw_a),
        _reading(raw_b or raw_a),
        promise_mode=promise_mode,
        source_text_corpus=source_text_corpus,
    )
    return {f.fact: f for f in facts}["allowances"]


def _promise_pair(raw: RawFactExtraction):
    def fn(_pages, _mode, _lang) -> dict[str, RawFactExtraction]:
        return _reading(raw)

    return (
        CallableAdapter(fn, family="gemini", model_id="a"),
        CallableAdapter(fn, family="claude", model_id="b"),
    )


@pytest.mark.parametrize(
    "phrase,value,unit",
    [
        ("No allowances", 0, "AED/month"),
        ("No allowances.", "no allowances", "SAR/month"),
        ("no allowance", "none", "QAR/month"),
        ("Without allowances", "nil", None),
        ("Zero allowances", 0, None),
        ("कोई भत्ता नहीं", 0, "SAR/month"),
        ("कोई भत्ता नहीं।", "कोई भत्ता नहीं", "AED/month"),
        ("कोई भत्ते नहीं", "none", None),
        ("बिना भत्ते", 0, None),
        ("बिना भत्ता", 0, None),
        ("भत्ता नहीं", 0, None),
        ("भत्ते नहीं", 0, None),
        ("لا توجد بدلات", 0, "SAR/month"),
        ("لا توجد بدلات.", "لا توجد بدلات", "AED/month"),
        ("لا يوجد بدل", "none", "QAR/month"),
        ("لا يوجد بدلات", 0, None),
        ("بدون بدلات", 0, None),
        ("بلا بدلات", 0, None),
        ("لا بدلات", 0, None),
        ("لا تُوجَدُ بَدَلاتٌ", 0, "SAR/month"),
    ],
)
def test_exact_no_allowances_phrase_reads_as_zero_on_contract(phrase, value, unit) -> None:
    raw = RawFactExtraction(fact="allowances", status="read", value=value, unit=unit, source_text=phrase, page=1)
    fact = _verify_pair(raw)
    assert fact.status == "read"
    assert fact.value == 0
    assert fact.unit == unit
    assert fact.source_text == phrase


def test_matching_no_allowances_agreement_across_word_and_zero() -> None:
    raw_a = RawFactExtraction(fact="allowances", status="read", value="no allowances", unit="AED/month", source_text="No allowances", page=1)
    raw_b = RawFactExtraction(fact="allowances", status="read", value=0, unit="AED/month", source_text="No allowances", page=1)
    fact = _verify_pair(raw_a, raw_b)
    assert (fact.status, fact.value, fact.unit) == ("read", 0, "AED/month")


def test_exact_no_allowances_phrase_does_not_claim_zero_for_nonzero_value() -> None:
    raw = RawFactExtraction(fact="allowances", status="read", value=500, unit="AED/month", source_text="No allowances", page=1)
    fact = _verify_pair(raw)
    assert fact.status == "cannot_verify"
    assert fact.value is None


@pytest.mark.parametrize(
    "text,quote,value",
    [
        ("Basic 1500 AED. No allowances.", "No allowances", 0),
        ("Basic 1500 AED\nلا توجد بدلات\nWeekly off Friday", "لا توجد بدلات", "لا توجد بدلات"),
        ("Basic 1500 SAR. कोई भत्ता नहीं।", "कोई भत्ता नहीं", "none"),
    ],
)
def test_exact_no_allowances_phrase_reads_as_zero_in_promise(text, quote, value) -> None:
    raw = RawFactExtraction(fact="allowances", status="read", value=value, unit="AED/month", source_text=quote, page=1)
    a, b = _promise_pair(raw)
    fact = read_promise(text=text, adapter_a=a, adapter_b=b).fact_map()["allowances"]
    assert fact.status == "read"
    assert fact.value == 0


@pytest.mark.parametrize(
    "phrase,value",
    [
        ("no allowances except food", 0),
        ("no allowances except food", "no allowances"),
        ("No allowances, free housing provided", 0),
        ("No allowances + free food", 0),
        ("No cash allowances", 0),
        ("No allowances (food free)", 0),
        ("No allowances at this time", 0),
        ("कोई भत्ता नहीं सिवाय खाने के", 0),
        ("कोई भत्ता नहीं, रहना मुफ़्त", 0),
        ("لا توجد بدلات سوى السكن", 0),
        ("لا توجد بدلات إلا الطعام", 0),
        ("لا توجد بدلات، السكن مجاني", 0),
        ("no allowances 500 SAR", 0),
    ],
)
def test_longer_or_mixed_no_allowances_phrase_keeps_contract_cannot_verify(phrase, value) -> None:
    raw = RawFactExtraction(fact="allowances", status="read", value=value, unit="AED/month", source_text=phrase, page=1)
    fact = _verify_pair(raw)
    assert fact.status == "cannot_verify"
    assert fact.value is None


@pytest.mark.parametrize(
    "full_text,mixed_clause,quote,value",
    [
        ("Basic 1500 AED. No allowances except food.", "No allowances except food.", "No allowances", 0),
        ("Basic 1500 AED. No allowances, free housing.", "No allowances, free housing.", "No allowances", "no allowances"),
        ("Basic 1500 SAR. لا توجد بدلات، إلا السكن.", "لا توجد بدلات، إلا السكن.", "لا توجد بدلات", 0),
        ("Basic 1500 SAR. कोई भत्ता नहीं सिवाय खाने के।", "कोई भत्ता नहीं सिवाय खाने के।", "कोई भत्ता नहीं", 0),
    ],
)
def test_cropped_no_allowances_quote_in_mixed_promise_is_refused(full_text, mixed_clause, quote, value) -> None:
    raw = RawFactExtraction(fact="allowances", status="read", value=value, unit="AED/month", source_text=quote, page=1)
    a, b = _promise_pair(raw)
    fact = read_promise(text=full_text, adapter_a=a, adapter_b=b).fact_map()["allowances"]
    assert fact.status == "cannot_verify"
    assert fact.value is None
    # Confirm uncropped mixed clause without digits stays not_stated (today's result).
    raw_clause = RawFactExtraction(fact="allowances", status="read", value="no allowances", unit="AED/month", source_text=mixed_clause, page=1)
    a2, b2 = _promise_pair(raw_clause)
    fact_clause = read_promise(text=full_text, adapter_a=a2, adapter_b=b2).fact_map()["allowances"]
    assert fact_clause.status == "not_stated"
    assert fact_clause.value is None
    # Confirm uncropped full text containing digits keeps today's cannot_verify.
    raw_full = RawFactExtraction(fact="allowances", status="read", value="no allowances", unit="AED/month", source_text=full_text, page=1)
    a3, b3 = _promise_pair(raw_full)
    fact_full = read_promise(text=full_text, adapter_a=a3, adapter_b=b3).fact_map()["allowances"]
    assert fact_full.status == "cannot_verify"
    assert fact_full.value is None


def test_exact_no_allowances_with_basic_and_same_unit_clears_contract_total() -> None:
    a = _reading(RawFactExtraction(fact="allowances", status="read", value="No allowances", unit="AED/month", source_text="No allowances", page=1))
    a["basic_pay"] = RawFactExtraction(fact="basic_pay", status="read", value=1500, unit="AED/month", source_text="Basic 1500 AED", page=1)
    facts = {f.fact: f for f in verify_dual_readings(a, a)}
    assert (facts["allowances"].status, facts["allowances"].value) == ("read", 0)
    assert facts["total_pay"].status == "not_stated"


def test_unitless_no_allowances_works_out_total_pay_end_to_end() -> None:
    from engine.compare import compare

    promise_text = "Basic 1500 AED/month. No allowances."
    p_raw = _reading(RawFactExtraction(fact="allowances", status="read", value="no allowances", unit=None, source_text="No allowances", page=1))
    p_raw["basic_pay"] = RawFactExtraction(fact="basic_pay", status="read", value=1500, unit="AED/month", source_text="Basic 1500 AED/month", page=1)
    p_a = CallableAdapter(lambda _p, _m, _l: p_raw, family="gemini", model_id="a")
    p_b = CallableAdapter(lambda _p, _m, _l: p_raw, family="claude", model_id="b")
    promise_reading = read_promise(text=promise_text, adapter_a=p_a, adapter_b=p_b).to_dict()

    contract_facts = verify_dual_readings(p_raw, p_raw)
    contract_by_name = {f.fact: f for f in contract_facts}
    assert (contract_by_name["allowances"].status, contract_by_name["allowances"].value, contract_by_name["allowances"].unit) == ("read", 0, None)
    assert contract_by_name["total_pay"].status == "not_stated"
    contract_reading = {"document_type": "contract", "facts": [f.to_dict() for f in contract_facts]}

    total = next(row for row in compare(promise_reading, contract_reading) if row["fact"] == "total_pay")
    assert total["status"] == "same"
    for side in ("promise", "contract"):
        assert (total[side]["status"], total[side]["value"], total[side]["unit"]) == ("read", 1500.0, "AED/month")
        assert total[side]["worked_out"] is True


def test_no_allowances_disagreeing_with_free_housing_is_cannot_verify() -> None:
    raw_zero = RawFactExtraction(fact="allowances", status="read", value="No allowances", unit=None, source_text="No allowances", page=1)
    raw_housing = RawFactExtraction(fact="allowances", status="read", value="free housing", unit=None, source_text="Free housing provided", page=1)
    fact = _verify_pair(raw_zero, raw_housing)
    assert fact.status == "cannot_verify"
    assert fact.value is None


@pytest.mark.parametrize(
    "allow_val,allow_unit,quote,expected_allow_status",
    [
        (300, None, "300", "read"),
        (0, "SAR/month", "0 SAR", "read"),
        (False, None, "No allowances", "cannot_verify"),
    ],
)
def test_non_zero_or_mismatched_unit_allowance_still_refuses_contract_total(
    allow_val, allow_unit, quote, expected_allow_status
) -> None:
    a = _reading(RawFactExtraction(fact="allowances", status="read", value=allow_val, unit=allow_unit, source_text=quote, page=1))
    a["basic_pay"] = RawFactExtraction(fact="basic_pay", status="read", value=1500, unit="AED/month", source_text="Basic 1500 AED", page=1)
    facts = {f.fact: f for f in verify_dual_readings(a, a)}
    assert facts["allowances"].status == expected_allow_status
    assert facts["total_pay"].status == "cannot_verify"
