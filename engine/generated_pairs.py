"""Generated pairs of invented readings, and the rules the comparison must keep on all of them (#109).

    python -m engine.generated_pairs --pairs 100000 --seed 7

Each paper is first made as plain meaning (an amount a month, a number of hours, who pays),
then written out in one of the ways a document might put it. The expected answer comes from
the meaning, with exact fractions, not from the engine. No model is called.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction
import random
import sys

from api.formats import FACT_NAMES, DocumentReading, Fact, RecruiterFact
from engine.compare import FX_RATES, GULF_REFERENCE_CURRENCIES, compare
from engine.recruiter import compare_fee_facts
from engine.warnings import warning_signs

SAME, WORSE, BETTER, UNDETERMINED = "same", "worse", "better", "undetermined"
MISSING, UNVERIFIED = "missing", "cannot_verify"
MIRROR = {
    SAME: SAME, MISSING: MISSING, UNVERIFIED: UNVERIFIED, UNDETERMINED: UNDETERMINED,
    WORSE: BETTER, BETTER: WORSE,
}

# A term's state on one paper. "read" carries a meaning; the others carry none.
ABSENT, UNCLEAR, UNQUOTED, TWICE = "not_stated", "cannot_verify", "unquoted", "twice"

CURRENCIES = ("AED", "QAR", "SAR", "OMR", "KWD", "BHD", "INR", "USD")
BENEFIT_WORDS = {"housing": ("housing", "accommodation"), "food": ("food", "meals"),
                 "transport": ("transport", "transportation")}
JOBS = (
    ("AC technician", "A/C Technician", "Air-conditioning technician", "HVAC technician", "Aircon"),
    ("AC technician helper", "AC Tech Helper", "Aircon helper"),
    ("Domestic worker", "Maid", "Housemaid", "House maid"),
    ("Security guard", "Security Officer"),
    ("Cleaner", "Cleaning worker"),
    ("Driver", "Chauffeur", "Chauffeur-Driver"),
    ("Electrician",),
    ("Mason",),
)
PAYERS = {
    "worker": ("worker", "employee", "job seeker"), "employer": ("employer", "company"),
    "recruiter": ("recruiter",), "shared": ("shared", "both"), "none": ("none", "no fee"),
}
BURDEN = {"none": 0, "employer": 0, "recruiter": 0, "shared": 1, "worker": 2}
ARABIC_DIGITS = str.maketrans("0123456789,.", "٠١٢٣٤٥٦٧٨٩٬٫")


@dataclass(frozen=True)
class Term:
    """What a paper means by one term, and one way of writing it."""

    state: str = ABSENT
    meaning: object = None
    value: object = None
    unit: str | None = None


Paper = dict[str, Term]


# Writing a meaning out.

def _number(rng: random.Random, amount: Fraction) -> object:
    exact = float(amount)
    if amount.denominator == 1:
        whole = int(amount)
        return rng.choice((whole, float(whole), str(whole), f"{whole:,}", f"{whole:,}".translate(ARABIC_DIGITS)))
    return rng.choice((exact, f"{exact:.2f}", f"{exact:,.2f}"))


def _money(rng: random.Random, monthly: Fraction, currency: str, period: str) -> tuple[object, str]:
    amount = monthly * 12 if period == "year" else monthly
    name = rng.choice((currency, currency.lower()))
    unit = rng.choice((f"{name}/{period}", f"{name} per {period}"))
    return _number(rng, amount), unit


def write(rng: random.Random, name: str, meaning: object) -> Term:
    """One way a document might write this meaning."""
    value: object = None
    unit: str | None = None
    if name in ("basic_pay", "total_pay"):
        monthly, currency, period = meaning  # type: ignore[misc]
        if period not in ("month", "year"):
            return Term("read", meaning, _number(rng, monthly), f"{currency}/{period}")
        value, unit = _money(rng, monthly, currency, period)
    elif name == "allowances":
        kind, detail = meaning  # type: ignore[misc]
        if kind == "cash":
            monthly, currency, period = detail
            value, unit = _money(rng, monthly, currency, period)
        elif kind == "none":
            value = 0
        else:
            words = [rng.choice(BENEFIT_WORDS[item]) for item in sorted(detail)]
            rng.shuffle(words)
            joined = words[0] if len(words) == 1 else ", ".join(words[:-1]) + rng.choice((" and ", " & ")) + words[-1]
            value = rng.choice((f"free {joined}", f"Free {joined} provided.", f"{joined} provided at no cost"))
    elif name == "daily_hours":
        amount, period = meaning  # type: ignore[misc]
        value = _number(rng, Fraction(amount))
        unit = rng.choice(("hours/day", "h/day", "hours per day", "hours") if period == "day"
                          else ("hours/week", "h/week", "hours per week"))
    elif name == "days_off":
        off = int(meaning)  # type: ignore[call-overload]
        unit = rng.choice(("days/week", "day/week", "days off/week", "days", "working days/week"))
        value = 7 - off if unit == "working days/week" else off
    elif name == "job_title":
        value = rng.choice(JOBS[meaning])  # type: ignore[call-overload]
    elif name == "contract_length_months":
        months = int(meaning)  # type: ignore[call-overload]
        if months % 12 == 0 and rng.random() < 0.4:
            value, unit = months // 12, "years"
        elif rng.random() < 0.3:
            value = f"{months} months"
        else:
            value, unit = months, rng.choice(("months", None))
    elif name == "probation_days":
        period, amount = meaning  # type: ignore[misc]
        if period == "month":
            value, unit = amount, "months"
        elif amount % 7 == 0 and rng.random() < 0.4:
            value, unit = amount // 7, "weeks"
        else:
            value, unit = amount, rng.choice(("days", None))
    elif name == "recruitment_fees_paid_by":
        value = rng.choice(PAYERS[meaning])  # type: ignore[index]
    elif name == "passport_kept_by_employer":
        words = ("employer keeps passport",) if meaning else ("worker keeps passport", "employer does not keep passport")
        value = rng.choice((bool(meaning), "yes" if meaning else "no", *words))
    elif name == "deductions_permitted":
        value = rng.choice({0: (False, "no", "deductions prohibited"), 1: ("conditional",),
                            2: (True, "yes", "deductions permitted")}[meaning])  # type: ignore[index]
    return Term("read", meaning, value, unit)


# Making meanings.

def _amount(rng: random.Random) -> Fraction:
    return Fraction(rng.choice((500, 800, 1000, 1200, 1250, 1500, 1800, 2000, 2500, 3670, 45000)))


def meaning_of(rng: random.Random, name: str, currency: str) -> object:
    period = rng.choices(("month", "year", "week", "day", "hour"), (70, 22, 3, 3, 2))[0]
    if rng.random() < 0.15:
        currency = rng.choice(CURRENCIES)
    if name in ("basic_pay", "total_pay"):
        return _amount(rng) + rng.choice((0, 0, 0, Fraction(1, 2))), currency, period
    if name == "allowances":
        kind = rng.choices(("cash", "none", "kind"), (55, 12, 33))[0]
        if kind == "cash":
            return "cash", (Fraction(rng.choice((100, 200, 250, 300, 500))), currency, period)
        if kind == "none":
            return "none", None
        return "kind", frozenset(rng.sample(sorted(BENEFIT_WORDS), rng.choice((1, 1, 2, 3))))
    if name == "daily_hours":
        if rng.random() < 0.65:
            return rng.choice((8, 8, 9, 10, 11, 12)), "day"
        return rng.choice((40, 48, 54, 56, 60, 63, 72)), "week"
    if name == "days_off":
        return rng.choice((0, 1, 1, 2, 2, 3))
    if name == "job_title":
        return rng.randrange(len(JOBS))
    if name == "contract_length_months":
        return rng.choice((6, 12, 24, 24, 36))
    if name == "probation_days":
        if rng.random() < 0.3:
            return "month", rng.choice((1, 3, 6))
        return "day", rng.choice((14, 30, 60, 90))
    if name == "recruitment_fees_paid_by":
        return rng.choice(tuple(PAYERS))
    if name == "passport_kept_by_employer":
        return rng.random() < 0.5
    return rng.choice((0, 1, 2))


def term(rng: random.Random, name: str, currency: str) -> Term:
    state = rng.choices(("read", ABSENT, UNCLEAR, UNQUOTED, TWICE), (76, 14, 6, 2, 2))[0]
    if state == "read":
        return write(rng, name, meaning_of(rng, name, currency))
    if state in (UNQUOTED, TWICE):
        return Term(state, None, *_shown(write(rng, name, meaning_of(rng, name, currency))))
    return Term(state)


def _shown(written: Term) -> tuple[object, str | None]:
    return written.value, written.unit


def near_boundary(rng: random.Random, meaning: object) -> object:
    """The same money in another currency, moved to just around the rounding allowance."""
    monthly, currency, period = meaning  # type: ignore[misc]
    other = rng.choice([code for code in CURRENCIES if code != currency])
    allowance = Fraction(2, 100) if "INR" in (currency, other) else Fraction(5, 1000)
    moved = monthly * Fraction(FX_RATES[other]) / Fraction(FX_RATES[currency])
    moved *= 1 + rng.choice((1, -1)) * allowance * Fraction(rng.choice((0, 50, 98, 99, 101, 102, 150)), 100)
    return Fraction(round(moved * 100), 100), other, period


def pair(rng: random.Random) -> tuple[Paper, Paper]:
    """Two papers. The second often repeats the first, so that "same" is common too."""
    currency = rng.choice(CURRENCIES)
    first = {name: term(rng, name, currency) for name in FACT_NAMES}
    second: Paper = {}
    for name in FACT_NAMES:
        chance = rng.random()
        if chance < 0.4 and first[name].state == "read":
            second[name] = write(rng, name, first[name].meaning)
        elif chance < 0.55 and name in ("basic_pay", "total_pay") and first[name].state == "read":
            second[name] = write(rng, name, near_boundary(rng, first[name].meaning))
        else:
            second[name] = term(rng, name, currency)
    return first, second


# The engine's side of it.

def reading(rng: random.Random, paper: Paper) -> DocumentReading:
    facts: list[Fact] = []
    for name in FACT_NAMES:
        written = paper[name]
        status = {"read": "read", UNQUOTED: "read", TWICE: "read"}.get(written.state, written.state)
        fact: Fact = {
            "fact": name, "status": status, "value": written.value, "unit": written.unit,  # type: ignore[typeddict-item]
            "source_text": None if written.state in (ABSENT, UNCLEAR, UNQUOTED) else f"Invented clause on {name}",
            "page": 1, "reading_a": written.value, "reading_b": written.value,  # type: ignore[typeddict-item]
        }
        facts.append(fact)
        if written.state == TWICE:
            facts.append(dict(fact))  # type: ignore[arg-type]
    rng.shuffle(facts)
    return {
        "language_hint": "en", "page_count": 1, "model_a": "generated:a", "model_b": "generated:b",
        "quality": {"needs_retake": False, "page_count": 1, "issues": []}, "facts": facts, "notes": [],
    }


def verdicts(rows: list) -> dict[str, str]:
    return {row["fact"]: row.get("change_direction") or row["status"] for row in rows}


# The expected side, from the meanings alone.

def _state(written: Term) -> str:
    return UNCLEAR if written.state in (UNCLEAR, UNQUOTED, TWICE) else written.state


def _sign(promise: object, contract: object, *, more_is: str) -> str:
    if promise == contract:
        return SAME
    other = BETTER if more_is == WORSE else WORSE
    return more_is if contract > promise else other  # type: ignore[operator]


def _money_answers(promise: tuple, contract: tuple) -> set[str]:
    """The honest answers for two amounts. Two answers only at the edge of the rounding allowance:
    whether it is a share of the promise or of the smaller amount is an open question on #109.
    """
    (a, cur_a, per_a), (b, cur_b, per_b) = promise, contract
    if per_a not in ("month", "year") or per_b not in ("month", "year"):
        return {UNVERIFIED}
    open_edge = False
    if cur_a != cur_b:
        a = a / Fraction(FX_RATES[cur_a])
        b = b / Fraction(FX_RATES[cur_b])
        allowance = None
        if {cur_a, cur_b} <= GULF_REFERENCE_CURRENCIES:
            allowance = Fraction(5, 1000)
        elif "INR" in (cur_a, cur_b):
            allowance = Fraction(2, 100)
        if allowance is not None and min(a, b) > 0:
            if abs(b - a) < allowance * min(a, b):
                return {SAME}
            open_edge = abs(b - a) <= allowance * max(a, b)
    truth = _sign(a, b, more_is=BETTER)
    return {truth, SAME} if open_edge else {truth}


def _benefits(written: Term) -> frozenset[str]:
    if _state(written) == "read" and written.meaning[0] == "kind":  # type: ignore[index]
        return written.meaning[1]  # type: ignore[index]
    return frozenset()


def _total_of(paper: Paper) -> tuple[str, tuple | None]:
    """The total a paper states or settles: ("read", money), ("not_stated", None) or unclear."""
    stated = paper["total_pay"]
    if _state(stated) == "read":
        return "read", stated.meaning  # type: ignore[return-value]
    if _state(stated) == UNCLEAR:
        return UNCLEAR, None
    basic, allowance = paper["basic_pay"], paper["allowances"]
    states = (_state(basic), _state(allowance))
    if UNCLEAR in states:
        return UNCLEAR, None
    if ABSENT in states:
        return ABSENT, None
    monthly, currency, period = basic.meaning  # type: ignore[misc]
    if period not in ("month", "year"):
        return UNCLEAR, None
    kind, detail = allowance.meaning  # type: ignore[misc]
    if kind == "cash":
        if detail[1:] != (currency, period):
            return UNCLEAR, None  # two figures that the engine does not add
        monthly += detail[0]
    return "read", (monthly, currency, period)


def expected(name: str, promise: Paper, contract: Paper) -> set[str]:
    """Every answer that would be honest for this row."""
    if name == "total_pay":
        (state_a, a), (state_b, b) = _total_of(promise), _total_of(contract)
    else:
        state_a, state_b = _state(promise[name]), _state(contract[name])
        a, b = promise[name].meaning, contract[name].meaning
    if UNCLEAR in (state_a, state_b):
        return {UNVERIFIED}
    if ABSENT in (state_a, state_b):
        return {MISSING}

    if name == "basic_pay":
        return _money_answers(a, b)  # type: ignore[arg-type]
    if name == "total_pay":
        honest: set[str] = set()
        for truth in _money_answers(a, b):  # type: ignore[arg-type]
            honest |= _expected_total(truth, promise["allowances"], contract["allowances"])
        return honest
    if name == "allowances":
        return _expected_allowances(a, b)  # type: ignore[arg-type]
    if name == "daily_hours":
        return _expected_hours(a, b, promise["days_off"], contract["days_off"])  # type: ignore[arg-type]
    if name == "days_off":
        return {_sign(a, b, more_is=BETTER)}
    if name == "job_title":
        return {SAME if a == b else UNDETERMINED}
    if name == "contract_length_months":
        return {SAME if a == b else WORSE if b > a else UNDETERMINED}  # type: ignore[operator]
    if name == "probation_days":
        if a[0] != b[0]:  # type: ignore[index]
            return {UNVERIFIED}
        return {_sign(a[1], b[1], more_is=WORSE)}  # type: ignore[index]
    if name == "recruitment_fees_paid_by":
        if a == b:
            return {SAME}
        if BURDEN[a] == BURDEN[b]:  # type: ignore[index]
            return {UNDETERMINED}
        return {_sign(BURDEN[a], BURDEN[b], more_is=WORSE)}  # type: ignore[index]
    return {_sign(int(a), int(b), more_is=WORSE)}  # type: ignore[call-overload]


def _expected_total(truth: str, allowance_a: Term, allowance_b: Term) -> set[str]:
    """Product rule 6: cash or one benefit swapped for another is never better or worse."""
    before, after = _benefits(allowance_a), _benefits(allowance_b)
    lost, gained = before - after, after - before
    if truth in (SAME, UNVERIFIED) or not (lost or gained):
        return {truth}
    if lost:
        # Less money and nothing new is still a proven loss.
        return {WORSE} if truth == WORSE and not gained else {UNDETERMINED}
    cash = _state(allowance_a) == "read" and allowance_a.meaning[0] == "cash"  # type: ignore[index]
    if not cash:
        return {truth}  # a benefit added to a promise that gave no cash for it
    period = allowance_a.meaning[1][2]  # type: ignore[index]
    return {UNDETERMINED} if period in ("month", "year") else {truth, UNDETERMINED}


def _expected_allowances(a: tuple, b: tuple) -> set[str]:
    kinds = (a[0], b[0])
    if kinds == ("cash", "cash"):
        return _money_answers(a[1], b[1])
    if kinds == ("kind", "kind"):
        return {SAME if a[1] == b[1] else UNDETERMINED}
    if kinds == ("none", "none"):
        return {SAME, UNVERIFIED}
    if "cash" in kinds:
        cash = a[1] if a[0] == "cash" else b[1]
        if cash[2] not in ("month", "year"):
            return {UNVERIFIED}
        if "kind" in kinds:
            return {UNDETERMINED}
        return {UNVERIFIED, BETTER if a[0] == "none" else WORSE}
    return {UNVERIFIED, UNDETERMINED, BETTER if a[0] == "none" else WORSE}


def _expected_hours(a: tuple, b: tuple, off_a: Term, off_b: Term) -> set[str]:
    (hours_a, per_a), (hours_b, per_b) = a, b
    days_a = off_a.meaning if _state(off_a) == "read" else None
    days_b = off_b.meaning if _state(off_b) == "read" else None

    def week(hours: int, period: str, off: object) -> int | None:
        if period == "week":
            return hours
        return None if off is None else hours * (7 - off)  # type: ignore[operator]

    week_a, week_b = week(hours_a, per_a, days_a), week(hours_b, per_b, days_b)
    if per_a == per_b == "week":
        return {_sign(hours_a, hours_b, more_is=WORSE)}
    if per_a == per_b == "day":
        answers = {_sign(hours_a, hours_b, more_is=WORSE)}
        # Longer days in a shorter week, or the reverse, may be left open.
        if week_a is not None and week_b is not None and (hours_b - hours_a) * (week_b - week_a) < 0:
            answers.add(UNDETERMINED)
        return answers
    # One paper counts by the day and the other by the week.
    daily_off = days_a if per_a == "day" else days_b
    weekly_off = days_b if per_a == "day" else days_a
    if daily_off is not None:
        truth = _sign(week_a, week_b, more_is=WORSE)
        answers = {truth}
        if weekly_off is not None:
            day_a, day_b = Fraction(week_a, 7 - days_a), Fraction(week_b, 7 - days_b)  # type: ignore[arg-type,operator]
            if (day_b - day_a) * (week_b - week_a) < 0:  # type: ignore[operator]
                answers.add(UNDETERMINED)
        return answers
    daily, weekly = (hours_a, hours_b) if per_a == "day" else (hours_b, hours_a)
    answers = {UNVERIFIED, UNDETERMINED}
    if weekly_off is not None and Fraction(weekly, 7 - weekly_off) == daily:  # type: ignore[operator]
        answers.add(SAME)
    if per_a == "day" and weekly > 7 * daily:
        answers.add(WORSE)  # more than seven of the promised days
    return answers


# The rules.

def _may_be_one_sided(name: str, forward: str, back: str, promise: Paper, contract: Paper) -> bool:
    """Where the two directions may differ by more than better against worse. Listed on #109."""
    answers = {forward, back}
    money = name in ("basic_pay", "allowances", "total_pay")
    if money and SAME in answers and SAME in expected(name, promise, contract) & expected(name, contract, promise):
        if len(expected(name, promise, contract)) > 1:  # the edge of the rounding allowance
            return True
    if not (answers & {UNDETERMINED, UNVERIFIED} and answers & {WORSE, BETTER}):
        return False
    if name == "contract_length_months":
        return answers == {WORSE, UNDETERMINED}  # a shorter contract is left open
    if name == "total_pay":
        return _benefits(promise["allowances"]) != _benefits(contract["allowances"])
    if name == "daily_hours":  # days against weeks, or longer days in a shorter week
        return expected(name, promise, contract) != {forward} or expected(name, contract, promise) != {back}
    return False


def check(seed: int) -> list[str]:
    """Every rule on one generated pair. An empty list means they all held."""
    rng = random.Random(seed)
    promise, contract = pair(rng)
    first, second = reading(rng, promise), reading(rng, contract)
    rows = compare(first, second)
    found = verdicts(rows)
    faults: list[str] = []

    if [row["fact"] for row in rows] != list(FACT_NAMES):
        faults.append("rows: not the eleven terms in their order")
    for name in FACT_NAMES:
        allowed = expected(name, promise, contract)
        if found[name] not in allowed:
            faults.append(f"{name}: said {found[name]}, honest answers are {sorted(allowed)}")

    shuffled = compare(reading(rng, promise), reading(rng, contract))
    if verdicts(shuffled) != found:
        faults.append("order: the order of the facts changed the answer")

    back = verdicts(compare(second, first))
    for name in FACT_NAMES:
        if back[name] != MIRROR[found[name]] and not _may_be_one_sided(name, found[name], back[name], promise, contract):
            faults.append(f"{name}: {found[name]} one way and {back[name]} the other way")

    for paper in (first, second):
        itself = compare(paper, paper)
        changed = [row["fact"] for row in itself if row["status"] == "changed"]
        if changed or warning_signs(itself):
            faults.append(f"itself: a paper against itself differs ({changed or 'warning'})")

    name = rng.choice(FACT_NAMES)
    edited = {**contract, name: term(rng, name, rng.choice(CURRENCIES))}
    after = verdicts(compare(first, reading(rng, edited)))
    built_on = {name, *{"basic_pay": ("total_pay",), "allowances": ("total_pay",),
                        "days_off": ("daily_hours",)}.get(name, ())}
    moved = sorted(other for other in FACT_NAMES if other not in built_on and after[other] != found[other])
    if moved:
        faults.append(f"locality: changing {name} also changed {moved}")

    by_name = {row["fact"]: row for row in rows}
    warned = {warning["fact"] for warning in warning_signs(rows)}
    for fact in FACT_NAMES:
        worse = found[fact] == WORSE or (fact == "job_title" and by_name[fact]["status"] == "changed")
        risk = fact in ("passport_kept_by_employer", "recruitment_fees_paid_by")
        if worse and fact not in warned:
            faults.append(f"{fact}: worse with no warning")
        if fact in warned and not worse and not (risk and found[fact] in (MISSING, UNVERIFIED)):
            faults.append(f"{fact}: a warning on a term that is {found[fact]}")

    faults.extend(check_fee(rng))
    return faults


def _fee(amount: int | None, currency: str | None, status: str = "read") -> RecruiterFact:
    return {
        "fact": "recruitment_fee_amount", "status": status, "value": amount,  # type: ignore[typeddict-item]
        "unit": currency, "source_text": "Invented fee clause" if status == "read" else None, "page": 1,
        "reading_a": amount, "reading_b": amount,
    }


def check_fee(rng: random.Random) -> list[str]:
    """The agent's fee: an exact amount on each side."""
    currency = rng.choice(CURRENCIES)
    a = (Fraction(rng.choice((0, 500, 1000, 3670, 45000))), currency, "month")
    if rng.random() < 0.5 and a[0]:
        b = near_boundary(rng, a)
    else:
        b = (Fraction(rng.choice((0, 500, 1000, 3670, 45000))), rng.choice(CURRENCIES), "month")

    def fact(money: tuple) -> RecruiterFact:
        value = money[0]
        return _fee(int(value) if value.denominator == 1 else float(value), money[1])

    forward = compare_fee_facts(fact(a), fact(b))
    said = forward.get("change_direction") or forward["status"]
    answers = {SAME} if a[0] == b[0] == 0 else _money_answers(a, b)
    honest = {{BETTER: WORSE, WORSE: BETTER}.get(one, one) for one in answers}  # a higher fee is worse
    faults = [] if said in honest else [f"fee {a[0]} {a[1]} to {b[0]} {b[1]}: said {said}, honest {sorted(honest)}"]
    reverse = compare_fee_facts(fact(b), fact(a))
    other = reverse.get("change_direction") or reverse["status"]
    if other != MIRROR[said] and not (len(honest) > 1 and SAME in (said, other)):
        faults.append(f"fee {a[0]} {a[1]} to {b[0]} {b[1]}: {said} one way and {other} the other way")
    return faults


def run(pairs: int, seed: int) -> dict[str, list[int]]:
    """Each kind of fault found, with the seeds that show it."""
    found: dict[str, list[int]] = {}
    for number in range(seed, seed + pairs):
        for fault in check(number):
            found.setdefault(fault, []).append(number)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine.generated_pairs", description=__doc__.splitlines()[0])
    parser.add_argument("--pairs", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=1, help="the first of the seeds used")
    args = parser.parse_args(argv)
    found = run(args.pairs, args.seed)
    for fault, seeds in sorted(found.items(), key=lambda item: -len(item[1]))[:60]:
        print(f"{len(seeds):>7}  seed {seeds[0]}: {fault}")
    print(f"{args.pairs} pairs from seed {args.seed}: {len(found)} kinds of fault")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
