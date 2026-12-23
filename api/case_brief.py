"""POST /api/case-brief: a draft brief about one shared case (#65).

The model is used only for the invented cases stored in ``case_agent/samples.py``,
which code recognises itself: a request cannot make another case count as
invented. Every other case is written by code alone and nothing is sent
anywhere. Nothing is stored or logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus
import json
import math
from typing import Callable, Mapping

from api.formats import FACT_NAMES
from case_agent import samples
from case_agent.agent import MAX_SECONDS, Model, adaption_model, code_brief, run_agent
from case_agent.brief import Brief
from case_agent.inputs import parse_input
from case_agent.sources import DATASET_ENV, Search, adaption_search
from reader.env import get_backend_api_key

CASE_BRIEF_PATH = "/api/case-brief"
# A case is about 5 KiB as the web client sends it, so this holds the most matches allowed.
MAX_BRIEF_BYTES = 256 * 1024
MAX_MATCHES = 30
MAX_WARNINGS = 30
MAX_TEXT = 1000
MAX_NUMBER = 1e12
MAX_DATE_TEXT = 40
MAX_COUNT = 100
MAX_PAGE = 1000

_INPUT_FIELDS = {"case", "matches"}
# The last three are part of a saved case in the web client; the brief does not use them.
_CASE_FIELDS = {
    "id", "openedOn", "country", "contractLanguage", "invented", "status", "facts", "warnings", "recruiter",
    "changedCount", "warningCount", "sharedAt",
}
_RECRUITER_FIELDS = {"name", "licence"}
_FACT_FIELDS = {"fact", "status", "promise", "contract", "change_direction", "currency_rounding"}
_SIDE_FIELDS = {
    "fact", "status", "value", "unit", "source_text", "page", "reading_a", "reading_b", "worked_out",
}
_WARNING_FIELDS = {"fact", "indicator", "source"}
_ROUNDING_FIELDS = {"rate_date", "allowance_percent", "change_percent"}
_SOURCE_FIELDS = {"title", "url", "quote"}


class CaseBriefError(ValueError):
    def __init__(self, code: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def _no_duplicates(pairs: list) -> dict:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("duplicate key")
    return found


def _finite(token: str) -> float:
    number = float(token)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _refuse(token: str) -> None:
    raise ValueError("not a finite number")


def read_request(body: bytes, content_type: str) -> object:
    """The JSON of a request. Refuses duplicate keys, NaN and Infinity."""
    if content_type.split(";")[0].strip().lower() != "application/json":
        raise CaseBriefError("unsupported_media_type", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
    if len(body) > MAX_BRIEF_BYTES:
        raise CaseBriefError("payload_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    try:
        data = json.loads(
            body.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_float=_finite, parse_constant=_refuse)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise CaseBriefError("invalid_json") from None
    if not isinstance(data, dict):
        raise CaseBriefError("invalid_json")
    return data


def _known(value: object, fields: set[str]) -> None:
    if isinstance(value, dict) and set(value) - fields:
        raise CaseBriefError("unexpected_field")


def _bounded(ok: bool) -> None:
    if not ok:
        raise CaseBriefError("invalid_case")


def _plain(value: object) -> bool:
    """Nothing, a yes/no, a number in bounds or a short text: never a list or an object."""
    if value is None or isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return -MAX_NUMBER <= value <= MAX_NUMBER
    return isinstance(value, str) and len(value) <= MAX_TEXT


def _flat(value: object, fields: set[str]) -> None:
    """Nothing, or an object of the named fields holding plain values."""
    if value is None:
        return
    _bounded(isinstance(value, dict))
    _known(value, fields)
    _bounded(all(_plain(item) for item in value.values()))


def _check_case(case: object) -> None:
    """Unknown fields and sizes. ``parse_input`` checks the values themselves."""
    if not isinstance(case, dict):
        return
    _known(case, _CASE_FIELDS)
    for name in ("id", "openedOn", "country", "contractLanguage", "invented", "status"):
        _bounded(_plain(case.get(name)))
    for count in ("changedCount", "warningCount"):
        _bounded(case.get(count) is None or (type(case[count]) is int and 0 <= case[count] <= MAX_COUNT))
    shared = case.get("sharedAt")
    _bounded(shared is None or (isinstance(shared, str) and len(shared) <= MAX_DATE_TEXT))
    _flat(case.get("recruiter"), _RECRUITER_FIELDS)
    facts, warnings = case.get("facts"), case.get("warnings")
    if isinstance(warnings, list):
        _bounded(len(warnings) <= MAX_WARNINGS)
        for warning in warnings:
            _known(warning, _WARNING_FIELDS)
            if isinstance(warning, dict):
                _bounded(_plain(warning.get("fact")) and _plain(warning.get("indicator")))
                _flat(warning.get("source"), _SOURCE_FIELDS)
    if isinstance(facts, list):
        _bounded(len(facts) <= len(FACT_NAMES))
        for row in facts:
            _known(row, _FACT_FIELDS)
            if not isinstance(row, dict):
                continue
            _bounded(all(_plain(row.get(name)) for name in ("fact", "status", "change_direction")))
            _flat(row.get("currency_rounding"), _ROUNDING_FIELDS)
            for side in ("promise", "contract"):
                _flat(row.get(side), _SIDE_FIELDS)
                page = row[side].get("page") if isinstance(row.get(side), dict) else None
                _bounded(page is None or (type(page) is int and 0 <= page <= MAX_PAGE))


def check_case_input(raw: object) -> None:
    """Raise CaseBriefError unless this is one well-formed case with its possible matches."""
    _bounded(isinstance(raw, dict))
    _known(raw, _INPUT_FIELDS)
    matches = raw.get("matches", [])
    _bounded(isinstance(matches, list) and len(matches) <= MAX_MATCHES)
    for case in (raw.get("case"), *matches):
        _check_case(case)
    try:
        parse_input(raw, allow_real=True)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        raise CaseBriefError("invalid_case") from None


@dataclass(frozen=True)
class CaseBriefs:
    """How briefs are made. With no model, code writes every brief."""

    model: Model | None = None
    search: Search | None = None
    max_seconds: float = MAX_SECONDS

    def brief(self, raw: object, *, take_live: Callable[[], bool] | None = None) -> Brief:
        """One draft brief. ``take_live`` is asked before the model is used and may say no."""
        check_case_input(raw)
        # A request can say "invented" about anything. Only the stored samples are known to be.
        stored = samples.is_stored(parse_input(raw, allow_real=True))
        if self.model is None or not stored:
            return code_brief(raw, invented=stored)
        if take_live is None or take_live():
            return run_agent(raw, self.model, search=self.search, max_seconds=self.max_seconds)
        brief = code_brief(raw, invented=True)
        brief["run"]["outcome"] = "limit_reached"  # a model would have helped, but a limit was hit
        return brief


def briefs_from_env(environ: Mapping[str, str]) -> CaseBriefs:
    """The live model when there is a key and the service is not in fixture mode."""
    if environ.get("SAMEDEAL_FAKE_READERS") == "1":
        return CaseBriefs()
    try:
        key = get_backend_api_key("ADAPTION_API_KEY")
    except RuntimeError:
        return CaseBriefs()
    dataset = environ.get(DATASET_ENV, "").strip()
    return CaseBriefs(adaption_model(key), adaption_search(dataset, key) if dataset else None)
