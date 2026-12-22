"""Plain code that decides whether a disputed fact may be shown as read.

No model output reaches this module except as a reading to be checked. A value
is accepted only when:

1. readings from two different companies agree under reader/verifier.py, each
   with a quote and each passing its checks, and, for the facts whose quote the
   verifier cannot check, a quote that names the term; numbers need a unit;
2. neither of those two companies ever said something else for this fact; and
3. no other reading still says something else, including "not stated" from a
   whole page.

A second look at a larger view can withdraw a company's earlier objection, but
a company that changed its answer can never be one of the two that agree.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import re
from typing import Literal

from reader.arabic import normalize_unit, parse_number
from reader.schema import Fact, RawFactExtraction
from reader.verifier import NUMERIC_FACTS, verify_dual_readings


# For these facts the verifier accepts any quote with any value, so two readers
# that both infer a value from a clause about something else would agree. The
# quote has to name the term. This can only keep a fact as cannot_verify.
_TERM_WORDS = {
    "recruitment_fees_paid_by": re.compile(
        r"استقدام|استقطاب|رسوم\s+التوظيف|recruit|agent|agency|भर्ती|एजेंट", re.IGNORECASE,
    ),
    "passport_kept_by_employer": re.compile(r"جواز|passport|पासपोर्ट", re.IGNORECASE),
    "deductions_permitted": re.compile(r"خصم|خصوم|استقطاع|اقتطاع|حسم|deduct|कटौती", re.IGNORECASE),
}


@dataclass(frozen=True)
class Observation:
    """One model's answer about one fact."""

    slot: str  # "first", "second" or "third"
    company: str | None
    view: Literal["page", "crop"]
    raw: RawFactExtraction
    pages: int = 1


@dataclass(frozen=True)
class Checks:
    """How this document's readings are verified."""

    promise_mode: bool = False
    corpus: str | None = None
    page_count: int = 1

    def pair(self, a: RawFactExtraction, b: RawFactExtraction) -> Fact:
        facts = verify_dual_readings(
            {a.fact: a}, {b.fact: b}, promise_mode=self.promise_mode, source_text_corpus=self.corpus,
        )
        return next(fact for fact in facts if fact.fact == a.fact)

    def passes(self, raw: RawFactExtraction) -> bool:
        """True when this one reading has a quote and passes the reader's checks."""
        if raw.status != "read" or not (raw.source_text or "").strip():
            return False
        term = _TERM_WORDS.get(raw.fact)
        if term is not None and not term.search(raw.source_text):
            return False
        # The verifier lets a missing unit match any unit for months and days.
        checked = self.pair(raw, raw)
        if checked.status != "read":
            return False
        # Only an allowance in words, such as "free housing", has no unit. The
        # verifier turns number words into figures, so look at what it made of it.
        in_words = (
            raw.fact == "allowances" and isinstance(raw.value, str) and isinstance(checked.value, str)
            and not any(character.isdigit() for character in raw.value + checked.value)
            and " ".join(checked.value.split()).casefold() == " ".join(raw.value.split()).casefold()
        )
        return raw.fact not in NUMERIC_FACTS or normalize_unit(raw.unit) is not None or in_words

    def agree(self, a: Observation, b: Observation) -> bool:
        return self.pair(a.raw, b.raw).status == "read"


def _claim_matches(raw: RawFactExtraction, accepted: Fact, checks: Checks) -> bool:
    """True unless a reading that failed the checks still says something else."""
    if raw.status == "not_stated" or raw.value is None:
        return True
    if raw.fact in NUMERIC_FACTS:
        if isinstance(raw.value, bool) or parse_number(raw.value) != accepted.value:
            return False
        # No unit is not agreement: its quote may name another currency or period.
        if normalize_unit(raw.unit) != accepted.unit:
            return False
    elif str(raw.value).strip().casefold() != str(accepted.value).strip().casefold():
        return False
    if not (raw.source_text or "").strip():
        return True
    # Its wording must support the value too, not name another or deny it.
    claim = replace(raw, status="read", value=accepted.value, unit=accepted.unit)
    return checks.pair(claim, claim).status == "read"


def _position(observations: list[Observation], checks: Checks) -> tuple[str, Observation | None]:
    """What one company currently says: read, not_stated, unstable or unknown.

    Passing readings of a larger crop replace what the company said from the
    whole page. One page's crop that shows nothing replaces nothing, but a
    second look that finds nothing on any page means not stated.
    """
    crops = [item for item in observations if item.view == "crop"]
    if crops and all(item.raw.status == "not_stated" for item in crops):
        return "not_stated", None
    passing = [item for item in observations if checks.passes(item.raw)]
    current = [item for item in passing if item.view == "crop"] or passing
    if current:
        if any(not checks.agree(current[0], other) for other in current[1:]):
            return "unstable", None
        return "read", current[-1]
    if any(item.view == "page" and item.raw.status == "not_stated" for item in observations):
        return "not_stated", None
    return "unknown", None


def decide(observations: list[Observation], checks: Checks) -> Fact | None:
    """Return the accepted fact, or None to leave it as cannot_verify."""
    companies: dict[str, list[Observation]] = {}
    for index, item in enumerate(observations):
        # A model of unknown origin can object but can never help to agree.
        companies.setdefault(item.company or f"unknown-{index}", []).append(item)
    positions = {name: _position(items, checks) for name, items in companies.items()}

    for _, candidate in positions.values():
        if candidate is None:
            continue
        value = checks.pair(candidate.raw, candidate.raw)
        supporters: list[Observation] = []
        for name, items in companies.items():
            state, current = positions[name]
            if state in ("not_stated", "unstable"):
                break
            # A second look that names another value objects even if it fails the checks.
            if any(
                item.view == "crop" and not checks.passes(item.raw) and not _claim_matches(item.raw, value, checks)
                for item in items
            ):
                break
            if state == "read":
                assert current is not None
                if not checks.agree(candidate, current):
                    break
                never_said_otherwise = all(
                    checks.agree(candidate, item) if checks.passes(item.raw)
                    else (item.view == "crop" or item.raw.status != "not_stated")
                    and _claim_matches(item.raw, value, checks)
                    for item in items
                )
                if never_said_otherwise and current.company is not None:
                    supporters.append(current)
            elif not all(_claim_matches(item.raw, value, checks) for item in items):
                break
        else:
            if len(supporters) >= 2:
                order = {"first": 0, "second": 1, "third": 2}
                supporters.sort(key=lambda item: order.get(item.slot, 3))
                return _accepted(supporters[0], supporters[1], checks)
    return None


def _accepted(first: Observation, second: Observation, checks: Checks) -> Fact | None:
    fact = checks.pair(first.raw, second.raw)
    if fact.status != "read" or not (fact.source_text or "").strip():
        return None
    if fact.page is not None and not (
        isinstance(fact.page, int) and not isinstance(fact.page, bool) and 1 <= fact.page <= checks.page_count
    ):
        # Models often number pages wrongly; a page that does not exist is dropped.
        fact.page = None
    fact.reading_a = fact.reading_b = fact.value
    return fact
