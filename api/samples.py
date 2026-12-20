"""Invented replies for the app's sample workflow."""

from datetime import date

from api.formats import (
    FACT_NAMES, CaseRecord, CaseSummary, CheckProgress, CheckResult, CheckStarted,
    ComparedFact, Documents, Example, Fact, FactName, FactValue,
)

from engine.warnings import INDICATOR_SOURCES

CHECK_ID = "sample-check"
CASE_ID = "sample-case"


def documents() -> Documents:
    return {
        "promise": {"language": "en", "text": "Basic pay: AED 2,000 per month."},
        "contract": {"language": "ar", "text": "الراتب الأساسي: ١٢٠٠ درهم شهريًا."},
    }


def example() -> Example:
    return {"workerName": "Example Worker", "documents": documents()}


def _fact(name: FactName, value: FactValue, quote: str | None) -> Fact:
    return {
        "fact": name,
        "status": "read" if quote else "not_stated",
        "value": value,
        "unit": "AED/month" if quote else None,
        "source_text": quote,
        "page": 1 if quote else None,
        "reading_a": value,
        "reading_b": value,
    }


def start_check() -> CheckStarted:
    return {"id": CHECK_ID}


def progress() -> CheckProgress:
    return {"id": CHECK_ID, "invented": True, "reading_a": "done", "reading_b": "done"}


def result() -> CheckResult:
    pair = documents()
    facts: list[ComparedFact] = [{
        "fact": "basic_pay",
        "status": "changed",
        "change_direction": "worse",
        "promise": _fact("basic_pay", 2000, pair["promise"]["text"]),
        "contract": _fact("basic_pay", 1200, pair["contract"]["text"]),
    }]
    facts.extend(
        {
            "fact": name, "status": "missing",
            "promise": _fact(name, None, None), "contract": _fact(name, None, None),
        }
        for name in FACT_NAMES if name != "basic_pay"
    )
    return {
        "id": CHECK_ID,
        "invented": True,
        "documents": pair,
        "facts": facts,
        "warnings": [{"fact": "basic_pay", "indicator": "deception",
                      "source": dict(INDICATOR_SOURCES["deception"])}],
    }


def case_summary() -> CaseSummary:
    return {
        "id": CASE_ID, "invented": True, "workerName": "Example Worker",
        "openedOn": date(2026, 12, 20).isoformat(), "status": "new",
        "changedCount": 1, "warningCount": 1,
    }


def case_record() -> CaseRecord:
    return {
        **case_summary(),
        "result": result(),
        "recruiter": {"recruiterName": "Invented Recruiter", "matches": []},
    }
