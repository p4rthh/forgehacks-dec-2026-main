"""The one typed input of the case agent, and its validation.

A case is what the support group reads for a shared case: ``SharedCase`` and
``SavedCaseDetail`` in ``web/src/lib/momen/types.ts``, with the same field
names. It holds choices, numbers, booleans and one date. No quotes, pages,
files or free text from a contract. The recruiter block is there only when the
worker agreed to share it. A worker can still change their own shared case, so
nothing in it is treated as proven.
"""

from __future__ import annotations

from datetime import date
import re
from typing import Literal, NotRequired, TypedDict, get_args

from api.cases import _recruiter_key, _stored_fact
from api.formats import (
    FACT_NAMES, ComparedFact, ComparisonStatus, DocumentLanguage, Fact, Indicator, ReadStatus, WarningSign,
)
from engine.compare import compare

Country = Literal["SA", "QA", "KW", "OM", "AE"]
HandlingStatus = Literal["new", "in_progress", "closed"]
# The only job titles a saved case holds; any other is saved without words.
# Mirrors JOB_TITLES in web/src/lib/momen/types.ts; a test fails if they drift.
JOB_TITLES = frozenset({
    "air_conditioning_technician", "air_conditioning_technician_helper", "carpenter", "chef",
    "cleaner", "cook", "delivery_driver", "domestic_worker", "driver", "electrician",
    "farm_worker", "helper", "housekeeper", "labourer", "mason", "painter", "plumber",
    "private_driver", "salesperson", "security_guard", "steel_fixer", "tailor", "truck_driver",
    "waiter", "warehouse_worker", "welder",
})
_CASE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class Recruiter(TypedDict):
    name: str
    licence: str


class BriefCase(TypedDict):
    id: str  # Momen sends a number; it is kept as text
    openedOn: str  # YYYY-MM-DD, the date the case was saved
    country: Country
    contractLanguage: DocumentLanguage
    invented: bool  # only code_brief takes False: the model sees invented cases alone
    status: HandlingStatus
    facts: list[ComparedFact]
    warnings: list[WarningSign]
    recruiter: NotRequired[Recruiter]  # only if the worker agreed to share it


class BriefInput(TypedDict):
    case: BriefCase
    matches: list[BriefCase]  # other shared cases that may name the same recruiter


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
    fact = _stored_fact({
        "fact": name, "status": side["status"], "value": side.get("value"), "unit": unit,
        "source_text": None, "page": None, "reading_a": None, "reading_b": None,
    })
    if name == "job_title" and fact["value"] is not None:
        if fact["value"].replace(" ", "_") not in JOB_TITLES:
            fact["value"] = None
    return fact


def _confirm(facts: list[ComparedFact]) -> None:
    """Do not repeat a saved result that the saved values contradict.

    A worker can overwrite their own shared case, and storage cannot check that
    its columns agree. The engine compares the stored values again: "same" or
    "changed" the other way round becomes could-not-verify, and "worse" or
    "better" it cannot confirm becomes undetermined.
    """
    def side(name: str) -> dict:
        # The engine only compares facts that carry a quote; this one is a placeholder.
        return {"facts": [{**row[name], "source_text": "saved"} for row in facts]}

    again = {row["fact"]: row for row in compare(side("promise"), side("contract"))}
    for row in facts:
        check = again[row["fact"]]
        if {row["status"], check["status"]} == {"same", "changed"}:
            row["status"] = "cannot_verify"
            row.pop("change_direction", None)
        elif row.get("change_direction") in ("worse", "better") \
                and check.get("change_direction") != row["change_direction"]:
            row["change_direction"] = "undetermined"


def _case(raw: object, allow_real: bool) -> BriefCase:
    _require(isinstance(raw, dict), "a case must be an object")
    case_id = raw.get("id")
    if type(case_id) is int:
        case_id = str(case_id)
    _require(isinstance(case_id, str) and _CASE_ID.fullmatch(case_id) is not None, "id is not valid")
    invented = raw.get("invented")
    _require(invented is True or (allow_real and invented is False),
             "invented must be true or false" if allow_real else "only invented cases are accepted")
    opened = raw.get("openedOn")
    _require(isinstance(opened, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", opened) is not None,
             "openedOn must be YYYY-MM-DD")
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
    _confirm(facts)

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
        "id": case_id,
        "openedOn": opened,
        "country": _one_of(raw.get("country"), get_args(Country), "country"),
        "contractLanguage": _one_of(raw.get("contractLanguage"), get_args(DocumentLanguage), "contractLanguage"),
        "invented": invented,
        "status": _one_of(raw.get("status"), get_args(HandlingStatus), "status"),
        "facts": facts,
        "warnings": warnings,
    }
    recruiter = raw.get("recruiter")
    if recruiter is not None:
        _require(isinstance(recruiter, dict), "recruiter must be an object")
        shared: Recruiter = {"name": "", "licence": ""}
        for key in ("name", "licence"):
            value = recruiter.get(key)
            _require(value is None or isinstance(value, str), f"recruiter {key} is not valid")
            shared[key] = (value or "").strip()  # only ever compared, never shown
        if shared["name"] or shared["licence"]:
            case["recruiter"] = shared
    return case


def parse_input(raw: object, *, allow_real: bool = False) -> BriefInput:
    """Validate and sanitize one case with its possible matches. Raises ValueError.

    Only invented cases are accepted unless ``allow_real`` is set, which is for
    the brief that code writes alone.
    """
    _require(isinstance(raw, dict), "the input must be an object")
    matches = raw.get("matches", [])
    _require(isinstance(matches, list), "matches must be a list")
    case = _case(raw.get("case"), allow_real)
    parsed = [_case(item, allow_real) for item in matches]
    ids = [case["id"], *(item["id"] for item in parsed)]
    _require(len(ids) == len(set(ids)), "case ids must be different")
    return {"case": case, "matches": parsed}


def matched_on(case: BriefCase, other: BriefCase) -> list[str]:
    """Which shared recruiter details are the same, as the storage client compares them."""
    same = []
    for key in ("name", "licence"):
        mine = _recruiter_key(case.get("recruiter", {}).get(key, ""))
        if mine and mine == _recruiter_key(other.get("recruiter", {}).get(key, "")):
            same.append(key)
    return same
