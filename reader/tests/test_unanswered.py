"""A fact the model did not answer is "cannot verify", never "not stated" (#91). Invented replies only."""

from __future__ import annotations

import json

import pytest

from reader.adapters import parse_model_json_response
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, RECRUITER_FACT_NAMES, RawFactExtraction
from reader.verifier import verify_dual_readings

NOT_STATED = {"status": "not_stated"}


def _answer(value: object = 8, quote: str = "Working hours: 8 per day") -> dict:
    return {"status": "read", "value": value, "unit": "hours/day", "source_text": quote, "page": 1}


def _reply(**changes: object) -> str:
    """A whole reply that says "not stated" for every fact, then the changes. None leaves a fact out."""
    facts: dict[str, object] = {name: NOT_STATED for name in ALL_FACT_NAMES}
    facts.update(changes)
    return json.dumps({"facts": {name: entry for name, entry in facts.items() if entry is not None}})


def _status(reply_a: str, reply_b: str, fact: str, *, promise: bool = False) -> str:
    facts = verify_dual_readings(
        parse_model_json_response(reply_a),
        parse_model_json_response(reply_b),
        promise_mode=promise,
        include_recruiter_facts=True,
    )
    return {item.fact: item.status for item in facts}[fact]


@pytest.mark.parametrize("promise", [False, True])
@pytest.mark.parametrize("fact", ["probation_days", *RECRUITER_FACT_NAMES])
def test_a_fact_left_out_of_one_or_both_replies_cannot_be_verified(fact: str, promise: bool) -> None:
    left_out = _reply(**{fact: None})
    for other in (left_out, _reply()):
        assert _status(left_out, other, fact, promise=promise) == "cannot_verify"
        assert _status(other, left_out, fact, promise=promise) == "cannot_verify"


@pytest.mark.parametrize("fact", ALL_FACT_NAMES)
def test_a_reading_with_no_entry_at_all_is_not_a_not_stated_answer(fact: str) -> None:
    said = {name: RawFactExtraction(fact=name, status="not_stated") for name in ALL_FACT_NAMES}
    silent = {name: item for name, item in said.items() if name != fact}
    for pair in ((silent, silent), (silent, said), (said, silent)):
        found = {item.fact: item for item in verify_dual_readings(*pair, include_recruiter_facts=True)}
        assert found[fact].status == "cannot_verify"


def test_two_not_stated_answers_still_say_not_stated() -> None:
    for fact in ("probation_days", *RECRUITER_FACT_NAMES):
        assert _status(_reply(), _reply(), fact, promise=True) == "not_stated"


@pytest.mark.parametrize(
    "entry",
    [
        {},
        {"value": 8, "unit": "hours/day", "source_text": "Working hours: 8 per day"},
        {"status": None},
        {"status": "unknown"},
        {"status": "Not_Stated"},
        {"status": ["not_stated"]},
    ],
)
@pytest.mark.parametrize("fact", ["daily_hours", "recruiting_agent_name"])
def test_an_entry_with_no_usable_status_is_no_answer(fact: str, entry: dict) -> None:
    assert parse_model_json_response(_reply(**{fact: entry}))[fact].status == "cannot_verify"


@pytest.mark.parametrize("fact", ["daily_hours", "recruiting_agent_name"])
def test_a_fact_answered_twice_differently_has_no_answer(fact: str) -> None:
    others = [{"fact": name, **NOT_STATED} for name in ALL_FACT_NAMES if name != fact]
    answers = [{"fact": fact, **_answer()}, {"fact": fact, **NOT_STATED}]
    for twice in (answers, answers[::-1]):
        parsed = parse_model_json_response(json.dumps({"facts": others + twice}))
        assert parsed[fact].status == "cannot_verify"
        assert parsed[fact].value is None

    # The same name twice in one JSON object: the second used to replace the first unseen.
    body = _reply(**{fact: None})[:-2]
    for first, second in ((_answer(), NOT_STATED), (NOT_STATED, _answer())):
        text = f'{body}, "{fact}": {json.dumps(first)}, "{fact}": {json.dumps(second)}}}}}'
        assert parse_model_json_response(text)[fact].status == "cannot_verify"


def test_an_entry_that_gives_a_name_twice_differently_has_no_answer() -> None:
    body = _reply(daily_hours=None)[:-2]
    text = f'{body}, "daily_hours": {{"status": "read", "status": "not_stated"}}}}}}'
    assert parse_model_json_response(text)["daily_hours"].status == "cannot_verify"


@pytest.mark.parametrize(
    "second",
    ['{"status": "not_stated"}', '{"status": "read", "value": 1}'],
)
def test_a_repeat_that_only_looks_the_same_has_no_answer(second: str) -> None:
    # A conflict inside the first entry, and True against 1: == sees neither.
    first = ('{"status": "read", "status": "not_stated"}' if "not_stated" in second
             else '{"status": "read", "value": true}')
    body = _reply(daily_hours=None)[:-2]
    text = f'{body}, "daily_hours": {first}, "daily_hours": {second}}}}}'
    assert parse_model_json_response(text)["daily_hours"].status == "cannot_verify"


def test_an_entry_that_names_two_facts_is_refused() -> None:
    text = '{"facts": [{"fact": "daily_hours", "fact": "days_off", "status": "not_stated"}]}'
    with pytest.raises(ValueError):
        parse_model_json_response(text)


def test_the_same_answer_twice_is_that_answer() -> None:
    entry = {"fact": "daily_hours", **_answer()}
    others = [{"fact": name, **NOT_STATED} for name in FACT_NAMES if name != "daily_hours"]
    parsed = parse_model_json_response(json.dumps({"facts": others + [entry, entry]}))
    assert (parsed["daily_hours"].status, parsed["daily_hours"].value) == ("read", 8)


def test_two_different_fact_lists_in_one_reply_are_refused() -> None:
    once = _reply()[1:-1]
    other = _reply(daily_hours=_answer())[1:-1]
    with pytest.raises(ValueError):
        parse_model_json_response(f"{{{once}, {other}}}")


@pytest.mark.parametrize(
    ("fact", "claim"),
    [
        ("job_title", {"status": "read", "value": None, "source_text": "Job: Driver"}),
        ("recruitment_fees_paid_by", {"status": "read", "value": None, "source_text": "Visa fees"}),
        ("recruiting_agent_name", {"status": "read", "value": "Example Agency", "source_text": ""}),
        ("probation_days", {"status": "read", "value": 90, "source_text": None}),
    ],
)
def test_two_empty_claims_are_not_a_not_stated_answer(fact: str, claim: dict) -> None:
    both = _reply(**{fact: claim})
    assert _status(both, both, fact) == "cannot_verify"
    # One made-up claim against a reader that did say "not stated" is still dropped.
    assert _status(both, _reply(), fact) == "not_stated"
    assert _status(_reply(), both, fact) == "not_stated"
