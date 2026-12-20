"""Separate scorer for the 3 optional recruiter facts (issues #42, #44).

Never mixes the 3 new recruiter facts with the existing 11 core facts.
Scores both contract recruiter cases (cases.json) and promise fee cases (promise_cases.json).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys
from typing import Any

from reader.adapters import parse_model_json_response
from reader.schema import RECRUITER_FACT_NAMES
from reader.verifier import verify_dual_readings

DEFAULT_RECRUITER_CASES = Path(__file__).resolve().parent / "recruiter" / "cases.json"
DEFAULT_PROMISE_RECRUITER_CASES = Path(__file__).resolve().parent / "recruiter" / "promise_cases.json"


@dataclass
class RecruiterFactStats:
    total: int = 0
    exact_match: int = 0
    wrong_without_warning: int = 0
    cannot_verify_expected: int = 0
    cannot_verify_actual: int = 0
    failures: list[str] = field(default_factory=list)


def _record_fact(
    case_id: str,
    fact_name: str,
    exp: dict[str, Any],
    act: Any,
    f_stats: RecruiterFactStats,
    total_stats: RecruiterFactStats,
) -> None:
    for s in (f_stats, total_stats):
        s.total += 1
        if exp["status"] == "cannot_verify":
            s.cannot_verify_expected += 1
        if act.status == "cannot_verify":
            s.cannot_verify_actual += 1

    matched = (
        act.status == exp["status"]
        and act.value == exp["value"]
        and (act.unit == exp["unit"] if exp["status"] == "read" else True)
    )
    if matched:
        f_stats.exact_match += 1
        total_stats.exact_match += 1
    else:
        msg = (
            f"{case_id}.{fact_name}: expected=({exp['status']}, {exp['value']!r}, {exp['unit']!r}) "
            f"got=({act.status}, {act.value!r}, {act.unit!r})"
        )
        f_stats.failures.append(msg)
        total_stats.failures.append(msg)
        if act.status == "read":
            f_stats.wrong_without_warning += 1
            total_stats.wrong_without_warning += 1


def evaluate_recruiter_testset(
    cases_path: Path = DEFAULT_RECRUITER_CASES,
) -> tuple[dict[str, RecruiterFactStats], RecruiterFactStats, int]:
    """Run dual-reading verification on the invented contract recruiter cases."""
    payload: dict[str, Any] = json.loads(cases_path.read_text(encoding="utf-8"))
    if payload.get("invented") is not True:
        raise ValueError(f"{cases_path} must be marked invented=true")

    cases = payload["cases"]
    by_fact = {name: RecruiterFactStats() for name in RECRUITER_FACT_NAMES}
    total_stats = RecruiterFactStats()

    for case in cases:
        case_id = case["id"]
        reading_a = parse_model_json_response(json.dumps({"facts": case["reading_a"]}))
        reading_b = parse_model_json_response(json.dumps({"facts": case["reading_b"]}))
        verified = verify_dual_readings(
            reading_a,
            reading_b,
            include_recruiter_facts=True,
        )
        verified_map = {item.fact: item for item in verified}

        for fact_name in RECRUITER_FACT_NAMES:
            _record_fact(
                case_id,
                fact_name,
                case["expected"][fact_name],
                verified_map[fact_name],
                by_fact[fact_name],
                total_stats,
            )

    return by_fact, total_stats, len(cases)


def evaluate_promise_recruiter_testset(
    cases_path: Path = DEFAULT_PROMISE_RECRUITER_CASES,
) -> tuple[dict[str, RecruiterFactStats], RecruiterFactStats, int]:
    """Run dual-reading verification (promise_mode=True) on the invented promise fee cases."""
    payload: dict[str, Any] = json.loads(cases_path.read_text(encoding="utf-8"))
    if payload.get("invented") is not True:
        raise ValueError(f"{cases_path} must be marked invented=true")

    base_dir = cases_path.parent
    cases = payload["cases"]
    by_fact = {"recruitment_fee_amount": RecruiterFactStats()}
    total_stats = RecruiterFactStats()

    for case in cases:
        case_id = case["id"]
        if case.get("kind") == "screenshot":
            img_path = base_dir / case["screenshot"]
            if not img_path.exists():
                raise FileNotFoundError(f"Missing screenshot fixture for {case_id}: {img_path}")
            source_corpus: str | None = None
        else:
            source_corpus = case["promise_text"]

        reading_a = parse_model_json_response(json.dumps({"facts": case["reading_a"]}))
        reading_b = parse_model_json_response(json.dumps({"facts": case["reading_b"]}))
        verified = verify_dual_readings(
            reading_a,
            reading_b,
            promise_mode=True,
            source_text_corpus=source_corpus,
            include_recruiter_facts=True,
        )
        verified_map = {item.fact: item for item in verified}

        for fact_name, exp in case["expected"].items():
            f_stats = by_fact.setdefault(fact_name, RecruiterFactStats())
            _record_fact(
                case_id,
                fact_name,
                exp,
                verified_map[fact_name],
                f_stats,
                total_stats,
            )

    return by_fact, total_stats, len(cases)


def print_recruiter_report(
    by_fact: dict[str, RecruiterFactStats],
    total: RecruiterFactStats,
    case_count: int,
    *,
    title: str = "SafeCorridor Recruiter Facts Score",
) -> bool:
    """Print per-fact and overall report for the optional recruiter facts."""
    print(f"=== {title} ({case_count} INVENTED cases, OFFLINE FIXTURES) ===")
    for fact_name, s in by_fact.items():
        pct = (100.0 * s.exact_match / s.total) if s.total else 0.0
        print(
            f"  {fact_name:26s}: {s.exact_match}/{s.total} ({pct:5.1f}%) "
            f"| wrong_no_warn={s.wrong_without_warning} "
            f"| cannot_verify={s.cannot_verify_actual} (exp {s.cannot_verify_expected})"
        )
    pct_all = (100.0 * total.exact_match / total.total) if total.total else 0.0
    print(
        f"  {'TOTAL':26s}: {total.exact_match}/{total.total} ({pct_all:5.1f}%) "
        f"| wrong_no_warn={total.wrong_without_warning} "
        f"| cannot_verify={total.cannot_verify_actual} (exp {total.cannot_verify_expected})"
    )
    if total.failures:
        print("Failures:")
        for line in total.failures:
            print(f"  - {line}")
    return total.wrong_without_warning == 0 and not total.failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Score the 3 optional recruiter facts separately.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_RECRUITER_CASES)
    parser.add_argument("--promise-cases", type=Path, default=DEFAULT_PROMISE_RECRUITER_CASES)
    args = parser.parse_args()

    by_fact, total, case_count = evaluate_recruiter_testset(args.cases)
    ok_contract = print_recruiter_report(
        by_fact,
        total,
        case_count,
        title="SafeCorridor Recruiter Facts Score (Contracts)",
    )
    p_by_fact, p_total, p_case_count = evaluate_promise_recruiter_testset(args.promise_cases)
    ok_promise = print_recruiter_report(
        p_by_fact,
        p_total,
        p_case_count,
        title="SafeCorridor Recruiter Fee Score (Promises)",
    )
    return 0 if (ok_contract and ok_promise) else 1


if __name__ == "__main__":
    sys.exit(main())
