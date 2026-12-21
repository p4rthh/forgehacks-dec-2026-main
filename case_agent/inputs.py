"""The one typed input of the case agent, and its validation.

A case is what support-group storage keeps: the comparison result without any
document quotes, the country, the contract language, the date, the status, and
the recruiter details only when the worker agreed to share them.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Literal, NotRequired, TypedDict, get_args

from api.cases import _recruiter_key, _stored_fact
from api.formats import (
    FACT_NAMES, ComparedFact, ComparisonStatus, DocumentLanguage, Fact, Indicator, ReadStatus, WarningSign,
)

Country = Literal["SA", "AE", "QA", "KW", "OM"]
HandlingStatus = Literal["new", "in_review", "in_progress", "closed"]
MAX_MATCHES = 20
_CASE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class BriefCase(TypedDict):
    case_id: str
    invented: bool  # must be True: the demo holds no real people
    country: Country
    language: DocumentLanguage  # language of the contract
    opened_on: str  # YYYY-MM-DD
    status: HandlingStatus
    facts: list[ComparedFact]  # quotes, pages and readings are not needed
    warnings: list[WarningSign]
    recruiter_name: NotRequired[str]  # only if the worker agreed to share it
    recruiter_licence: NotRequired[str]  # only if the worker agreed to share it


class BriefInput(TypedDict):
    case: BriefCase
    matches: list[BriefCase]  # other cases that may share the recruiter


def _require(ok: bool, message: str) -> None:
    # Messages name the field only, so case text never reaches a log.
    if not ok:
        raise ValueError(message)


def _one_of(value: object, choices: tuple, field: str):
    _require(isinstance(value, str) and value in choices, f"{field} is not one of the allowed values")
    return value


def _side(name: str, side: object) -> Fact:
    _require(isinstance(side, dict) and side.get("fact") == name, "a fact side does not match its fact")
    _one_of(side.get("status"), get_args(ReadStatus), "fact read status")
    unit = side.get("unit")
    _require(unit is None or isinstance(unit, str), "fact unit must be text")
    # The storage rules drop every value and unit that is not a number, choice or short title.
    return _stored_fact({
        "fact": name, "status": side["status"], "value": side.get("value"), "unit": unit,
        "source_text": None, "page": None, "reading_a": None, "reading_b": None,
    })


def _case(raw: object) -> BriefCase:
    _require(isinstance(raw, dict), "a case must be an object")
    case_id = raw.get("case_id")
    if type(case_id) is int:
        case_id = str(case_id)
    _require(isinstance(case_id, str) and _CASE_ID.fullmatch(case_id) is not None, "case_id is not valid")
    _require(raw.get("invented") is True, "only invented cases are accepted")
    opened = raw.get("opened_on")
    _require(isinstance(opened, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", opened) is not None,
             "opened_on must be YYYY-MM-DD")
    date.fromisoformat(opened)

    facts: list[ComparedFact] = []
    seen: set[str] = set()
    _require(isinstance(raw.get("facts"), list), "facts must be a list")
    for item in raw["facts"]:
        _require(isinstance(item, dict), "each fact must be an object")
        name = _one_of(item.get("fact"), FACT_NAMES, "fact name")
        _require(name not in seen, "a fact appears twice")
        seen.add(name)
        entry: ComparedFact = {
            "fact": name,
            "status": _one_of(item.get("status"), get_args(ComparisonStatus), "comparison status"),
            "promise": _side(name, item.get("promise")),
            "contract": _side(name, item.get("contract")),
        }
        if item.get("change_direction") is not None:
            entry["change_direction"] = _one_of(
                item["change_direction"], ("worse", "better", "undetermined"), "change_direction")
        facts.append(entry)

    warnings: list[WarningSign] = []
    _require(isinstance(raw.get("warnings"), list), "warnings must be a list")
    for item in raw["warnings"]:
        _require(isinstance(item, dict), "each warning must be an object")
        indicator = item.get("indicator")
        if indicator is not None:
            _one_of(indicator, get_args(Indicator), "indicator")
        warning: WarningSign = {
            "fact": _one_of(item.get("fact"), FACT_NAMES, "warning fact"),
            "indicator": indicator,
            "source": None,  # the source is looked up from this repo, never taken from the case
        }
        if warning not in warnings:
            warnings.append(warning)

    case: BriefCase = {
        "case_id": case_id,
        "invented": True,
        "country": _one_of(raw.get("country"), get_args(Country), "country"),
        "language": _one_of(raw.get("language"), get_args(DocumentLanguage), "language"),
        "opened_on": opened,
        "status": _one_of(raw.get("status"), get_args(HandlingStatus), "status"),
        "facts": facts,
        "warnings": warnings,
    }
    for key, limit in (("recruiter_name", 120), ("recruiter_licence", 60)):
        value = raw.get(key)
        if value is not None:
            _require(isinstance(value, str) and len(value) <= limit, f"{key} is not valid")
            if value.strip():
                case[key] = value.strip()
    return case


def parse_input(raw: object) -> BriefInput:
    """Validate and sanitize one case with its possible matches. Raises ValueError."""
    _require(isinstance(raw, dict), "the input must be an object")
    matches = raw.get("matches", [])
    _require(isinstance(matches, list) and len(matches) <= MAX_MATCHES, "matches must be a short list")
    case = _case(raw.get("case"))
    parsed = [_case(item) for item in matches]
    ids = [case["case_id"], *(item["case_id"] for item in parsed)]
    _require(len(ids) == len(set(ids)), "case ids must be different")
    return {"case": case, "matches": parsed}


def matched_on(case: BriefCase, other: BriefCase) -> list[str]:
    """Which shared recruiter details are the same, ignoring case and spacing."""
    same = []
    for key, label in (("recruiter_name", "name"), ("recruiter_licence", "licence")):
        mine, theirs = _recruiter_key(case.get(key, "")), _recruiter_key(other.get(key, ""))
        if mine and mine == theirs:
            same.append(label)
    return same
