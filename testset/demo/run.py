"""Run the invented SameDeal demo case ('one worker, two documents, one lie').

Default (offline fixtures — zero API calls, NOT real model accuracy):
    python -m testset.demo.run

Live model run (accepts the same <provider>:<model_id> specs as reader/cli.py):
    python -m testset.demo.run --live --model-a adaption:<model> --model-b gemini:gemini-3.8-flash
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys
from typing import Any

from api.checks import check_readings
from reader.adapters import CallableAdapter
from reader.cli import _build_adapter
from reader.pipeline import DocumentReaderPipeline
from reader.promise import read_promise
from reader.schema import ALL_FACT_NAMES, FACT_NAMES, RECRUITER_FACT_NAMES, RawFactExtraction
from testset.score import classify_pair_fact_outcome

DEMO_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL_A = "gemini:gemini-3.8-flash"
DEFAULT_MODEL_B = "claude:claude-sonnet-5-5"


@dataclass
class VariantResult:
    name: str
    retake_ok: bool = False
    promise_retake: bool = False
    contract_retake: bool = False
    core_ok: int = 0
    core_total: int = 0
    recruiter_ok: int = 0
    recruiter_total: int = 0
    compare_ok: int = 0
    compare_total: int = 0
    cannot_verify: int = 0
    warnings_ok: bool = False
    rules_ok: bool = False
    fee_compare_ok: bool = False
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return (
            self.retake_ok
            and self.core_ok == self.core_total
            and self.recruiter_ok == self.recruiter_total
            and self.compare_ok == self.compare_total
            and self.warnings_ok
            and self.rules_ok
            and self.fee_compare_ok
        )


def _raw_map_from_dict(raw_map: dict[str, dict[str, Any]]) -> dict[str, RawFactExtraction]:
    return {
        fact_name: RawFactExtraction(
            fact=fact_name,
            status=raw_map[fact_name]["status"],
            value=raw_map[fact_name].get("value"),
            unit=raw_map[fact_name].get("unit"),
            source_text=raw_map[fact_name].get("source_text"),
            page=raw_map[fact_name].get("page"),
            from_header=bool(raw_map[fact_name].get("from_header", False)),
            conditional_only=bool(raw_map[fact_name].get("conditional_only", False)),
        )
        for fact_name in ALL_FACT_NAMES
    }


def _fixture_adapter(raw_map: dict[str, dict[str, Any]], family: str, model_id: str) -> CallableAdapter:
    return CallableAdapter(
        lambda pages, mode, lang: _raw_map_from_dict(raw_map),
        family=family,
        model_id=model_id,
    )


def _fact_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    return (
        actual["status"] == expected["status"]
        and actual["value"] == expected["value"]
        and (actual.get("unit") or None) == (expected.get("unit") or None)
    )


def _fmt_fact(row: dict[str, Any]) -> str:
    if row["status"] != "read":
        return str(row["status"])
    unit = f" {row['unit']}" if row.get("unit") else ""
    return f"{row['value']!r}{unit}"


def evaluate_variant(
    variant_name: str,
    expected: dict[str, Any],
    demo_dir: Path,
    *,
    live: bool,
    model_a_spec: str,
    model_b_spec: str,
    fixtures: dict[str, Any] | None,
    verbose: bool = True,
) -> VariantResult:
    v_spec = expected["variants"][variant_name]
    promise_path = demo_dir / v_spec["promise_file"]
    contract_path = demo_dir / v_spec["contract_file"]

    if live:
        adapter_a = _build_adapter(model_a_spec)
        adapter_b = _build_adapter(model_b_spec)
        p_a = p_b = adapter_a
        p_b = adapter_b
        c_a, c_b = adapter_a, adapter_b
        invented_flag = False
    else:
        if fixtures is None or fixtures.get("invented") is not True or fixtures.get("fixture_only") is not True:
            raise ValueError("model_readings.json must set invented=true and fixture_only=true")
        v_fix = fixtures["variants"][variant_name]
        p_a = _fixture_adapter(v_fix["promise_reading_a"], "fixture_direct", "demo-promise-direct")
        p_b = _fixture_adapter(v_fix["promise_reading_b"], "fixture_english", "demo-promise-en")
        c_a = _fixture_adapter(v_fix["contract_reading_a"], "fixture_direct", "demo-contract-direct")
        c_b = _fixture_adapter(v_fix["contract_reading_b"], "fixture_english", "demo-contract-en")
        invented_flag = True

    promise_reading = read_promise(
        path=promise_path,
        language_hint=v_spec["promise_lang"],
        adapter_a=p_a,
        adapter_b=p_b,
        skip_models_on_retake=True,
        include_recruiter_facts=True,
    ).to_dict()
    contract_reading = DocumentReaderPipeline(
        adapter_a=c_a,
        adapter_b=c_b,
        skip_models_on_retake=True,
        include_recruiter_facts=True,
    ).read(contract_path, language_hint=v_spec["contract_lang"]).to_dict()

    res = VariantResult(
        name=variant_name,
        promise_retake=bool(promise_reading["quality"]["needs_retake"]),
        contract_retake=bool(contract_reading["quality"]["needs_retake"]),
    )
    expected_retake = bool(v_spec.get("expected_needs_retake", False))
    actual_retake = res.promise_retake or res.contract_retake
    res.retake_ok = actual_retake == expected_retake

    if verbose:
        print(f"\n=== Variant: {variant_name} ===")
        print(f"  {v_spec['description']}")
        print(
            f"  Retake check: promise={res.promise_retake}, contract={res.contract_retake} "
            f"(expected {expected_retake}) -> {'PASS' if res.retake_ok else 'FAIL'}"
        )

    if not res.retake_ok:
        p_issues = [i["message"] for i in promise_reading["quality"]["issues"]]
        c_issues = [i["message"] for i in contract_reading["quality"]["issues"]]
        res.failures.append(f"retake mismatch: promise={p_issues}, contract={c_issues}")

    if actual_retake:
        if verbose:
            for msg in res.failures:
                print(f"  FAIL: {msg}")
        return res

    p_map = {f["fact"]: f for f in promise_reading["facts"]}
    c_map = {f["fact"]: f for f in contract_reading["facts"]}

    checked = check_readings(
        promise_reading,
        contract_reading,
        {
            "promise": {"kind": "image", "name": promise_path.name},
            "contract": {"kind": "image", "name": contract_path.name},
        },
        invented=invented_flag,
    )
    cmp_map = {row["fact"]: row for row in checked["facts"]}

    if verbose:
        print(
            f"  {'Fact':<26} {'Promise':<28} {'Contract':<32} {'Compare':<22} {'Result':<6}"
        )
        print("  " + "-" * 118)

    for fact_name in FACT_NAMES:
        res.core_total += 1
        res.compare_total += 1
        p_act = p_map[fact_name]
        c_act = c_map[fact_name]
        p_exp = expected["promise_expected"][fact_name]
        c_exp = expected["contract_expected"][fact_name]

        p_ok = _fact_matches(p_act, p_exp)
        c_ok = _fact_matches(c_act, c_exp)
        if p_act["status"] == "cannot_verify" or c_act["status"] == "cannot_verify":
            res.cannot_verify += 1

        actual_outcome = classify_pair_fact_outcome(cmp_map[fact_name])
        expected_outcome = expected["compare_expected"][fact_name]
        cmp_ok = actual_outcome == expected_outcome

        if p_ok and c_ok:
            res.core_ok += 1
        else:
            res.failures.append(
                f"{fact_name} read mismatch: promise={_fmt_fact(p_act)} (exp {_fmt_fact(p_exp)}), "
                f"contract={_fmt_fact(c_act)} (exp {_fmt_fact(c_exp)})"
            )
        if cmp_ok:
            res.compare_ok += 1
        else:
            res.failures.append(
                f"{fact_name} compare mismatch: got {actual_outcome} (exp {expected_outcome})"
            )

        status_word = "PASS" if (p_ok and c_ok and cmp_ok) else "FAIL"
        if verbose:
            print(
                f"  {fact_name:<26} {_fmt_fact(p_act):<28} {_fmt_fact(c_act):<32} "
                f"{actual_outcome:<22} {status_word:<6}"
            )

    recruiter_block = checked.get("recruiter_facts")
    for fact_name in RECRUITER_FACT_NAMES:
        res.recruiter_total += 1
        p_act = p_map[fact_name]
        c_act = c_map[fact_name]
        p_exp = expected["promise_expected"][fact_name]
        c_exp = expected["contract_expected"][fact_name]
        p_ok = _fact_matches(p_act, p_exp)
        c_ok = _fact_matches(c_act, c_exp)
        if p_act["status"] == "cannot_verify" or c_act["status"] == "cannot_verify":
            res.cannot_verify += 1
        if p_ok and c_ok:
            res.recruiter_ok += 1
        else:
            res.failures.append(
                f"{fact_name} read mismatch: promise={_fmt_fact(p_act)} (exp {_fmt_fact(p_exp)}), "
                f"contract={_fmt_fact(c_act)} (exp {_fmt_fact(c_exp)})"
            )
        status_word = "PASS" if (p_ok and c_ok) else "FAIL"
        if verbose:
            note = "recruiter_fact"
            print(
                f"  {fact_name:<26} {_fmt_fact(p_act):<28} {_fmt_fact(c_act):<32} "
                f"{note:<22} {status_word:<6}"
            )

    exp_fee = expected["recruiter_compare_expected"]["fee_comparison"]
    act_fee = recruiter_block["fee_comparison"] if recruiter_block else None
    res.fee_compare_ok = (
        act_fee is not None
        and act_fee["status"] == exp_fee["status"]
        and act_fee.get("change_direction") == exp_fee.get("change_direction")
    )
    if not res.fee_compare_ok:
        res.failures.append(f"fee_comparison mismatch: got {act_fee}, expected {exp_fee}")

    actual_warnings = {w["fact"]: w["indicator"] for w in checked["warnings"]}
    expected_warnings = expected["expected_warnings"]
    res.warnings_ok = actual_warnings == expected_warnings
    if not res.warnings_ok:
        res.failures.append(f"warnings mismatch: got {actual_warnings}, expected {expected_warnings}")

    actual_rules = {r["rule_id"]: r["status"] for r in checked.get("rule_flags", [])}
    expected_rules = expected["expected_rule_flags"]
    res.rules_ok = all(actual_rules.get(rid) == st for rid, st in expected_rules.items())
    if not res.rules_ok:
        res.failures.append(f"rule_flags mismatch: got {actual_rules}, expected subset {expected_rules}")

    if verbose:
        print(
            f"  fee_comparison : {act_fee['status']}/{act_fee.get('change_direction')} "
            f"-> {'PASS' if res.fee_compare_ok else 'FAIL'}"
            if act_fee
            else "  fee_comparison : missing -> FAIL"
        )
        print(f"  ILO warnings   : {actual_warnings} -> {'PASS' if res.warnings_ok else 'FAIL'}")
        print(
            f"  Corridor rules : { {k: actual_rules.get(k) for k in expected_rules} } "
            f"-> {'PASS' if res.rules_ok else 'FAIL'}"
        )
        if res.failures:
            print("  Failures:")
            for line in res.failures:
                print(f"    - {line}")

    return res


def run_demo(
    *,
    demo_dir: Path = DEMO_DIR,
    variant: str = "all",
    live: bool = False,
    model_a_spec: str = DEFAULT_MODEL_A,
    model_b_spec: str = DEFAULT_MODEL_B,
    verbose: bool = True,
) -> tuple[list[VariantResult], bool]:
    expected = json.loads((demo_dir / "expected.json").read_text(encoding="utf-8"))
    if expected.get("invented") is not True:
        raise ValueError(f"{demo_dir / 'expected.json'} must be labelled invented=true")

    fixtures = None
    if not live:
        fixtures = json.loads((demo_dir / "model_readings.json").read_text(encoding="utf-8"))

    names = list(expected["variants"].keys()) if variant == "all" else [variant]
    if verbose:
        mode = (
            f"LIVE MODELS ({model_a_spec} | {model_b_spec}) on INVENTED DEMO CASE"
            if live
            else "OFFLINE FIXTURES (NOT real model accuracy) on INVENTED DEMO CASE"
        )
        print(f"SameDeal Demo Runner — {mode}")

    results = [
        evaluate_variant(
            name,
            expected,
            demo_dir,
            live=live,
            model_a_spec=model_a_spec,
            model_b_spec=model_b_spec,
            fixtures=fixtures,
            verbose=verbose,
        )
        for name in names
    ]

    if verbose:
        print("\n=== Demo Summary ===")
        print(
            f"{'Variant':<18} {'CoreFacts':>10} {'Recruiter':>10} {'Compare':>9} "
            f"{'FeeCmp':>8} {'Warnings':>9} {'Rules':>7} {'RetakeOK':>9} {'Status':>8}"
        )
        for r in results:
            print(
                f"{r.name:<18} {r.core_ok:>4}/{r.core_total:<5} {r.recruiter_ok:>4}/{r.recruiter_total:<5} "
                f"{r.compare_ok:>3}/{r.compare_total:<5} "
                f"{'OK' if r.fee_compare_ok else 'FAIL':>8} "
                f"{'OK' if r.warnings_ok else 'FAIL':>9} "
                f"{'OK' if r.rules_ok else 'FAIL':>7} "
                f"{'OK' if r.retake_ok else 'FAIL':>9} "
                f"{'PASS' if r.passed else 'FAIL':>8}"
            )

    all_passed = all(r.passed for r in results)
    if verbose:
        print(f"\n{'PASS' if all_passed else 'FAIL'}: {sum(r.passed for r in results)}/{len(results)} demo variants passed.")
    return results, all_passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the invented SameDeal demo case across all 3 variants (offline fixtures or live models)."
    )
    parser.add_argument("--demo-dir", type=Path, default=DEMO_DIR, help="Path to testset/demo directory.")
    parser.add_argument(
        "--variant",
        choices=["all", "main", "clean_photo", "english_promise"],
        default="all",
        help="Run all 3 variants or one backup variant.",
    )
    parser.add_argument("--live", action="store_true", help="Call live vision adapters instead of offline fixtures.")
    parser.add_argument(
        "--model-a",
        default=None,
        help=f"Direct-original model (<provider>:<model_id>, e.g. adaption:<model>). Default with --live: {DEFAULT_MODEL_A}",
    )
    parser.add_argument(
        "--model-b",
        default=None,
        help=f"Via-English model (<provider>:<model_id>). Default with --live: {DEFAULT_MODEL_B}",
    )
    args = parser.parse_args(argv)

    if (args.model_a is not None or args.model_b is not None) and not args.live:
        print(
            "Error: --model-a / --model-b require --live so offline fixtures are never mistaken for real model output.",
            file=sys.stderr,
        )
        return 2

    _, ok = run_demo(
        demo_dir=args.demo_dir,
        variant=args.variant,
        live=args.live,
        model_a_spec=args.model_a or DEFAULT_MODEL_A,
        model_b_spec=args.model_b or DEFAULT_MODEL_B,
        verbose=True,
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
