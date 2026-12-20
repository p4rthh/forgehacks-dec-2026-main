"""Integration tests for contract & promise testset generation, scoring, and engine pairing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.compare import compare
from reader.pipeline import DocumentReaderPipeline
from reader.promise import read_promise
from testset.generator import CASES_DIR
from testset.pair_generator import PAIRS_DIR
from testset.photo_generator import PHOTOS_DIR
from testset.promise_generator import PROMISES_DIR
import testset.score as score_mod
from testset.score import (
    _load_fixture_adapter,
    evaluate_pair_testset,
    evaluate_photo_testset,
    evaluate_promise_testset,
    evaluate_testset,
)


def test_offline_checking_logic_and_ground_truth_shape() -> None:
    case_dirs = sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    assert len(case_dirs) == 24

    for case_dir in case_dirs:
        gt = json.loads((case_dir / "ground_truth.json").read_text(encoding="utf-8"))
        assert gt["invented"] is True
        assert "promise" in gt and "contract" in gt
        assert gt["contract"]["basic_pay"]["status"] == "read"

    by_split, total = evaluate_testset()
    assert total.cases == 24
    assert total.facts == 264
    assert set(by_split.keys()) == {"clean_page", "scan", "photo"}
    assert total.cannot_verify == 3
    assert total.correct == 261
    assert total.wrong_without_warning == 0
    assert total.retake_correct == 24


def test_score_recorded_readings_directory(tmp_path: Path) -> None:
    case_dirs = sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    for case_dir in case_dirs:
        src = json.loads((case_dir / "model_readings.json").read_text(encoding="utf-8"))
        out = tmp_path / case_dir.name
        out.mkdir(parents=True, exist_ok=True)
        (out / "reading_a.json").write_text(
            json.dumps({"model": "gemini:gemini-3.8-flash", "facts": src["reading_a"]}),
            encoding="utf-8",
        )
        (out / "reading_b.json").write_text(
            json.dumps({"model": "claude:claude-sonnet-5-5", "facts": src["reading_b"]}),
            encoding="utf-8",
        )

    _, total = evaluate_testset(readings_dir=tmp_path)
    assert total.cases == 24
    assert total.wrong_without_warning == 0


def test_promise_testset_24_cases_and_paired_engine_comparison() -> None:
    promise_dirs = sorted(p for p in PROMISES_DIR.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    assert len(promise_dirs) == 24

    comparisons_seen: set[str] = set()
    splits_seen: dict[str, int] = {"text": 0, "screenshot": 0, "poster": 0}
    for p_dir in promise_dirs:
        meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        assert meta["invented"] is True
        splits_seen[meta["split"]] += 1
        comparisons_seen.add(meta["expected_comparison"])
        assert (CASES_DIR / meta["paired_contract_case"]).is_dir()

    assert splits_seen == {"text": 8, "screenshot": 8, "poster": 8}
    assert comparisons_seen == {"worse", "same", "better"}

    by_split_p, total_p = evaluate_promise_testset()
    assert set(by_split_p.keys()) == {"text", "screenshot", "poster"}
    assert total_p.cases == 24
    assert total_p.facts == 264
    assert total_p.correct == 261
    assert total_p.cannot_verify == 3
    assert total_p.wrong_without_warning == 0
    assert total_p.retake_correct == 24

    # Verify paired promise + contract readings feed cleanly into engine.compare across worse/same/better.
    def _compare_pair(promise_id: str, case_id: str) -> dict[str, dict]:
        p_dir = PROMISES_DIR / promise_id
        c_dir = CASES_DIR / case_id
        p_meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        c_meta = json.loads((c_dir / "metadata.json").read_text(encoding="utf-8"))
        p_file = p_dir / p_meta["promise_file"]
        p_args = {"text": p_file.read_text(encoding="utf-8")} if p_meta["split"] == "text" else {"path": p_file}
        promise_reading = read_promise(
            **p_args,
            adapter_a=_load_fixture_adapter(p_dir, "reading_a", "gemini", "g"),
            adapter_b=_load_fixture_adapter(p_dir, "reading_b", "claude", "c"),
        )
        contract_reading = DocumentReaderPipeline(
            _load_fixture_adapter(c_dir, "reading_a", "gemini", "g"),
            _load_fixture_adapter(c_dir, "reading_b", "claude", "c"),
            skip_models_on_retake=False,
        ).read(c_dir / c_meta["contract_file"])
        return {row["fact"]: row for row in compare(promise_reading.to_dict(), contract_reading.to_dict())}

    # Worse pair: promise_001 (1500 SAR, free housing, employer fees) vs case_001 (1200 SAR, worker fees, passport kept)
    worse_cmp = _compare_pair("promise_001", "case_001")
    assert worse_cmp["basic_pay"]["change_direction"] == "worse"
    assert worse_cmp["passport_kept_by_employer"]["change_direction"] == "worse"

    # Better pair: promise_003 (approx 1500 SAR, worker pays fees) vs case_003 (1800 SAR, employer pays fees)
    better_cmp = _compare_pair("promise_003", "case_003")
    assert better_cmp["recruitment_fees_paid_by"]["change_direction"] == "better"

    # Same pair: promise_008 vs case_008
    same_cmp = _compare_pair("promise_008", "case_008")
    assert all(row["status"] == "same" for row in same_cmp.values())


def test_pairs_testset_20_cases_via_check_endpoint() -> None:
    pair_dirs = sorted(p for p in PAIRS_DIR.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    assert len(pair_dirs) == 20

    currencies_seen: set[str] = set()
    outcomes_seen: set[str] = set()
    lie_types_seen: set[str] = set()
    scenarios_seen: set[str] = set()
    splits_seen: dict[str, int] = {"text": 0, "screenshot": 0, "poster": 0}

    for p_dir in pair_dirs:
        meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        gt = json.loads((p_dir / "ground_truth.json").read_text(encoding="utf-8"))
        mr = json.loads((p_dir / "model_readings.json").read_text(encoding="utf-8"))
        assert meta["invented"] is True
        assert gt["invented"] is True
        assert mr["invented"] is True and mr["fixture_only"] is True
        splits_seen[meta["split"]] += 1
        currencies_seen.add(meta["currency"])
        scenarios_seen.add(meta["scenario_type"])
        for entry in gt["facts"].values():
            outcomes_seen.add(entry["outcome"])
        for lie in gt["planted_lies"]:
            lie_types_seen.add(lie["lie_type"])

    assert sum(splits_seen.values()) == 20
    assert splits_seen["text"] >= 10
    assert {"SAR", "AED", "QAR", "OMR", "KWD", "BHD"} <= currencies_seen
    assert {"planted_lie", "honest", "vague_promise"} == scenarios_seen
    assert {
        "same",
        "worse",
        "missing_from_contract",
        "neither_mentions",
        "contract_only",
        "cannot_verify",
    } <= outcomes_seen
    assert {"pay", "hours", "days_off", "housing", "fee", "passport_kept", "length"} <= lie_types_seen

    by_split, total = evaluate_pair_testset()
    assert set(by_split.keys()) == {"text", "screenshot", "poster"}
    assert total.cases == 20
    assert total.facts == 220
    assert total.correct == 220
    assert total.wrong_without_warning == 0
    assert total.lies_caught == total.lies_total == 39
    assert total.false_warnings == 0


def test_pairs_scorer_rejects_missing_facts_and_false_warnings_on_lie_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_post = score_mod._post_check

    # 1. Dropped canonical fact (and duplicate replacement preserving len==11) must raise ValueError.
    def _post_missing_or_dup(port: int, parts: list[tuple[str, bytes, str | None]], *, duplicate: bool = False):
        status, payload = real_post(port, parts)
        facts = [row for row in payload["facts"] if row["fact"] != "probation_days"]
        if duplicate:
            facts.append(dict(facts[0]))
        payload = {**payload, "facts": facts}
        return status, payload

    monkeypatch.setattr(score_mod, "_post_check", lambda port, parts: _post_missing_or_dup(port, parts, duplicate=False))
    with pytest.raises(ValueError, match="canonical FACT_NAMES"):
        evaluate_pair_testset()

    monkeypatch.setattr(score_mod, "_post_check", lambda port, parts: _post_missing_or_dup(port, parts, duplicate=True))
    with pytest.raises(ValueError, match="canonical FACT_NAMES"):
        evaluate_pair_testset()

    # 2. False warning injected on a planted-lie pair (where other warnings already exist) must fail scorer.
    calls = 0

    def _post_false_warning_on_lie(port: int, parts: list[tuple[str, bytes, str | None]]):
        nonlocal calls
        status, payload = real_post(port, parts)
        calls += 1
        if calls % 20 == 1:
            payload = {
                **payload,
                "warnings": [
                    *payload["warnings"],
                    {"fact": "daily_hours", "indicator": "deception", "source": None},
                ],
            }
        return status, payload

    monkeypatch.setattr(score_mod, "_post_check", _post_false_warning_on_lie)
    _, mutated_total = evaluate_pair_testset()
    assert mutated_total.false_warnings == 1
    assert score_mod.main(["--kind", "pairs"]) == 1


def test_photos_testset_46_cases_and_offline_quality_scorer() -> None:
    photo_dirs = sorted(p for p in PHOTOS_DIR.iterdir() if p.is_dir() and (p / "metadata.json").exists())
    assert len(photo_dirs) == 46

    templates_seen: set[str] = set()
    scenarios_seen: set[str] = set()
    reasons_seen: set[str] = set()
    for p_dir in photo_dirs:
        meta = json.loads((p_dir / "metadata.json").read_text(encoding="utf-8"))
        assert meta["invented"] is True
        templates_seen.add(meta["template_source"])
        scenarios_seen.add(meta["scenario"])
        if meta["expected_reason"]:
            reasons_seen.add(meta["expected_reason"])
        assert (p_dir / meta["photo_file"]).is_file()

    assert templates_seen == {"saudi_estigdam", "uae_fahr"}
    assert {
        "clean",
        "slightly_tilted",
        "strongly_tilted",
        "screenshot_of_photo",
        "blurred",
        "low_light",
        "glare",
        "cut_off",
        "page_2_missing",
        "too_small",
        "vertical_spread_ok",
        "dark_mode_screenshot_ok",
        "rotated_page_missing",
        "viewer_blurred",
        "desk_framed_cut_off",
        "bright_paper_glare",
    } == scenarios_seen
    assert {"blurry", "too_dark", "glare", "cut_off", "page_missing", "too_small"} == reasons_seen

    by_template, total = evaluate_photo_testset()
    assert set(by_template.keys()) == {"saudi_estigdam", "uae_fahr"}
    assert total.total == 46
    assert total.cut_off_caught == total.cut_off_total == 6
    assert total.page_missing_caught == total.page_missing_total == 5
    assert total.bad_caught == total.bad_total == 30
    assert total.reason_matched == total.bad_total == 30
    assert total.false_refusals == 0
    assert score_mod.main(["--kind", "photos"]) == 0
