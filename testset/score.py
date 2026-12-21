"""Evaluation command for SameDeal contracts, promises, and paired end-to-end checks."""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import sys
from threading import Thread
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.check_server import DEFAULT_ORIGIN, CheckServer
from api.reading_service import CheckReaders
from reader.adapters import CallableAdapter
from reader.cli import _build_adapter
from reader.pipeline import DocumentReaderPipeline
from reader.preprocess import load_document_pages
from reader.promise import read_promise
from reader.schema import FACT_NAMES, RawFactExtraction
from testset.generator import CASES_DIR
from testset.hard_record import DEFAULT_HARD_OUT_DIR, record_hard_slot
from testset.hard_score import (
    HARD_DIR,
    evaluate_hard_live_pair,
    evaluate_hard_testset,
    print_hard_live_report,
    print_hard_report,
)
from testset.pair_generator import PAIRS_DIR
from testset.photo_generator import PHOTOS_DIR
from testset.promise_generator import PROMISES_DIR


@dataclass
class SplitStats:
    cases: int = 0
    facts: int = 0
    correct: int = 0
    cannot_verify: int = 0
    wrong_without_warning: int = 0
    retake_correct: int = 0
    lies_total: int = 0
    lies_caught: int = 0
    false_warnings: int = 0

    def pct(self, count: int) -> float:
        return (100.0 * count / self.facts) if self.facts else 0.0


def _raw_map_from_dict(raw_map: dict[str, dict]) -> dict[str, RawFactExtraction]:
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
        for fact_name in FACT_NAMES
    }


def _load_fixture_adapter(
    case_dir: Path,
    slot: str,
    family: str,
    model_id: str,
    *,
    require_fixture_flag: bool = False,
) -> CallableAdapter:
    payload = json.loads((case_dir / "model_readings.json").read_text(encoding="utf-8"))
    if require_fixture_flag and (payload.get("invented") is not True or payload.get("fixture_only") is not True):
        raise ValueError(f"{case_dir / 'model_readings.json'} must set invented=true and fixture_only=true")
    raw_map = payload[slot]
    return CallableAdapter(lambda pages, mode, lang: _raw_map_from_dict(raw_map), family=family, model_id=model_id)


def _load_recorded_adapter(readings_dir: Path, case_id: str, slot: str) -> CallableAdapter:
    payload = json.loads((readings_dir / case_id / f"{slot}.json").read_text(encoding="utf-8"))
    model_spec = payload.get("model", f"{slot}:unknown")
    family, model_id = model_spec.split(":", 1) if ":" in model_spec else (model_spec, "unknown")
    raw_map = payload["facts"]
    return CallableAdapter(lambda pages, mode, lang: _raw_map_from_dict(raw_map), family=family, model_id=model_id)


def evaluate_testset(
    cases_dir: Path = CASES_DIR,
    live: bool = False,
    readings_dir: Path | None = None,
    model_a_spec: str = "gemini:gemini-3.8-flash",
    model_b_spec: str = "claude:claude-sonnet-5-5",
    reasoning_effort: str | None = None,
) -> tuple[dict[str, SplitStats], SplitStats]:
    """Run DocumentReaderPipeline over all contract cases and return per-split and total stats."""
    case_dirs = sorted(p for p in cases_dir.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    if not case_dirs:
        raise FileNotFoundError(f"No test cases found in {cases_dir}. Run `python -m testset.generator` first.")

    by_split: dict[str, SplitStats] = defaultdict(SplitStats)
    total = SplitStats()

    live_pipeline = (
        DocumentReaderPipeline(
            _build_adapter(model_a_spec, reasoning_effort=reasoning_effort),
            _build_adapter(model_b_spec, reasoning_effort=reasoning_effort),
            skip_models_on_retake=False,
        )
        if live
        else None
    )

    for case_dir in case_dirs:
        meta = json.loads((case_dir / "metadata.json").read_text(encoding="utf-8"))
        gt = json.loads((case_dir / "ground_truth.json").read_text(encoding="utf-8"))["contract"]
        split = meta["split"]
        contract_path = case_dir / meta["contract_file"]

        if live_pipeline is not None:
            pipeline = live_pipeline
        elif readings_dir is not None:
            pipeline = DocumentReaderPipeline(
                _load_recorded_adapter(readings_dir, case_dir.name, "reading_a"),
                _load_recorded_adapter(readings_dir, case_dir.name, "reading_b"),
                skip_models_on_retake=False,
            )
        else:
            pipeline = DocumentReaderPipeline(
                _load_fixture_adapter(case_dir, "reading_a", family="fixture_direct", model_id="ar-direct"),
                _load_fixture_adapter(case_dir, "reading_b", family="fixture_english", model_id="en-translate"),
                skip_models_on_retake=False,
            )

        reading = pipeline.read(contract_path, language_hint="ar")
        _accumulate_stats(by_split[split], total, reading, gt, bool(meta["expected_needs_retake"]))

    return dict(by_split), total


def evaluate_promise_testset(
    promises_dir: Path = PROMISES_DIR,
    live: bool = False,
    readings_dir: Path | None = None,
    model_a_spec: str = "gemini:gemini-3.8-flash",
    model_b_spec: str = "claude:claude-sonnet-5-5",
    reasoning_effort: str | None = None,
) -> tuple[dict[str, SplitStats], SplitStats]:
    """Run read_promise over all promise cases and return stats split by text, screenshot, and poster."""
    promise_dirs = sorted(p for p in promises_dir.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    if not promise_dirs:
        raise FileNotFoundError(
            f"No promise cases found in {promises_dir}. Run `python -m testset.promise_generator` first."
        )

    by_split: dict[str, SplitStats] = defaultdict(SplitStats)
    total = SplitStats()

    live_a = _build_adapter(model_a_spec, reasoning_effort=reasoning_effort) if live else None
    live_b = _build_adapter(model_b_spec, reasoning_effort=reasoning_effort) if live else None

    for p_dir in promise_dirs:
        meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        gt = json.loads((p_dir / "ground_truth.json").read_text(encoding="utf-8"))["facts"]
        split = meta["split"]
        promise_path = p_dir / meta["promise_file"]

        if live_a is not None and live_b is not None:
            adapter_a, adapter_b = live_a, live_b
        elif readings_dir is not None:
            adapter_a = _load_recorded_adapter(readings_dir, p_dir.name, "reading_a")
            adapter_b = _load_recorded_adapter(readings_dir, p_dir.name, "reading_b")
        else:
            adapter_a = _load_fixture_adapter(p_dir, "reading_a", family="fixture_direct", model_id="promise-direct")
            adapter_b = _load_fixture_adapter(p_dir, "reading_b", family="fixture_english", model_id="promise-en")

        if split == "text":
            reading = read_promise(
                text=promise_path.read_text(encoding="utf-8"),
                adapter_a=adapter_a,
                adapter_b=adapter_b,
                skip_models_on_retake=False,
            )
        else:
            reading = read_promise(
                path=promise_path,
                adapter_a=adapter_a,
                adapter_b=adapter_b,
                skip_models_on_retake=False,
            )

        _accumulate_stats(by_split[split], total, reading, gt, bool(meta["expected_needs_retake"]))

    return dict(by_split), total


def _accumulate_stats(
    stats: SplitStats,
    total: SplitStats,
    reading,
    gt: dict[str, dict],
    expected_retake: bool,
) -> None:
    stats.cases += 1
    total.cases += 1

    if reading.quality.needs_retake == expected_retake:
        stats.retake_correct += 1
        total.retake_correct += 1

    for fact in reading.facts:
        expected = gt[fact.fact]
        stats.facts += 1
        total.facts += 1

        if fact.status == "cannot_verify":
            stats.cannot_verify += 1
            total.cannot_verify += 1
        elif (
            fact.status == expected["status"]
            and fact.value == expected["value"]
            and (fact.unit or None) == (expected.get("unit") or None)
        ):
            stats.correct += 1
            total.correct += 1
        else:
            stats.wrong_without_warning += 1
            total.wrong_without_warning += 1


def _print_report(
    heading: str,
    split_order: tuple[str, ...],
    by_split: dict[str, SplitStats],
    total: SplitStats,
    is_real_accuracy: bool,
    max_wrong_pct: float,
) -> bool:
    print(heading)
    print(f"{'Split':<12} {'Cases':>5} {'Facts':>6} {'Correct':>13} {'CannotVerify':>15} {'WrongNoWarn':>14} {'RetakeOK':>9}")
    for split_name in split_order:
        s = by_split.get(split_name, SplitStats())
        print(
            f"{split_name:<12} {s.cases:>5} {s.facts:>6} "
            f"{s.correct:>5} ({s.pct(s.correct):>5.1f}%) "
            f"{s.cannot_verify:>5} ({s.pct(s.cannot_verify):>5.1f}%) "
            f"{s.wrong_without_warning:>5} ({s.pct(s.wrong_without_warning):>5.1f}%) "
            f"{s.retake_correct:>4}/{s.cases:<4}"
        )
    print("-" * 82)
    print(
        f"{'TOTAL':<12} {total.cases:>5} {total.facts:>6} "
        f"{total.correct:>5} ({total.pct(total.correct):>5.1f}%) "
        f"{total.cannot_verify:>5} ({total.pct(total.cannot_verify):>5.1f}%) "
        f"{total.wrong_without_warning:>5} ({total.pct(total.wrong_without_warning):>5.1f}%) "
        f"{total.retake_correct:>4}/{total.cases:<4}"
    )

    wrong_pct = total.pct(total.wrong_without_warning)
    mode_label = "Real accuracy check" if is_real_accuracy else "Checking logic test"
    if wrong_pct > max_wrong_pct:
        print(f"FAIL ({mode_label}): {wrong_pct:.2f} percent wrong without warning exceeds {max_wrong_pct:.2f} percent limit.")
        return False
    print(f"PASS ({mode_label}): {wrong_pct:.2f} percent wrong without warning (<= {max_wrong_pct:.2f} percent limit).")
    return True


def classify_pair_fact_outcome(row: dict[str, Any]) -> str:
    """Map an API ComparedFact payload into the canonical pair ground-truth outcome label."""
    status = row["status"]
    if status == "cannot_verify":
        return "cannot_verify"
    if status == "same":
        return "same"
    if status == "changed":
        direction = row.get("change_direction")
        if direction in ("worse", "better"):
            return direction
        return "changed_undetermined"
    if status == "missing":
        p_status = row["promise"]["status"]
        c_status = row["contract"]["status"]
        if p_status == "read" and c_status == "not_stated":
            return "missing_from_contract"
        if p_status == "not_stated" and c_status == "read":
            return "contract_only"
        if p_status == "not_stated" and c_status == "not_stated":
            return "neither_mentions"
    return f"unknown:{status}"


def _encode_multipart(parts: list[tuple[str, bytes, str | None]]) -> tuple[bytes, str]:
    boundary = "SameDealPairScoreBoundary"
    body = bytearray()
    for name, value, filename in parts:
        disposition = f'Content-Disposition: form-data; name="{name}"'
        if filename is not None:
            disposition += f'; filename="{filename}"'
        body.extend(f"--{boundary}\r\n{disposition}\r\n\r\n".encode("utf-8"))
        body.extend(value)
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    return bytes(body), f"multipart/form-data; boundary={boundary}"


def _post_check(port: int, parts: list[tuple[str, bytes, str | None]]) -> tuple[int, dict[str, Any]]:
    body, content_type = _encode_multipart(parts)
    req = Request(
        f"http://127.0.0.1:{port}/api/checks",
        data=body,
        headers={
            "Origin": DEFAULT_ORIGIN,
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
        },
        method="POST",
    )
    try:
        response = urlopen(req, timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.loads(response.read().decode("utf-8"))


def evaluate_pair_testset(
    pairs_dir: Path = PAIRS_DIR,
    live: bool = False,
    readings_dir: Path | None = None,
    model_a_spec: str = "gemini:gemini-3.8-flash",
    model_b_spec: str = "claude:claude-sonnet-5-5",
    reasoning_effort: str | None = None,
) -> tuple[dict[str, SplitStats], SplitStats]:
    """Run POST /api/checks over all pair cases and score fact outcomes plus planted-lie detection."""
    pair_dirs = sorted(p for p in pairs_dir.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    if not pair_dirs:
        raise FileNotFoundError(f"No pair cases found in {pairs_dir}. Run `python -m testset.pair_generator` first.")

    by_split: dict[str, SplitStats] = defaultdict(SplitStats)
    total = SplitStats()

    live_a = _build_adapter(model_a_spec, reasoning_effort=reasoning_effort) if live else None
    live_b = _build_adapter(model_b_spec, reasoning_effort=reasoning_effort) if live else None

    def _readers_for(pair_dir: Path) -> CheckReaders:
        if live_a is not None and live_b is not None:
            return CheckReaders(
                promise=lambda text=None, path=None: read_promise(
                    text=text, path=path, adapter_a=live_a, adapter_b=live_b
                ).to_dict(),
                contract=lambda path: DocumentReaderPipeline(live_a, live_b).read(
                    path, language_hint="ar"
                ).to_dict(),
                invented=False,
            )
        if readings_dir is not None:
            p_a = _load_recorded_adapter(readings_dir, pair_dir.name, "promise_reading_a")
            p_b = _load_recorded_adapter(readings_dir, pair_dir.name, "promise_reading_b")
            c_a = _load_recorded_adapter(readings_dir, pair_dir.name, "contract_reading_a")
            c_b = _load_recorded_adapter(readings_dir, pair_dir.name, "contract_reading_b")
            return CheckReaders(
                promise=lambda text=None, path=None: read_promise(
                    text=text, path=path, adapter_a=p_a, adapter_b=p_b
                ).to_dict(),
                contract=lambda path: DocumentReaderPipeline(c_a, c_b).read(
                    path, language_hint="ar"
                ).to_dict(),
                invented=False,
            )

        p_a = _load_fixture_adapter(
            pair_dir, "promise_reading_a", "fixture_direct", "promise-direct", require_fixture_flag=True
        )
        p_b = _load_fixture_adapter(
            pair_dir, "promise_reading_b", "fixture_english", "promise-en", require_fixture_flag=True
        )
        c_a = _load_fixture_adapter(
            pair_dir, "contract_reading_a", "fixture_direct", "ar-direct", require_fixture_flag=True
        )
        c_b = _load_fixture_adapter(
            pair_dir, "contract_reading_b", "fixture_english", "en-translate", require_fixture_flag=True
        )
        return CheckReaders(
            promise=lambda text=None, path=None: read_promise(
                text=text, path=path, adapter_a=p_a, adapter_b=p_b
            ).to_dict(),
            contract=lambda path: DocumentReaderPipeline(c_a, c_b).read(
                path, language_hint="ar"
            ).to_dict(),
            invented=True,
        )

    placeholder = CheckReaders(
        promise=lambda text=None, path=None: {},  # type: ignore[return-value]
        contract=lambda path: {},  # type: ignore[return-value]
        invented=not (live or readings_dir is not None),
    )
    with CheckServer(("127.0.0.1", 0), placeholder, frozenset({DEFAULT_ORIGIN})) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            for pair_dir in pair_dirs:
                meta = json.loads((pair_dir / "metadata.json").read_text(encoding="utf-8"))
                gt = json.loads((pair_dir / "ground_truth.json").read_text(encoding="utf-8"))
                split = meta["split"]

                promise_path = pair_dir / meta["promise_file"]
                contract_path = pair_dir / meta["contract_file"]
                parts: list[tuple[str, bytes, str | None]] = [
                    ("contract_file", contract_path.read_bytes(), contract_path.name)
                ]
                if split == "text":
                    parts.append(("promise_text", promise_path.read_bytes(), None))
                else:
                    parts.append(("promise_file", promise_path.read_bytes(), promise_path.name))

                server.readers = _readers_for(pair_dir)
                status, payload = _post_check(server.server_port, parts)
                if status != 200:
                    raise RuntimeError(f"POST /api/checks failed for {pair_dir.name}: {status} {payload}")

                stats = by_split[split]
                stats.cases += 1
                total.cases += 1

                expected_facts = gt["facts"]
                rows_by_fact: dict[str, dict[str, Any]] = {}
                duplicates: list[str] = []
                unknown: list[str] = []
                for row in payload["facts"]:
                    fact_name = row.get("fact")
                    if fact_name not in FACT_NAMES:
                        unknown.append(str(fact_name))
                    elif fact_name in rows_by_fact:
                        duplicates.append(fact_name)
                    else:
                        rows_by_fact[fact_name] = row
                missing = [name for name in FACT_NAMES if name not in rows_by_fact]
                if duplicates or unknown or missing:
                    raise ValueError(
                        f"{pair_dir.name}: response facts must match canonical FACT_NAMES exactly once "
                        f"(missing={missing}, duplicates={duplicates}, unknown={unknown})"
                    )

                actual_outcomes: dict[str, str] = {}
                for fact_name in FACT_NAMES:
                    row = rows_by_fact[fact_name]
                    actual = classify_pair_fact_outcome(row)
                    actual_outcomes[fact_name] = actual
                    expected = expected_facts[fact_name]["outcome"]

                    stats.facts += 1
                    total.facts += 1
                    if actual == expected:
                        stats.correct += 1
                        total.correct += 1
                    elif actual == "cannot_verify":
                        stats.cannot_verify += 1
                        total.cannot_verify += 1
                    else:
                        stats.wrong_without_warning += 1
                        total.wrong_without_warning += 1

                warning_facts = {w["fact"] for w in payload["warnings"]}
                planted_lies = gt.get("planted_lies", [])
                for lie in planted_lies:
                    fact_name = lie["fact"]
                    stats.lies_total += 1
                    total.lies_total += 1
                    expected = expected_facts[fact_name]["outcome"]
                    caught = actual_outcomes.get(fact_name) == expected and (
                        not lie.get("expect_warning", True) or fact_name in warning_facts
                    )
                    if caught:
                        stats.lies_caught += 1
                        total.lies_caught += 1

                expected_warning_facts = {
                    lie["fact"] for lie in planted_lies if lie.get("expect_warning", True)
                }
                unexpected_warnings = sum(
                    1 for w in payload["warnings"] if w["fact"] not in expected_warning_facts
                )
                stats.false_warnings += unexpected_warnings
                total.false_warnings += unexpected_warnings
        finally:
            server.shutdown()
            thread.join()

    return dict(by_split), total


def _print_pair_report(
    heading: str,
    split_order: tuple[str, ...],
    by_split: dict[str, SplitStats],
    total: SplitStats,
    is_real_accuracy: bool,
    max_wrong_pct: float,
) -> bool:
    print(heading)
    print(
        f"{'Split':<12} {'Cases':>5} {'Facts':>6} {'Correct':>13} "
        f"{'CannotVerify':>15} {'WrongNoWarn':>14} {'LiesCaught':>12}"
    )
    for split_name in split_order:
        s = by_split.get(split_name, SplitStats())
        lies_str = f"{s.lies_caught}/{s.lies_total}"
        print(
            f"{split_name:<12} {s.cases:>5} {s.facts:>6} "
            f"{s.correct:>5} ({s.pct(s.correct):>5.1f}%) "
            f"{s.cannot_verify:>5} ({s.pct(s.cannot_verify):>5.1f}%) "
            f"{s.wrong_without_warning:>5} ({s.pct(s.wrong_without_warning):>5.1f}%) "
            f"{lies_str:>12}"
        )
    print("-" * 85)
    total_lies_str = f"{total.lies_caught}/{total.lies_total}"
    print(
        f"{'TOTAL':<12} {total.cases:>5} {total.facts:>6} "
        f"{total.correct:>5} ({total.pct(total.correct):>5.1f}%) "
        f"{total.cannot_verify:>5} ({total.pct(total.cannot_verify):>5.1f}%) "
        f"{total.wrong_without_warning:>5} ({total.pct(total.wrong_without_warning):>5.1f}%) "
        f"{total_lies_str:>12}"
    )

    wrong_pct = total.pct(total.wrong_without_warning)
    mode_label = "Real accuracy check" if is_real_accuracy else "Checking logic test"
    passed = (
        wrong_pct <= max_wrong_pct
        and (is_real_accuracy or (total.lies_caught == total.lies_total and total.false_warnings == 0))
    )
    if not passed:
        print(
            f"FAIL ({mode_label}): {wrong_pct:.2f} percent wrong without warning (limit {max_wrong_pct:.2f}%), "
            f"lies caught {total.lies_caught}/{total.lies_total}, false alarms {total.false_warnings}."
        )
        return False
    print(
        f"PASS ({mode_label}): {wrong_pct:.2f} percent wrong without warning (<= {max_wrong_pct:.2f}%), "
        f"lies caught {total.lies_caught}/{total.lies_total}, false alarms {total.false_warnings}."
    )
    return True


@dataclass
class PhotoStats:
    total: int = 0
    good_total: int = 0
    false_refusals: int = 0
    bad_total: int = 0
    bad_caught: int = 0
    reason_matched: int = 0
    cut_off_total: int = 0
    cut_off_caught: int = 0
    page_missing_total: int = 0
    page_missing_caught: int = 0


def evaluate_photo_testset(
    photos_dir: Path = PHOTOS_DIR,
) -> tuple[dict[str, PhotoStats], PhotoStats]:
    """Run local offline quality checks over all invented phone photos in `photos_dir`."""
    photo_dirs = sorted(p for p in photos_dir.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    if not photo_dirs:
        raise FileNotFoundError(
            f"No photo cases found in {photos_dir}. Run `python -m testset.photo_generator` first."
        )

    by_template: dict[str, PhotoStats] = defaultdict(PhotoStats)
    total = PhotoStats()

    for p_dir in photo_dirs:
        meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        if meta.get("invented") is not True:
            raise ValueError(f"{p_dir.name}: photo testset entries must be labelled invented=true")
        template = meta["template_source"]
        expected_outcome = meta["expected_outcome"]
        expected_reason = meta.get("expected_reason")
        _, report = load_document_pages(p_dir / meta["photo_file"])
        detected_reasons = {str(issue.details.get("reason")) for issue in report.issues}

        for stats in (by_template[template], total):
            stats.total += 1
            if expected_outcome == "ok":
                stats.good_total += 1
                if report.needs_retake:
                    stats.false_refusals += 1
            else:
                stats.bad_total += 1
                if report.needs_retake:
                    stats.bad_caught += 1
                if expected_reason and expected_reason in detected_reasons:
                    stats.reason_matched += 1
                if expected_reason == "cut_off":
                    stats.cut_off_total += 1
                    if report.needs_retake and "cut_off" in detected_reasons:
                        stats.cut_off_caught += 1
                elif expected_reason == "page_missing":
                    stats.page_missing_total += 1
                    if report.needs_retake and "page_missing" in detected_reasons:
                        stats.page_missing_caught += 1

    return dict(by_template), total


def _print_photo_report(
    heading: str,
    by_template: dict[str, PhotoStats],
    total: PhotoStats,
) -> bool:
    print(heading)
    print(
        f"{'Template':<16} {'Photos':>6} {'BadCaught':>12} {'ReasonOK':>11} "
        f"{'GoodRefused':>13} {'CutOff':>9} {'PageMiss':>10}"
    )
    for name in sorted(by_template.keys()):
        s = by_template[name]
        print(
            f"{name:<16} {s.total:>6} "
            f"{s.bad_caught:>4}/{s.bad_total:<7} "
            f"{s.reason_matched:>4}/{s.bad_total:<6} "
            f"{s.false_refusals:>4}/{s.good_total:<8} "
            f"{s.cut_off_caught:>3}/{s.cut_off_total:<5} "
            f"{s.page_missing_caught:>4}/{s.page_missing_total:<5}"
        )
    print("-" * 82)
    false_rate = (total.false_refusals / total.good_total) if total.good_total else 0.0
    print(
        f"{'TOTAL':<16} {total.total:>6} "
        f"{total.bad_caught:>4}/{total.bad_total:<7} "
        f"{total.reason_matched:>4}/{total.bad_total:<6} "
        f"{total.false_refusals:>4}/{total.good_total:<8} "
        f"{total.cut_off_caught:>3}/{total.cut_off_total:<5} "
        f"{total.page_missing_caught:>4}/{total.page_missing_total:<5}"
    )
    passed = (
        total.cut_off_caught == total.cut_off_total
        and total.page_missing_caught == total.page_missing_total
        and total.bad_caught == total.bad_total
        and total.reason_matched == total.bad_total
        and false_rate <= 0.10
    )
    status_word = "PASS" if passed else "FAIL"
    print(
        f"{status_word} (Offline photo quality test): bad caught {total.bad_caught}/{total.bad_total}, "
        f"reason match {total.reason_matched}/{total.bad_total}, "
        f"cut_off {total.cut_off_caught}/{total.cut_off_total}, "
        f"page_missing {total.page_missing_caught}/{total.page_missing_total}, "
        f"good wrongly refused {total.false_refusals}/{total.good_total} ({false_rate * 100:.1f}% <= 10.0%)."
    )
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score SameDeal reader across contract, promise, pair, photo, and hard testsets.")
    parser.add_argument(
        "--kind",
        choices=["contracts", "promises", "pairs", "photos", "hard", "all"],
        default="contracts",
        help="Which testset to score.",
    )
    parser.add_argument("--cases-dir", type=Path, default=CASES_DIR, help="Path to generated contract cases directory.")
    parser.add_argument("--promises-dir", type=Path, default=PROMISES_DIR, help="Path to generated promise cases directory.")
    parser.add_argument("--pairs-dir", type=Path, default=PAIRS_DIR, help="Path to generated pair cases directory.")
    parser.add_argument("--photos-dir", type=Path, default=PHOTOS_DIR, help="Path to generated photo cases directory.")
    parser.add_argument("--hard-dir", type=Path, default=HARD_DIR, help="Path to hard contract cases directory.")
    parser.add_argument("--readings-dir", type=Path, default=None, help="Score pre-recorded real model JSON readings.")
    parser.add_argument("--run-a", type=Path, default=None, help="Recorded hard reading_a run folder for --kind hard.")
    parser.add_argument("--run-b", type=Path, default=None, help="Recorded hard reading_b run folder for --kind hard.")
    parser.add_argument("--live", action="store_true", help="Call live vision model adapters instead of fixture readings.")
    parser.add_argument("--model-a", default="gemini:gemini-3.8-flash", help="Live model A spec.")
    parser.add_argument("--model-b", default="claude:claude-sonnet-5-5", help="Live model B spec.")
    parser.add_argument(
        "--reasoning-effort",
        default=None,
        help="Optional reasoning_effort setting forwarded to Adaption adapters (e.g. 'none').",
    )
    parser.add_argument("--max-wrong-pct", type=float, default=2.0, help="Failure threshold for wrong-without-warning percentage.")
    args = parser.parse_args(argv)

    is_real_accuracy = args.live or args.readings_dir is not None or (args.run_a is not None and args.run_b is not None)
    ok = True

    if args.kind in ("contracts", "all"):
        by_split, total = evaluate_testset(
            cases_dir=args.cases_dir,
            live=args.live,
            readings_dir=args.readings_dir,
            model_a_spec=args.model_a,
            model_b_spec=args.model_b,
            reasoning_effort=args.reasoning_effort,
        )
        title = (
            "SameDeal Contract Accuracy Score (REAL MODEL OUTPUTS on INVENTED TEST SET)"
            if is_real_accuracy
            else "SameDeal Contract Checking Logic Test (OFFLINE FIXTURES — NOT real model accuracy)"
        )
        ok = _print_report(title, ("clean_page", "scan", "photo"), by_split, total, is_real_accuracy, args.max_wrong_pct) and ok

    if args.kind in ("promises", "all"):
        by_split_p, total_p = evaluate_promise_testset(
            promises_dir=args.promises_dir,
            live=args.live,
            readings_dir=args.readings_dir,
            model_a_spec=args.model_a,
            model_b_spec=args.model_b,
            reasoning_effort=args.reasoning_effort,
        )
        title_p = (
            "SameDeal Promise Accuracy Score (REAL MODEL OUTPUTS on INVENTED TEST SET)"
            if is_real_accuracy
            else "SameDeal Promise Checking Logic Test (OFFLINE FIXTURES — NOT real model accuracy)"
        )
        ok = _print_report(title_p, ("text", "screenshot", "poster"), by_split_p, total_p, is_real_accuracy, args.max_wrong_pct) and ok

    if args.kind in ("pairs", "all"):
        by_split_pairs, total_pairs = evaluate_pair_testset(
            pairs_dir=args.pairs_dir,
            live=args.live,
            readings_dir=args.readings_dir,
            model_a_spec=args.model_a,
            model_b_spec=args.model_b,
            reasoning_effort=args.reasoning_effort,
        )
        title_pairs = (
            "SameDeal Pair Accuracy Score (REAL MODEL OUTPUTS on INVENTED TEST SET)"
            if is_real_accuracy
            else "SameDeal Whole-Check Pair Logic Test via POST /api/checks (OFFLINE FIXTURES — NOT real model accuracy)"
        )
        ok = _print_pair_report(
            title_pairs,
            ("text", "screenshot", "poster"),
            by_split_pairs,
            total_pairs,
            is_real_accuracy,
            args.max_wrong_pct,
        ) and ok

    if args.kind in ("photos", "all"):
        by_template, total_photos = evaluate_photo_testset(photos_dir=args.photos_dir)
        ok = _print_photo_report(
            "SameDeal Offline Photo Quality Check (INVENTED DEMO FORM PHOTOS — zero model calls)",
            by_template,
            total_photos,
        ) and ok

    if args.kind in ("hard", "all"):
        if args.run_a is not None and args.run_b is not None:
            live_report = evaluate_hard_live_pair(args.run_a, args.run_b, hard_dir=args.hard_dir)
            ok = print_hard_live_report(live_report) and ok
        elif args.live and args.kind == "hard":
            out_dir = args.readings_dir or DEFAULT_HARD_OUT_DIR
            sum_a = record_hard_slot(
                slot="reading_a",
                model_spec=args.model_a,
                hard_dir=args.hard_dir,
                out_dir=out_dir,
                reasoning_effort=args.reasoning_effort,
            )
            sum_b = record_hard_slot(
                slot="reading_b",
                model_spec=args.model_b,
                hard_dir=args.hard_dir,
                out_dir=out_dir,
                reasoning_effort=args.reasoning_effort,
            )
            live_report = evaluate_hard_live_pair(sum_a.run_dir, sum_b.run_dir, hard_dir=args.hard_dir)
            ok = print_hard_live_report(live_report) and ok
        else:
            hard_report = evaluate_hard_testset(hard_dir=args.hard_dir)
            ok = print_hard_report(hard_report) and ok

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
