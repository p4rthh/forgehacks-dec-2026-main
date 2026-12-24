"""Compare optional recruiter facts (name, license, fee amount) without judging recruiters."""

from __future__ import annotations

from decimal import Decimal

from api.formats import (
    RECRUITER_FACT_NAMES,
    CurrencyRounding,
    DocumentReading,
    RecruiterFact,
    RecruiterFactName,
    RecruiterFactPair,
    RecruiterFacts,
    RecruiterFeeComparison,
)
from engine.compare import FX_DATE, FX_RATES, GULF_REFERENCE_CURRENCIES, _read, within_rounding
from engine.corridor_rules import _parse_fee_amount


def _find_fact(document: DocumentReading, name: RecruiterFactName) -> RecruiterFact | None:
    for item in document.get("facts", []):
        if item.get("fact") == name:
            return {
                "fact": name,
                "status": item["status"],
                "value": item["value"],
                "unit": item["unit"],
                "source_text": item["source_text"],
                "page": item["page"],
                "reading_a": item["reading_a"],
                "reading_b": item["reading_b"],
            }
    return None


def _not_stated(name: RecruiterFactName) -> RecruiterFact:
    return {
        "fact": name,
        "status": "not_stated",
        "value": None,
        "unit": None,
        "source_text": None,
        "page": None,
        "reading_a": None,
        "reading_b": None,
    }


def _normalize_uncited(fact: RecruiterFact) -> RecruiterFact:
    if fact["status"] == "read" and not _read(fact):
        return {**fact, "status": "cannot_verify", "value": None}
    return fact


def _pair(name: RecruiterFactName, promise: DocumentReading, contract: DocumentReading) -> RecruiterFactPair:
    return {
        "promise": _find_fact(promise, name) or _not_stated(name),
        "contract": _find_fact(contract, name) or _not_stated(name),
    }


def _convert_pair(
    a_val: Decimal, a_cur: str, b_val: Decimal, b_cur: str,
) -> tuple[int | None, CurrencyRounding | None]:
    if a_cur == b_cur:
        return (b_val > a_val) - (b_val < a_val), None
    if a_cur not in FX_RATES or b_cur not in FX_RATES:
        return None, None
    a_rate, b_rate = FX_RATES[a_cur], FX_RATES[b_cur]
    promised, converted = a_val * b_rate, b_val * a_rate  # over the same divisor, so they compare exactly
    if promised == converted:
        return 0, None
    currencies = {a_cur, b_cur}
    allowance: Decimal | None = None
    if currencies <= GULF_REFERENCE_CURRENCIES:
        allowance = Decimal("0.5")
    elif "INR" in currencies:
        allowance = Decimal("2")
    if allowance is not None and within_rounding(a_val, a_rate, b_val, b_rate, allowance):
        return 0, {
            "rate_date": FX_DATE,
            "allowance_percent": float(allowance),
            "change_percent": float(100 * (converted - promised) / promised),
        }
    return (converted > promised) - (converted < promised), None


def compare_fee_facts(promise_fact: RecruiterFact, contract_fact: RecruiterFact) -> RecruiterFeeComparison:
    """Compare promised vs contracted recruitment_fee_amount; higher contract fee is 'worse'."""
    promise_fact = _normalize_uncited(promise_fact)
    contract_fact = _normalize_uncited(contract_fact)
    row: RecruiterFeeComparison = {
        "fact": "recruitment_fee_amount",
        "status": "missing",
        "promise": promise_fact,
        "contract": contract_fact,
    }
    if "cannot_verify" in (promise_fact["status"], contract_fact["status"]):
        row["status"] = "cannot_verify"
        return row
    if not (_read(promise_fact) and _read(contract_fact)):
        return row

    p_kind, p_lo, p_hi, p_cur, _ = _parse_fee_amount(promise_fact)
    c_kind, c_lo, c_hi, c_cur, _ = _parse_fee_amount(contract_fact)

    p_zero = p_kind == "exact" and p_lo == 0
    c_zero = c_kind == "exact" and c_lo == 0

    # Handle explicit "no fee" / "free visa" (value=0, unit=None or with currency).
    if p_zero and c_zero:
        row["status"] = "same"
        return row
    if p_zero and c_lo is not None and c_lo > 0:
        row["status"] = "changed"
        row["change_direction"] = "worse"
        return row
    if c_zero and p_lo is not None and p_lo > 0:
        row["status"] = "changed"
        row["change_direction"] = "better"
        return row

    # Require currencies and parsed bounds for non-zero comparisons.
    if p_cur is None or c_cur is None or p_lo is None or p_hi is None or c_lo is None or c_hi is None:
        row["status"] = "cannot_verify"
        return row

    if p_kind == "exact" and c_kind == "exact":
        direction, rounding = _convert_pair(p_lo, p_cur, c_lo, c_cur)
        if rounding is not None:
            row["currency_rounding"] = rounding
        if direction is None:
            row["status"] = "cannot_verify"
        elif direction == 0:
            row["status"] = "same"
        else:
            row["status"] = "changed"
            row["change_direction"] = "worse" if direction > 0 else "better"
        return row

    # Ranges / approx: only flag change when strictly disjoint in the same/converted currency.
    if p_kind in ("range", "approx", "exact") and c_kind in ("range", "approx", "exact"):
        lo_cmp, _ = _convert_pair(p_hi, p_cur, c_lo, c_cur)
        hi_cmp, _ = _convert_pair(p_lo, p_cur, c_hi, c_cur)
        if lo_cmp == 1:
            row["status"] = "changed"
            row["change_direction"] = "worse"
            return row
        if hi_cmp == -1:
            row["status"] = "changed"
            row["change_direction"] = "better"
            return row

    row["status"] = "cannot_verify"
    return row


def compare_recruiter_facts(
    promise: DocumentReading,
    contract: DocumentReading,
) -> RecruiterFacts | None:
    """Return optional recruiter_facts if either reading includes any recruiter fact."""
    present = any(
        _find_fact(doc, name) is not None
        for doc in (promise, contract)
        for name in RECRUITER_FACT_NAMES
    )
    if not present:
        return None

    name_pair = _pair("recruiting_agent_name", promise, contract)
    license_pair = _pair("recruiting_agent_license", promise, contract)
    fee_pair = _pair("recruitment_fee_amount", promise, contract)
    return {
        "recruiting_agent_name": name_pair,
        "recruiting_agent_license": license_pair,
        "recruitment_fee_amount": fee_pair,
        "fee_comparison": compare_fee_facts(fee_pair["promise"], fee_pair["contract"]),
    }
